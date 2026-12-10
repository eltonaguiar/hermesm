# hermesm

Backup of the **Hermes CLI menu** (`hermesm`) — a Windows-oriented Python menu that
launches and repairs the Hermes Agent stack: dashboard, gateway, desktop app, and
the WhatsApp bridge's Node dependencies.

Private backup repo. Last synced from `C:/Users/zerou` on 2026-12-10.

## Files

| Path | Purpose |
| --- | --- |
| `hermes_menu.py` | The menu itself: all logic (~738 lines). |
| `hermesm.py` | Alias entry point → `from hermes_menu import main`. |
| `hermesmenu.py` | Alias entry point → `from hermes_menu import main`. |
| `bin/hermesm`, `bin/hermes_menu`, `bin/hermesmenu` | Git-Bash wrappers so the bare command name works from `PATH`. |
| `bin/hermesm.bat`, `bin/hermes_menu.bat`, `bin/hermesmenu.bat` | Same wrappers for `cmd.exe`. |
| `WHATSAPP_FIX_HELPER.md` | Step-by-step reference printed by `hermesm fix-whatsapp`. |
| `maintenance/health_snapshot.py` | Read-only health snapshot (~10 s): store size, huge sessions, mutex/lock warnings, bounded scratch size. |
| `maintenance/hermes_maintenance.ps1` | Tiered archive (cron/subagent > 2 d, kanban > 3 d, rest > 7 d), optional prune, `sessions optimize` with the gateway guard paused, then a snapshot. |
| `maintenance/export_archived_sessions.py` | Streams archived machine sessions to `.jsonl.gz` with a manifest (per-session counts + sha256), verified before any prune. |
| `HERMES_MAINTENANCE.md` | What the maintenance scripts do, the measurements behind the tiers, and gotchas. |
| `UPSTREAM_ISSUES.md` | Grouped, prioritized issue to file with Nous Research (vendor-fix vs local-workaround split). |

## Usage

```
hermesm                          # interactive menu
hermesm health                   # read-only store/log snapshot (~10s)
hermesm maintenance --dry-run    # show what would be archived
hermesm maintenance              # archive old machine sessions (nothing deleted)
hermesm maintenance --stop-gateway          # also run sessions optimize
hermesm maintenance --purge-days 60 --stop-gateway  # delete archived machine rows >60d
hermesm archive-7d               # archive sessions older than 7 days (hidden, not deleted)
hermesm archive-72h              # aggressive: archive sessions older than 72 hours
hermesm archive-72h --sources cron,subagent --dry-run   # preview, machine sources only
hermesm history                  # archive log, backup paths, and restore steps
hermesm restore <session-id>     # un-hide one archived session (the CLI has no undo)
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
- **Hermes health snapshot** — one read-only command instead of hand-written probes:
  `state.db` size/WAL/free pages, sessions and messages, the largest sessions (resume
  latency scales with them), today's writer-mutex/lock/timeout warnings from the logs, and a
  time-capped `cache/scratch` size. ~10 s.
- **Archive presets** — `hermesm archive-7d` (everything older than 7 days) and
  `hermesm archive-72h` (aggressive; add `--sources cron,subagent` to keep human chats),
  plus `hermesm history` for the archive log, backup paths and restore steps, and
  `hermesm restore <id>` because `hermes sessions archive` has no undo in the CLI.
- **Hermes maintenance** — archives machine noise by tier (cron/subagent > 2 d, kanban
  > 3 d, everything else > 7 d; 5,337 → 1,205 visible sessions on the original host), then
  optionally prunes archived machine rows, pauses `\Hermes_Gateway_Guard`, stops the
  gateway, runs `sessions optimize`, and restarts both in a `finally` block. Non-destructive
  unless `--purge-days` is passed. See `HERMES_MAINTENANCE.md`.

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
