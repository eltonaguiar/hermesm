# Providers & Model Aliases

Set via `hermes model` (picker) or `hermes setup`. 35+ provider profiles ship as
plugins under `plugins/model-providers/`; user plugins of the same name override.
Full docs: https://hermes-agent.nousresearch.com/docs/integrations/providers

### Providers

| Provider | Auth | Key env var(s) |
|----------|------|----------------|
| openrouter | API key | `OPENROUTER_API_KEY` |
| anthropic | API key | `ANTHROPIC_API_KEY` (also `CLAUDE_CODE_OAUTH_TOKEN`) |
| nous | OAuth device code | `hermes auth add nous` (or `NOUS_API_KEY`) |
| openai-codex | OAuth | `hermes auth add openai-codex` |
| qwen-oauth | OAuth | `hermes auth add qwen-oauth` |
| minimax-oauth | OAuth | `hermes auth add minimax-oauth` |
| gemini | API key | `GOOGLE_API_KEY` or `GEMINI_API_KEY` |
| xai | API key | `XAI_API_KEY` (SuperGrok OAuth also supported) |
| deepseek | API key | `DEEPSEEK_API_KEY` |
| zai (GLM) | API key | `GLM_API_KEY` / `ZAI_API_KEY` |
| minimax / minimax-cn | API key | `MINIMAX_API_KEY` / `MINIMAX_CN_API_KEY` |
| kimi-coding / -cn | API key | `KIMI_API_KEY` / `KIMI_CN_API_KEY` |
| alibaba (+coding-plan) | API key | `DASHSCOPE_API_KEY` / `ALIBABA_CODING_PLAN_API_KEY` |
| xiaomi | API key | `XIAOMI_API_KEY` |
| huggingface | Token | `HF_TOKEN` |
| fireworks / novita / nvidia / deepinfra / gmi / arcee / stepfun / upstage / kilocode / ai-gateway / opencode-zen / opencode-go / ollama-cloud | API key | `<NAME>_API_KEY` |
| bedrock / vertex / azure-foundry | Cloud SDK / key | AWS SDK creds / Vertex ADC / `AZURE_FOUNDRY_API_KEY` |
| custom | Config | `model.base_url` + `model.api_key` in config.yaml |

