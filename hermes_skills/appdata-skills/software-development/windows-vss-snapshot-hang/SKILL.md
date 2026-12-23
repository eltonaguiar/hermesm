---
name: windows-vss-snapshot-hang
version: 1.0.0
author: hermes
license: MIT
description: Use when a Windows backup hangs at snapshot creation (VSS).
metadata:
  hermes:
    tags: [windows, vss, backup, macrium, troubleshooting]
    related_skills: []
---

# Windows VSS snapshot hang (Macrium, any VSS backup)

## When to Use
Load this when a Windows backup (Macrium Reflect or any VSS-based tool) appears stuck on snapshot creation, when `vssadmin list writers` hangs, or when you see VSS errors `0x80042316`, `0x80042301` or `0x80010108`.

## Recognize it
Symptoms, all together:
- Backup UI sits on `Creating the shadow (DoSnapshotSet)` for many minutes.
- The output image file stays at 0 bytes while the engine burns CPU and RAM grows.
- `vssadmin list writers` **times out** (it normally returns in seconds).
- `vss.log` stops advancing right after `Creating the shadow (DoSnapshotSet) ...` with no ERROR lines.
- Errors seen historically: `0x80042316` VSS_E_SNAPSHOT_SET_IN_PROGRESS, `0x80042301` VSS_E_BAD_STATE, `0x80010108` RPC unavailable on COM+ writer interface.

Distinguish from a file lock: test an exclusive open of the log (e.g. `[System.IO.File]::Open(path,'Open','ReadWrite','None')`). If it succeeds, nothing holds the file and the problem is VSS state, not a lock.

## Diagnose in this order
1. Read the tail of `C:\ProgramData\Macrium\Reflect\Temp\vss.log` (or the product's VSS log). The failing COM call is named there.
2. `vssadmin list writers` with a short timeout. Note every writer not in `[1] Stable`.
3. Check the engine's I/O counters, not just CPU: high CPU with ~no read/write bytes means spinning, not backing up. A real backup reads hundreds of MB and writes growing output.

## Fix
Escalating, cheapest first:
1. Stop the backup UI/monitor and the backup service, then `VSS` and `swprv`. Restart them.
2. Re-register the VSS COM stack (`regsvr32 /s` on `ole32`, `oleaut32`, `es.dll`, `vss_ps.dll`, `msxml3`; `vssvc /register`; `swprv.dll /i`), then restart services.
3. If writers are still stuck, restart the services that OWN them: `Winmgmt` (WMI Writer), `WSearch` (MSSearch Service Writer), `EventSystem` (COM+). Writers only clear when their service restarts.
4. Verify with a real snapshot, not a service-status check: `Invoke-CimMethod -ClassName Win32_ShadowCopy -MethodName Create -Arguments @{Volume='C:\'; Context='ClientAccessible'}` must return ReturnValue=0 quickly. Delete the test shadow afterwards (`vssadmin delete shadows /for=C: /all /quiet`).
5. If the backup still hangs at DoSnapshotSet after all writers are stable when idle, stop using VSS writers for that job: switch the job's snapshot provider to the product's own driver (Macrium: Advanced / snapshot provider in the definition, or Reflect UI), or tick "Exclude all VSS writers" in the VSS Settings dialog. This is the durable fix - in practice the only one that worked when the writers subsystem was broken system-wide.
6. Confirm the non-writer path is actually in use: the VSS log's shadow line then carries `Attributes: Auto_Release No_Writers ...`, and the job starts copying (flat RAM, read/write counters climbing) instead of hanging in DoSnapshotSet.

## Macrium VSS setting names (verified on disk)
The Reflect UI's VSS Settings checkboxes are NOT in the backup definition XML. They live in the registry under `HKLM\SOFTWARE\Macrium\reflect\VSS`:
- `VSSFallBack` (DWORD) = "Automatically retry without VSS writers on failure". Default 1. It CANNOT rescue a hang: a hang raises no failure to retry on.
- `VSSLogging` (DWORD) = "Create additional VSS logs for debugging". Default 0.
- "Exclude all VSS writers" has no value set by default; enabling it in the UI is what makes a hung job run.
Per-job log attach is a definition XML tag: `<attach_vss_log>N</attach_vss_log>` (Y/N).
Do not confuse `<vss_exclusions>` in `definitions.xml` with writer exclusion - that block is file-type exclusions (paging files, recycle bin, temp, Windows Update, Downloads).
Renaming `C:\ProgramData\Macrium\Reflect\Temp\vss.log` while no job runs is safe and gives a clean log; it is never a fix by itself.

## Tell a real backup from a spin, by counters
Sample the engine's I/O counters, not just CPU: `Get-CimInstance Win32_Process -Filter "ProcessId=<pid>"` gives ReadTransferCount/WriteTransferCount.
- Spinning: tens of MB read, near-zero write, RAM climbing GB-scale, output file stuck at 0 bytes.
- Working: hundreds of MB/s read, write count rising, RAM flat, output file growing.
A differential scan legitimately reads the whole volume before the first byte is written, so judge by read rate and flat RAM, not by output size alone.

## Corruption behind repeat VSS writer failures
When writers keep breaking after re-registration, check the component store: `dism /Online /Cleanup-Image /CheckHealth`. "The component store is repairable" means damaged servicing files, which explain broken COM+ registrations. Repair with `/RestoreHealth` then `sfc /scannow` - but only when no backup is in flight, since it rewrites system files and hammers the disk.

## Rules
- A successful test snapshot proves only the idle path. Re-check I/O counters once the real backup starts; a writer can hang again the moment writers are frozen.
- Empty-string cells / empty pastes are ignored by some writers; to clear a range, write explicit placeholder text, not blanks.
- `Win32_ShadowCopy.Create` returns `ReturnValue=5` in <1 s for a `Context` string it does not accept (measured: `Backup` and `ClientAccessibleWriters` both returned 5). Use `ClientAccessible` for the non-writer probe; it returned 0 in ~20 s while the writer path failed. A fast ReturnValue=5 on a writer context plus a working ClientAccessible snapshot is itself good evidence the writers subsystem is broken system-wide.
- `vssadmin create shadow` does not exist on modern Windows; use the WMI `Win32_ShadowCopy.Create` method with `Volume` ending in a backslash (`'C:\\'`).
- `Invoke-CimMethod -InputObject $shadow -MethodName Delete` is not available on Win32_ShadowCopy instances; use `vssadmin delete shadows`.
- `diskshadow.exe` may be absent from PATH and even from System32 on some installs; do not rely on it.
- Don't kill a hung backup without saying so first: it can be holding GBs of RAM. Ask, or report and let the user stop it.
- Report progress while doing this: it is a long multi-command investigation and the user expects acknowledgement between steps.
- Check the AV stack before blaming VSS for a sharing violation: `Get-CimInstance -Namespace root/SecurityCenter2 -ClassName AntiVirusProduct`. Multiple registered products (e.g. Kaspersky + Malwarebytes + Defender real-time) with the backup product's folder not excluded is a separate, real cause. Propose a narrow exclusion; do not add one unilaterally.
