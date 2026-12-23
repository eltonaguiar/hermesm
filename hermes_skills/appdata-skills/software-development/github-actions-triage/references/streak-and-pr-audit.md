# Streak audit + open-PR review (the read-only reporting pass)

Use when the ask is "is CI healthy, and what should be fixed first" rather than "fix this red run".
Everything here is read-only: no re-runs, no comments, no merges unless explicitly asked.

## The streak trap: a global run window reports zero failures while a workflow is on a live streak

The runs endpoint returns the newest N runs **repo-wide**, so high-frequency workflows fill the
window and a workflow that failed an hour ago is simply absent. A 60-run window measured
53 success / 7 in flight / **0 failures** while per-workflow history showed a live failing streak.
Never answer "are there failing streaks" from one global list.

Two passes, both cheap:

```bash
# pass 1 - the window, for the per-workflow census
gh api "repos/$REPO/actions/runs?per_page=60" \
  --jq '.workflow_runs[] | [.name,.conclusion,.head_sha[0:7],.created_at] | @tsv'

# pass 2 - per-workflow history, for the actual streak
gh run list -R "$REPO" --workflow "<name>" --limit 15 \
  --json conclusion,headSha,createdAt,displayTitle
```

Career definition that survives review: walk that workflow's runs newest→oldest, increment while
`conclusion == failure`, stop at the first terminal non-failure (`success`, `cancelled`, `skipped`,
`timed_out`). Do **not** stop on `None`/queued — an in-flight run in the middle of a streak is not a
success. Record the earliest run still in the streak: that is the **first failing sha** and its
timestamp is the age of the defect.

Report both numbers separately or the reader cannot tell which they are getting:
`window_streak` (0 by construction in a healthy window) and `history_streak` (the real one).

## Failing step: the runs list does not carry it

`conclusion` per run says only that something failed. The step name lives in the jobs API:

```bash
gh api "repos/$REPO/actions/runs/$RUN_ID/jobs" \
  --jq '.jobs[] | select(.conclusion=="failure") |
        {job:.name, step:(.steps[]|select(.conclusion=="failure")|.name)}'
```

One call per failing run; cap at the distinct workflows you actually report (typically 5–8), not one
per run. A step named `Run all tests (gating — known-drift quarantined)` tells you the failure is a
single test inside an allowlist mechanism; quote the pytest summary line (`1 failed, 9217 passed`)
before recommending anything, because a 1-of-9,218 drift is a fixture bug, not a product break.

## Open-PR review: four fields, and one of them lies on first read

```bash
gh pr list -R "$REPO" --state open --limit 30 --json \
  number,title,createdAt,mergeable,mergeStateStatus,reviewDecision,isDraft,statusCheckRollup
```

- `mergeable` is computed lazily and returns `UNKNOWN` on the first call after a push. Re-query the
  single PR a few seconds later (`gh pr view N --json mergeable,mergeStateStatus`) before publishing
  `UNKNOWN` as the state — it usually resolves to `MERGEABLE`.
- `mergeStateStatus: UNSTABLE` + `mergeable: MERGEABLE` means "mergeable but a check is red". That
  combination is the actionable one; report the failing check by name from `statusCheckRollup`.
- `reviewDecision: ""` means no review has been requested/landed — not an approval.
- Derive `ci_red` from the rollup, not from the PR page: count `SUCCESS`/`FAILURE`/`SKIPPED` and name
  the failing contexts.

## Ranking vs "fix first" — answer one question explicitly

"Rank by blast radius" and "name the workflow to fix first" often disagree, and gluing them together
reads as a contradiction. Keep them as two fields and say which question each answers:

- **blast radius**: what breaks if it stays red (a merge-blocking test gate > a public dashboard
  deploy > a narrow guard). Frequency × gating power, not current redness.
- **fix first**: what to touch now. Usually the *only currently red* workflow even if its blast radius
  is small, because a stale red trains readers to ignore red — with the PR-blocking check named as the
  immediate follow-up when an open PR is waiting on it.

## Quota discipline when several agents audit the same repo

- Use the repo's own pull-ledger if one exists (`tools/gha_pull_ledger.py check|record|coverage`):
  record `kind`, a stable `key`, the **conclusion** (not "I called the endpoint"), and the REST cost.
  Four records covering census + runs + jobs + logs cost ~15 calls and stop the next agent repeating.
- Never write another agent's job-tracking SQLite file (`*_job_tracker.sqlite3`). Report in JSON under
  `docs/` and say in the report that the tracker was not opened.
- `gh run view --log-failed` is one call and gives the assertion; fetch it for the one run you quote,
  never for every failing run in a sweep.

## Output shape that survives review

```json
{"window":{"runs_sampled":60,"workflows_seen":57,"conclusions":{"success":53,"in_flight":7,"failure":0}},
 "per_workflow":[{"workflow":"...","runs":4,"streak":0,"first_failing_sha":null,"latest":"success"}],
 "history_profile":{"<workflow>":{"runs_read":15,"history_streak":1,"first_failing_sha":"abc1234","latest":"failure"}},
 "open_prs":[{"number":0,"age_days":0,"mergeable":"MERGEABLE","merge_state":"UNSTABLE","ci_red":true,"failing_checks":["guard"]}]}
```

State the window size and that low-frequency workflows appear once, so a streak is censored at the
window — otherwise a 0 looks like proof of health when it is only proof of sampling.
