# Troubleshooting

### Voice not working
1. Check `stt.enabled: true` in config.yaml
2. Verify provider: `python -c "import pm; pm.sync_venv(['stt-whisper'], explicit=True)"` or set API key
3. In gateway: `/restart`. In CLI: exit and relaunch.

### Tool not available
1. `hermes tools` — check if toolset is enabled for your platform
2. Some tools need env vars (check `.env`)
3. `/reset` after enabling tools

### Model/provider issues
1. `hermes doctor` — check config and dependencies
2. `hermes auth` — re-authenticate OAuth providers (or `hermes auth add <provider>`)
3. Check `.env` has the right API key
4. **GitHub Copilot** (`copilot` / `copilot-acp`) lives in the `github-copilot` labs plugin (`hermes plugins install github-copilot`); sign in with `hermes auth add copilot` — `gh` CLI logins are not read.

### Changes not taking effect
- **Tools/skills:** `/reset` starts a new session with updated toolset
- **Config changes:** In gateway: `/restart`. In CLI: exit and relaunch.
- **Code changes:** Restart the CLI or gateway process

### web_extract shows a stale page (result caching)
`web_search`/`web_extract` cache results for 20 minutes (PR #94618) — a
repeat fetch of the same URL within the TTL is served from cache, which
can look like "my website changes aren't showing up."

Automatic carveouts (always fetched live, never cached):
- localhost / 127.0.0.1 / `*.local` / `*.localhost` / single-label LAN
  hostnames / private + link-local IP ranges (dev servers, hot-reload
  builds, chat-GUI artifact previews)
- URLs matched by `security.website_blocklist`
- failed responses and keyless-rescue-served responses

Developing a site tested over the PUBLIC internet (Vercel/Netlify
preview, ngrok/cloudflared tunnel, staging domain)? Public DNS isn't
auto-carved-out — list the host in config.yaml:

```yaml
web:
  cache_exempt_hosts:      # always fetched live; effective immediately
    - mysite.vercel.app
    - "*.ngrok-free.app"
    - mysite.dev           # suffix match: also covers preview.mysite.dev
```

Blunt instruments: `web.cache_ttl_minutes: 1` (min) or
`web.cache_enabled: false` disables both caches entirely.

### Skills not showing
1. `hermes skills list` — verify installed
2. `hermes skills config` — check platform enablement
3. Load explicitly: `hermes -s name` (or the skill's own `/<name>` slash command)

### Gateway issues
Check logs first:
```bash
grep -i "failed to send\|error" ~/.hermes/logs/gateway.log | tail -20
```

Common gateway problems:
- **Desktop app "superseded" error**: If the app says "backend start was superseded by a newer connection attempt", kill redundant `Hermes Agent.exe` processes (`taskkill /F /IM "Hermes Agent.exe"`) and relaunch. The gateway (`hermes.exe`) should be left running.
- **Gateway dies on SSH logout**: Enable linger: `sudo loginctl enable-linger $USER`
- **Gateway dies on WSL2 close**: WSL2 requires `systemd=true` in `/etc/wsl.conf` for systemd services to work. Without it, gateway falls back to `nohup` (dies when session closes).
- **Gateway crash loop**: Reset the failed state: `systemctl --user reset-failed hermes-gateway`

### Platform-specific issues
- **Discord bot silent**: Must enable **Message Content Intent** in Bot → Privileged Gateway Intents.
- **Slack bot only works in DMs**: Must subscribe to `message.channels` event. Without it, the bot ignores public channels.
- **Windows-specific issues** (`Alt+Enter` newline, WinError 10106, UTF-8 BOM config, line endings): see `references/windows-quirks.md`.

### Agent can't send to WhatsApp from web chat or CLI

WhatsApp is connected at the gateway level but the agent session can't send to it:

1. Verify WhatsApp is connected: `hermes gateway status` → WhatsApp state = `connected`
2. Verify `send_message` is available: `hermes tools` should list it under `core`
3. If missing, `send_message` isn't registered as agent-callable — register it in `tools/send_message_tool.py` (import `registry`, add `registry.register(...)` call at module end) and add `"send_message"` to `_HERMES_CORE_TOOLS` in `toolsets.py`, then restart the gateway from outside the gateway process
4. Tool changes take effect on `/reset` (new session) — never mid-conversation

### WhatsApp bridge stuck in a 405 reconnect loop (bridge resolves to the legacy copy)

Symptom: gateway state shows `whatsapp: retrying` / "connect timed out after 30s" and `bridge.log` repeats `Connection closed (reason: 405)` (Baileys `notAuthorized`) in a loop. The bridge process itself is up and answers `/health` (`status: disconnected`) — the WhatsApp socket handshake is being rejected.

Root cause: `resolve_whatsapp_bridge_dir()` returns the path it can write. On the Store build the payload copy is absent, so the adapter resolves to the legacy `%HERMES_HOME%/scripts/whatsapp-bridge` — whose `bridge.js` uses the bundled `fetchLatestBaileysVersion()` (stale). WhatsApp rejects that version's handshake with HTTP 405. The working copy lives at `%HERMES_HOME%/hermes-agent/scripts/whatsapp-bridge` and uses `fetchLatestWaWebVersion()` (live version, with fallback).

Fix — sync the fixed bridge into the resolved path (back it up first):

```bash
cp %HERMES_HOME%/scripts/whatsapp-bridge/bridge.js %HERMES_HOME%/scripts/whatsapp-bridge/bridge.js.bak
cp %HERMES_HOME%/hermes-agent/scripts/whatsapp-bridge/bridge.js %HERMES_HOME%/scripts/whatsapp-bridge/bridge.js
```

Then kill the running bridge process so the gateway respawns it with the new script (the running process holds the old code in memory and will not pick up the file change). Confirm the fix: `bridge.log` shows `✅ WhatsApp connected!` instead of 405. Diff the two bridge.js files first to confirm the version-fetch fix is the actual delta before copying.

### Never probe the LIVE WhatsApp session dir with a second bridge

Running a diagnostic bridge (`node bridge.js --port <alt> --session <live-session>`) while the gateway's own bridge is also using that session makes two processes race on the same Baileys session store: they kick each other with `440 (replaced)` conflicts and truncate `creds.json` to 0 bytes, which forces a QR re-pair. Probe with a COPY of the session dir instead, or kill the gateway's bridge first. If `creds.json` is already truncated (parse error / 0 bytes), restore it from an intact copy with the same device registration (e.g. `platforms/whatsapp/session/creds.json` for the same `me` identity) and delete/ignore the stale `.bridge-token.lock`.

### Desktop app: drag-a-window-heading "lost all my chat tabs"
Dragging a chat/window heading can split sessions into a second tab set (a second window) — the tabs are not lost. Look for a second window; re-merge by dragging the tab(s) back onto the original window's tab strip (or close the second window so its tabs return). The backend session store is untouched — verify with `state.db`/routing if needed.

### Desktop sidebar missing a category (e.g. WhatsApp chat gone from its list)
The data is not lost — the backend session stays intact; only the UI's session list fails to load. Signature in `logs/desktop.log`: repeated `hermes:api GET /api/profiles/sessions... Error: Gateway ticket bootstrap failed`.

Diagnose in this order:
1. Backend healthy? `curl -H "Authorization: Bearer $API_SERVER_KEY" http://127.0.0.1:8642/v1/models` → 200, and `gateway_state.json` shows the platform `connected`. If both hold, the fault is the desktop↔gateway control channel, not the platform.
2. Reproduce the client's exact ticket mint from the runtime venv Python:
   ```python
   from types import SimpleNamespace
   from hermes_cli.gateway_client import _session_ticket
   endpoint = SimpleNamespace(profile_id=r'<HERMES_HOME>', instance_id='probe',
                             runtime_protocol=1, control_home=None)
   _session_ticket(r'<HERMES_HOME>', endpoint, purpose='native-http', scope=None)
   ```
   `DiscoveryError: invalid_control_response` pins it to the gateway control socket replying outside the expected protocol (`protocol:1, id:1, ok:true`).
3. Recovery needs a gateway restart from a separate shell (`hermes gateway restart` from inside the gateway is blocked — SIGTERM propagates). Before restarting, check in-flight agents and defer if any are running.

### Compaction (`/compact`) errors: runtime_coordination_required / permission_denied
Root cause is `compression.codex_app_server_auto: native` in config — it routes the session into codex_app_server mode, which refuses compression. Fix:
```bash
hermes config set compression.codex_app_server_auto hermes
```
After the change, `/compact` passes the coordination gate (the "need at least 4 messages" guard is a separate, normal minimum-length check). Use `hermes config set` — a direct `config.yaml` edit is refused as security-sensitive.

### Auxiliary models not working
If `auxiliary` tasks (vision, compression, session_search) fail silently, the `auto` provider can't find a backend. Either set `OPENROUTER_API_KEY` or `GOOGLE_API_KEY`, or explicitly configure each auxiliary task's provider:
```bash
hermes config set auxiliary.vision.provider <your_provider>
hermes config set auxiliary.vision.model <model_name>
```

### "Reset permissions" / auto-approving everything
See `references/security-privacy.md` — wipe the "Always allow" stores, don't touch yolo mode.

### Reading `hermes doctor` output — which warnings are actually yours

Triage before touching anything: doctor mixes real config faults with upstream and optional-surface noise, and a couple of its hints are wrong about their own cause.

- **`API Connectivity ⚠ <provider> (HTTP 400)` / `⚠ x_search (missing XAI_API_KEY)`** means something in config references a provider you have no credential for. Grep the config for the provider name — the usual culprit is a delegation backend option (`delegation.backends.model_map.options`, each entry has `provider` + `model`) pointing at a dead provider. Repoint that option at a route you have verified answers, rather than adding a key you don't own.
- **npm/workspace vulnerability blocks** come from the shipped lockfiles. Doctor itself notes a local fix does not persist (`hermes update` reinstalls from the committed lockfile), and the counts move between runs — do not chase them, and do not report them as something you fixed.
- **`python-telegram-bot (optional, not installed)`** is irrelevant while `platforms.telegram.enabled: false`. Check the platform block before treating a missing optional package as a fault.
- **`state.db is large — enable sessions.auto_prune`** is a SIZE-ONLY check: it never reads whether `sessions.auto_prune` is already on. Verify the setting before repeating the advice.
- **An unconfigured optional tool** (`image_gen`, `feishu_*`, `a2a`, `browser-cdp`) is a feature you don't use, not a defect. Fix only what the user's workflow actually calls.

### state.db is large / wants compaction

Measure before deleting anything. Conversation text is often a small fraction of the file — compare `SELECT SUM(LENGTH(COALESCE(content,''))) FROM messages` against the file size; the remainder is FTS index plus free pages, so pruning old sessions frees far less than the headline number suggests. With `sessions.auto_prune` on, find the real count first (`SELECT COUNT(*) FROM sessions WHERE last_activity_at < <cutoff>`); it is frequently zero, which means pruning is not the lever.

The lever is `hermes sessions optimize` (FTS segment merge + VACUUM, no data change). It **refuses while any Hermes process holds state.db**, and `--force` is documented as able to leave every agent refusing turns — never force it under a live gateway. Run it in a quiet window from a separate shell:

```bash
hermes gateway stop
hermes sessions optimize
hermes gateway start
```

`hermes sessions optimize-storage` (offline, FTS layout migration) is a separate pass for when doctor reports a pending FTS rebuild or an older storage layout. If the user cannot give up a quiet window, say so plainly and leave the DB alone — an oversized store is advisory, while a half-run rewrite is an outage.

