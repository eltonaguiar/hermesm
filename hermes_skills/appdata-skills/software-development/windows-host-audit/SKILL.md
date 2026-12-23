---
name: windows-host-audit
description: Audit Windows autostart, services, tasks, posture.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags:
      - windows
      - security
      - services
      - scheduled-tasks
      - forensics
    related_skills:
      - systematic-debugging
      - agent-session-supervision
---

# Windows Host Audit

Auditing a Windows machine's startup surface, service inventory, scheduled
tasks, drivers, process provenance and security posture — and applying
reversible changes with before/after proof.

## When to Use

Load this skill when the request is any of:

- "the machine is slow / loud / hot / fan is noisy" — especially "check what is
  still running from before boot"
- "check all startup processes / services / scheduled jobs / drivers"
- "is this process malware / spyware / a keylogger / a token stealer?"
- "is this Electron app (DeepAI Code, VS Code fork, ...) secretly mining /
  trojaned?" - reverse-engineer its bundle with
  `references/electron-app-inspection.md`
- "my AV reported a trojan / miner / cryptojacking" — treat the vendor's
  threat label as a hypothesis, not a finding; work
  `references/av-detection-triage.md`
- "audit the registry for exploit surfaces", "is my setup secure"
- "disable this startup item / service / task", "what is eating my memory"
  — for the Game Bar/GameDVR overlay specifically, use
  `references/game-bar-disable.md`
- "what is this process sending on the network"
- "windows keep popping up / consoles flash / audio plays with nothing on screen" —
  attribute the creating process, then stop it creating one; work
  `references/desktop-popup-attribution.md` (hook-based window-creation detection, the
  cause→fix table, and the rule that every console spawn needs
  `creationflags=0x08000000`)
- "the PC randomly shuts down / reboots / goes into standby" — treat "standby"
  as a hypothesis from the user, not a finding; see
  `references/kernel-crash-forensics.md`
- "Macrium / my backup tool fails to create the volume snapshot", `0x80042316`,
  `0x80042301`, or a sharing violation on the product's `vss.log` — that is a
  wedged VSS session surviving reboots, not an AV lock; work
  `references/vss-snapshot-repair.md`

Do not use it for application-level debugging, for CI/workflow failures, or for
remote Linux hosts — those have their own skills.

## Non-negotiables for this user

- Execute the whole scope. Do not stop at a plan, a snippet, or an offer.
- **Say what you are working on in one line before a long tool chain, and land
  findings as they arrive.** These investigations run for dozens of tool calls;
  unbroken silence while probing reads as stalling and the user will interrupt to
  ask what you are even doing.  Prefix each batch with the one-line "checking X
  because Y", and report each measured result when it lands rather than saving
  everything for a closing summary. If the user asks what you are doing mid-investigation,
  stop and answer in one line before the next tool call — continuing a long chain
  silently reads as ignoring them.
- **Keep each probe short (≤30–60 s) or run it detached.** A single sampler or repository-wide
  grep that prints nothing for minutes looks identical to a hang from the user's side, and they
  will interrupt to ask what you are doing. Split long measurements into short batches, or start
  the watcher detached (hidden) and report its path immediately instead of blocking on it.
- Verify every claim on the live machine. A subagent's report is a hypothesis
  until the parent re-runs the decisive check.
- Prefer reversible changes (disable over delete, Manual over Disabled) and
  record the exact reversal for each.
- Deliver ONE changelog document, and state its absolute path in the reply.
  Structure it as numbered sections so later passes can append without
  rewriting. Per-probe raw evidence goes to a scratch dir, not the changelog.
- When the user declines a hardening step, record it as an explicit numbered
  decision ("D1 firewall off because X") in the changelog. Otherwise the next
  audit re-raises it as a finding and wastes the turn.
- Say plainly what is still risky even when the user has accepted it. State the
  residual path, not just the accepted choice.
- Rule YOURSELF in or out before blaming a vendor. If you deleted a service key,
  tore down a driver package, or changed any kernel-adjacent state on this host
  during the session, enumerate exactly what you changed and state whether the
  fault could be yours. "It was not me" is a claim to prove, not a default — and
  the user will ask.
- **Kaspersky and Malwarebytes both stay installed on this host (user decision).** Kaspersky keeps realtime protection running. The user directed Malwarebytes' service to Manual start (Stopped, no auto-start; manual scans still work) — that is the accepted state; do not re-enable its auto-start, and do not propose uninstalling either product or touching their filter drivers. Their input-path filters (`klkbdflt.K4W-21-27`,
  `klmouflt.K4W-21-27`, `klif`, `klbackupflt`, `MbamChameleon`) are the expected
  and correct state — a third-party keyboard filter that is validly signed and
  belongs to the installed AV is not a keylogger finding. When an AV filter sits
  above `kbdclass`, report it as "present, attributable, by design", not as a risk
  to remove. If a test genuinely requires disabling them, ask first and treat
  silence as no.
- Never write a finding that *reads* as a recommendation against something the
  user has accepted. If the point is "the changelog's description of this
  component is out of date", say exactly that and nothing about stopping it —
  this user reads an AV sentence containing "stopping the service" as a proposal
  and will (correctly) push back.

## Procedure

### 1. Measure before blaming

For "slow / loud / hot", establish the load first: boot time, uptime, logical
CPU count, load %, top processes by CPU-time, and each process's start time.
If every process started after this boot, there are no stale leftovers — say so
and move on rather than killing things.

