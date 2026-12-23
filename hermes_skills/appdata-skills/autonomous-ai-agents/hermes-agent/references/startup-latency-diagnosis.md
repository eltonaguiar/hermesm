# Diagnosing a slow Hermes launch

Procedure for "the desktop app takes forever to open" / "the gateway is slow to
start". Measure the phases before changing anything: a launch that looks like one
long hang is usually two or three unrelated costs, and guessing costs more time
than the timestamps do.

## 1. Get the phase timeline from the boot log

`$HERMES_HOME/logs/desktop.log` carries `[boot]` phase markers with millisecond
timestamps. Read the last launch as a sequence, not as a tail:

```
[boot] Resolving Hermes backend
[boot] Resolving Hermes runtime
[boot] Installing default plugins...
[boot] Starting Hermes gateway...
[boot] Hermes gateway is ready
```

Then `gateway.log` for what the gateway did after `Starting Hermes gateway`, and
`gateway-exit-diag.log` (one JSON object per line) which carries `gateway.start`,
`gateway.previous_unclean_exit`, `gateway.state_db_integrity` and
`gateway.exit_clean` with ISO timestamps. Subtract the markers to get each
phase's cost. Typical split on a bad launch: a multi-second wait before
`Starting Hermes gateway`, then a multi-second gap before `gateway is ready`.

Do not stop at "it took N seconds" — the two phases have different causes and
different fixes.

## 2. The pre-start wait: the update-marker gate

The Electron shell refuses to start the backend while it believes an update is
in flight, and it decides that by shelling out to a helper:

```
powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File \
  <updateRoot>\scripts\desktop-update\windows.ps1 -MarkerOp reclaim -InstallRoot <updateRoot>
```

Symptoms in `desktop.log`: `[updates] update in progress (marker); deferring
backend start` followed by a repeating `An update is finishing` line about once
per second until `[updates] no update marker` appears. Count the repeats to get
the cost.

**The verdict word is the diagnosis, and `error` is a distinct failure mode.** The
line reads `[updates] no update marker: script helper says <absent|held|busy|live|error>`.
`absent` on the good launch and `error` on the same build a minute earlier means the
helper crashed rather than finding a lock — and the cost lands on the plugin phase:
`[default-plugins] exit=aborted aborted while starting elapsed_ms=19121` followed by
`Hermes Desktop is quitting`. That is the signature of "the app closes itself and the
user clicks it again": an aborted first attempt (hundreds of seconds if you time it to
`gateway is ready`, because that marker belongs to the RELAUNCH) plus a normal 20–25 s
second attempt. Pair every `Resolving Hermes backend` with the NEXT `gateway is ready`
and report them as two launches, not one long one — otherwise the number you quote is
fiction. `[diagnostics] main-process event loop lagged Nms` lines inside that window
show the main process was blocked, not merely waiting.

Two things to check, in this order:

1. **How long the helper itself takes.** Time it directly. A healthy helper is a
   few hundred ms; if it answers in under a second, the helper is not the
   problem and the wait is the app polling a verdict it does not like.
2. **The marker/lock it is reading.** The gate treats a *present* lock as held —
   "exists but cannot be opened or probed counts as held: reclaim needs a
   provably free checkout". The checkout lock lives at
   `<updateRoot>\.git\hermes-update.lock` and holds `<pid> / <epoch> / ct:<epoch>`.
   Decode the pid and check whether it is still alive. A lock naming a dead pid,
   written seconds before the launch by the previous gateway start, is the common
   cause: the new process waits for it to age out.

Removing a stale lock is safe and reversible (keep a copy), but it is a
workaround, not a fix: the lock is rewritten on the next gateway start, so the
condition returns after any unclean exit. The durable fix is to stop the unclean
exits (step 3).

## 2b. When the helper itself is slow — measure the shell, not the app

The update-marker helper and `[package-reap] process enumeration` both shell out to
`powershell.exe`, so a slow PowerShell makes unrelated boot phases look broken. Evidence
of the shared cause, in one log line each:

```
[package-reap] process enumeration failed: spawnSync powershell.exe ETIMEDOUT
[updates] no update marker: script helper says error
```

Measure the interpreter directly before blaming the app:

```bash
powershell -NoProfile -Command exit          # healthy: 0.3-0.6 s
powershell -NoProfile -Command "Get-Process -Id 4"
pwsh -NoProfile -Command echo ok             # often far worse than powershell.exe
```

Measured on a host with this symptom: 2.6 s / 3.7 s / 22.0 s against a 0.3–0.6 s norm,
while CPU sat at 20% and memory at 44% — so it is per-spawn cost (AV scanning, .NET
assembly load, an MFT-hooking indexer), not contention. Confirm the box is idle first; if
it is, stop looking at the app and fix the spawn cost (Defender exclusions for the
PowerShell/DLL paths, pause the indexer during boot) or remove the PowerShell call from
the boot path.

## 3. The backend phase: platform connects block readiness

