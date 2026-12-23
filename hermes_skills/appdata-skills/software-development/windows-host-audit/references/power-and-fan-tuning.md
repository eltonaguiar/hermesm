# Power plan, CPU clocks and fan behaviour

## Why this matters

A 14900K-class CPU pinned at high clocks with almost no workload produces loud
fans and a warm chassis that look like a runaway process. Measure load first; if
load is low and clocks are pegged, it is the power plan.

## Reading the real clock

```powershell
$s = Get-Counter '\Processor Information(_Total)\% Processor Performance' -SampleInterval 2 -MaxSamples 6
$s.CounterSamples | ForEach-Object { [math]::Round(3200 * $_.CookedValue / 100, 0) }   # approx MHz
```

Multiply by the nominal base clock for the part, not the boost clock.

## The traps

1. **Alias names silently no-op.** `powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMIN1 5`
   accepts the command and changes nothing for hidden settings. Use the setting
   GUIDs.
2. **There are three throttle settings.** Setting only `PROCTHROTTLEMIN` leaves
   `PROCTHROTTLEMIN1` and `PROCTHROTTLEMIN2` at 100%, so the clock never drops.
3. **Parsing `/query` grabs the wrong hex.** The setting GUID appears before the
   value; match the line `Current AC Power Setting Index` and parse the hex that
   follows it, not the first `0x...` in the block.
4. **Boost mode and cooling policy compound it.** `PERFBOOSTMODE=2` (Aggressive)
   plus `SYSCOOLPOL=1` (Active = fans ramp before throttling) on top of a 100%
   minimum is what makes an idle machine sound loaded.

## GUIDs (SUB_PROCESSOR unless noted)

| Setting | GUID |
|---|---|
| PROCTHROTTLEMIN | `893dee8e-2bef-41e0-89c6-b55d0929964c` |
| PROCTHROTTLEMIN1 | `893dee8e-2bef-41e0-89c6-b55d0929964d` |
| PROCTHROTTLEMIN2 | `893dee8e-2bef-41e0-89c6-b55d0929964e` |
| PERFBOOSTMODE | `be337238-0d82-4146-a960-4f3749d470c7` (1 = Enabled, 2 = Aggressive) |
| SYSCOOLPOL | `94d3a615-a899-4ac5-ae2b-e4d8f634367f` (0 = Passive, 1 = Active) |
| CPMINCORES (core parking) | `0cc5b647-c1df-4637-891a-dec35c318583` |
| Balanced scheme | `381b4222-f694-41f0-9685-ff5bb260df2e` |
| High performance | `8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c` |

## Working sequence

```powershell
# 1. neutralise the custom plan so it cannot re-pin clocks if reselected
powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR 893dee8e-2bef-41e0-89c6-b55d0929964c 5
powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR 893dee8e-2bef-41e0-89c6-b55d0929964d 5
powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR 893dee8e-2bef-41e0-89c6-b55d0929964e 5
powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR be337238-0d82-4146-a960-4f3749d470c7 1
powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR 94d3a615-a899-4ac5-ae2b-e4d8f634367f 0
powercfg /setactive SCHEME_CURRENT

# 2. switch the ACTIVE scheme to Balanced - this is what actually drops idle clocks
powercfg /setactive 381b4222-f694-41f0-9685-ff5bb260df2e
```

Measure before and after. A drop of >1 GHz at unchanged load is the proof; a
change in clocks *with no change in workload* is what distinguishes a plan
problem from a workload problem.

## Vendor fan services: do not disable them

`AsusFanControlService` ("ASUS Motherboard Fan Control Service") is what writes
fan duty to the motherboard Super-I/O / EC, with `asComSvc`/`atkexComSvc` as the
EC broker and `ArmouryCrateService` as the broker that re-applies the saved
profile at boot.

Removing them does not quiet the machine — the fans fall back to the BIOS
default curve, which is normally **more** aggressive. Quieter means setting the
Silent profile or a custom low-RPM curve in the vendor app or in BIOS.

Safe to demote to Manual (cosmetic only, no fan role): vendor content/wallpaper
downloaders, AC/battery notification helpers, and the embedded-browser UI
renderer (e.g. `asus_framework` plus its Chromium children).

## Memory attribution caveat

Vendor UI trees are typically service-respawned: killing the renderer returns
~500 MB within 20 s because the LocalSystem broker relaunches it. Disabling the
logon scheduled task stops it at *boot* but not during the session. Only
stopping the broker service (or uninstalling) reclaims it permanently — and that
service is usually the fan-profile broker, so get explicit approval.
