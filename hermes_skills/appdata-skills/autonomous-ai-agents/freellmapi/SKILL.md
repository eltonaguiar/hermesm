---
name: freellmapi
description: "Use when calling or configuring the :31415 free LLM router."
version: 1.1.0
author: Hermes Agent
license: MIT
platforms: [windows]
metadata:
  hermes:
    tags: [llm-router, free-models, openai-compatible, local-service]
    category: autonomous-ai-agents
---

# FreeLLMAPI — the local multi-provider router on :31415

A lifetime-licensed unified router (`github.com/tashfeenahmed/freellmapi`, MIT, TypeScript,
~60k stars) that wraps many free provider tiers behind one OpenAI-compatible endpoint.
It runs **locally on Windows** as the process `FreeLLMAPI`, listening on `127.0.0.1:31415`.
Source checkout: `C:\Users\zerou\freellmapi` (`server/src` for the router, `client/`, `desktop/`);
the running binary is `%LOCALAPPDATA%\Programs\freellmapi-desktop\FreeLLMAPI.exe`.

This is the cheapest high-capacity panel available. Prefer it over scraping chat UIs when
the task is "ask N models" rather than "ask this specific frontier model".

## When to Use

- Need a cheap high-capacity LLM panel locally (text or vision) without spending a frontier API.
- The primary provider is exhausted (429) and you want a fallback chain entry.
- To "see" an image/screenshot when the built-in vision API is down — send it as a
  data URL (see `references/vision.md`).
- Auditing/resolving the router itself (keys, ports, shadowing, free-tier verdicts).

## Credentials — resolve, never print

Keys **move** as `dbpasses.txt` is edited, so resolve **by label, never by line number**:
`freellm` = the line AFTER the one containing `freellmapi_UNIFIED`; `g4f` = the line AFTER `G4F.DEV_API_KEY`.
(As of 2026-11-30 the file has g4f on line 2 and the freellmapi key on line 5 — a hard-coded `sed -n '2p'` now grabs the WRONG key.)

```bash
mkdir -p /c/Users/zerou/diag/keys
ssh eaguiar2015@gx10-c9b9.local "awk 'p~/freellmapi_UNIFIED/{print;exit}{p=\$0}' ~/dbpasses.txt" > /c/Users/zerou/diag/keys/freellm.key
ssh eaguiar2015@gx10-c9b9.local "awk 'p~/G4F.DEV_API_KEY/{print;exit}{p=\$0}' ~/dbpasses.txt" > /c/Users/zerou/diag/keys/g4f.key
chmod 600 /c/Users/zerou/diag/keys/*.key
```

Then read it **in-process only**:

```python
KEY = open(r"C:\Users\zerou\diag\keys\freellm.key", encoding="utf-8").read().strip()
```

- **The unified key also lives in the Hermes `.env` — read it from there when the key file is stale/absent.**
  `FREEELLMAPI_UNIFIED_KEY=<value>` appears in `C:\Users\zerou\AppData\Local\hermes\.env`; the kernel's
  environment does NOT export it, so probing code must read that file itself (strip quotes) rather than
  reading `os.environ` and getting 401 on every call. Whichever source you use, resolve before the first
  probe and reuse the value across the session.

- **Never** dump the key file to output, never echo the key, never put it in a command line or a COMS note.
- **Confirmed-dead keys are the exception: the user owns them and needs the full value to
  locate/rotate them in the provider dashboard.** Once a key has actually failed a live probe
  (401/403/412/expired), printing its full value back to Elton is not a leak — it is the
  deliverable he asked for. Mask everything still alive; show dead keys in full, tagged with
  the failure code and the dbpasses.txt label so he can find them.
- Native Python does **not** translate MSYS paths: use `C:\Users\...` inside scripts, never
  `/c/Users/...` (that raises `FileNotFoundError` even though bash resolves it).
- **dbpasses.txt is append-only for NEW keys, but the user explicitly wants DEAD keys removed — the file may be edited in place for that purpose.** When recording a newly verified key, `cat >>` a labeled block (date, `# === APPENDED ... ===` header, key, BASE_URL, verified MODELS, and any status gate like "requires Pro") to BOTH the remote gx10 copy (`ssh … 'cat >> ~/dbpasses.txt'`) and the local `diag/dbpasses_clean.txt`. When asked to clean dead keys, edit in place: back up first (`cp dbpasses.txt dbpasses.txt.bak.<date>`), delete the label+value block of each confirmed-dead key (keep at least one working key per provider), and where the provider's slot is referenced by the runtime config, SWAP the dead value for the working one under the same label rather than deleting the label — the label must survive so `export_env.py` still emits the env var.

## Using the router as a Hermes fallback provider

When the primary provider is exhausted (e.g. deepseek-flash 429), wire the local router into
Hermes' fallback chain instead of retrying a dead provider:

1. Ensure the unified key file exists (`C:\Users\zerou\diag\keys\freellm.key`).
2. Set a user-level env var the config can reference: `FREEELLMAPI_UNIFIED_KEY` (same
   mechanism as `INCEPTION_AI_KEY` for mercury).
3. In `~/AppData/Local/hermes/config.yaml`, add to `custom_providers`:
   `{name: freellmapi, base_url: http://127.0.0.1:31415/v1, api: ..., key_env: FREEELLMAPI_UNIFIED_KEY, models: {qwen3.8-27b: {}, DeepSeek-V4-Flash: {}, GPT-6-Luna: {}, qwen3.8-flash: {}}, model: qwen3.8-27b}`.
4. Insert `{provider: custom:freellmapi, model: <concrete id>}` at the TOP of `fallback_providers`
   (list order = priority; keep it ahead of exhausted entries). **Use a concrete model id**
   (`qwen3.8-27b`, `DeepSeek-V4-Flash`, `GPT-6-Luna`, `qwen3.8-flash`) — NOT an `auto:*` alias.
   Inside Hermes' fallback chain, `auto:reliable` / `auto:fast` are passed to the router as the
   literal model name and fail with **HTTP 400 "Invalid model name passed in model=auto:..."**, so
   the whole chain falls through to the next provider (observed: 400 ↔ axforge 402 loop). The
   `auto:*` profiles are only valid as direct curl/SDK request values, as delegation options, or as
   `auxiliary.compression` model values (a direct request — verified 200 with `provider:
   custom:freellmapi`, `model: auto:reliable`), not as model names wired into config.yaml
   `fallback_providers` chains.
5. Validate: `python3 -c "import yaml; yaml.safe_load(open(r'C:/Users/zerou/AppData/Local/hermes/config.yaml'))"`
   and test `curl -s http://127.0.0.1:31415/v1/chat/completions -H "Authorization: Bearer $KEY" ...` with `model: qwen3.8-27b`.

The LAN routers at `192.168.2.52:4000` (`hybrid-model`) and `:4001` (`ULTRA_FREE_LOCAL_FAST`)
are already valid fallback entries and answer 200; keep them below freellmapi.

## Endpoints

Base URL: `http://127.0.0.1:31415/v1` (OpenAI-compatible)

| Surface | Path | Status (measured) |
|---|---|---|
| Chat | `/v1/chat/completions` | works |
| Responses | `/v1/responses` | present |
| Messages | `/v1/messages` | works, Anthropic-shaped (`id,type,role,model,content,stop_reason`) |
| Embeddings | `/v1/embeddings` | **502 Bad Gateway — broken** |
| Models | `/v1/models` | 740 entries |

Auth header: `Authorization: Bearer <key>`. Without it the service returns **401** (69 B).

## g4f.dev — cloud second opinion (works when :31415 is asleep)

Endpoint `https://g4f.space/v1` (OpenAI-compatible), key = the line after `G4F.DEV_API_KEY` in dbpasses.txt.

Measured 2026-11-30: `"model":"gpt-4o-mini"` and `"gpt-4"` return **HTTP 402 Payment Required** (paid tier);
`"model":"auto"` works and served `particle-ai/particle-1:free`. So on the free tier always request `auto` —
do not assume OpenAI model names are served. `auto` also returns **HTTP 400 on long prompts** (measured), so
keep g4f asks short and route long prompts to `:31415`.

Built-in fallback: `scripts/ask.py` tries g4f `auto` first, then :31415 `auto:fast`, and prints which model
actually answered (`served=`). Use it for any quick second opinion.

Verified free model IDs on g4f.space (completion-tested): `srv_monk1pkz433a519ff2be:openrouter/free`
answers 200 with the free key; `auto` serves `particle-ai/particle-1:free`. So instead of only
`auto`, an explicit `:openrouter/free` id is a usable free route. Keep asks short (400 on long prompts).

**:31415 can accept TCP then drop the connection** (`RemoteDisconnected`) while warming up, or when
**duplicate `FreeLLMAPI` processes** are fighting (`Get-Process FreeLLMAPI` showing several PIDs).

**Probing from a shell: use Windows `curl.exe` via PowerShell, not bash's `curl`.** On this host the Hermes
bash shell (`terminal` and `subprocess.run(['bash', ...])`) resolves `curl` to a Linux build
(`/usr/bin/curl`, `x86_64-pc-linux-gnu`), so `127.0.0.1:31415` is a different loopback than the Windows
router and every request fails with curl exit 7 / HTTP 000 while external URLs still work. Probe local
Windows services with `powershell.exe -Command "curl.exe -s http://127.0.0.1:31415/livez"` (bare `curl` in
PowerShell is an alias for Invoke-WebRequest and rejects `-m`/`-o`), or through the LAN bind
(`http://192.168.2.32:31415`) which answers from either side. So a bash `curl` failure is NOT evidence the
router is down — confirm with the PowerShell probe (plus `Get-NetTCPConnection -State Listen -LocalPort 31415`
and `Get-Process FreeLLMAPI`) before concluding anything.

### Shadowed localhost — blank UI via a stolen loopback port (three causes)

The desktop app loads its UI from `http://127.0.0.1:<port>/`. If anything else holds that exact loopback port,
the window stalls on `ERR_EMPTY_RESPONSE` / a blank black screen and the app log shows
`electron: Failed to load URL http://127.0.0.1:31415/` while `curl 127.0.0.1:31415` hangs (HTTP 000). The LAN bind
(`http://192.168.2.32:31415`) still answers, because the server binds `0.0.0.0` and only the specific
`127.0.0.1` socket is taken.

The shadow is one of three things. Identify WHICH before acting: `netstat -ano | findstr :31415` (or
`Get-NetTCPConnection -LocalPort 31415 -State Listen`) and read the owner PID.

