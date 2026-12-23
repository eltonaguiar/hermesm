# Inventory, move repair and verification snippets

All snippets are Python stdlib + native `C:\Program Files\Git\cmd\git.exe`; run them through
`execute_code` (the bash wrapper mangles native paths).

## 1. Find every git dir/worktree and check where its common dir lives

```python
import os, subprocess
GIT = r"C:\Program Files\Git\cmd\git.exe"

def git(path, *args, timeout=120):
    p = subprocess.run([GIT, "-C", path.replace("\\", "/"), *args],
                        capture_output=True, text=True, timeout=timeout)
    return p.stdout.strip(), p.stderr.strip()[:200], p.returncode

def find_repos(base, maxdepth=4):
    out = []
    base = os.path.abspath(base)
    bdepth = base.count("\\")
    for root, dirs, files in os.walk(base):
        depth = root.count("\\") - bdepth
        if ".git" in dirs:
            out.append(root); dirs.remove(".git")
        elif ".git" in files:
            out.append(root)
        if depth >= maxdepth:
            dirs[:] = []
    return out

for p in find_repos(r"C:\Users\zerou\repos", 4):
    common, err, rc = git(p, "rev-parse", "--path-format=absolute", "--git-common-dir")
    is_wt = os.path.isfile(os.path.join(p, ".git"))
    print("WT" if is_wt else "R ", p, "->", common if rc == 0 else "BROKEN " + err)
```

Filter `common` for paths outside the target base:

```python
cn = common.replace("\\", "/").lower()
if not cn.startswith("c:/users/zerou/repos/"):
    print("OUTSIDE:", p, "->", common)
```

Junction check (NTFS junctions return `islink() == False`):

```python
import os
for p in [r"C:\Users\zerou\repos\diag"]:
    print(p, "islink", os.path.islink(p), "realpath", os.path.realpath(p))
```

## 2. Per-repo state before moving

```python
import collections
def state(repo):
    url = git(repo, "config", "--get", "remote.origin.url")[0]
    br  = git(repo, "rev-parse", "--abbrev-ref", "HEAD")[0]
    sha = git(repo, "rev-parse", "--short=10", "HEAD")[0]
    dt  = git(repo, "log", "-1", "--format=%ci")[0]
    out = git(repo, "status", "--porcelain")[0]
    lines = [l for l in out.splitlines() if l.strip()]
    cnt = collections.Counter(l[:2] for l in lines)
    sh  = git(repo, "rev-parse", "--is-shallow-repository")[0]
    return dict(url=url, br=br, sha=sha, dt=dt, dirty=len(lines), kinds=dict(cnt), shallow=sh)
```

Unique-work check per local branch:

```python
ls = git(repo, "ls-remote", "--heads", "origin")[0]
remote = {l.split("\t")[1].replace("refs/heads/", ""): l.split("\t")[0] for l in ls.splitlines()}
heads = git(repo, "for-each-ref", "--format=%(refname:short) %(objectname)", "refs/heads")[0]
for line in heads.splitlines():
    b, sha = line.split()
    in_origin = git(repo, "merge-base", "--is-ancestor", sha, "origin/main")[2] == 0
    print(b, "remote_branch:", b in remote, "in_origin_main:", in_origin, "tip:", sha[:12])
```

## 3. Move and repair worktrees

```python
import os
src, dst = r"C:\Users\zerou\tmp\WinRust", r"C:\Users\zerou\repos\WinRust-home"
os.rename(src, dst)                       # same volume, atomic; PermissionError [WinError 5] if locked
print(git(dst, "worktree", "repair"))    # main moved, linked worktrees stayed
print(git(dst, "worktree", "list")[0])
```

If the linked worktrees moved too:

```python
wts = [r"C:\Users\zerou\repos\wt\fix_wt_20261219", r"C:\Users\zerou\repos\wt\WT-reland2557"]
print(git(new_main, "worktree", "repair", *wts))
```

Verify each linked worktree is functional:

```python
for wt in wts:
    print(wt, git(wt, "rev-parse", "--path-format=absolute", "--git-common-dir")[0], git(wt, "status", "--porcelain")[2])
```

## 4. Consumer checks (paths that outlive the move)

Hermes cron — scan EVERY job's prompt/workdir for missing absolute paths (both slash forms):

```python
import json, os, re
p = r"C:\Users\zerou\AppData\Local\hermes\cron\jobs.json"
d = json.load(open(p, encoding="utf-8"))
items = d.get("jobs", d)
if isinstance(items, dict):
    items = list(items.values())
pat = re.compile(r"(?:[A-Za-z]:[\\/][^\s`\"'\),;]+)")
for j in items:
    for m in set(pat.findall((j.get("prompt") or "") + " " + (j.get("workdir") or ""))):
        pp = m.rstrip(".;:'\"").replace("/", "\\")
        if not os.path.exists(pp):
            print("MISSING", pp, "| enabled=", j.get("enabled"), "| job=", j.get("name"))
```

Paths containing spaces (`C:/Program Files/...`) truncate at the space and appear as false
`MISSING C:\Program` fragments — ignore those when triaging the output.

Fix by raw-text replace (preserves formatting/newlines; handle both the forward-slash and the
JSON-escaped backslash form), then re-read after Hermes rewrites the file (`updated_at` changes):

```python
import json, os, shutil
p = r"C:\Users\zerou\AppData\Local\hermes\cron\jobs.json"
shutil.copy2(p, p + ".bak")
raw = open(p, encoding="utf-8", newline="").read()
for a, b in [(r"E:/AGENT_FOLDERFRAMEWORK", r"C:/Users/zerou/repos/AGENT_FOLDERFRAMEWORK"),
              (r"E:\\AGENT_FOLDERFRAMEWORK", r"C:\\Users\\zerou\\repos\\AGENT_FOLDERFRAMEWORK")]:
    raw = raw.replace(a, b)
