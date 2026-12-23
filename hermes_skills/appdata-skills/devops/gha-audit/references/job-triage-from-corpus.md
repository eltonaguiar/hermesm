# Job triage from a stored corpus (slow / failing / skipped)

Use when the ask is a ranked list — "top 10 slowest jobs, top 10 failing jobs, skipped jobs, for the
active scheduled set" — and a review corpus already exists on disk. Nothing here needs the REST API,
which is what makes it usable after the core budget hits zero mid-cycle.

## Corpus layout this assumes

```
<corpus>/INDEX.json                     one row per workflow: slug, file, verdict, event_type,
                                        workflow_state, cost{runs, failure_pct, minutes, wasted_minutes},
                                        last_completed_run{id, at, conclusion, branch}
<corpus>/runs/<slug>/jobs_<run>.json    list of job objects: name, conclusion, started_at,
                                        completed_at, steps[{name, conclusion, started_at, completed_at}]
<corpus>/runs/<slug>/logs/*.gz          per-job gzipped logs
```

`scripts/job_triage_from_corpus.py <corpus> --scan-logs` produces every table below.

## Why job JSON beats run listings

- `completed_at - started_at` on a **job** is work; on a **run** it includes time parked behind a
  concurrency group. Ranking by run duration nominates queue victims as slow jobs.
- The step timestamps identify the explaining step. Measured examples: a 122.5-minute job whose single
  step was 121.0 minutes (the workflow is *named* for a 2-hour challenge — by design); a 110.2-minute
  job whose 58.0-minute step was a sequential three-site FTP deploy; a 32.4-minute job whose
  `actions/checkout` alone took 17.5 minutes on one run and 0.4 minutes on the next.
- The same file yields the failing-job inventory (`conclusion == "failure"` plus the step names), the
  skipped-job list (`conclusion == "skipped"`), and skip points inside green jobs
  (`steps[].conclusion == "skipped"`).

## Reading the ranked tables

**Split the two duration questions.** "This job is slow" and "this job does too much" are different
findings: the first is answered by comparing to the declared `timeout-minutes` and the workflow's own
header comment (a declared 63–125 min measured range under a 115-min cap is a cap defect), the second
by the longest step's name. A job whose longest step is checkout or a sequential upload is not doing
heavy compute.

**By-design durations are not defects.** Challenge-style jobs (a job whose name and step both say 2
hours) and monthly retrains belong in the list with `BY_DESIGN_KEEP`, so the reader sees the whole
population ranked rather than a list engineered to look actionable.

**Rank failures by `failure_pct × runs`, then pair every row with a verbatim log line.** The number
says where the waste is; only the line says why. Grep signatures fleet-wide first and count them per
workflow — measured on one estate: push race 625 lines, "rebase timed out" 83, `No module named`
1,296, HTTP 404 6,399, permission 79 — then read the concentration, not the total.

**One shared line means one class.** When the top of the failing table is dominated by
`failed to push some refs` / `ref-lock race` / `Push attempt N failed`, the repo has a commit-cadence
problem, not N independent workflow defects. The fix is a single helper migration (route bare
`git push` callers through the existing cadence-aware retry helper), and the worklist is
"workflows that push with no helper", filtered to active+scheduled. Count adopters too: `N using /
M bare` is what proves the helper is the house standard rather than your invention.

**Check the newest stored log before drafting any fix.** A workflow can carry a large historical
failure percentage and be green in its most recent run — measured here, a 68.75% rate over 52 runs
whose newest log ended `Pushed successfully on attempt 1`. Patch nothing on the rate alone; state
whether the defect is live or historical, and retract the earlier claim explicitly when it was made
from the aggregate.

## Skipped jobs: four classes, only one is a defect

A job at `conclusion: skipped` in one sampled run is not a defect. Read its **job-level `if:` as it
exists on the current branch** (`git show origin/main:<path>` — never from a local clone that may be
hundreds of thousands of commits ahead on a junk branch):

1. **Dispatch-only input** — `if: github.event.inputs.mode == 'x'`. Never true on a schedule. By design.
2. **Schedule-slot guard** — `if: github.event.schedule == '<exact cron>'`, or parsed fields
   (`needs.<resolver>.outputs.dow == '0' && ...hour == '6'`). The job runs on its own slot and is
   *supposed* to skip on every other run. By design.
3. **`always()` on a `needs:`-dependent job** — required so a skipped dependency does not suppress the
   job. By design.
4. **Cascade from a failed `needs:`** — the only real defect class. The upstream job failed (often at
   `Install dependencies`) and every dependent job reports skipped. Fix the dependency and the skips
   disappear; do not "fix" the skipped jobs.

A skip triage that returns mostly by-design is the correct answer, and the one or two cascades are the
work.

### The guard-misread trap

**A comment describing a previously-fixed guard is not evidence the current guard is dead.** Shape: the
workflow resolves the schedule through a shared `_schedule-fields` job and compares parsed `dow`/`hour`,
while a nearby comment records that the *old* raw-string comparison (`contains(schedule, '0 6 * * 0')`)
never matched the shifted cron. Reading the comment as the current condition yields a confident
`DEAD_GUARD_DEFECT` verdict on a correct guard — and a subagent given that comment plus a skipped job
in one sample will assert exactly that. Confirm against the resolver on the current branch before
calling any guard dead; the honest classification is "the sampled run was not that slot".

## Verify a child's classification before publishing it

A subagent handed pasted evidence will produce precise-looking lines and still get one of ten wrong —
both observed error modes this session were of the form "the comment says the thing is broken" and
"the aggregate rate says the thing is broken", with the current file and the newest log refuting both.
Read the current file (or resolver) and the newest run/log for any item you intend to act on, then
publish the correction next to the finding.

## Quota-exhausted fallbacks that cost nothing

- `git show origin/main:<path>` — file contents on the branch.
- `git ls-remote origin main` — the remote tip sha (proof a push landed).
- `git rev-list --left-right --count HEAD...origin/main` — how far a local clone has drifted; a huge
  "ahead" count means the clone is junk and its YAML must not be read as current state.
- `gh api rate_limit` — still free when core is exhausted; read `graphql.remaining` separately, since
  the two budgets are independent.
- Local corpus files (`INDEX.json`, `runs/`, `WORKFLOWS/`) — the whole job-level and log analysis above.
