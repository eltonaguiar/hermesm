# Desktop popup attribution and suppression (Windows)

Use when the user says windows keep popping up, consoles flash, an app window steals
focus, or audio plays with nothing visible. The job is two-part: name the process that
creates the window, then stop it creating one.

## 1. Attribute before you change anything

A console window's **owner pid is the console program**; its **parent is what launched
it**. Both matter — the owner names the tool, the parent names the caller.

Enumerate what is on screen now (no subprocess, so this cannot itself pop a window):

```python
import ctypes, ctypes.wintypes as w
u = ctypes.windll.user32
def cb(hwnd, _):
    if not u.IsWindowVisible(hwnd): return True
    cls = ctypes.create_unicode_buffer(256); u.GetClassNameW(hwnd, cls, 256)
    if cls.value not in ('ConsoleWindowClass', 'CASCADIA_HOSTING_WINDOW_CLASS',
                         'PseudoConsoleWindow'): return True
    t = ctypes.create_unicode_buffer(512); u.GetWindowTextW(hwnd, t, 512)
    pid = w.DWORD(); u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    print(cls.value, pid.value, t.value)
    return True
u.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, w.HWND, w.LPARAM)(cb), 0)
```

Catch **creation**, not just existence, with a hook (catches sub-second flashes that
polling misses): `SetWinEventHook(EVENT_OBJECT_CREATE, EVENT_OBJECT_CREATE, 0, handler,
0, 0, WINEVENT_OUTOFCONTEXT|WINEVENT_SKIPOWNPROCESS)` and pump `PeekMessageW` for the
sample window. Filter on `IsWindowVisible` inside the handler.

Resolve ancestry with `psutil`: name, ppid, `cmdline`, `create_time`, walking up 4-6
levels. A window titled with an exe path or a chat prompt is a **terminal tab**, so
check `CASCADIA_HOSTING_WINDOW_CLASS` (Windows Terminal) before concluding a new
process spawned.

When Hermes agents are suspects, resolve session → activity from `state.db` rather than
guessing: count `messages` per `session_id` in the last N minutes matching the tool
keywords, and read `sessions.title` to name the chat.

**A zero baseline is not attribution.** "0 windows during 55 s idle" only proves idleness.
Prove a fix with a matched before/after on the same operation: nonzero with the old
launch, zero with the new one, same hook. State plainly which claims are measured and
which are inferred.

## 1b. Rule your own spawns in or out in two numbers

Before blaming the host, answer "can my processes even paint a window?" — the answer is
two cheap reads, no subprocess needed for the first:

