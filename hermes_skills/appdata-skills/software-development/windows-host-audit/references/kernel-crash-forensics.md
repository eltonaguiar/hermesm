# Kernel crash and reboot forensics (Windows)

For "the PC randomly shuts down / reboots / sleeps on its own". The user's own
label ("standby", "power cut", "overheating") is a hypothesis. Classify each
incident from evidence before proposing anything.

## 1. Build the incident ledger, not an event dump

Query by IDs across the whole retention window, then pair each session end with
the boot that follows it:

```powershell
Get-WinEvent -FilterHashtable @{LogName='System'; StartTime=(Get-Date).AddDays(-120);
  Id=@(12,13,20,27,41,42,107,109,6005,6006,6008,6013,1074,1075,1076,1001)}
```

Rules that decide the whole investigation:

- **Kernel-Power 41 and EventLog 6008 are logged on the NEXT boot and describe
  the session that just died.** A 41 appearing 3 seconds *after* a boot is a
  report about the previous session, not a new event. Pairing them with the
  following boot (not the preceding one) is the off-by-one that inverts every
  conclusion.
- **6008's "previous shutdown at ..." is the LastAliveStamp, not the time of
death.** Windows refreshes that stamp lazily and stops under IO pressure, so it
  can lag the real crash by hours. Never quote it as the crash time.
- **The real crash time comes from the dump header.** `!analyze` prints
  `System Uptime`; `crash_time = dump_write_time - uptime`. Cross-check that the
  result equals a known boot time. This is what distinguishes a 22-second
auto-reboot from an 84-minute outage.
- **1074 is where "who did it" lives.** It names the initiating process and the
  reason code. `TrustedInstaller`/`0x80020003` or `MoUsoCoreWorker`/`0x80020010`
  = Windows Update. `msiexec`/`0x80030002` = Installer completing. `shutdown.exe`
= a script. `explorer.exe`/`StartMenuExperienceHost` = the human. No 1074 at all
  = the box died, not that something restarted it.
- **Event ID 12 is shared.** `Kernel-General` logs boots; `UserModePowerService`
  logs `powercfg reset policy scheme` under the same ID. Filter on
  `ProviderName` plus the "operating system started" message, and de-duplicate a
  boot that logs twice ~26s apart, or the boot count is meaningless.
- **`Boot type` (ID 27)**: 0 cold, 1 hibernate resume, 2 standby resume, 3
  fastboot. Resumes are not reboots; a resume from standby that the user calls a
  reboot changes the diagnosis entirely.

## 2. Classify each incident into exactly one bucket

| Signal | Meaning |
|---|---|
| `41` with `BugcheckCode != 0` + a `1001` | real BSOD; go read the dump |
| `41` with `BugcheckCode = 0`, `PowerButtonTimestamp = 0` | kernel died with no chance to write — power delivery, thermal trip, or a hard hang |
| `41` with `PowerButtonTimestamp != 0` | someone/something held the power button |
| `1074` + clean `6006` | deliberate |
| gap of many hours after a code-0 stop | machine did not come back: it powered off or hung, it did not reboot |

Report counts per bucket. A run of code-0 stops with long off-gaps is a
different problem from a run of bugchecks and must not be merged into one
verdict.

**Negative evidence settles the sleep question outright.** Zero Kernel-Power `42`
("entering sleep") and zero `Microsoft-Windows-Power-Troubleshooter` records in
the window proves the machine never entered standby, whatever the user saw. Query
both providers explicitly and quote the empty result; do not infer sleep from a
blank screen or a dark monitor. Pair it with the sleep timers —
`powercfg /query SCHEME_CURRENT SUB_SLEEP STANDBYIDLE` and `SUB_VIDEO VIDEOIDLE`
(`0x0` = never) — and note that only the AC index was changed when the user says
they disabled sleep, since DC keeps its own values.

## 3. Open the dump with the Store WinDbg, not a guess

First check the signature — it decides which parser applies:

```python
open(path,'rb').read(8)   # b'MDMP' = minidump; b'PAGEDU64' = kernel/summary dump
```

A `PAGEDU64` file in `C:\Windows\Minidump` is a Windows 11 *automatic memory
dump* (~220 KB summary + pages in the pagefile). A minidump parser on it fails
with "not a minidump" — that is a wrong-parser error, not a corrupt dump.
Reading `C:\Windows\Minidump` at medium integrity can also fail with
PermissionError; copy the file to a scratch dir first.

