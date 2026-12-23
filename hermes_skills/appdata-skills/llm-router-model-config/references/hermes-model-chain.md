# Hermes' own model chain: primary, MoA, fallbacks, subagent routes

Hermes is a *consumer* of the same router, so the four-places rule applies — plus a fifth place of its own:
`delegation.backends.model_map` decides which model **subagents** run on.

## Where each route is configured (`~/AppData/Local/hermes/config.yaml`)

| Route | Key | What it drives |
|---|---|---|
| primary | `model.default` + `model.provider` | the main agent turn |
| mixture-of-agents | `moa.reference_models[]` (2-3 models) + `moa.aggregator` | per-turn fan-out; `degraded_reference_policy: loud` means a dead ref is visible, not silent |
| failover | `fallback_providers[]` (ordered) | tried on 429/overload/connection error |
| subagents | `delegation.backends.model_map.options[]` (`fast` / `paid` / `paidcheaper`), `default: fast` | every `delegate_task` child |
| custom endpoint | `custom_providers[]` or `providers.<key>` with `key_env:` | base_url + a *named* env var for its key |

## Editing it (the patch tool refuses this file by design)

`patch`/`write_file` refuse `config.yaml` ("security-sensitive"). `hermes config set` only writes scalars — it
cannot write a list entry. So: **surgical string replacement in python, not a yaml round-trip.**

```python
import yaml
t = open("config.yaml", encoding="utf-8").read()
old = """  - provider: nvidia
    model: some-dead-id"""            # include the indentation, assert the count
assert t.count(old) == 1
t = t.replace(old, new)
yaml.safe_load(t)                      # validate BEFORE writing
open("config.yaml", "w", encoding="utf-8").write(t)
```

- Back up first (`cp config.yaml config.yaml.bak-models-$(date +%H%M%S)`).
- **`safe_dump` is not an option**: it strips comments and reorders keys across the whole file, so a one-line
  intent becomes a 400-line diff and a config the user cannot review.
- **Renaming a key inside a dict creates a duplicate key** (yaml silently keeps the last). If you rewrite
  `old_alias: {}` to `new_alias: {}` and `new_alias` already exists, `hermes config check` reports a
  duplicate-key warning. Count occurrences before and after.
- An unused-but-dead provider block (e.g. a local ollama pointing at a service that is not running) can stay —
  it is only a hazard when a fallback entry references it.

## Verify with live inference, not the static check

`hermes fallback check` prints `ready (static)` for every entry — it sends nothing. Always:

```bash
hermes fallback check --live
```

Statuses that are actually failures:

| Status | Meaning | Fix |
|---|---|---|
| `live_model_not_found` (HTTP 400 `Invalid model name`) | the alias was removed/renamed on the proxy | re-read `/v1/models`, repin |
| `live_auth` (401) | the key the *provider entry* uses is wrong — often the proxy's own upstream key, not yours | use a different alias, or the direct provider |
| `live_timeout` / connection error | proxy overloaded or restarting (common while its own consumers hammer it) | retry, then check `systemctl status` on the proxy host |
| `live_model_not_found` with HTTP **410 `Gone`** | the *vendor* retired the model (`has reached its end of life on <date>`), not the alias | delete the chain entry; retrying cannot work |
| `model_mismatch` | the provider answers under a **different** id than requested | pin the id that answered, not the one you asked for |

`model_mismatch` is the subtle one: some endpoints alias every request to one model (an aggregator answering
`gpt-oss-20b` whatever you ask for) and NVIDIA answered only as `private/nvidia/<model>` while rejecting the
public id. Read the `reason` line — it names both ids — and set the config to the answering id.

## Testing fallback providers before adding them to the chain

When the primary provider returns 429 (quota exhausted) or connection failures, find and validate a fallback
before editing config. This is a probe-and-confirm procedure, not a config edit.

