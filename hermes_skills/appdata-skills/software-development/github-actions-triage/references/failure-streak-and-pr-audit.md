# Failure streaks, per-workflow health, and the open-PR audit

Recipes for "which workflow is actually red, and what is blocking the open PRs" — the audit an operator
asks for when a repo has dozens of workflows and one long-lived PR.

## 1. Streaks must be computed per workflow, never from one global run window

A newest-N-runs window (`/actions/runs?per_page=100`) is dominated by the chatty workflows. Zero failures
in that window does NOT mean zero live streaks: a sparsely-scheduled workflow can carry a failure that
sits outside the window with nothing green since.

```bash
# window view (censored — use only for the "anything red right now?" glance)
gh api "repos/$REPO/actions/runs?per_page=100" --jq '.workflow_runs[] | "\(.created_at) \(.name) \(.conclusion) \(.head_sha[0:7])"'

# per-workflow truth (do this for every workflow that appears in the failure list)
gh run list -R $REPO --workflow "<name>" --limit 10 \
  --json conclusion,headSha,createdAt --jq '.[] | "\(.createdAt) \(.conclusion) \(.headSha[0:7])"'
```

Streak rule: walk the workflow's own runs newest-first, increment on `failure`, stop at the first
`success`/`cancelled`/`skipped`/`timed_out`/`neutral`/`stale`; skip `null` conclusions (queued/in-flight)
without breaking the streak. The **first failing sha** is the OLDEST run still inside the streak, not the
newest one — that is the commit that introduced the break.

Seed the per-workflow sweep from `?status=failure&per_page=20` rather than the window, so a workflow whose
failures are older than the window still gets profiled.

## 2. Failing step, not just failing workflow

```bash
gh api "repos/$REPO/actions/runs/<run_id>/jobs" \
  --jq '.jobs[] | select(.conclusion=="failure") | {name, step: ([.steps[] | select(.conclusion=="failure") | .name] | first)}'
```

Report `job` + `step` together. "CI Tests failed" is not actionable; "job `hc-parity`, step *Run HC parity test*" is.

## 3. PR audit fields and the `UNKNOWN` trap

```bash
gh pr list -R $REPO --state open --json number,title,createdAt,mergeable,mergeStateStatus,\
reviewDecision,author,headRefName,isDraft,statusCheckRollup,additions,deletions,changedFiles
```

- `mergeable` is computed lazily and commonly returns `"UNKNOWN"` on the first query after activity.
  Re-query the single PR a few seconds later (`gh pr view <n> --json mergeable,mergeStateStatus`) and use
  that value before publishing — shipping `UNKNOWN` when the answer is `MERGEABLE` is a false report.
- Aggregate `statusCheckRollup` by `conclusion` (`SUCCESS`/`FAILURE`/`SKIPPED`, plus `PENDING`/`QUEUED`/
  `IN_PROGRESS` folded into one pending bucket) and list the names behind `FAILURE` — "CI is red" without
  the check name is not reviewable.
- `mergeStateStatus: UNSTABLE` with `mergeable: MERGEABLE` means one check red, merge still possible —
  that combination is the common "one blocked PR" state, not a broken PR.

## 4. Name both a blast-radius ranking and a fix-first pick — they are different questions

Rank by blast radius (what breaks if it stays red): merge-gating suites first, then anything that publishes
to a public surface, then narrow guards. Then name **fix first** by unblock value, which can be a low-ranked
workflow — e.g. a narrow protected-path guard is the only red check on the only open PR, while the
merge-gating suite is greener and bigger. Say explicitly why the two differ; collapsing them into one list
is what makes the recommendation useless.

## 5. "Live differs from the committed file" is a hypothesis, not a finding

For a static site, compare live bytes to **origin/main** (`raw.githubusercontent.com/<repo>/main/<path>`),
not to the local working tree. Then classify each diff:

| Diff | Meaning | Verdict |
|---|---|---|
| live == main, local != main | peer WIP in a shared clone | not a defect |
| live != main, diff is build-injected markup (banner, badge) | build step transforms the file | not a defect |
| live != main, diff is a recomputed counter (age/days/refresh stamp) | recomputed at build or load | not a defect |
| live != main, content/number differs | real drift or stale deploy | report it |

Check the deploy run for the head sha before calling anything stale — a `pages`/deploy run that succeeded on
main's head while live still differs points at a build-time transform, not a lag.

## 6. Deliverable shape

Write one JSON artifact with three blocks (`step_1_workflow_streaks`, `step_1b_per_workflow_history`,
`step_2_open_prs`) plus `verdict` and `fix_first`, then re-open the file and assert the counts you claim
(runs, workflows, profiles, PRs) so the numbers in the reply are parsed from the artifact, not remembered.
Read-only: no re-runs, no comments, no pushes unless the task body says otherwise.
