# Stacked-PR merge planning

## When to Use

- Sequencing a backlog of PRs where some are stacked (one PR's base branch is
  another PR's head) and the operator needs a checkable merge order.
- Predicting which files will conflict before running merges/rebases.
- Deciding which of two overlapping PRs is dead and which is live.

Procedure for turning a backlog of stacked PRs into a checkable merge order, plus
measuring which files conflict at each step. The `pr_merge_plan.py` tool
implements the graph half; the recipe is what matters.

## Build the dependency graph from base shas, not titles

A child PR's `baseRefName` equals its parent's `headRefName`. Fetch base shas via
`gh pr view <n> --json baseRefName,headRefName` and compare them directly. Chains
emerge: if PR C's base == PR B's head and B's base == A's head, the order is
A → B → C (each verified by sha, not by title similarity).

- Roots = PRs whose base is `main` (or the trunk).
- A stacked child can read `MERGEABLE` while its diff is relative to an unmerged
  branch — GitHub's mergeable flag does not validate the parent has landed.
- Never merge a child before its parent; after the parent lands, the child
  needs a rebase before its green checks mean anything.
- **Do the base==head test before calling anything a duplicate or an overlap.** A file shared by two PRs is
  usually stack inheritance, not duplicated work. Measured: two PRs sharing three files looked like "the same
  fix twice" until their bases showed one was the other's child; a real duplicate pair elsewhere had
  *different* bases and 39 shared workflow files. Publish the correction loudly when an earlier note called
  them duplicates.

## Measure conflicts with merge-tree instead of predicting them from hunks

Ground truth costs less than the prediction machinery:

```
git -C <existing-clone> fetch origin main --no-tags
git -C <existing-clone> fetch origin refs/pull/<n>/head:refs/remotes/pr/<n>   # per PR; the bulk refspec times out
git -C <existing-clone> merge-tree --write-tree --name-only <trunk-sha> <pr-head>
#   exit 0  -> clean, printed line 1 is the merged tree oid
#   exit 1  -> conflicts; the remaining lines are the conflicted paths
```

- Filter output lines that start with `Auto-merging`, `CONFLICT`, `warning:` — they are messages, not paths;
  count the rest. A first pass that skipped only `CONFLICT` inflated one case to 57 files when the real
  conflicted set was 19.
- Run it against a fixed trunk sha and print that sha in the report: the clean list is a snapshot and decays
  as the trunk moves (measured: the trunk advanced twice during one backlog review), so re-run after each
  merge rather than reusing the table.
- Hunk-overlap prediction (`@@` new-side ranges) is still useful to *explain* a conflict and to plan a
  rebase, but it is no longer the primary evidence. A scratch-clone `git rebase` simulation remains the
  most fragile option on Windows (dirty tree, case-ghost paths) and merge-tree replaces it.

## Read the conflict set for what kind of work it demands

- **A generated artifact conflicted in every PR of a chain is a regeneration step, not a resolution.**
  A hub/dashboard JSON conflicted identically across four stacked PRs: land them in stack order and re-run
  the generator, never hand-resolve a six-figure-row JSON.
- **One conflicted workflow/config file is a rebase, not a design problem** — say so instead of escalating.
- **A large conflict set on a sibling branch means the branch is dead, not that it needs care.** When two
  branches carry the same theme, the one that merges clean against the current trunk is the live one; close
  the other. Measure both before choosing — "19 conflicted workflow files vs clean" is a decision, while
  "they look similar" is not.

## When the red check is the guard's own bug

A deletion guard (protected-path check, "files must not vanish" lint) is usually written as
`git diff --name-status -M --diff-filter=D <base> <head>`. That is **two-dot** semantics, and on a diverged
base it answers a different question than the PR: every path the trunk added after the fork point is present
in `base` and absent in `head`, so it lists as a deletion the PR never made.

Discriminate in three cheap reads before touching the branch:

```
gh api repos/O/R/compare/<base>...<head>          # status, ahead_by, behind_by, merge_base_commit
#   -> files[].status == "removed" is empty for a three-dot comparison that the guard calls a deletion
gh api repos/O/R/compare/<merge_base>...<head>    # the PR's own diff; removals here are real
git log <base>..<head> -- <path>                  # empty => no commit on the branch touched that path
git merge-base --is-ancestor <base> <head>        # non-zero => base is not an ancestor, so two-dot is wrong
```

- `pulls/<n>.base.sha` is a moving target (the base branch's head at the time), which is exactly why it can
  stop being an ancestor. `behind_by` in `23`/`9` style is the tell that the base has drifted.
- A shallow clone cannot answer `git merge-base`; that is a limitation of the checkout, not evidence of
  unrelated histories — deepen, or read `merge_base_commit` from the compare payload.
- Say what the fix belongs in the guard, not in the PR: diff from `git merge-base <base> <head>`, and when
  the merge base cannot be resolved (shallow CI checkout, rewritten history) take the guard's existing
  undecidable-range path ("skipped -- <reason>", exit 0) instead of failing the PR. Tests that keep the
  guard honest: a path the trunk added after the fork point must yield zero violations, a real PR deletion
  must still yield one, and a missing merge base must skip.
- Withdraw earlier advice loudly. "Restore the file or declare `Protected-Delete:`" makes the author
  document a deletion that never happened, and it hides a guard defect behind two hand-written trailers.

## Emit the topological order

Kahn-style: repeatedly take a PR whose parents are all done. If a cycle appears,
the graph is malformed — stop. Preserve any independent sequences as sub-orders;
interleavings of independent chains are fine.

## Validate an order

Fail with a reason when:

- a child appears before its parent (dependency violation — name the pair);
- the same PR's change is applied twice (check for byte-identical patches on
  the same file between INDEPENDENT PRs; stacked pairs sharing files are not
  double-applies and must not be flagged).

## Report shape

Per PR: `#n`, head sha (7), clean/conflict + conflicted paths, `behind_by`, mergeable state. Then the
measured counts (`7 clean / 6 conflicted of 13`), the decisive pairs with their evidence, and an action
list that separates (a) close, (b) merge in order now, (c) rebase then regenerate. State the trunk sha the
answer was measured against, and that the answer super­sedes any earlier note based on filename overlap
or commit counts alone.
