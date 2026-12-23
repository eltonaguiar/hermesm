---
name: hermes-update-repair
description: "Use when hermes prints 'finishing an interrupted source update' and never opens its TUI."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [windows]
tags: [hermes, self-repair, update, launcher, windows]
metadata:
  hermes:
    tags: [hermes, self-repair, update, launcher, windows]
    category: ops
---

# Hermes won't launch: finish the owed update tail

## When to Use

Any of these, on a self-managed (git checkout) install:

| Symptom | Meaning |
|---|---|
| `hermes: finishing an interrupted source update...` then `✓ Code updated!` and no TUI | the launcher is completing an owed update tail before it starts the UI |
| `hermes doctor` / `hermes logs` prints `source-update completion failed: an update is still running` | a dead `.hermes-update-in-progress` claim is left from a killed tail |
| Desktop/web UI says "Hermes is restarting to finish an update or restart" | same claim fencing the gateway |
| The same "Preparing Node dependencies / TUI is up to date / Code updated!" block appears on *every* command | `install-stamp.json` names an older commit than `git HEAD`, so the tail is owed forever |
| The gateway "died" and had to be restarted; chats sit on `Session running` afterwards | two very different kill classes — see "The gateway died without a traceback" |

## The gateway died without a traceback: classify the kill before repairing

No Python traceback, no exit path, and a restart that looks clean afterwards. Two mechanisms produce it and they
need opposite fixes, so read the evidence first:

| Evidence | Reading | Next step |
|---|---|---|
| `gateway.lifecycle_ledger: Previous gateway life (pid=N, started_at=…) exited UNCLEANLY (no exit path ran — SIGKILL…)` **plus** a `Microsoft-Windows-RestartManager` session (ids 10000 starting / 10005 "Machine restart is required" / 10001 ending) in the Windows Application log seconds earlier | an installer or updater shut the process down to replace the files it held | find the updater, then run **one** install (below) |
| `CRITICAL gateway.shutdown_watchdog: Gateway event loop missed 3 consecutive liveness probes; dumping all thread stacks and exiting with code 75` | internal starvation — the watchdog killed it deliberately so a supervisor could restart it | read the thread dump it wrote (`shutdown_watchdog._write_watchdog_dump`) and find the blocking call; the dump often sits right beside a `state.db: in-process writer mutex unavailable` warning |

- **Check the argv, not just the pid.** `logs/gateway-exit-diag.log` records each life's argv: one starting from
  `%LOCALAPPDATA%\hermes\hermes-agent\…` and the next from `C:\Program Files\WindowsApps\NousResearchInc.HermesAgent…`
  means two installs coexist and an MSIX/Store update replaced the desktop-managed tree mid-flight. RestartManager
  is exactly what an installer uses to close processes holding files it must overwrite, which is why the kill lands
  on the gateway child. Keep one install (remove or park the other) or the next update repeats it.
- **Ask the OS instead of guessing:** `Get-WinEvent -FilterHashtable @{LogName='Application'; StartTime='<t-10m>'; EndTime='<t+5m>'}`.
  Power/crash ids live in `System` (41, 1001, 6008, 7031); their absence rules out a machine-level event.
- **Measure recurrence before writing a root cause.** `grep 'exited UNCLEANLY' logs/gateway-stdio.log` over the whole
  history: one hit is an incident, a hit per day is an update cadence, and the two deserve different advice.
- **Expect stale turn leases afterwards, and sweep them all.** An unclean exit leaves `session_turn_leases` rows held
  by the dead pid, so those sessions read `Session running` forever and every queued prompt waits behind a turn that
  will never finish. Parse `pid=` out of `holder`, confirm with `tasklist /FI "PID eq <N>"` ("No tasks are running" =
  dead), then delete only those rows — open `state.db` writable with `PRAGMA busy_timeout=15000`. Sweep the table, not
  the one session: a single box had 57 of 69 leases held by dead pids and several chats stuck at once.

The banner looks like the launcher exited. It usually has not: the tail is still running and printing
nothing. Check before "fixing" anything.

## Root cause

`hermes_bootstrap` → `venv_sync.prepare_launch` → `_finish_source_update` runs
`hermes_cli/source_completion.py --finish-update --desktop` whenever `source-completion-pending`
is armed. After the fast build lines, the tail spends ~2–3 minutes in
`_run_post_update_maintenance` (Windows ACL repair, `state.db` integrity check — very slow on a
multi-GB DB — skill sync, config migration) with **no output**. Only on success does it call
`write_source_stamp()` (writing `install-stamp.json`) and let the caller clear the pending marker.

So: an interrupted tail = stamp never written + marker still armed + a dead claim left behind.
Every later launch repeats the whole thing and fails with "an update is still running".

## The 0-byte locks still cost 8 s after the marker is gone

Clearing `.hermes-update-in-progress` is necessary but not sufficient. Two **0-byte** lock files
survive a finished update and make the desktop app poll at 1 Hz for an update that is not running:

```
~/.hermes/.hermes-update-in-progress.lock          (0 B, often weeks old)
~/.hermes/.hermes-update-paused-gateways.lock      (0 B, timestamped at the failed update)
```

