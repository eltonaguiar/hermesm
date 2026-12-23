---
name: windows-native-path-mangling
description: "Use when calling native Windows tools from bash here."
version: 1.2.0
platforms: [windows]
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [windows, path, msys, git-bash, powershell, terminal]
    category: software-development
---

# Windows Native Tool Path Mangling (Hermes on git-bash/MSYS)

On this Windows host, `terminal` runs through bash (git-bash / MSYS). Native Windows executables (python, git.exe, node, curl.exe, ollama, pwsh) do **NOT** receive MSYS path translation — passing `/c/Users/...` to them fails with "cannot change to / No such file or directory" (the tool reads it as the phantom `C:\c\Users\...`).

## When to Use

- Any terminal command that hands a path to a native Windows program (python, git, node, curl, ollama, pwsh).
- A native tool just failed with "cannot change to / No such file or directory", "not found", or an error echoing a `/c/...` or `/mnt/c/...` path.
- A tool returned a path in `/c/` or `/mnt/c/` form and you must use it for a further file operation.
- You are about to send a multi-line script through `ssh '...'` or run `powershell.exe` from bash.

## Windows Path Policy (anchor rule)

- Operating on a native Windows environment.
- **NEVER** use MSYS/Git Bash paths (`/c/Users/...` or `/mnt/c/...`) with native Windows tools.
- **ALWAYS** use Windows-native absolute paths (`C:\Users\...` — quoted when they contain spaces) or relative paths.
- If a tool returns a path in `/c/` format, immediately normalize it to `C:\` before using it in any subsequent file operation.
- Prefer PowerShell for shell commands; `pwd` in PowerShell returns `C:\`, not the mangled `/c/`.

## The reliable fix: pick one shell convention, don't mix

- **Windows-native tools and file operations → use PowerShell** (`pwsh` / `powershell.exe`) and quoted absolute Windows paths `C:\repo\file`.
- **bash builtins** (`cd`, `ls`, `grep`, `find`, `head`) accept MSYS paths `/c/Users/zerou/...`.
- If you must stay in bash for a native tool, either pass `C:/Users/...` (forward slashes work) or disable conversion ONLY for that command:

```bash
MSYS_NO_PATHCONV=1 python "C:\repo\file.py"
```

Use `MSYS_NO_PATHCONV=1` selectively for the single affected command; do not set it globally. For commands that genuinely need POSIX args, run them from a POSIX shell instead.

## Proven patterns

```bash
# WRONG — python is native; /c/ gets mangled
python /c/Users/zerou/script.py

