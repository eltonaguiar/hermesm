# Throughput and window defects

Why a "green" CI can be green over nothing, and how to measure it instead of trusting it.
Measured on a monorepo with ~43 workflows writing to `main` (2026-12).

## 1. Throughput yardstick: commits per CI-run-duration

Compute `commits_per_hour × run_duration_hours`. Above **1.0**, the suite cannot gate: by the
time a run finishes, the tree it checked out is already history.

Measured case: 600 commits/24 h, peak **128/h** (0.5 min apart), 68.5 % of them from
`github-actions[bot]`; `ci-tests` duration 8.3 min → **~16 commits land per run**. Queue wait then
correlates with the verdict almost perfectly: of 100 timed runs, all 28 that waited >1 min failed,
versus 19 % failure for immediate starts. Queue time predicted the outcome better than anything
inside the run.

Publish `commits per run duration` as a health metric. When it exceeds 1, stop calling the
triggered suite a gate and gate nightly against a frozen tip.

## 2. Count-based scans collapse on high-volume streams

`per_page=100` × 4 pages looks like "400 runs", but at 240–400 runs/hour that is a **1.66-hour
window**. Any threshold expressed in 30/90/60 minutes is then unreachable by construction: a
90-minute bucket only fires for runs created in the first 9 minutes of the window. An audit that
reports `queued_stuck: []` under those settings is the *expected* output, not a clean bill.

Fix: scan by `created_at` (`since=T-24h`), assert `window ≥ 3 × largest threshold`, and print the
measured span and run rate in the artifact so a reader can judge the sample.

## 3. Cancelled is not failed, and zero jobs is its own class

Filter `conclusion == cancelled` and then check `len(jobs) == 0`. A zero-job cancellation tested
**nothing**: no run ever evaluated that tree. Measured rate: 10 of 100 `main` runs, each followed
by the next push within 0.1–10.2 min. A workflow can declare `cancel-in-progress: ${{ event_name
== 'pull_request' }}` and still lose queued push runs — the declaration is not the behaviour, so
measure it and compare against the workflow's own comment.

## 4. Rank by "failing AND cannot notify"

Cumulative failure counts lie twice: they are dominated by historical run-storms from triggers that
no longer exist, and they say nothing about whether anyone would find out. Scan each failing
workflow's YAML for any notification step (mail/slack/discord/webhook/create-issue/telegram).
Measured: six of the seven most-failing workflows had **no** notification path, and four were
scheduled — a dead hourly job would be invisible indefinitely.

Also separate *failing* from *failing recently*: one workflow's 44 cumulative failures were followed
by 40/40 green runs.

## 5. Failure logs may carry no diagnosis

Sampled 10 failing workflows, one each: **5 had no message beyond `##[error]Process completed with
exit code N`**. Two were push races (`failed to push some refs`, one burning a 600 s retry budget),
one was a genuine data failure, one an assertion, one a 2.36 MB log where the real failure was
buried. A 37-byte failed log is a defect in itself: the run failed without leaving evidence.
Recommend one `::error::` line naming the reason per failing step.

## 6. Coverage of the code that decides the verdict

Read the coverage table out of the green run's own log, not from a badge. Measured: the gate module
that caps promotion was **13 %** covered with its decision lines inside the uncovered range; the
artifact builder feeding it was **0 %**; three of four promotion-gate modules were 0 %. A green run
that barely touches the gate is evidence about the tests, not about the gate.

## 7. Quarantine lists hide the tests they claim to watch

A workflow that deselects N tests and then runs a "non-blocking visibility" pass over the same ids
can execute **zero** of them: if the suite is payload-gated (`module-level pytest.skip` because a
gitignored data file is always absent in CI), the ids are uncollectable, the runnable list is empty,
and the step exits 0 after printing notices. Measured: 87 deselected, 73 listed, 70 uncollectable,
**0 executed**, no `::warning`. Print the executed count, and raise the empty case to a warning.

## 8. Check prior art before filing

Large repos accumulate `reports/GHA_*.md`. Two push-race findings from an earlier pass had already
been fixed (a missing `--autostash`, and a cron-gated step whose cron did not exist) — the residual
failures were *post-fix*. Read the reports directory first; then verify the fix by reading the file
today (grep for the flag / the cron) rather than trusting the report's date.

A useful corollary: when a retry helper grows to hundreds of lines citing many run ids and a dozen
commits in a week, treat its *size* as the metric. That is a mitigation stack around a throughput
problem, and the throughput fix is the only one that shortens it.
