# hermesm

Backup of the **Hermes CLI menu** (`hermesm`) — a Windows-oriented Python menu that
launches and repairs the Hermes Agent stack: dashboard, gateway, desktop app, and
the WhatsApp bridge's Node dependencies.

Private backup repo. Last synced from `C:/Users/zerou` on 2026-11-29.

## Files

| Path | Purpose |
| --- | --- |
| `hermes_menu.py` | The menu itself: all logic (~738 lines). |
| `hermesm.py` | Alias entry point → `from hermes_menu import main`. |
| `hermesmenu.py` | Alias entry point → `from hermes_menu import main`. |
| `bin/hermesm`, `bin/hermes_menu`, `bin/hermesmenu` | Git-Bash wrappers so the bare command name works from `PATH`. |
| `bin/hermesm.bat`, `bin/hermes_menu.bat`, `bin/hermesmenu.bat` | Same wrappers for `cmd.exe`. |
| `WHATSAPP_FIX_HELPER.md` | Step-by-step reference printed by `hermesm fix-whatsapp`. |

## Usage

```
hermesm                          # interactive menu
hermesm fix-whatsapp             # repair PM npm + bridge deps + dependency stamp
hermesm fix-whatsapp --restart   # repair, restart the gateway, verify the bridge port
hermesm --help
```

## What the menu does

- **Run Hermes Dashboard** — `hermes dashboard --host 0.0.0.0`, prints the URL.
- **Restart Hermes Gateway (default)** / **Run Hermes Gateway** — driven through the
  Microsoft Store build's execution alias (`hermes.exe` under
  `%LOCALAPPDATA%\Microsoft\WindowsApps`), because the Store app rejects a gateway
  from a different checkout. Runs detached (`DETACHED_PROCESS` +
  `CREATE_NEW_PROCESS_GROUP`) so closing the console cannot kill the gateway, then
  verifies the API port.
- **Restart Hermes Desktop App** — kills stray `Hermes Agent.exe` processes, then
  `hermes desktop`.
- **HERMES - WEB SERVER (LET OTHERS TALK)** — restarts the gateway so external
  agents can use the OpenAI-compatible API on `127.0.0.1:8642`.
- **Fix WhatsApp bridge** — heals PM's npm selection, runs `npm install` in the
  bridge tree, rewrites the `node_modules/.hermes-pkg-hash` stamp, verifies every
  declared dependency imports, and can restart the gateway.

## Key paths and ports

- `HERMES_HOME` — defaults to `%LOCALAPPDATA%\hermes`.
- API port `8642`; WhatsApp bridge port read from `bridge_port:` in
  `config.yaml` (fallback `3002`; the default profile uses `3005`).
- The menu imports `pm` and `hermes_constants` from
  `<HERMES_HOME>/hermes-agent`, so the menu uses the same Node/npm as the gateway.

## Restore

The `bin/` wrappers contain absolute paths from the original machine
(`C:/Users/zerou`). To restore elsewhere:

```sh
# 1. put the sources where the wrappers expect them, or edit the wrappers
cp hermes_menu.py hermesm.py hermesmenu.py /path/to/home/
cp bin/* /path/to/home/bin/
cp WHATSAPP_FIX_HELPER.md /path/to/home/

# 2. sanity check
python -m py_compile hermes_menu.py

# 3. run
python hermesm.py   # or: hermesm, if bin/ is on PATH
python hermesm.py --help
```

Hermes Agent itself is **not** in this repo — only the menu that drives it.
