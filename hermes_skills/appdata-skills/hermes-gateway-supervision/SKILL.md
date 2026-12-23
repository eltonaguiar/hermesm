---
name: hermes-gateway-supervision
description: "Use when the Hermes gateway dies or chats stall."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [windows]
metadata:
  hermes:
    tags: [hermes, gateway, supervision, watchdog, windows, leases]
    category: autonomous-ai-agents
    related_skills: [hermes-tab-chat-dispatch, hermes-update-repair, whatsapp-bridge-repair]
---

# Hermes gateway supervision

Keeping the gateway process alive, explaining why it died, and clearing the debris a dead process leaves
in `state.db`. Distinct from bridge repair (the WhatsApp child keeps running when the gateway dies) and
from update repair (a half-applied source update).

## When to use

- The operator says "the gateway died and I had to restart it", or chats sit on `Session running` for hours.
- You need to say WHY it died before changing anything.
- You are about to add uptime protection and want the one that covers the failure that actually happens.

## RCA in four reads (do these before restarting anything)

1. **Lifecycle ledger** — `%LOCALAPPDATA%\hermes\state\gateway.lifecycle.json`: current `pid`,
   `started_at`, and `prior_unclean_exit`. `logs/gateway-exit-diag.log` (JSON lines) adds the vocabulary:
   `gateway.exit_clean`, `gateway.exit_nonzero`, `gateway.previous_unclean_exit`,
   `gateway.previous_watchdog_exit`, `gateway.state_db_integrity`.
2. **Which death was it** — grep `logs/gateway-stdio.log` for the two signatures, because they have
   different fixes:
   - `CRITICAL gateway.shutdown_watchdog: … missed 3 consecutive liveness probes … exiting with code 75`
     → the gateway killed itself because its event loop was blocked. Internal; the thread dump it writes
     names the blocking call (look near a `state.db: in-process writer mutex` warning).
   - `lifecycle_ledger: Previous gateway life (pid=N …) exited UNCLEANLY (no exit path ran — SIGKILL…)`
     → something outside the process terminated it. Internal shutdown ran nothing, so no code chose to exit.
3. **For an external kill, find the killer in the Windows event log**, not in Hermes's logs:
   `Get-WinEvent -FilterHashtable @{LogName='Application'; StartTime='<T-10m>'; EndTime='<T+3m>'}` and look
   for **Microsoft-Windows-RestartManager 10000 / 10005 / 10001** in the same second as the death. A
   RestartManager session is what installers and MSIX/App-Installer updates use to shut down processes
   holding files they must replace — so the cause is an update, not a crash. `10005: Machine restart is
   required` shows up in the same burst.
4. **Compare the install path across the restart** (`argv` in `gateway-exit-diag.log`). Two Hermes installs
   can coexist — a desktop-managed one under `%LOCALAPPDATA%\hermes\hermes-agent` and an MSIX/Store one
   under `C:\Program Files\WindowsApps\NousResearchInc.HermesAgent_*`. If the argv changes install at the
   restart, an update of one killed the other's child. That is the permanent finding to hand the operator:
   **run one install** (remove or park the other).

## The supervisor gap that lets a death become an outage

`Get-ScheduledTask Hermes_Gateway` can look healthy and still never bring the gateway back: its
`RestartCount`/`RestartInterval` settings only apply **while that task instance is still running**. Once the
child process is SIGKILLed the task ends, and with no **repetition trigger** `NextRunTime` is blank — nothing
re-runs it. Check all three:

```powershell
$t = Get-ScheduledTask -TaskName 'Hermes_Gateway'
$t.Triggers | Format-List                     # empty Repetition = no restart after death
$t.Settings | Select-Object RestartCount, RestartInterval
Get-ScheduledTaskInfo -TaskName 'Hermes_Gateway'   # NextRunTime blank, LastTaskResult often 75
```