GitHub Copilot (`copilot`, `copilot-acp`) is a labs plugin, not core: `hermes plugins install github-copilot`, then `hermes auth add copilot` (https://github.com/NousResearch/hermes-labs-plugins/tree/main/github-copilot).

Multiple credentials per provider pool and rotate automatically (`hermes auth`).

## xAI credentials: API key vs SuperGrok OAuth (and the silent x_search trap)

xAI has TWO pools that bill different wallets: `xai` (API key → API credits) and `xai-oauth`
(SuperGrok / Premium+ subscription). `hermes auth list` shows them separately, each entry with its
`source` (`env:XAI_API_KEY`, `manual`) and `priority`.

**x_search resolves with `prefer_api_key=True`**: an explicit `XAI_API_KEY` in the pool wins over a
free-and-working OAuth credential. When that key is out of credits the tool returns
`success: true` with `citations: []` / `inline_citations: []` **and no error** — so "x_search finds
nothing" and "chat works fine" coexist while the subscription credential is never tried.

Distinguish auth from billing before touching config — probe `https://api.x.ai/v1/models` with the
bearer and read the status code and body:

| Probe result | Meaning |
|---|---|
| 401 `invalid api key` | key wrong/revoked |
| 403 `permission-denied` — "used all available credits or reached its monthly spending limit" | key VALID, wallet empty |
| 200 | usable |

A single 403 with the credits sentence is a BILLING state, not a wiring bug: report it as such and do
not keep editing config to "fix" it.

**Never verify x_search through a child agent.** The handler returns citations twice — `citations`
(empty on this API) and `inline_citations` (the real `url_citation` annotations) — and a subagent
reads only `citations`, reports "0 results", and sends you chasing a phantom bug. Call the handler
directly and read `credential_source`:

```bash
<venv python> -c "import sys,json; sys.path.insert(0, r'<HERMES_HOME>/hermes-agent'); \
from plugins.web.xai.x_search import _handle_x_search; \
print(json.dumps(_handle_x_search({'query': 'Grok', 'limit': 5}))[:800])"
# -> {"success": true, "credential_source": "xai-oauth", "inline_citations": [{...}]}
```

Removing a dead key is two facts, not one:

- `hermes auth remove xai <id>` also prints `Suppressed env:XAI_API_KEY — it will not be re-seeded
  even if the variable is re-exported later`. Deleting the row another way re-seeds it on the next
  sync; use the CLI.
- env-sourced entries hold only a `secret_fingerprint`, never the value, so you cannot read the key
  back out of `auth.json`. If the var is in neither `.env` nor the user environment it came from the
  gateway's own environment — remove+suppress rather than hunting for it.
- `hermes auth priority xai <id> 1` demotes instead of deleting, for when you want a suspect key
  kept as a last resort behind the subscription credential.

API shape: live search through `POST /v1/chat/completions` with `search_parameters` is retired
(HTTP 410 "Live search is deprecated. Please switch to the Agent Tools API"). Use
`POST https://api.x.ai/v1/responses` with `tools: [{"type": "x_search"}]` — that is the path
Hermes itself uses, and it works on an OAuth bearer with no API credits.

### Fallback chain (`fallback_providers` in config.yaml)

When the primary model or provider fails, Hermes falls back through the `fallback_providers` list. Each entry takes only `provider` and `model` — API keys are resolved from the credential store / `.env` (e.g. `TOGETHER_API_KEY`, `CEREBRAS_API_KEY`, `MISTRAL_API_KEY`), never hardcoded in config.yaml.

```yaml
fallback_providers:
  - provider: opencode-go
    model: beam-free
  - provider: deepseek
    model: deepseek-flash
```

Add/remove/list fallbacks via the CLI:

```bash
hermes fallback add|remove|list
```

Before adding fallbacks, check `agent.log` and `errors.log` for exhaustion evidence — "No fallback model group found", "fallbacks exhausted", or repeated 503/404/400 model errors indicate current fallbacks are insufficient.

When selecting providers from a secrets file (e.g. `dbpasses.txt`), only use entries with live (non-redacted) keys. Redacted entries marked `«redacted:…»` cannot be used as fallbacks.

## Debugging a custom/local provider route that fails with "Connection error"

When a delegation/fallback route on a custom or local provider fails with a
connection error while a direct curl to the same endpoint works, the route is
likely resolving to a STALE or dead URL — not the endpoint you tested. A provider
block may carry several URL fields (`api`, `base_url`) and the gateway may use a
different one than your probe. Verify, don't assume:

1. Check the gateway log for which URL it actually attempted: `grep -i
   "provider=.*base_url=http" $HERMES_HOME/logs/` — the `base_url=...` shown in
   the retry warning is the real target.
2. If that URL is dead (e.g. `127.0.0.1:11434` — a local Ollama that isn't
   running) while the live server is elsewhere (e.g. `192.168.2.52:11434` on
   gx10), repoint the provider's `api` field with `hermes config set
   providers.<key>.api <live-url>` (config backup first; never hand-edit
   config.yaml).
3. Re-dispatch the same route (delegate_task with the same option) and confirm it
   completes — a successful probe outside the gateway does not prove the route
   works; only the actual route round-trip does.

A direct `/v1/models` curl succeeding does NOT clear the route: the gateway may be
using the other URL field. The gateway log is the source of truth for which URL
was attempted.

### User-defined model aliases

Work with `/model <name>` in CLI and every gateway platform. Resolved by
`hermes_cli/model_switch.py::resolve_alias()`; user aliases are checked BEFORE
the built-in table, so a user `sonnet`/`grok` shadows the built-in.

```yaml
# Full form
model_aliases:
  fav:
    model: claude-sonnet-4.6
    provider: anthropic
  local-qwen:
    model: qwen3.5:397b
    provider: custom
    base_url: "https://ollama.com/v1"
  theta:
    model: theta-1
    provider: custom
    base_url: "https://theta.example.com/v1"
    key_env: THETA_API_KEY        # or: api_key: "${THETA_API_KEY}"

# Short form ("provider/model"), also via CLI:
#   hermes config set model.aliases.fav openrouter/anthropic/claude-sonnet-4.6
model:
  aliases:
    fav: openrouter/anthropic/claude-sonnet-4.6
```

`/model fav` — session-scoped; add `--global` to persist as default.

An alias with its own `base_url` authenticates with its own credential
(`api_key`, which also accepts a `"${VAR}"` reference, or `key_env`). With
neither set the key is resolved from the alias HOST, never carried over from
the provider that was active before the switch.

### Adding a local OpenAI-compatible model to the picker

To make a local server (Strata, LM Studio, llama.cpp, vLLM) selectable in any chat:

```bash
hermes config set model.aliases.<name>.provider custom
hermes config set model.aliases.<name>.model <served-model-id>
hermes config set model.aliases.<name>.base_url http://<host>:<port>/v1
hermes config set model.aliases.<name>.key_env <NAME>_API_KEY   # key goes in .env, never config.yaml
hermes chat -Q -m <name> -q "Reply with exactly: alias works"  # verify the real round-trip
```

The alias then works with `/model <name>` and the model picker. Verify with an actual chat call, not just `/v1/models`: a reachable endpoint can still reject the key.

**A user-supplied `sk-...` key is often stale.** Servers only accept the key they were started with, so an old key returns 401 even though the server is up. Before blaming config, probe `GET /v1/models` with each candidate key and compare against the app's stored key in memory (print MATCH/NO MATCH, never the secret). If the stored key works, put THAT one in `.env`.

Built-in aliases (catalog-resolved against the active provider): `sonnet`,
`opus`, `haiku`, `claude`, `gpt5`, `gpt`, `codex`, `o3`, `o4`, `gemini`,
`deepseek`, `grok`, `llama`, `qwen`, `minimax`, `nemotron`, `kimi`, `glm`,
`step`, `mimo`, `trinity`.

## Switch the model of ONE existing chat (running gateway)

Use when asked to change the model of a specific session/chat by id (possibly not the current
chat) while the gateway is running. Do NOT restart the gateway to do this (disruptive when
agents are active) and do NOT rely on a raw SQLite UPDATE alone: the gateway caches each
session's `/model` override in memory and routing rows, and a DB-only edit can be ignored or
overwritten by the next turn.

1. **Confirm the chat is idle.** In `$HERMES_HOME/state.db`:
   - `SELECT conversation_id, acquired_at, expires_at FROM session_turn_leases` — an active lease
     (`acquired_at <= now <= expires_at`) means a turn is running; wait instead of switching.
   - Also check `$HERMES_HOME/runtime/active_sessions.json` (empty list = no live desktop chat) and
     `SELECT id, title, model, message_count, last_activity_at FROM sessions WHERE id=?`.
   - Snapshot the current row (`model`, `model_config` JSON) to a backup file so the before/after is
     reportable and revertible.

2. **Switch through the gateway's own RPC** with the Hermes venv python (works from a script):

```python
import os, sys, uuid
os.environ.setdefault('HERMES_HOME', r'C:\Users\zerou\AppData\Local\hermes')
sys.path.insert(0, os.path.join(os.environ['HERMES_HOME'], 'hermes-agent'))
from hermes_cli.gateway_session_store import session_store

st = session_store()
snap = st.call('session.resume', session_id=SID)
res = st.call('session.mutate', session_id=SID, request_id=uuid.uuid4().hex,
               expected_revision=snap['revision'], operation='model',
               payload={'model': MODEL_ID, 'provider': PROVIDER_SLUG},
               expected_generation=snap['execution_generation'])
```

   - `PROVIDER_SLUG` is the picker/provider key (the `providers:` key, e.g. `freellmapi`), not the
     `custom:`-prefixed form; `MODEL_ID` is the exact id the provider serves.
   - A chat over `model.switch_context_confirm_tokens` (default 100,000 tokens) returns
     `{"status": "confirmation_required", "confirm": "<sha256 token>", "confirm_message": ...}` and
     writes nothing. Re-send the same `session.mutate` with `payload['confirm'] = res['confirm']`
     (same revision/generation; a stale token gets a fresh refusal, never a silent apply).
   - The gateway commits the route and evicts the cached agent. For LOCAL chats the frozen policy
     in state.db is authoritative; for messaging/`api_server` chats the gateway's session model
     override (routing index) is what the turn reads (`_session_model_overrides` /
     `SessionStore._entries[*].model_override`, `hermes_cli`/`gateway/session.py`).
   - **Never pass flags as positional args to your own helper script** without stripping them first:
     a `--yes` flag read as the model id briefly sets the literal model `--yes` (caught and
     corrected on the next call). Validate that the model id is in the provider's `/v1/models`
     before sending.

3. **Verify from a fresh process** (the gateway's answer, not only your local dict):
   - `st.call('session.resume', session_id=SID)` → `info.model` and `info.provider` show the new
     values and `revision` has advanced.
   - `state.db`: `sessions.model`, `model_config` (`model`, `provider`, `base_url`, `api_mode`,
     `gateway_runtime`, `_context_route`) and the `gateway_routing` row (scope = the sessions dir,
     session key `agent:main:<platform>:dm:<session_id>`) `model_override` all point at the new
     model/provider.

4. **Persistence API gotchas** (for offline pre-work or readback):
   - `from persistence_assembly import open_persistence, open_persistence_reader, profile_scope`
   - `open_persistence(profile_scope(home=Path(HERMES_HOME)))` takes a `ProfileScope`;
     `open_persistence_reader(HERMES_HOME)` takes the path itself — passing a ProfileScope to the
     reader raises `TypeError: unsupported operand type(s) for /: 'WindowsPath' and 'ProfileScope'`.
   - `store.sessions.update_model(session_id, model)` + `store.sessions.patch_model_config(...)`
     writes the same fields a live `/model` switch persists; then run the gateway RPC in step 2 so
     the live gateway state is in sync.

## "request timed out after 30s: model.options" / slow model picker

The error text is the Desktop client's default RPC timeout
(`DEFAULT_GATEWAY_REQUEST_TIMEOUT_MS = 30_000` in
`hermes-agent/apps/desktop/src/api/client.ts`; wording in
`apps/shared/src/gateway-failure.ts`). The gateway side logs
`WARNING tui_gateway.ws: ws response send failed peer=127.0.0.1:<port> id=<n> method=model.options`
in `logs/agent.log` when the handler finishes after the client already closed the socket (the
`tui_gateway/ws.py` send deadline is also 30 s).

**Mechanism:** `model.options` → `build_model_options_payload` (`hermes_cli/inventory.py`) →
`build_models_payload(..., capabilities=True)` → `_apply_capabilities` (`inventory.py`), which
loops over EVERY model of EVERY provider row and does per-model work (`get_model_capabilities`,
`resolve_fast_mode_overrides`, `daybreak_offered`, `extended_context_window`,
`persistent_offered`, `explicit_route_efforts`). Cost is linear in total model count, so one
provider with a huge catalog dominates the whole RPC.

**Why a custom provider has thousands of models:** a dict-shaped `providers.<slug>.models:` is
per-model metadata, NOT an allowlist (`_models_config_is_allowlist` in
`hermes_cli/model_switch.py`). With `discover_models` unset (default true) and an API key present,
`discover_endpoint()` (`hermes_cli/model_switch_providers.py`) live-probes `/v1/models` and
replaces the declared list with the live catalog; the result is cached in
`$HERMES_HOME/provider_models_cache.json` under `custom:<base_url>#<hash>`. A local FreeLLMAPI
router returns its whole registry (thousands of rows; `limit` is ignored, `?available=true` and
`?execution_status=ready` narrow it but still return hundreds/thousands), so Hermes carries
thousands of models in the picker.

**Measure before guessing** (Hermes venv python, `HERMES_HOME` set):

```python
from hermes_cli.inventory import session_picker_context, build_model_options_payload, _apply_capabilities
ctx = session_picker_context(None, fallback_model='<model>')
payload = build_model_options_payload(ctx, explicit_only=False, picker_usage=False,
                                       include_unconfigured=False, refresh=False)
# payload['providers'] -> N providers; sum(len(r['models']) for r in providers) = total models
# time _apply_capabilities([big_row]) vs _apply_capabilities([big_row with 10 models])
```

cProfile puts `_apply_capabilities` at ~86% of the build. Example on this host: a 4,457-model
provider row took 22.7–34.3 s per `_apply_capabilities` call vs 0.05 s for 10 models; the full
`build_model_options_payload` took 9–23 s in a quiet process, crossing the 30 s deadline under
gateway load (6,174–6,241 models across 23 providers).

**Fix (config, immediate):** pin the custom provider to its declared list:

```bash
hermes config set providers.<slug>.discover_models false
```

Make sure the models you want to pick are in the provider's `models:` dict (declared list plus
active model are shown). Same in-process test with `discover_models: false`: 6,174 → 1,734 total
models, big row 4,457 → 12 models, payload build 9.0 s → 2.6 s. A router-side "ready-only"
setting reduces `/v1/models` (e.g. 4,665 → 1,189 rows) but still leaves ~1,000+ models to
capability-map.

**Upstream-side fixes to check for**: hoist per-row invariants out of the per-model loop in
`_apply_capabilities` (it re-derives provider maps and custom-provider config per model), memoise
capabilities per (slug, model), pass the already-supported `max_models` argument from
`build_model_options_payload` (`build_models_payload` accepts it), cache the payload by
catalog/config mtime, and on the router honour `limit` plus expose capability filters so clients
need not download the full catalog.