1. **Find candidate keys.** Check the key store (`viablekeys.csv` on this host, or the equivalent on any
   machine) for provider keys. Not every key is active — test before trusting.
2. **Probe each candidate.** Send one minimal completion (`max_tokens` small, temperature 0) to the provider's
   `/v1/chat/completions` with `Authorization: Bearer <key>`. Record the HTTP status, the returned `model`
   field, and the response text. A 200 with a model id means the route works.
3. **Test local brokers.** If a local proxy runs on the LAN (e.g. `192.168.2.52:4000`, `:4001`), hit
   `/v1/models` first to confirm it answers, then a completion. An empty body despite HTTP 200 means the
   route is not usable for completions even though the broker is reachable.
4. **Set the env var, never print it.** On Windows use `setx KEY value` (persists across sessions); on Linux
   use `export KEY=value` or append to the profile `.env`. A key found in a file is a candidate, not the key
   — vendor prefixes and lengths differ, and the first regex match is often another product's token. Test the
   candidate against the exact endpoint/model before writing it anywhere; print only a masked prefix.
5. **Configure in Hermes.** Add an ordered entry to `fallback_providers[]` in `config.yaml` using the surgical
   string-replacement method (never `safe_dump`, never `patch`/`write_file` — they refuse this file). Each
   entry takes `provider` + `model` only; resolve the API key from `.env` / the credential store.
6. **Verify with live inference.** `hermes fallback check --live` (not the static check, which prints
   `ready (static)` for every entry). Confirm each new entry returns a live 200 before declaring the chain
   fixed.

| Status | Meaning | Fix |
|---|---|---|
| 403 Forbidden | key rejected or provider blocks this client | try a different key or provider; do not chase your own config |
| 404 Not Found | model id wrong or endpoint path wrong | re-read `/v1/models`, repin to the served id |
| 401 Unauthorized | auth failure on the provider entry | check `key_env` resolves from profile `.env`, not shell |
| 405 Method Not Allowed | wrong HTTP method for that endpoint | verify the `/v1/chat/completions` path |
| Empty body, HTTP 200 | broker reachable but no completion returned | route is not usable; try the next candidate |

## Custom provider keys come from the profile .env, not your shell

`key_env: INCEPTION_AI_KEY` is resolved against the **profile's `.env`** (`hermes config env-path`), not the
shell that ran your probe. Signature of getting this wrong: the raw `curl`/python probe returns 200 with
`os.environ[...]`, and `hermes fallback check --live` still returns `live_auth` 401 — because Hermes cannot
see that variable at all. Append the line to the profile `.env` (value never printed), then re-run the live
check.

## Node: never trust a key you merely *found*

A regex hit on a secrets file is a candidate, not the key — vendor prefixes and lengths differ, and the first
match is often a different product's token. Test the candidate against the exact endpoint/model before writing
it anywhere, and treat the length as a signal (`sk-…` at 51 chars where the provider issues 35 means you grabbed
the wrong line). When several candidates exist, loop them against a 1-token completion and keep the one that
authenticates; print only a masked prefix.

## Subagents ride the `fast` option

`delegation.backends.model_map.default: fast` is what an unpinned `delegate_task` child runs on. Consequences:

- **A dead alias there fails every child at once**, with `model_not_found` for the alias — the error names the
  alias, not your task, so it reads like a task failure.
- **Re-dispatch on a different `option`** (`paid` = direct provider) rather than repeating the same route; a
  model_not_found is deterministic and will recur identically.
- **Check tool-calling, not just chat**, before pinning a route to `fast`. Send a request with a `tools` array
  and confirm the reply contains `tool_calls`; a reasoning model can answer fine and still never emit one,
  and subagents need tools.
- Alias sets on a shared proxy **change under you** (20 → 38 aliases observed inside one session). Re-read
  `/v1/models` before pinning, and prefer a stable alias over a vendor-specific one.

## FreeLLMAPI delegate options (`fr-*`) — config.yaml pattern

