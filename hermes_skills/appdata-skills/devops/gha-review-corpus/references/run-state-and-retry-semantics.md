# Run state, retries and concurrency — reading a run correctly

Use when a run's red/green/pending state is the question: why a retry never fired, why a dispatch vanished,
why a run sits at "queued" forever, or why a green job still wrote nothing.

## `conclusion` is not `outcome`

On a step with `continue-on-error: true`, `conclusion` is `success` while `outcome` is `failure`. Every gate
that reads `conclusion` on a masked step reports green for a failed action, and the step list shows "success"
next to the thing that errored. Read `outcome` when deciding whether an attempt worked; read `conclusion` only
when deciding whether the job stopped.

A masked first attempt plus a real second attempt also means the run's final colour says nothing about attempt
one — the colour is the second attempt's verdict, the mask is the first's. Report both.

## `if:` needs a status function to run after a failure

`if: steps.x.outcome == 'failure'` does **not** fire once the job is already failing: a step whose `if:` names
no status function does not run after a failed predecessor. The signature is a step whose condition evaluated
true and which is still `skipped`.

```yaml
- name: third attempt
  if: failure() && steps.try2.outcome == 'failure'   # reachable
```

Corollary: a retry ladder that reads as three attempts may only ever execute two. Read the step list — if the
third attempt is `skipped` after the second genuinely failed, the ladder was never three attempts.

## Concurrency

- **`queue: single` (the default).** Only one run may be *pending*; a newer trigger replaces the pending one,
  and the replaced run ends `cancelled` with no failing job. `cancel-in-progress: false` protects the run that
  is executing — it says nothing about a queued dispatch. A dispatch that disappears is usually this.
- **`queue: max`.** Nothing is dropped, but N dispatches serialize. With 60-125 min runs, a handful of
  dispatches becomes hours of queue; that is a latency bug, not a failure.
- A run waiting on a concurrency group has **zero jobs**, because jobs are instantiated when the run starts. So
  "0 jobs" on its own is not evidence of breakage.

## Orphaned run vs concurrency wait (both show 0 jobs)

| | concurrency wait | orphaned |
|---|---|---|
| age | minutes | days |
| `updated_at` | advances | equals `created_at` |
| same-workflow run | one `in_progress` | none |
| workflow file on default branch | present | often deleted |
| cancel | works | `Cannot cancel a workflow run that has not been queued yet` |

Age is the only reliable discriminator. Do not report a "queued backlog" without it, and do not promise to
clear orphans: the API refuses, they consume no runner minutes, and only the queued count is inflated.

## Retry ladders that cannot work

- **Prove the failure is transient before adding backoff.** Run the same credential/host probe a passing
  workflow uses. If the credential logs in fine elsewhere at the same time, longer sleeps only lengthen the
  failure.
- **Compare destinations, not just names.** Read `server-dir`/`local-dir` on the failing step and the step
  above it. A second deploy to the same host and the same remote path with a different secret set is a
  byte-for-byte re-upload that can only fail — delete it, or point it at the directory its name promises.
- **A backoff inside the lockout is not a backoff.** Two identical rejections a minute apart prove the window
  is longer than a minute; measure the gap before choosing a sleep.

## Green job, rejected write

A job can be green while every write it performs is rejected: the helper logs `POST <action>: Error — ...` and
returns a dict nobody checks. Trust the log, not the conclusion — grep successful runs for the error strings.

Fix at the shared helper, not at N call sites:

- Normalise the payload shape once, in the one function every caller goes through.
- Log a warning that **names the caller** each time the legacy shape is repaired, so flat callers stay visible.
- When the endpoint *replaces* a nested object rather than patching it, read the current server state and merge
  your fields into it. Sending only your own fields blanks everything you did not send.

## Reporting rule

State which of these you actually observed. "Pending" is not "broken", "cancelled" is not "failed", and a
`success` conclusion on a masked step is not a successful action.
