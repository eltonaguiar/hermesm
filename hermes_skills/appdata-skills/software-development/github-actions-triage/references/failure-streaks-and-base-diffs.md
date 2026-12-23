# Failure streaks, and guards that compare against the wrong base

## Computing a trustworthy "consecutive failures" table

1. `gh api "repos/$R/actions/runs?per_page=100"` returns newest first. Group by `.name`, sort each
group by `created_at` descending, and walk: `failure` increments the streak; `success` / `cancelled` /
`skipped` / `timed_out` stops it; runs with a null conclusion (queued/in progress) are skipped, not
counted.
2. **The window is the trap.** 100 runs across 80+ active workflows means most workflows appear once or
twice, and a quiet period yields "0 streaks" for all of them. That is a property of the sample, not of
health. Never publish a window-only table as the verdict.
3. Cross-check with the failure feed, then profile per workflow:

```bash
gh api "repos/$R/actions/runs?status=failure&per_page=20" --jq '.workflow_runs[] | "\(.created_at) \(.name) \(.head_sha[0:7])"'
gh run list -R $R --workflow "<exact workflow name>" --limit 10 \
  --json conclusion,headSha,createdAt
```

   The per-workflow history is what turns a closed streak into a live one: a workflow can have failed
   six times this morning and be green now, while another has a single failure nobody re-ran.
4. For each workflow report: `runs_read`, `streak`, `first_failing_sha` (the OLDEST run still inside
   the streak, not the newest), `first_failing_at`, `latest`, and the failing job + step taken from the
   most recent failing run's `actions/runs/<id>/jobs` (first job whose `conclusion == failure`, first
   step whose `conclusion == failure`).
5. Separate the two verdicts explicitly — "N workflows had failures, all closed" is a different claim
   from "one live streak". Rank fixes by blast radius (does it gate every merge? does it publish to a
   public surface?) but name the fix-first item by what is actually red NOW.

## Same job name in two workflows

`gh pr checks` prints one row per JOB, so two workflows that both define a job called `guard` render as
two identical-looking rows with different links. Resolve each one with
`gh api repos/$R/actions/jobs/<job_id> --jq .workflow_name` before reporting a PR as "guard fails" —
otherwise the passing row looks like it contradicts the failing one.

## Deletion guards that diff the base-branch tip (merge-base trap)

A guard that runs `git diff base..head` with `base = github.event.pull_request.base.sha` compares the PR
head against the base branch's CURRENT tip. On a branch that is hundreds of commits behind, every file
main added after the branch point is absent from head and is reported as "deleted" — even though the PR
removes nothing. Symptom shape: a large deletion list, none of which appears in the PR's own
`compare/main...head` file list.

Verify with a three-way existence check before believing either side:

```bash
gh api "repos/$R/compare/main...$HEAD" --jq '{status, ahead: .ahead_by, behind: .behind_by,
  merge_base: .merge_base_commit.sha, files: (.files|length),
  removed: [.files[]|select(.status=="removed")|.filename]}'
gh api "repos/$R/contents/<path>?ref=<merge_base>"   # expect 404 for a false positive
gh api "repos/$R/contents/<path>?ref=<guard base>"    # expect 200
gh api "repos/$R/contents/<path>?ref=<pr head>"       # expect 404
```

All three in the 404/200/404 pattern, for every flagged path, proves the PR deleted nothing.

Fix the guard, not the branch: resolve the merge base and diff from it.

```yaml
MB=$(gh api "repos/${GITHUB_REPOSITORY}/compare/${base}...${head}" --jq .merge_base_commit.sha)
base="$MB"
```

The compare API returns `merge_base_commit`, so this needs no deep fetch or full clone. The alternative
(merge the base branch into the PR) works but costs a conflict resolution on a stale branch. Escape-hatch
trailers such as `Protected-Delete: <path-or-glob>` exist to declare an intended deletion — using one to
silence a false positive asserts an intent the PR does not have, so do not recommend it for that.