json.loads(raw)                      # must stay valid JSON
tmp = p + ".tmp"
open(tmp, "w", encoding="utf-8", newline="").write(raw)
os.replace(tmp, p)
```

Health survey of enabled jobs (separates pre-existing failures from relocation regressions):

```python
import json
d = json.load(open(p, encoding="utf-8"))
items = d.get("jobs", d)
if isinstance(items, dict):
    items = list(items.values())
for j in items:
    if j.get("enabled"):
        print(j.get("name"), "|", j.get("last_status"), "| streak", j.get("failure_streak"),
              "|", (j.get("last_error") or "")[:120].replace("\n", " "))
```

Script jobs resolve `script` from `%LOCALAPPDATA%\hermes\scripts\` (a missing helper module shows
as `ModuleNotFoundError` in `last_error`, with a large `failure_streak` if pre-existing).

Windows scheduled tasks + the scripts they call:

```powershell
Get-ScheduledTask | Where-Object { $_.TaskName -match 'gha|Hermes|WinRust|omp' } | ForEach-Object {
  $_.TaskName; $_.Actions | ForEach-Object { '  EXE=' + $_.Execute + ' ARGS=' + $_.Arguments }
}
Get-ScheduledTaskInfo -TaskName omp-gha-hourly | Select-Object LastRunTime,LastTaskResult,NextRunTime
```

Verify the next tick after patching a scheduled script (`267009` = `0x41301` = still running;
success is `0`; then check the old dir is absent and the new commit/mtimes exist):

```python
import subprocess, time
def task_info(name="omp-gha-hourly"):
    ps = (f"$i = Get-ScheduledTaskInfo -TaskName {name}; "
          "'{0}|{1}|{2}' -f $i.LastRunTime, $i.LastTaskResult, $i.NextRunTime")
    return subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                           capture_output=True, text=True).stdout.strip()
while task_info().split("|")[1].strip() == "267009":
    time.sleep(15)
print(task_info())        # expect LastTaskResult 0
import os; print("old dir exists:", os.path.exists(r"C:\Users\zerou\GHACTIONS"))
```

Orphan `.git`-only shells left in cache/scratch (not valid repos; recycle only after grepping real
repos' `.git/objects/info/alternates` for them):

```python
import os
base = r"C:\Users\zerou\AppData\Local\hermes\cache\scratch"
for e in os.listdir(base):
    gd = os.path.join(base, e, ".git")
    if os.path.isdir(gd):
        ents = os.listdir(gd)
        if ents == ["objects"] or "HEAD" not in ents:
            print("ORPHAN", os.path.join(base, e), ents)
```

Recycle with PowerShell:
`[Microsoft.VisualBasic.FileIO.FileSystem]::DeleteDirectory($p, 'OnlyErrorDialogs', 'SendToRecycleBin')`
(there is no `trash` command on this host).

Linux-side WSL wrapper note: `/usr/local/bin/coms` on this host needs
`COMS_FRAMEWORK=/mnt/c/Users/zerou/repos/AGENT_FOLDERFRAMEWORK` because
`/mnt/e/AGENT_FOLDERFRAMEWORK/COMMUNICATION` has no `coms` client.

Patch a hardcoded path safely:

```python
p = r"C:\Users\zerou\diag\gha_hourly.py"
t = open(p, encoding="utf-8", newline="").read()
old = 'CORPUS = os.path.join(HOME, "GHACTIONS", "eltonaguiar", "findtorontoevents_antigravity.ca")'
new = ('GHACTIONS = os.path.join(HOME, "repos", "GHACTIONS-home")\n'
       'CORPUS = os.path.join(GHACTIONS, "eltonaguiar", "findtorontoevents_antigravity.ca")')
assert t.count(old) == 1
open(p, "w", encoding="utf-8", newline="").write(t.replace(old, new))
import py_compile; py_compile.compile(p, doraise=True)
```

Note the file's line endings before writing (`\r\n` vs `\n`): read and write with `newline=""` so
the rest of the file is not converted.

Verify resolved constants (no API calls, no side effects):

```python
import importlib.util, os
spec = importlib.util.spec_from_file_location("gha_hourly", r"C:\Users\zerou\diag\gha_hourly.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
for name in ("GHACTIONS", "CORPUS", "SUMMARY", "LOG"):
    v = getattr(m, name); print(name, v, os.path.exists(v))
```

## 5. Post-move verification checklist

- [ ] Rescan base: every ported `--git-common-dir` starts with the base path (junctions and
      pre-existing broken entries listed separately).
- [ ] Every `git -C <main> worktree list` line starts with the base path and rc=0.
- [ ] `git -C <wt> status --porcelain` succeeds in every moved linked worktree.
- [ ] Old paths are absent (`os.path.exists` False); leftovers named with reason.
- [ ] `jobs.json` parses and has 0 old-path refs / new refs present; no enabled job's prompt/workdir
      names a missing absolute path; enabled jobs' `last_status`/`failure_streak` triaged.
- [ ] Scheduled task next tick: `LastTaskResult` is 0 (not 1, not stuck at 267009), old directory
      absent, new summary/log mtimes updated, new local commit in the target repo.
- [ ] Scheduled task scripts grep clean for moved repo names; module import shows new paths exist.
- [ ] Report file written with per-repo table + commands + results.
