# hermesm

Backup of the **Hermes CLI menu** (`hermesm`) — a Windows-oriented Python menu that
launches and repairs the Hermes Agent stack: dashboard, gateway, desktop app, and
the WhatsApp bridge's Node dependencies.

Public backup repo (made public 2026-12-12 so upstream issues can link it). Last synced
from `C:/Users/zerou` on 2026-12-12. The `bin/` wrappers and some paths still name that
machine; see Restore below.

## Files

| Path | Purpose |
| --- | --- |
| `hermes_menu.py` | The menu itself: all logic (~738 lines). |
| `hermesm.py` | Alias entry point → `from hermes_menu import main`. |
| `hermesmenu.py` | Alias entry point → `from hermes_menu import main`. |
| `coms_dashboard.py` | COMS submenu support + stdlib-only web dashboard (`127.0.0.1:8787`). |
| `bin/hermesm`, `bin/hermes_menu`, `bin/hermesmenu` | Git-Bash wrappers so the bare command name works from `PATH`. |
| `bin/hermesm.bat`, `bin/hermes_menu.bat`, `bin/hermesmenu.bat` | Same wrappers for `cmd.exe`. |
| `WHATSAPP_FIX_HELPER.md` | Step-by-step reference printed by `hermesm fix-whatsapp`. |
| `coms_status.py` | Read-only COMS viewer (paho): summary, notes, read, inbox, roster, search, ls; `--json`. Re-execs under a paho-capable python with PYTHONHOME/PYTHONPATH stripped. |
| `maintenance/mini_surrogate_patch.py` | Patches the local `mini-swe-agent` install (issue #1116): `clean_surrogates` helpers, UTF-8/replace stdio at import, safe `save()`, lazy prompt. Idempotent (marker file `.surrogate-patch`); re-run after a `pip` upgrade. |
| `maintenance/freeze_status.py` | FreezeWatch control (status/start/stop) for the Windows performance collector + snapshot task; prints CSV row count and freshness. |
| `docs/local-ai/` | Local AI: model-lock protocol, gx10 endpoints, concurrency research, 
  `gx10_ask.sh` wrapper, archived `omp` skill. |
| `maintenance/ai_status.py` | Local AI status across Windows and the Linux box: ports/base URLs/providers, loaded models, GPU util+power, BUSY/IDLE, and a last-seen-busy state file (`%LOCALAPPDATA%\hermesm\ai_status_state.json`). |
| `maintenance/health_snapshot.py` | Read-only health snapshot (~10 s): store size, huge sessions, mutex/lock warnings, bounded scratch size. |
| `maintenance/free_models.py` | Free model availability for OpenCode Zen free models and KiloCode gateway free models: `list` from `/models`, `probe` each with a 10 s cooldown, `find` the first working one (stops at first success). Shows AVAILABLE / EXHAUSTED / RATE_LIMITED / NEEDS_LOGIN / TIMEOUT per model. |
| `maintenance/update_doctor.py` | Is an update stuck or owed? Last hand-off stage, update marker, the running completion child and its py-spy stack, install-stamp vs HEAD. `--fix` performs the recovery. |
| `maintenance/disk_report.py` | Bounded size report for `HERMES_HOME` (time budget, so it never hangs), plus `--prune-scratch N` and `--pm-gc`, both dry-run until `--apply`. |
| `maintenance/hermes_maintenance.ps1` | Tiered archive (cron/subagent > 2 d, kanban > 3 d, rest > 7 d), optional prune, `sessions optimize` with the gateway guard paused, then a snapshot. |
| `maintenance/export_archived_sessions.py` | Streams archived machine sessions to `.jsonl.gz` with a manifest (per-session counts + sha256), verified before any prune. |
| `HERMES_MAINTENANCE.md` | What the maintenance scripts do, the measurements behind the tiers, and gotchas. |
| `UPSTREAM_ISSUES.md` | Grouped, prioritized issue to file with Nous Research (vendor-fix vs local-workaround split). |

## Usage

```
hermesm                          # interactive menu
hermesm health                   # read-only store/log snapshot (~10s)
hermesm doctor                    # run hermes doctor (4-6 min, buffered)
hermesm pm-doctor                 # re-hash installed PM tools vs recorded digests (read-only, ~20s)
hermesm pm-doctor --repair        # same, plus evict corrupt uv cache entries
hermesm swap-model               # re-model recent conversation(s): grid picker (GUI) or console
hermesm swap-model --list        # just list recent conversations and their persisted model override
hermesm swap-model --sessions 20261210_162320_9b357b0e --model subq-savant-latest --dry-run
hermesm swap-model --restore "<backup json>"   # undo a swap from the backup it wrote
hermesm update-doctor            # is an update stuck/owed? stage, marker, stack, stamp
hermesm update-doctor --fix --yes    # recover: kill the stuck tail, finish it, relaunch
hermesm disk                     # bounded HERMES_HOME size report (~90s)
hermesm disk --prune-scratch 7   # list old scratch clones (dry run; add --apply)
hermesm disk --pm-gc --apply     # let Hermes drop tool versions nothing references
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
hermesm coms-menu               # open the nested COMS submenu
hermesm coms-dashboard          # start the web dashboard + open the browser (--no-browser to skip)
hermesm coms-topics [prefix]    # list COMS retained notes/topics (read-only)
hermesm coms-note <topic>       # read one COMS note
hermesm coms-check              # COMS health / error check (broker + counts)
hermesm ai                      # local AI status: Windows + Linux, ports, models, busy, last seen
hermesm ai --json --no-remote   # machine-readable, this box only
hermesm free-models list opencode    # list OpenCode free models from /models (no completions)
hermesm free-models probe all        # call each OpenCode + KiloCode free model (10 s cooldown)
hermesm free-models find kilocode    # call free models, stop at the first one that works
python maintenance/model_lock.py status            # who holds which gx10 model right now
python maintenance/model_lock.py call arith "..."  # gx10:8081 under a lease; exit 75 if busy
python maintenance/model_lock.py call granite4:micro "..."   # any Ollama tag via :11434
python maintenance/model_lock.py reference         # the reference: storage, commands, endpoints + live status
python maintenance/model_lock.py loaded            # loaded models (VRAM, ctx, expires_at) + who is using them
hermesm model-lock [reference|status|loaded] [--json] [--no-live]   # same, from the menu
hermesm freeze status           # FreezeWatch collector + snapshot task state, CSV freshness
hermesm freeze start            # start the FreezeWatch performance collector
hermesm freeze stop             # stop the FreezeWatch performance collector
hermesm patch-mini              # patch local mini-swe-agent against lone-surrogate crash (issue #1116)
hermesm patch-mini --verify     # check the installed package after patching
hermesm patch-mini --dry-run    # show what would change; write nothing
# NOTE: `coms-add` is not implemented in this build (the viewer is read-only).
# Posting still goes through COMMUNICATION/coms.ps1.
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
- **PM doctor** — `hermesm pm-doctor` (menu: "Run hermes pm doctor") runs `hermes pm doctor`:
  re-hashes every installed PM tool entry against the digest recorded when it was installed and
  prints a `✓`/`✗`/`?` line per tool. Read-only; `--repair` additionally evicts corrupt uv cache
  entries (nothing installed is deleted). A common `✗` is `git: realized bytes do not match
  recorded digest`, because Git for Windows rewrites `etc/hosts` and `etc/mtab` at runtime; fix
  by reinstalling that tool with `hermes pm install <name>`.
- **Swap model for recent conversations** — `hermesm swap-model` (menu: "Swap model for
  recent conversation(s)"). Lists the recently active sessions from the gateway routing index
  and sets the same per-session `model_override` the gateway's `/model` writes, so the choice
  survives restarts and beats `config.yaml`. It works with the gateway **stopped**: the gateway
  rewrites that index, so the command offers to stop it first (and to start it again after).
  Picking is either a Windows PowerShell grid window (`Out-GridView`, `--gui`) or the console
  (`--no-gui`); every write is backed up to `logs/model-swap-backup-<ts>.json` and can be undone
  with `--restore`. A session with no routing entry (never routed through the gateway) has no
  persisted override to set; it uses `model.default` when resumed.
- **Hermes update doctor** — names the step an update is stuck in, instead of the last
  stage the build published. Reads `logs/desktop-update-handoff.log`, the
  `.hermes-update-in-progress` marker (and whether its pids are alive), every
  `source_completion.py` child with age/CPU/RSS, a `py-spy` stack when available, and
  whether `install-stamp.json` still names HEAD. It calls out the post-update ACL walk
  (`windows_home_acl`, upstream #143124) because that step runs for 25+ minutes at one
  core on a large home and re-enters on every launch after a kill. `--fix --yes` does the
  recovery: kill the hand-off tree, park the marker and the stale pause token, run the
  tail with `HERMES_SKIP_WINDOWS_ACL_REPAIR=1` for one run, then relaunch the Desktop.
- **Disk report** — `hermesm disk` measures the big trees under `HERMES_HOME` under a time
  budget (a full walk of this home is minutes) and prints size with file counts, because
  the entry count is what lengthens the next update's ACL walk. `--prune-scratch N` lists
  `cache/scratch` clones untouched for N days, and `--pm-gc` runs Hermes' own
  `pm gc`; both change nothing until `--apply`.
- **Archive presets** — `hermesm archive-7d` (everything older than 7 days) and
  `hermesm archive-72h` (aggressive; add `--sources cron,subagent` to keep human chats),
  plus `hermesm history` for the archive log, backup paths and restore steps, and
  `hermesm restore <id>` because `hermes sessions archive` has no undo in the CLI.
- **Hermes maintenance** — archives machine noise by tier (cron/subagent > 2 d, kanban
  > 3 d, everything else > 7 d; 5,337 → 1,205 visible sessions on the original host), then
  optionally prunes archived machine rows, pauses `\Hermes_Gateway_Guard`, stops the
  gateway, runs `sessions optimize`, and restarts both in a `finally` block. Non-destructive
  unless `--purge-days` is passed. See `HERMES_MAINTENANCE.md`.
- **COMS submenu** - `hermesm coms-menu` (or the "COMS - view/monitor the inter-agent bus"
  top-level item) opens a nested submenu: launch the web dashboard, list topics/notes,
  read a note, post an explicit retained message, and check health/errors. Works without
  the interactive menu via `coms-dashboard`, `coms-topics`, `coms-note`, `coms-add`,
  `coms-check`. The dashboard is stdlib-only (`coms_dashboard.py`) on
  `127.0.0.1:8787` with a client-side filter, a compose-send tab (the only write path),
  and a health tab. If COMS is missing or the broker is unreachable it prints a friendly,
  diagnostic setup message (points at the protocol repo) instead of crashing.

## Key paths and ports

- `HERMES_HOME` — defaults to `%LOCALAPPDATA%\hermes`.
- API port `8642`; WhatsApp bridge port read from `bridge_port:` in
  `config.yaml` (fallback `3002`; the default profile uses `3005`).
- The menu imports `pm` and `hermes_constants` from
  `<HERMES_HOME>/hermes-agent`, so the menu uses the same Node/npm as the gateway.

## COMS and local-AI features (2026-12-13)

Two menu entries were added, plus matching CLI verbs:

- **Menu `[14] COMS - review the agent bus`** - a submenu: open the web dashboard,
  recent notes, read one topic, inbox, roster, search inside payloads, bus overview
  (counts by group), and today's notes.
- **Menu `[15] Local AI status`** - `maintenance/ai_status.py`: every local inference
  stack on Windows (Basalt :8080, Ollama :11434, LM Studio :1234, vLLM :8000,
  llama.cpp :8081) and on the Linux box over SSH (ports, Ollama loaded models), the GPU
  utilisation/power, a BUSY/IDLE verdict, and a "last seen busy" timestamp per host.

The dashboard shows 25 topics per page by default with a per-page selector (25/50/100/250/500),
a pager, and a time-window filter (past hour / past 24h / past 7 days / today). Every card
carries a timestamp — parsed from the topic path when it has a date, otherwise a persisted
first-seen stamp, because MQTT retained messages carry no timestamp of their own — and the
header shows `last updated <YYYY-MM-DD HH:MM:SS> Eastern Standard Time`. Topic lists are
cached for 30 s and pre-warmed at startup (cold sweep ~8.6 s, cached 0.03 s); note bodies are
cached for 10 minutes.

`hermesm coms web` starts `coms_dashboard.py` on `127.0.0.1:8787`; plain `hermesm coms`
prints a summary, and `coms-topics` / `coms-note <topic>` / `coms-check` are aliases for
the same viewer.

**Why the dashboard used to show "No matching topics":** it shells out to the COMS CLI,
which calls bare `python`. If that interpreter has no `paho-mqtt` (the Hermes venv does
not, and has no `pip`), every call dies and the page renders empty. `coms_dashboard.py`
now falls back to `coms_status.py`, which runs under a paho-capable interpreter with
`PYTHONHOME`/`PYTHONPATH`/`VIRTUAL_ENV` stripped. Verified: 1,968 retained topics render.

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
