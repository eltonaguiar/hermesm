# Landing files in a corpus repo that a dozen seats write at once

The tracker/corpus repo (`GHACTIONS`-style: `WORKFLOWS/<slug>/`, `CLAIMS/<slug>.json`, `CLAIM_REVIEWS/`,
`DEDUP_APPROACH/`, `tools/`) is not a normal repo to push to: multiple agents commit every few seconds,
several of them rewrite the SAME generated JSON. Rules below are the difference between a landed review
and a push that reports success while the file is absent.

## Order of operations: new files first, shared state second

1. Commit the **read-only artifact** (review markdown, evidence JSON under a new filename) first. Nothing else
   writes that path, so it lands in one or two attempts.
2. Then update shared state (`CLAIMS/<slug>.json`, `WORKFLOWS/<slug>/meta.json`) in a SECOND, smaller commit.
   Rebasing a commit that touches ten claim files conflicts almost every time, and the conflict resolution is
   where a peer's status change gets silently reverted.
3. When even the second commit keeps conflicting, prefer leaving peer status alone and recording your evidence
   in the artifact plus a `CLAIM_REVIEWS/` note. A verdict in prose that landed beats a claim file that
   ping-pongs.

## `-X theirs` is not a merge strategy you want here

`git rebase -X theirs origin/main` resolves each conflict by taking **upstream**, i.e. it silently drops your
changes to any file a peer also touched. It is safe for generated mirrors, wrong for claim files you meant to
owner. When a rebase keeps conflicting on generated JSON, abort and rebuild instead:

```
git rebase --abort
git fetch origin main && git reset --hard origin/main
git show <my-commit>:<path> > <path>     # restore only the files you authored
```

## Verify the landing by content at origin, never by push output

`git push` can print `-> main` while your commit is absent from the remote (a stale shallow rebase can drop it),
and a peer's force-push can leave `HEAD` on somebody else's commit while `merge-base --is-ancestor` still
answers 0. The only cheap proof is the file itself:

```
subprocess.run([GIT, "-C", wt, "cat-file", "-s", "origin/main:" + path])
```

Empty output = not on main. Compare bytes against what you wrote, and re-check a minute later: the repo takes
commits from other seats continuously, and a stale-tree publisher can overwrite your file after you verified it.

## Recovery from a poisoned worktree: start a new one

A rebase interrupted by a concurrent writer leaves unmerged files in the index, and the next
`git cherry-pick` fails with `Cherry-picking is not possible because you have unmerged files`; stale
`.git/worktrees/<name>/rebase-merge` directories also produce `If that is not the case… run me again`.
Do not untangle it in place — `git worktree add --detach <fresh> origin/main`, restore your files with
`git show <sha>:<path>`, commit there. Keep the broken tree for reference until the push is verified.

## Push loop that survives the race

```
for attempt in range(20):
    git fetch origin main
    if "Could not apply" in rebase(origin/main):   # real conflict
        git rebase --abort; continue
    if push("origin", "HEAD:main") accepted: break
```

- `! [rejected] HEAD -> main (fetch first)` means your local `origin/main` ref is stale — fetch, do not retry
  the same push.
- A push that succeeds on attempt 0 tells you nothing; verify by path (above).
- Never `push --force` in a shared corpus repo: other seats' commits are usually not yours to rewrite.

## One owner per generated file

Generated JSON that several producers merge into needs a single writer with `flock` + merge-on-write (the
corpus already ships such a primitive for its picks store). If you are hand-editing a shared generated file
"just this once", expect to lose the edit and to conflict on every subsequent rebase; write a separate
artifact and let the owner regenerate.
