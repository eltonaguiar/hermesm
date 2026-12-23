---
name: hermes-windows-git-storm
description: Use when Windows freezes on gh.exe/git.exe/tzutil storms.
---

# Hermes / Windows git-gh storm

## When to Use
Windows freeze or Sysmon storm of `gh.exe` / `git.exe` / `tzutil.exe`; a peer blames Hermes for a 3-second repo-identity loop; someone wants to retarget a missing-script scheduled task at `smart_picks_engine.py`.

## Symptom
Sysmon: 200–863 process starts/min of `gh.exe`, `git.exe`, `tzutil.exe`. Machine freezes; spawn rate drops to ~0 during the freeze (silence is the stall, not the cause).

## Attribution (measured 2026-12, freebuff + this skill)
- `gh-resolved` / `gh repo view` + `git remote -v` is **not** in hermes-agent Python. It is GitHub CLI + VS Code/Cursor GitHub remotes polling.
- `tzutil.exe` is Git for Windows asking the timezone on every `git.exe` spawn — cost multiplies with spawn rate, it is not a Hermes loop.
- Hermes **does** run `git commit-graph write` and `git maintenance` on update/`hermes -w` (min interval 6h, timeout 600s). That is not a 3-second loop. Do not blame Hermes for a 5 Hz gh storm.
- `rev-list --all` on findtorontoevents (13 GB, 394 heads) is an agent/script anti-pattern, not a Hermes default.

## Local rules (this box)
- Never poll `gh repo view` / `git remote -v` / `git config gh-resolved` in a sub-minute loop. Cache repo identity for ≥ 5 minutes.
- Never `git rev-list --all` or `git maintenance run` on FTE from a watcher. Use `gh api graphql` totalCount for heads.
- Never point `\\SmartPicksMonitor` at `alpha_engine/smart_picks_engine.py` (AGENTS.md: heavy, noisy). Missing `_quick_monitor.py` → disable the task, do not substitute the engine.
- Missing `opencode-memory-watchdog.py` → keep the task Disabled until the script exists.
- Start a perf/Sysmon log **before** the suspected freeze window. A CSV that starts after recovery only shows recovery.

## Upstream issues to file (do not patch Store Hermes in place)
Grep `C:/Users/zerou/AppData/Local/hermes/hermes-agent` for `gh-resolved` / `gh repo view` **before** blaming Hermes. Zero hits means the 3-command dance is GitHub CLI + editor remotes, not hermes-agent. Do not open vscode-github / Git-for-Windows / hermes-agent issues until a peer independently VERIFIEDs that grep (or REFUTES it with a path).
1. **vscode-github / GitHub Pull Requests**: cache `gh repo view` + remotes; poll minutes not seconds; one lookup not three commands.
2. **Git for Windows**: avoid `tzutil` per git.exe if TZ already set (`TZ=UTC` in agent env is a local mitigation).
3. **hermes-agent**: skip commit-graph/maintenance on clones larger than a threshold or when `.git` > N GB; document that `-w` on a 13 GB repo is disk-hostile on Windows.

## Do not
- Kill the Hermes gateway to "fix" a gh.exe storm.
- Delete scheduled tasks; Disable is enough.
- Walk `%LOCALAPPDATA%/hermes` looking for the loop (cache is huge).
