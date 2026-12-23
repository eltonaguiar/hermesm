# Windows-Specific Quirks

Hermes runs natively on Windows (PowerShell, cmd, Windows Terminal, git-bash
mintty, VS Code integrated terminal). Most of it just works, but a handful
of differences between Win32 and POSIX have bitten us — document new ones
here as you hit them so the next person (or the next session) doesn't
rediscover them from scratch.

### Input / Keybindings

**Alt+Enter doesn't insert a newline** — Windows Terminal (and mintty) grab it
for fullscreen before prompt_toolkit sees it. Use **Ctrl+Enter** instead (the
CLI binds it to newline on Windows; raw Ctrl+J does the same, harmlessly).
To inspect how your terminal reports a keystroke, run
`python scripts/keystroke_diagnostic.py` from the repo root.

### Config / Files

**HTTP 400 "No models provided" on first run** — `config.yaml` was saved with
a UTF-8 BOM (Notepad does this). Re-save as UTF-8 without BOM;
`hermes config edit` writes correctly.

### `execute_code` / Sandbox

**WinError 10106** from the sandbox child process — it can't create an
`AF_INET` socket. Root cause is usually Hermes's env scrubber dropping
`SYSTEMROOT`/`WINDIR`/`COMSPEC` (Python's `socket` needs `SYSTEMROOT` to find
`mswsock.dll`), not a broken Winsock LSP. The `_WINDOWS_ESSENTIAL_ENV_VARS`
allowlist in `tools/code_execution_env.py` covers it; if you still hit it,
echo `os.environ` inside an `execute_code` block to confirm `SYSTEMROOT` is set.

### `terminal` fails EVERY command with a bash parse error

**Signature:** every `terminal` call returns
`bash: -c: line N: syntax error: unexpected end of file from 'if' command on line N-1`, while
`bash -c "echo hi"` (and `bash -l -c`) run fine when spawned directly from Python.

**Cause is the command-line length, not bash and not the rc files.** The tool prepends the
session's carried shell state (exported functions plus variables, mirrored to
`$HERMES_HOME/cache/terminal/hermes-snap-<session>.sh`) to your command and passes the whole
string through `bash -c`. Windows caps a `CreateProcess` command line at 32,767 characters, so
once that snapshot approaches ~32 KB the script is truncated mid-construct and bash reports the
cut `if` as a syntax error. A 2,400-line / 82 KB snapshot (86 exported functions) is enough, and
it grows all session as commands export more state.

Confirm in this order and stop at the first hit:

1. Spawn `bash -c "echo hi"` yourself — works ⇒ bash is fine, the assembled string is the problem.
2. `bash -n` each `hermes-snap-*.sh` — passing does NOT exonerate them. Each file is valid; the
   concatenation is what gets cut, so a clean `bash -n` is expected in the broken state.
3. Compare snapshot size with 32,767 bytes. Moving or deleting the snapshots does not repair a
   live session (the state is already in the gateway's memory) — only a fresh start with the
   setting below changes it.

**Fix:** `hermes config set terminal.persistent_shell false` (default `true`). Each command then
starts from the login environment instead of replaying the accumulated snapshot, so the wrapper
stays far below the limit. It is read at gateway start: a running gateway keeps replaying the old
snapshot until it restarts, so report the fix as pending rather than live, and do not kill the
gateway mid-session to apply it.

Why it matters beyond one session: cron jobs that pin `terminal` in `enabled_toolsets` still
report success while their tool does nothing — check for this signature before trusting a run
whose output is empty.

### Testing on Windows

Prepare the checkout through PM first. With its Python 3.14, build an independent
test environment at a fresh path:

```powershell
python -m pm.build_env --source . --out .venv --group dev --group test
```

The output must not exist. Before regeneration, stop its processes and explicitly
remove only that disposable environment. Do not install into the application
payload or modify a selected dependency generation.

Run the canonical runner through Git Bash:

```bash
scripts/run_tests.sh tests/foo/test_bar.py -v --tb=short
```

The runner discovers `.venv/Scripts/python.exe`, clears credentials and
`PYTHONPATH`, and isolates each test file. For an external test environment,
set `HERMES_PYTHON` to its Python executable. PM shell activation alone does
not supply pytest after the runner clears `PYTHONPATH`.

### Path / Filesystem

**Line endings.** Git may warn `LF will be replaced by CRLF`. Cosmetic — the
repo's `.gitattributes` normalizes. Don't let editors auto-convert committed
POSIX-newline files to CRLF.

**Forward slashes work almost everywhere.** `C:/Users/...` is accepted by
every Hermes tool and most Windows APIs. Prefer forward slashes in code
and logs — avoids shell-escaping backslashes in bash.

**npm `.cmd` shims and bare interpreter names fail with `Access is denied.`**
A global npm bin (`agentmemory.cmd`, `npm.cmd`) resolves a bare `node`/`python`
through `PATHEXT`, which lands on the WindowsApps execution alias; in a
non-interactive context (scheduled task, detached child, sandbox) that alias is
refused and the launcher dies with one line of `Access is denied.` and no other
trace — a silent no-op. Call the interpreter by absolute path plus the script
file instead:

```bat
"C:\Program Files\nodejs\node.exe" "%APPDATA%\npm\node_modules\<pkg>\dist\cli.mjs" < nul
```

and for npm itself: `node "C:\Program Files\nodejs\node_modules\npm\bin\npm-cli.js" <args>`.
When a boot task or detached launcher "looks correct" but the service never
comes up, test the exact task command with the service stopped, then poll the
service's port — do not infer success from the task's exit code.