`LastTaskResult: 75` is the gateway's own watchdog exit code, not a task failure — read it as "the process
exited with 75", and do not conclude the task itself is broken.

## Install the guard (idempotent, cheap, verified)

`scripts/gateway_guard.ps1` (in this skill) does three things per tick: reads
`state\gateway.heartbeat` and `state\gateway.lifecycle.json`, treats the gateway as down when the
heartbeat pid is gone or older than `-MaxAgeSeconds`, runs **`hermes gateway ensure`** (idempotent — unlike
`start`, which drives an installed service), and deletes `session_turn_leases` rows whose `holder` pid no
longer exists. One line per run into `logs\gateway_guard.log`; `-DryRun` changes nothing.

Register it as a separate task instead of editing `Hermes_Gateway` — an app update rewrites the installer's
own task, and a second task survives that:

```powershell
$action  = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument '-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "<path>\gateway_guard.ps1"'
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 3)
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 5)
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType S4U -RunLevel Limited
Register-ScheduledTask -TaskName 'Hermes_Gateway_Guard' -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force
```

Prove it: `Get-ScheduledTaskInfo` shows `LastRunTime` advancing on the 3-minute cadence with
`LastTaskResult 0`, `NextRunTime` non-blank, and `logs\gateway_guard.log` gains a line per tick reading
`check: alive=True (pid N beat Xs ago)` plus `leases: dead_leases=0`. Test the down branch without touching
the live gateway by pointing `-HermesHome` at a fake home whose `state\gateway.heartbeat` carries a dead pid;
`-DryRun` then prints `alive=False … DRYRUN would run: hermes gateway ensure`.

## Stale turn leases are the second half of every gateway death

A process killed mid-turn leaves `session_turn_leases` rows behind, and the UI keeps rendering those
sessions as `Session running` / `Needs your input` while every queued prompt waits behind a turn that will
never finish. `_claim_next` logs it plainly: `Session <id> paused: unknown_execution`.

```sql
SELECT conversation_id, holder, acquired_at, expires_at FROM session_turn_leases;
```

`holder` embeds `pid=<N>`. Confirm with `tasklist /FI "PID eq <N>"` ("No tasks are running" = dead), then
delete those rows with a writable connection (`PRAGMA busy_timeout=15000`). **Sweep the whole table, not the
one session** — one incident left 57 of 69 leases with dead holders and several chats stuck at once. After the
sweep, `hermes chat --resume <id> -q … --oneshot` works again; while the stale row exists it refuses with
*"Hermes won't re-run it by itself"* and asks for `/discard`, which a one-shot cannot type.

## Where the web dashboard actually listens

The desktop web UI is served on **`http://127.0.0.1:9120`** (loopback only) and, when enabled, on the tailnet at **`https://<host>.<tailnet>.ts.net:8443`** bound to the **Tailscale** IP. The machine's LAN address is NOT bound, so another device on the same network (a headset, a phone) gets connection refused on `http://<lan-ip>:9120` unless the webapp is rebound. Confirm the real bindings before answering "what is the dashboard URL":

```bash
netstat -ano -p TCP | grep -E ':9120|:8443'
```

A row showing `127.0.0.1:9120 LISTENING` means local-only; `0.0.0.0` or a specific IP means reachable there. Rebinding is a config change (`hermes config set ...`) plus a firewall rule and a restart of the listener, so treat it as a decision for the operator, not a fix to apply silently. A device without Tailscale can instead be served by rebinding, or by sideloading the Tailscale app.

## An `unknown` admission at the FIFO head

After a planned restart a session admission can be left `status=unknown` (a newer generation behind a `terminal` one). The authority store (`state.db`, table `session_admissions`) then pauses the session with `unknown_execution`, and messages queued behind it never run while the desktop UI shows nothing. Inspect with `select id, sequence, status, outcome, generation from session_admissions where session_id = '<id>';`. Resolution is the API route `/v1/runs/<admission_id>/resolve-unknown` (needs `session:control`, writes a receipt) or the desktop Discard control — there is no CLI verb for it (`hermes sessions` only lists/renames/exports). Only settle a turn that is provably dead; never replay it.

