<#
  Hermes weekly maintenance — tiers by session source, reversible by default.

  Why tiers: on this host 86 % of sessions and 59 % of messages were machine sessions
  (cron every 10-15 min, subagent children, kanban cards), while only 29 sessions were
  older than 7 days. One flat ">7d" rule archives almost nothing useful.

  - machine sources (cron/subagent) older than -MachineArchiveDays  -> archive (soft-hide)
  - kanban cards older than MachineArchiveDays+1                    -> archive
  - everything else older than -ArchiveDays                         -> archive
  - -PurgeDays > 0 additionally deletes archived machine sessions (default 0 = never delete)
  - `sessions optimize` never uses --force; with -StopGateway it stops the gateway, optimizes,
    and restarts it in a finally block so the gateway always comes back.

  Archive is non-destructive: rows stay in state.db, so "archived" only removes a session
  from the open list. Nothing here deletes anything unless -PurgeDays is set.
#>
param(
  [int]$ArchiveDays        = 7,
  [int]$MachineArchiveDays = 2,
  [int]$PurgeDays          = 0,
  [switch]$StopGateway,
  [switch]$SkipOptimize,
  [switch]$DryRun
)

$ErrorActionPreference = 'Continue'
$ProgressPreference    = 'SilentlyContinue'
$HomeDir = if ($env:HERMES_HOME) { $env:HERMES_HOME } else { Join-Path $env:LOCALAPPDATA 'hermes' }
$LogDir  = Join-Path $HomeDir 'maintenance'
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$Log  = Join-Path $LogDir 'maintenance.log'
$Snap = Join-Path $LogDir 'health_snapshot.py'

function Say([string]$m) {
  $line = "[{0}] {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $m
  Write-Host $line
  Add-Content -Path $Log -Value $line
}

$hermesCmd = Get-Command hermes -ErrorAction SilentlyContinue
if (-not $hermesCmd) { Say 'FATAL: hermes CLI not found on PATH'; exit 1 }
$hermes = $hermesCmd.Source

function Run([string[]]$argv, [string]$label, [int]$tail = 6) {
  Say "== $label :: hermes $($argv -join ' ')"
  $out  = & $hermes @argv 2>&1 | Out-String
  $code = $LASTEXITCODE
  foreach ($l in ($out -split "`r?`n" | Where-Object { $_ -ne '' } | Select-Object -Last $tail)) { Say "   $l" }
  Say "   exit=$code"
  return $code
}

$dry = @(); if ($DryRun) { $dry = @('--dry-run') }

Say '################ hermes maintenance start'
Say "cfg: machine>${MachineArchiveDays}d all>${ArchiveDays}d purge=$PurgeDays stopGateway=$StopGateway dryRun=$DryRun"

Run @('sessions','stats') 'stats (before)' 8 | Out-Null

# --- 1. archive machine noise -------------------------------------------------
foreach ($src in @('cron','subagent')) {
  Run (@('sessions','archive','--source',$src,'--older-than',"${MachineArchiveDays}d",'--include-open','--yes') + $dry) `
      "archive source=$src older than ${MachineArchiveDays}d" 3 | Out-Null
}
$kanbanDays = $MachineArchiveDays + 1
Run (@('sessions','archive','--source','kanban','--older-than',"${kanbanDays}d",'--include-open','--yes') + $dry) `
    "archive source=kanban older than ${kanbanDays}d" 3 | Out-Null

# --- 2. archive everything else past the human retention window ----------------
Run (@('sessions','archive','--older-than',"${ArchiveDays}d",'--yes') + $dry) `
    "archive remaining older than ${ArchiveDays}d" 3 | Out-Null

# --- 3. optional hard delete (opt-in only) ------------------------------------
if ($PurgeDays -gt 0) {
  # Export first: a prune must never delete rows that are not on disk, and the
  # exporter verifies every session's line count against the store.
  $Exporter = Join-Path $PSScriptRoot 'export_archived_sessions.py'
  $py = Get-Command python -ErrorAction SilentlyContinue
  if (-not $py -or -not (Test-Path $Exporter)) {
    Say 'ABORT: exporter or python missing — no prune without a verified export'
    $PurgeDays = 0
  } else {
    Say "== exporting archived machine sessions older than ${PurgeDays}d before prune"
    & $py.Source $Exporter --days $PurgeDays 2>&1 | ForEach-Object { Say "   $_" }
    if ($LASTEXITCODE -ne 0) {
      Say 'ABORT: export verification failed — prune skipped'
      $PurgeDays = 0
    }
  }
}
if ($PurgeDays -gt 0) {
  foreach ($src in @('cron','subagent','kanban')) {
    Run (@('sessions','prune','--source',$src,'--older-than',"${PurgeDays}d",'--include-archived','--yes') + $dry) `
        "prune archived source=$src older than ${PurgeDays}d" 3 | Out-Null
  }
} else {
  Say '== purge skipped (PurgeDays=0; nothing is deleted)'
}

# --- 4. optimize: needs an idle store; never --force --------------------------
if (-not $SkipOptimize -and -not $DryRun) {
  $started = $false
  $guard   = 'Hermes_Gateway_Guard'
  $guardWasDisabled = $false
  try {
    if ($StopGateway) {
      # The guard task resurrects the gateway within seconds and immediately re-claims
      # state.db, so `optimize` can never win the race unless the guard is paused first.
      Say "== pausing scheduled task $guard"
      & schtasks /change /tn $guard /disable 2>&1 | Out-Null
      if ($LASTEXITCODE -eq 0) { $guardWasDisabled = $true; Say '   guard paused' }
      else { Say '   guard not paused (task missing or no permission)' }
      Say '== stopping gateway (--yes: interrupts live cron sessions)'
      Run @('gateway','stop','--yes') 'gateway stop --yes' 3 | Out-Null
      Start-Sleep -Seconds 8
      $started = $true
    }
    # Retry: a stopping gateway can hold the DB for a few seconds after stop returns.
    $code = 1
    for ($i = 1; $i -le 4; $i++) {
      $code = Run @('sessions','optimize') "optimize attempt $i/4 (VACUUM + FTS merge)" 3
      if ($code -eq 0) { break }
      Start-Sleep -Seconds 10
    }
    if ($code -ne 0) {
      Say '   optimize skipped: store still held by a live writer (Desktop app or cron).'
      Say '   quit the Hermes Desktop app, then: hermes gateway stop --yes && hermes sessions optimize'
    }
  } finally {
    if ($guardWasDisabled) {
      Say "== re-enabling scheduled task $guard"
      & schtasks /change /tn $guard /enable 2>&1 | Out-Null
    }
    if ($started) {
      Say '== restarting gateway'
      Run @('gateway','start') 'gateway start' 3 | Out-Null
      Start-Sleep -Seconds 5
      Run @('gateway','status') 'gateway status' 4 | Out-Null
    }
  }
} else {
  Say '== optimize skipped by flag'
}

Run @('sessions','stats') 'stats (after)' 8 | Out-Null

# --- 5. fast health snapshot ---------------------------------------------------
if (Test-Path $Snap) {
  $py = Get-Command python -ErrorAction SilentlyContinue
  if ($py) {
    Say '== health snapshot'
    $snapOut = & $py.Source $Snap --scratch-seconds 10 2>&1 | Out-String
    foreach ($l in ($snapOut -split "`r?`n" | Where-Object { $_ -ne '' } | Select-Object -First 20)) { Say "   $l" }
  } else { Say '== health snapshot skipped: python not found' }
}

Say '################ hermes maintenance done'
exit 0
