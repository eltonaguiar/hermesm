# Reading GitHub Actions run and step state correctly

Most "the workflow is broken" reasoning fails here before it reaches the code. These are the four places
where the API and the UI report a state that is true but misleading, and what to read instead.

## `conclusion` is not `outcome`

A step with `continue-on-error: true` reports `conclusion: success` while its **`outcome` is `failure`**. The
mechanism is deliberate: `continue-on-error` converts the failure into a pass so the job keeps going, and
`outcome` is the only field that survives the conversion.

- Read `outcome` for "did this attempt actually work". `gh api .../runs/{id}/jobs --jq '.jobs[].steps[] | "\(.conclusion)\t\(.outcome)\t\(.name)"'`.
- Anything that gates on a masked attempt must read `outcome`; a gate reading `conclusion` will treat a real
  failure as a pass and go quiet forever.
- When you read a step list and see `success` where you expected a failure, check whether the workflow sets
  `continue-on-error` before concluding the step worked. A masked attempt looks identical to a clean one in
  every default view, which is the whole reason the masking is a defect.

## A step `if:` needs a status function to run after a failure

A step whose `if:` names **no** status function does not run after a failed predecessor, even when the
expression evaluates true. `success()` is implicit.

```yaml
# true, and skipped, once try2 has failed without continue-on-error:
if: steps.try2.outcome == 'failure'
# the conditional you meant:
if: failure() && steps.try2.outcome == 'failure'
```

The symptom is a retry, cleanup or fallback ladder that silently skips its later rungs: the step shows
`skipped` while the condition you printed is obviously true. Do not settle this by re-reading the YAML -
read a real failing run's step conclusions; the skip is the evidence.

A retry ladder is also worth auditing for value, not just reachability: three attempts that all fail the
same way, minutes apart, prove the fault is not a transient lockout. If the step *before* the ladder
succeeds against the same target, the ladder is re-running work that already landed.

## A run with zero jobs is not necessarily queued work

`/runs/{id}/jobs` returning `jobs: []` means GitHub never instantiated jobs. Two causes with opposite
responses:

| cause | age | `updated_at` | response |
|---|---|---|---|
| waiting on a concurrency group | minutes | moves when it starts | legit - wait |
| orphaned (workflow file gone at that sha, bad acceptance state) | days | equals `created_at` | unrecoverable - record it |

Orphans cannot be cleared: `POST /actions/runs/{id}/cancel` answers *"Cannot cancel a workflow run that has
not been queued yet."* Do not loop on it. Before reading a `status=queued` count as backlog, filter out
zero-job runs older than an hour, and say in the write-up that they are orphaned rather than pending.

## Concurrency that silently drops or serialises work

- **`queue: single` is the default.** A newer trigger *replaces* a pending run. `cancel-in-progress: false`
  protects the **running** job only; it says nothing about a pending one. A `workflow_dispatch` that ends
  `cancelled` seconds after you made it, because a scheduled fire arrived, is this mechanism - not a bug and
  not a lost fix.
- **`queue: max`** keeps every trigger, which on hour-long jobs turns a burst into a serial backlog measured
  in hours. Prefer de-duplicating triggers (path filters, `workflow_run` gating) to widening the queue; record
  why, because both choices look wrong from the other side.
- A run waiting for its concurrency turn has **no jobs yet**, so "my dispatch has no jobs" is normal while it
  is queued. Check the group for an `in_progress` run before investigating further.

## Verify a deploy by content, not by badge

A deploy action can print **nothing** on success (FTP-deploy actions are typically silent unless
`log-level: verbose`). A green step then proves only that a process exited 0.

- Fetch the deployed URL and compare bytes or hashes. Where one payload is published to several domains,
  **hash equality across them is the proof**; a domain that differs is served from a different docroot by a
  different pipeline.
- Inspect the step's `server-dir` / `local-dir` against the steps above it. A deploy pointed at a directory an
  earlier step in the same job already wrote is a duplicate: at best wasted minutes, at worst a guaranteed red.
- Prefer a claim with a mechanism ("same host, same directory, so it re-uploaded identical bytes") over a
  symptom ("FTP is flaky"). A credentials problem and a duplicate target look identical from the 530 alone.

## Count the window before quoting a rate

- `?per_page=100` is a **page**, not a time window. On a busy repo 100 runs can span less than two hours, so
  a count taken from one page is not "runs per day". Print the oldest `created_at` on the page and state the
  real span next to any rate you derive.
- **Declared cron rate is not load.** On a repo that commits every minute, push-triggered guards outnumber
  every cron; rank by measured runs in a window, and use cron strings only for scheduling questions.
