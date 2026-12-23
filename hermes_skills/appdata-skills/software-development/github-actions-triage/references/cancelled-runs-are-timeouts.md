# `conclusion: cancelled` is usually the job's OWN `timeout-minutes` firing

Learned 2026-12-10 auditing an hourly workflow whose runs sat at 14 of its 15 allowed minutes.

## The misread that costs a tick

A cancelled run looks like a concurrency cancel. It is not, if the workflow says
`cancel-in-progress: false` and no sibling exists in the same group. Compare the job's
`started_at` to `completed_at`: if the delta equals `timeout-minutes` (to the second),
GitHub's runner killed the job and reported **`cancelled`**.

Example: job 02:34:25Z -> 02:49:28Z = 15m03s on `timeout-minutes: 15`, step 10/11 cancelled.

## Why it is worse than a red run

- `conclusion=cancelled` is invisible to `FailPct`, to `zero-job` guards, and to any check
  keyed on `failure`. The workflow can eat its ceiling every hour and never show up as red.
- The step that gets chopped is whichever is LAST, not whichever is slow. Put the
  user-visible publish/deploy before the commit/push, or it absorbs every overshoot.
- Steps before the kill still *succeed*: data writes and git commits land while the deploy
  silently does not. "Green steps, cancelled run" is the signature.

## Evidence to collect before filing

1. `gh api repos/{o}/{r}/actions/runs/{id}/jobs` — per-step `started_at`/`completed_at` and the
   one step marked `cancelled`.
2. Last 10 runs: `created_at -> updated_at` minutes. A median close to the cap (14.18 vs 15) plus
   several runs within a minute of it proves it is structural, not a flake.
3. The workflow file: `timeout-minutes` is a repo-owned number, and the `concurrency` block
   (`cancel-in-progress: false`) rules out the concurrency explanation.

## Fix order

1. Reorder so the external side effect (FTP deploy, publish, notify) happens before the long tail.
2. Raise `timeout-minutes` to 2x the observed median.
3. Only then attack the slow step itself.
