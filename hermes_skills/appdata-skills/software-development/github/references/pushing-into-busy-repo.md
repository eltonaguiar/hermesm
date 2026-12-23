# Pushing into a busy repo (concurrent bots, dirty checkout)

Applies when the remote takes automated commits every few minutes (snapshot bots, `[skip ci]` jobs) and the local checkout carries dozens of unrelated dirty files from other agents.

## 1. Push rejects — retry loop, don't force

`! [rejected] main -> main (fetch first)` means the remote moved, not that anything is wrong. Loop, and decide success by **ancestry**, never by parsing push output:

```bash
for i in 1 2 3 4 5; do
  git fetch origin main -q
  git merge-base --is-ancestor "$(git rev-parse HEAD)" origin/main && break
  git merge --no-edit origin/main >/dev/null 2>&1
  git push origin main >/dev/null 2>&1
  sleep 2
done
```

Grepping the push output for `main -> main` lies twice: it matches a *stale* ref update line, and it is absent when a concurrent push already carried your commit. Ancestry is the only honest check.

Never `git push --force` here — the history contains other people's commits.

## 1b. `could not write index` — another process is writing the same checkout

When other agents share the working tree, a merge can abort with:

```
An editor opened by 'git commit'. Please make sure all processes are terminated
remove the file manually to continue.
error: could not write index
Merge with strategy ort failed.
```

This is index contention, not a corrupt repo. Do not `git reset --hard` to "fix" it.

- Confirm the cause: `ls -la .git/*.lock` (often already gone — the lock is momentary), `git status --porcelain | wc -l` changing between calls, or brand-new untracked files appearing in the paths another agent owns.
- Fix: `rm -f .git/index.lock` then retry the merge **inside the same sleep loop as the push** — transient contention clears in seconds.
- A merge attempt that prints an error may still be followed by a winning push; judge the end state by ancestry (§7), not by the last error line.

## 1c. Force-pushing YOUR OWN branch when `--force-with-lease` says "stale info"

A shallow, single-branch clone (`git clone --depth N --single-branch`) has no remote-tracking ref for a
branch you created locally, so amending your own commit and pushing with `--force-with-lease` is
rejected with `! [rejected] … (stale info)` even though nothing moved — the lease has nothing to
compare against. Fetching the branch does not necessarily create the ref either.

Prove the remote head is the commit you are amending, then force plainly. This is safe **only** on a
branch nobody else writes (your own `fix/*`), and never on `main` — the §1 rule still holds there:

```bash
git ls-remote --heads origin <branch>   # expect <sha> == the commit you amended
git push --force origin <branch>
git ls-remote --heads origin <branch>   # read the new sha back; do not trust the push output
```

## 1d. Full fetch dies with "bad pack header" — use a shallow fetch

On a very large repo over a flaky link, `git fetch origin main` can abort with
`fetch-pack: unexpected disconnect while reading sideband packet` / `fatal: protocol error: bad pack header`
while `git ls-remote` still works fine. You only need the branch tip for the retry loop, so fetch shallowly —
it pulls just the tip and succeeds where the full pack transfer fails:

```bash
git fetch --depth=1 origin main          # replaces the failing full fetch
git rebase origin/main                   # proceed as usual (depth is enough for a single commit)
```

Do not treat "bad pack header" as a repo corruption or reach for `git remote set-url` / re-clone; a shallow fetch is the standard repair, and the local depth-1 history is sufficient for merge/rebase/push.

**But a depth-1 fetch re-cuts the history boundary under your unpushed commits, and the rebase after it can silently drop them.** Observed on a busy repo: `fetch --depth=1` → `rebase origin/main` → the commit was replayed as a no-op/dropped, HEAD became exactly `origin/main`, and `git push` answered **`Everything up-to-date`** — a success-shaped message for a commit that no longer existed on the branch. `Everything up-to-date` after a rebase is an alarm, not a confirmation. Rules:

- Use the shallow fetch only to *read* a tip; when you have unpushed commits, prefer `git fetch origin main --deepen=250` (repeatable) or a full fetch.
- After every rebase across a shallow boundary, assert your commit survived before pushing: `git log --oneline -3` must show it, and `git branch -r --contains <sha>` must list your target ref.
- The dropped commit is not lost — it is still an object. Recover without rewriting history shared with anyone:
  ```bash
  git cat-file -t <sha>                    # commit, not "missing"
  git reset --hard origin/main
  git show <sha>:<path> > <path>           # restore the files that commit added/carried (per path)
  git add -A && git commit -m "<same message>"
  ```
  Do not `git cherry-pick <sha>` onto a tree that already contains that path's final content: git reports add/add (`AA`) conflicts on files both sides add, which is a worse starting point than restoring blobs.
