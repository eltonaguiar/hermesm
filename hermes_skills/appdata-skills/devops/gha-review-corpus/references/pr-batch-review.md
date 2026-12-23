# Reviewing a batch of open PRs

Use when the user says "we have N PRs, review each one" on a busy repo. The output is one verdict per PR
plus a queue-level finding, and the queue-level finding is usually the more useful half.

## 1. Enumerate and capture state before dispatching

```bash
gh pr list --repo OWNER/REPO --state open --limit 40 \
  --json number,title,author,createdAt,changedFiles,additions,deletions,mergeable,statusCheckRollup
```

Then, per PR, resolve mergeability honestly (the list value is lazy):

```bash
for i in 1 2 3; do
  gh pr view <n> --repo OWNER/REPO --json mergeable,mergeStateStatus,headRefOid
  # break when mergeable != UNKNOWN
  sleep 3
done
```

Record `ok`/`fail` check counts and the failing check NAMES (`test (3.11)`, `actionlint`, `guard`). Count
PRs with **zero** checks — those have never been CI-evaluated at all and need that stated in the verdict.

Compute age (`createdAt` → now) and bucket by mergeability. If old PRs are all `CONFLICTING`, that is the
headline: the queue is a rebase backlog, not a review backlog.

## 1b. Measure what each conflict actually costs, and distrust the flag in both directions

A `CONFLICTING` badge does not say how hard the rebase is. Get the merge base from the API, then let
`merge-tree` name the conflicting paths — this works on a shallow clone because nothing needs local history:

```bash
head=$(gh api repos/R/pulls/<n> --jq .head.sha)
mb=$(gh api repos/R/compare/main...$head --jq '.merge_base_commit.sha')   # also gives ahead_by/behind_by
git fetch --depth=1 origin "$mb:refs/x/mb$n" "$head:refs/x/h$n"
git merge-tree --write-tree --merge-base=$mb refs/x/h$n origin/main        # rc 1 = conflicts, paths listed
```

Group the result into a rebase-cost table instead of a wall of red: **1-2 conflicting files is minutes of work** (five
of twelve PRs measured), while **21-28 files across workflow YAMLs is a rewrite** the author has to re-apply. That
distinction is what turns "12 of 17 are DIRTY" — true and useless — into an ordered work list.

Check `ahead_by`/`behind_by` in the same compare call. A PR **1-4 commits ahead of a main 450-14,048 commits further
on** is the normal shape on a repo taking ~19 commits per 44 minutes; nothing about the diff makes it unmergeable, the
base moved under it.

**The flag can be stale, so verify rather than "correct".** One PR was marked `CONFLICTING`/`DIRTY` on every query
while a three-way merge of its head against the live `origin/main`, using the API's own merge base, produced a clean
tree (exit 0). Re-fetch `origin/main` at full depth before concluding either way, and when the tree merges cleanly,
report the discrepancy ("GitHub says DIRTY; the trees merge; a re-push forces recomputation") rather than silently
overriding the badge. My merge-tree agreed with GitHub on a different PR's single-file conflict in the same batch,
which is what made the one discrepancy trustworthy — check that your method agrees on a known conflict first.

## 1c. Read the per-file diffstat before reading any diff

`additions`/`deletions` on a PR are dominated by regenerated artifacts, and the review surface is what remains:

```bash
gh api repos/R/pulls/<n>/files?per_page=100 --jq '.[] | "+\(.additions)/-\(.deletions) \(.filename)"'
```

Measured examples: a **3,655,539/-3,427,353** PR whose diff was ~99.99 % three regenerated data files
(`all_trades.json`, `strategies_hub.json`, `all_trades.csv`) around a small cluster-key fix; and a **+5,699** PR that
was **5,350 lines of one committed JSON report**, with the real change one import line and a 211-line tool. Both are
`NEEDS_CHANGES` (split the artifact out), and neither is reviewable as a diff. State the reviewable core and its
size, not the headline stat.

## 2. Split by theme and risk, not by count

Group PRs so each child sees a coherent class, and put the riskiest together:

