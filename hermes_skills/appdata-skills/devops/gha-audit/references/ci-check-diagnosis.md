# CI Check & Failure-Notification Diagnosis

Diagnostic rules for deciding whether a GHA anomaly is real breakage or transient churn.

## Stuck / pending check detection
- A check that stays `IN_PROGRESS`/`pending` across **multiple separate polls** (roughly 2x its normal runtime) is almost certainly **stuck or queued**, not legitimately running. Do not keep loop-polling it.
- Record the run id and recommend re-triggering rather than waiting: push an empty commit or rebase the branch onto main to re-fire the job.
- GitHub's `POST /repos/{repo}/check-runs/{id}/rerequest` returns **HTTP 422** for runs that are not rerequestable. Do not retry it; verify state via `gh pr view --json mergeable,mergeStateStatus,statusCheckRollup` and move to a re-trigger plan.

## Failure-notification bursts vs real defects
- A burst of `[GITHUB FAILURE]` notification emails (e.g. a busy merge day) is usually **churn** from re-runs / notices, not evidence of active breakage.
- Before raising defect cards, correlate against live runs: query `gh api repos/{repo}/actions/runs?branch=main&per_page=30` and filter `conclusion==failure`. Zero failures on main = transient churn; downgrade the notifications.
- Only treat the burst as a real finding when the same workflow on main (or on the PR head) actually concludes with failure.
