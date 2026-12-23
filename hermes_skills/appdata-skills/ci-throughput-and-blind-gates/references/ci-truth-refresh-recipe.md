# CI/PR truth refresh — the routine

The recurring ask is "refresh the CI and open-PR state" for a busy repo. Same order every time; the artifact
is a JSON the next reader can diff, never a prose summary.

## 1. Runs window → per-workflow streaks

```
gh api repos/$R/actions/runs?per_page=60        # newest first, every ref
```

Group by `name` (workflow), sort each group newest-first, then walk backwards: `conclusion == failure`
increments the streak and remembers the run; the first `success | cancelled | skipped | timed_out | neutral`
stops it; `null` (in flight) is skipped, not counted. Record per workflow: `runs`, `streak`,
`first_failing_sha`, `first_failing_at`, `latest`, `latest_sha`. Cancelled **stops** a streak — say so, or a
2-failure streak reads as 3.

Also print `head_branch` per row before any claim about main: an unfiltered list is every ref.

## 2. Drill each open streak to a named test

```
gh api repos/$R/actions/workflows/<wf_id>/runs?per_page=5   # first failing sha/time per workflow
gh api repos/$R/actions/runs/<run_id>/jobs                  # which job, which step == failure
gh api repos/$R/actions/jobs/<job_id>/logs | grep -E "FAILED|AssertionError|::error::"
```

A step name is not a cause; the artifact must carry the failing test id and the assertion text. If the
step is "Run all tests (gating)", quote the pytest summary line too (`3 failed, 9411 passed, … in 349.78s`).

## 3. Open PRs, with the three false-reds ruled out

```
gh pr list --json number,title,headRefOid,mergeable,mergeStateStatus,isDraft,statusCheckRollup
```

For each PR: match every failing check's **run sha** to `headRefOid` (stale run), disambiguate same-named
checks by workflow (`actions/runs/<id>` → `workflow_name`), and compare the test file branch-vs-main when a
test is the blocker. Report `mergeable/mergeStateStatus` **with the caveat that `UNKNOWN` is GitHub still
computing** — it flips to MERGEABLE on a second read seconds later, so re-read once before publishing.

Falling back to REST when GraphQL errors is mandatory here, not optional: `gh pr list --json statusCheckRollup`
prints an **empty list** on a 502 from `api.github.com/graphql`, which reads as "zero open PRs". Confirm the count with
`gh api repos/$R/pulls?state=open&per_page=100`, then take per-PR check state from
`gh api repos/$R/commits/<head_sha>/check-runs?per_page=100` and the failing job's run id from its `details_url`
(`.../runs/<id>/job/<jid>`). `gh pr checks <n> --repo $R` lists every check with its own job URL — use it when two
checks share a name.

Fourth false-red to rule out with the other three: **argument-parse skew**. The workflow YAML comes from the base
branch while the script comes from the PR head, so a flag added on main fails every older branch with
`unrecognized arguments: --merge-base` and exit 2 even though that script's own self-tests passed in the same job.
Sweep all open heads (`contents/<path>?ref=<sha>`, test the flag and the byte size) and mark branches whose green is
stale evidence rather than healthy.

## 4. Deployment state (when the repo publishes a site)

```
gh api repos/$R/pages/builds/latest     # status, commit, created_at
gh api repos/$R/commits/main --jq '.sha'
```

Compare the build's commit to the head and state both: "green at <build sha>, head <head sha> untested /
not rebuilt". A `built` status for an older commit is a stale site, not a healthy one.

## 5. Artifact + verification

Write `docs/review_<date>/…json` with: `generated_utc`, window size + conclusions counter, the workflow table,
`open_streaks`, PR rows, deployment row, and a one-line `headline`. Then **re-parse the file and assert** the
counts you are about to quote (`len(table) == workflows`, `len(prs) == open PRs`, the streak number), and print
the sha256 prefix. An artifact nobody re-parsed is a draft.

## 6. Reply shape

Three lines: numbers (window / streaks / PRs), the single green-or-red verdict with its timestamp, then the
artifact path + sha and the card id. No preamble, no restating the ask.

## 7. Re-measure before repeating your own earlier verdict

A truth refresh runs every few hours on a repo other agents are actively fixing, so a finding from the previous
pass can already be closed. Re-query the branch and say plainly which earlier claims are now historical — a
"coverage floor reddens main" or "the lint gate is red" artifact that a peer has since fixed must be retracted in
the same breath as the new one, or the next reader inherits a stale blocker. Check the shape the fix takes: merged
PR titles that name your findings are the cheapest corroboration, and the current `gh run list --workflow X --branch
main` is the proof. Publish "1 red of N workflows left, and it is <test>" rather than a fresh pile of old findings.