- A stale `.git/worktrees/<name>/rebase-merge` from an aborted rebase makes every later `pull --rebase`/`rebase` refuse (`If that is not the case, please rm -fr ".../rebase-merge" and run me again`). Remove that directory in the **main** repo's `.git/worktrees/<name>/`, run `git rebase --abort`, then retry. `rebase --abort` alone will not clear the marker once the state directory is inconsistent.

## 2. Untracked files block the merge

`error: The following untracked working tree files would be overwritten by merge` — a parallel worktree already wrote the same paths locally and the remote now tracks them. Copy them outside the repo first, then delete, then merge; the merge restores its own copies.

```bash
BK="$LOCALAPPDATA/Temp/collision_bk"   # or /tmp
mkdir -p "$BK/$(dirname "$p")"; cp -r "$p" "$BK/$(dirname "$p")/"
rm -rf "$p"
```

## 3. Rebase with a large dirty tree

`git -c rebase.autoStash=true rebase origin/main` carries the dirty files. If it stalls, `git rebase --abort` puts you back on your commit with the autostash applied — nothing lost. Note it prints `Applied autostash.` on both abort and success; check `git log --oneline -1` rather than trusting the message.

## 4. Case-colliding paths stall rebase/merge on Windows

Two index paths differing only by case (`Dir-Name/` vs `dir-name/`) make `--continue`/`--skip`/`merge` refuse with `You must edit all merge conflicts` or `You have unstaged changes`, **while `git ls-files -u` reports zero unmerged entries and flushing the file just flips the complaint to the other case**. `git config core.ignorecase true` alone does not clear it. When the collision is confined to one path pair, the direct repair is: `git rm --cached <dup-case-path>` then `git checkout -- <survivor-path>` — commit that cleanup, and rebase/merge proceed. Do NOT "fix" a case-collision by moving the colliding top-level directory out of the worktree — on Windows that turns every tracked file beneath it into a staged deletion and still blocks the rebase; the index-level `git rm --cached` of the duplicate-case path is the only durable repair. Only when the index keeps re-flipping do you re-anchor the commit (§5).

## 4b. A `git worktree add` interrupted mid-checkout leaves a locked, broken worktree — use a fresh clone instead

On a huge repo (50k+ files), `git worktree add <path> origin/main` can be interrupted mid-checkout (tool timeout, host hiccup). It leaves a stale zero-byte `index.lock` inside the MAIN repo's `.git/worktrees/<name>/`, marks the worktree locked with reason `initializing`, and stages every file as deleted — `git reset --hard` then refuses on the lock, and `git worktree remove` refuses on the lock. Recovery: delete the lock in the main repo (`rm -f <main-repo>/.git/worktrees/<name>/index.lock`), then force-remove (`git worktree remove --force --force <path>`).

For landing a single-file fix into a busy repo, skip worktrees entirely and use a fresh shallow clone — it avoids the whole locked-worktree class and the case-collision noise below:

```bash
git clone --depth 1 --branch main <remote> <tmpdir>   # single-branch, no worktree bookkeeping
cd <tmpdir> && <apply/edit the file>
git add <path> && git commit -m "..."
git pull --rebase origin main   # or merge; then push
```

Pushing a commit built on a shallow clone still requires the rebase/merge step when main moved; the depth-1 clone has no other branches to resolve, so that step is trivial.

## 4c. Landing an existing local commit through a shallow clone (patch route)

When the big local worktree is wedged (case-collisions, index lock, huge history) and the commit you need to ship is already made locally, do not keep fighting the local repo — land it from a fresh shallow clone. This is the reliable route when `git pull --rebase` in the big tree hangs for minutes on object transfer:

```bash
# on the wedged local repo: export your commit as a patch
GIT="C:/Program Files/Git/cmd/git.exe"
"$GIT" diff <parent-of-your-commit> <your-commit> > ooshunt.patch

# fresh shallow clone of the target branch
"$GIT" clone --depth 1 --branch main <remote> "$TMPDIR/push_clone"
cd "$TMPDIR/push_clone"
# native git.exe cannot read MSYS /tmp paths — copy the patch in, use a relative path
cp "$TMPDIR/ooshunt.patch" ./ooshunt.patch
"$GIT" apply --check ooshunt.patch && "$GIT" apply ooshunt.patch
"$GIT" add -A
"$GIT" rm --cached -q ooshunt.patch   # never commit the patch file itself
"$GIT" commit -q -m "..."
"$GIT" fetch origin main
"$GIT" merge origin/main --no-edit     # merge, not rebase: remote keeps moving; additive files rarely collide
"$GIT" push origin main
```

