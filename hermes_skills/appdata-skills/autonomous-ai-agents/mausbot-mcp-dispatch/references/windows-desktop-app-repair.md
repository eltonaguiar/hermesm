# Repairing the Windows desktop app (the layer under the MCP link)

Use when the app "won't launch", opens a window that does nothing, or a phone/remote client says it cannot reach the
machine while plain `curl` from your shell works. Diagnose bottom-up: install tree → local server → remote target →
client path. Each layer has one distinctive log line; match the line before changing anything.

## Where the evidence lives

- `%APPDATA%\openmausbot\logs\server.log` — the app server: start-up, port, `bot box: …`, `ssh tunnel …: closed (<reason>)`
- `%APPDATA%\openmausbot\logs\updater.log` — update checks, download completion, and the exact installer command line
- `%APPDATA%\openmausbot\environments.json` — remote targets: `ssh.target`, `remotePort`, `localPort`, `origin`
- `%APPDATA%\openmausbot\own-home.json`, `two-places-read.json` — which machine the app considers its home and which bots
  it actually read from it (a successful read means the tunnel and the remote both worked at that moment)
- `%LOCALAPPDATA%\openmausbot-updater\pending\` — the staged installer plus `update-info.json` (carries `sha512`)

## 1. A half-applied auto-update leaves the app unable to start its backend

Symptom: the window opens, nothing works, and `server.log` shows
`Error [ERR_MODULE_NOT_FOUND]: Cannot find module …\resources\server\index.js`, with the child exiting `code=1` on every
port it tries. The install directory's files still carry the OLD timestamp, i.e. the update removed part of the tree and
never wrote the new one.

Why it also stays closed afterwards: electron-updater installs staged updates **on quit** with
`isSilent: true, isForceRunAfter: false` — it installs and deliberately does **not** relaunch. A user who quits the app
is left with nothing running and no error dialog.

Repair, in order:
1. Confirm nothing of the app is running (`tasklist /FI "IMAGENAME eq <App>.exe"`).
2. Verify the staged installer before running it: compare the file's sha512 (base64) with `sha512` in
   `pending/update-info.json`. A mismatch means the differential download is corrupt — do not run it.
3. Run the installer silently with the app closed: `<setup>.exe /S --updated`. It takes ~90 s; poll for the install tree
   to reappear rather than trusting the exit code alone.
4. Assert the tree is back (`resources/server/index.js` present, ~150+ entries), then launch and poll `/api/health` for
   `{"app":…,"version":…}`.

## 2. The desktop build cannot be a cloud "home"

Setting `OMB_CLOUD_ROLE=home` (or `team`) on the desktop app produces
`Cloud home configuration is invalid: the desktop app cannot run as a Cloud home machine` and a crash loop across its
internal ports before it falls back to a plain desktop launch (`bot box: off (not-cloud)`). That flag is for the
server/image build, not for fixing an MCP "isn't open". Do not use it as a workaround; note `bot box: off (not-cloud)`
as the expected steady state of a desktop install that has no cloud role.

## 3. A remote target must be resolvable BEFORE ssh runs

The app resolves `ssh.target` itself. A `~/.ssh/config` alias is invisible to it, so the tunnel dies with
`ssh tunnel <id>: closed (resolve)` even though `ssh <alias>` works from your shell.

- Point `ssh.target` at the address (`192.168.x.y`), not the alias.
- Then expect `closed (auth)` if that address has no ssh-config entry: the alias block that used to supply `User` and
  `IdentityFile` no longer matches. Add a `Host <address>` block with the same `User` / `IdentityFile` /
  `IdentitiesOnly yes`, and prove it with `ssh -o BatchMode=yes <address> echo AUTH_OK` before restarting the app.
- The tunnel is `<localPort>` → `<remotePort>` on the target, and `origin` is `http://127.0.0.1:<localPort>`. Holding that
  local port yourself (`ssh -N -L 127.0.0.1:<localPort>:127.0.0.1:<remotePort> <address>`) is a valid way to prove the remote
  is healthy while the app's own tunnel is still broken — but release it before restarting the app, or the app cannot bind.

## 4. "Can't reach <host>" from a phone/client while curl works = wrong proxy target

The public hostname is usually a tunnel/funnel entry point, not the app port. Check the proxy target explicitly:
`tailscale funnel status` (or the equivalent) prints `|-- / proxy http://127.0.0.1:<port>`. If that port belongs to a
DIFFERENT local service, the client lands on the wrong app: the UI returns another product's HTML and the app's own
`/api/health` returns 401 — which a client reports as "can't reach <host>".

Repoint it: `tailscale funnel --bg --https=443 http://127.0.0.1:<app-port>`. Writing serve config needs root; if it answers
`Access denied: serve config denied`, use `sudo tailscale set --operator=$USER` once so later changes need no elevation.
Verify by fetching the public URL from a different machine and expecting the app's health JSON, not a 401 or foreign HTML.

## 6. Relaunching the desktop app: redirect stdio or Electron dies with EPIPE

A restart scripted as "stop the processes, then `Start-Process <App>.exe`" produces

```
A JavaScript error occurred in the main process
Uncaught Exception: Error: write EPIPE
    at [kWriteToConsole] (node:internal/console/constructor:311:16)
    at console.error (…)      at replyWithError (…browser_init…)
```

That is not a broken app — it is **your launch method**. `Start-Process` with no redirection detaches the child's stdio, so the
first `console.error` (usually an IPC handler warning such as `updates-consent:state is only available in this app's window`)
raises `EPIPE` against a closed pipe, and the dialog makes it look like the app crashed on startup.

```powershell
Get-Process -Name <App> -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Seconds 3
Start-Process -FilePath '<install>\<App>.exe' `
  -RedirectStandardOutput "$env:TEMP\app.stdout.log" `
  -RedirectStandardError  "$env:TEMP\app.stderr.log"
```

Then verify the app is really up, and up *connected*:

```powershell
(Get-Process -Name <App>).Count                                   # process count only proves it launched
Get-Process -Name <App> | Where-Object {$_.MainWindowTitle} | Select-Object Id,MainWindowTitle
# -> "<App> - Hosted: <host> (127.0.0.1:<port>)"   the title names the remote it attached to
```

- **A window title is stronger evidence than a process count.** Several Electron helpers run with no window; a title of the
  form `Hosted: <host> (127.0.0.1:<port>)` simultaneously proves the window exists AND which server it connected to, without
  reading a single log line.
- **Read the stderr file before believing a crash report.** Handler warnings (`only available in this app's window`) appear on
  every start while the app is still initialising its renderers; they are noise unless the process then exits.
- **Restarting interrupts in-flight turns and the app records it.** Its own log emits `… restarted while your previous turn here
  was running and cut …`, so a user who says "it was loaded and then you killed it" may be reading that line rather than a crash —
  compare the restart timestamp against when you first connected (SKILL.md step 2) before accepting blame.

## 5. Separate the three "not working" answers

Before reporting, say which layer failed, because they look identical to the user and have different owners:
- app closed → "isn't open", no `task_id` returned (see SKILL.md)
- app open, cloud link down → `move_status` succeeds locally but the MCP link still reports not open; that is a pairing
  question, not a LAN or install question
- everything reachable but work fails → `[omb-turn] … failed: quota|provider_error`, i.e. the model path