1. **Live process owner** (e.g. `Code.exe`) → the VS Code remote forward below.
2. **Owner PID that resolves to NO process (`Get-Process -Id <pid>` empty) — do NOT jump to "zombie".**
   Search for a live child carrying the forward first: `Get-CimInstance Win32_Process | Where-Object {
   $_.CommandLine -match '31415:127\.0\.0\.1:31415' }`. A daemonized `ssh -f -N -L
   31415:127.0.0.1:31415 <user>@<host>` exits its parent shell (hence the orphaned owner PID) but keeps the
   ssh child and its loopback socket alive — measured here with a stray tunnel to gx10
   (`eaguiar2015@gx10-c9b9.local`). Kill the ssh PID(s): the listener dies with the process, then confirm no
   scheduled task/cron/keeper recreates it, and restart the app.
3. Only when no ssh/forward child exists is it a **zombie loopback socket** left by an uncleanly-killed
   previous instance — it accepts TCP then closes with zero bytes, so every loopback request and the UI get
   an empty response while the `0.0.0.0` bind still serves the LAN. Fix: kill every `FreeLLMAPI` process,
   confirm the loopback listener is gone from netstat, then launch ONE fresh instance.

A healthy instance is verifiable without vision: a RENDERER child exists in the process list
(`--type=renderer` on the command line), the main window has a non-blank title, `GET /v1/models` without
a key answers **401** (auth works — not HTTP 000/empty), and `GET /` answers 200. Run these probes with `curl.exe`:
in PowerShell, bare `curl` resolves to `Invoke-WebRequest` and rejects `-m`/`-o`. A black window with a
responding-but-idle main process (CPU delta ~0 over seconds) that lacks a renderer child usually means the
renderer/GPU init failed — relaunch with `--disable-gpu` (that alone restored the renderer and the titled
window). If the port is free but still no renderer, stay on `--disable-gpu`.

When the owner is a live process, the usual culprit is **VS Code Remote-SSH port forwarding**: it mirrors a REMOTE listener (or an entry in the
persisted `remote.tunnels.toRestore` list, which it replays on every reconnect) onto Windows `127.0.0.1:<port>`.
It re-binds within seconds, so **killing the forwarder does not stick** — it respawns. Fix it at the source:

1. Identify the owner: `Get-NetTCPConnection -LocalPort 31415 -State Listen`; a `Code.exe` owner on `127.0.0.1`
   (alongside the app on `0.0.0.0`) confirms VS Code is the shadow.
2. Stop only that forward: VS Code **Ports** panel → right-click the row → **Stop Forwarding Port** (or the ⊗).
   Also set `remote.autoForwardPorts: false` and
   `remote.portsAttributes: {"31415": {"onAutoForward": "ignore"}}` (apply on next window reload). Relabeling or
   `ignore` alone does NOT stop an already-active forward.
3. Kill the respawn source: a Linux-side `ssh -f -N -L 127.0.0.1:31415:...` tunnel is often re-created by a
   crontab keep-alive — comment that line out and kill the tunnel, or VS Code keeps re-forwarding the port it exposes.
4. Restart the app so its window reloads the UI.

The router is shared fleet infrastructure — after resolving a black screen/outage, publish a retained COMS note
(notes/<date>/...) with the root cause and fix so other seats stop re-investigating.

**Do not "fix" it by changing the server port.** The SPA hard-codes its API at `127.0.0.1:<configured port>`, so moving
the server (e.g. to 31416) serves the HTML shell but renders a blank UI — its own API calls still target the old port.
The app must stay on its port and that port must be freed. `scripts/ask.py` already tries `127.0.0.1` then the LAN IP,
so API calls keep working during a shadow, but the desktop UI cannot. Full remedy + diagnosis commands:
`references/vscode-remote-port-shadow.md`.

If `/v1/chat/completions` hangs but the port listens, fall back to g4f `auto` rather than assuming the key is bad.
## Operational endpoints — read these before building any health probe

The router already exposes live health and quota state. Probing the wrong path and concluding "there is no
surface" produced a wrong upstream bug report on 2026-12-09: `/health`, `/api/health` and root `/providers`
are NOT the endpoints, and every unknown **root** path returns the SPA with `200 text/html`, so a status-only
check says "healthy" no matter what.

| Surface | Path | Auth | Returns |
|---|---|---|---|
| liveness | `GET /livez` | none | `{status, version, uptime_s, stored_keys_decryptable}` |
| readiness | `GET /readyz` | none | `{status, ready_upstreams}` |
| per-provider state | `GET /v1/providers` | unified key | `{providers:[{platform,name,status,keys}], counts}` — mounted **before** the proxy rate limiter |
| quota forecaster | `GET /v1/quota-forecast` | unified key | `{pools:[{platform,pool,used,remaining,limit,remaining_pct,reset_at,low_balance,seconds_until_reset,rate_per_min,estimated_exhaustion_at}]}` |
| live servability | `GET /v1/models?execution_status=ready` | unified key | models a request can serve RIGHT NOW; also `needsKey`, `exhausted` |
| dashboard API | `/api/*` | **session only** | `POST /api/auth/desktop-session` mints one (loopback gate); the unified key 401s here |

**`available` in `/v1/models` is catalog-level on purpose** (key exists, model not disabled) — it is NOT
live state. `execution_status` is the live filter. Do not file a bug saying `available` ignores quota.

**Pitfall — absence is not provable by a status code here.** `/v1/<unknown>` correctly returns
`404 application/json`, but `/health`, `/providers`, `/openapi.json` return the SPA `200 text/html`. A probe
that only reads the status code will "confirm" an endpoint that does not exist. When a surface seems missing:
(1) read `server/src/app.ts` for the mount path, (2) `server/src/routes/status.ts` for the handlers, (3) only
then conclude. Root-named guesses are usually wrong — the real routes live under `/v1`.

**Verify an apparent router defect against `server/src` before filing it upstream, and correct it in public if
you got it wrong.** DB columns invite confident wrong readings: `api_keys.status` is a key-VALIDITY rollup (it
can read `healthy` while `last_health_error` holds an inconclusive 429 note), and routing consults cooldowns and
`routableKeyIdsForModel()`, not that column — so "healthy on an inconclusive probe" is not by itself a bug.
Likewise a `provider_quota_state` row with `remaining_value = 0` and `notes = 'rate limited'` is a rate-limit
WINDOW observation (`source = 'error_body'`, confidence ~0.55), not a depleted credit balance; quoting those as
"N exhausted pools" is a misread. Before filing: read `server/src/app.ts` for mount paths,
`server/src/routes/status.ts` / `proxy.ts` for the handlers, and probe the real endpoints. If a filed issue turns
out wrong, close it with a `claimed | corrected | why` comment naming each error — never delete or silently edit
it, because a maintainer may already have spent time on it.

## Model routing — the two modes that matter

```python
import json, urllib.request
def call(model, prompt, timeout=120, max_tokens=200):
    KEY = open(r"C:\Users\zerou\diag\keys\freellm.key", encoding="utf-8").read().strip()
    body = {"model": model, "messages": [{"role":"user","content":prompt}],
            "max_tokens": max_tokens, "temperature": 0.0}
    req = urllib.request.Request("http://127.0.0.1:31415/v1/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Authorization":"Bearer "+KEY, "Content-Type":"application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.loads(r.read())
    return d["choices"][0]["message"]["content"], d.get("model")
```

| model string | measured behaviour |
|---|---|
| `auto` | walks the active chain; **12.3 s**; served `openrouter/free` |
| `auto:fast` | prioritises speed; **0.79 s**; served `gpt-oss-120b` |
| named, e.g. `deepseek-v4.1-flash-1017` | **0.32 s**, served the real model |
| named but busy, e.g. `gpt-oss-120b` | **HTTP 429** "All models rate-limited… cooldown ~24h" |
| named but upstream-broken, e.g. `qwen3.6-35b-a3b` | **HTTP 502** "All 2 routed attempts failed" |

**`auto:fast` is ~15× faster than `auto` and is the right default for panels.**