# CORRECT
python "C:/Users/zerou/script.py"
# or
python "C:\Users\zerou\script.py"
# or (from bash, disable conversion for this command)
MSYS_NO_PATHCONV=1 python "C:\Users\zerou\script.py"
```

```bash
# git (native) needs native path
git -C "C:/Users/zerou/repo" status
```

### A native tool that ACCEPTS a path can still MISPLACE it silently

`git worktree add /c/Users/me/wt origin/main` reports success but creates the worktree at the phantom
`C:\c\Users\me\wt` — the leading `/c` is read literally as a directory under the drive root. Nothing
fails; the damage surfaces on the next `cd /c/Users/me/wt` as a misleading "No such file or directory",
and `git worktree list` is the only place the real (doubly-nested) path shows up.

- Pass the native path: `git worktree add C:/Users/me/wt origin/main`.
- After ANY native command that writes to a path you supplied, confirm where it landed
  (`git worktree list`, `ls` the parent) before using it — a silent success is not a correct location.

## Native executable path contains spaces (e.g. git.exe)

A shell variable holding a native exe path with spaces splits on the space at every UNQUOTED
use, silently mangling the command (`C:/Program: No such file or directory`):

```bash
GIT="C:/Program Files/Git/cmd/git.exe"
$GIT status          # WRONG — splits into "C:/Program" + "Files/Git/..."
"$GIT" status       # RIGHT — quoted expansion
```

Past a couple of invocations, the robust pattern is a zero-space wrapper script that the shell
can always call unquoted:

```bash
# gitw.sh
#!/usr/bin/env bash
exec "C:/Program Files/Git/cmd/git.exe" "$@"
# then:  bash gitw.sh status   (works everywhere, no quoting juggling)
```

## Never synthesize an interpreter path — copy the literal

Building the python/git exe path with string surgery (`PY.replace(...)`, f-strings over a partial path,
`os.path.join` on a fragment you retyped) yields a path that LOOKS right and fails with
`FileNotFoundError: [WinError 2] The system cannot find the file specified` — which reads like a missing
tool rather than a typo, so you go debugging the environment instead of your own string.

- Paste the literal path once into a module-level constant and reuse that constant everywhere.
- Inside Python, use `sys.executable` for the interpreter and `shutil.which("git")` for git; never
  reconstruct either from text.
- When you must call a specific bundled interpreter (an app payload, a venv), read it from a single
  `print(sys.executable)` / directory listing and copy the output verbatim.

## A PATH hit can be an MSIX-packaged shim that refuses to launch from a stripped env

`shutil.which("ssh")` on this host resolves inside a packaged app payload
(`C:\Program Files\WindowsApps\NousResearchInc.HermesAgent_*\...\usr\bin\ssh.EXE`). Launching that path with
`subprocess.run([...])` from a **cleaned** environment (the usual `PYTHONPATH`/`PYTHONHOME`-stripped child env) fails
with `PermissionError: [WinError 5] Access is denied` **before the process starts**, while the same command works from an
interactive shell — so a probe or guard reports the tool "broken" and the failure looks like a permissions problem in
your own code.

- **Resolve to the system copy first, PATH second**, and record which binary you used:
  `C:\Windows\System32\OpenSSH\ssh.exe` / `scp.exe` for OpenSSH; the same reasoning applies to any tool that also ships
  inside an app payload (git, curl, node, gh). For `gh` on this host the working system copy is
  `C:\Program Files\GitHub CLI\gh.exe` — the `where gh` hit inside the Hermes app payload returns
  `Access is denied.` even though `gh auth status` works from an interactive shell.
- **Treat `WinError 5` on a launch as "wrong binary", not "missing rights".** Print the resolved path in the failure
  message; a bare tool name in an error hides this class entirely.
- The same resolver pattern is what you want in a scheduled probe: a guard that runs unattended must never depend on an
  interactive shell's PATH.
- **A bare `"git"` in `subprocess.run(..., cwd=...)` is the same trap.** On this host it resolves to the WindowsApps
  alias and raises `PermissionError [WinError 5]` before the process starts whenever `cwd=` is passed — while the
  identical call without `cwd=` works. Any tool of yours that shells out to git must resolve the binary once
  (`$GIT_BIN` → `C:/Program Files/Git/cmd/git.exe` → `shutil.which("git")`) and print the resolved path on failure.
- **Never wrap that call in a bare `except Exception: return set()/[]`.** Doing so converts the launch failure into an
  empty result, so the feature reports "nothing found" instead of "git could not start", and you debug the data rather
  than the launcher. Catch narrowly, and fall back to a documented answer (e.g. "skipped: git unavailable") that is
  visible in the output.

## Running a shell SCRIPT: `bash` on PATH may be WSL, not git-bash

When Python (or any launcher) runs `["bash", script]`, PATH resolution can land on
`C:\Windows\System32\bash.exe` — the **WSL** shell — which then reports
`/bin/bash: /c/Users/...: No such file or directory` for a file that plainly exists, and exits 127
with empty output. That reads like a missing script rather than a wrong interpreter.

- **Call git-bash by absolute path** for script execution and syntax checks:
  `C:/Users/<user>/AppData/Local/hermes/tools/git-2.56.1+1-win32-x64/usr/bin/bash.exe` (copy the literal
  from `where bash`, never synthesise it).
- **Pass the script as a Windows path** (`C:/Users/.../x.sh`) to that binary; it accepts both forms, while
  WSL accepts only `/mnt/c/...`.
- **Confirm which shell you got before debugging the script**: a 127 with *empty* stdout and a stderr line
  naming `/bin/bash` plus a `C:` path is the WSL mismatch, not a syntax error. `bash -n` returning 127 for
  every file is the same tell — never report "the workflow's shell blocks are invalid" off that run.
- **Loopback is per-machine too: `127.0.0.1:<port>` inside bash is NOT Windows' loopback.** The `curl` on PATH in bash can be a Linux build (`/usr/bin/curl` → `curl --version` says `x86_64-pc-linux-gnu`), so a Windows-local service on 127.0.0.1 (the FreeLLMAPI router on :31415, Chrome CDP on :9240) refuses the connection from bash (rc 7, `http_code 000`) while external sites return 200 in the same shell. `Get-NetTCPConnection` showing the port LISTENING does not contradict that — the listener is on the Windows side. Probe local Windows services from PowerShell (`curl.exe`) or via the LAN IP; check `curl --version | head -1` before concluding a service is down.

## Launching a Python child: absolute interpreter + scrubbed env

A child process that fails in the **loader** never runs Python at all: you get
`python.exe - Application Error — The application was unable to start correctly (0xc0000142)` as a Windows
dialog, no traceback, empty stdout/stderr, **no Application-log or WER entry**, and no way to attribute it
afterwards. Treat it as a launch-environment bug, not a code bug:

- **Pass the interpreter by absolute path.** `C:\Users\<user>\AppData\Local\hermes\tools\python-3.14.9+<build>\python.exe`
  (or `sys.executable`). A bare `python` resolved from a stripped environment can land on the **0-byte
  App Execution Alias** at `%LOCALAPPDATA%\Microsoft\WindowsApps\python.exe`, which is last on PATH and is the
  usual source of that dialog.
- **Pop `PYTHONPATH` and `PYTHONHOME` from the child env.** Hermes sets `PYTHONPATH` to its own venv
  site-packages plus a per-session kernel dir; a foreign interpreter inheriting it loads packages built for a
  different build and can fail before `__main__`. Measured nuance: pointing `PYTHONPATH` at the venv
  site-packages alone did **not** reproduce 0xc0000142 (the alias and a standalone 3.14 both still started,
  rc=0) — so do not blame the env var on its own; it is one of two coupled causes.
- **Never set the child's cwd to a DLL-heavy directory** (a vendor app dir with `jpeg62.dll`, `libcrypto-3-x64.dll`,
  `python3.dll`, etc.). Windows resolves same-named DLLs from the cwd first, and a bitness mismatch also ends in
  0xc0000142. Run scratch work from the scratch dir.

```python
import os, subprocess, sys
env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")}
subprocess.run([r"C:\...\python.exe", "-c", "print(1)"], env=env, cwd=scratch)
```

Diagnose in this order: run the same binary with `-c "print(1)"` (rc 0 proves the binary is fine), then
reproduce the failing launch while varying **only** cwd, then only the env. Report which factor flipped it;
"python is broken" is not a finding when the interpreter starts clean in isolation.

## Scratch files

Scratch dir: `C:\Users\zerou\AppData\Local\hermes\cache\scratch`. When a native tool must read a scratch file, pass the native path (see patterns above) — do NOT assume `$TMPDIR` is this directory (see the `/tmp` bullet below).

- For a Python script that lives in the scratch dir, `cd /c/Users/zerou/AppData/Local/hermes/cache/scratch && python3 script.py` (bare relative filename) is the least fragile invocation — it needs no path conversion at all and avoids the `C:\c\...` phantom-prefix error. Reach for this before composing a full `C:/...` argument.
- Do NOT create a scratch script with a bash heredoc (`cat > "$TMPDIR/x.py"`) and then run it with native python — the shell's `$TMPDIR` expansion and the native tool's own resolution disagree (observed: heredoc wrote to a path native python resolved as `C:\tmp\x.py` → "can't open file ... No such file or directory"). Create scripts with `write_file` instead (it returns a verified `resolved_path`) and hand that exact path to the native tool.
- **bash's `/tmp` is MSYS's own temp, not `C:\tmp`.** A file written by a bash redirect (`cmd > /tmp/x.json`) exists for bash (`ls /tmp/x.json` shows it) but native Python resolves `/tmp/x.json` to `C:\tmp\x.json` and raises `FileNotFoundError`. In this bash terminal `$TMPDIR` itself has been seen expanding to `/tmp`, so native tools looked for `C:\tmp/...` and found nothing. For anything a native tool must read, use an explicit `C:/Users/<user>/AppData/Local/hermes/cache/scratch/...` path (or a relative name after `cd`ing into the scratch dir).
- **A native linter given a non-existent path can warn, print `All checks passed!`, and exit 0 — a silent green over zero files.** Observed with ruff: `ruff check --select F821 --no-cache "$TMPDIR/f821_check"` printed `warning: Failed to lint C:\tmp\f821_check: The system cannot find the file specified. (os error 2)` followed by `All checks passed!` (rc 0). Pass an explicit `C:/Users/...` path, treat any `Failed to lint` warning as a hard failure, and assert the tool actually saw your files (file count / per-file lines) rather than trusting rc 0 and a green summary.

## Two hosts in one task: Windows Python writes `C:\tmp`, WSL bash reads `/tmp`

When `execute_code` (a **Windows** Python) and `bash -lc` (which may be **WSL**) share a task, `/tmp` means two
different directories. A file written by the Python side as `/tmp/x.py` lands in `C:\tmp\x.py`; WSL's `python3 /tmp/x.py`
looks in the WSL filesystem and reports no such file. Nothing is "missing" — they are different machines.

- **Bridge on the `/mnt/c` side**, never the reverse: write with Windows Python to `C:/tmp/x.py`, then call
  `python3 /mnt/c/tmp/x.py` from WSL. `/mnt/c` is the only path both see.
- Keep the write and the run in the SAME call when the file matters — a kernel restart can lose the WSL side's `/tmp`
  while the Windows-side file survives, so a two-call sequence can half-work and look flaky.
- Editing a WSL-owned file is the mirror image: write it from the WSL side (`cat > /root/repo/f <<'EOF' … EOF`) or
  reach it as `//wsl.localhost/<distro>/root/...`, and do not assume `C:/root/...` exists.

