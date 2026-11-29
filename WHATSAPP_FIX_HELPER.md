# WhatsApp bridge — fix helper

`hermesm fix-whatsapp` repairs the WhatsApp bridge's Node dependencies and the
Hermes PM toolchain state that the gateway needs before it can start the bridge.
This file is the manual version of the same steps, and is printed by the command
as `Step-by-step reference`.

## One shot

```sh
hermesm fix-whatsapp            # repair, then report what the gateway thinks
hermesm fix-whatsapp --restart  # repair, restart the gateway, verify /health
```

## Symptoms

- Desktop app or dashboard shows WhatsApp as down.
- `gateway_state.json` → `platforms.whatsapp.state = "fatal"` with
  `error_code = "whatsapp_npm_install_failed"`.
- `logs/gateway.log`: `WhatsApp bridge npm install failed (Access is denied.)`.
- `logs/gateway.log` repeats `Installing WhatsApp bridge dependencies...` on
  every gateway start.
- `platforms/whatsapp/bridge.log`: `ERR_MODULE_NOT_FOUND: Cannot find package
  'link-preview-js'` (Baileys peer dependency missing from the bridge tree).

## Root causes

1. **PM lost its npm selection.** `find_node_executable("npm")` returns `None`,
   so the adapter falls back to `pm.ensure("npm")`. A half-extracted PM store
   raises a Windows `PermissionError` → the fatal message above.
2. **Dependency stamp mismatch.** The adapter skips `npm install` only while
   `node_modules/.hermes-pkg-hash` equals the first 16 hex characters of
   `sha256(package.json)`. A stale `node_modules` (for example after
   `link-preview-js` / `playwright-core` were added) means an install attempt on
   every single gateway start.
3. **Port conflict.** A bridge started by hand on a port other than
   `platforms.whatsapp.extra.bridge_port` holds the same WhatsApp session. Two
   bridges on one session fight, and one of them is logged out.
4. **Logged-out session** (`whatsapp/session.logged-out-backup`). Needs QR or
   passkey pairing; `fix-whatsapp` deliberately does not do that.

## Manual steps (Git Bash)

```sh
HOME_DIR="/c/Users/$USER/AppData/Local/hermes"
BRIDGE="$HOME_DIR/hermes-agent/scripts/whatsapp-bridge"
```

1. Repair PM's npm, from the checkout with `HERMES_HOME` set:

   ```sh
   cd "$HOME_DIR/hermes-agent"
   HERMES_HOME="C:\Users\<you>\AppData\Local\hermes" python -c "
   import sys; sys.path.insert(0, '.')
   from pm import ensure, installed_package
   ensure('npm')
   print(installed_package('npm'))
   "
   ```

   Expected: `InstalledPackage(... tools/npm-12.0.2-win32-x64 ...,
   binary=...npm.cmd)`.

2. Install the bridge dependencies with that same PM npm:

   ```sh
   cd "$BRIDGE"
   "$HOME_DIR/tools/npm-12.0.2-win32-x64/npm.cmd" install --no-audit --no-fund
   ```

3. Write the stamp the adapter checks:

   ```sh
   python -c "
   import hashlib, pathlib
   p = pathlib.Path('package.json')
   pathlib.Path('node_modules/.hermes-pkg-hash').write_text(
       hashlib.sha256(p.read_bytes()).hexdigest()[:16])
   "
   ```

4. Only if a stray bridge is listening on another port, find and stop it:

   ```sh
   netstat -ano | grep LISTENING | grep -E ':300[0-9]'
   curl -s http://127.0.0.1:3000/health
   taskkill //PID <pid> //F
   ```

5. Restart the gateway that owns the profile, then verify:

   ```sh
   hermes.exe -p default gateway restart -y --detach
   curl -s http://127.0.0.1:3005/health
   ```

   `/health` should answer `{"status":"connected",...}` and
   `gateway_state.json` should show `whatsapp: connected`.

## What the command touches

| Path | Change |
| --- | --- |
| `<HERMES_HOME>/tools/npm-*` | PM npm entry re-selected / healed |
| `<HERMES_HOME>/hermes-agent/scripts/whatsapp-bridge/node_modules` | `npm install` |
| `<HERMES_HOME>/hermes-agent/scripts/whatsapp-bridge/node_modules/.hermes-pkg-hash` | stamp rewritten |
| Gateway process | restarted only with `--restart` |

Configured port: `platforms.whatsapp.extra.bridge_port` in
`<HERMES_HOME>/config.yaml` (the default profile uses `3005`; the menu's fallback
is `3002` when the key is absent).

## Safety

- Does not delete the WhatsApp session or credentials.
- Does not re-pair the device; run `hermes whatsapp` for QR/passkey pairing.
- Does not touch the Discord token or any other platform.
- `--restart` interrupts live agent sessions: `-y` is passed to the gateway.

## When this is not enough

- Session logged out → `hermes whatsapp`, then pair from the phone.
- PM cannot install npm at all → `hermes pm install`, then rerun
  `hermesm fix-whatsapp`.
- Port held by another profile's bridge → give this profile a distinct
  `bridge_port` in `config.yaml`.
- `link-preview-js` still missing after a successful install → confirm
  `isolation: {}` / lockfile state for `scripts/whatsapp-bridge` and rerun with
  `npm install` (not `npm ci`) so peer dependencies resolve.
