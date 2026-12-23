---
name: mini-swe-agent-dispatch
description: Use when dispatching mini-swe-agent (mini) on Windows.
---

# Dispatching mini-swe-agent on Windows

`mini` (mini-swe-agent, installed at
`C:/Users/zerou/AppData/Local/Programs/Python/Python314/Scripts/mini`) is a
shell-command SWE agent configured against the local FreeLLMAPI router:

- Global env: `C:/Users/zerou/AppData/Local/mini-swe-agent/mini-swe-agent/.env`
  (`MSWEA_MODEL_NAME='openai/auto'`, `OPENAI_API_BASE=http://127.0.0.1:31415/v1`).
- A fork with its own AGENTS.md lives at `C:/Users/zerou/mini_swe_agent_fork`.
- Windows runbook for the agent itself: `C:/Users/zerou/AGENTS-mini.md`.

## The one hard rule: it needs a real console

Its prompt_toolkit TUI raises `NoConsoleScreenBufferError` when run in the
foreground MSYS bash wrapper, under `winpty` without a tty, and when launched
as a fully detached process (`DETACHED_PROCESS`) or with no console at all.
It needs a console/PTY. There are two working ways, both verified.

### Way A - hidden + terminable launcher (preferred, `C:/Users/zerou/diag/mini_hidden.py`)

Uses a ConPTY (pywinpty, already installed) so mini gets a pseudo-console with
NO visible window, logs to `mini_hidden.log`, and can be killed to reclaim
resources. `start` spawns the loop with `CREATE_NO_WINDOW` ONLY - do NOT add
`DETACHED_PROCESS`, it breaks ConPTY and the child dies silently at 0 bytes.

```
PY=C:/Users/zerou/AppData/Local/Programs/Python/Python314/python.exe
cd /c/Users/zerou/diag
$PY ./mini_hidden.py start "<task>" --workdir "C:/path/to/dir" --limit 0.5
$PY ./mini_hidden.py status     # RUNNING/not + log tail
$PY ./mini_hidden.py tail 4000  # more of the log
$PY ./mini_hidden.py stop       # taskkill /T /F the whole tree
```

Pass `--workdir` as a native `C:/...` path (an MSYS `/c/...` path makes the
detached child fail). Run mini's own commands in the task as plain
`python file.py` - it is cmd.exe on Windows. `--exit-immediately` is passed so
the TUI does not wait for input at the end.

Also pass the launcher script itself as a native path: invoke
`$PY C:/Users/zerou/diag/mini_hidden.py ...` (or `cd` there and use
`./mini_hidden.py`). Native python does not translate MSYS `/c/...`, so
`/c/Users/.../mini_hidden.py` becomes `C:\c\Users\...` and fails with
`can't open file`.

Lifecycle (verified): `start` prints the pid and writes `mini_hidden.pid`;
`status` shows RUNNING + a log tail; `stop` runs `taskkill /PID <pid> /T /F`,
killing the whole tree (mini + its cmd children) and freeing resources. The
run appends to `C:/Users/zerou/diag/mini_hidden.log`.

### Way B - Hermes PTY session (interactive, in this chat)

```
terminal(background=true, pty=true,
  command='cd <workdir> && mini -y --exit-immediately -l 0.5 -t "<task>"')
```

Then `process_manage(action='wait', session_id=..., timeout=180)` and
`process_manage(action='submit', session_id=...)` to press Enter at the finish
prompt. Equivalent to `tmux capture-pane` / `send-keys`; good when you want to
watch it live in the conversation.

## Flags

- `-y` yolo (no confirmation), `--exit-immediately` (do not prompt at the end),
  `-l <usd>` cost limit (`-l 0` disables), `-t "<task>"`, `-m <model>`,
  `-o <trajectory.json>`.
- Latest trajectory: `C:/Users/zerou/AppData/Local/mini-swe-agent/mini-swe-agent/last_mini_run.traj.json`.
- Model value must carry an explicit provider prefix: `freellmapi/auto` works, `auto:fast` is rejected as unknown.

## Dispatching mini for GitHub triage

A reliable task shape for triaging a repo (issues/PRs) with mini, since it has
`gh` available and is authenticated:

- Give it the repo explicitly: "Always pass `-R owner/repo`."
- State the guardrails in the task: READ-ONLY plus posting exactly ONE comment
  per item - do NOT close issues, merge PRs, push, or edit repo files.
- Tell it cmd.exe rules: no bash pipelines (`head`/`grep`/`sed`), write comment
  text to a file with `python` (there is no heredoc), then
  `gh issue comment N -R ... --body-file FILE` (or `gh pr comment`).
- Fetch with `gh issue view N -R ... --json title,body,comments` /
  `gh pr view N -R ... --json title,body,files,statusCheckRollup`.

VERIFY the result yourself afterwards - do not trust its "all posted" claim:
`gh issue view N --json comments --jq '.comments[-1]'` (and `gh pr view` for
PRs) to confirm each comment actually exists on GitHub.

## Console popups

The child commands mini runs (`cmd.exe /c ...`) pop a console window when the
parent has none. `minisweagent/environments/local.py::_run` was patched to pass
`creationflags=CREATE_NO_WINDOW` on Windows, which suppresses the popups while
keeping captured stdout. If mini is reinstalled, re-apply that patch.

## Do not trust its narration

Its closing message can claim "no source change was necessary" even after it
edited the file. ALWAYS verify the artifact yourself (read the file, re-run the
program) before reporting success.
