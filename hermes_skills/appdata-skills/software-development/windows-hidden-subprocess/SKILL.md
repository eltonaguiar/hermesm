---
name: windows-hidden-subprocess
description: Use when spawned processes flash console windows.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [windows, subprocess, console, popup, cmd, conhost, sysmon]
    related_skills: [windows-native-path-mangling, windows-host-audit, hermes-windows-git-storm]
---

# Hiding console windows from spawned processes (Windows)

Rule: a console-mode child (`cmd.exe`, `powershell.exe`, `git.exe`, `bash.exe`, `node.exe`, `npx`) started from a GUI or console-less parent gets its OWN console window unless the caller passes `CREATE_NO_WINDOW`. Fix the caller; do not chase the window.

## Fix the caller

- Python: `subprocess.run/Popen(..., creationflags=subprocess.CREATE_NO_WINDOW)` (`0x08000000`). Same for `asyncio.create_subprocess_exec(..., creationflags=...)`.
- Prefer argv lists over `shell=True`: `shell=True` is `cmd.exe /c`, one console per call.
- `.cmd`/`.bat` targets: `CreateProcess` cannot run them directly, so they always go through `cmd.exe`. Editing the wrapper's contents cannot hide the `cmd.exe` console; patch the caller instead.
- MCP servers or plugins whose command is `npx`: the client spawns `cmd /c npx.CMD ... mcp`. Point the config at a small Python launcher that runs `npx` with the flag (launcher beside the plugin's `mcp.json`; config command becomes `python -m <launcher>`). `python -m npx` does NOT work: npx is a node CLI, run it by name.
- The flag is not inherited: a hidden parent can still spawn a visible grandchild (`cmd /c wrapper` -> `powershell`).
- **Windows cmd.exe pitfall**: bare `mini` loads `mini.yaml` (no Windows rules); model emits `ls`/`pwd`/`find` → cmd.exe `'ls' is not recognized`. Always launch via `mini.bat` wrapper (`cmd //c "C:/.../mini.bat ..."`) or pass `-c windows_shell.yaml` explicitly. **Also**: pi does not accept `--cost-limit` or `--limit`; budget is controlled by the model/provider you pick. Prefer `--model "freellmapi/auto"`; `auto:fast` is not a known freellmapi model and triggers a "Using custom model id" warning.

## An hourly task can still flash every few seconds

Before blaming a sub-minute loop, count spawns *per run*, not per schedule tick. A scheduled
task on a 1-hour trigger can produce hundreds of popups inside one run:

- `gha_hourly.py` was scheduled `PT1H` yet flashed a console every few seconds for minutes.
  Cause: `token()` shelled out to `gh auth token`, and `get()` called `token()` on every
  request. ~445 workflow entries = ~445 `gh.exe` spawns per run, one window each.
- Fix the *call site*, not just the flag: memoise the expensive helper so it runs once per
  process (`_TOKEN` global), and only then add `creationflags=CREATE_NO_WINDOW` as
  defence-in-depth. Verified by monkeypatching `subprocess.check_output` to count: 445
  `token()` calls produced **1** spawn after the cache, 0 when `GH_TOKEN` is already set.
- Symptom shape to recognise: the flashing window's title is the child binary itself
  (`C:\Program Files\GitHub CLI\gh.exe`), the parent is `pythonw.exe`, and the cadence matches
  the loop body rather than the scheduler. `pythonw` has no console, so EVERY console child it
  starts gets a fresh window.
- Check whether a helper called inside a loop is itself spawning: `grep -n "subprocess" file.py`
  and look for the helper being invoked in the hot path (`"Bearer " + token()`), not just
  top-level calls.

## Attribution traps (measured 2026-12-21)

- **Your own probe is a suspect.** Sampling `Win32_Process` with `powershell -Command` spawns
  conhosts; they appear parented to `bash`/`powershell` and vanish in ~1 s. Take the baseline
  BEFORE you start probing and pass `creationflags=CREATE_NO_WINDOW` on every probe, or you will
  attribute your own noise to the target.
- **Persistent vs transient:** a storm leaves conhosts whose parent is already gone. Enumerate
  `ParentProcessId` and resolve it; kill only where the parent is dead (`Get-Process -Id` returns
  null). Live-parent conhosts are real open console apps the user is using - deleting them closes
  his windows.
- **Refuting a peer claim needs the same rigor:** a keepalive on a 1-minute trigger cannot produce
  "several per minute". Verify the constant, not the story - `grep -n "NF =" script.py` showed
  `NF = 0x08000000` on both spawns, i.e. already hidden. The decisive evidence was the flashing
  window's title naming the child binary (`...\gh.exe`) plus its parent PID resolving to the
  offending scheduled script.

## Diagnose who is flashing windows

1. Query Sysmon Event ID 1 (process create) in `Microsoft-Windows-Sysmon/Operational`; filter `cmd.exe`/`powershell.exe`, group by `ParentProcessId` + `ParentImage`, then resolve parent PIDs to command lines from the same event stream (parents have usually exited; PIDs are reused, so match by timestamp order, not by looking up live PIDs).
2. Check what is actually VISIBLE: run `scripts/list_visible_consoles.py`. `CREATE_NO_WINDOW` still creates a conhost without a window, so conhost presence is NOT evidence of a popup.
3. Common spawners: scheduled tasks (`schtasks /query /fo list`), profile MCP configs, and gateway-relaunched helper scripts that cycle every minute or so (each cycle is a fresh popup source).
4. **Verification (added 2026-12-18)**

- `CREATE_NO_WINDOW` suppresses the console window but conhost may still be created; visible-window checks (`tasklist /FO CSV /NH`, `EnumWindows`) are the ground truth.
- Process counts alone cannot confirm the fix; Sysmon Event ID 1 grouping by ParentProcessId + timestamp order is the diagnostic method.
- A `conhost` process with an empty window title is expected even after the fix; only a top-level visible window counts.
