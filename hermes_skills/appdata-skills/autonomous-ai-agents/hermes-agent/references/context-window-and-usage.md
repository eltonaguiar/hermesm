# Context windows, usage and compression

## What limit Hermes is actually using

The single source of truth is `get_model_context_length` in `agent/model_metadata.py`:

```python
# run from the hermes-agent source tree, HERMES_HOME set to the active profile home
from agent.model_metadata import get_model_context_length
ctx = get_model_context_length(model, base_url=url, api_key=key, provider=prov)
```

- **A result of 256,000 is usually the FALLBACK, not a detected limit.** `CONTEXT_PROBE_TIERS[0]` is 256K and is returned when detection fails; the logger warning says "Could not determine context length". Treat it as unknown.
- Local OpenAI-compatible routers often answer `/v1/models` with only `id/object/created/owned_by`, so they always land on the fallback. A fallback also **overstates** small models (e.g. a 131K model gets 256K) and **understates** huge-context ones (a 4M model gets 256K).
- Native limits for known models: `$HERMES_HOME/models_dev_cache.json` -> `provider.models[model_id].limit.context`. Probed values for local endpoints: `$HERMES_HOME/context_length_cache.yaml`. When the served id differs from the catalog id, match the family prefix (a router-served `subq-savant-direct` corresponds to `subq/subq-savant-1.4`, context 4,194,304) - the catalog limit is still the right number to use as the override.
- **A 256K result after setting the override does NOT mean the override failed.** `get_model_context_length` called in isolation never sees `model.context_length`; the override is read at agent init and passed into resolution. Verify with `hermes config get model.context_length`, and remember it applies to NEW sessions only - the running session keeps the window it started with.
- Override with `hermes config set model.context_length <n>` (never hand-edit `config.yaml`). Check for an existing override with `grep context_length config.yaml`. The fallback's warning text names the fix: "Could not determine context length ... falling back to 256,000 tokens. Set model.context_length in config.yaml to override."
- **Compression math:** `compression.threshold` (default 0.5) x the resolved window is where compression starts; `compression.target_ratio` (default 0.2) is the post-compression size. An underestimated window causes premature compression on a large-context model.

## Current context usage of a live session

No column stores it directly; derive it from `$HERMES_HOME/state.db` (open read-only: `sqlite3.connect('file:state.db?mode=ro', uri=True)`):

1. Find the session row in `sessions` by `started_at` / `last_activity_at` and title. `model_config` JSON markers: `_reset_from` = a reset conversation, `_delegate_from` / `_subagent_id` = a subagent session.
2. **Context usage = `_usage_anchor.prompt_tokens`** in `model_config` - the provider-reported prompt size of the last API call - plus roughly `chars/4` for messages added after `_usage_anchor.base_count`. It updates after every API response.
3. Cumulative usage: the `session_model_usage` row per session/model - `input_tokens` (sums every call because context is resent), `cache_read_tokens`, `output_tokens`, `reasoning_tokens`, `api_call_count`.
4. `messages.token_count` is usually NULL; the wire text lives in `api_content` (fall back to `content` / `tool_calls`) when estimating.

## Surveying which configured models can hold the most context

Iterate the models actually in `config.yaml` (aliases + `providers.*.models` entries with their `base_url` and provider name), call `get_model_context_length` per (model, base_url, provider) with the key from `.env`, and cross-check `models_dev_cache.json` for the native limit. Report detected values and fallbacks in separate columns.

Pitfalls:
- Do not sweep all of models.dev - the cache holds hundreds of providers and matching loosely on model names floods the terminal (tens of KB). Restrict to models that appear in the config.
- Long probe code with mixed quoting breaks inline heredocs; write it to a `.py` file and run it with a native `C:/...` path instead of an MSYS `/c/...` path (native Windows python does not translate the latter).

## "My chat summarized itself" — the two compressors

Two independent triggers, and fixing one does not fix the other:

| | Where | Trigger |
|---|---|---|
| Gateway hygiene | `gateway/run_turn_hygiene.py` | runs before every turn, `int(resolved_window * threshold_pct)` with `threshold_pct` default 0.85 |
| Agent-side pre-API | `agent/context_compressor.py` | own `_derive_trigger` math, also fires on provider-reported overflow |

**A model failure is usually the trigger, not the cause.** When the primary errors and the turn falls back to a route with a smaller real window, the next pre-API check compacts immediately — the summary lands minutes after a rate-limit error, so it reads as "the failure made it summarize". Before blaming the compressor, read `model_config.gateway_runtime` (`fallback_active`, served model) and that model's resolved window; fix the route (window override, larger-window fallback) rather than disabling compression.