## Worker-spawn failures belong to the harness, not the cards

When a dispatcher's managed workers die at spawn (`managed worker lost: EOFError`) across many cards at once, stop unblock-looping and diagnose the launch path — every card will show the same packed error before any task code runs.

- **The launch form decides whether the package resolves.** The desktop-managed CLI must be launched as `python -m hermes_cli.main` from the repo root (`%LOCALAPPDATA%\hermes\hermes-agent`), not as a bare script path. Running `main.py` as a file puts only `hermes_cli/` on `sys.path`, so its `from hermes_cli import ...` fails with `ModuleNotFoundError: No module named 'hermes_cli'`. Verify both forms explicitly: `python -m hermes_cli.main --help` rc 0, bare-script rc != 0. The working local `hermes.exe` binary is the alternative entry point.
- **Apply the minimal bootstrap fix, then re-verify.** Adding a repo-root `sys.path.insert(0, ...)` before the package import repairs the bare-script form; re-run both launch forms after patching. A bare-script launch may still fail later on a missing non-stdlib dep (e.g. `ruamel`) — that is a venv/interpreter mismatch and confirms the module form (with the right environment) is the supported launch.
- **The missing dep may be in the gateway's interpreter, not the system Python.** When the module form boots but the spawned worker still dies on import, identify which interpreter the RUNNING gateway actually uses (`Get-CimInstance Win32_Process` for the gateway PID → `ExecutablePath`/`CommandLine`, e.g. the Hermes tool Python at `%LOCALAPPDATA%\hermes\tools\python-3.14…\python.exe`), then run `python -m pip list` on THAT interpreter and install the absent deps (this host needed `ruamel.yaml` and `python-dotenv`) into it. Checking/repairing the system Python is a dead end when the service runs a different interpreter.
- **A source patch is not live until the gateway restarts — re-queueing before that just reproduces the identical failure.** The running gateway holds its code in memory, so workers it spawns keep using the old launch behaviour even after you fix the files. Verify the fix took by checking freshly spawned workers show ADVANCING heartbeats (not merely alive PIDs — stale heartbeat + alive pid means the old in-memory code still runs); only then unblock the collateral cards, or every retry inflates their fail counts.
- **A pip-installed dependency into the shared interpreter takes effect for NEW spawns without any gateway restart** — site-packages is read at process start, so after installing the missing dep (e.g. `ruamel.yaml`, `python-dotenv`) into the interpreter the gateway actually runs, re-queueing the cards is correct and can advance without a restart. Observed: after installing the two deps and unblocking, several cards spawned and completed (done-count advanced) with the gateway still on its old PID. Distinguish the two fault classes before unblocking: missing dep in the shared interpreter (fix via pip install, then unblock immediately) vs source-code bug in the launch path (fix requires a gateway restart to load the patched files).
- **Post the narrowed finding and leave the cards blocked with the evidence** rather than re-queuing; re-dispatch cannot progress until the harness launch config is corrected.

## Distinguish a healthy serialized queue from a real jam

Before treating "I can't paste / it ignores my input while it's working" as a wedge, prove whether the
session is healthy-but-serialized. A normal turn-lease admission is NOT a jam and must not be "fixed" by
restarting or by deleting leases.

1. **Run the wedged-sessions detector first** (0 wedged / 0 queued-behind-unknown = no jam).
2. **Read `session_admissions` statuses:** `started` = a live turn; `queued` = your paste landed and waits
   behind the running turn; `terminal` = finished. A paste during a run is `queued` and WILL run when the
   turn's lease ends — this is the intended one-turn-at-a-time admission, not a dropped message.
3. **Check `session_turn_leases` for stale holders only when a session is truly stuck** (the pid in
   `holder` is dead AND heartbeat stale). If every lease has a live pid, the UI's "Session running / Needs
   your input" is correct and the turn is still executing.
