# Git worktree and unique-commit cleanup

Cleaning a home folder that doubled as a git checkout: dozens of `wt-*` worktrees from several clones, plus branches with commits that exist nowhere else. Reclaiming tens of GB is easy; not destroying the only copy of a branch is the part that needs discipline.

## 1. Attribute every worktree before touching it

A worktree's `.git` is a FILE (one line `gitdir: C:/.../.git/worktrees/<name>`), not a folder - so `es.exe /ad -w .git` does not list it, and `git worktree list` run in one repo shows only THAT repo's worktrees.

```bash
cat wt-foo/.git | head -1          # gitdir: which clone owns it
```

Group the dirs by owning clone first. Removing a worktree from the wrong repo errors or, worse, leaves the owning clone's registration dangling.

## 2. Audit each one - three independent proofs

```bash
git -C wt-foo status --porcelain                       # uncommitted work
git -C wt-foo log --branches --not --remotes --oneline # unpushed commits
git -C wt-foo rev-parse --abbrev-ref HEAD               # what branch
```

- Only a worktree that is clean AND has zero commits not on some remote is safe to remove.
- **A huge "unique" count is usually a stale local main, not real work.** When the clone's local main is hundreds of thousands of commits behind origin/main, `--not --remotes` counts that whole stale range (10k+ lines per branch). Fetch first, then recount; if it is still nonzero, the work is real.
- Deleting the directory is not enough: `git -C <owner> worktree prune` clears dead registrations, and `git worktree remove <path>` is the orderly form (refuses when dirty - that refusal is the feature).
- **A dir whose registration was already pruned is no longer a worktree.** `git worktree remove` then fails with `is not a working tree` and its `.git` file may be empty or gone - there is nothing left to gate on. If the last audit showed it clean with 0 unpushed commits and no file inside is newer than the audit, delete it as a plain directory (`rm -rf`) instead of looping on git commands.

## 3. Back up unique commits as a bundle BEFORE removal

```bash
git -C <repo> bundle create out.bundle --branches --not --remotes
```

Also save, next to the bundle: `refs.txt` (`git for-each-ref`), `worktrees.txt`, per-worktree status, and a `git diff` patch of any dirty main worktree.

## 4. A thin bundle verifies locally but does NOT restore standalone

`git bundle verify` can say "is okay" on the machine that made it while the bundle is thin - it lists `The bundle requires these N refs:` (prerequisites it deliberately omitted, because the full history is huge). Cloning directly from such a bundle fails with `fatal: remote transport reported error` on the first missing prerequisite hash.

Correct restore procedure on another machine:

1. Clone the remote first (prerequisites arrive with it): `git clone <github-url> restored && cd restored`
2. Fetch the bundle's branches into it: `git fetch <path>/out.bundle "refs/heads/*:refs/heads/*"`
3. Confirm every prerequisite is reachable on the remote in advance: `git branch -r --contains <hash>` for each hash printed by `git bundle verify`.

## 5. Prove the bundle is complete, do not assume it

Compare `git bundle list-heads out.bundle` against the refs snapshot, and for every branch NOT in the bundle check `git log <branch> --not --remotes --oneline | wc -l` == 0. A bundle named "unique-commits" is only trustworthy after that check.

## 6. Concurrency

Do not parallelize git operations on one repo (worktree remove, bundle, gc) across workers - concurrent git processes race on index and refs and can silently revert each other. Parallelize across DIFFERENT clones; serialize within one.

When another agent is cleaning the SAME tree at the same time, expect files to vanish mid-run: wrap per-file reads in `except OSError: continue` (a `FileNotFoundError` on one candidate must not kill a 20-minute job), and re-check existence right before acting instead of trusting the list taken at start.

Long purges belong in `terminal(background=true)`; block on the result with `process_manage(action='wait', ...)` in windows (the configured limit clamps long waits) rather than polling, and give every per-item git call its own timeout so one locked repo cannot hang the batch.

## 7. Resuming someone else's purge

A manifest another agent wrote (path | HEAD | branch, plus KEEP lines) is a PLAN, not proof - the run may have died halfway (killed session, locked files) and the tree may have changed since:

- For each entry still on disk, re-run the three-proof audit (status, unpushed, branch) BEFORE `git worktree remove --force`. `--force` also removes DIRTY worktrees, so the force is only safe after your own clean check - never as the first command.
- Reconcile the manifest against reality first: entries may already be gone (`already-missing`), and hand-built manifests can contain malformed paths (a doubled drive prefix like `C:/c/Users/...`) that silently skip cleanup - count how many entries actually exist.
- Report removed / kept-with-reason / already-missing as three numbers. Kept entries with unpushed commits are the next task (push the branches to a `backup/` namespace or bundle them), not a failure.

## 8. Purging loose files that are already backed by GitHub

Before deleting a loose script/report because "it exists in the repo", verify CONTENT, not name: compute the git blob hash and ask the clone directly.

```python
h = hashlib.sha1(); h.update(b"blob %d\0" % len(data)); h.update(data)  # git blob sha1
```
```bash
git -C <clone> cat-file -e <sha>   # exit 0 = these exact bytes are in that repo's history
```

`git log --all --name-only --format=` once per repo gives the name -> repo map (cheap filter); only candidates whose NAME matches pay for the `cat-file -e` content check. Name match alone over-deletes (every clone has a `README.md`), so a same-named but different file must be kept.

Cache the name map to a JSON file between reruns - the scan of a 300k-commit repo takes minutes and a rerun after a crash should not repeat it.
