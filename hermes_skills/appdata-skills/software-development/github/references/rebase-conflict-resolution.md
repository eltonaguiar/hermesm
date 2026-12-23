# Rebase conflict resolution (incl. resuming a dead rebase)

Manual conflict resolution during a `git rebase` — including finishing a rebase a
subagent died inside — and the cases where the right answer is to DROP a side's
changes rather than merge them.

## Resume a dead/interrupted rebase — read git state first

Before re-running any side effect (rebase --continue, push, add), reconstruct what
the interrupted worker actually did:

- `git status --short --branch` — shows `(no branch)` detached HEAD mid-rebase,
  and whether files are staged (`M` in column 1) or not. A timed-out `git add`
  often *did* stage its files before the timeout (Windows CRLF-conversion
  warnings make add slow but the add lands) — check the columns, don't re-add
  blindly.
- `.git/index.lock` — stale lock means a prior git command was killed mid-write;
  remove it only after confirming no git process is live.
- `git rebase --show-current-patch` — which commit is being applied; the commit
  subject tells you whose changes the conflicts belong to.
- `git diff --name-only --diff-filter=U` — the unmerged files. This is the
  authoritative conflict list; `git status` also shows them.
- Verify with `git diff --cached --check` and a marker scan after resolving.

## Conflict markers: match the prefix, never the label

The label after `<<<<<<<` varies: `HEAD` in a normal merge/checkout,
`ours`/`theirs` after `git checkout --conflict=merge` (or during cherry-pick
rebase), or a branch name. A script that searches for the literal `<<<<<<< HEAD`
silently matches nothing and leaves the file unresolved. Always match the bare
prefix `<<<<<<<` / `=======` / `>>>>>>>` and treat the label as opaque.

Auto-resolution by block requires tracking indices, not popping: find `<<<<<<<`,
keep lines until `=======`, skip until `>>>>>>>`, skip the closer — never mutate an
output list based on `[-1]`, which deletes the wrong line.

## When a stale PR hits a redesigned file: supersession beats merging

If the trunk has rewritten the conflicted file since the PR branched, the PR's
defunct may already be implemented (differently) on main. Before merging both
sides by hand, decide which side is authoritative for EACH conflict:

- Scan main for the PR's *intent*, not its text: the same capability under a new
  name (a panel-fallback loop, a larger sample default, a renamed metric) means
  the PR's version is obsolete there.
- Resolve those hunks to HEAD (main's side) and keep only the PR's genuinely-new
  files/capabilities (new docs, new features, separate concerns). Forcing the old
  design back in regresses main.
- Do not blanket-pick either side: the PR may carry real additive value in files
  that did not conflict (verify with `git diff --name-status origin/main...HEAD`
  for the PR's total footprint).
- This is a *decision*, not a mechanical merge — if the PR's core change is fully
  superseded, the honest outcome may be dropping that commit from the rebase
  (`git rebase --skip`) while keeping the rest.

## After resolving

- `git add` each resolved file, then `GIT_EDITOR=true git rebase --continue`
  (a non-editor env blocks the commit-message editor). Expect the rebase to
  resurface conflicts on LATER commits of the same PR — resolve iteratively.
- Re-run any generator/readiness checks the repo gates on (`python
  tools/gen_readiness.py --check` style) before pushing, and verify the artifact
  is byte-identical to a fresh render.
- Push with `--force-with-lease` only when authorized for that branch (delegated
  rebase work usually is); after pushing, confirm the PR head moved with
  `gh pr view <n> --json headRefOid,mergeable,mergeStateStatus` — `UNKNOWN` for
  a few reads is GitHub recomputing, not a conflict.
