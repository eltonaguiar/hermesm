# VSS snapshot repair (backup tools failing to create a shadow copy)

Use when a backup product (Macrium Reflect and friends) aborts with
`Failed to create volume snapshot`, `0x80042316`, `0x80042301`, or a sharing
violation on the product's own log file. The stated error is almost never the
cause: a sharing violation on `vss.log` reads like an antivirus lock, while the
real state is a wedged VSS session left by an earlier aborted run.

## 1. Read the product's own log before touching anything

The vendor log names the failing COM call. Macrium writes
`C:\ProgramData\Macrium\Reflect\Temp\vss.log`; read its tail, not just the UI's
first error line.

What the tail tells you:

- `StartSnapshotSet ... HRESULT = 0x80042316` (`VSS_E_SNAPSHOT_SET_IN_PROGRESS`)
  = a previous snapshot set was never closed. This is the wedge.
- `BackupComplete ... HRESULT = 0x80042301` (`VSS_E_BAD_STATE`) = the same
  wedge seen from the other end of the protocol.
- `CEventSystem cannot be started` / `IMultiInterfaceEventControl::GetSubscriptions
  hr = 0x80010108` (RPC unavailable) = COM+ is not serving the writers, which is
  why the set never closed cleanly.

A reboot does NOT clear this: the state lives in the VSS and COM+ services, not
in process memory, so the wedge survives a restart and the next attempt fails
identically.

## 2. Rule out a real lock (cheap, decisive)

Do not trust `attrib` or the log's mtime to prove a lock. Ask for an exclusive
open, which is what a backup would need:

```powershell
try {
  $fs = [System.IO.File]::Open('<path>','Open','ReadWrite','None')
  $fs.Close(); 'EXCLUSIVE OPEN OK -> nothing holds it'
} catch { 'LOCKED: ' + $_.Exception.Message }
```

OK here means the sharing violation was a symptom of the wedged session, not a
live handle — so an AV exclusion would be treating the wrong thing.

## 3. Survey state

```powershell
vssadmin list writers          # look for State: [5] Waiting / [8] Failed
vssadmin list shadows          # leftover sets
vssadmin list shadowstorage
Get-Service VSS,swprv,EventSystem,COMSysApp
```

Writers stuck in `[5] Waiting for completion` with `No error` are a symptom of
the wedge, not the cause; do not chase each one.

## 4. Repair (non-destructive)

```powershell
Stop-Process -Name ReflectUI,ReflectMonitor -Force -ErrorAction SilentlyContinue
foreach($s in 'MacriumService','VSS','swprv'){ Stop-Service -Name $s -Force -ErrorAction SilentlyContinue }
```

Re-register the VSS COM stack (the documented fix for the `0x8004230x` family):

```powershell
$sys = "$env:WINDIR\System32"
foreach($d in 'ole32.dll','oleaut32.dll','es.dll','stdprov.dll','vss_ps.dll','vssui.dll','msxml3.dll'){
  $p = Join-Path $sys $d; if(Test-Path $p){ regsvr32 /s $p }
}
& "$sys\vssvc.exe" /register
regsvr32 /s /i "$sys\swprv.dll"
```

Then restart:

```powershell
Start-Service VSS; Start-Service swprv; Start-Service MacriumService
```

## 5. Prove it with a real snapshot, then clean up

```powershell
$r = Invoke-CimMethod -ClassName Win32_ShadowCopy -MethodName Create `
     -Arguments @{Volume='C:\'; Context='ClientAccessible'}
"ReturnValue=$($r.ReturnValue) ShadowID=$($r.ShadowID)"    # ReturnValue=0 is success
```

Delete the test shadow afterwards (`vssadmin delete shadows /for=C: /oldest
/quiet`). `Delete()` is not a method on a CIM instance from
`Get-CimInstance`; use `vssadmin`, or `Invoke-CimMethod ... -MethodName Delete`.

## Pitfalls

- **A reboot is not a repair for this class.** Say so instead of retrying.
- **`vssadmin create shadow` does not exist** on Windows 11 (only delete/list/
  resize). Use the WMI `Win32_ShadowCopy.Create` method to test.
- **`diskshadow` may be absent** from `System32` on some installs; do not build a
  plan that depends on it. `Win32_ShadowCopy.Create` is always available.
- **Multiple registered AV products are a suspect, not a verdict.** Check
  `root/SecurityCenter2 AntiVirusProduct` and `Get-MpPreference.ExclusionPath`,
  and only propose a narrow exclusion if the repair fails again with a genuine
  sharing violation. Do not add an AV exclusion unilaterally — it is a security
  setting the user should choose.
- **Do not report "fixed" from the repair commands exiting 0.** The evidence is
the successful shadow copy creation (ReturnValue=0) plus zero leftover shadows.
