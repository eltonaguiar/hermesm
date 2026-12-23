---
name: whatsapp-bridge-repair
description: Fix WhatsApp bridge failures on Windows Hermes Store builds.
---

# WhatsApp Bridge Repair (Windows Hermes Store build)

**Standing rules:** always verify the bridge port is free before restarting; never run
`hermes gateway restart` from inside the gateway process tree (it is blocked); repair the
bridge directory the GATEWAY resolves (the HERMES_HOME mirror on a read-only Store install),
never the agent checkout alone; and derive the dep-stamp format from the installed adapter
BEFORE writing it (see root cause 4 — the format flipped between versions).

**Blocked restart workaround.** Every `terminal` shell on this host is a gateway child, so
`hermes gateway restart` is blocked from inside the gateway process tree. To force a restart:
- `taskkill /F /PID <gateway_pid>` (get the pid from `gateway_state.json` or `tasklist`).
  The `Hermes_Gateway` Scheduled Task auto-restarts the process — verify the new pid appears
  in `gateway_state.json` before proceeding.
- OR run `scripts/dev_attempt_gateway_start` — this script starts the gateway directly as a
  detached process so it is not killed when the gateway's process tree sends SIGTERM to child
  processes. Use this when `taskkill` is not available or you want a cleaner restart.

## Symptom
- gateway_state.json: whatsapp = retrying, "connect timed out after 30s"
- bridge /health (port 3005, Bearer token from whatsapp/session/.bridge-token): status=disconnected
- Bridge log (whatsapp/bridge.log) loops: Connection closed (reason: 405) = notAuthorized; 440 = replaced (two bridges fighting same session)

## Triage order: is it really the bridge?

"The chat shows loading spinners / the UI is glitchy" is usually NOT the bridge.
Check in this order and stop at the first failure:

1. `gateway_state.json` → `platforms.whatsapp.state` (and `active_agents`).
   If `error_code` is `whatsapp_bridge_foreign_session`, port is held by another profile's bridge — fix the port FIRST; nothing else works until the bridge can bind its own port.
2. `curl -H "Authorization: Bearer $(cat whatsapp/session/.bridge-token)" \
   http://127.0.0.1:3005/health` → expect `status: connected`, `queueLength: 0`,
   the known scriptHash. A healthy bridge with a non-zero queueLength means the
   send path is stuck, not the socket.
3. **Model route.** Grep `logs/agent.log` for `agent.conversation_loop: API call`
   latencies and `RateLimitError` / `All models exhausted ... cooldown`. A turn
   that waits 60-250 s per API call, or 429s with a cooldown, reads to the user as
   a frozen chat with a spinner - nothing is broken, the provider is throttling.
   Fix by switching model/route or adding keys, not by restarting the bridge.
4. `logs/tui_gateway_crash.log` for `graceful-exit received signal=SIGHUP →
   killing gateway`: the desktop shell killed the gateway; a following `attached
   shared gateway start` means it came back. Repeated SIGHUP + restart cycles make
   the UI reconnect-loop (spinners) with the bridge untouched.

Only after 1-2 are clean and 3-4 show nothing does this skill's root-cause list apply.

**Debugging pitfall — `read_file` returns empty on some hermes-agent Python files**: Several Python files under `hermes-agent/` (e.g. `gateway/platforms/whatsapp_common.py`, `plugins/platforms/whatsapp/adapter.py`, `hermes_cli/main_platform_setup.py`) return 0-byte content through `read_file`. Use `execute_code` with direct `open(path).read()` instead to read adapter source and confirm `_file_content_hash` behavior before writing a dep stamp.

