---
name: everything-file-search
description: "Use when searching files on Windows: Everything es.exe."
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [file-search, everything, windows, es-exe]
    related_skills: [windows-native-path-mangling, disk-space-analysis]
---

# Everything file search (Windows)

## When to Use
- The user asks to find files, folders or repos anywhere on a Windows drive.
- A recursive search (`search_files`, `find`, `dir /s`, `Get-ChildItem -Recurse`) is slow or times out over a huge tree.
- You need "recently modified" or size-sorted listings across a whole drive.

Everything indexes the NTFS master file table, so a query returns in milliseconds where a recursive walk crawls for minutes (a bare `find /c` on this host hit the 180 s timeout). Use it for file and folder discovery on any indexed local drive.

## Prerequisite: Everything must be running (user session)
`es.exe` talks to the Everything client over IPC. If it prints `Error 8: Everything IPC not found`, the Everything client may be running as a session-0 service invisible to the user's es.exe. The fix is to terminate it and restart in the user session:

```bash
taskkill //F //IM Everything.exe
timeout 2
start "" "C:\Program Files\Everything\Everything.exe"
timeout 3
```

Then retry the es.exe query. On subsequent calls, if Error 8 returns again, repeat the kill‑and‑restart pattern. Once Everything is running in the user session (PID visible in `tasklist`), es.exe queries return in milliseconds.

**Why**: Everything can run as a Windows service (session 0) that es.exe cannot reach via IPC. Restarting it as a user‑session process makes the IPC endpoint available.

## Core invocation

```bash
"/c/Program Files/Everything/es.exe" [options] <search terms>
```

Rules:
- ALWAYS pass `-n <limit>` (e.g. `-n 50`). An uncapped query can return hundreds of thousands of paths and flood the context window.
- Scope to the workspace with `-path <dir>` (recursive) or `-parent <dir>` (immediate children only).
- `/ad` = folders only, `/a-d` = files only, `-w` = exact/whole word, `-r` = regex, `-p` = match against the full path.
- Bare terms AND together, `|` is OR, `!` is NOT, `ext:ts;tsx` filters by extension.
- Quote any argument containing spaces, `;`, `|`, `!` or `&`.

```bash
es.exe -path . -n 50 config                     # filename substring
es.exe -path . -n 20 -w package.json            # exact filename
es.exe -path . -n 50 'ext:ts;tsx;js'            # extension filter (quoted)
es.exe /ad -w .git -n 100                      # every git repo marker
es.exe -path . -n 50 '!node_modules\ !.git\'    # exclude directories
```

## Pitfalls
- A "not found" from one checkout, one `ls`, or one `search_files` scope is NOT proof a file is missing: the same repo exists in several clones on this host (C:, E:, worktrees, `repos/`). Before reporting a file absent, search every drive: `es.exe -w <filename> -n 20`. Declaring scripts missing that sat in another clone wastes a round-trip and the user's trust.
- An unquoted `ext:py;md` is NOT an extension filter from bash: the shell splits on `;`, runs `py` (opening a Python REPL) and then tries `md` as a command. Quote the whole expression.
- Everything only returns what it has indexed. An empty result on a network drive, WSL path or non-NTFS volume means "unindexed", not "absent" - fall back to `rg --files` or `fd` there.
- Results match the query, not your intent: `/ad -w .git` returns the `.git` folder itself. Strip the trailing `\.git` to get the repo root; do not rely on `-parent-path` (it returned empty on this build).
- **The index can be stale: verify every hit with `os.path.exists` before trusting it.** es.exe has listed files under `C:\Users\zerou\workspace\project\...` that no longer existed while the live copy was in `Downloads`; when picking a file by name, filter hits by existence and mtime in Python, and fall back to an `os.walk` of the likely dirs (Downloads/Desktop/Documents/OneDrive) if no hit exists.
- IDE log and tool directories (`AppData\Roaming\*\logs\...\exthost\vscode.git`) dominate a bare `.git` search - filter them before treating anything as a project repo.

## Repo inventory
See references/repo-inventory.md for enumerating git repos and triaging which are stale or safe to clear.