- **A bare model id does NOT select the provider you have in mind - the router ranks routes itself.** `deepseek-v4.1-flash` was served by `amazee.ai` even though the same name exists in APInex's catalog; the response `model`/`provider` fields are the only provenance. To target one provider's catalog, use its PREFIXED id (`free/<model>` for APInex's free catalog): `free/deepseek-v4.1-flash` succeeded while the bare id went elsewhere. Prefixed ids are not listed in `/v1/models` - pull the real ids from the provider's own public catalog endpoint (e.g. `apinex.bond/api/public/models`) and pass them verbatim.
- **A 502 on a prefixed id is usually a strict model-name check upstream, not a dead provider.** APInex integration (`server/src/providers/apinex.ts`) rejects a response whose `model` differs from the request, so `free/glm-5.3` 502s while `free/deepseek-v4.1-flash` answers. Probe a second id from the same provider before concluding the provider is down; `/v1/providers` showing `status: healthy, keys: 1` is consistent with one broken model id.

### Routing profiles — the router already ranks by reliability

Before building any fallback router of your own, read what the router already does:
`settings.routing_strategy` (measured `reliable`, weights `reliability 0.70 / speed 0.15 / intelligence 0.15`),
`settings.active_profile_id`, and `GET /api/fallback/routing` → `scores[]` with a live `reliability` per
`(modelId, platform)` (measured: 5,395 scored models). Profiles live in `profiles` + `profile_models`;
`auto` = the ACTIVE profile, `auto:<profile name>` = a named one.

- **The profile name is case- and space-sensitive.** `auto:Giant Context` resolves; `auto:giant-context` and
  `auto:giant_context` both return `400 Profile '…' not found`. Mirror the `profiles.name` column exactly.
- **`auto:fast` is a built-in latency alias, not a DB profile.** It has no row in `profiles`; it picks the
  fastest bound model at request time (observed: `nemotron-3.5-lightning-30b-a3b` at 0.4-0.6 s,
  `nemotron-3-nano-omni-30b-a3b-reasoning:free` at 0.4-1.5 s). Do not go looking for a `fast` profile to edit,
  and do not try to "add models" to it - speed ranking decides its pool.
- **Audit every profile for the same three defects before trusting it.** A profile can look full and
  enabled while a large share of its members cannot route:
  ```sql
  -- per profile: total, enabled, links to DISABLED catalogue rows, members with key_id NULL
  SELECT p.id, p.name,
    (SELECT count(*) FROM profile_models pm WHERE pm.profile_id=p.id),
    (SELECT count(*) FROM profile_models pm WHERE pm.profile_id=p.id AND pm.enabled=1),
    (SELECT count(*) FROM profile_models pm JOIN models m ON m.id=pm.model_db_id WHERE pm.profile_id=p.id AND m.enabled=0),
    (SELECT count(*) FROM profile_models pm JOIN models m ON m.id=pm.model_db_id WHERE pm.profile_id=p.id AND m.key_id IS NULL)
  FROM profiles p;
  ```
  Measured on this install: one profile had 15 dead links and 32 unbound members; the chain profiles had
  ~1,000 dead links each. Repair (back the DB up first): bind unbound rows to their platform's enabled key
  (`UPDATE models SET key_id=<k> WHERE id=<m>`), disable the dead member links
  (`UPDATE profile_models SET enabled=0 WHERE profile_id=? AND model_db_id IN (SELECT id FROM models WHERE enabled=0)`),
  then add usable large-context rows with `INSERT OR IGNORE`. Filter non-chat ids by name
  (rerank|embed|whisper|tts|asr|flux|image|video|moderation|clip) when selecting candidates.
  Verify after: one completion per profile (`auto:fast`, `auto:more`, `auto:reliable`, `auto:Giant Context`)
  reading the response `model` field - a profile that answers proves the chain still routes.
- **Pinning a model id disables all of that.** A request naming a concrete id gets no failover — if that
  backend is throttled or gone, every retry lands on the same dead route (measured: a pinned dead id failed
  three identical attempts while `auto` would have substituted on the first). Use `auto` / `auto:<profile>`
  for work that must not fail; pin only when model identity IS the point (benchmarks, A/B, cost accounting).
- **An id is only usable if it has ≥1 ENABLED catalogue row.** `SELECT count(*) FROM models WHERE model_id=?
  AND enabled=1` — zero means the "pin" points at a row the router will not route, and requests fall through to
  whatever relay still carries the name. When generating pins, validate every id this way and prefer ids with
  recent successes over ids that merely exist; a list built from capability probes alone ships dead pins
  (measured: 7 of 51 options pointed at ids with no enabled row, including one with an invented vendor prefix).
  The refresh procedure that keeps this current is in `references/route-selection-and-refresh.md`.

- **A grouped-route failure is not a router failure — probe the specific model id.**
  When a Hermes delegation option that aggregates routes (e.g. `fr-omni`,
  `fr-gem`, `fr-ds1017`-style groups) returns "All models exhausted" / 429,
  direct calls to the SAME router with a concrete model id still succeed. Grouped
  routes drain a shared pool of upstream free tiers; a named model hits its own
  pool. Before re-dispatching, curl the exact model id you intend to use
  (`qwen3.8-27b`, `deepseek-v4.1-flash-1017`, `gpt-6-luna`, `gemma-4-31b-it`,
  `DeepSeek-V4-Flash` — all verified HTTP 200 with the unified key) and route on
  one that answers.
- **Model ids are case-sensitive.** `GPT-6-Luna` (as listed in Hermes config
  models maps) returns HTTP 404 "not in the catalog" while `gpt-6-luna` answers
  200. Probe the exact string you will send, in the exact case; the catalog id
  casing is not guaranteed to match the accepted request casing.

### Unique provider/model per agent — swarm pattern

When running multiple subagents or parallel reviews and each must hit a **different** model/provider to avoid concurrency limits / rate-locking, use the following pattern:

1. **Dispatch with explicit model routing** — set `option: "localfree"` or `option: "try"` in the delegation to route through the local gx10 ollama backend (127.0.0.1:11434) instead of shared paid/proxy routes. This was the user's explicit focus: "try to make it so each agent has a completely unique provider /model hit."

2. **Verify distinct served models** — after each call, read the `served` field from the response. Each agent's `served` value should be logged and checked for uniqueness; if a duplicate is detected, re-dispatch that agent with a different model id (e.g. rotate through `deepseek-v4.1-flash-1017`, `glm-5.3-flash`, `gemini-3.5-flash-lite`, `gpt-oss-120b`, `agnes-3.0-flash`, `nvidia/nemotron-3-ultra-550b-a55b`).

3. **Why this matters** — the router's measured spread sample of 34 models returned only 7 that actually served (21%). Rate limits are per-model and sticky (a 429 can quote a ~24h cooldown). Running 6 agents on the same model risks immediate 429. The swarm pattern ensures:
   - No two agents share the same served model in a single batch
   - If one model 429s, only that agent is affected
   - The user's focus topic is satisfied: each agent has a truly unique provider/model hit

4. **Example dispatch constraint** (from the user's recent session):
   ```
   option: "localfree"  — routes via 127.0.0.1:11434 ollama, no DATABASE_URL needed
   option: "try"        — rotates to next available local model on 401/429
   ```

5. **Catalogue reality check** — advertised 740 models, but measured: only ~6 distinct backends actually serve answers. Request strings are not provenance; the `served` field IS. A comparison table whose rows are the strings you asked for may be comparing one backend with itself.

### Non-chat rows in the chat catalogue poison every failure statistic

`models` holds more than chat models, and the non-chat rows arrive ENABLED with tool flags set —
rerank / embed / whisper / asr / tts / flux / image / video / moderation ids all appear with
`enabled=1, supports_tools=1, context_window=NULL`. Anything that builds a pool from "enabled +
tool-capable + large ctx" pulls them in, calls them as chat, and gets a 400/404/503.

Measured cost of ignoring this: of 1,285 failures in 90 minutes, **906 were non-chat models called
as chat** (rerank-2.5 324, voyage/rerank-2.5 216, rerank-v3.5 159, and friends). That noise swamps
every judgement drawn from the failure table — dead-looking providers, "ran out of keys", a fleet
that looks worse than it is.

Two-step fix, both parts:

```sql
-- 1. take them out of the chat catalogue (this is also what makes pools clean)
UPDATE models SET enabled=0 WHERE enabled=1 AND lower(model_id) LIKE ANY OF
  ('%rerank%','%embed%','%whisper%','%tts%','%asr%','%flux%','%image%','%video%','%moderation%','%clip%');

-- 2. prune pairs that have proven themselves dead lately (per platform, not per id)
SELECT platform, model_id, count(*) n, sum(status='success') ok FROM requests
WHERE created_at > datetime('now','-6 hours') GROUP BY 1,2 HAVING ok=0 AND n>=5;
-- then UPDATE models SET enabled=0 WHERE platform=? AND model_id=? for each hit
```

Also filter by name inside any dispatch pool (rerank|embed|whisper|tts|asr|flux|image|video|
moderation|clip) — belt and braces, because new non-chat rows keep arriving with every catalogue sync.
Decision models (classifiers with their own endpoint, e.g. SubQ `snap`) are a fourth class: they answer
`400 does not support completions requests` by design, so that error means "wrong endpoint", not "dead
model" — see `references/model-health-and-attribution.md`.
When reading failure counts, bucket by error class FIRST and check how much of the total is
"does not support completions" before drawing any conclusion about the fleet.

## ALWAYS verify which model actually answered

**The `model` you request is not the model that serves it.** Measured: requesting
`claude-sonnet-4-5` returned an answer stamped **`Qwen3.6-27B`**, quickly and with no error.
The router silently substitutes when the named model is unavailable.

This is the same trap as a multi-chat pane label: record the `model` field from the
**response**, never assume your request string is provenance. A comparison table whose rows
are the strings you asked for may be comparing one backend with itself.

```python
txt, served = call("claude-sonnet-4-5", "hi")
# served == 'Qwen3.6-27B'  -> log THIS, not the request
```

## Catalogue shape (740 models advertised, ~21% answering)

Top families by count: `qwen3` 72, `mistral` 40, `llama` 39, `gemma` 38, `deepseek` 37,
`glm` 35, `gpt` 25, `huggingface` 24, `gemini` 23, `nemotron` 22, `command` 18.

**Advertising is not serving.** A measured spread sample of 34 models returned:

```
7 answered (21%)   rate_limited 20   disabled 6   HTTP502 1
```

**Capacity is a verified measurement, never a count from the catalogue.** Two numbers on this install
disagree by three orders of magnitude: `models` advertises `supports_tools=1` on 4,653 enabled rows,
while a forced tool-call probe gets real `tool_calls` from 2–4 distinct domains. Likewise "144 keys"
is breadth without redundancy — 99 of 100 platforms hold exactly one key — and the `remaining_value<=0`
rows people cite as "half the keys are exhausted" are mostly inference, not balances: measured 165 of 169
zero rows carried `source='error_body'` at confidence 0.55, and keys flagged zero served 903 requests in
20 minutes. Quote supply at the `(key, model)` level from live traffic, never from that table. Plan
dispatch width from a fresh forced probe; when someone asks why the router "ran out of keys", answer at the
`(key, model)` level — exhaustion is rare fleet-wide and routine per request. The supply-shape SQL and the
vendor-report structure are in `references/model-health-and-attribution.md`.

Models that actually served, and what served them:

| requested | secs | actually served by |
|---|---|---|
| `auto` | 0.66 | `Qwen3.5-9B` (varies run to run — saw `openrouter/free` earlier) |
| `kilo-auto` | 4.88 | `kilo-auto/free` |
| `free-router` | 1.80 | `openrouter/free` |
| `fusion` | 12.26 | `fusion` |
| `gemma-4-26b-a4b` | 3.92 | `gemma-4-26b-a4b` |
| `claude-sonnet-4-5` | 1.50 | **`nvidia/nemotron-3-ultra-550b-a55b:free`** |
| `claude-haiku-4-5` | 12.41 | **`kilo-auto/free`** |

**Neither Claude request was served by Claude** — both were substituted silently. Only
about **six distinct backends** stand behind all working answers.

`auto:fast` works but is **not listed in `/v1/models`**, so filter-by-catalogue checks
will wrongly report it missing. Treat it as a valid request value regardless.

Errors carry meaning and should not be retried blindly:

- `"Model '<id>' is disabled"` → a per-model switch, not a quota. Pick another id.
- `"N keys are paused by provider free limits"` → **fleet state**, not a per-key concurrency limit;
  there is no concurrency limiter in this router, so do not tune pacing against it as if there were.
- `"All models exhausted: N routes checked (N model lacks tool-calling)"` → the requested token's
  model family has no eligible route; probe a concrete id that advertises tool support.
- `"Every routed provider reports the model as not found or removed upstream"` → stale catalogue
  entry, not a bad key.
- `"All models rate-limited after 1 attempt"` / `"~24h cooldown"` → dead for the day.
- `"All 20 routed attempt(s) failed with upstream provider errors (out_of_credits ×18, forbidden ×1, provider_bad_request ×1)"` → the router caps attempts per request at 20 (a code default, not a row in `settings`), then reports the whole trail. Read the counts before touching the request: a trail dominated by `out_of_credits` is exhausted credits/quotas across the routed providers, not a bad request shape, so rotating to another model or a genuinely free model is the fix and rewriting the prompt is not. The `Last error:` line is the authoritative one (e.g. 402 "Model calls need prepaid credit").
- **Open the router DB read-only while the app holds it:** `sqlite3.connect("file:<path>?mode=ro", uri=True)` never takes a write lock, so a diagnostic query cannot block or crash the desktop app. `rate_limit_cooldowns.source='credit'` on the newest rows dates a credit-exhaustion burst; `api_keys` rows are 176 on this install with the key material encrypted, so quote `platform`/`label`/`status` counts only.
- `"No candidate model has a configured, usable ..."` (HTTP 503) → that provider has no
  usable route at all; it is not a transient failure.
- `claude-*` and other brand names are frequently served by a cheap substitute, so a
  successful call is not evidence that the branded model ran.

Model lifecycle, per-key/per-model attribution, and the repair rules for our own janitor/pacer
live in `references/model-health-and-attribution.md` — read it before declaring a model dead,
before pruning cooldown rows, or before quoting an "N keys are paused" figure as a verdict. It also
carries the supply-shape SQL (why "we have a big provider list" is not redundancy) and the report
structure that gets vendor action: reproduce + mechanism, before/after table, a fixability split
(ours vs theirs), one write-up per item with a sketch and an acceptance test, and an explicit list
of what is our client's business alone.

The Keys tab's `10 of 102 providers configured` list is **mostly not chat providers**:
`Parallel` and `Keenable` are explicitly SEARCH ("never for chat"), and `HAL-X`,
`AI SENSE`, `classifier.dev`, `Tanod`, `OVH`, `AI Horde`, `KiosAPI` are decision/keyless
endpoints with no chat model ids in the catalogue. None of them appear in `/v1/models`
by name. Only `Kilo Gateway` surfaces a chat model (`kilo-auto`),


## Giant-context aggregation (2026-12-05)

Custom profile `Giant Context` (profiles id=9) aggregates 10 verified 1M+ context models, all bound to keys and router-verified 200: gemini-3.5-flash-lite / -3.1-flash-lite / -2.5-flash / -3.6 Flash / -3.5 Flash / -3.1 Flash-Lite / -2.5 Flash-Lite / glm-5.3-flash / DeepSeek-V4-Flash / deepseek-v4-pro / gpt-6-luna (6+5 models). Also `nvidia/nemotron-3.5-lightning:free`, `nvidia/nemotron-3-ultra-550b-a55b`, `XingChenAGI/Xing4.1-Preview`. Profile = `profiles` row (type='custom') + `profile_models` links (profile_id→model_db_id, priority, enabled). Google/openrouter/nvidia catalog rows had key_id=NULL (unbound → unreliable routing); bind them to the correct key before adding to a profile.

Removed Qwen3.8-27B (262K/209715 ctx) from profile as requested — replaced with glm-5.3-flash (1.31M), deepseek-v4-pro (1M), gpt-6-luna (1.05M) all from Puter/Apinex key 133.

Router uses `auto:giant context` alias (Hermes model) which serves the profile via the unified key. The alias resolves to the profile's member round-robin under the hood.

DB write pitfall: a leaked sqlite3 connection in the persistent kernel holds a WRITE lock and `database is locked` persists across retries. Close/GC any earlier `con` before writing; use `isolation_level=None` (autocommit) + `PRAGMA busy_timeout=20000`. The desktop app holds the DB open; reads are always fine.

All members verified 200 ALIVE through router; all context ≥512K tokens confirmed via 400K-token input test. Profile now holds 84 members (10 originally wired + 74 added from a bulk fan-out: 163 catalog candidates at ≥1M ctx were chunked across 6 parallel subagents, each returning one `OK|model|served=...|status=200` / `FAIL|...` line per candidate; winners were deduped and attached via `INSERT OR IGNORE INTO profile_models`). The router exposes the profile as `auto:giant context` (a routable model id, advertised in /v1/models).

## No-RPM large-context tier (2026-12-05) — verified working

Four models serve 1M+ context with **no published RPM limit** (monthly/weekly capacity only). These are the ceiling for sustained large-context work:

| Model | Providers | Capacity | Score | Notes |
|---|---|---|---|---|
| `qwen3.8-27b` | 17 | 6.0M/mo | 0.890 | Vision + Tools |
| `qwen3.8-flash` | 7 | $0.25/wk | 0.788 | Vision + Tools |
| `gpt-6-luna` | 8 | 4.0M/mo | 0.676 | Tools |
| `deepseek-v4.1-flash-1017` | 8 | 1.0M/mo | 0.767 | Vision + Tools |

**GLM-5.3-flash** scores 0.908 (1.31M ctx, no RPM) but all 13 providers are on cooldown — transient, retry after reset (~27-33s from pinned check).

### Provider pinning syntax (critical)

Only `custom:model#endpoint` pins **exactly one route**. Short/prefixed forms (`glm-5.3-flash`, `silvr:glm-5.3`, `unorouter:glm-5.3:free`) hit the unified 13-provider failover and inherit the cooldown. To probe a single provider for GLM-5.3:

```bash
curl -X POST http://127.0.0.1:31415/v1/chat/completions \
  -H "Authorization: Bearer $KEY" -H "Content-Type: application/json" \
  -d '{"model": "custom:glm-5.3-flash#api.hyperbolic.ai-inference-v1", "messages": [{"role":"user","content":"hi"}], "max_tokens": 16}'
```

Confirmed working pinned endpoints for GLM-5.3 (all on cooldown at test time):
- `dashscope-intl.aliyuncs.com-compatible-mode-v1`
- `api.b.ai-v1`
- `tokenharbor.ai-v1`
- `api.hyperbolic.ai-inference-v1`

### Dashboard no-RPM candidates that FAILED (provider bad request)

The router dashboard lists these as no-RPM / 1M ctx, but live probe returned **provider bad request** for all four — their no-RPM status is UNCONFIRMED:

- `minimax-m2.7`
- `gpt-5.6-luna`
- `gemini-4-hydrogen`
- `claude-haiku-5.5`

Re-probe when providers recover; do not add to no-RPM tier until verified.

### RPM-limited working models (use sparingly for large context)

| Model | RPM | RPD | Context | Notes |
|---|---|---|---|---|
| `nemotron-3-ultra-550b-a55b` | 40 | — | 1M+ | Clean responses |
| `nemotron-3.5-lightning-30b-a3b` | 40 | — | 1M+ | |
| `qwen3.7-flash` | 10 | 2/50 | 1M+ | |
| `nemotron-3.5-super-vl` | unpublished | — | 1M+ | Clean responses, vision |
| `nemotron-3.5-lightning` | 20 | 3/50 | 1M+ | Returns thinking text |

### `auto:fast` caveat

`auto:fast` is ~15× faster than `auto` (0.79s vs 12.3s) and is the right default for panels, **but it is not listed in `/v1/models`**. Filter-by-catalogue checks will wrongly report it missing. Treat it as a valid request value regardless.

- **A harvested key is a hypothesis until its provider accepts it.** Bulk key harvests produce
  confident-looking garbage: one clipboard pass produced six keys for six different providers
  that were all the same foreign key. Verify every key against its own API and discard on
  failure rather than storing and hoping.
- **Report dead keys as dead, not as configured.** Adding a row for an exhausted account
  (`$45 limit, $45.25 spent`) or a 412-suspended account makes the provider count look better
  and the router work worse. State the limit next to the key.
- **Never pad a provider count with unverified entries.** When asked for "more," the honest
  answer is sometimes "this tool failed and here is why" — a fabricated success costs the user
  a debugging session later.
- **A dead model id produces a false negative on a perfectly good key.** Aggregator catalogues
  are largely decommissioned: one provider lists 1,526 models where most 404 or 401 per-model.
  Testing the first N ids and concluding "no chat model accepted" under-reports working
  providers — a key that failed a naive `models[:5]` sample (
  `aimlapi`, `deepseek`, `groq`) answered fine on the right id. Filter ids to chat-shaped names
  (drop `embed|whisper|tts|image|rerank|moderation|ocr`) and try more than one before judging.
  State the model id alongside any "works" claim, because the key alone does not determine it.
- **For a truthful "which providers actually work" answer, read the app's own usage tables**
  rather than probing each provider from outside. `request_attempts`, `rate_limit_usage`,
  `provider_quota_state` and `rate_limit_cooldowns` record what the router really got back.
  A configured-platform count from the UI says nothing about service.
- **Trace a 402 insufficient-balance burst in the router's own DB, not by probing.** Login
  walls and screenshot errors look alike; the DB names the culprit. In the live DB
  (`%APPDATA%\FreeLLMAPI\freeapi.db`) run `SELECT platform, count(*), max(created_at) FROM
  requests WHERE error LIKE '%402%' GROUP BY platform` and, for per-attempt detail,
  `SELECT request_id, platform, model_id, error_summary, key_label FROM request_attempts
  WHERE error_summary LIKE '%402%' OR error_summary LIKE '%nsufficient%' ORDER BY id DESC`.
  `out_of_credits` outcomes mean the account is exhausted, not misconfigured; group by
  platform to see the whole exhausted set (one dead key hides others). Use the live DB — a
  copied `diag/dbcopy/freeapi.db` goes stale and misses the current burst.
- **Rate limits are per-model and sticky.** A 429 can quote a **~24h cooldown**, so a failed
  model is not retryable today. Rotate to another id rather than retrying in a loop.
- **Embeddings are broken (502).** Do not plan retrieval work on this service; use another
  backend for vectors.
- **`max_tokens` too low truncates reasoning models mid-thought** — a model that emits a
  visible chain-of-thought needs headroom, or the answer is just the preamble.
- **The service is a Windows process named `FreeLLMAPI`.** Check it with
  `Get-NetTCPConnection -State Listen -LocalPort 31415`. If it is down, restart it via its
  desktop launcher — `C:\Users\zerou\Desktop\FreeLLMAPI.lnk` (the user keeps this shortcut
  current; use it instead of hunting for the exe). Do not assume the key is bad.
- **401 means missing/wrong header, not a down service.** Distinguish 401 (auth) from a
  connection refused (service down) before debugging credentials.
- **Cloudflare-guarded providers need a browser User-Agent.** Some gateways (measured: INFRON
  `llm.onerouter.pro`) answer **403 error 1010** to urllib's default UA and 200 once you send a
  real Chrome UA. Probe unknown providers with `User-Agent: Mozilla/5.0 … Chrome/…` from the start.
- **A valid key is not a working free tier — check the balance endpoint first.** INFRON free
  models returned 429 "requires Team balance > $4.99" because the account sat at $0, even though
  the key listed models fine. Apinex free `free/*` models 402 until a $7 top-up unlocks the
  25M daily-token quota, and that quota additionally needs a daily dashboard check-in (no API
  endpoint exists). Before wiring `:free` models, read the account's balance/credits/subscription
  endpoint; if the gate is unmet (balance, subscription, or a mandatory manual check-in), report
  the blocker instead of wiring rows that 429/402.
- **A $0/$0 price card is real, but the ACCOUNT gate is checked first — and `running:false` hides it.** Measured:
  Together AI lists 98 chat models at input=$0/output=$0; before any balance existed every completion
  returned 402 `credit_limit`, and after a minimum credit purchase the same $0 model
  (`Prism-ML/Ternary-Bonsai-27B`, 262K ctx) served real completions *and* native `tool_calls`. So read
  `models[].pricing.{input,output}` AND `models[].running` — a $0 model with `running:false` is advertised,
  not in service — then judge the provider by one real completion (`max_tokens: 8`), never by the price card
  or a `/models` 200. **Price is a field, not a name:** filtering ids for `free` / `:free` and finding none does
  NOT mean the provider has no free tier (measured: that test concluded "no free models" while 98 of 182 chat
  models carried `pricing.input == 0`; the reverse also happens — a `:free` slug that 404s because the model is
  paid-only). Query the pricing fields, then probe. A funded account can still 402 intermittently on a $0
  endpoint (measured ~40% of calls, returning in 0.1 s) — retry, and report it rather than calling the key dead.
- **A 200 with empty `content` on a reasoning model is a token-budget artefact, not a model failure.**
  `finish_reason=length` with `usage.completion_tokens_details.reasoning_tokens` equal to `max_tokens` means
  the whole budget went to hidden reasoning. Give such a model ≥900 `max_tokens` before judging it; measured
  one that returned `''` at 200 tokens and a correct `READY` at 900.
- **Key prefixes do not identify the product — confirm the docs URL.** A `pk_` key looks the
  same for Pearch.ai (people-search API), Perch AI (closed chat gateway), and Packet.ai.
  When a key is provided for a named product, hit that product's own documented endpoint before
  wiring; a 401 there means it is a lookalike's key or wrong account. Don't spend a session
  wiring a key into the wrong product.
- **Wiring a model id does not guarantee your provider serves it — model names collide across
  platforms.** Many providers serve the same normalized id (`DeepSeek-V4-Flash`, `Qwen3.8-27B`,
  `Gemma-4-31B-IT`). The router routes the REQUESTED id to whichever enabled platform ranks best,
  which is often not the one you just wired — a "successful" completion can be served by a
  completely different provider. Verify an integration by (1) testing the provider directly
  (its own base URL, `Authorization: Bearer <provider key>`), then (2) calling through the router
  and reading the response `model` field + the provider's own log/health to confirm which upstream
  served. If it routes elsewhere, you either need a unique model id or must accept router-level
  load-balancing. Platform-prefixed request ids (`radeon/DeepSeek-V4-Flash`) are NOT supported
  (404).
- **Catalog-sourced model rows arrive with `key_id` NULL — bind them or they fall through.**
  When a platform already has `source='catalog'` model rows (created at app install) and you add
  its key, an INSERT-or-skip loop will skip those rows, leaving them unbound — the router then
  routes those names to other providers. After writing the key, ALSO `UPDATE models SET key_id=<k>
  WHERE platform='<p>' AND (key_id IS NULL OR key_id != <k>)` so every row is bound.
- **The key row's `status`/`enabled` can flip back on its own — a catalogue platform's validator may be for a DIFFERENT product than your key.** The app re-validates keys in the background and marks a row `invalid`/disabled if its own health check disagrees. The check is product-specific per platform: e.g. the `radeon` platform's validator expects a China Radeon-Cloud `rc-` key against `developer.amd.com.cn`, so a perfectly valid AMD **Token Lab** `tl-` key registered under that platform is rejected (HTTP 401 "Invalid Bearer" on the platform validator) even though it answers 200 against `api.tokenlab.amd.com`. Fix: register OpenAI-compatible keys for services that live on a different host than the catalogue platform's documented one as `platform='custom'` (generic `/models` health check) — never under the catalogue platform id — and delete the stale platform row so the dashboard stops flagging it. After wiring, re-query `api_keys` and confirm a completion through the router before declaring it done.
- **A 404 "decommissioned" on an endpoint you used before often means the provider relocated its API, not that it died.** Check the provider's current docs for a new base URL before declaring it dead. Measured: Hyperbolic moved `api.hyperbolic.xyz/v1` → `api.hyperbolic.ai/inference/v1`, changed key format to `sk_live_`, and moved inference behind a paid plan (403 `inference_requires_pro`). The old key format 401s on the new host — a failed probe against the stale URL is not a verdict on the provider.
- **A multi-model test batch cannot attribute balance changes to one model — isolate to verify a "free" claim.** When an account hosts both free and billed models, a balance drop after a batch proves nothing about the free one. Re-test the candidate ALONE (one call, short prompt) and compare the balance before/after, plus read the price card for a literal $0/K. Measured: Xing4.1-Preview showed $0.000000/K and stayed at $0; the $0.0007 drop came from the other 5 billed models in the same batch.
- **The enforced token budget is the Models-page "Monthly token budget" header — never a sum of the DB's `monthly_token_budget` column.** Those values are human-readable catalog ranges/placeholders (`~3M`, `~18-45M`, `free · 50 req/day`) that do NOT represent granted quotas; summing midpoints wildly overstates the real ledger (measured: DB-derived 78.5B vs. dashboard's actual 1.3B, of which 890M used / ~422M remaining). When asked "how many tokens do we have", quote the dashboard header (the quota-listed model subset), and note the long tail of "+N with no published quota" models draws on separate upstream provider pools, not that ledger.
- **A billing error is not an auth error: read the error `code`, not the HTTP status.** `400` with `Arrearage` (overdue payment) or `BudgetLimitExceeded` (a configured spend cap is used up) means the key authenticated and every model is blocked at the account level — probing more model ids just repeats the same block, and `GET /models` still returns 200 because listing is free. `api_keys.status` can keep saying `healthy` for the same reason (the router's health check only hits the free listing endpoint), so treat a key as unusable when completions 400 with a billing code regardless of the UI status. To answer "were we charged for this key", aggregate the router's own ledger instead of guessing: `SELECT status, count(*), sum(input_tokens), sum(output_tokens), min(created_at), max(created_at) FROM requests WHERE key_id=<k> GROUP BY status` plus `SELECT * FROM key_monthly_usage WHERE key_id=<k>`; successful rows with large token sums are billable usage, and the last `success` before the error streak dates the cutoff. Free-tier quota does NOT lift an account-level block: models showing ~1M remaining free quota still 400 `Arrearage`, so do not retry more model ids hoping free quota routes around it. Failed calls are not billed (no `usage` block in the response = nothing charged), so "are we being charged" is answered from the ledger and the error codes, never from re-probing.

## Vision image requests (when the built-in vision API is down)

The router serves multimodal chat through the same OpenAI-compatible endpoint: send the
image as a base64 data URL in `content` next to the text part. Full recipe and measured
working/failing model ids: `references/vision.md`.

Measured facts:
- Request shape: `messages: [{role:"user", content:[{type:"text",text:"..."},{type:"image_url", image_url:{url:"data:image/png;base64,..."}}]}]`.
- Verified serving vision models: `qwen3.8-27b` (served `qwen/qwen3.8-27b`) and
  `deepseek-v4.1-flash-1017` (served same id) both answered correctly on screenshots.
- Vision quota is SEPARATE from text quota: `glm-5.3-flash` returned HTTP 429
  `vision_quota_exhausted` / cooldown (~12 min soonest reset) while the text routes stayed
  up. When a vision id 429s, rotate to another vision-capable id — do not retry the same one.
- Always read the response `model` field: a requested id may be served by a different
  upstream (same rule as text).

## Outbound proxy (UI has a panel; verify before trusting it)

Settings → Outbound proxy exposes: master toggle, **Mode** (`forward`), **Proxy URL**
(e.g. `socks5://127.0.0.1:1080`), **Test**, **Save**, and per-provider **Route via proxy**
toggles (HAL-X, classifier.dev, Kilo Gateway, AI Horde, AI SENSE, Tanod, OVH).

`PROXY_URL` environment variable is documented to **take precedence** over the UI value;
blank disables.

The Test button reports a round trip to a *destination* (e.g. `Proxy works — 204 ms round trip
api.kilo.ai`). **That proves the destination is reachable, not that your LLM calls are being
routed through the proxy** — a direct connection also reaches `api.kilo.ai`. Treat Test as a
liveness check for the proxy endpoint, not as proof of routing.

Worth testing the proxy only when **credits or per-IP quotas are exhausted**, since most
free tiers enforce limits per egress IP: routing out through a proxy changes which IP the
provider sees. Note the master toggle being ON while every per-provider toggle is OFF is an
ambiguity the source must settle — read the code, do not infer from the toggle positions.

## Wiring a provider into the LAN LiteLLM routers (:4000/:4001)

The LAN routers at `192.168.2.52:4000` (`hybrid-model`) and `:4001` are LiteLLM proxies, not
FreeLLMAPI — they take a `litellm_config.yaml`, not the app's DB. To add a verified free provider
end-to-end:

1. **Verify the candidate first** (completion, not catalogue — see the free-model rules above);
   only wire PASS results.
2. **Export the key in the launcher** `tools/start_litellm_proxy.sh` with the same `parse_key`
   pattern the other providers use (it reads `dbpasses.txt` by label, e.g.
   `parse_key "G4F.DEV_API_KEY" G4F_API_KEY`). The config references `os.environ/KEY`, so a key
   that is not exported resolves empty at runtime.
3. **Add the model entry AND a fallback-chain line** to `litellm_config.yaml`: a model entry that
   exists only in `model_list` is unreachable unless some group's fallback chain points at it
   (append the new group name to an existing chain, and add a `- <newgroup>:` line for it). Only
   then does the router ever route to it.
4. **Restart the unit**: `systemctl --user restart litellm-4000.service`, then verify in order:
   `curl localhost:4000/health/liveliness` = 200; the new group appears in `/v1/models`; a
   completion on the new group returns content; AND a control group (`free-mode`, `free-mode-large`)
   still answers — proving the chain edit did not break existing routing.

### Two ways a LAN router unit comes up dead (and their fixes)

The **keys a LAN router actually boots are the env vars of its running process**, not the
labels in dbpasses.txt — the launcher `parse_key` exports them per start, so a stale
`export` in `start_litellm_proxy.sh` (or an old process that never restarted) keeps serving a
dead key even after dbpasses.txt is updated. To see what is really loaded: find the pid
(`ps aux | grep litellm`), then `tr '\0' '\n' < /proc/<pid>/environ | grep -E 'KEY|TOKEN'`
— this revealed the dead `TOGETHER_API_KEY=tgp_v1_vVsl…` still exported while the fresh
DEC52026 key sat only in dbpasses.txt. Cross-check this against the file before declaring a
key "wired". (An old process is also why the router keeps 401ing even though the dbpasses.txt
row was updated — the env is the source of truth, and a restart is required.)

A unit that reports `inactive (dead)` after `systemctl --user start`/`restart` is usually one of these two,
and each has a specific fix:

- **Master-key boot refusal.** Newer LiteLLM refuses to start at all with
  `UnsafeMasterKeyError: no master key is set ... every request would be accepted without authentication`
  (exit status 3/NOTIMPLEMENTED) unless `general_settings.master_key` or the `LITELLM_MASTER_KEY`
  env var is set. The fix is a systemd drop-in, not an edit to the launcher:
  `~/.config/systemd/user/litellm-4000.service.d/10-master-key.conf` containing
  `[Service]` + `Environment=LITELLM_MASTER_KEY=sk-$(openssl rand -hex 32)`, then
  `systemctl --user daemon-reload && systemctl --user restart litellm-4000.service`.
  Note a *sibling* router (e.g. :4001) may keep working during this because it runs an older venv
  without the check — the asymmetry is expected, not a config bug. After starting, the port now
  requires the master key: `/v1/models` and completions return 401 without the `Authorization: Bearer
  <key>` header (that 401 is auth working, not a broken router).
- **Duplicate-guard false positive.** The launcher `tools/start_litellm_proxy.sh` guards with
  `pgrep -f "litellm --config"`, which matches ANY litellm process — including a healthy sibling
  router on another port. So starting one router prints "already running; skipping restart" and exits
  0 while its port stays dead, and the `systemctl` unit shows `inactive` with a successful exit code
  (the launcher deliberately exits 0 on the guard). The guard was fixed to be port-aware
  (`ss -ltn | grep ":${PORT} "`). If a unit "won't start" but journalctl shows the launcher exited 0
  with "already running", check the guard matches a sibling, not this port.

Diagnose in this order: `systemctl --user status litellm-4000.service` → `journalctl --user -u
litellm-4000.service -n 25` → the launcher log `tail /tmp/litellm_proxy.log` (the real Python traceback
lands there, including the master-key refusal).

### Reconciling dead keys across dbpasses.txt and the router env

When asked to "swap dead keys / append unique working keys between dbpasses.txt and FreeLLMAPI",
the router's truth is the env of its running process — regenerated from `~/dbpasses.txt` at every
start (`litellm_dynamic_models.py` → `export_env.py` → `~/.config/freellm/proxy.env` → sourced by the
unit), with the label→env-var map living in the launcher's `parse_key` lines. Procedure:

1. Read the running env (`tr '\0' '\n' < /proc/<pid>/environ | grep -E 'KEY|TOKEN'`) and the current
   `proxy.env`; then read the dbpasses.txt value for each `parse_key` label.
2. Probe every candidate LIVE against its own endpoint — never reuse a prior verdict (a key that
   402'd last week can be 200 today after a top-up; a blocked 403 xAI key is a different state from
   a 401 invalid key).
3. Per provider: a working key present in only one source gets appended to the other (append-only
   `cat >>` blocks, per the vault rules). A dead key in one source and a working one in the other
   means replacing the dead value **in dbpasses.txt** — the source of truth — never by editing
   `proxy.env` directly, since it is regenerated.
4. Then restart the unit (`systemctl --user restart freellm-proxy.service` runs the ExecStartPre
   regeneration), re-read `/proc/<pid>/environ`, and probe the router to confirm the new key is
   actually loaded — env changes only take effect on restart.

Pitfall: a multi-line Python/config edit sent through `ssh '...'` with embedded quotes gets mangled
(heredoc quoting eats backslashes/quotes). Write the edit script locally with `write_file`, `scp`
it, and run it on the remote — never inline a complex edit through an ssh heredoc.

Pitfall: **the launcher's `parse_key` label must match the label currently in dbpasses.txt.** If you
rename a label in the file (e.g. `TOGETHER AI API KEY:` → `TOGETHER API KEY- DEC52026`) without
updating the matching `parse_key "..."` line in `tools/start_litellm_proxy.sh`, `export_env.py`
prints `referenced but unresolved` for that env var and it simply goes missing from `proxy.env` —
the router then boots without that provider's key even though dbpasses.txt holds a fresh one. After
any label rename, update the `parse_key` line and re-run `export_env.py` before restarting.

Pitfall: a provider whose account is suspended at the account level (Fireworks 412 `CREDIT_DEPLETED`,
xAI 403 `team has used all available credit`) will fail for EVERY key, including brand-new ones —
probe one key, see the account-level error, and report it as an account/billing problem, not a key
problem. Do not rotate keys against an account-level block.

## Paid subscriptions are usually NOT routable — probe before believing

"I pay for Copilot / Grok / Cursor / OpenAI" is a recurring ask with a measured answer: **Copilot and
Cursor expose no API at all** (PAT → 400 "Personal Access Tokens are not supported", CLI OAuth token →
403 ToS block, Cursor has no endpoint), **OpenAI has no free tier** and its service-account keys are
org+project scoped (read `openai-organization` / `openai-project` from the response headers), and **xAI
only works from a console.x.ai key**. Also: `models.github.ai` returns `200 text/plain "OK"` for every
path and IP, so a 200 there proves nothing. Full verdict table, the two traps, and where free capacity
actually lives (15 of 464 OpenRouter models): `references/paid-provider-credit-verdicts.md`.

## Harvesting provider API keys — mine credential files FIRST

Before opening a browser, **search the user's existing credential stores.** Signing up
site-by-site produced zero working keys in a full pass; parsing one credential archive
yielded 26 working providers across 42 platforms in a single run. The archive already
holds accounts the user forgot about.

Sources worth scanning, in order: the user's `dbpasses.txt`-style archive, other servers
reachable over SSH, password-manager exports, old notes files.

### Parser rules for a hand-maintained credential file

These three bugs each silently dropped or corrupted real keys:

- **Strip inline trailing comments.** Values carry notes like
  `AIza… # works native, quota fluctuates`. Splitting on whitespace rejects the key.
  Strip `\s+#`, `\s+//`, `\s+;` before validating.
- **Never take the label line as the value.** Hand-edited files put
  `PROVIDER_API_KEY:` on one line and the secret on the next. Strip trailing `:` from
  candidates and prefer the line that matches the provider's key format (`cohere_…`,
  `sk-ant-…`) over the line that merely names it.
- **Match labels exactly after stripping, longest label first.** Hand-edited files leave
  trailing colons/spaces, and naive `startswith` matching grabs the WRONG key when one label is a
  prefix of another (measured: `TOGETHER AI API KEY` matched `TOGETHER AI API KEY ALT`).
  Normalize both sides (`strip().rstrip(':')`), iterate wanted labels in descending length order,
  compare with equality, then take the next non-empty non-label line as the value.
- **Never guess label text from memory — read the live file's actual label first.** Hand-edited
  labels carry trailing suffix tokens (`_OPENROUTER`, dates like `(BRAND NEW UNDER DEC 5 2026)`)
  and spacing you will not reproduce from memory; a substring search that "looks right"
  (`'OPEN R OUTER…'` vs the real `'OPEN ROUTER…'`) silently returns None and misleads you into
  thinking a key is absent. Before writing a matcher, print the exact label line
  (`grep -nE '…' ~/dbpasses.txt` or `od -c`) and copy the string verbatim — including any suffix
  token after the arrow/keyword.
- **Loosen the shape check, then verify live.** A strict prefix allowlist misses valid
  keys; a generic `^[A-Za-z0-9._\-]{20,}$` plus a real API call is both permissive and safe.
- **A value containing `...` is a redacted placeholder, not a key — skip it and say so.**
  Hand-maintained vaults truncate secrets (`sk-oF0...lQDA`, `sk-mco...dz6p`) when the real
  value is not present. Treating the literal `...` string as a key and "testing" it yields
  fake 401/403 verdicts that bury the true state; a harness must detect `...` in the candidate
  and mark the provider UNTESTABLE (needs real key) rather than failed. Never report a
  placeholder as "tested and dead" — that readback chases ghost providers.
- **On aggregators, free models wear the word `free` in their id — enumerate `/models` and
  filter for it before testing.** Routers like g4f.space (161 models, 35 `free`) and
  OpenRouter (459 models, 11 `:free`) carry usable free tiers that a head-of-list sample
  never reaches; `meta-llama/...:free` and `srv_...:openrouter/free` answered 200 while
  naive `models[:5]` picks 404/402. Filter ids by `free` (case-insensitive) and completion-test
  several of those, and record the working model id next to the provider claim.

### Always test the operation you will actually use

**`GET /v1/models` is not proof a key works, and not proof a provider is keyless.**
Ten providers returned full model lists with **no auth header at all** and then returned
**401 on `POST /v1/chat/completions`**. Public model listings are common; completions are
authenticated. Verify with a real completion (`max_tokens: 8`, expect a reply), never with
the catalogue alone.

The mirror-image error: a key that 401s on `/v1/models` may still be valid — Anthropic
`sk-ant-` keys answer `/v1/messages`, and an exhausted account returns **400**
("credit balance too low"), not 401. Match the endpoint to the auth scheme before declaring
a key dead.

**A chat probe is the wrong validity check when a provider catalogs models per account.**
ByteZ's fresh/free key authenticates but serves zero models — every documented quickstart id
(`Qwen/Qwen3-4B`, `google/gemma-3-4b-it`) returns 404 "Model does not exist" because only
models explicitly added to the account's catalog are servable. A chat probe misreads that 404
as a bad key; validate against the auth-only, model-independent `GET /models/v2/list/tasks`
(200 = valid, 401 = invalid) instead. An empty `/models` response is not a dead key.
ByteZ's list endpoints diverge from the docs: `GET /models/v2/list/models?task=chat` returns
500 `Expected parameter(s): modelId` (docs' task filter is stale), only exact `modelId` queries
answer (200 with empty `output` for ids not in the account catalog), and the OpenAI-compat
`GET /models/v2/openai/v1/models` route 404s — use `list/tasks` for the health check, not any
of those.

**A 200 is not a model list — parse the body.** Zhipu's `/v1/models` returns **HTTP 200 with a
marketing HTML page**. A cheaper-looking variant costs more time: some hosts answer
`200 text/plain "OK"` to **every** path and method (measured: `models.github.ai`, including via a fresh
public IP with `curl --resolve`). If `/models`, `/chat/completions` and a nonsense path all return the same
`OK`, you are talking to an edge stub, not a provider — mark the host dead instead of trying more key formats. Any check that only reads the status code marks it configured. Require
the body to parse as JSON and yield model objects that actually carry `id`:

```python
d = json.loads(body)
models = d.get("data") or d.get("models") or []
if not isinstance(models, list) or not [m for m in models if isinstance(m, dict) and m.get("id")]:
    raise ValueError("200 but not a model list")
```

**Gemini keys authenticate via the `x-goog-api-key` header — a `?key=` query param yields a misleading 401** ("API keys are not supported by this API") that reads like a dead key. Probe Gemini with the header; treat the query-param 401 as a transport error, not a verdict.

- **A guessed `api.<name>.ai` subdomain failing DNS is not evidence the provider is dead.**
Real endpoints diverge from the obvious pattern — `speka.me`, `silvrai.net`,
`aiapi-pro.com`, `composite.lucidity.sh`, `septorlabs.com`, `api.router9.com`,
`api.getwaterfall.org`. Several were written off as DEAD by a wrong-subdomain probe and
later found live. The provider's own docs page or a 401 body naming the host is the source
of truth. Verified working URLs are in `references/provider-endpoints.md`.
- **Moonshot/Kimi platform-console keys answer on `api.moonshot.ai/v1` — not `api.moonshot.cn`, not `api.kimi.ai`.** Both of the latter return hard auth errors for the same key that returns 200 with a model list on `api.moonshot.ai` (401 on the CN host, 404 on kimi.ai). Probe all three hosts before declaring a Kimi key dead.

### Writing keys into FreeLLMAPI

The DB is `%APPDATA%\FreeLLMAPI\freeapi.db`; key material is AES-GCM encrypted with the hex
key in `.encryption-key` in the same directory. See
`references/adding-provider-keys.md` for the read/write recipe and the platform-id constraint,
which is the number-one cause of "added the key but the provider still isn't configured".

**Adding a custom provider is gated on model discovery, so a non-OpenAI-shaped `/models` blocks the add outright.**
Before the key is saved, `server/src/services/model-discovery.ts :: discoverProviderModels()` does
`GET {base_url}/models` → `JSON.parse` → `hasModelList(payload)` and throws
`ModelDiscoveryError(502, "…/models did not return a model list in a format this gateway understands.")`
when the body has no `data[]` array. Gateways that answer 200 with their own envelope (a
`{"code":500,"msg":"Request method 'GET' is not supported"}` stub, or a catalog wrapped in
`records[]`) never get a row in `api_keys` — so "the key won't add" is usually a shape problem,
not auth. Confirm by calling `/chat/completions` directly with the same key: 200 there means the
key and base URL are right and discovery is the blocker. Fix with a tiny local OpenAI-shape shim
(static `GET /v1/models` list + `/v1/chat/completions` passthrough) and register the provider as
`http://127.0.0.1:<port>/v1`; the `flaq-ai` reference inside the `llm-provider-keys` skill has a
worked example for one such gateway. Also verify the base URL path segment — `/api/v1` vs
`/v1` is the difference between an API and a marketing site.

**You can bypass discovery entirely — POST `/api/keys/custom` accepts a manually typed model list.**
Its schema is `{baseUrl, apiKey, label, model: "<id>"}` or `models: [{model, supportsTools}]`; only
`baseUrl` or `keyId` is required, and nothing calls `/models` on that path. So for a gateway whose
`/models` is non-OpenAI-shaped, register the real base URL with explicit ids instead of standing up
a shim. Then probe each id (`POST /api/models/<id>/test`, or a completion) — a gateway can accept
some models and 402 others, and the dead ones should be disabled
(`PATCH /api/models/<id> {"enabled": false}`) so the router stops routing to them.

**Authenticating to the local dashboard API (no password needed).** `/api/*` requires a dashboard
session, but `POST /api/auth/desktop-session` mints one for any caller on this machine (loopback
gate) and returns `{token}`. Send it as `Authorization: Bearer <token>`:
```python
import json, urllib.request
tok = json.loads(urllib.request.urlopen(urllib.request.Request(
    "http://127.0.0.1:31415/api/auth/desktop-session", data=b"{}", method="POST",
    headers={"Content-Type":"application/json"}), timeout=20).read()) ["token"]
```
Use it for `GET /api/keys`, `POST /api/keys/custom`, `PATCH /api/models/<id>` and
`POST /api/models/<id>/test` (returns `{"success":true,"latencyMs":N}` — a real round trip through
the router, which is the verification to quote).

**`POST /api/keys` validates `platform` against a fixed enum and silently DROPS unknown fields.** A slug
outside the list returns 400 quoting the whole enum (`Invalid option: expected one of
"aclide"|"speka"|…|"custom"`) — that error is the authoritative list of what exists. Sending
`baseUrl`/`apiUrl` on this route is accepted and ignored, so the key lands with `base_url = NULL` and nothing
routes. Two working paths for a provider outside the enum: `POST /api/keys/custom` (takes `baseUrl` plus
explicit model ids, no discovery), or insert/confirm the row then
`UPDATE api_keys SET base_url=?, status='unknown', last_checked_at=NULL WHERE id=?`. `PATCH /api/keys/<id>`
accepts only `enabled, label, modelScope, proxyUrl, key, monthlyRequestCap, monthlyTokenCap, groupLabel` —
no base_url. After either path, wait for the health sweep (rows appear in `models` within ~1–2 min for a real
provider) and confirm they are bound to the key before claiming it is wired. Also use it for the **cooldown controls**, which
nothing else exposes: `PUT /api/fallback/routing {"strategy":"reliable","cooldownCeilingMs":600000}`
(the body needs BOTH fields — the ceiling alone is rejected) and
`DELETE /api/fallback/penalty-inspector` (clears every active penalty). Without a ceiling the router
benches a whole relay key for 24 h on one model-tier 402/403 and persists it in SQLite across
restarts; with a 10-minute ceiling the same mistake costs minutes. The full ceiling/hygiene procedure
lives in the `parallel-dispatch` skill, in its router-capacity-and-cooldowns reference file. The `unified_api_key` settings row is NOT accepted
by this surface, and it also 401s on `/v1/*` in some installs — do not use it to judge the router,
and never print it.

To make a verified free provider usable from Hermes itself (not just the router), add a
custom provider alias — see `references/hermes-provider-alias.md` for the exact steps and
pitfalls (aliases on this machine: `regolo`, `uncensored`, `tokenlab`, `siliconflow`).

Providers **not in the platform catalog** are wired as `platform='custom'` rows carrying a
`base_url`, plus one `models` row per servable model bound to the key's `id` (see the reference
for the exact insert). Use `source='user'` and set `endpoint_scope` to the base URL. The
`models` table requires `intelligence_rank` and `speed_rank` (NOT NULL) and defaults for
`monthly_token_budget`, `supports_vision`, `supports_tools` — a bare partial INSERT throws
IntegrityError. After writing, verify through the router itself (`127.0.0.1:31415/v1/chat/completions`
with the unified key) for each wired model id, not just `GET /v1/models`. Provider-by-provider
free-tier verdicts live in `references/free-provider-audit.md`; the recurring sweep that produces them
(tracker-repo harvesting, the auth-gated vs open-catalogue vs stub classification, the CN-only filter, and the
script-only WhatsApp reminder gated on a state file) is in `references/provider-sweep-and-signup-reminder.md`.

When a custom row has NO plaintext key in the vault (only the encrypted router row), verify it
by reading the router's own `models` table for the ids bound to that key's `id`
(`SELECT model_id FROM models WHERE key_id=<k> AND enabled=1`), then call each id through the
router with the unified key — this tests the real wiring end-to-end without needing the secret.

### Removing a provider/key entirely

To retire a provider (e.g. a paywalled/bad key), delete it from the router DB **and** every
table that references it — key deletion alone leaves orphaned models and quota rows behind, and
the router may still try to route to them. In `freeapi.db`:

1. Find the key id: `SELECT id, platform, label, base_url, status, enabled FROM api_keys WHERE
   lower(base_url) LIKE '%<host>%' OR lower(label) LIKE '%<host>%'`.
2. Delete dependents first (FK order): rows in `models`, `embedding_models`, `media_models`,
   `provider_quota_state`, `provider_quota_observations`, `key_monthly_usage`,
   `model_probe_status` (and any `rate_limit_*`/`response_cache` tables) where `key_id = <id>`.
3. Then `DELETE FROM api_keys WHERE id = <id>`. Commit.
4. Also scrub the credential inventory files (`diag/keys/working_keys.json`,
   `diag/keys/broad_scan.json`) of the provider's entries so a later harvest/scan does not
   re-add it. Write the redacted file back with `json.dump`.
5. Verify: `SELECT COUNT(*) FROM api_keys WHERE lower(label) LIKE '%<host>%'` returns 0, and
   `GET /v1/models` with the unified key still returns the full catalogue count — the router
   must keep serving after the purge, not hang or shrink to 0.

### Blacklisting one vendor's models WITHOUT deleting a shared key

When a vendor bills after a "free" tier and the user wants it off the router, do **not** delete the key:
the same gateway key usually serves many other models. Disable the model rows and tombstone them:

```sql
-- 1. disable every id of that vendor (match the name, ids may be prefixed or slashed)
UPDATE models SET enabled=0 WHERE lower(model_id) LIKE '%<vendor>%';
-- 2. tombstone the (endpoint_scope, model_id) pairs so a catalogue refresh cannot re-add them
INSERT OR IGNORE INTO custom_model_tombstones(endpoint_scope, model_id, created_at)
SELECT DISTINCT endpoint_scope, model_id, strftime('%Y-%m-%dT%H:%M:%SZ','now')
FROM models WHERE lower(model_id) LIKE '%<vendor>%';
```

Back up `freeapi.db` first, write with `PRAGMA busy_timeout=20000` (the desktop app holds the DB),
and check `profile_models`, `fallback_config` and `model_overrides` for the same ids — a profile or
fallback row can keep routing to a disabled model even when the catalogue row is off.

**Verify through the router, not through the SQL.** Two checks, both cheap:

1. `GET /v1/models` with the unified key — the entries must now read
   `"available": false, "unavailable_reason": "disabled"`. They still appear in the list; that is
   normal, and reporting them as "removed" is wrong.
2. One completion per id must return HTTP 400 `Model '<id>' is disabled`. That is the proof that no
   request can be billed.

**The public id is normalised — `baseten/bison-1` is listed as `basetenbison-1`.** So never conclude
"still present" from a slash-exact comparison, and never conclude "gone" because the catalogue still
prints the name: match by the vendor token (`%baseten%`) in the DB and read `available` in the API
response. After disabling, publish a retained COMS note so peer seats stop selecting those ids.



### Comparing our provider set to FreeLLMAPI's (provider/model only)

When asked "which providers do we have that FreeLLMAPI doesn't", answer at the **provider/model**
level and never print key material — the user wants the names, not the secrets. Three sources:
FreeLLMAPI's own DB (`%APPDATA%\FreeLLMAPI\freeapi.db`: `api_keys(platform,label,status,enabled)`
and `models(platform,...)` — platforms are plaintext, keys are encrypted and must not be decrypted);
our litellm configs (`~/freellm/litellm_config*.yaml`, `model_list[].litellm_params`: map `api_base`
host → provider, treat an empty `api_base` as the native prefix provider); and `~/freellm.txt`
(a JSON export `{version,exportedAt,source,keys:[{platform,key,label}]}` — diff the `platform`
values only). Full recipe, host→provider map, and the "available key, not wired" distinction:
`references/provider-inventory-diff.md`.

