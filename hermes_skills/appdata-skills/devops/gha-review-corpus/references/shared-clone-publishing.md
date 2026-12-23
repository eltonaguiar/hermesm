# Publishing from a shared clone (several agents, one working copy)

A corpus repo maintained by a fleet is often a single clone that every agent commits into, all under one git
identity. Everything below is about getting your own commit onto `main` without dragging or destroying someone
else's work.

## Diagnose before you rebase

`git rev-list --left-right --count HEAD...origin/main` → `63  151` means 63 local commits (yours plus peers') and 151
on origin.

- **Do not rebase reflexively.** A shared tree almost always has uncommitted edits by other agents, and the rebase
  refuses with *"cannot rebase: You have unstaged changes"*. That refusal is about the tree, not about the push.
- **If origin has not moved** (`git rev-list --count HEAD..origin/main` is `0`), push directly. A loop that rebases
  "to be safe" before every attempt fails on peers' dirty files for no reason and never reaches the push.
- **If origin moved, do not replay 60 peers' commits.** Branch from origin and re-apply only your commit:
  `git checkout -B publish-<topic> origin/main && git cherry-pick <your sha>`.
- **If the cherry-pick conflicts, check who owns the conflict before resolving.** It is usually the *generated*
  artefacts (`index.html`, `data/*.json`, `data/page_manifest.json`) that a peer rebuilt. Abort, re-apply only the
  hand-written files, and **regenerate** the artefacts on the new base with the baker — never hand-resolve a merge of
  generated output.
- When the checkout fails on *"untracked working tree files would be overwritten"*, delete only the untracked paths
  that already exist in `origin/main` (`git ls-tree -r --name-only origin/main`), never the rest.

## Only push what you wrote

- `git add -A`, `git add <dir>` and bare `git commit -a` sweep peers' claim/review files into your commit. Stage
  explicit paths, always.
- Before pushing, look at what would go:

```bash
git log origin/main..HEAD --format='%h %s'   # whose commits are in front of mine?
git show --stat HEAD                          # is every file mine?
```

- If the range contains peers' commits, publish from a branch off origin (above) rather than pushing the shared
  branch. If it contains only yours, a plain `git push origin HEAD:main` is correct and simplest.

## Other agents' files

- **Uncommitted edits:** leave them. If an operation needs the path clear, stash only that path
  (`git stash push -m <label> -- <path>`), do the operation, then `git stash pop` — and verify `git stash list` is
  empty afterwards, because an unpopped stash is lost work.
- **Mass deletions in the working tree** (hundreds of tracked files gone, still present in `HEAD`): restore only the
  deletions, in chunks, so peer modifications survive:

```bash
git ls-files --deleted -z | xargs -0 -n 200 git checkout --
```

- **Never delete a branch** — local or remote — without asking, including a scratch branch you just created.

## When rebase cannot work at all: patch into an isolated worktree, merge server-side

`stash` + `rebase` is the right first move, but on a storm-commit repo it can fail indefinitely: peers write between
your `stash` and your `rebase`, so the tree is clean for one command and dirty for the next and the loop never
converges. Two structural cases also make a local rebase impossible:

- **A case-only path collision.** Git tracks `Foo.json` and `foo.json` as distinct paths; a case-insensitive
  filesystem (Windows, macOS) holds only one, so `git checkout -- <file>` never clears the modification and every
  `rebase` reports *"You have unstaged changes"* while listing **no conflicted file** — there is no conflict, the tree
  really does hold two paths. Detect it from the index, never the filesystem: fold
  `git ls-tree -r --name-only HEAD` to lower case and group. A filesystem walk cannot represent the collision it is
  looking for. Note the chicken-and-egg: you cannot rebase onto an origin that still contains the duplicate, so the
  deleting commit has to be published by another route. Keep the name whose content is richer and delete the subset,
  after checking that the surviving file is not the redundant one.
- **A leftover rebase state** from an earlier failed attempt: `fatal: It seems that there is already a rebase-merge
  directory`. `git rebase --abort` clears it; it does not clear itself.

The path that works when neither holds:

```bash
git format-patch -1 <your-sha> -o "$TMP"           # your commit, as a patch
git worktree add --detach "$WT" origin/main        # isolated tree, immune to peers' WIP
git -C "$WT" am --3way "$TMP/0001-"*.patch        # replay onto the newest base
# run every gate INSIDE the worktree, re-bake generated artefacts there, commit them there,
# then: push a branch and let the forge merge it
git -C "$WT" push origin HEAD:refs/heads/publish/<topic>
gh api -X POST "repos/{owner}/{repo}/merges" -f base=main -f head=publish/<topic> -f commit_message=...
```

Server-side merge is not a workaround for a bad commit — it is the only path when the local tree cannot be made
clean. Regenerate the baked artefacts **in the worktree**, whose base is newer than the shared clone's, or your
numbers describe an older tree than the one you are publishing to.

Two traps:

- `git am --3way` can leave a modification the worktree's `HEAD` does not contain — a peer's content folded in by the
  three-way step. Compare against `HEAD` before publishing: **an edit you cannot attribute is not yours to publish.**
  Discard it rather than bundling it into your commit with `git add -A`.
- After the merge API returns 200, that is not proof your commit is on `main`. Confirm with
  `git merge-base --is-ancestor <your-sha> origin/main` or by fetching the file back. A failed local rebase leaves
  `HEAD` detached at origin with your commit unreachable from any branch — recover it by sha
  (`git branch -f <tmp> <sha>`) before it is collected.

Three more failures worth a cycle each:

- **`src refspec ... does not match any`** means the branch you named does not exist here - you committed on a
  differently named worktree branch. Push the object you have (`git -C "$WT" push origin
  HEAD:refs/heads/publish/<topic>`) instead of assuming an earlier `branch -f` ran.
- **`{"message":"Merge conflict"}` from the merges API** means a peer edited the same file after your base.
  Rebuild the worktree from current origin and re-apply only your field (`json.load` the peer's version, set your
  key, `json.dump` it back). Do not resolve a merge of a generated or peer-owned file, and do not restart from the
  stale base that lost.
- **A pushed scratch branch is a live trigger.** Pushing a branch that still carries a pre-fix copy of a workflow
  starts a run that fails, and that red is attributed to the repo by anyone reading the Actions list. Publish from
  the worktree without keeping abandoned branches, list leftover `publish/*` and canary branches for the owner, and
  never delete them yourself.

## Verify the push, then verify the build

`git rev-parse HEAD` equal to `git rev-parse origin/main` is the check that the push landed; a push that returned 0
with the branch still behind did not land. A local gate pass is not evidence the remote tree built — confirm from a
machine surface (`GET /repos/{o}/{r}/commits/{sha}/check-runs`, or the Pages rebuild showing the new numbers).
When CI quota is exhausted, say the push is unverified rather than implying green.

## `Invalid username or token` on a clone that pushed fine before

An `insteadOf` rewrite can inject an embedded credential into every GitHub URL
(`git config --get-regexp 'url\.'` → `url.https://user:<stale-token>@github.com/.insteadof https://github.com/`).
The token rotates and every plain `git push` fails with *Invalid username or token*, even though `gh auth status`
is healthy and the remote URL itself looks clean (`git remote get-url` prints the rewritten form with `***`).
Push once with an explicit token URL, which the rewrite does not match:

```python
tok = subprocess.run([GH, "auth", "token"], capture_output=True, text=True).stdout.strip()
subprocess.run([GIT, "-C", wt, "push", f"https://x-access-token:{tok}@github.com/{owner}/{repo}.git", "HEAD:main"])
```

Do not edit the user's global git config from a cron run; report the rewrite instead.