## Read exit codes from `subprocess`, not from an echoed `$?`

`bash -lc "cmd; echo rc=$?"` launched from Windows Python can report `rc=0` for a command that failed — observed with
`false; echo false_rc=$?` printing `0`. The echoed value passes through the command-string quoting and is not the
child's status.

- Use `subprocess.run([...]).returncode`, or write the code to a file and run it, when the exit status IS the finding
  (a guard that must fail, a test suite, a checker you are about to claim is green/red).
- The same caution applies to `$?` captured through nested `bash -c` strings inside a workflow `run:` block: quote the
  PIPESTATUS/rc explicitly or assert on a written artefact instead.

## Quoting & PowerShell

- For anything beyond a trivial one-liner, **write the PowerShell to a `.ps1` file and run `powershell.exe -NoProfile -ExecutionPolicy Bypass -File "C:\path\script.ps1"`** — inline `-Command` strings from bash keep breaking: bash interpolates `$`/`$_`/`@{}` (even when escaped, the escaping itself mangles), single quotes collide with quotes inside the PowerShell (regex, `Where-Object` filters, `@{n=...}` hashtables), and long commands get truncated. A script file side-steps all of it and is retryable/editable.
- If you must use inline `-Command`, single-quote the whole command so bash does not eat `$` variables: `powershell.exe -NoProfile -Command '$m = Get-CimInstance Win32_OperatingSystem; ...'`.
- Escape `$` in double quotes (`\$`) or use single quotes.
- In PowerShell, `curl` is an alias for `Invoke-WebRequest`, not real curl — flags like `-m`/`-o` die with
  "parameter name 'm' is ambiguous". Call `curl.exe` explicitly whenever you mean the HTTP client.