The WinDbg Store package installs `cdb.exe`/`kd.exe`, but `C:\Program
Files\WindowsApps` is not traversable from a normal shell. Resolve the path via
PowerShell instead of globbing:

```powershell
$loc = (Get-AppxPackage -Name Microsoft.WinDbg).InstallLocation
$cdb = Join-Path $loc 'amd64\cdb.exe'
$env:_NT_SYMBOL_PATH = 'srv*C:\symbols*https://msdl.microsoft.com/download/symbols'
& $cdb -z $dump -c '!analyze -v; .echo ##### MODULES #####; lm kv; q' *>&1 |
  Out-File 'analyze.txt' -Encoding UTF8
```

Symbol download makes this minutes-long: run it as a background job and continue
with other evidence rather than blocking. Use `cdb.exe` (console), not `windbgx`
(GUI alias) - the CLI form returns the text you need. Pass the `-y` symbol path
in native Windows form (`srv*C:\...*https://...`): an MSYS-style `/c/...` path
from bash is accepted silently but downloads no symbols, so `!analyze` falls
back to address-only output that looks like a module-less crash.

## 4. Read the verdict correctly

`SYMBOL_NAME` names where the instruction was, which is often **not** the
guilty component:

- `nt!KiExecuteAllDpcs+N` + `AV_nt!KiExecuteAllDpcs` = the kernel faulted while
  dispatching **someone else's** DPC. A write to a small address such as `0x20`
  is a NULL DPC object plus a struct offset. The guilt is a third-party driver
  that queued a freed/double-queued/NULL DPC. Do not report "Windows crashed".
- Bugchecks in unrelated subsystems across weeks (`0x50` page fault, `0x0A` IRQL,
  `0x10E` video memory) do not implicate one driver by correlation alone.
- **Residency is not attribution, and the two get conflated constantly.** A
  driver appearing in the dump's module list only proves it was mapped when the
  box died. The owner is whatever `MODULE_NAME` / `IMAGE_NAME` /
  `FAILURE_BUCKET_ID` / `SYMBOL_NAME` name, i.e. what is on the `STACK_TEXT`
  frames between `nt!KiPageFault` and the faulting instruction. A peer agent
  reading `lm` output and declaring a suspect "CONFIRMED" has proved nothing;
  say so and re-derive from the stack.
- **A later crash with a named module supersedes an earlier generic one.** The
  same bugcheck parameters recurring (`0A` with `0x20, 2, 1` each time) while the
  bucket moves from `AV_nt!KiExecuteAllDpcs` to `AV_<driver>!unknown_function`
  means the first dump caught the dispatcher and the second caught the queuer.
  Take the named module as the owner and re-read the old dump through that lens
  instead of defending the earlier hypothesis. KASLR changes the faulting
  address between boots, so compare the parameters and the module, never the
  absolute address.
- **A crash that reproduces after you unloaded suspects eliminates them.** If
  the fault returns on a boot taken *after* drivers were set `Start=4`, those
  drivers were not resident and are not the cause. State the elimination as a
  finding; it is worth more than another round of presence-checking.

`kb` showing only `nt!KiIdleLoop` and `r` showing `nt!KeBugCheckEx` mean the
saved context is the bugcheck call, not the fault — a summary dump cannot name
the DPC owner. Say that plainly rather than implying attribution you do not have.

## 4b. Live-kernel WATCHDOG dumps corroborate a GPU/driver verdict

