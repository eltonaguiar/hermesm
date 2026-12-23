# Verdict evidence rules — deciding whether a green run means anything

A workflow conclusion is a claim, not evidence. Every rule below exists because a `success` conclusion
coexisted with a broken job, or a `failure` conclusion blamed a workflow for something that never ran.
Nothing here is about tuning thresholds; it is about what you are allowed to write in a verdict field.

## 1. Filter runs by event before computing any rate

`/actions/workflows/<file>/runs` returns every event: `push`, `pull_request`, `schedule`, `workflow_run`,
`workflow_dispatch`. A reviewer asking "is this scheduled job healthy" who counts all events will report
push-branch breakage as scheduled flakiness and vice versa.

- Always add `?event=schedule` (or filter in code on `.event`) before quoting failure counts.
- A push burst can be the whole story: one commit touching hundreds of workflow files triggers a run per
  file, and if the ref is broken every one fails at startup. Those failures belong to the commit, not to
the workflows — attribute them to the ref, then move on.

## 2. `failure` with zero jobs is a startup failure, not a step failure

`GET /actions/runs/<id>/jobs` returning `total_count: 0` (and `created_at == updated_at`) means GitHub
never started a runner: invalid YAML, unresolvable workflow expression, or a ref whose files no longer
exist. Do not read the (empty) log and conclude "no error found" — there is no log.

- Confirm the ref: `GET /actions/runs/<id>` gives `head_branch` / `head_sha`; fetch a workflow file at
that SHA and parse it. `yaml.safe_load` failing with `could not find expected ':'` next to `<<<<<<< HEAD`
is unresolved conflict markers, i.e. a bad merge was pushed to a branch.
- A deleted branch keeps its runs; the commit may be unfetchable (`git fetch origin <sha>` -> `not our ref`)
while the contents API still serves files at that sha. Quote the sha, not the branch.
- Startup failures are cheap per run but expensive in bulk: attribute them once, count them, and say how
many runs the bad ref burned.

## 3. Prove a side effect, do not infer one

"A commit appeared around that time" proves nothing in a busy repo — dozens of workflows push per hour.

- The only cheap attributable evidence is a line inside the run's OWN log:
  `[main 1a2b3c4] <message>` (or `[main 1a2b3c4d]` with the long sha) from the workflow's own `git commit`.
- Runners that only write to a DB or a remote API have no push line; record their effect as **unverified**
in the verdict rather than assuming it worked. Saying "unverified" costs one word; inventing a pass costs
the corpus its credibility.
- Confirmation bias guard: list what the run *could* have changed, then check that specific artifact/commit.

## 4. Compute runtime from the run, and distrust old runs

`updated_at - run_started_at` in minutes is the runtime. Two traps:

- Old runs in the same page can carry timestamps that straddle months and produce absurd numbers
(thousands of minutes). Clamp to runs inside a recent window before quoting a max, or you will report a
"187-day run" that never existed.
- Compare the result to the job's own `timeout-minutes` from the workflow file. Exceeding it means the
job is killed as `cancelled` — a skip with extra steps, which most dashboards count as nothing.
  - ratio > 1.0: `OVER_TIMEOUT` (the cap is mis-set or the job grew)
  - 0.8–1.0: `AT_LIMIT`
  - otherwise `WITHIN_BUDGET`

## 5. The masking patterns that make a step unable to fail

Check these before writing GREEN. Each one is a step that cannot report failure, or a gate that cannot block:

| pattern | mechanism |
|---|---|
| `run: python tool.py 2>&1 \| tee log` then `echo "rc=$?" >> $GITHUB_OUTPUT` | `$?` is **tee's** status; without `set -o pipefail` rc is always 0 |
| step named "Fail if …" that only `echo "::warning::…"` | the name promises a gate the body cannot deliver |
| `continue-on-error: true` on every step, no aggregate failure step | nothing can fail the job |
| `git add <path> \|\| true` around a path the run never creates | hides real pathspec breakage (`fatal: pathspec … did not match any files`) |
| baseline file the gate reads but nothing writes | gate silently degrades to "advisory mode" forever |
| `if: always()` on the deploy/verify step | the step runs after the failure it was meant to prevent |
| alert step `if: failure()` in a workflow that exits 0 on bad data | the alert is unreachable |
| script prints `FAIL`/`CRITICAL`/bad metrics then `sys.exit(0)` | status is data-dependent prose, not an exit code |

Two counters are worth computing mechanically on every workflow: `continue-on-error` count and
`exit 1` count. But they are **triage signals, not verdicts** — a correct file can contain both (an
optional step plus a guard) and a broken file can contain neither (a single step whose script swallows
exceptions internally). Always confirm with one run log before flipping a verdict.

## 6. Report the corpus error, do not argue with it

Corpus metadata (workflow state, cron, "last reviewed" verdicts) drifts from the repo:

- A workflow renamed to `<name>.yml.disabled` stops scheduling and vanishes from the API's active list,
but keeps its row — and its stale GREEN — in a metadata mirror. Verify state against the file list
(`GET /repos/<o>/<r>/contents/.github/workflows`) before trusting "active".
- A commented-out cron still looks like a schedule in a regex sweep. Parse only uncommented `- cron:` lines,
or you will report a 15-minute cadence for a job that runs every 6 hours.
- When your own measurement contradicts the corpus, correct the corpus in the same pass and say which
number was wrong. A wrong number that stays in the corpus is worse than no number.

## 7. Verdict vocabulary that survives review

- `RED` — failed for a real reason; fix the cause, never the gate.
- `MASKED` — the job cannot fail, or its gate cannot block; the green is meaningless.
- `LONG` — runtime is the defect (cap mis-set or work grew).
- `BY_DESIGN` — intentionally disabled / non-blocking on purpose, and the file says so.
- `NEEDS_REVIEW` — nothing to adjudicate yet (run in flight, 0-byte log, API unavailable).

Never let `success` alone justify `GREEN`. If the run has no attributable side effect and no failing
step to inspect, the honest verdict is `NEEDS_REVIEW` with the reason, not a pass.
