# Windows Runner and Bounded Git Ops

## PowerShell 5.1 `wsl` NativeCommandError

On `windows-latest` runners, PowerShell 5.1 has `$ErrorActionPreference = 'stop'` by
(`ErrorActionPreference = 'stop'` by default). A native command like `wsl -l -v` that
returns non-zero (no WSL distro on the runner) raises a terminating
`NativeCommandError` that `try/catch` **cannot** catch — the exception escapes the
catch block and kills the step.

Fix: temporarily lower `$ErrorActionPreference` and inspect `$LASTEXITCODE` instead:

```powershell
$prevEAP = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
$wslList = (wsl -l -v | Out-String).Trim()
$ErrorActionPreference = $prevEAP
if ($LASTEXITCODE -ne 0) { $wslList = 'WSL unavailable on this runner' }
elseif (-not $wslList) { $wslList = '(wsl returned no output)' }
Write-Host "`nWSL Status:"
Write-Host $wslList
```

Do not wrap native Windows commands in `try/catch` on PowerShell 5.1 runners — the
exception escapes the catch block and kills the step.

## Bounded git ops: `_run_capped()` — redirect to file, not pipe

`timeout 75 git pull ... 2>&1 | sed` does NOT bound the step: when `timeout` kills
`git`, its spawned `git-remote-https` keeps the pipe's write end open, and the shell
waits for EOF — the step hangs until `timeout-minutes` fires and the run reads
`cancelled`. Redirect to a file instead so `timeout` exits as soon as the git process
it started is dead:

```bash
_run_capped() {
    local _secs=$1; shift
    local _out
    _out=$(mktemp 2>/dev/null || echo "/tmp/run_capped_$$.log")
    timeout -k 10 "$_secs" "$@" >"$_out" 2>&1
    local _rc=$?
    _sanitize < "$_out" || true
    rm -f "$_out" 2>/dev/null || true
    return $_rc
}
_run_capped 120 git fetch origin main
```

Use this for every `git fetch`/`git pull`/`git push` inside a `run:` block that has a
step cap. Related: a shallow checkout makes `git pull --rebase` hang (`FATAL: deepen
fetch timed out after 90s — shallow repo cannot rebase`); use the repo's
`safe_push.sh` (bounded retries, autostash, no-merge-base recovery) instead of a
hand-rolled loop.

Also: a git merge that opens an editor blocks forever in CI. `git pull --no-rebase`
performs a merge, and a merge that needs a commit message can launch an editor and
wait on stdin — with no stdin it blocks until the step cap. `2>/dev/null` hides the
prompt and `|| true` swallows the exit status, leaving a silent 30-minute hang with
no output. Pass `GIT_MERGE_AUTOEDIT=no` and `--no-edit`, set
`GIT_TERMINAL_PROMPT=0`, bound each network op with `timeout`, and stop discarding
stderr.