When the bucket names a display/driver module (e.g. `nvlddmkm.sys`), check
`C:\Windows\LiveKernelReports\<Type>\` (`WATCHDOG`, `WATCHDOG4400`,
`ResourceTimeout`) for dumps of the same era. They are PAGE-format live-kernel
captures — run the same `cdb -z ... -c "!analyze -v; q"` command on them.
- `VIDEO_DXGKRNL_BLACK_SCREEN_LIVEDUMP (0x1A8)` = the dxgkrnl black-screen
 -state checker fired (user hotkey or timeout), process `dwm.exe`; it flags
  display-state instability, not a crash. A cluster of these around the 0xA
  dumps makes a display-driver verdict credible, not just possible.
- `VIDEO_MINIPORT_BLACK_SCREEN_LIVEDUMP (0x1B8)` is the sibling code: process
  `dwm.exe`, `MODULE_NAME dxgkrnl.sys`, bucket
  `LKD_0x1B8_dxgkrnl!DxgCreateLiveDumpWithDriverBlob`, stack
  `watchdog!WdpDbgCaptureTriageDump` <- `dxgkrnl!DxgkCheckDisplayState` <-
  `dxgkrnl!DxgkEscape`. Read the actual `!analyze` header instead of assuming
  which of 0x1A8/0x1B8 a dump carries - both appear under `WATCHDOG` and
  `WATCHDOG4400`, and peer agents quote them inconsistently.
- **A hang with no dump still leaves a liveness trace.** If any process kept
  writing logs/files after the 6008 stamp (e.g. an agent gateway log minutes
  past it), the kernel was alive and only the UI/display path hung - the
  display-stack signature, not a kernel death. State that inference with the
  file mtimes that prove it, and do not merge it with a real bugcheck verdict.
- `ResourceTimeout` / WATCHDOG4400 dumps point at a stuck DPC or resource
  timeout — a second, independent angle on the same instability.
- Treat these as corroboration only: they prove the display subsystem was
  misbehaving in the same window, they do not replace the named frame of a
  real bugcheck.

## 5. Test candidate drivers against the module list

This is the decisive cheap check and it is routinely skipped. `lm kv` in the
same output lists every loaded module with base addresses:

```bash
tr -d '\r' < analyze.txt | grep -aE '^fffff804`[0-9a-f]{8} fffff804`[0-9a-f]{8}'
```

Matching a driver's base+size against its on-disk file size confirms it was
**resident at fault time** rather than merely installed. An 8-hex address before
the backtick is required — a 5-hex regex silently matches nothing and reads as
"not loaded", which is the false negative that closes a real lead.

Also check what *you* removed: any driver you deregistered this session that is
still in that list is an orphan and belongs at the top of the suspect list.

## 6. Close the evidence gap for next time

```powershell
Set-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\CrashControl' \
  -Name CrashDumpEnabled -Value 7 -Type DWord   # 7 = automatic; 3 = small
```

A small dump (3) cannot resolve a DPC owner. Automatic (7) writes the pages
needed for `!analyze -v` to name the driver. State that the *next* occurrence is
the one that will be attributable, rather than implying this one is solved.

**Setting 7 is not enough — the pagefile has to be big enough to hold the dump.**
Windows silently falls back to a *kernel-generated triage minidump* when it
cannot write the configured dump, so the setting looks correct, no `MEMORY.DMP`
appears, and every crash yields only a summary. Verify before promising anything:

```powershell
Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\CrashControl' |
  Select CrashDumpEnabled, DumpFile, DedicatedDumpFile
Get-CimInstance Win32_PageFileUsage | Select Name, AllocatedBaseSize   # MB
(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB
```

A kernel or complete dump needs the pagefile on the boot volume at **>= RAM**
(~64 GB of pagefile for 64 GB of RAM). A 28 GB pagefile against 63.7 GB of RAM
produces exactly that fallback, and `Dump.Attributes.KernelGeneratedTriageDump: 1`
in `!analyze` output is the fingerprint confirming it. Either raise the pagefile
or set `DedicatedDumpFile` to a path on a volume with room; until then, say
"next crash gives a triage dump, not a full one" instead of implying a full dump
is armed.

## 7. Ruling out hardware, with measurements not adjectives

- **XMP/EXPO**: compare `Win32_PhysicalMemory.Speed` against
  `ConfiguredClockSpeed`. Equal to the JEDEC default (e.g. 4800 for a DDR5-6400
  kit) proves the memory is NOT overclocked — that removes instability as a
  candidate instead of leaving it as a maybe.
- **Intel 13th/14th-gen degradation**: read
  `HKLM\HARDWARE\DESCRIPTION\System\CentralProcessor\0\Update Revision` as
  REG_BINARY and convert little-endian to hex; `0x12B` or above means the
  mitigation microcode is installed.
- **`Get-StorageReliabilityCounter` returns nothing unless elevated** — that is
  a permission artefact, not a healthy disk.
- **No WHEA-Logger events, no thermal-throttle events, no TDR (4101/4104)** are
  worth stating as measured negatives; they are what makes a "driver defect"
  verdict credible.

## 8. Before blaming a vendor, audit your own footprint

You changed the machine earlier in the session. List it:

- Event-log entries naming your own tools (`powercfg`, your script hosts) — they
  timestamp what you did, to the second.
- Creation/mtime of anything you touched, and whether a `PendingFileRenameOperations`
  delete actually took effect on the next boot.
- Any driver whose service key you deleted while its image stayed resident.

Then state both candidates with their lags and mechanisms and say which one a
bitmap dump cannot separate. Attributing a fault to a vendor because it is the
convenient third party is the failure mode; the user will ask you to prove it.