- the largest diffs (tens of thousands of deletions) in one child — the question there is *what* is being
  deleted and whether anything still reads it, not whether a hunk is pretty;
- a tooling cluster (log collection / tracker / caching) in one child, so it can judge whether one fix
  covers the class or only its instance;
- a scheduling cluster (cron, timeouts, concurrency) in one child — cadence changes need a consistency
  check across files;
- the deploy/payload path in its own child, because a mistake there takes the site down.

Cap at `delegation.max_concurrent_children` (10). Six children is a good shape for ~17 small PRs.

## 3. What every child must be told

Repeat in each context string (children share nothing):

- repo slug, and **review only** — no push, no merge, no PR comment, no working-tree edit;
- that peer agents commit to main continuously, so a PR may be superseded — check it;
- the method: `gh pr view --json ...` → `gh pr diff <n> --name-only` → read the riskiest files → compare
  against main → list failing checks;
- a diff-reading budget (~600 lines per PR) so the child summarises by path/stat instead of dumping;
- the verdict vocabulary: `MERGE` / `NEEDS_CHANGES` / `CLOSE` / `HOLD`, plus `blocked-by-rebase` for
  conflicted ones;
- the output contract: one markdown file per PR at an absolute path with a forward-slash Windows path,
  plus a shallow JSON object as the final answer (number, verdict, summary and at most three extra keys).

A shallow `output_schema` matters: verbose per-item JSON truncates on free tiers. If a child must return
per-item detail, ask for one pipe-delimited line per item.

## 4. Parent-side work while children run (do not idle)

- **Main-side control for test failures**: `gh run list -R R --workflow ci-tests.yml --branch main`, so
  you can say whether a PR's red is its own or inherited.
- **Ground truth for the contested premise**: for any PR asserting "key X is invalid", find the repo's own
  guard (a lint config exemption plus a contract test) and read the failing job log — `gh run view <id>
  --log-failed` where `<id>` comes from the check's `details_url`. Assertions in the job body are the
  refutation; the check annotation is typically just `Process completed with exit code 1`.
- **Set churn**: re-list PRs near the end. Closed-mid-review and newly-opened PRs both happen; steer the
  owning child (`delegate_task action=steer`) with the new numbers instead of spawning another wave.

## 5. Verify before you repeat a child's claim

Child summaries are self-reports. Two cheap checks catch most errors:

- re-run the mergeable probe yourself on 2-3 PRs the child called `CONFLICTING` — if the list endpoint said
  `UNKNOWN`, the child may have been right (lazy compute) and you should confirm, not contradict;
- spot-check one quoted file:line or diff hunk per child against `gh api repos/R/contents/<path>`;
- **re-check every `already_on_main` claim by reading the specific file for the specific construct.** In one
  six-child batch four children were wrong about whether their PR had landed, in both directions: two said "not
  merged" when main carried the change (`MAX_TOTAL_SECONDS: "600"` was already in the workflow), two said "merged"
  when the test file on main was a 72-byte stub with the function absent. A repo-status word is not evidence;
  `git show main:<path>` (or the contents API) for the changed line is.
- **Compare cadence, not just presence, before blessing a scheduling PR.** One PR "already on main" per its reviewer
  would in fact have set `41,11 * * * *` (48 runs/day) where main now carries `41 */2 * * *` (12/day) — merging it
  quadruples that workflow's frequency and undoes a cadence cut made after the PR opened. When a PR touches `cron:`,
  diff the exact expression against main and convert both to runs/day before writing the verdict.

Discard a child whose verdicts are uniform and templated across its whole slice — that is a sandbox with
no `gh` or no repo, not coverage.

## 6. Publishing shape

One table: PR, age, mergeability, checks (count + names), verdict, one-line reason. Above it, the queue
finding (how many can actually land, half-life, what to merge now). Below it, anything that needs an owner
decision rather than a review — merge policy, required-check badges, rebase responsibility.

Never state a verdict for a `CONFLICTING` PR without the `blocked-by-rebase` qualifier: the content verdict
is provisional by construction until the branch is rebuilt on main.