Verify the landed state externally. In a depth-1 clone `git show origin/main:<path>` often has no blob for a path you did not fetch — use HTTP status instead, and confirm the remote log carries your message:

```bash
curl -s -o /dev/null -w "%{http_code}\n" https://raw.githubusercontent.com/<owner>/<repo>/main/<path>   # 200 for each added file
"$GIT" log origin/main --oneline -1
```

## 4d. Local clone with unrelated history — never merge with `--allow-unrelated-histories`

When the local repo's history shares no root with origin (a clone re-initialized elsewhere, or a
fork whose history diverged at the root), `git pull origin main --allow-unrelated-histories` does NOT
fast-forward — it merges two unrelated trees and explodes into add/add conflicts across dozens of
files (updates/index.html, paper_pilot state JSONs, …), leaving the tree unmergeable. Do not grind
through that merge. Reset the branch onto upstream and replay only your commit instead:

```bash
git merge --abort                      # abandon the unrelated merge
git fetch origin
git checkout -B main origin/main       # branch pointer + tree = upstream exactly
git cherry-pick <your-commit>          # replays just your single-file change
git fetch origin && git rebase origin/main && git push origin main   # §1 loop if remote keeps moving
```

Verify afterward with `gh api` / HTTP read-back (§7), not local log feelings. When several agents
share the checkout, orphan local edits (dirty tracked files) follow you across `checkout -B` — stash
them first; if a stash pop later conflicts, keep the stash and let the upstream version win, since
those edits were not the ones you are shipping.

## 4e. One path that stays dirty no matter what (autocrlf/case) — assume-unchanged

If a single tracked file keeps showing `M` after `git checkout -- <path>` (Windows autocrlf rewrites
LF→CRLF, or status reports a different case than the path you clean), rebase refuses with "You have
unstaged changes" forever. This is a git index artifact, not real work being lost. Make git ignore
that path locally:

```bash
git update-index --assume-unchanged <path>
git rebase origin/main                   # now proceeds
git update-index --no-assume-unchanged <path>   # restore when you actually intend to commit it
```

`--assume-unchanged` is a per-repo veil, not a permanent change — it hides the path from
status/rebase until you unset it. Prefer it over deleting/quarantining the file: the content stays in
the working tree untouched.

## 4f. Shared `main` got force-rewritten (forced update) — your base commits are orphaned

When the fetch line shows `+ <old>...<new> main -> origin/main (forced update)` (note the `+`), remote history was replaced, not appended. Local commits built on the old base are now orphaned, and rebasing onto the new remote replays them — including the dead auto-commit snapshot — producing hundreds of add/add conflicts across generated files (observed: 651). Grinding through those conflicts is wrong. Instead:

1. Abort the rebase: `git rebase --abort`.
2. Check which of your local commits are actually meaningful: `git log --oneline origin/main..HEAD` — separate your authored work from auto-generated snapshot commits (e.g. `[skip ci]` integrator reports). The auto-snapshots are superseded by the rewrite; do not re-apply them.
3. Residual the branch onto the rewritten remote and re-apply only authored content:
   - `git reset --hard origin/main`, then re-add your files (staged copies or from a backup of the working tree), or
   - if the authored commits cherry-pick cleanly, `git cherry-pick <your-commit>...` after `git reset --hard origin/main`.
4. When a cherry-pick hits a generated-file conflict where the remote's version is newer, resolve with `git checkout --ours <path>` (keep the remote's newer render), add, and continue.
5. Verify your files actually reached the remote: `git cat-file -e origin/main:<path>` per file, plus `git log --oneline -2 origin/main` before reporting success — a successful local commit proves nothing until the remote read-back shows the path.

## 4g. Multiple authored fixes on a wedged shared checkout — ship a dedicated branch