- `wmic` may not print memory values on newer Windows; PowerShell `Get-CimInstance` is more reliable.
- **Registry edits: never `reg add` from bash — MSYS mangles the `/`-prefixed switches.**
  `reg add ... /v X /d "" /f` from git-bash does NOT set an empty value; the
  `/d ""` argument is dropped and the value ends up containing the literal `/f`
  (verified: `DedicatedDumpFile` became `/f`). Use PowerShell `Set-ItemProperty`
  instead, which takes no `/`-flag arguments:
  `Set-ItemProperty 'HKLM:\...\CrashControl' -Name DedicatedDumpFile -Value ''`.
  Generalise: any native Windows CLI whose switches start with `/` (reg.exe,
  schtasks.exe) is unsafe to drive from git-bash — wrap in PowerShell or prefix
  `MSYS_NO_PATHCONV=1`.

## Console children flash windows unless created hidden

Every `subprocess` call that launches a console program from the Hermes GUI app (`shell=True` → `cmd.exe`, plus `git.exe`, `gh.exe`, `bash.exe`, `node.exe`, `powershell.exe`) gets a fresh console, and Windows shows it as a popup unless the child is created hidden. A script that shells out ten times flashes ten windows even though each child exits in milliseconds.

- Pass `creationflags=subprocess.CREATE_NO_WINDOW` (0x08000000) on EVERY call on this host, and prefer argv lists over `shell=True`. A `.cmd`/`.bat` wrapper has to run as `["cmd", "/c", path]` — that `cmd` is itself a console child, so it needs the same flag.
- When the popups come from someone else's process (a dashboard relaunched every ~90s by the gateway), grep that app's source for `subprocess`, `os.system`, `Popen`, `shell=` and add the flag there; fixing only your own calls leaves the visible source running.
- **`conhost.exe` count is NOT evidence of a visible window.** A `CREATE_NO_WINDOW` console still gets a conhost; hidden consoles also show `N/A` as their title in `tasklist /V`. Enumerate what is actually on screen instead:

