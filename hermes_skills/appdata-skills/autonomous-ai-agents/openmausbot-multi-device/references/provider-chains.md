# MausBot provider chains, failover and engine auth

## Where the chain is stored

| File (home host, `~/.openmausbot-server/data/`) | Contents |
|---|---|
| `bots.json` | per bot: `modelSelection {instanceId, model}` + ordered `fallback[]` — the chain. Back this up before any PATCH. |
| `config.json` | provider keys (`deepseek`, `openrouter`, `mistral`, `xai`, …) and `instances{}` — every engine/known API relay, including `openai-compat-<uuid>` custom ones |
| `providers/engine-status.json` | per-engine `state` / `version` / `billing` / `authenticated` — a snapshot, not a live probe |
| `limit-failovers.json` | append log of `{botId, threadId, from, to, at}` — the proof failover fired and which hop it took |
| `limit-notices.json` | `"<botId>\0<instanceId>" -> epoch ms` — when the person was last told about a limit |
| `routines.ledger.jsonl` | routine runs: `state` in `queued/running/ran/failed`, with `reason` |
| `providers/model-manifest/`, `providers/engine-models/` | discovered model ids per engine |

The client side (`%APPDATA%\openmausbot\`) holds `environments.json` (ssh `remotePort`/`localPort` —
the tunnel), `own-home.json` (which home this app is attached to), `engine-probes.json` (the client's own
CLI `--version` checks) and `logs\server.log` (the companion server's turn log).

## HTTP surface (owner-trusted on localhost, no token)

```bash
curl -s http://127.0.0.1:<port>/api/health
curl -s http://127.0.0.1:<port>/api/bots                 # full bot records incl. modelSelection + fallback
curl -s -X PATCH -H 'Content-Type: application/json' \
     --data @patch.json http://127.0.0.1:<port>/api/bots/<botId>
```

- `PATCH` is the only mutating verb that exists (`PUT /api/bots/<id>` → 404). Send only the fields you
  are changing; unknown fields are ignored rather than rejected, so always re-read `/api/bots` after a write.
- `GET /api/engines`, `GET /api/providers` do **not** exist — engine state is the JSON file above.
- `GET /api/config` returns what the Settings pages edit, but **filtered**: providers appear as
  `{"configured":true,"last4":"…"}` (never the key) and `instances{}` is absent; `automaticRecovery`,
  `defaultModelSelection`, `decider`, `helpers`, `openaiCompat` are present.
- `GET /api/instances` is the one route that enumerates engines: `instanceId`, `displayName`,
  `snapshot{state,authenticated}` and `models.options[].id`. Use it to prove a proposed engine and model id
  actually exist before you write a chain or propose one.
- The desktop app reaches a remote home through `ssh -N -L <localPort>:127.0.0.1:<remotePort>`; you can
  use the tunnel's local port from the client (`http://127.0.0.1:64072/api/bots`) or SSH to the home and
  hit `http://127.0.0.1:8801` there. Same API either way.

## Two refusals that are design, not bugs

1. **Busy bot.** `{"error":"the bot is working — stop it before changing models"}`. Routines firing every
   10 minutes make bots almost never idle; patch the bots that are between runs, or stop the routine first.
2. **Chat-only backup.** `{"error":"This backup can't continue work in the same project folder
   (chat-only model)."}` — `recoveryCapabilityProblem(from,to)` checks workspace/tools capability per
   driver kind, so OpenAI-compatible relays (`openai-compat`, most `openrouter`/free routes) can be a
   **primary** but never a **fallback** for a bot that works in a folder. Do not spend turns trying to
   force them in; the correct fix is a workspace-capable engine on the home host.

A third, separate message — `fallback engine "<id>" is not available` — means the instance is not loaded
in the running server yet: restart `openmausbot-server` after editing `config.json`.

## Reading "failed: quota"

The companion server logs `[omb-turn] thread=… turn=… failed: <reason>`, where `<reason>` comes from
`classifyError({text}).reason`. `refusedStop = {auth:"auth_required", limit:"quota"}`, and a synthetic
refusal frame maps `api_error:"usage_limit_reached"` or `error:"rate_limit"` to `kind:"limit"`.

So `failed: quota` means **some engine returned a limit-shaped error (or a stub that classified as one)**.
It does not tell you which engine, and it does not prove the provider is out of quota. Reconstruct the
hop from `limit-failovers.json` (which pair switched) plus the chain order in `bots.json`; a chain whose
first and second links are dead produces this line indefinitely with no provider quota involved.

## Engine auth audit on the home host

An engine listed as available+authenticated can still be unusable. Check the thing the driver actually
invokes, on the host that runs the turn:

```bash
command -v copilot && copilot --version      # a stub can print "GitHub Copilot CLI was not found"
opencode --version && opencode auth list     # 0 credentials => every free model id is unroutable
opencode run 'Reply with OK' --model <free id>   # hangs/prints nothing when unauthenticated
```

- `opencode` free ids (`opencode/*-free`) need credentials in `~/.local/share/opencode/auth.json`; listing
  them via `opencode models` proves the catalogue, not the auth.
- A corrupt opencode DB fails every run with ``Database is not empty and has no session table``. The fix is
  to move it aside, not to reinstall: `cd ~/.local/share/opencode && mv opencode.db opencode.db.corrupt.<date>`
  (plus the `-shm`/`-wal` siblings) and let the schema rebuild. It still will not serve without credentials.
- Delegate engines that are really GUIs (`grok-build`, i.e. Cursor CLI) are not chat engines; do not put
  them in a chain because `command -v` found them.

## Adding a provider instance

Back up `config.json`, add the instance, restart the server, then PATCH the chain:

```python
cfg = json.load(open(cfg_path))
cfg.setdefault("instances", {})["openai-compat-<uuid>"] = {
    "driver": "openai-compat", "displayName": "FreeLLMAPI (LAN :31415)", "access": "api",
    "config": {"key": key, "url": "http://<lan-ip>:31415/v1"},
}
json.dump(cfg, open(cfg_path, "w"), indent=2)
```

Key rule for relays: **probe the endpoint from the home host, not from your laptop.** A router that answers
on `127.0.0.1` on Windows may be reachable at the LAN IP from the Linux home and vice versa; test with the
real base URL from the host that will call it before wiring it.

## Backup model — "Automatic recovery"

A home-wide safety net that is **separate from each bot's `fallback[]`**. It is the control the UI calls
**Settings → AI → Backup model → Automatic recovery** (config field `ai.backupModel`, where `backup-model`),
stored in the home's `config.json` as:

```json
"automaticRecovery": {"enabled": true,
  "backup": {"instanceId": "openrouter", "model": "openai/gpt-4o-mini"}}
```

Read it on the live home with `GET /api/config` (it answers `{"enabled":false}` when off). Set it with
`PUT` or `PATCH /api/config` and that body, or `{"enabled":false}` to turn it off. The write is validated:
the backup engine must be enabled, must pass the managed-policy check, and the model must resolve on it.

Its semantics decide whether it can help — state them plainly instead of offering it as a general fix:

- it is consulted through `startupBackups(bot, cfg.automaticRecovery)` with `automaticRecoveryIndex`, i.e.
  it fires only when an engine **fails before any work starts**, once, before the turn is under way;
- it never rebinds a chat whose pinned key is already dead, and it does not cover a mid-turn failure;
- off is the normal state on a fresh or moved home (keys do not travel), so a provider that dies takes the
  chat with it and no other engine is ever tried automatically.

A safe, cheap default to recommend: a model on an engine already `available` + `authenticated` in
`/api/instances` (e.g. `openrouter` / `openai/gpt-4o-mini`) — and say honestly that it covers pre-work
failures only.

## Diagnosing "bots fail every ~10 minutes"

1. Count by class, do not read the tail: `%APPDATA%\openmausbot\logs\server.log` grouped by the normalised
   message shows `[omb-turn] … failed: quota` N times and little else.
2. `routines.ledger.jsonl`: tally `state` per `routineId`; failures concentrate on the interval routines
   (the "worker wakeup" ones), which is what proves the engine chain, not an individual task, is at fault.
3. Confirm capability per bot: which engines exist on the executing host, which of them have credentials,
   and whether the chain's first two links are exactly those. Replace dead links with a *validated*
   workspace-capable engine, or accept chat-only capacity as primary and say plainly that folder work
   cannot continue on that link.
