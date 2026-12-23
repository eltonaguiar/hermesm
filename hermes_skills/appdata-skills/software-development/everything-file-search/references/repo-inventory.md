# Repo inventory and staleness triage

Goal: list the real project repos on a drive, then decide which are stale enough to clear.

## 1. Enumerate

```bash
"/c/Program Files/Everything/es.exe" /ad -w .git -n 100 -rc
```

`-rc` gives a result count; `/ad -w .git` matches only folders named exactly `.git`.

**`/ad` misses worktrees and submodules on purpose:** their `.git` is a FILE, not a folder. Run `es.exe -w .git -n 200` without `/ad` (or `/a-d`) when you also want those, then read each hit's `gitdir:` line to learn which clone owns it.

## 2. Drop the noise

Exclude anything under `AppData\`, `Program Files\`, `logs\`, `exthost\vscode.git`, and pinokio log mirrors. What remains is usually a short list of real repos plus test/mirror clones.

## 3. Validate before calling anything a repo

A folder named `.git` is not proof of a working repo:

```bash
git -C <dir> log -1 --format=%cd      # last commit date
git -C <dir> status --porcelain      # uncommitted work
git -C <dir> stash list              # hidden work
```

(Use the native git binary with `C:/...`-style paths - see the windows-native-path-mangling skill.)

**Bare repos produce a false 'not a git repository'.** A `foo.git` directory whose own
contents are `HEAD`, `objects/`, `refs/`, `config` is a BARE repo. `cd foo.git && git status`
fails with `fatal: not a git repository` even though the repo is fine - git looks for a
`.git` SUBdirectory. Always retry from the parent with an explicit git-dir before calling
it corrupt:

```bash
git --git-dir=<name>.git log -1 --format='%cd %s'
git --git-dir=<name>.git log --branches --not --remotes --oneline   # unpushed work
```

A working copy that fails this way may also be a partial clone (`[blob:none]` in remote -v)
with missing refs - check `cat HEAD` and `git remote -v` inside it before judging.

## 4. Verdicts

| Evidence | Verdict |
|---|---|
| Bare layout + `git --git-dir` also fails | Corrupt metadata - safe to clear |
| `fatal: your current branch appears to be broken` | Broken refs - check worktrees/stashes, then safe to clear |
| Clean tree, no unpushed commits, no stash, origin = public GitHub | Redundant checkout - safe to clear (reclonable) |
| Last commit years old | Stale - ask the user before clearing |
| Last commit today/recent | Active - keep |

## 5. Clearing rules

- Prefer the Recycle Bin or `trash` so the delete is recoverable.
- When no `trash` exists on the host, deleting is only safe after proving the content is
  redundant: clean `git status`, empty `log --branches --not --remotes`, empty stash list,
  and a remote that is a public URL you could reclone from. State that evidence in the reply.
- Ask first for anything with a recent commit, uncommitted changes, or stashes.
- Large directories are worth a size check (`du -sh`) first - report what is being reclaimed.
- Report the list grouped by drive, with the last-commit date next to each entry, so the user can decide without opening a shell.