```python
import ctypes, ctypes.wintypes as wt
u = ctypes.windll.user32
WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
def cb(hwnd, _):
    if u.IsWindowVisible(hwnd):
        n = u.GetWindowTextLengthW(hwnd); b = ctypes.create_unicode_buffer(n + 1)
        u.GetWindowTextW(hwnd, b, n + 1)
        c = ctypes.create_unicode_buffer(256); u.GetClassNameW(hwnd, c, 256)
        pid = wt.DWORD(); u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        print(pid.value, c.value, b.value[:60])
    return True
u.EnumWindows(WNDENUMPROC(cb), 0)
```

  Console windows appear as class `ConsoleWindowClass` (or `PseudoConsoleWindow`); anything else is a real app window. Resolve each PID to a process name with `Get-CimInstance Win32_Process -Filter "ProcessId=<pid>"` before blaming a process.
- Attribute popups by PARENT, not by name: Sysmon Event ID 1 (Process Create) records `Image`, `ParentImage`, `ParentProcessId` and `CommandLine` per spawn. Query the last N minutes, group by parent, and only then blame a process:

```powershell
$ev = Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-Sysmon/Operational'; Id=1; StartTime=(Get-Date).AddMinutes(-40)}
foreach ($e in $ev) { $x=[xml]$e.ToXml(); $d=@{}; $x.Event.EventData.Data|%{$d[$_.Name]=$_.'#text'}
  if (Split-Path $d['Image'] -Leaf -eq 'cmd.exe') { '{0} <- {1}({2}) :: {3}' -f $e.TimeCreated, (Split-Path $d['ParentImage'] -Leaf), $d['ParentProcessId'], $d['CommandLine'] } }
```

  PIDs are REUSED within minutes on this host, so a parent pid seen in an old event may now belong to an unrelated process (`git.exe`, `bash.exe`); resolve a parent's identity from the event's own `ParentImage`, never from a later process list.
- To find a listener's culprit: `Get-NetTCPConnection -LocalPort <port> -State Listen` → owning PID → `Get-CimInstance Win32_Process` for the command line, then walk `ParentProcessId` up the tree and check descendants for `cmd.exe`/`conhost.exe`.
- Do not kill conhosts that belong to live processes (MCP servers, kernels, dashboards) to "clean up" popups; fix the launching code instead.

## Everything Search (es.exe) from bash

Everything's CLI talks to the Everything service over IPC. If the service is not running, EVERY query fails with
`Error 8: Everything IPC not found` - start `Everything.exe -background` first (or launch it normally), then query.