### The hygiene pin gets dropped on non-default routes

`_hmwa_hygiene_settings()` reads `model.context_length` into `config_context_length`, then **clears it** when the session's runtime model/provider differ from the configured default (`should_clear_context_pin_async`). It then looks up the route's OWN entry-level `context_length` (`get_custom_provider_context_length` in `hermes_cli/config_providers.py`; the entry-level key is honoured for every model that route serves), and only then falls back to 256,000.

So on a session pinned to a non-default route, `model.context_length` alone does not apply — set the per-provider value too:

```bash
hermes config set providers.<provider-key>.context_length <n>
```

Pick an honest number for what that route actually serves; an inflated claim only suppresses hygiene while agent-side requests still fail at the provider.

### Three model fields, only one of them wins on resume

`sessions.model` is the billing record (rewritten by whatever served the call, fallbacks included), `model_config.model` is the last explicit pick, and `model_config.gateway_runtime.model` is what `resume_route()` actually runs — it prefers the nested runtime whenever that has a provider. A stale top-level pin is therefore inert on the next resume: do **not** hand-edit `state.db` to "clear" it, and do not read the billing column as the model in use.

### A failing summariser is destructive, not merely skipped

When every summary route stalls, Hermes commits a **deterministic fallback summary** that replaces the live transcript — the "why is my history suddenly a stub" symptom. Repeated compression exhaustion can go further and auto-reset the whole session (`end_reason=session_reset`). Treat a slow or erroring compression route as a data-loss bug, not a cosmetic warning.

Requirements for `auxiliary.compression`:

- **Honest `context_length`.** A route configured as 1,000,000 that really resolves to 131,072 lets Hermes build a summary prompt the model cannot hold; it streams, stalls, and trips the ceiling.
- **Speed.** Compare before switching: a ~10K-token prompt took ~7.5s on a 27B local route and ~1.1s on `deepseek-chat`. Summaries run on demand for large sessions, so the fast model is worth the paid key.
- **Ceilings.** `compression.context_timeout_seconds` is the idle window (clamped up to at least the aux budget, ~300s) and `compression.context_total_ceiling_seconds` defaults to 600s. Large sessions need 600/1800, or the summary is aborted mid-stream and the fallback stub is committed.
- **Verify through Hermes, not curl.** A provider returning 200 proves nothing about the agent path. Call the real entry point:

```python
from agent.auxiliary_client import call_llm
resp = call_llm(task="compression", messages=[{"role": "user", "content": "Summarize: ..."}], max_tokens=300, timeout=300)
print(resp.choices[0].message.content)
```

A real summary in seconds is the proof; a stalled call reproduces the bug. Auxiliary-compression config is read per call, so a running gateway picks the change up without a restart (unlike `model.context_length`, which applies to new sessions only).

### The small-window floor defeats `compression.threshold`

Any window under 512,000 triggers at **at least 75%** (`_effective_threshold_percent` raise-only floor), and the threshold is computed from the effective input budget. On a ~130-210K route compaction therefore fires near 100-157K tokens no matter what `threshold` says — raising it will not delay anything. To actually delay compaction, either set `compression.model_thresholds` for that model or move the session onto a larger-window model.

### Reading the numbers out of a live session

`gateway.log` states the decision verbatim — `Session hygiene: N messages, ~T tokens (actual|anchored) — auto-compressing (threshold: 85% of W ...)` — and `agent.log` gives the agent-side view: `Pre-API compression: ~T request tokens >= S threshold (context=C)`, plus `context compression started: ... model=<aux>` which names the summariser actually used. Compare `T` against the resolved window before touching any config; if the window is wrong, nothing downstream is worth tuning.

### Proving a fix against the installed build

The shipped code is the source of truth, and its venv cannot be invoked directly (the launcher stub points at a build-machine path). Use the bundled interpreter with the payload's site-packages on `PYTHONPATH`:

```python
# <app-payload>/tools/python-*/python.exe, PYTHONPATH=<app-payload>/hermes-agent;<app-payload>/venv/Lib/site-packages
import asyncio
from agent.model_metadata import get_model_context_length_async
from hermes_cli.config_providers import get_custom_provider_context_length
print(get_custom_provider_context_length(model=M, base_url=U, config=None))
print(asyncio.run(get_model_context_length_async(M, base_url=U, api_key="", config_context_length=None, provider=P)))
```

Run this before and after a config change: it returns the number the gateway will use, so a 256,000 -> real-window change is proven rather than assumed. Same trick reaches `agent.conversation_compression_deadline.resolve_context_compression_timeouts()` to confirm the ceilings actually parsed.

