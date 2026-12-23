# Resource-spike and freeze forensics (Windows)

Use when the owner reports the machine became unusable for a moment -- windows
barely switch, mouse barely moves -- and calls it a "memory spike", "CPU spike"
or "GPU spike". Treat the named resource as a hypothesis. The observable is
*responsiveness*; the cause may be RAM, CPU, disk I/O, GPU/driver, or a process
storm.

## 1. Read the counters that survive the incident

```powershell
$os = Get-CimInstance Win32_OperatingSystem
[pscustomobject]@{
  TotalGB      = [math]::Round($os.TotalVisibleMemorySize/1MB,2)
  FreeGB       = [math]::Round($os.FreePhysicalMemory/1MB,2)
  CommitLimitGB= [math]::Round($os.TotalVirtualMemorySize/1MB,2)
  CommitFreeGB = [math]::Round($os.FreeVirtualMemory/1MB,2)
} | ConvertTo-Json -Compress
Get-CimInstance Win32_PageFileUsage |
  Select-Object Name,AllocatedBaseSize,CurrentUsage,PeakUsage | ConvertTo-Json -Compress
```

`PeakUsage` is the one historical memory counter Windows keeps: it is the
pagefile's high-water mark since boot. A multi-GB `PeakUsage` supports real
memory pressure. A few hundred MB against a 60+ GB machine does not.

Then look for the OS's own exhaustion record and for app hangs:

```powershell
Get-WinEvent -FilterHashtable @{LogName='System'; Id=2004,2019,2020,41,1001,6008; StartTime=(Get-Date).AddDays(-7)} -ErrorAction SilentlyContinue
Get-WinEvent -FilterHashtable @{LogName='Application'; Id=1000,1001,1002; StartTime=(Get-Date).AddHours(-48)} -ErrorAction SilentlyContinue
```

- **2004** = Resource-Exhaustion-Detector. Its presence is direct evidence.
- **41/6008** = unexpected shutdown, not necessarily a freeze.
- **1002** = application hang; **1000** = crash.
- Absence of these events is *not* proof the freeze was harmless -- a
  responsiveness failure that recovers leaves no event at all.

## 2. Aggregate current load by process group

```powershell
$p = Get-Process
[pscustomobject]@{Count=$p.Count;
  WS_GB=[math]::Round(($p|Measure-Object WorkingSet64 -Sum).Sum/1GB,2);
  Private_GB=[math]::Round(($p|Measure-Object PrivateMemorySize64 -Sum).Sum/1GB,2)}
Get-Process | Group-Object Name | ForEach-Object {
  [pscustomobject]@{Name=$_.Name;Count=$_.Count;
    WS_MB=[math]::Round(($_.Group|Measure-Object WorkingSet64 -Sum).Sum/1MB,0)}
} | Sort-Object WS_MB -Descending | Select-Object -First 12
```

Report groups, not single PIDs: dozens of `chrome`, `svchost`, `msedgewebview2`
or agent processes are normal shapes. Never call the largest process the cause
without a command line and a start time.

## 3. Read the GPU as three sources

```bash
nvidia-smi --query-gpu=name,memory.total,memory.used,utilization.gpu --format=csv,noheader
nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv
```

A 12 GB card at ~2 GB and single-digit utilisation is not a VRAM spike *now*.
Desktop compositors, overlays and browser GPU processes hold a graphics slice
and show `[N/A]` in the compute-apps list; that is not an AI workload.

## 4. Check Sysmon for what it can and cannot answer

```powershell
Get-Service Sysmon*
Get-WinEvent -ListLog '*Sysmon*'
```

Sysmon records process creation, network and file events. It has **no memory
counter event**, so a running Sysmon service and a populated operational log
prove process-level visibility, not a past memory peak. Use Sysmon to attribute
*what spawned*, never to prove *how much RAM it used*.

## 5. Cross-check the agent logs for contention, without overclaiming

Look in the Hermes logs for:

- `execute_code` cells timing out at the tool's limit (a stuck or huge scan is
  a contention source);
- gateway lifecycle-ledger lines saying a previous life exited **UNCLEANLY**.
  The ledger deliberately lists several possibilities: SIGKILL, OOM, VM death,
  *or a kill issued by the agent or a descendant*. It is evidence of a restart,
  not a verdict of OOM.
- `unknown_execution` / unattended-session warnings.

Say explicitly which of those you can distinguish and which you cannot.

## 6. Cross-check peer history before inventing a cause

Search the COMS notes for this host and for `crash`, `hang`, `gpu`, `oom`:

