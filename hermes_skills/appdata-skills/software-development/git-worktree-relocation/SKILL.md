---
name: git-worktree-relocation
description: Use when moving git repos or worktrees to a new base folder.
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [windows, linux]
metadata:
  hermes:
    tags: [git, worktree, consolidation, windows, migration]
    category: software-development
    related_skills: [scheduled-script-deploy-integrity, windows-native-path-mangling, disk-space-analysis]
---

# Git repo & worktree relocation

## When to Use

Use when consolidating scattered git repositories and linked worktrees into one base folder
("port all repos into C:\Users\zerou\repos"), moving a repo or a worktree to a new path, or
repairing/verifying worktree links after a move.

## Always-on rules

- **Never overwrite an existing repo in the target folder.** If the target name is taken, give the
  moved clone a distinct, descriptive name (`WinRust-home`, `findtorontoevents_antigravity.ca-home`,
  `GHACTIONS-home`, `tcf-tmp`) and keep both. Never commit, reset, rebase or discard dirty state as
  part of a move - move the directory as-is.
- **Move on the same volume with an atomic rename** (`os.rename` / `shutil.move`), never copy+delete
  unless crossing volumes. Never delete a source until the target is verified, and never delete a dir
  that is locked (`PermissionError: [WinError 5] Access is denied`) - leave it and document it.
- **Inventory every consumer of an old path before moving**: Hermes cron prompts
  (`%LOCALAPPDATA%\hermes\cron\jobs.json`), Windows scheduled tasks and the scripts they run,
  hardcoded `os.path.join(HOME, "<repo>")` constants. A timer-driven script that still holds the
  old path will silently recreate the old directory and fail.
- **Verify with git, not with the move's exit code**: `git worktree list` for every main, `git status`
  in a sample of linked worktrees, a `--git-common-dir` rescan, and old paths confirmed absent.

## Procedure

### 1. Inventory (before moving anything)

Use the snippets in `references/inventory-and-verify.md`.

1. Find every `.git` directory and `.git` gitfile under the source trees (bounded depth; never a
   full-disk search).
   - `.git` a **directory** = main clone; `.git` a **file** (`gitdir: ...`) = linked worktree.
2. For each repo/worktree run
   `git -C <p> rev-parse --path-format=absolute --git-common-dir`. Any common dir **outside** the
   target base is a worktree whose main must be moved too - list those pairs.
3. Watch for NTFS **junctions**: `os.path.islink()` returns False for a junction; compare
   `os.path.realpath(p)` with `os.path.abspath(p)`. A path that looks inside the base
   (`repos\diag\...`) may physically live elsewhere (`C:\Users\zerou\diag\...`).
4. For each main repo record: `git worktree list`, `remote.origin.url`, branch, HEAD, `git status
   --porcelain` grouped by the first two columns (`' M'` modified, `' D'` deleted, `??` untracked),
   `git stash list` count, `git rev-parse --is-shallow-repository`, and `git ls-remote --heads`.
5. Check for unique work before deciding a clone is a duplicate:
   - `git log --oneline --not --remotes` is only as fresh as the last fetch - do NOT rely on it alone.
   - Compare `git for-each-ref --format='%(refname:short) %(objectname)' refs/heads` against
     `git ls-remote --heads origin`, then `git merge-base --is-ancestor <tip> origin/main`.
   - A clone that looks "behind" can hold local-only branches or commits (dirty working tree too).
6. Find active writers before renaming: process command lines naming the paths, recent file mtimes
   (excluding `.git/index` touched by your own status calls), `Get-ScheduledTaskInfo` for each task
   (`LastRunTime`, `LastTaskResult`, `NextRunTime`), and `jobs.json` enabled jobs.

### 2. Move

- Same-volume rename: `os.rename(src, dst)`.
- Windows refuses to rename a directory that any process uses as cwd or has open files in
  (`PermissionError: [WinError 5]`). Identify active sessions, leave locked dirs for later, and
  record them; never force or delete the source.
- If the path is a junction, don't rename through it expecting to move the physical data.

### 3. Repair linked worktrees

- **Main moved, linked worktrees stayed in place**: run
  `git -C <new-main> worktree repair` from the NEW main path. It rewrites each linked worktree's
  `.git` gitfile `gitdir:` pointer to the new common-dir.
- **Main and linked worktrees both moved**: move the directories, then
  `git -C <new-main> worktree repair <new-wt-1> <new-wt-2> ...`. (Or `git worktree move <old> <new>`
  while the main repo is still in place, then move the main.)
- **Worktree nested inside the main repo** (`<main>/tmp/WT-x`) moves with the main; include its new
  path in the repair call.
- After repair verify, for every main: `git -C <main> worktree list` returns rc 0 and EVERY line
  starts with the new base path; and `git -C <wt> status --porcelain` works in a sample of worktrees.
- Broken worktrees whose gitfiles point at a destroyed drive (e.g. old `E:`): they cannot be
  repaired; leave them untouched and list them separately as pre-existing.

### 4. Update consumers of old paths