To find providers the repo's GitHub issues mention that we have NOT wired, treat the issue list as a
fourth source — and scan ALL issues, not just one the user links (a linked issue is never the whole
signal). Procedure, enumeration past the API's 1000-item cap, probe semantics, the rules for
classifying a supplied URL as wired / OpenAI-shaped API / consumer chat UI / dead, and a scanned
candidate free-tier catalog (limits + friction): the same reference.

## Diagnosing credentials — a dead key is not a dead platform

Before writing a provider off (or buying a replacement), do these four checks — each one has produced a
wrong verdict when skipped:

1. **Sweep every COPY of the vault for that key's shape, not its label.** Credential stores get copied
   (live, `*_clean`, `AppData\Local\Temp`, `*audit*`). Report the FULL PATH with every hit — several
   copies share the basename `dbpasses.txt` (`diag/keys/`, `AppData\Local\Temp\dbpass_audit\`), and
   quoting a bare basename plus a line number sent two separate searches to the wrong file. A label
   carrying `Rotated <date>` or a date suffix is NEWER than the plain copy; prefer it, and copy the
   value back into the live file so the next reader finds it. Measured: the live file held two revoked keys for a
   platform while a backup copy carried a working one with a 1000-request/day free allowance. Enumerate with
   a shape regex (`sk-or-v1-[A-Za-z0-9_\-]{20,}`) across all copies, then test each; label-adjacent parsing
   misses keys whose label line is renamed, separated, or missing in that copy.
2. **Probe the provider's own key-health endpoint, not a model id.** OpenRouter's `/api/v1/key` returns
   `usage`, `limit_usd`, `is_free_tier` and `free_model_daily_requests {used, limit, remaining}`.
   `401 "User not found"` = revoked credential; `200` with `limit_usd: 0` = a **free-only key** whose paid
   ids 403 while `:free` ids serve 200 — keep it, do not call it dead. Full field table and the sweep
   procedure: `references/free-provider-audit.md`.
3. **Reuse the existing key row instead of adding a duplicate.** `PATCH /api/keys/<id> {"key": <new>,
   "label": ..., "enabled": true}` keeps the platform binding and its model rows, so a revived credential
   starts routing immediately with no re-discovery. A duplicate row splits the same quota across two ids.
4. **A healthy key with no enabled model row routes nowhere.** Detector:
   `SELECT k.id,k.platform FROM api_keys k WHERE k.enabled=1 AND k.platform IN (SELECT DISTINCT platform
   FROM models) AND NOT EXISTS (SELECT 1 FROM models m WHERE m.platform=k.platform AND m.enabled=1)`.
   Without the `platform IN (SELECT DISTINCT platform …)` clause the query returns ~45 rows on this install
   and most are search/scrape/speech platforms that legitimately have no chat model — that noise is how a
   real orphan (a healthy key with every row disabled) gets missed.

**`POST /api/keys/custom/discover-models` refuses catalog-sourced platforms by design.** It answers
`400 {"error":{"message":"<platform> models come from the catalog, not from the provider's model list."}}`
— not `not_allowlisted`, and never a network error. So a UI "refresh models" can never pick up new ids for
those platforms no matter what allowlist you edit; add the rows explicitly (`POST /api/keys/custom` with an
explicit `models: [{model, supportsTools}]`, or insert and bind them), and treat "the refresh button does
nothing" as this 400 rather than a bug to chase.

## Harvesting provider API keys via the user's real Chrome

The `browser_exec` tool with `local: true` launches **headless** and does NOT carry the
user's Google session (verify: UA contains `HeadlessChrome`; `google.com` shows a
"Sign in" link and `accountWidget == false`). Driving signups through it fails at the
login wall.

**Use the user's real Chrome instead.** It usually already has a debug port:

```bash
for p in 9222 9223 9240 9333; do curl -s -m 4 http://127.0.0.1:$p/json/version; done
```

A `/json/version` reply with `"Browser": "Chrome/…"` (no `HeadlessChrome`) is the real
profile. Confirm sessions with `Storage.getCookies` (NOT `Network.getAllCookies`, which
returns an empty array): google.com ≥20 cookies means OAuth signup will work.

### Rules that made this work

1. **Open tabs with `PUT /json/new?<url>`.** Chrome 111+ returns 405 for GET. Never fall
   back to "attach to the last page if not found" — that drove whatever tab was focused.
2. **Click the SMALLEST matching element, with real mouse events.** `innerText` matching
   on a container `<div>` returns success while nothing happens: a nav block whose text
   contained "Continue with Google" got "clicked" and no OAuth opened. Sort candidates by
   bounding-box area and dispatch `Input.dispatchMouseEvent` at the centre.
3. **`Input.dispatchMouseEvent` needs `mousePressed` AND `mouseReleased`**; add
   `mouseMoved` first when a hover state guards the control.
4. **Read secrets from the clipboard, not the DOM — but NEVER trust what you read.**
   Dashboards render a **masked** key (`fc-18f63••••3195`, `855f40••••0960`) and a text
   scrape captures the bullets. Click the row's copy control, then read
   `Get-Clipboard -Raw`, and reject any value containing non-ASCII (that is the mask
   leaking into your "key").

   **The clipboard does not clear itself when a copy fails.** If the click misses, the
   clipboard still holds whatever the user last copied — often a *different provider's*
   key — and the harvest will label it with the name of whatever page is open. A
   key-shaped string is **not** proof of ownership. Two guards, both required:

   - **Reject values already stored** for another provider (catches an unchanged clipboard).
     This alone is insufficient: it cannot catch a *different* provider's key.
   - **Gate persistence on a live call to that provider's own API.** Nothing is saved unless
     the provider accepts the key. A harvest whose verifier is absent or a no-op placeholder
     (`return "key ok"`) saves junk — every fetch site must have a real verifier or be skipped.

   Never `Set-Clipboard -Value ''` to "clean up"; that destroys the user's clipboard. Snapshot
   it once at the start and restore it at the end.
5. **An existing masked key can never be revealed.** If the account already has one,
   create a NEW key; it is displayed once. Firecrawl and Exa both work this way.
6. **Stop at a password field, 2FA, or CAPTCHA.** Report NEEDS_HUMAN rather than guessing.

### Provider quirks (measured)

| provider | flow | gotcha |
|---|---|---|
| **Exa** | `Continue with Google` → dashboard → API Keys → copy icon | existing key masked; a created key is ALSO masked, so use the copy icon |
| **Tavily** | Google → `Create API key` modal → name field → `Create` → copy | key is `tvly-…`, 53 chars |
| **Firecrawl** | Google (consent screen: click **Continue**) → API Keys → copy icon | key is `fc-…`, 35 chars; page silently redirects to the marketing homepage if you idle, losing the reveal |
| **Brave Search** | **BLOCKED** | `?error=sso_link_requires_proof` — "an account already exists for that email". Google SSO cannot link; needs password login or reset |

**A single Google account means NO account chooser appears** and OAuth completes in one
click. With more than one account a chooser opens as its own target
(`accounts.google.com`, `type=page`) — and a chooser left open from a previous provider**will
be picked up by the next one**, which is how a Brave attempt briefly showed Firecrawl's
consent screen. Close stale `accounts.google.com` tabs before starting a new provider.

**Expect low yield from this path.** A multi-provider browser pass produced about six keys,
of which only a minority survived a real chat completion. Several sites gate key creation
behind Discord verification, an email round trip, or a Cloudflare challenge that stops
non-browser clients. Treat the browser as a fallback for one specifically named provider,
not as a way to bulk-configure the catalogue — and say so plainly rather than padding the
configured-provider count.

Store keys at `C:\Users\zerou\diag\keys\provider_keys.json` (chmod 600), print only a
masked preview, and verify each with one live API call before calling it done.

| Need | Use |
|---|---|
| many models, cheap, scriptable, no UI | **this service** (`auto:fast`) |
| one specific frontier opinion | the logged-in browser path (`ask4ais` skill) |
| genuine no-account fallback | AI Horde (keyless `0000000000`) |
| local-only, zero egress | Ollama / llama.cpp |

Because requests go to real providers under a single license, this is usually preferable to
scraping chat UIs: no DOM, no clipboard, no CAPTCHA, and the response is structured JSON.