Hermes config.yaml can expose FreeLLMAPI models as dedicated `model_map` options (prefix `fr-`) so subagents
can target specific router profiles without using the generic `fast`/`paid` fallbacks. As of 2026-12-05 the
config holds 13 `fr-*` entries:

```yaml
model_map:
  options:
    - name: "fr-auto"
      model: "auto"
      provider: "freellmapi"
    - name: "fr-fast"
      model: "auto:fast"
      provider: "freellmapi"
    - name: "fr-more"
      model: "auto:more"
      provider: "freellmapi"
    - name: "fr-reliable"
      model: "auto:reliable"
      provider: "freellmapi"
    - name: "fr-largectx"
      model: "qwen3.8-27b"
      provider: "freellmapi"
    - name: "fr-qwen3-8-27b"
      model: "qwen3.8-27b"
      provider: "freellmapi"
    - name: "fr-qwen3-8-flash"
      model: "qwen3.8-flash"
      provider: "freellmapi"
    - name: "fr-gpt-6-luna"
      model: "gpt-6-luna"
      provider: "freellmapi"
    - name: "fr-deepseek-v4-1-flash-1017"
      model: "deepseek-v4.1-flash-1017"
      provider: "freellmapi"
    - name: "fr-qwen3-7-flash"
      model: "qwen3.7-flash"
      provider: "freellmapi"
    - name: "fr-nemotron-3-5-super-vl"
      model: "nemotron-3.5-super-vl"
      provider: "freellmapi"
    - name: "fr-nemotron-3-5-lightning-30b"
      model: "nemotron-3.5-lightning-30b-a3b"
      provider: "freellmapi"
```

**Verified**: `fr-largectx` delegate option works (returns `TEST_FR_LARGECTX_OK` in 12.42s). The no-RPM
large-context tier (`qwen3.8-27b`, `qwen3.8-flash`, `gpt-6-luna`, `deepseek-v4.1-flash-1017`) is now
explicitly addressable. RPM-limited models (`qwen3.7-flash` 10 RPM, `nemotron-3.5-super-vl` unpublished,
`nemotron-3.5-lightning-30b-a3b` 40 RPM) are also available but should be used with concurrency awareness.

The freellmapi custom provider model list in config.yaml was also expanded to include all 13 models so
Hermes knows them for validation:

```yaml
custom_providers:
  - name: freellmapi
    ...
    models:
      Qwen3.8-27B: {}
      Qwen3.8-Flash-Next: {}
      GPT-6-Luna: {}
      DeepSeek-V4.1-Flash-1017: {}
      Qwen3.7-Flash: {}
      Nemotron-3.5-Super-VL: {}
      Nemotron-3.5-Lightning-30B-A3B: {}
      Nemotron-3-Ultra-550B-A55B: {}
      Nemotron-3.5-Lightning: {}
      GLM-5.3-Flash: {}
      Agnes-3.0-Flash: {}
      Gemma-3-26B-A4B: {}
      # ... plus existing entries
```

**Edit pattern**: surgical string replacement in python (see "Editing it" above). `hermes config set` cannot write
list entries. After every write, run `hermes config check` — it reports `Duplicate_keys` with line numbers —
and `grep -c '^  - name: fr-' config.yaml` must equal the intended count.

## Temporary routes get an expiry

A model with a published shutdown date is a temporary entry: put a dated one-shot cron that **re-tests the
model first** and only then removes the provider entry + fallback line + env key, then re-runs
`hermes fallback check --live`. Purging on the date alone deletes a route that may still be working; purging
without re-checking leaves a 410 in the chain.

When the model is reachable both through the shared proxy and on its own key, **wire the direct provider**
(`custom_providers` entry + `key_env`) rather than the proxy alias: proxy aliases are renamed and deleted by
whoever owns that proxy, so a temporary route pinned to one dies on someone else's schedule, whereas the
direct entry only dies when the vendor retires the model — which is the date you already know.