- **Hermes cron**: scan EVERY job's prompt/workdir for absolute paths (both forward-slash `C:/...`
  and JSON-escaped backslash `C:\\...` forms), `os.path.exists` each one, and fix the missing ones.
  A reformatted drive keeps the directory shell while the FILE is gone: `E:\AGENT_FOLDERFRAMEWORK\COMMUNICATION`
  still exists with only `BOARD.md`, `mentions/`, `notes/`, while `coms.ps1` lives at
  `C:\Users\zerou\repos\AGENT_FOLDERFRAMEWORK\COMMUNICATION\coms.ps1`. Also catch prompts pointing at
  a deleted `cache\scratch\<checkout>` (e.g. `antigravity_review_repo` → `repos\antigravity_review_Nov192026`,
  whichever checkout holds the referenced file). Back up `jobs.json` first, do a raw-text replace
  (preserves formatting/newlines), `json.loads` the result, write with `os.replace`, then re-read
  after Hermes's next write (`updated_at` changes) to prove the app did not revert it. Finally
  survey all enabled jobs' health (`last_status`, `failure_streak`, `last_error`) and separate
  pre-existing failures from relocation regressions; script jobs resolve `script` from
  `%LOCALAPPDATA%\hermes\scripts\`.
- **Windows scheduled tasks**: these are not in the repo and are easy to miss:
  `Get-ScheduledTask | ForEach-Object { $_.TaskName; $_.Actions | ForEach-Object { $_.Execute + ' ' + $_.Arguments } }`.
  Read every script a scheduled task calls and grep it for the moved repo names.
- **Patch hardcoded paths in the script itself** (e.g. `GHACTIONS = os.path.join(HOME, "repos",
  "GHACTIONS-home")`), then verify: `py_compile.compile(p, doraise=True)` AND import the module
  and assert the resolved constants exist on disk. Check `Get-ScheduledTaskInfo` before/after the next
  run (`LastTaskResult` was 1 while the script wrote to the missing path).
- **Check for stray re-creation of the old directory** after the next scheduled tick. If a stray
  non-git directory reappeared, the script still holds the old path: copy its output into the real
  repo (merge summary + append log entry), recycle the stray dir, and re-verify.

### 5. Verify and report

- Rescan the base folder: count git dirs/worktrees; list any `--git-common-dir` outside the base
  (junctions and pre-existing broken entries separately).
- Confirm old paths are absent (`os.path.exists` False) and list any leftovers with the reason
  (e.g. empty directory locked by an active session).
- Write a report file with a per-repo table: new path, old path, branch, HEAD, dirty count, last
  commit; plus exact verification commands and their results, plus pre-existing issues.

## Pitfalls

- **A moved repo whose old path is hardcoded in a scheduled script silently comes back.** The task
  runs, writes new files into the old (now non-git) path, then fails at `git add` - Task Scheduler
  reports `LastTaskResult 1` and ordinary log checks may not notice. Grep the diag/scripts dirs for
  the repo name, patch the constants, and check after the next tick. `LastTaskResult 267009`
  (`0x41301`, `SCHED_S_TASK_RUNNING`) only means that run is still in progress — poll until it
  changes, then require `0`, the old directory absent, the new summary/log mtimes updated, and a new
  local git commit in the target repo.
- **`git log --not --remotes` is not a unique-work proof.** It uses stale remote-tracking refs. Use
  `git ls-remote --heads origin` and `git merge-base --is-ancestor` per local branch tip.
- **Shallow clones can look like unrelated histories.** If `git merge-base origin/main HEAD` is empty
  but both `git rev-list --max-parents=0` print the same shallow root and
  `git rev-parse --is-shallow-repository` is `true`, the shallow boundary cut the connection - not a
  real divergence. Also `git pull --rebase` refuses to run with unstaged changes in tracked files.
- **Junctions defeat `islink()`.** Use `os.path.realpath()` to decide whether a repo is physically
  under the base folder before counting it as "outside".
- **`git status --porcelain` on a 50k-file repo is slow (tens of seconds).** Run it once per repo,
  group status codes in Python, and don't print every line.
- **Native `git.exe` needs `C:/...`-style paths** - MSYS `/c/...` paths fail in `git -C`.
- **An empty-but-locked leftover dir is a temporary lock, not a permanent exception** (`the process
  cannot access the file because it is being used by another process`): skip it, keep it on the
  checklist, and retry before finishing — the lock often clears and the delete then succeeds.
- **After moving repos, cache/scratch leaves orphan `.git` shells that are not repos.** A directory
  whose `.git` holds only `objects/` (often an incomplete `pack/tmp_pack_*` or loose objects, no
  HEAD/refs) makes git print `fatal: not a git repository`; before recycling one, grep real repos'
  `.git/objects/info/alternates` for it, then recycle via PowerShell
  `Microsoft.VisualBasic.FileIO.FileSystem::DeleteDirectory($p, 'OnlyErrorDialogs', 'SendToRecycleBin')`
  (there is no `trash` command on this host).
- **A sibling session may be doing the same consolidation.** Before acting, check the filesystem state
  and recent session logs (`state.db` messages table is readable read-only) so you verify and finish
  rather than racing.

## Support files

- `references/inventory-and-verify.md` - ready-to-paste inventory scan, worktree repair and post-move
  verification snippets.
