# Failure-streak and open-PR state audit (read-only)

Use when the ask is "check CI and the open PRs": per-workflow failure streaks, the sha that started each streak, and what state each open PR is in. Read-only — no re-runs, no comments, no merges, no push.

## Procedure

1. **Window pull** (one call, newest first):
   `gh api "repos/<owner>/<repo>/actions/runs?per_page=60"` → group by `name`. Record the conclusion tally.
2. **Per-workflow streak**: sort each workflow's runs newest → oldest; count consecutive `failure`; stop at the first `success`/`cancelled`/`skipped`/`timed_out`; skip `null` (in-flight) without counting or breaking. The **oldest run in the streak** is the "first failing sha" — report that, not the latest.
3. **Per-workflow history when the window is clean**: a 60-run window can hold zero failures while a low-frequency workflow is still red, so for every workflow that appears in `?status=failure&per_page=20`, pull `gh run list -R <repo> --workflow "<name>" --limit 10` and recompute the streak there. The window table alone is not the answer.
4. **Failing step**: for the newest failing run, `gh api repos/<repo>/actions/runs/<id>/jobs` and take the first step whose `conclusion == failure` per job. Job names + step names are what the operator acts on; "CI Tests failed" is not a finding.
5. **Open PRs**: `gh pr list --state open --json number,title,headRefName,headRefOid,createdAt,mergeable,mergeStateStatus,reviewDecision,changedFiles,additions,deletions,statusCheckRollup`. Compute success/failure/skipped counts and the red check names from `statusCheckRollup`.
6. **Artifact**: write `docs/review_<date>/gha_*.json` with `generated_utc`, `runs{window,workflows,conclusions,rule}`, `workflow_table`, `open_streaks`, `open_prs`, `summary`. Re-parse it and assert the counts match what you measured before claiming done.

## Rules that keep the numbers honest

- **Cancelled runs stop a streak.** Repos with `concurrency: cancel-in-progress` produce cancels on every superseded push; counting them as failures invents streaks.
- **A green run on a branch does not close a main-branch failure.** When the newest success is on a PR branch, re-query the workflow scoped to `?branch=main` before saying main recovered — else the report says "green" while main is red.
- **Unchanged PR head = the red check is stale, not new breakage.** Compare the PR's `headRefOid` with the sha of the failing run. If they match the previous audit's, say "still red, unchanged" and stop.
- **Two checks can share a job name.** One PR showed `guard` twice — one failing (protected-path workflow) and one passing (filename-guard workflow). Always report the workflow alongside the check/job name.
- **Failures on a stale branch are not new defects.** If the same step fails on an old PR branch and a newer branch of the same work is green, the PR is stale, not broken; state which branch carries the fix.
- **Zero failures in the window is a valid finding.** Say "0 failures → 0 open streaks" plus the closing sha of the last streak, rather than inventing work.

## PR check semantics worth stating

- `mergeable: UNKNOWN` / `mergeStateStatus: UNKNOWN` is GitHub recomputing after a push — re-query once before reporting it as unknown; the real value is usually `MERGEABLE` + `UNSTABLE` (red check) or `CLEAN`.
- `UNSTABLE` means "mergeable but a check failed"; `CLEAN` means all required checks passed. Report both the check tally and the state word — a PR with 13 passing checks and `UNSTABLE` is not "broken".
- A step that fails on both matrix legs of the same job failed twice for one cause; report legs as evidence, not as two failures.

## Reporting contract

- ≤3 lines, numbers first: window/run counts, the streak with its first failing sha and failing step, then the PR table, then artifact path + sha + "reparse-verified".
- Never report a workflow as failing without the step that failed, and never report a PR as broken without saying whether its head moved.
- Finish with what you did NOT do when it matters: "nothing pushed", "no re-runs".