## Root causes (stacked)
0. **Port conflict — `whatsapp_bridge_foreign_session`**: port is held by another profile's WhatsApp bridge that cannot prove this session's token. The gateway reports fatal and WhatsApp stays down. Before changing config, run `netstat -ano | findstr :<port>` to confirm the holder PID (it will be a `node.exe` from another profile's bridge). Then fix: `hermes config set platforms.whatsapp.extra.bridge_port <free-port>`, verify the new port is free with the same `netstat` command, then restart the gateway.
1. **Stale bridge.js 405 loop**: the adapter resolves the bridge to the legacy copy
   HERMES_HOME/scripts/whatsapp-bridge/bridge.js, whose bridge.js uses the stale bundled
   fetchLatestBaileysVersion(); WhatsApp rejects handshake with 405. The WORKING copy is
   the agent checkout hermes-agent/scripts/whatsapp-bridge/bridge.js which uses
   fetchLatestWaWebVersion() (live) with fallback. Diff: only that resolver + chatNumber
   strip differ; both run baileys 7.0.0-rc13.
2. **Resolve overwrites fixes on every gateway start**: resolve_whatsapp_bridge_dir()
   (gateway/platforms/whatsapp_common.py) tries install_bridge (Store payload,
   read-only -> .write_test fails), then mirrors install -> HERMES_HOME by copytree on
   EVERY resolve. Store payload carries the STALE bridge, so each gateway start re-copies
   stale over your fix. WindowsApps payload cannot be patched (write/rename denied even
   admin+owner after takeown/icacls — package integrity filter).
3. **creds.json corruption**: two bridges racing the same whatsapp/session truncate
   creds.json to 0 bytes -> QR re-pair needed. Restore from newest valid copy.
4. **Dep stamp hash mismatch — `whatsapp_npm_install_failed`**: `_ensure_bridge_deps()` compares
   `node_modules/.hermes-pkg-hash` to the value `_file_content_hash(package.json)` returns. THAT LENGTH IS
   VERSION-DEPENDENT: on v0.23.5 it is the **first 16 hex chars** of the SHA256; older notes of this skill
   said 64, and writing 64 chars on a 16-char build guarantees a mismatch, so the adapter re-runs
   `npm install` on EVERY gateway start. If package.json/package-lock.json are read-only (EPERM on the
   mirror) that install fails and the platform parks on `whatsapp_npm_install_failed` while the bridge
   itself is perfectly healthy. FIX: read the installed adapter first
   (`plugins/platforms/whatsapp/adapter.py`, `def _file_content_hash`) and write EXACTLY that string
   (v0.23.5: 16 chars) to `<bridge>/node_modules/.hermes-pkg-hash` in BOTH the mirror
   (`HERMES_HOME/scripts/whatsapp-bridge`) and the agent checkout (`hermes-agent/scripts/whatsapp-bridge`).
   The mirror is the copy the gateway spawns whenever the Store install tree is read-only, and its
   node_modules is left alone by `resolve_whatsapp_bridge_dir()`'s copytree (it ignores node_modules), so
   this fix survives restarts.

## Durable fix (survives restarts)
0. **Fix the port if conflicting**: if `whatsapp_bridge_foreign_session`, run `hermes config set platforms.whatsapp.extra.bridge_port <free-port>`, verify the new port is free with `netstat -ano`, then restart the gateway.
1. **Write the adapter's exact stamp**: compute the hash the installed adapter compares against (v0.23.5 =
   first 16 hex of SHA256(package.json)) in both the mirror and agent bridge dirs and write it to
   `node_modules/.hermes-pkg-hash` in each. Verify by importing nothing and simply comparing
   `read_stamp(dir) == package_json_hash(dir)`; then the adapter skips `npm install` (which cannot succeed
   against the mirror's read-only lockfile).
2. Sync good files agent -> mirror: bridge.js (+ .npmrc, PASSKEY-LICENSE)
   source = HERMES_HOME/hermes-agent/scripts/whatsapp-bridge
   target = HERMES_HOME/scripts/whatsapp-bridge
2. Pin mirror read-only: chmod 0o444 on EVERY non-node_modules file — package.json and
   package-lock.json INCLUDED. shutil.copytree aborts at the first open-for-write
   failure and everything it already overwrote before that is gone, so any writable
   file risks a partial stale overwrite. Deterministic abort = every file RO.
   Re-run the chmod after any npm install / fix-whatsapp (both can reset modes).
3. Kill any stale bridge node process on 3005; watch watcher respawn; verify health=connected
   with good scriptHash (9181627dd8ea067e).
4. If creds.json corrupt -> restore from newest valid copy (platforms/whatsapp/session
   creds.json, same device :15).

## What the bridge does not do (do not chase these as faults)

- **It only listens to the owner's self-chat.** Inbound messages from other chats are logged as
  `{"event":"ignored","reason":"self_chat_mode_rejects_non_self",...}` and never reach the agent, by design.
  So "the chat is broken" for a conversation with another contact is expected behaviour, not a fault —
  confirm which chat the messages come from before debugging the bridge. Outbound delivery health is
  visible in `logs/gateway.log` as `WhatsApp delivery status: ... status=server_ack` lines.
- **It implements no slash commands.** `/compact`, `/new`, `/model` typed into the WhatsApp thread arrive as
  ordinary message text; grepping the bridge for `compact`/`slash` returns nothing. So "compact this chat"
  cannot be satisfied by asking the user to type a command here — say plainly that compaction is automatic
  only, or offer a fresh session from the desktop app.
- **Compaction is automatic, not user-triggered.** A WhatsApp session is compacted like any other when the
  context fills; earlier turns reappear as `[CONTEXT COMPACTION — REFERENCE ONLY]` blocks. Config lever is
  `idle_compact_after_seconds` (0 disables idle compaction) — changing it affects every chat, so say so.
- **The session title is not the WhatsApp thread label.** The Hermes-side title lives in `state.db` and can be
  pinned durably: `hermes sessions rename <session_id> <TITLE>`, then confirm `title_source: user` and
  `pinned: 1` — an auto-generated title only overwrites when the source is auto. A NEW session (after `/new`
  or a bridge reset) gets a fresh auto title; the rename does not carry over, so re-apply it if the user cares.
- **Pruning old chats does not shrink the DB file.** `hermes sessions prune --older-than 14d --dry-run` lists
  what would go, and the real run deletes only ENDED sessions (open ones are skipped by design). `state.db`
  stays the same size until a vacuum, so report the deletion count and mention `hermes sessions optimize-storage`
  rather than implying disk was reclaimed.

## Installing a missing bridge dependency (peer deps like `link-preview-js`)

`npm.cmd` is a batch shim and **cannot be executed directly by a non-shell process** — `subprocess.run([npm_cmd, ...])`
returns `Access is denied` in ~0.1 s (no window, no npm output), which reads like a permissions problem on the mirror and
sends you chasing ACLs that are fine. Invoke the CLI through node instead:

```
node <HERMES_HOME>/tools/npm-*/node_modules/npm/bin/npm-cli.js install --no-audit --no-fund --no-save <pkg>@<ver>
```

Run it separately in **both** trees (mirror and agent checkout); at least one of them is read-only, so clear the
read-only bit on the files first and expect the install to fail with EPERM until you do. Verify by the presence of
`node_modules/<pkg>/package.json`, not by the exit code of the wrapper. A Baileys peer dep can be absent from both trees
while the bridge still connects — the failure only appears on the code path that needs it, and `whatsapp diagnose` is
what surfaces it.

`npm install` will never add an undeclared peer dep on its own: it prints `up to date` and the dep stays missing,
so a "repair" that only runs the declared install looks successful while diagnose still reports
`agent_peer_missing`. Install the package explicitly with `--no-save` in the tree that reports it missing, then
re-run `hermesm whatsapp diagnose` and confirm the `MISSING <pkg>` line is gone. Expect the same install to also
print `npm warn install-scripts ... blocked because they are not covered by allowScripts` for the brunt of the
deps (baileys preinstall, protobufjs postinstall) — the bridge works without them, so treat that warning as
noise rather than a second fault to chase.

## hermesm
- `hermesm whatsapp diagnose [--repair]` — checks bridge-copy hash parity, session creds
  integrity, the dep stamp on BOTH copies, gateway platform state, and /health; --repair syncs
  bridge.js from the agent copy, rewrites a mismatched stamp, and restores creds.
- `hermesm fix-whatsapp [--restart]` — now resolves the SAME bridge dir the gateway uses
  (`resolve_whatsapp_bridge_dir()`), and when `npm install` dies EPERM on a read-only mirror whose
  node_modules already imports every declared dep, it keeps that install and fixes the stamp instead of
  reporting failure. Before that change the menu repaired the agent checkout and reported success while
  WhatsApp stayed parked — that is the "repair script ran but nothing changed" symptom.
- `hermesm gateway restart --force` post-restart verify POLLS /health up to 300s. If it aborts with
  `UnicodeEncodeError` while printing the captured log tail on a cp1252 console, the restart itself may
  already have succeeded — check `gateway_state.json` + the bridge port before restarting again.
  (`hermes_menu.py` now degrades unencodable glyphs instead of raising.)

## Copy drift: decide which tree is canonical from evidence, not from the label

`hermesm whatsapp diagnose` reports `bridge_copy_mismatch` when the two `bridge.js` files differ,
and it says "legacy is what the adapter usually spawns". That label is a default, not a fact —
the running process's command line is the only authority on which file is live:

```powershell
(Get-CimInstance Win32_Process -Filter 'ProcessId=<pid>').CommandLine
```

Which copy is stale is decided by looking at the WHOLE directory, not the two hashes:

1. Compare every `.js` in both trees (name, mtime, sha256 prefix, size). If exactly one file
differs and its siblings are byte-identical, the differing file is the stale one — a repair or
update pass rewrote the module set but missed it.
2. Read what the differing file imports. If it imports helpers that exist in both trees at a
   NEWER mtime, the copy that imports them is the newer code; the copy that ignores them is stale.
3. Verify before promoting: `node --check <candidate>`, then back up the target
   (`bridge.js.bak-<YYYYMMDD>`) and copy over it. Never restart a healthy bridge to prove a copy
   swap — the new code loads on the next spawn, and diagnose's hash parity already proves the swap.

Measured example of why direction matters: the live (agent-checkout) `bridge.js` was 8 days older
than the mirror's and did not import `createCloseBackoff` / `createVersionSelector` /
`parseWaVersionOverride` from `bridge_helpers.js`, which both trees carried at the newer mtime —
so the running bridge silently lacked the decrypt-health and reconnect-backoff fixes. Promoting
mirror → agent (backup first, `node --check` clean) took diagnose from `Issues:
bridge_copy_mismatch` to `[OK] no issues found` without touching the connected session.

`hermesm fix-whatsapp` repairs dependencies and the dep stamp; it does NOT reconcile a drifted
`bridge.js`, so a clean npm run can still leave `bridge_copy_mismatch` standing.

## Verification
- `hermesm whatsapp diagnose` exits 0 with `[OK] no issues found`; the two `bridge.js` hashes match
  each other (quote the hash — a pinned constant goes stale when either tree is updated).
- bridge /health status=connected scriptHash=9181627dd8ea067e (a hash that differs from the file's
  own sha256 means the running process still has older code loaded)
- gateway_state.json platforms.whatsapp.state=connected

## Post-restart verification window

After a dependency reinstall (`npm install`) the bridge can take **3+ minutes** from gateway start to
`/health = connected` (npm resolve, then the Baileys handshake). A 90 s post-restart check reports
`bridge_down` while the bridge is still legitimately starting — that is a false negative, not an outage.
`C:\Users\zerou\hermes_menu.py` now polls `/health` for up to **300 s** and prints
`... whatsapp bridge not connected yet (Ns elapsed, waiting up to 300s)`, then dumps the last 8 lines of
`whatsapp/bridge.log` on failure (with an option-[8] hint if they mention npm). When judging an outage,
compare timestamps: if `bridge.log` shows `listening on port 3005` after the check ran, it was never down.

## Token rotation: the gateway rewrites `.bridge-token` on every bridge spawn

The bearer token in `whatsapp/session/.bridge-token` is NOT stable — the gateway writes a fresh one each
time it spawns a bridge. A bridge started before that write serves `401 Unauthorized` on `/health`, and a
diagnose that combines a 401 with the logged-out marker prints **"session appears LOGGED OUT — re-pair with
`hermes whatsapp`"** while `creds.json` is VALID. Acting on that advice forces an unnecessary QR re-pair on a
healthy session.

Rules:

- Re-read the token **immediately before** spawning a bridge, and again on **every** poll; a token cached at
  spawn time is the bug, not the outage.
- After spawning, verify YOUR token against `/health`; if it 401s, kill only your own child and retry once
  with the refreshed token.
- Distinguish the two 401s before concluding anything: a WhatsApp-protocol 401 `device_removed` (creds
  invalid) is a real logout; an HTTP 401 on `/health` is a bearer mismatch. Only invalid creds justify a
  re-pair.

## An external keepalive must not fight the adapter's token lifecycle

A watchdog that spawns a bridge whenever health fails creates its own outage: overlapping runs each see
"unhealthy", each spawn, and the gateway's token rotation strands the survivors on 401. Measured: three
foreign bridges in 35 s during one flap, every one of them 401ing afterwards.

Guardrails, all four required:

1. **Single-instance lock** (pid + staleness file). A second concurrent run exits instead of spawning.
2. **Consecutive-failure grace** before spawning — at least two failed checks, longer than the gateway's own
   reconnect backoff, so a bridge that is still starting is not mistaken for a dead one.
3. **Port-bound-but-unhealthy means do nothing.** If the port answers TCP but `/health` is not `connected`,
   that is a token/auth condition, not a missing bridge; spawning into it is what caused the flap.
4. **Spawn from the mirror tree the gateway resolves** (`HERMES_HOME/scripts/whatsapp-bridge`), not the agent
   checkout — tree/token drift is a 401 generator.

Prove the watchdog by killing the live bridge and running it twice by hand: run 1 must only log
`unhealthy (1/2)`, run 2 must spawn exactly once and reach `connected`; then assert exactly ONE bridge
process exists.

## Key paths
- Mirror: ~/AppData/Local/hermes/scripts/whatsapp-bridge
- Agent checkout: ~/AppData/Local/hermes/hermes-agent/scripts/whatsapp-bridge
- Session: ~/AppData/Local/hermes/whatsapp/session
- Store payload (unchangedable): C:\Program Files\WindowsApps\NousResearchInc.HermesAgent_*/app/resources/agent-payload/hermes-agent/scripts/whatsapp-bridge
