# Pending runs cancelled by their own schedule, and stale audit premises

Two failure modes that make a repair look impossible: the job that would fix things never runs,
and the fix you were told to write is for a defect that no longer exists.

## 1. A scheduled job whose queue wait exceeds its own interval can never run

**Signature (all three together):**

- `conclusion: cancelled`
- `/actions/runs/{id}/jobs` returns an **empty array** — nothing ever started, so there is no log to read
- `created_at -> updated_at` spans almost exactly one cron interval (~60 min for an hourly job)

**Mechanism.** GitHub keeps ONE pending run per concurrency group. When the next scheduled trigger
queues into that same group, the older **pending** run is cancelled. This happens even with
`cancel-in-progress: false` — that flag governs runs already *in progress*, not the pending slot. So a
job that waits longer than its own interval is cancelled and re-queued forever, and a saturated runner
pool is enough to trigger it.

```bash
gh api "repos/$R/actions/runs/$ID" --jq '.conclusion, .created_at, .updated_at'
gh api "repos/$R/actions/runs/$ID/jobs" --jq '.jobs | length'      # 0 => never started
```

Measured shape: four of six scheduled runs of one hourly workflow were `cancelled` with zero jobs —
created 17:58:18Z and updated 18:58:12Z, and the one before created 16:58:10Z and updated 17:58:19Z.
`cancel-in-progress` was already `false`, so tuning concurrency was a dead end.

**Why it matters beyond the one job.** A guard goes red on a data condition and the workflow that
*remediates* it is the starved one, so its `... --apply` step never runs. The guard re-reports the same
finding on every tick, and the obvious move — re-diagnose the data — is wasted work. Prove the
remediation executed before touching what it was meant to fix.

**Fix.** Take the job off the saturated pool when it is small and CPU-only (`runs-on: ubuntu-latest`
instead of a shared self-hosted label), or widen its interval so the wait cannot exceed it. Concurrency
settings cannot fix this class.

**Verify with a job, not a status.** Dispatch it and require a job row carrying a real `started_at`.
A run that is merely no longer `cancelled` proves nothing: a dispatched run can sit `pending` with zero
jobs for many minutes, so treat "not started yet" as unproven rather than fixed.

## 2. An audit's action list is stale by the time you implement it

An audit report is a snapshot. Between writing it and acting on it:

- the PR it names as "the fix, ordered wrong" may already be merged — check `state` before rebuilding it;
- the class it targeted may have healed, so the affected workflows are green on their newest run;
- a log from a few hours ago can describe a defect `main` no longer has, the classic being an
  unsatisfiable dependency pin that upstream relaxed, where the failure list still shows red while the
  newest CI run is green.

Before writing any fix the plan was based on: re-read the file on `main`, take the newest run per
affected workflow, and re-confirm the log line still reproduces. Report "premise gone" as a result —
implementing a fix for a healed defect creates churn and a false history of repair.

The same discipline applies in reverse: a green run is not proof a fix landed, and a red row in a
failure list is not proof the defect is open. Both need the newest run for that exact workflow.
