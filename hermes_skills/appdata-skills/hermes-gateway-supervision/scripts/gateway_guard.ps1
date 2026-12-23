<#
  gateway_guard.ps1 - keep the Hermes gateway alive and clear leases a dead process left behind.

  Run from a Scheduled Task every ~3 minutes (see SKILL.md for the registration command).
  Behaviour per run:
    1. read state\gateway.heartbeat + state\gateway.lifecycle.json
    2. gateway is "down" when the heartbeat pid is gone, or the heartbeat is older than -MaxAgeSeconds
    3. when down, run `hermes gateway ensure` (idempotent; does not install or replace a service)
    4. sweep session_turn_leases rows whose holder pid no longer exists
    5. append one line per run to logs\gateway_guard.log

  Safe by construction: with a fresh heartbeat it starts nothing; -DryRun reports and changes nothing.
#>
[CmdletBinding()]
param(
  [int]$MaxAgeSeconds = 180,
  [switch]$DryRun,
  [string]$HermesHome = "$env:LOCALAPPDATA\hermes",
  [string]$PythonExe = ""
)

$ErrorActionPreference = 'Stop'
$log    = Join-Path $HermesHome 'logs\gateway_guard.log'
$hbPath = Join-Path $HermesHome 'state\gateway.heartbeat'
$dbPath = Join-Path $HermesHome 'state.db'
if (-not $PythonExe) { $PythonExe = (Get-Command python.exe -ErrorAction SilentlyContinue).Source }

function Write-GuardLog([string]$line) {
  $stamp = (Get-Date).ToString('yyyy-MM-dd HH:mm:ss')
  $text  = "$stamp $line"
  if (-not $DryRun) { Add-Content -LiteralPath $log -Value $text -Encoding utf8 }
  Write-Output $text
}

function Test-Pid([int]$procId) {
  if ($procId -le 0) { return $false }
  return [bool](Get-Process -Id $procId -ErrorAction SilentlyContinue)
}

$alive = $false
$reason = 'no heartbeat file'
if (Test-Path -LiteralPath $hbPath) {
  try {
    $hb = Get-Content -LiteralPath $hbPath -Raw | ConvertFrom-Json
    $hbPid = [int]$hb.pid
    $updated = [datetime]::Parse($hb.updated_at).ToUniversalTime()
    $age = ([datetime]::UtcNow - $updated).TotalSeconds
    if (Test-Pid $hbPid) {
      if ($age -le $MaxAgeSeconds) { $alive = $true; $reason = "pid $hbPid beat $([int]$age)s ago" }
      else { $reason = "pid $hbPid alive but heartbeat stale ($([int]$age)s)" }
    } else { $reason = "heartbeat pid $hbPid is not running" }
  } catch { $reason = "heartbeat unreadable: $($_.Exception.Message)" }
}

Write-GuardLog ("check: alive={0} ({1})" -f $alive, $reason)

if (-not $alive) {
  if ($DryRun) {
    Write-GuardLog 'DRYRUN would run: hermes gateway ensure'
  } else {
    try {
      $out = & hermes gateway ensure 2>&1 | Out-String
      $flat = ($out -replace '\s+', ' ').Trim()
      Write-GuardLog ("ensure: exit={0} out={1}" -f $LASTEXITCODE, $flat.Substring(0, [Math]::Min(300, $flat.Length)))
    } catch {
      Write-GuardLog ("ensure FAILED: {0}" -f $_.Exception.Message)
    }
  }
}

# Sweep turn leases whose holder pid is gone (dead gateway leaves these behind and stalls chats).
if ((Test-Path -LiteralPath $dbPath) -and (Test-Path -LiteralPath $PythonExe)) {
  $sweep = @'
import os, re, sqlite3, subprocess, sys
db = sys.argv[1]
apply = sys.argv[2] == "apply"
con = sqlite3.connect(db, timeout=20)
con.execute("PRAGMA busy_timeout=20000")
rows = con.execute("SELECT conversation_id, holder FROM session_turn_leases").fetchall()
dead = []
for cid, holder in rows:
    m = re.search(r"pid=(\d+)", holder or "")
    if not m:
        continue
    out = subprocess.run(["tasklist", "/FI", "PID eq " + m.group(1)], capture_output=True, text=True)
    if "No tasks are running" in (out.stdout or ""):
        dead.append((cid, holder))
if apply and dead:
    con.executemany("DELETE FROM session_turn_leases WHERE conversation_id=? AND holder=?", dead)
    con.commit()
con.close()
print("dead_leases=%d applied=%s" % (len(dead), apply))
'@
  $tmp = Join-Path $env:TEMP 'gateway_guard_sweep.py'
  Set-Content -LiteralPath $tmp -Value $sweep -Encoding utf8
  $env:PYTHONPATH = ''
  $env:PYTHONHOME = ''
  $mode = if ($DryRun) { 'report' } else { 'apply' }
  try {
    $res = & $PythonExe $tmp $dbPath $mode 2>&1 | Out-String
    Write-GuardLog ("leases: {0}" -f ($res -replace '\s+', ' ').Trim())
  } catch {
    Write-GuardLog ("leases sweep FAILED: {0}" -f $_.Exception.Message)
  }
  Remove-Item -LiteralPath $tmp -ErrorAction SilentlyContinue
}

exit 0