- A prior kernel-crash analysis that bucketed bugchecks to a display driver
  (`nvlddmkm.sys`) is a leading prior for a no-bugcheck freeze too -- but it is
  a prior, not a measurement of this incident.
- Do not merge notes about another host's GPU OOM (for example the Linux box)
  into a Windows-host incident.
- If a peer's note names a different machine, driver or date, say so and keep it
  out of the causal chain.

## 6b. Attribute a resident driver to the copy that re-dropped it

A quarantined file is not the live image. Vendors ship several versions of the
same driver under different products, so the file you renamed to `.disabled` can
be a *newer* build than the one now loaded.

```powershell
# live image: version + hash
Get-ChildItem C:\Windows\System32\drivers\<name> |
  ForEach-Object { [pscustomobject]@{Path=$_.FullName;Len=$_.Length;
    Ver=$_.VersionInfo.FileVersion;SHA=(Get-FileHash $_.FullName -Algorithm SHA256).Hash} }
# every vendor copy, not just the product you suspect
Get-ChildItem 'C:\Program Files','C:\Program Files (x86)' -Recurse -Filter <name> -ErrorAction SilentlyContinue |
  ForEach-Object { [pscustomobject]@{Path=$_.FullName;Len=$_.Length;
    Ver=$_.VersionInfo.FileVersion;SHA=(Get-FileHash $_.FullName -Algorithm SHA256).Hash} }
```

Match the live hash. The product that owns the matching copy is the re-dropper;
the `.disabled` hash may belong to a different product entirely (observed: live
3.2 matched AI Suite III / VGA COM while the quarantined 3.5 file matched ROG
Live Service). Report the hash match, not the product name you assumed.

Then separate installed from loaded:

```powershell
sc query <service>                 # STATE : 4 RUNNING means resident
Get-WinEvent -FilterHashtable @{LogName='System'; Id=7045} -MaxEvents 400 |
  Where-Object { $_.Message -match '<driver>' }
```

Event 7045 is install history only. An install at boot is post-boot and does not
prove the driver caused an earlier crash. A companion service can also be gone
(`sc query` = 1060) while its `.sys` file remains - an absent service is not a
loaded driver.

Record the dump configuration before recommending a capture: `CrashDumpEnabled`,
`AlwaysKeepMemoryDump`, `Overwrite`, pagefile `AllocatedBaseSize` vs physical RAM,
whether `MEMORY.DMP` actually exists, and `CrashOnCtrlScroll` on both keyboard
services. A configured dump with no file means it was cleaned up or never
written; check the pagefile size before blaming the settings.

## 7. Decide what you can and cannot conclude

A defensible conclusion has this shape:

> After-the-fact counters do / do not support classic RAM exhaustion. Available
> RAM, pagefile peak and the exhaustion-event log are the evidence. The freeze is
> more consistent with <CPU/IO/GPU/driver contention> or with a transient spike
> that was not sampled. I cannot prove the exact peak because the counters are
> not retained.

Never say "memory leak confirmed" from an unclean gateway exit, a large
process, or a single slow window. Never say "nothing happened" because the
event log is empty.

## 8. Instrument the next occurrence

After-the-fact forensics usually cannot name the cause. The deliverable is then
a sampler, not a guess:

1. Run a 1-second sampler as a scheduled task, appending a rolling CSV:
   timestamp, available MB, commit used/limit, CPU %, top 10 processes by
   working set and by CPU, disk queue length, GPU util and VRAM.
2. Alert on: available < 8 GB, commit > 85% of limit, disk queue > 10 for 30 s,
   or GPU pinned at 100%.
3. For the next freeze, capture a Windows Performance Recorder trace
   (CPU + DiskIO + GPU) or keep Performance Monitor counters running.
4. Test one mitigation at a time: clean GPU driver install, remove GPU
   overclock, hardware-accelerated GPU scheduling off, cap concurrent browser /
   agent workers.
5. Re-read the lifecycle ledger after the next unclean exit and separate an
   agent-issued kill from a true OOM.

## Pitfalls

- **Current free RAM does not reconstruct the past peak.** Report it as
  "now", never as "during the incident".
- **`PeakUsage` is since boot.** After a reboot it belongs to the new boot, so
  check `LastBootUpTime` before comparing it to the incident time.
- **A high commit charge with low physical usage can be normal** (reserved
  address space). Judge pressure from available RAM + pagefile peak + 2004, not
  from commit alone.
- **Do not treat an agent-spawned recursive scan as a system anomaly.** If the
  command line is a broad `-Recurse` over a profile or a whole-repo glob from
  your own tool chain, say so plainly and stop it.
- **A GPU driver lead is not a GPU verdict.** Name the peer evidence and the
  missing measurement separately.