When the local repo is wedged (diverged history, case collisions, a working tree full of other
agents' dirty files) and you have several *authored* fix commits to deliver, stop trying to land
them on shared main from that checkout. Build a clean branch off origin/main carrying only your
commits and publish it as its own remote branch (for PR review):

```bash
git fetch origin main
git checkout -B <fix-branch> origin/main      # tree = upstream exactly
git cherry-pick <sha1> <sha2> …              # replay ONLY your authored commits
git push -u origin <fix-branch>
```

This works even when `git pull --rebase` in the old branch exploded into hundreds of add/add
conflicts (diverged history) and when the shared working tree is polluted: the new branch starts
from the current upstream tip, so nothing stale is replayed and none of the other agents' dirty
files are staged. For two independent fix streams use separate branches (or `git worktree add
<path> -b <branch> origin/main`) so each stays clean and mergible on its own.

## 4h. `git push` prints "won't match the local branch" and does nothing

When the local branch's upstream was auto-set to `origin/main` (`branch.autoSetupMerge=always`)
but the local branch name differs from `main`, a bare `git push` prints a
"won't match the local branch, see option 'simple'…" hint and pushes nothing. Push explicitly:

```bash
git push origin HEAD:main          # or HEAD:<your-branch> when publishing a named branch
```

## 5. Re-anchor your commits without touching the working tree

When rebase and merge are both blocked, move the branch pointer instead:

```bash
git rebase --abort                       # back on your commit, autostash applied
git reset --soft origin/main             # HEAD = remote; index = your old tree
git reset                                # unstage everything, working tree untouched
git add <your-new-folder>/               # stage only what you authored
git commit -m "..."
git push origin main
```

This replays a single add-only commit on top of current remote while leaving every pre-existing dirty file dirty and unstaged.

## 5a. Generated-artifact producers: index-only commit mode (when `pull --rebase` keeps timing out)

For a workflow/agent that COMMITS GENERATED artifacts (JSON/HTML reports, data dumps) on a storm-commit main: if the rebase path keeps burning its full per-op timeout and every attempt ends `! [rejected] main -> main (fetch first)`, do NOT keep tuning the rebase loop — use the index-only commit mode if the repo's push helper has one (H `SAFE_COMMIT_INDEX_ONLY=1` in `safe_commit_push.sh`).

Why rebase fails here: moving a large working tree between attempts costs more than the gap between main's commits, so every attempt is already stale before it pushes. Index-only mode never touches the working tree: it fetches blobless (seconds), builds a commit whose PARENT is the current origin tip and whose TREE is origin's tree with only the caller-owned files replaced, and pushes that commit directly — a lost race costs one fetch plus an index rewrite, so the loop just retries. Semantics match `-X ours` (caller-owned paths win; every other path keeps origin's content), so it is for producers that only add/modify, never delete.

Enable it in the workflow step's env for the exact commit step that was failing (the safest, same class of contention):

```yaml
env:
  MAX_TOTAL_SECONDS: "1500"
  SAFE_COMMIT_INDEX_ONLY: "1"
```

Verify against a simulated race (scratch bare origin + two clones; a race commit lands between checkout and commit): the helper should fetch in ~1s, push on attempt 1, and the pushed commit must have the race commit as ancestor (`git merge-base --is-ancestor <race> <report>` rc 0) — origin log reads report -> race -> base. A run is only proven fixed when the ancestor check passes, not when the push output claims success.

## 6. Staging discipline in a shared checkout

Never `git add -A` or `git commit -a` when the tree holds other agents' work. Stage the path you own and assert the index is clean of anything else:

```bash
git add "$OUTDIR/"
echo "outside: $(git diff --cached --name-only | grep -vc "^$OUTDIR/")"   # must be 0
```

`git diff --name-only` shows **unstaged** changes (`git status`-dirty), not the index — use `git diff --cached --name-only` to inspect what is actually about to be committed. Confusing the two makes a clean stage look dirty.

## 7. Verify the commit actually landed

After any retry loop that involved a merge, `local == remote` does **not** prove your commits are in the history — the merge could have resolved away from them. Assert ancestry and read the content back:

```bash
git merge-base --is-ancestor <your-commit> origin/main && echo "on remote"
git show origin/main:<path/in/your/commit> | grep -c '<expected string>'
```

A `grep -c` returning 0 exits non-zero; read the counts, not the exit code.

### 7a. Read the bytes back at the commit sha, not on the branch

`raw.githubusercontent.com/<owner>/<repo>/main/<path>` is CDN-cached and can serve the pre-push blob for a minute or more; the same path addressed by **commit sha** (`/<owner>/<repo>/<sha>/<path>`) is immutable and always serves that commit's bytes. So: push → read the file at the new commit sha → compare its length to what you wrote. `"Everything up-to-date"` from push, an unchanged branch-URL read, and a missing file are three different states, and only the sha-addressed read tells them apart.

When the commit-addressed read 404s, the commit did not reach the remote — do not retry the push blindly, first check `git branch -r --contains <sha>` and `git log origin/main --oneline -2`. When it 200s with the right length, the push landed even if the branch URL still shows the old copy.

To count or list files inside a remote branch's tree, use `-r` plus a text filter — a pathspec glob against a tree does not recurse and silently returns nothing:

```bash
git ls-tree -r origin/main --name-only | grep -c 'workflows/.*\.yml'   # works
git ls-tree    origin/main --name-only -- '.github/workflows/*.yml'      # returns 0 — miss
```

`git ls` is not a command; `git ls-tree` is. A zero from the pathspec form is not evidence the files are absent — confirm with the `-r | grep` form before reporting a directory as empty.