- **Visible console inventory.** The `EnumWindows` probe above filtered to
  `ConsoleWindowClass` / `CASCADIA_HOSTING_WINDOW_CLASS` / `PseudoConsoleWindow`. Zero
  rows (or only the user's own terminal tabs, matched by pty title) means nothing of yours
  is on screen right now, whatever happened earlier.
- **Does a child of mine get a console at all?** Run `GetConsoleWindow()` inside a child
  spawned the way your tool spawns things and print the handle plus
  `IsWindowVisible(handle)`. Handle `0` = the child has no console, so it cannot be the
  thing that flashed.

**"The shell is hidden" does not mean "its grandchildren are."** `CREATE_NO_WINDOW` on the
shell gives it NO console at all; a grandchild that insists on one can then be handed a
brand-new visible console, which is how one command can produce a burst of windows rather
than one. Test the child, not the launcher.

**A conhost process is not a visible window.** Every console child gets a `conhost.exe`
(and `CREATE_NO_WINDOW` still creates one) — it is just windowless. Counting
`conhost`/`cmd`/`bash` processes tells you nothing about what the user saw; the only
test of "visible" is `IsWindowVisible` on the console HWND (probe above).

A burst of ~10 windows coinciding with an update or a restart is usually the updater /
service-respawn path, not a per-command spawn — say which windows/processes you can prove
and explicitly decline to attribute the rest retrospectively instead of guessing at the
cause. There is no retroactive window log unless a hook was already running or Process
Creation auditing was on (see the SKILL.md 4688 note), so state that limit.

## 1c. From a spawn log to the caller

With Sysmon EID 1 (or 4688) you can name the caller of every console child:

- **Group `cmd.exe` creations by `ParentProcessId` + `ParentImage` taken from the event
  itself**, and count per group. The event records the parent's image name at creation
  time, which is the only identity you can trust later.
- **Never resolve a parent PID against the live process table afterwards.** PIDs are
  recycled within minutes on a busy host: a parent recorded 40 minutes ago can now be an
  unrelated `git.exe`, `bash.exe` or `sed`, and you end up chasing a phantom owner. If the
  parent is still alive, also require the child's creation time to be later than the
  parent's.
- **`Get-WinEvent` returns newest-first.** Computing "first/last" while iterating gives
  them reversed (a group can print `first 13:20 last 13:18`). Sort by `TimeCreated`
  before any min/max or "latest" claim.
- The dominant caller is usually a long-lived helper relaunched on a timer (a dashboard
  behind a loopback port, a watchdog task): one relaunch cycle can spawn a
  `cmd /c <wrapper>.CMD` plus a PowerShell child every few seconds, dozens per hour.
  Patch or stop the caller, not each flash.
- **A `.cmd` wrapper cannot hide itself.** `cmd.exe` allocates its console before the
  first line of the `.cmd` runs, so `@echo off`, `start /b`, or `-WindowStyle Hidden`
  inside the wrapper cannot prevent the flash. The fix must be at the caller
  (`creationflags=CREATE_NO_WINDOW` when invoking the wrapper, or invoke the underlying
  PowerShell directly with the flag), or the wrapper must be replaced by a
  GUI-subsystem launcher (VBS run via `wscript`, `pythonw.exe`, a GUI-subsystem exe).
- **Re-measure after the fix.** Patch one caller, then recount over a fresh window; a
  nonzero count means other callers remain (other agents' scripts, MCP `npx` retries).
  Report which callers you fixed and which still spawn, instead of declaring the class
  fixed from one patch.
- **A remote model or API cannot spawn local processes.** When latency complaints and
  window flashes arrive together, split them: latency belongs to the provider, popups
  belong to local callers. Never file the popups against the model provider.

## 2. Cause → fix

| Symptom | Mechanism | Fix |
|---|---|---|
| Single flash per tool call | console-subsystem exe started by a console-less parent; Windows allocates a console | `creationflags=0x08000000` (`CREATE_NO_WINDOW`); add `DETACHED_PROCESS (0x8)` for daemons |
| Two windows per call | `shell=True` becomes `cmd.exe /c <tool>` = two console apps | never `shell=True`; call the binary directly. Same for `start`, `wt.exe`, `powershell -Command` used as a launcher |
| `gh` still flashes with the flag set | `gh` spawns a telemetry child (`gh send-telemetry` → `tzutil.exe`) per invocation | `gh config set telemetry disabled`, verify with `gh config get telemetry` |
| Growing triples of `cmd`/`node`/`conhost`, dozens accumulated | MCP servers launched per session as `cmd /c npx … <pkg> mcp` and never reaped | count them (`node.exe` whose cmdline matches the package), kill the strays; the durable fix is not leaking a server per session, not hiding each spawn |
| A long-lived daemon keeps flashing | the daemon binary is PE **subsystem 3 = CONSOLE**, often self-respawning | start it hidden via `wscript`: `sh.CurrentDirectory="<dir holding its compose file>"` then `sh.Run cmd, 0, False` (`SW_HIDE`); children inherit the hidden console |
| Audio with no window | new headless Chrome **does** play audio; a media/VR route autoplays | `launchOptions: { args: ['--mute-audio'] }` plus `testIgnore` for media/VR routes; never crawl audio routes from an agent |
| Elevated PowerShell window | a script using `Start-Process -Verb RunAs` | keep elevation out of routine probes; use non-elevated reads |
| An app the user did not open keeps appearing (Discord, launchers) | the app's own updater is invoked with `--processStart`: e.g. `HKCU\…\Run` = `…\Update.exe --processStart <App>.exe`, and update cycles touch `install-state` / `installer.db` | confirm the Run value + the installer-db mtime, then remove the Run value (export it to a `.reg` first) or say plainly that the updater will keep relaunching it |
| AV alert: `audio_effects_helper.exe` (or a vendor voice/GPU helper) asking for the microphone | this is the app's own helper; the alert's "run sequence" (`python.exe → hermes_kernel_runner.py → <App> → helper`) just means an **agent session's kernel** was the ancestor of the app launch, not that the agent recorded audio | answer the AV prompt, kill the app, and stop the agent from launching desktop apps; treat it as a launch-policy incident, not malware |

Check the PE subsystem before blaming a binary:

```python
import struct
d = open(path,'rb').read(0x400)
e = struct.unpack_from('<I', d, 0x3C)[0]
print(struct.unpack_from('<H', d, e+0x18+0x44)[0])   # 2=GUI, 3=CONSOLE
```

Reusable helper for callers: `scripts/no_window.py` in this profile
(`run_hidden` / `popen_hidden`, cleaned env, flags verified `0x8000000`).

## 2b. Scheduled tasks that flash a console at logon or on a timer

A window that appears on a schedule (logon, every 10 min, weekly) with no tool call behind it is
almost always a task action that is a console program. Find them without popping anything:
`schtasks /query /fo csv /v` from Python, and flag rows whose `Task To Run` contains
`powershell`, `cmd.exe`, `python.exe`, `.cmd` or `.bat`.

**`-WindowStyle Hidden` does not prevent the window, so do not treat it as the fix.** When Windows
Terminal is the default terminal application, a hidden PowerShell still gets a console allocated and
Windows Terminal opens a flashing tab for it — the flag hides the *window* PowerShell would draw, not
the console host the OS creates. Four tasks doing exactly this (every 1, 2, 3 and 10 minutes) produced a
visible flash roughly every 10 s while the task definitions all said `Hidden`. Treat every
console-program action as suspect regardless of that flag; only `wscript`+`SW_HIDE` (below) avoids
allocating a console at all.

A task whose action is a Python script takes the cheaper fix: repoint it at `pythonw.exe`
(`...\tools\python-<ver>-win32-x64\pythonw.exe`) instead of wrapping it in a VBS, then re-read the task
action to confirm `pythonw` and that the sibling `pythonw.exe` actually exists.

Wrap each one in a hidden launcher instead of disabling it:

1. Back up the original: `Export-ScheduledTask -TaskName <t> | Out-File <bak>\<t>.xml`.
2. Write `<dir>\<t>.vbs` containing exactly two lines:
   `Set sh = CreateObject("WScript.Shell")` and `sh.Run "<command line>", 0, False`.
   The `0` is `SW_HIDE`; children inherit the hidden console. Keep the file CRLF, no stray blank line
   inside the string literal.
3. Replace only the action: `Set-ScheduledTask -TaskName <t> -Action (New-ScheduledTaskAction -Execute wscript.exe -Argument '//B //Nologo "<vbs>"')`.
4. Verify from a fresh export: trigger count unchanged, `Exec.Command=wscript.exe`, and the VBS
   target exists. Then smoke-test the launcher shape on a throwaway VBS that writes a file, before
trusting it for a real task.

Pitfalls that cost a round-trip each:

- **`schtasks /change` can hang for minutes** when the caller has no console: it falls back to a
  credential prompt nobody can answer. Use `Set-ScheduledTask` from a hidden PowerShell instead
  (`-NoProfile -ExecutionPolicy Bypass -File <script.ps1>`, spawned with `CREATE_NO_WINDOW`).
- **Do not build the VBS from live `Get-ScheduledTask` action arguments.** `Arguments` can carry a
  trailing newline or quote artifact from how the task was registered, which lands inside the VBS
  string literal and splits it across lines (a syntax error the task only shows when it fires).
  Rebuild from the backed-up XML `<Command>`/`<Arguments>`, strip whitespace, join to one line,
  then double every embedded `"` for VBS.
- Leave `\Microsoft\*` tasks alone, and leave tasks that already run under `wscript` (they are
  console-free by construction). Do **not** extend that exemption to `-WindowStyle Hidden` — see above.

## 3. Do not break what you are silencing

- **Verify the restart command before you kill a daemon**, and prefer its own graceful
  stop (`compose --down`) over `kill`/`Stop-Process`.
- Killing a compose-style daemon leaves **orphan workers that still hold the namespace**,
  so every restart fails with a name-taken error and rolls back. Order: stop gracefully →
  wait a few seconds → kill surviving workers → confirm no owner process exists for the
  lock file → delete the stale lock → start → confirm ready. Deleting a lock while a live
  engine holds it risks corrupting the namespace registry.
- **Do not patch a vendor MSIX payload** (`C:\Program Files\WindowsApps\…`) — it is
  ACL-protected and gets replaced on update. Change the launcher, the tool's own config,
  or the calling script instead.
- Restarting a daemon hidden changes where it looks for relative files: set its working
  directory explicitly (a compose supervisor often needs the directory holding its
  `worker-compose.yaml`, which is not the state directory).

## 4. Report

Lead with the counter: how many windows were created during the representative operation,
and how many processes were killed or left alone. Name the owner pid and its parent.
Separate "new window created" from "existing terminal brought to the foreground" — focus
stealing is a launcher problem (something calls that terminal again), not a
console-window problem, and the fix is different.

- **Kill the launcher, not the symptom.** Killing the visible browser/app is undone in seconds when a
  parent worker relaunches it: find the parent chain, and if the parent is a kanban managed worker, check
  its cwd for `kanban/workspaces/<card>` — the card may already be closed while the worker still runs
  (see `kanban-board-ops`, "Stopping a card for good"). Verify the absence of the parent before reporting
  the problem fixed, and re-check after ~15 s for a respawn.
- **Never kill `python.exe` by name.** The Hermes kernel hosting your own `execute_code` is a python child;
  a broad kill takes your session with it. Match on cwd/cmdline, and walk `parents()` before killing.

If audio survives killing every browser process, the stream is held elsewhere: check the
embedded engines (`msedgewebview2`, `QtWebEngineProcess`) and their hosts (remote-support
and chat apps carry audio), and say which app the user should check in the volume mixer
rather than guessing.
