# Branch-corrected census, and why "findings" are not failures

Use when you must answer "what is actually red?" for a repo with hundreds of cron-driven workflows, when a
tracker/DB already records conclusions, or when someone hands you a findings table and expects a fix queue.
Stored conclusions are usually a mixture of branches and a mixture of log noise.

## 1. Census by branch, never by "latest conclusion"

A runs table with no branch column (or any query that sorts by `created_at desc` and takes the first row) lets
a PR-branch run outrank a `main` run. Re-query per workflow, on the branch that matters:

```bash
gh api repos/OWNER/REPO/actions/workflows/<file>.yml/runs?branch=main&per_page=1 \
  --jq '.workflow_runs[0] | [.id,.status,.conclusion,.created_at,.event] | @tsv'
```

- One call per workflow. With 6 concurrent workers, ~430 workflows finish in ~35 s. Do it; never infer main's
  health from a sample.
- Record `head_branch` (`gh api .../actions/runs/<id> --jq .head_branch`) before attributing a failure to main.
  A red `push`-event run on `fix/some-branch` is not main's problem.
- Expect large corrections both ways: "red" workflows that are green on main, and a red `ci-tests` that exists
  only on a Dependabot branch. Quote the branch beside every number.
- Classify the remainder explicitly: success / failure / cancelled / in_progress / pending / skipped /
  never-ran-on-main. "Never ran on main" is a first-class verdict — a guard wired only on a branch, or never
  wired, is a blind gate, not a green one.

## 2. Prove the code did not change under you

Before reporting per-job conclusions as current, check YAML drift against the collection time:

```bash
git clone --depth 1 --filter=blob:none --sparse <repo> wt
git -C wt sparse-checkout set .github/workflows
git -C wt fetch --deepen=300 --filter=blob:none origin main
git -C wt log --format=@@%cI --name-only -- .github/workflows   # newest commit per file
```

- A `--depth 1` clone makes every file look modified at HEAD (`--name-only` sees one commit only). Deepen
  before concluding "everything changed"; after deepening the honest answer is usually "0 files changed since
  the mining cut".
- Do not try to reproduce a tracker's `yaml_sha` by hashing the file — collectors normalize (parsed YAML, line
  endings, canonical dump). Use commit times, or compute your own hash for both sides.

## 3. Findings tables are a degradation census, not a failure list

A findings/mining table reports **text-pattern matches in logs**. Join every finding to the conclusion of its
run before counting:

```sql
select coalesce(r.conclusion,'(no run)') concl, count(*)
from findings f left join runs r on r.run_id = f.run_id group by 1;
```

In one estate 834 of 862 findings (97%) came from runs that concluded `success`, 298 of them labelled `high`.
A "high `module_not_found`" can be a caught `ImportError`; `http_401_403` can be an optional endpoint; a
`rate_limited` can be a 429 the code retried past. Verify against stored logs:

```bash
zcat <job>.log.gz | grep -c '##\[error\]'   # 0 in a green run that still prints 404/429 text
```

- Grade severity from the **containing step's** conclusion, not the category. `high` requires the emitting step
  to have failed, or the masked-failure shape (job success + step failure). Everything inside a successful step
  is `info` unless it is a documented silent-degradation class.
- Never convert a findings count into a backlog of "N problems to fix". The backlog is the failing workflows
  plus the never-run guards.

## 4. Masked failures are usually absent from the database

Check the schema before claiming a step-level audit:

```sql
select typeof(steps), count(*) from run_jobs group by 1;        -- '[]' for 100% of rows is common
select count(*) from run_jobs where masked_step_failures > 0;   -- a column present but never populated
```

If `steps` is empty everywhere, job-level conclusions cannot reveal a swallowed step: fetch
`/actions/runs/<id>/jobs` (one call per run) and inspect each job's `steps[].conclusion`. Report the set as
"run-green, not step-green"; do not upgrade a green run to "validated" on run data alone.

## 5. Root-cause discipline: an echoed script body is not an error

Job logs contain the heredoc/step script text **as data**; `##[error]` appears only when the step really
failed. A grep hit that quotes `::error::...` or `echo "..."` lines proves nothing.

1. Name the failing step from `/actions/runs/<id>/jobs` first.
2. Read that step's block in the run zip.
3. Confirm the suite actually ran (step headers, PASSED/FAILED lines) before accepting any "the run aborted
   early because a file was missing" theory.

A diagnosis that contradicts the log's own PASSED/FAILED lines is wrong even when confident. This is the most
common way a delegated analysis returns plausible and wrong.

## 6. Before fixing a red, check whether it is still red

A red conclusion is a snapshot of a tree that may no longer exist. Two local checks, both free:

```bash
git log -3 --format='%h %cI %s' -- tests/<failing_test>.py tools/<fix_target>.py
python -m pytest tests/<failing_test>.py -q
```

- A fix commit whose time is **after** the last completed run means the red is stale. `%cI` prints the
  author's UTC offset (`16:12:51-05:00`) while run `created_at` is UTC (`21:12:51Z`) — compare after
  converting, or a commit lands "5 hours before" the run that it actually follows.
- The last completed run is the newest one with a conclusion, not the newest run: a repo that queues runs can
  have six `pending` runs and a verdict two hours old.

## 7. A red PR is not necessarily a broken PR

When a PR's only red is the test job, decide ancestry before reading its diff:

```bash
git fetch --filter=blob:none origin <pr-branch>
git merge-base --is-ancestor <fix-sha> FETCH_HEAD    # rc 1 = the fix is NOT in the PR
git log --oneline FETCH_HEAD..origin/main | wc -l     # how far behind
```

A branch that is 100+ commits behind carries the old failing suite and nothing else, so its red says nothing
about its own change. The unblock is a merge, not a code change:

1. Merge main into the PR branch (merge, not rebase, when the branch is shared — no history rewrite).
2. Expect the conflict in whatever the fix already touched; take the PR's version only when the PR's own tests
   assert the new behaviour, otherwise keep main's. State the rule you used in the merge message.
3. Re-run the PR's own tests plus the previously-failing tests on the merged tree, and quote the count.
4. Push the merge commit to the PR branch; the new head gets the first meaningful CI verdict.

Fetched history must be deep enough to contain the common ancestor: with `--depth 1` the merge fails as
"refusing to merge unrelated histories", which is a fetch-depth artifact, not a fork.

## 8. Burst quota math

REST core is 5,000/hour **per PAT, shared by every worker, subagent and cron using that token**.

- 430 branch-corrected calls = 8% of the bucket in 35 s.
- A fan-out of 16 workers plus 4 subagents drains it; at 0 every REST call 403s for the remaining hour and
  workers burn wall clock retrying.
- GraphQL is a separate bucket (check state: ~1 point per commit). Move read-only work to GraphQL or to stored
  artifacts instead of waiting.
- `gh api rate_limit` is free: check before and after a sweep. Census first, then fetch details only for the
  failures.