- **Cumulative CPU-seconds is not a load metric — divide by uptime before ranking anything.** A "top CPU consumers"
table sorted by lifetime `CPU_s` mostly ranks *uptime*: `System`, `svchost`, `dwm` and any long-running agent sit at
the top of every such list on a healthy box. Normalize each row (`CPU_s / uptime * 100` = average % of one core)
and also express it against `logical_cpus` before calling anything heavy, because 24% of one core is 0.76% of a
32-thread machine and cannot freeze a desktop. Do the same total: (sum of non-idle CPU_s) / uptime is the machine's
average utilisation, and on this host it was ~3.4% — which is what turns "many heavy background services" into an
honest "the box is idle on average; the freeze was a burst".
- **A burst cannot be proven by cumulative counters, only by a sampler you installed BEFORE it.** "A short-lived
  process that has since exited" is an absence of data, not a finding: state it that way and install a 2 s sampler
  that logs every process above a threshold with RSS (a ready pattern is `references/resource-spike-forensics.md`).
  Filter out `System Idle Process` (pid 0) — its "CPU" is inverted idle time and it dominates any naive table.
- **Restarting a service RESETS its cumulative counter, so the process vanishes from a lifetime ranking while still
  burning the same CPU — measure the delta, not the total.** Verified: a vendor fan service at ~24% of one core,
  3,667 CPU-s lifetime, was restarted; the new PID showed ~4 CPU-s and dropped out of the top-16 entirely, while a
  15 s delta measurement immediately after restart still read 26.5%. Use `cpu_times()` deltas across a measured wall
  interval for any rate claim, and if you restarted the thing, say the total is no longer comparable.
- **A hot idle box is a policy problem, not a load problem: check temperatures before touching services.** On this
  host the fan ran hard at GPU 34 °C / ACPI zone 27.9 °C with 12% CPU; `Win32_Fan` exposes nothing and no RPM is
  readable, so "the fan got louder after my service restart" can only be answered by temperature + the vendor UI's
  profile, never by a health check. Report the temperature evidence and the one manual fix (reselect the fan profile
  in the vendor app); do not stop thermal services to quiet a machine that is already cold.

```powershell
Get-CimInstance Win32_OperatingSystem | Select LastBootUpTime, FreePhysicalMemory
Get-CimInstance Win32_Processor | Select Name, LoadPercentage, NumberOfLogicalProcessors
Get-CimInstance Win32_Process | Select Name, ProcessId, ParentProcessId, CreationDate
```

Check the GPU separately (`nvidia-smi`) — if the GPU is idle, the heat is CPU
side and process hunting is the wrong tool. When the complaint is a brief
freeze or an unresponsive desktop rather than sustained slowness, work
`references/resource-spike-forensics.md`: it lists the counters that survive
the incident (pagefile `PeakUsage`, Event 2004, process aggregates, GPU state),
what Sysmon cannot prove, and the 1 Hz sampler to install for the next one.

### 2. For noise/heat, audit the power plan before processes

A turbo-pinned CPU at 2% load looks exactly like "loud fan, nothing running".
See `references/power-and-fan-tuning.md` for the hidden processor GUIDs, the
silent-no-op trap, and why disabling vendor fan services makes it louder.

### 3. Inventory the autostart surface

Enumerate, in this order, and count each category:

1. `HKLM`/`HKCU`/`WOW6432Node` `...CurrentVersion\Run` values
2. Startup folders (user + common)
3. Services: auto-start, **delayed-auto-start** (registry `DelayedAutostart=1`),
   and auto-registered-but-not-running
4. Scheduled tasks (total, non-Microsoft, running, disabled)
5. Kernel drivers (auto/boot) — cross-check the result with `sc query <name>`;
   the WMI/driverquery view has a blind spot described in Pitfalls. Grade each
   one with `references/vulnerable-driver-triage.md`: imports show the primitive,
   the device object shows the handle, open handles show the real consumer, and
   `Start=4` is the only safe neutralisation for a resident image.
6. Run-once, Winlogon, AppInit, IFEO, COM, WMI (see step 6)

Dump to JSON with SHA256 + Authenticode per binary, then triage with a script.
Never interpret a 250-row table by eye — filter in code, print only flags.

### 4. Verify provenance, and do not stop at the signature

For each flagged binary: exists → `Get-AuthenticodeSignature` → `Get-FileHash`
→ look the hash up on VirusTotal (search by hash; no upload needed).

See `references/vendor-process-forensics.md` for MSIX/WindowsApps false
positives, the single-engine-noise rule, URL extraction from binaries, and the
respawn test for "who restarted this process".

### 5. ACL-check every service binary's directory — this is the real finding

A valid vendor signature is irrelevant if a non-admin can overwrite the file.
For each distinct parent directory of an auto-start or running service binary:

```powershell
icacls "<dir>" | Select-String 'Users|Everyone|Authenticated|zerou'
```

Flag any ACE granting `(F)`, `(M)`, `(W)`, `(AD)`, `(WD)`, `(WEA)`, `(WA)` to a
non-admin principal, especially an EXPLICIT (non-inherited, no `(I)` flag) ACE.
`LocalSystem` service + user-writable directory = SYSTEM escalation regardless
of signature. Also flag unquoted `ImagePath` values containing spaces — but only
escalate severity when the directory is *also* writable, since an unquoted path
in a non-writable Program Files tree is config hygiene, not a live path.

### 6. Registry exploit surfaces, in one pass

Check and record each explicitly, including the clean ones:

| Surface | Clean value |
|---|---|
| `AppInit_DLLs` (both bitnesses) | empty, `LoadAppInit_DLLs=0` |
| `Image File Execution Options` | 0 keys with `Debugger`/`VerifierDlls` |
| `exefile`/`batfile`/`cmdfile` open command | `"%1" %*` |
| Winlogon `Shell`/`Userinit`/`Notify`/`GinaDLL` | `explorer.exe`, `userinit.exe` |
| LSA packages + `RunAsPPL` | `msv1_0`+`scecli`, `RunAsPPL=2` |
| `KnownDLLs` | no entry with a path separator |
| netsh helpers / print monitors / BHO / ShellExecuteHooks | all Microsoft-signed |
| WMI `__EventFilter` + consumer | `NTEventLogEventConsumer` is non-executing and benign |
| HKCU `Software\Classes\CLSID` overrides | resolve each to a signed binary; per-user shadow of an HKLM CLSID is the hijack shape |

### 7. Posture snapshot

AV (Defender registry flags AND third-party services — a stopped AV that is
`StartType=Automatic` still looks healthy in Security Center), firewall per
profile, UAC (`EnableLUA`, `ConsentPromptBehaviorAdmin`, `PromptOnSecureDesktop`),
SMB1/signing, RDP, WinRM, Secure Boot, BitLocker, and every listener bound to
`0.0.0.0` or a LAN address with its owning process.

Secure Boot needs a pre-flight, not a recital: Windows 11 requires the
*capability*, so `Confirm-SecureBootUEFI = False` is a normal state and only
**boot-start** drivers can break a boot. Work
`references/vulnerable-driver-triage.md` §6 and report the signer classes before
proposing the toggle. Likewise, state the side effects in the same breath as an
UAC change: `EnableLUA=0` stops Store/UWP apps (Settings, Photos, Calculator)
from launching, and that is a consequence of the change, not a later surprise.

### 8. Credential-theft and keylogging surfaces

Only after the mechanical checks. See `references/credential-theft-surfaces.md`
— it separates *capability* from *evidence of use*, which is the distinction
that keeps the answer honest.

### 8b. When an AV product has already reported something

If the trigger is "the AV detected X", the threat label is the least reliable
field in the report and the most likely one to be wrong. Work
`references/av-detection-triage.md`. Three cheap steps settle it — a signature
check, a byte scan against what the detection NAME implies, and an execution
check — and the log's own action rows (`Deleted`, `Backup copy created`) are
where the real-world consequence hides, because that is where the product
destroyed data. Read that reference before answering, and do not retell the
label back to the user as though it were a finding.

### 9. Apply changes through an elevated payload that writes its own result file

On a host where elevation is silent, `Start-Process -Verb RunAs` completes with
no prompt, so this pattern is reliable and needs no user interaction:

1. Write the payload to a `.ps1` that records `before` state, performs the
   change, re-reads state, and writes everything to a result file.
2. Launch it: `Start-Process powershell -Verb RunAs -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File','<payload>' -Wait -WindowStyle Hidden`
3. Read the result file back and report the before/after it recorded.

- **Never put the payload inline in `-Command` with nested quotes — bash mangles it
  and you get orphaned elevated shells with no output.** The mechanism is bash
  expanding `$` variables inside double quotes: `$_` becomes the previous
  command's last arg, `$var` becomes the cwd, so a one-liner like
  `powershell -Command "Get-Process | where {$_.WorkingSet64 -gt 1MB}"` fails
  with confusing parse errors. Write the payload to a `.ps1` file and run with
  `-File` — even for read-only enumeration, never inline `-Command` with `$`.
  Never claim a change succeeded from the fact that the launcher exited 0; the
  result file is the proof.

### 10. Dead-target task sweep (safe bulk cleanup)

Enumerate tasks, resolve each action's target (expand env vars, strip `\\?\`),
and disable only those whose target is provably absent — **skipping
`\Microsoft\*` entirely**. Then re-read every task and report
`before → after` per task plus a total.

Pitfall: many Microsoft tasks reference binaries absent from a given Windows
build (update/notification helpers). That is a servicing artefact, not
tampering. Disabling them is noise at best and breaks servicing at worst.

### 11. Crash and reboot forensics

When the machine reboots, powers off or "sleeps" on its own, do not reason from
Event 6008 or from the Kernel-Power 41 timestamp: both can name a moment hours
earlier than the actual death, and a summary dump will not name the faulting
driver on its own. Work `references/kernel-crash-forensics.md` — it carries the
ledger method, the LastAliveStamp trap, dump-header uptime arithmetic,
`cdb.exe -z` symbolization from the WinDbg Store package, the PAGEDU64
signature, and how to test whether a named driver was even loaded at fault time.

- **Absence of a minidump is itself a finding: a hard freeze writes no dump.**
  Compare the newest `C:\windows\Minidump\*.dmp` mtime against the Kernel-Power
  41 / 6008 timestamp. If no dump accompanies the event, the machine hung (the
  kernel could not complete a bugcheck), so there is no faulting driver to
  symbolize — the correct conclusion is "hard freeze, not BSOD", and the next
  step is to capture a FULL dump next time (CrashDumpEnabled=2, pagefile ≥ RAM,
  or a DedicatedDumpFile) rather than blame a module.
- **A string of Kernel-Power 41s plus older BugCheck dumps is a pattern signal.**
  One unexpected reboot can be anything; several in a week, with 0x0000000a
  (IRQL_NOT_LESS_OR_EQUAL) dumps among them, argues driver-level instability, not
  bad luck. Report the series and the bugcheck codes, then check the load mix at
  the failure time (gateway/python/opencode/multi-instance Chrome) as an
  aggravator — but do not claim a specific owner until a dump names a frame.