Measured on one boot: **8.09 s** of dead wait, the largest single launch-latency win available,
versus 0.44 s on a clean launch. Delete both once no tail is live (`--check` reports
`claim marker: none` and `tail processes: none`). Confirm they are 0 bytes first — a populated
`paused-gateways` lock names gateways that must be brought back, so clearing it blindly would
lose the restart list. Verify with `ls ~/.hermes/.hermes-update*` returning nothing.

## `max_concurrent_sessions: {}` is an empty SECTION, not a scalar

Symptom, repeated on every command and during gateway roster negotiation:

```
Ignoring invalid max_concurrent_sessions={} (expected a positive integer; 0/null disables)
```

A bare `hermes config set max_concurrent_sessions 8` **fails** — the key is registered as a
section, so you get `Cannot set ... to a scalar — it is a configuration section with 0 sub-key(s)`.
Use `--force`:

```bash
hermes config set --force max_concurrent_sessions 16
```

This is not cosmetic: the value is re-parsed on **every** config load, and the warning appeared
continuously through an 8.45 s roster-negotiation window on a slow launch. Fix it while finishing
the update tail, not separately.

## The CLI venv ships without pip

`installs/<id>/environments/<id>/venv/Scripts/python.exe` has **no pip**, so
`python -m pip install <pkg>` dies with `No module named pip` — this is what makes a session
report "aho-mqtt is missing" and then be unable to install it. Seed pip first:

```bash
"$VENVPY" -m ensurepip --upgrade      # installs pip 26.x from the bundled wheel
"$VENVPY" -m pip install paho-mqtt    # then the missing package
"$VENVPY" -c "import paho.mqtt.client"  # verify
```

`ensurepip` needs no network (it uses a wheel from a temp dir), so it works when the blocker was
the missing tool rather than the network. Confirm MQTT end-to-end afterwards by connecting to the
broker and subscribing a known topic — an import success alone does not prove reachability.

## Procedure

```bash
python scripts/repair_update_tail.py --check     # stamps, HEAD, markers, claim liveness, live tails
python scripts/repair_update_tail.py --fix       # clears a DEAD claim, starts the tail detached
python scripts/repair_update_tail.py --wait      # waits it out, then clears pending/attempts
```

`--fix` refuses when the claim's pid is alive or a `source_completion.py` process is running — never
race a real update. `--wait` clears `source-completion-pending` / `-attempts` only when the stamp
commit equals HEAD.

Do it by hand only if the script is unavailable:

1. `rm -f "$HERMES_HOME/.hermes-update-in-progress" "$HERMES_HOME/hermes-agent/.git/hermes-update.lock"`
   (only when the marker's pid is dead).
2. Run `<installs/*/environments/*/venv/Scripts/python.exe> -I -B -u
   <hermes-agent>/hermes_cli/source_completion.py --source <hermes-agent> --finish-update --desktop`
   **detached**, output redirected to a log file.
3. Wait ~3 minutes. Success prints `✓ Update complete! (vX) [detached @ <sha>]` and rewrites
   `install-stamp.json`.
4. Delete `installs/<id>/source-completion-pending` and `-attempts` (the direct run does not).
5. Tell the user to restart the Desktop app so the web UI drops its restart fence.

## Verification gate

- `hermes doctor | head -3` shows no `source-update completion failed` line.
- `install-stamp.json` `commit` == `git -C <hermes-agent> rev-parse HEAD`.
- `hermes --tui` reaches the TUI. Through a pipe it prints `hermes-tui: no TTY` and resumes a
  session — that is success, not a launcher failure.

## Pitfalls

- **Never finish the tail in the console.** Ctrl+C, closing the window, or a tool timeout kills it
  mid-way and recreates the loop. Detach it and poll the log.
- **A process grep that matches `source_completion` also matches the PowerShell/grep command doing
  the counting.** Filter `Name -eq 'python.exe'` (this script does) or you wait forever for zero.
- **The tree stays `dirty: true`** when an untracked runtime file exists (e.g.
  `scripts/whatsapp-bridge/bridge-start.log`). Harmless without a pending marker; don't "fix" it by
  editing tracked files.
- **`hermes update` is not the fix** for the loop — it re-enters the same tail and is easier to
  interrupt. Finish the tail first, then update if a newer release is wanted.
- **A repair that only kills the process leaves the sessions stuck.** After any forced restart, check
  `session_turn_leases` for holders whose pid no longer exists before telling the operator the gateway is healthy —
  a live gateway with 57 dead leases still shows "Session running" on chats that will never move.
- **Don't delete the claim while a tail is alive.** That is how two builders race on the same tree.
- **`--check` can report `stamp matches: False` because git was unreadable, not because the tail is
  owed.** The script resolves `HEAD` by shelling out to git; when that call fails it prints `HEAD: None`
  and conclusions follow from the missing value, so a current install reads as a pending repair. Before
  starting any repair, resolve HEAD with a git binary you know works and compare it to the stamp
yourself:

  ```bash
  "${GIT}" -C <hermes-agent> rev-parse HEAD
  python -c "import json;print(json.load(open(r'<hermes-agent>/install-stamp.json'))['commit'])"
  ```

  Equal commits + no pending marker + no tail process = nothing owed, regardless of what `--check`
  printed. Measured: `--check` reported a mismatch with `HEAD: None` while the stamp and the real HEAD
  were the same commit and the update had in fact completed.
