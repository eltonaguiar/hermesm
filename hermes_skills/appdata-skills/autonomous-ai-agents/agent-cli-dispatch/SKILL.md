---
name: agent-cli-dispatch
description: Dispatch pi, WSL a0 or mini as tracked, killable runs.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [dispatch, subagents, pi, a0, mini, wsl, process-management]
    related_skills: [mini-swe-agent-dispatch, opencode-tui-followup, agent-session-supervision, coms]
---

# Agent CLI dispatch (pi / WSL a0 / mini)

## When to Use

Use when you want to hand a task to a local agent CLI (pi, WSL a0, mini) in the background, watch its output while it works, or stop it - especially when the user has their own interactive instances of the same CLI running and a name-based kill would hit them.

Run local agent CLIs as isolated background jobs whose output you can monitor and whose processes you can kill WITHOUT touching the user's own interactive instances.

Tool: `C:\Users\zerou\hermesm\tools\agent_dispatch.py` (stdlib only, run with the Hermes venv python).

## Headless invocations (verified on this host)

| Agent | Command | Notes |
|---|---|---|
| pi | `pi -p "<prompt>"` | Also `--mode json` / `--mode rpc`. Bin: `C:\Users\zerou\.pi\agent\bin\pi.CMD` |
| mini | `mini -y --agent-class default -o <traj.json> -t "<task>" -m freellmapi/auto -l 0.1` | `--agent-class default` is mandatory (default interactive agent needs a real console). Model must carry an explicit provider prefix (`freellmapi/auto`, not `auto:fast`). Cost limit is `-l`, NOT `--cost-limit`. Bare `mini` runs under cmd.exe with no shell builtins (`ls`, `grep`, `pwd`, `find`, heredocs fail) — use `mini.bat` wrapper or `-c windows_shell.yaml` to inject the Windows mandate. Bin: `C:\Users\zerou\AppData\Local\Programs\Python\Python314\Scripts\mini`. |
| a0 (WSL) | `printf '<prompt>\n/exit\n' | a0` | a0 is a TUI (a0lite); piping a prompt plus `/exit` makes it one-shot. Runs in WSL Ubuntu via `/usr/local/bin/a0`. |
| opencode | `opencode run --auto "<prompt>"` in a workdir | Headless. `--auto` auto-approves permissions; `-c/--continue`, `-s <session>` resume. On PATH as `opencode.CMD`; `kilo.CMD` and `claude.CMD` sit beside it. Run it with `terminal(background=true, notify=true)` and `2>&1 | tail`, not through `agent_dispatch.py` (which only knows pi/mini/a0). |

## Usage

```
python agent_dispatch.py start  --kind pi|mini|a0 --prompt "..."   # prints runid
python agent_dispatch.py status --runid <id> [--tail 30]
python agent_dispatch.py list
python agent_dispatch.py kill   --runid <id>
```

Every run gets `<runid>` = `hx-<kind>-<stamp>-<rand>`, embedded in the prompt, plus under `~/.hermes/dispatch/`: `<runid>.log` (stdout+stderr), `<runid>.json` (registry: pid, kind, paths), `.work/` (cwd), `.traj.json` (mini).

## Rules that keep kill safe

1. **Never kill by image name** (`taskkill /IM pi.exe` or `pkill a0` would hit the user's own sessions). Kill by the recorded PID, or on WSL by the run-id marker.
2. Windows agents: `taskkill /PID <pid> /T /F` (the registry's PID is the direct child; `/T` takes its tree).
3. WSL a0: each run writes `/tmp/<runid>.sh` inside WSL; kill matches that script path (`pkill -f /tmp/<runid>.sh`), which only ever matches our run.
4. Always `status` before and after kill; a run is only really dead when `state=exited` and no `<runid>` process remains (`pgrep -af <runid>`).

## Two-worker second opinion

When the ask is "have two agents evaluate this approach", give each a *different output path* (e.g. `rollup_proposal_pi.md` / `rollup_proposal_opencode.md`) and a pointer to one shared input file. They then run in parallel without colliding, and you diff two artifacts instead of two transcripts. Verify each wrote its file before you believe the worker ran — a dispatched agent that printed a plan to stdout has produced nothing you can cite.

## Pitfalls

- Launch with `CREATE_NO_WINDOW` (no flashing console) and stdin=DEVNULL, stdout to the log file.
- A child of the Hermes code-runner dies when the kernel is recycled; for services that must outlive you use WMI `Win32_Process.Create` (see `openhands-agent-canvas-ops`). Short-lived dispatched agents are meant to finish within the turn, so plain Popen is fine.
- Inherit no `PYTHONPATH`/`VIRTUAL_ENV` when the child is Python-based (uvx/venv confusion crashes with foreign-package ImportErrors).
- mini prints noisy pydantic UserWarnings - harmless.
- Monitor with `status --tail N` rather than reading the whole log; logs can be large for long runs.
