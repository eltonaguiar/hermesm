# Upgrading an OpenMausBot install (Windows desktop + Linux server)

Two installs usually exist and are NOT the same version: the Windows desktop app
and the Linux server that hosts the bots. Inventory both before changing either.

## Inventory (verified layout)

**Windows desktop** (`%LOCALAPPDATA%\Programs\openmausbot`):
- exe version: `(Get-Item ...\OpenMausBot.exe).VersionInfo.FileVersion`
- data: `%APPDATA%\openmausbot` (`environments.json`, `own-home.json`)
- per-user uninstall entry under HKCU Uninstall keys; check for a second install
  in Program Files / Program Files (x86) / `%LOCALAPPDATA%\openmausbot` too
- listening ports: join `Get-NetTCPConnection -State Listen` on the OpenMausBot PIDs
- tunnel: scheduled task `openmausbot-home-tunnel` runs `%USERPROFILE%\bin\omb_tunnel.cmd`;
  the local port comes from `environments.json → ssh.localPort`, remote port `ssh.remotePort`

**Linux server** (`~/.openmausbot-server`):
- `app/<version>/` per version, `current -> app/<version>` symlink
- `data/` (the live state; can be many GB), `node/<version>/` bundled runtime,
  `port` (the listening port), `install-id`, `logs/`
- user unit `~/.config/systemd/user/openmausbot-server.service`, usually with drop-ins
  (`10-agy-gateway.conf` EnvironmentFile, `20-public-url.conf` OMB_PUBLIC_URL)
- ExecStart goes through `current/node_modules/openmausbot/dist-server/openmausbot.js
  serve --lan --port <port> --data-dir <data>`, with `OMB_DATA_DIR` in the environment.
  Because it resolves `current`, switching that symlink is what switches the service;
  a global `npm install` or `npx` elsewhere never updates the running unit.
- health: `ssh <host> 'curl -s http://127.0.0.1:<port>/api/health'` returns the running
  version (loopback needs no credentials). Do this from the host, not through the tunnel.

## Procedure

1. Read `GET /api/bots` + `GET /api/routines` on the server; note busy bots and
   enabled routines, and pick a quiet window.
2. Check disk: `df -h` on Linux, free space on C:. The data dir is the big one.
3. Close the desktop app on Windows before touching its install.
4. Download the versioned installer asset (`OpenMausBot-<ver>-setup.exe`) from the
   official release page; don't take the unversioned alias.
5. Verify: `Get-AuthenticodeSignature` and `Get-FileHash`. Community Electron
   builds are frequently `NotSigned` even for an official release; when that
   happens, compare the hash against the release's `latest.yml` (sha512, base64)
   and the published asset size, and tell the user the signature status instead
   of silently proceeding.
6. Windows: run the installer (Settings → This app → Updates is the GUI route; the
   setup.exe updates the existing per-user install). Relaunch with redirected
   stdio (see SKILL.md) and confirm the window title plus the exe version.
7. Windows installer: the versioned setup.exe accepts a silent `/S` (Inno-style) and exits 0 while
   updating the existing per-user install in place; re-check `FileVersion` afterwards.
8. Linux: after the desktop is the new version, prefer its documented Update action
   for the existing SSH-managed machine. Manual fallback: stop the unit, back up
   `data/` + the unit + drop-ins, install the new package into `app/<newver>/` using
   the EXISTING `node/` runtime, switch `current`, `daemon-reload`, start, and keep
   the old `app/<oldver>/` untouched for rollback. Restore the symlink and restart
   if startup fails. Stage the package with a `package.json` pinned to the exact
   version and `npm install --no-audit --no-fund` run by the bundled `node/` npm;
   never touch the unit's ExecStart, args, port or `OMB_DATA_DIR`.
9. Verify per host: running exe/version, `/api/health` version, desktop reconnect,
   bot roster / conversations / routines / skills intact, and one normal bot reply.

## Hard rules (user's upgrade requirements)

- One machine at a time; never run a second server alongside the existing one.
- Back up the ACTUAL data dir and service config privately before restarting;
  never publish backup contents or secrets.
- Never hand-edit `bots.json` or `routines.json` during an upgrade.
- Do not widen network exposure or enable CDP just to make an update work.
- Keep the previous version installed until the new one is verified.
- If a step needs admin rights or a human-only installer click, name that exact step.

## Pitfalls

- **Verify a Linux switch by `readlink current` + `/api/health` + `node_modules/openmausbot/package.json`,
  never by grepping the process cmdline for `app/<ver>`.** ExecStart resolves the symlink, so the
  cmdline always reads `current/...`; a cmdline check fails even when the new version started fine
  and rolls back a good upgrade.
- **After an in-place Windows upgrade the app can sit on "Opening your installation ...".** Start the
  tunnel first (`schtasks /run /tn openmausbot-home-tunnel`) and check
  `curl http://127.0.0.1:<ssh.localPort>/api/health`; if the start screen is still stuck, closing and
  reopening the app clears it. Judge success by the window title (`Hosted: <host>`) and health, not by
  the splash.
- **PowerShell through the bash wrapper: `$_`, `$ProgressPreference` and other
  `$vars` are expanded by bash before PowerShell sees them** (the command then
  fails with nonsense like `Where-Object {/e/path.Name ...}` or
  `'=SilentlyContinue' is not recognized`). Write the script to a `.ps1` and run
  `powershell -NoProfile -ExecutionPolicy Bypass -File <path>`, or escape every `$`.
- **MSYS `curl` can fail writing a large download to a Windows path
  (`curl: (23) client returned ERROR on write`) while reporting HTTP 200.** Use
  PowerShell `Invoke-WebRequest -OutFile` for big assets.
- Desktop and server versions differ; report them separately (before/after per host).
- The tunnel port answering nothing while the app is closed is expected, not a
  server outage: check the server directly over ssh.
- `systemctl --user status` output is huge (742 tasks, many node children); grep the
  ExecStart lines from `systemctl --user cat` instead of reading the full tree.