Syntax that works from bash:

```bash
# Find directories by exact name (folders only, whole word, capped)
es.exe /ad -w ".git" -n 100
# Find files by extension
 es.exe ext:py;md -n 50
# Scope to a workspace (recursive) / immediate children only
es.exe -path "C:\Projects" -n 100
es.exe -parent "C:\Projects\src" -n 100
# Return parent paths (repo roots when searching .git)
es.exe /ad -w ".git" -parent-path -n 100
```

Key flags: `/ad` folders only, `/a-d` files only, `-n <limit>` ALWAYS cap output (an uncapped query floods context with thousands of paths), `-w` whole word, `-p` match full path, `-rc` run count, `-dm` date modified, `-size` file size, `-json` structured output.

- **Error 4 (`Expected switch parameter`)** means a flag was misordered or combined in a way es.exe rejects (e.g. `-path` placed after `/ad`). Put switches before the search text.
- **Git repo discovery**: `es.exe /ad -w ".git" -n 100` returns every index dir including VS Code extension logs (`vscode.git`) and package manager caches. Filter the output (grep out `AppData`, `Program Files`, `*.git` under `logs/`) to get real project repos, or search a specific workspace with `-path`.

## Runaway native scans on this host

- Stuck recursive file scans (`find.exe / -name <pattern>`, from earlier broad searches) can linger for hours, sit at 3,000–18,000 CPU-seconds, and keep burning CPU. When asked to "check running processes / CPU", sort by CPU and look for `find.exe` / `python.exe` processes with huge accumulated CPU whose command line is a whole-root scan — they are orphans, not work.
- Kill them with PowerShell `Stop-Process -Id <pid> -Force` (loop over the PIDs). `taskkill //F //T //PID` fails in git-bash ("/Invalid argument/option - '//F'"), and `cmd //c "taskkill /F ..."` opens an interactive prompt instead of executing — do not fight the flag mangling, use `Stop-Process`.
- Verify after killing with a fresh `Get-CimInstance Win32_Process -Filter "Name='find.exe'"` count; `Get-Process` snapshots can be stale, so re-query rather than trusting the previous listing.

## When the `terminal` tool itself is broken

If `terminal` returns `/usr/bin/bash: -c: line N: syntax error: unexpected end of file from 'if' command` (or file tools say "Terminal environment unavailable ... sandbox may still be starting"), the Hermes shell wrapper is damaged — bash itself is fine. Work around it instead of retrying: run everything from `execute_code` with `subprocess.run([r"C:\Program Files\Git\cmd\git.exe", "-C", r"C:\repo", ...])` and `sys.executable` for Python, write scripts with plain `open(...,'w')`, and read files with `open()`. `bash.exe --noprofile --norc -c ...` also works if a shell is genuinely needed. Verify the wrapper is still broken (one retry) before switching, and say so in the report.

## Check once, then keep consistent

Check the shell and working directory once at the start of a task, then keep them consistent. Do not repeatedly guess path formats. Verify the resolved path before retrying a failed native-tool command.

## JSON diff minimization — preserve original formatting (verified 2026-12-05)

When editing JSON files that must preserve original formatting (indent, CRLF, key order) to avoid massive diff churn:

```python
orig = open(path, "rb").read()
uses_crlf = b"\r\n" in orig
# Detect indent from first quoted key line inside top object
indent = 2
for line in orig.replace(b"\r\n", b"\n").split(b"\n")[1:40]:
    stripped = line.lstrip(b" ")
    if stripped.startswith(b'"') and b":" in stripped:
        indent = len(line) - len(stripped)
        break
s = json.dumps(data, indent=indent, ensure_ascii=False)
if uses_crlf:
    s = s.replace("\n", "\r\n")
open(tmp, "w", encoding="utf-8", newline="").write(s)
```

This reduced a 238K-line diff to 465+/238- lines across 32 files by matching each file's native indent (1-space, 2-space) and CRLF line endings.

---

## Verification

After writing a script that takes a path argument, run it once with the native path and confirm it executes (exit 0, output present) before claiming success.