`gateway.log` shows `Connecting to <platform>...` for each enabled platform, then
`✓ <platform> connected`, and only then `Gateway running with N platform(s)`.
Readiness waits on the slowest platform.

The WhatsApp bridge dominates when it has to be spawned cold: the Node process
start, session restore and connect can take ~9–10 s, against ~2 s for the whole
backend when the bridge is already running. Confirm by comparing process start
times (`Get-CimInstance Win32_Process` with `CommandLine -match 'bridge'`) to the
`✓ whatsapp connected` timestamp.

So a warm relaunch and a cold start of the same build legitimately differ by
several seconds. Report which case you measured; comparing a cold number against
a warm number produces a phantom regression.

## 4. Duplicate gateways and the supervisor

Two `python.exe` processes with `gateway` in the command line is a real finding —
but **do not dedupe by killing pids**. A supervisor respawns a gateway within a
couple of seconds, and each kill registers as an unclean exit, which regenerates
the stale lock in step 2 and the integrity check below. To dedupe: fully close
the desktop app (and anything supervising it), then start exactly one gateway
detached from a separate shell, and verify that exactly one process owns the API
port:

```powershell
Get-NetTCPConnection -LocalPort 8642 -State Listen | Select OwningProcess
```

Identify which gateway is serving your own session before touching either — walk
its parent chain, and check which one owns the port and has real connections. An
idle gateway with no network connections and only a `conhost` child is the orphan;
the one that parents your shell is live.

## 5. state.db size is a real but different cost

`state.db` holds sessions, messages and their FTS mirrors (`messages_fts`,
`messages_fts_trigram`, `messages_fts_docsize`). A large file does **not**
necessarily make `PRAGMA quick_check` slow — it can complete in ~100 ms on a
multi-GB file, so "integrity check is slow" is usually the wrong diagnosis. The
cost lands in session restore and in per-turn repair work: a long active session
logging the same `Repaired N message-alternation violation(s)` line on every turn
is doing repeated work proportional to history size. Count rows before proposing
a prune, and treat `VACUUM` as requiring the gateway stopped (WAL will otherwise
return `SQLITE_BUSY`).

## 6. What is usually NOT the cause

Rule these out early so the investigation stays on the real bottleneck:

- Electron shell startup itself — it is fast; the waits are in steps 2 and 3.
- MCP tool discovery — logged with its own duration, typically tens of ms. When
  it says `MCP tool discovery finished ... in 0.05s`, MCP servers are not it.
- A stale sleep/standby state. Power-Troubleshooter (sleep/resume) and
  Kernel-Power 42 records are the fingerprint; their absence over days proves the
  machine was not sleeping, regardless of what the user saw.
- Missing update components as such — always read the helper's verdict line
  (`script helper says <absent|held|busy|live>`) rather than inferring from the
  lock's presence alone.

## 7. Reporting the result

Give the phase table with real timestamps, name the two or three costs with their
measured seconds, separate what you changed from what is still open, and say
plainly when a change is a workaround rather than a fix. If a verification
requires a relaunch you could not perform (for example, restarting the gateway
would SIGTERM the current session), say which check the next session must run and
what its expected signature is.

## 8. Make it recurring without misreading the trend

A one-off measurement answers "why is it slow now"; the natural follow-up is
"watch it". `scripts/bench_launch.py` does the recurring form: it pairs each
boot with its `gateway is ready` line, counts the `An update is finishing` polls
per launch, reads `state.db`/WAL size and counts read-only, checks the stale
lock and the gateway process count, optionally prunes by age, and appends one
JSON line to `logs/launch-bench.log`. Run it with `--apply` from a weekly cron.

Rules that keep a recurring report honest:

- **Never quote the window as current state.** After a fix, the last 20 launches
  still contain the pre-fix slow ones, so the window's median and its marker-wait
  count both look like failure while the fix works. Report the last-N (5) p50 and
  the marker waits inside that set as the current signal, and the window max
  separately as history. This is the difference between "still broken" and "the
  average is dragging an old number" — and a scheduled job writing the wrong one
  will send the next session chasing a solved problem.
- **Separate the false gate from a real update by poll count.** A launch that
  paid single-digit polls is the stale-lock false gate; a launch that paid dozens
  to hundreds was an actual update in flight, which is correct behaviour and not
  a regression. Same log line, opposite conclusions.
- **Report the prune count as a number, and parse `No sessions match` as zero.**
  A young store legitimately has nothing to prune; treating the phrase as a parse
  failure loses the only number the report had. An age-based prune is also not a
  size fix — a multi-GB store of recent sessions is a volume problem that only
  compaction addresses.
- **Never let the recurring job force compaction.** `hermes sessions optimize`
  refuses while a gateway/desktop/dashboard process holds `state.db`, and
  `--force` can leave every agent refusing turns. A job that runs inside the
gateway can therefore only ever report "optimize deferred" — print that instead
  of forcing it, and say compaction needs a full shutdown.