- **WHEA event IDs 19/1 on/just-after boot are frequently informational, not
  hardware faults.** This channel also carries VBS-timer messages, Windows App
  Runtime installs and boot-tool options, so count WHEA-19 only after reading the
  payload text for an actual machine-check source. Storage health via
  `Get-StorageReliabilityCounter` (wear, temperature, read/write errors) is the
  cheap definitive hardware check for a freeze investigation.

## Pitfalls

- **Short-lived process spawns are invisible to polling — enable Process Creation auditing to capture them.** A process that opens and closes in milliseconds (e.g. a tool invoked per-command) will be missed by `tasklist` sampling no matter how tight the loop, and Windows logs no process-creation history by default. To catch the launcher and its command line: `auditpol /set /subcategory:"Process Creation" /success:enable` followed by `reg add "HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System\Audit" /v ProcessCreationIncludeCmdLine_Enabled /t REG_DWORD /d 1 /f`, then read Security log Event ID 4688 (filter by `ProviderName` for Security; the `Creator Process Name` names the launcher, `Process Command Line` names the action). Disable it again once solved or the logs fill. **Auditing being enabled is not the same as the events being retained:** 4688 volume is heavy (thousands per hour of uptime), and the default Security log is a 20 MB circular buffer that rolls over in ~25 minutes — so after a freeze/reboot the pre-incident events are already gone even though the policy shows `Success`. Before relying on 4688 for a post-mortem, enlarge the log (`wevtutil sl Security /ms:536870912`, verify with `(Get-WinEvent -ListLog Security).MaximumSizeInBytes`) and confirm the oldest retained 4688 predates the incident window; if not, say the window was rotated out instead of implying no processes spawned. For richer process forensics install Sysmon instead of leaning on 4688: download `Sysmon.zip` from download.sysinternals.com and a config (SwiftOnSecurity's `sysmonconfig-export.xml`), then `Start-Process Sysmon64.exe -Verb RunAs -Wait -ArgumentList '-i','<config>','-accepteula'`; verify `Get-Service Sysmon64` = Running and events flowing in `Microsoft-Windows-Sysmon/Operational` (EID 1 process-create with command lines, 3 network, 11 file-create). If the user's own agent spawned the process (e.g. a broad recursive filesystem scan via the shell instead of `search_files` with a scoped path), say so plainly and stop the scan — it is not a system anomaly. (Why: the only honest answer to "what is spawning X" is a captured creation event; polling says nothing about a process that is never alive at a sample instant.)
- **Filter Event 4688 by the structured `NewProcessName` property, never by regex over the raw message text.** The raw message embeds the full command line — including YOUR OWN query string. A PowerShell filter like `Where-Object {$_.Message -match 'find\.exe'}` matched the literal text "find.exe" inside the agent's own probe command lines and returned 519 false 'spawns' for a process that never ran. Query the typed properties instead: `$_.Properties[5].Value` is `NewProcessName`, `Properties[10].Value` is the creator's process name, `Properties[8].Value` is the command line. Match `Properties[5].Value -match 'name\.exe$'` and count real events — 0 real spawns is a clean verdict after 2,900+ creation events. (Why: a message regex cannot distinguish an event about a process from a command line that merely mentions its name.)
- **A threat label is not evidence about the file.** A false positive and a real
  detection carry the same alarming name. Decide from the artefact, and run the
  three tests in `references/av-detection-triage.md` before writing a sentence
  about containment. If you already accepted the label earlier in the same
  session, retract it explicitly and name the test that overturned it.
- **Count detections by the threat-name column, not by `status = 'Detected'`.**
  The action rows (`Deleted`, `Backup copy created`, `Corrupted`) carry the same
  threat name and are the rows where the product acted. Counting only
  `Detected` undercounts the incident and hides what was destroyed — and a
  `Deleted` row is not recoverable just because a backup row exists beside it;
  verify the quarantine store holds the file before promising a restore.
- **A signature is not safety.** The exploitable question is "who can write this
  file", answered by `icacls`, not by Authenticode.
- **MSIX/Store binaries report `NotSigned`.** The signature lives on the package;
  resolve it with `Get-AppxPackage` before calling anything unsigned a finding.
- **One VirusTotal engine is noise.** Three different low-prevalence engines each
  flagging a different vendor-signed binary is heuristic noise, not compromise.
- **Disabling a vendor UI task does not free its memory** if a LocalSystem broker
  service respawns the UI. Test by killing the processes and re-counting after
  ~20s; attribute the respawn to the service, not the task, and do not claim
  savings you did not observe.
- **A vendor driver-updater logon task that opens an *Administrator console* cannot be hidden with a window-style flag — move it to session 0 instead.** `ADU.exe` (ASUS Driver Hub) self-elevates, so the console belongs to the elevated child and `-WindowStyle Hidden`, a shortcut's "Run: Minimized", or `CREATE_NO_WINDOW` on the parent do nothing. Changing the task's account to `SYSTEM` runs it in session 0, which has no desktop: `schtasks /change /tn "\ASUS\AsusDriverHub" /ru "SYSTEM"`, then prove it instead of assuming — `schtasks /run` and read `tasklist /fi "imagename eq ADU.exe" /fo list /v` for `Session#: 0`, `User Name: NT AUTHORITY\SYSTEM`, `Window Title: N/A`. This keeps the updater working (unlike disabling it) and leaves the trigger untouched. Hardware-role ASUS tasks (AcPowerNotification, GpuFanHelper, ArmourySocketServer, ASUSUpdateTask*) stay as they are.
- **Make a silenced vendor task self-healing, because the vendor re-registers it.** Driver-hub updates rewrite their own task definition, which puts the account back to `Users` and the popup returns, so a one-shot `/change` is a fix until the next update. Keep a canonical task XML (`schtasks /query /tn <task> /xml`, with `<UserId>S-1-5-18</UserId>`, `<RunLevel>HighestAvailable</RunLevel>` and `<Hidden>true</Hidden>`, written as UTF-16) and a small watchdog that re-imports it (`schtasks /create /tn <task> /xml <canonical> /f`) when the live definition drifts. Register the watchdog as a `SYSTEM` task running `pythonw.exe` on a short repeat so it has no window of its own, and log one line per repair. **Never recreate a task that is absent** — uninstalling the product must not resurrect its feature; repair drift only. Verify the loop once by reverting the account by hand, watching the watchdog repair it, and confirming the second run is silent.
- **Disabling the updater is the alternative, not the default.** Disable only when the user does not want vendor driver/BIOS updates at all: `MSYS_NO_PATHCONV=1 schtasks /change /tn "\ASUS\AsusDriverHub" /disable`, verify `Status=Disabled`, reversible with `/enable`. When the ask is "stop the popup", silence it and keep the update path.
- **`powercfg` alias names silently no-op** for hidden processor settings; use
  the real GUIDs and verify the index actually changed.
- **Disabling vendor fan control makes the machine louder**, because fans fall
  back to the BIOS curve. Quieter means a Silent/custom curve, not fewer services.
- **A recorded parent PID is often already gone.** Infer the launcher from start
  time ordering and label it as inference.
- **`StartType=Automatic` with `State=Stopped`** is the shape of an AV that was
  disabled "temporarily" and will return on reboot — say when the window ends.
- **Windows Search / Edge WebView2 trees are multi-process.** 18 `msedgewebview2`
  processes are usually 3 hosts × 6 children, not 18 apps; group by parent before
  reporting.
- **`Win32_SystemDriver` and `driverquery` silently DROP drivers whose image
  metadata the caller cannot read.** A driver whose `.sys` sits in `%TEMP%` or a
  protected directory can therefore be fully loaded while absent from both the WMI
  inventory and the Autoruns export — so "510/510 drivers signed, none unsigned"
  is not a complete statement. The SCM reads the same data without that filter:
  enumerate `HKLM\SYSTEM\CurrentControlSet\Services` and confirm each candidate
  with `sc query <name>` (it reports `STATE : 4 RUNNING` even when WMI omits the
  row). When WMI and `sc` disagree about a driver existing, believe `sc`.
- **A write test run from an elevated shell proves nothing about writability.** An
  admin token can write `Program Files`, so a probe launched with `Run As
  Administrator` succeeds everywhere and manufactures false positives. Judge who
  can write a path with `icacls` on the binary AND its parent directory, looking
  for `(F)/(M)/(W)/(WD)/(AD)` granted to `Users`, `Everyone`,
  `Authenticated Users` or `Interactive`; run any behavioural write test from a
  **non-elevated** context, which is the threat model.
- **Enumerate every task whose action resolves to the same binary before
  declaring an escalation closed.** Vendors register sibling tasks (an updater and
  an "assistant" updater, one per product channel) that invoke the identical
  user-writable executable. Demoting one `HighestAvailable` task while a twin
  still runs the same path leaves the path fully open; grep all tasks by
  `Actions.Exec` target, not by task name.
- **A loaded driver cannot be deleted, and that is not a failure.** Windows keeps
  an open handle on a resident image, so `Remove-Item` returns "Access is denied"
  no matter the privilege. Neutralise it in two moves instead: delete the service
  key (`sc delete`, then remove the registry key if `sc` left it) so it cannot
  load again, and schedule the file for removal at next boot by appending
  `\??\C:\path\to\file.sys` followed by an empty string to
  `HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\PendingFileRenameOperations`
  (MultiString). Report it as "key gone, image resident until reboot", never as
  a failed removal or as still-active persistence.
  **The resident window is a stability hazard, not just cosmetic.** A driver
  whose service key is gone but whose image is still loaded can no longer be
  stopped or unloaded cleanly, yet still owns DPCs and device objects. So: never
  `Stop-Service` it to "finish the job", never chain several such removals into
  one session, and if a bugcheck lands within hours, enumerate those orphans in
  the crash dump's module list before blaming a vendor.
- **Removing a remote-access or game-streaming product means removing its kernel
  drivers, not just its service.** Packages of this class install virtual device
  drivers alongside the userland service (virtual display, virtual USB/HID
  adapter) which survive a service stop and keep a driver object loaded. Run each
  vendor uninstaller, then re-enumerate drivers and device installs for the
  product name,  force-delete a leftover package with
  `pnputil /delete-driver <oem.inf> /uninstall /force`, and verify the program
  directories, services, uninstall keys and drivers are all gone before claiming
  removal.
  **The vendor directory is not the driver's home.** Kernel packages live in
  `C:\Windows\System32\DriverStore\FileRepository\<name>.inf_amd64_*` and the
  service stays registered and RUNNING after the program folder is deleted, so
  removing `C:\Program Files\<vendor>` proves nothing. Verify with
  `Get-CimInstance Win32_SystemDriver | ? Name -match '<pattern>'` and only then
  decide. Set `Start=4` on a survivor rather than stopping it live.
- **PowerShell aliases beat functions of the same name.** Defining
  `function H` as a header helper and then calling `H "text"` silently invokes
  the built-in alias `h` → `Get-History`, which dies with "Cannot bind parameter
  'Id'" and writes nothing to your output file. Alias resolution runs before
  function resolution, so never name a helper after a single-letter alias
  (`h`, `w`, `r`, `d`, `s`) — prefix it (`Add-Header`, `WLine`).
- **`.Substring(0, N)` must measure the string it is slicing.** The recurring
  crash is computing N from one variable and slicing a differently normalised
  copy — `(($m -replace '\s+',' ').Substring(0,[math]::Min(160,$m.Length)))`
  throws ArgumentOutOfRange as soon as the collapse shortened the string.
  Normalise into its own variable, then guard that same variable.
- **`-Verb RunAs` cannot be combined with `-RedirectStandardOutput`** — it fails
  with AmbiguousParameterSet before running anything. Put the redirection inside
  the elevated payload (it writes its own result file, per step 9) and launch
  with `-Verb RunAs` alone.
- **Never `sed -i` a Windows path.** Backslash escapes are consumed and the file
  is corrupted with control characters, producing "Invalid argument" on the next
  run. Rewrite or patch the file instead.
- **Event IDs are not unique across providers.** Filtering `Id=12` alone returns
  boots AND `UserModePowerService` "powercfg reset policy scheme" records, so a
  boot count computed by ID silently inflates. Always add `ProviderName` and, for
  boots, match the message "operating system started".
- **Serialise installers — exit code 1618 is a collision, not a bad package.**
  Two overlapping `winget` jobs return `Another installation is already in
  progress` and can leave a split install: new binary on disk, old component
  versions still in the uninstall registry. Drain `msiexec` first, upgrade one
  package at a time, and after any 1618 re-read BOTH the registry components and
  the binary's own `--version` before calling it done — the on-disk exe can
  already report the new version while the registry still lists the old one.
  Recovery has three traps of its own. (a) A plain `winget uninstall --id <pkg>`
  refuses once several versions are registered, with "Multiple versions of this
  package are installed"; pass `--all-versions`. (b) A killed elevated installer
  can leave an orphan `msiexec /V` holding the mutex for minutes, so every retry
  returns 1618 again — list `msiexec.exe` with its command line and start time,
  match it against your own aborted run, and clear that one before retrying.
  (c) A hybrid install shows up at runtime, not in `--version`: the interpreter is
  fine and its C extensions fault. Test with `python -c "import asyncio"` (and a
  second extension such as `ssl` or `sqlite3`), not just `print(1)` — exit
  `-1073741819` (`0xC0000005`) on the imports means mismatched `.pyd` files even
  though `python --version` reports the new build. Anything that shells out to
  `python` and judges success by exit code will then report failure while having
  completed its work, so check the real side effect before believing the error.
- **An interactive uninstaller will starve the rest of the batch.**
  `Start-Process -Wait` on a vendor uninstaller that raises a UI blocks the whole
  payload, so every later removal silently never runs and the result file looks
  like a partial success. Run UI-driven uninstallers as their own step, confirm
  `uninst`/`UninstallUI` processes have exited, and keep quiet/silent removals in
  a separate pass.
- **Match a driver by its SCM service name, not the filename a report quotes.**
  The file a vendor ships and the service the kernel registers routinely differ
  (a `CtiAIo64.sys` shipped by a vendor registers as service `CTIAIO`), and
  reports also carry product codenames that match no service at all. So a
  name-based check run against the quoted filename returns "absent" and closes a
  live finding, while the same sloppy matching also invents drivers that are not
  on the host. Enumerate `Win32_SystemDriver` plus
  `HKLM\SYSTEM\CurrentControlSet\Services` for the product family and reconcile
  against the inventory before believing either verdict; a driver table written
  from filenames is a hypothesis until each row maps to a real service key.
- **Residency in a crash dump's module list is not attribution.** A loaded driver
  is a suspect list, not a verdict; only the faulting frame names the owner. See
  `references/kernel-crash-forensics.md` §4 before repeating anyone's
  "CONFIRMED" claim, including a subagent's.
- **A cluster of recursive-scan processes with large CUMULATIVE CPU is the signature of a stuck agent-spawned root scan — and "the UI/chat is lagging" is that class of symptom.** Broad recursive filesystem searches run from the shell (instead of `search_files` with a scoped path) can leave processes parked for days, each accumulating tens of CPU-hours and hammering the disk: `find / -name <target>` under MSYS, and equally `powershell -Command "Get-ChildItem -Path C:\Users\<user> -Recurse ..."` with no termination. Two such PowerShell scans were carrying ~36 and ~32 CPU-hours while the user's chat took minutes to load.
  Detect by cumulative CPU SECONDS, not instantaneous CPU% — `.CPU` / `KernelModeTime+UserModeTime` is total processor time, so a long-stuck process shows an enormous number while adding almost no current load:
  `Get-CimInstance Win32_Process | ? { $_.Name -in 'powershell.exe','find.exe' } | Select ProcessId,Name,@{n='CPU_s';e={[math]::Round($_.KernelModeTime/1e7+$_.UserModeTime/1e7)}},CommandLine | Sort-Object CPU_s -Descending`
  Read each `CommandLine` before acting: a `-Recurse` over a whole user profile (or `find /`) confirms the class; anything else is not yours to kill. Sweep: `Stop-Process -Id <pid> -Force` only those PIDs, then verify with `Get-Process -Id <pid>` returning nothing and report the process count before → after. Some PIDs survive the first pass (respawned or stale snapshot); re-check and re-kill once.
  **Do not call the lag explained until the host looks healthy afterwards.** State what else you measured — free RAM, the biggest working sets, whether the scans are gone — because "the lag was the scan" is a hypothesis the moment before you kill it and a finding only after.
- **Never kill a process you have not identified by command line, and never
  kill a top-memory process just because it is big.** Before terminating
  anything, resolve it with `Get-CimInstance Win32_Process -Filter "ProcessId=x"`
  and read `CommandLine` — the Hermes gateway (`hermes_cli.main gateway run`)
  and the desktop app are legitimately the largest `python`/`Hermes Agent`
  consumers, and killing either ends the session. The safe kills are only
  confirmed-junk or agent-spawned stuck children (e.g. a hung `git index-pack`
  from an abandoned clone, which can hold 1.5-2 GB). After killing, verify with
  `Get-Process -Id <pid>` returning nothing before claiming the memory was
  freed; report before/after free RAM.
- **Memory audits must distinguish system, user-owned and agent-owned big
  consumers.** `Memory Compression` and `svchost` are system; `Everything`
  (indexer), open IDEs (`Cursor`/`Code`/`DeepAI Code`), and `opencode serve`
  are user tools; `bun` MCP servers serve peers. Do not terminate any of them
  without an explicit user go-ahead — say plainly they are left in place and
  why, rather than silently skipping them.
- **A GPU-utilization report needs three sources read together:**
  `nvidia-smi --query-gpu=utilization.gpu,memory.used,...` for the aggregate,
  `--query-compute-apps` for real compute consumers, and the plain process
  list. Desktop/OS apps show `[N/A]` memory in the compute-apps list, which
  means "holds a small graphics slice", not "AI workload". Likewise, a cloud
  model provider configured by API-key passthrough (Ollama Cloud, Strata) runs
  NO local model process: seeing only the router client (e.g. FreeLLMAPI) is
  the correct, complete picture — do not report an "AI model hog" that does
  not exist locally. Windows needs backing store at least the size of physical memory to
  stage a kernel or complete dump, and when it does not have it, it silently falls
  back to a kernel-generated triage minidump — a couple of hundred KB, no
  `MEMORY.DMP` on disk, and a `Dump.Attributes.KernelGeneratedTriageDump: 1`
  attribute in `!analyze -v`. So "no MEMORY.DMP appeared despite the setting" is
  a space problem, not a settings problem: compare
  `Win32_PageFileUsage.AllocatedBaseSize` against
  `Win32_ComputerSystem.TotalPhysicalMemory` before touching `CrashControl`, then
  set `DedicatedDumpFile` to a volume with at least RAM-size free space (that
  path removes the pagefile dependency entirely) and raise `AlwaysKeepMemoryDump`.
  Always state which dump type you actually got: a triage dump's stack is short
  and will make a bystander driver look like the owner.
- **Classify third-party kernel drivers by signer, not by path.** Every resident driver loads from `system32\DRIVERS` or DriverStore, so a path-based "is Microsoft?" filter marks NVIDIA, Kaspersky and MSI drivers as Microsoft and hides the whole third-party surface. Resolve the actual signer (`Get-AuthenticodeSignature` on the `.sys` path, stripping `\??\` and `\SystemRoot\`) and treat only a `Subject` containing "Microsoft" as Microsoft; report every other running driver with its signer.
- **Vendor AV self-protection blocks `Set-Service`, but the registry write still works.** Malwarebytes/Kaspersky refuse SCM startup changes ("Access is denied"); write `Set-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Services\<svc>' -Name Start -Value 3` (3=Manual, 4=Disabled) and verify with `Get-ItemProperty`.
- **On this host, vendor update-checker background services are disable-approved; hardware-role services are keep.** Samsung Magician SVC, ASUS update checkers (`asus`, `AsusUpdateCheck`, `AsusROGLSLService`) and Intel XTU OC-apply (`XTU3SERVICE`, `XTUComponent`) exist only to check for updates / apply OC, and the user wants them off. Keep the ASUS fan/AI Suite hardware chain (`Asusgio3`, `IOMap`, `AsusFanControlService`, `GpuFanHelper`) unless BIOS QFan controls fans; pure-RGB drivers (SignalRGB, SONiX DRAM) are optional and safe to disable.
- **A kernel-held or ACL-denied file makes `Test-Path`/`Get-Item` lie — they return False/"does not exist" while the file is present.** Verify existence by enumerating the parent instead (`Get-ChildItem C:\ -Force | Where-Object {$_.Name -eq '...'}`), then `Remove-Item` fails with the real reason ("being used by another process"). Do not report "gone" from Test-Path alone.
- **Clearing the `DedicatedDumpFile` registry value does not free the file while the system is up.** The kernel holds an exclusive handle on `C:\dedicateddump.sys` (preallocated at boot, can be ~65 GB) until shutdown — `Remove-Item`/`takeown`/`icacls` all fail with "being used by another process" or a masked "not found". The reliable removal is: set `DedicatedDumpFile=''` and `DumpFileSize=0` in `CrashControl`, then delete via a SYSTEM scheduled task triggered AtStartup (`cmd /c del /f /q "C:\dedicateddump.sys" & schtasks /Delete /TN <task> /F`), never by retrying the delete live. Verify the task registered (schtasks /Query) before telling the user to reboot.
- **Two byte-identical 0x0A IRQL bugchecks with the same fault parameters are the same lower-level driver NULL-deref, not coincidence** — when their IPs differ only by kernel ASLR base, attribute both to one ring-0 module family; SCM Event 7045 (which drivers re-registered across those boots) names the family. A preceding WATCHDOG/4400 live-kernel dump is a hang-state precursor. And a pagefile physically on one volume while config points to another is a diagnostics trap — confirm the actual path (`Win32_PageFileUsage` vs `...Memory Management\PagingFiles`) before claiming a misconfiguration.

- **`0xc0000142` on several unrelated binaries at once is a startup-environment defect, not three broken installs.** When `node.exe`, `git.exe` and `python.exe` all fail to initialise in the same window (and a "Application Error" modal appears), look for a shared loader input before reinstalling anything: a stale `AppInit_DLLs`, or — the common one — an inherited `PYTHONPATH`/`PYTHONHOME` pointing at a different virtualenv, which makes `python.exe` die while loading its own DLLs. Fix the launcher, not the binaries: spawn with `PYTHONPATH`/`PYTHONHOME` popped from the environment and set to exactly what that process needs, add a small retry loop that logs `attempt=N rc=M` to a file, and set `HKLM\SOFTWARE\Microsoft\Windows\Windows Error Reporting\ErrorMode=2` (REG_DWORD) so a background failure does not park a modal dialog on the user's desktop. Then prove it: run each binary directly and quote its `--version`, and confirm zero error windows remain. Do not attribute this class to an antivirus without evidence — the same cluster appears when the AV is merely restarted, so record which of the two actually changed first.

- **A quarantined kernel driver that reappears is identified by hashing the live image against every vendor copy, not by filename or the service that looks responsible.** Vendors ship several builds of the same-named driver across product lines and versions; the live `IOMap64.sys` matched the AI Suite III / VGA COM 3.2 build while the disabled file was ROG Live Service's 3.5, so the assumed rearm path was wrong. Enumerate vendor directories and DriverStore, `Get-FileHash` each copy, compare to the running image, and correlate Event 7045 install times with boot. A driver version can also go backwards after quarantine, because an updater may reinstall an older signed build. After the next reboot verify the hash AND the absence of new 7045 events, never the filename alone.

## Process leftovers, and forensics with Argus

- **Leftover `conhost.exe` / `git.exe` piles are console-host artefacts, not malware.** Every console app spawned by a
  console-less parent (the gateway, an editor/agent extension, a cron) gets a NEW hidden console plus its
  `conhost.exe`; a git that is stuck (credential prompt, pager, repo lock) keeps its console alive, so hundreds can
  accumulate over days. Count by name with `psutil.process_iter`, and before killing anything map each pid to
  `ppid` + command line; a `git fsmonitor--daemon` is persistent by design and must not be killed.
- **When `tasklist`/`powershell.exe` return empty through the bash wrapper, use `psutil` inside `execute_code`**
  instead of assuming nothing is running - the wrapper can swallow a native tool's console output, and an empty
  table is not evidence of an empty process list.
- **Argus (the Task Manager app) is the process-history oracle: install it as an MCP server** with
  `manage_connections install` `{name: "argus", mcp: true, command: "C:\\Program Files\\Argus\\argus.exe", args: ["--mcp"]}`,
  then use `mcp__argus__*` (`get_overview`, `list_processes`, `get_history_processes`, `find_history_events`, ...).
  Its recorded history lives in `%LOCALAPPDATA%\dev.argus.taskmanager\history` (daily `.hist/.proc/.idx/.roll` files),
  so a past incident CAN be investigated after the fact: rank processes for the window by `cpuPeak` or by `disk`
  totals rather than averaging over the whole day.
- **A "freeze" with low CPU and a saturated disk queue is disk I/O, not CPU.** `C:\Users\<user>\PerfLogs\freeze_*.txt`
  captures carry the trigger metric (`diskq=` tens of seconds); cross-reference the same window in Argus history sorted
  by disk. A runaway `grep.exe`/`find.exe` scanning a whole drive shows hundreds of GB of `diskReadMiB` in minutes and
  stalls every app behind it, including the browser; check each heavy pid's command line before blaming a vendor app.

## Never spawn a console onto the human's desktop

Every `powershell.exe -Command`, `cmd /c`, `wscript` or `subprocess.run(..., shell=True)` opens a console host that flashes or
lingers on the user's screen. They notice, and it reads as the agent taking over their machine.

* Query Windows with Python APIs: `ctypes` for windows/processes/sessions, `winreg` for the registry, `sqlite3` for
  `state.db`, `glob`/`os.stat` for files.
* When an EXE is unavoidable (`tasklist`, `schtasks`, `taskkill`), call it with argv, `shell=False`, and
  `creationflags=0x08000000` (CREATE_NO_WINDOW). No exceptions for "quick queries".
* **`-WindowStyle Hidden` is not the same as no console.** Where Windows Terminal is the default terminal,
  an elevated or scheduled `powershell -WindowStyle Hidden` still gets a console allocated and the user sees
  a flashing tab. For anything that must leave no trace, run it through `wscript //B <script.vbs>` with
  `sh.Run cmd, 0, False` (SW_HIDE), or use the GUI-subsystem `pythonw.exe` for pure-Python work.
* Never use PowerShell to read event logs when `wevtutil` or a direct API call will do; never use `shell=True`.
* Long jobs go to a background runner that writes a log - nothing that takes minutes should hold a turn.
* A stray console you find later may be the user's (an elevated PowerShell especially): identify by window title and owning
  pid before touching it, and leave it alone if you cannot prove it is yours.

## Reporting shape

Lead with the number that matters (free RAM, bytes moved, count disabled), then a
small table of per-item results, then the one honest caveat, then the file path.
Verdicts are "not suspicious — because X", never "appears safe".
