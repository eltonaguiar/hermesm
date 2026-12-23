# Disabling Game Bar / GameDVR (gamebar.exe)

Use when the user says "disable gamebar.exe" / "disable Game Bar", or when a
freeze/crash investigation flags GameBar.exe as a crashed component (it is a
flaky overlay; its crashes are secondary evidence, not a root cause).

The user-visible toggle (Settings > Gaming > Game Bar) is a thin wrapper over
HKCU registry DWORDs, so set them directly and verify:

```powershell
$gb  = 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\GameBar'
$gdvr= 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\GameDVR'
$gcs = 'HKCU:\System\GameConfigStore'
foreach ($k in $gb,$gdvr,$gcs) { if (-not (Test-Path $k)) { New-Item -Path $k -Force | Out-Null } }
Set-ItemProperty $gb   UseNexusForGameBarEnabled 0 -Type DWord   # overlay / Win+G
Set-ItemProperty $gb   AutoStartMode 0 -Type DWord
Set-ItemProperty $gdvr AppCaptureEnabled 0 -Type DWord           # background recording
Set-ItemProperty $gdvr HistoricalCaptureEnabled 0 -Type DWord
Set-ItemProperty $gcs  GameDVR_Enabled 0 -Type DWord
```

Kill any running overlay processes (not `XboxService` — that is the console
service; leave it and the `Microsoft.XboxApp` / `Microsoft.XboxGamingOverlay`
Appx packages installed so the change is reversible):

```powershell
Get-Process | ? { $_.ProcessName -match '^(GameBar|GameBarPresenceWriter|GameDVR|XboxGamingOverlay|XboxApp)$' } | Stop-Process -Force
```

Verify by re-reading all four values equal 0 and confirming no overlay process
is running, then report the reversal path (reinstall/re-enable from Settings or
set the values back to 1).