4. **When admission is healthy, the defect is observability, not queueing.** The message is queued but the
   desktop gives no "queued" badge/count/confirmation, so it reads as ignored. That is a UX/product gap,
   not a wedge.

### Escalating a genuine UI gap to the vendor

- **Search the upstream tracker for an existing issue before filing**, using several phrasings of the
  symptom ("input queued while running", "can't type while running"). An existing issue may cover a
  sibling surface (e.g. the TUI) but not yours — state the distinction and file a separate one.
- **Separate the surfaces in the report:** the TUI (`busy_input_mode`) and the desktop/CLI/WhatsApp paths
  admit differently; a TUI issue does not cover the desktop, and vice versa.
- **Attach the evidence from `session_admissions`** (the `queued` row + the surrounding `started`/`terminal`
  rows) so the maintainer can see the message is retained and ordered, not lost. Quote the exact seq/status
  sequence, and state the proposed fix (a visible queued count/badge + confirmation + optional cancel).
- Do NOT file a bug claiming data loss — the queue works; the gap is visibility.

## "The chat is lagging / slow to load" is usually host pressure, not the session

A slow UI reads like a wedged session, but a wedged session does not make the app itself sluggish. Before
looking at leases or `state.db`, check what the host is doing:

```powershell
# cumulative CPU seconds + working set, biggest first
Get-Process | Sort-Object CPU -Descending | Select-Object -First 8 Name,CPU,WS

# then resolve the top offenders to their actual command lines
Get-CimInstance Win32_Process -Filter "Name='powershell.exe' or Name='python.exe'" |
  Select-Object ProcessId,Name,@{n='CPU_s';e={[math]::Round($_.KernelModeTime/1e7+$_.UserModeTime/1e7)}},CommandLine |
  Sort-Object CPU_s -Descending | Select-Object -First 6 | ConvertTo-Json -Depth 3
```

- **An orphaned recursive scan is the classic culprit:** `Get-ChildItem -Path C:\Users\<user> -Recurse` left
  running from an earlier session has no termination condition and hammers the filesystem (two of them here had
  logged ~36 and ~32 CPU-hours). It also inflates the WMI provider and the search indexer, which is what makes
  the UI feel slow to paint. Killing such a read-only scan is safe and is the fix — but identify it by the
  command line first, because `CPU_s` alone cannot tell a runaway scan from a legitimately busy child.
- **Check free memory before blaming the app.** `Get-CimInstance Win32_OperatingSystem |
  Select-Object FreePhysicalMemory,TotalVisibleMemorySize` — plenty free plus high CPU points at a spinning
  process, not swapping.
- **Only after the host looks clean** run the wedged-sessions detector and read `session_admissions` (previous
  section). A genuinely long conversation also costs render/load time, but that is a symptom to state, not a
  fault to repair.
- **Report the pids, the command lines and the before/after process count** when you kill something, so the
  operator can see what was consuming the machine rather than taking "it's fixed" on faith.

## Rules that keep the diagnosis honest

- **Do not "fix" a death by restarting first.** The lifecycle ledger's `prior_unclean_exit` and the
  `no exit path ran` line are destroyed by the next start; read them before you launch anything.
- **Two deaths, two fixes.** Watchdog exit 75 = internal starvation (find the blocking call). Unclean exit
  with no exit path = external kill (find the installer). Reporting one as the other sends the operator to
  the wrong remedy, and both have appeared on this host within two days of each other.
- **A guard that only checks `Get-Process` is not enough** — a live pid with a stale heartbeat is a wedged
  loop; require heartbeat age as well.
- **Never let the guard restart a healthy gateway**: gate on the heartbeat, not on "the task looks idle", or
  a 3-minute cadence spawns duplicates.
- **The guard is not a substitute for the operator's decision** about two installs; report it and let them
  choose which install survives.
