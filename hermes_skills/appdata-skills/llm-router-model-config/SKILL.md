---
name: llm-router-model-config
description: Use when a local LLM router or IDE agent rejects a model id.
version: 1.0.0
author: Hermes Agent
license: MIT
tags: [llm, litellm, kilo-code, vscode, model-routing, config-drift]
related_skills: [antigravity-models, vscode-panel-cdp-control, ai-model-benchmark]
metadata:
  hermes:
    tags: [llm, litellm, kilo-code, vscode, model-routing, config-drift]
    category: software-development
    related_skills: [antigravity-models, vscode-panel-cdp-control, ai-model-benchmark]
---

# Local LLM router & agent model config

## When to Use

- A local proxy answers `Invalid model name passed in model=<ID>` (HTTP 400), `ProviderModelNotFoundError`, or `Not Found` for a model the UI claims to offer.
- An IDE coding agent (Kilo Code / Cline / Copilot BYOK) shows a model in its picker that the proxy does not serve, or refuses to switch models.
- You are adding, renaming or retiring aliases, or cutting provider spend.
- One alias returns 401/`InvalidURL` while its neighbours on the same proxy work.
- An agent app refuses to start or lists no models because **its own config file** is invalid (`Configuration is invalid … Invalid input <section>`) or because a provider block points at a dead key — OpenCode, Kilo, Cline, Antigravity all fail this way.

## Prerequisite: Obtain valid API keys before configuration

**Do not attempt to configure the fallback chain without valid API keys.** Provider keys in credential files (viablekeys.csv, snap files) are often:
- Redacted (shown as `sk-...XXXX`)
- Trial keys with expiry dates
- Keys that work for listing models but fail on actual completions

### Key File Locations (Windows Hermes Profile)

| Location | Purpose | Notes |
|---|---|---|
| `C:/Users/zerou/Desktop/viablekeys.csv` | Master key ledger | Columns: platform, key, label, base_url |
| `C:/Users/zerou/Desktop/freellmapi-keys-healthy.csv` | Verified working keys | Current working keys only (health-checked) |
| `C:/Users/zerou/AppData/Local/hermes/cache/terminal/hermes-snap-*.sh` | Session credentials | Contains `declare -x VAR="value"` format, includes API keys |
| `c:/Users/zerou/working_models.json` | Primary model preferences | JSON array of preferred model ids |

### Gateway URLs to Probe

| Gateway | Port | Key Required | Notes |
|---|---|---|---|
| FreelistAPI | 31415 | Yes | Routes to multiple providers with unified `/v1/chat/completions` |
| Hermes Gateway | 4100 | Yes (master key) | Internal routing; needs DATABASE_URL for virtual keys |
| LiteLLM 4000 | 4000 | No | Open, for ollama cloud models |

**Before editing config.yaml:**
1. Identify the required keys from `viablekeys.csv` or terminal snap files
2. **Validate each key with a real completion call** (not just `/models` which is unauthenticated)
3. Set each key in the profile `.env` with its correct variable name
4. Run `hermes fallback check --live` to verify the key is recognized

If a key shows "Invalid API key" or "quota exhausted", obtain a fresh key from the provider's dashboard before proceeding.

## The name must agree in four places

1. **Proxy config** — deployments + `model_name` aliases; this is what `/v1/models` advertises.
2. **Consumer picker config** — the JSON that populates the model dropdown.
3. **Session/task pin** — the model id a specific conversation persists and keeps sending even after you change the dropdown.
4. **Credential env** — which API key each deployment actually uses.

A fix that touches only one of these is not a fix. Most "still broken after reload" reports are place 3; most "works for one alias only" reports are place 4.

## Procedure

1. **Ground truth first.** `curl -s localhost:4000/v1/models` → sorted id list, count it, keep it. Never infer what is served from the config file alone; the running process may predate your edit.
2. **Enumerate the consumers** (paths in `references/kilo-code-surfaces.md`): proxy yaml, the picker JSON for both user and machine scope, and the app's session DB.
3. **Diff every consumer list against the served ids.** Any id present in a consumer but absent from `/v1/models` is a future 400 — count them; non-zero means the job is not done.
4. **Rewrite lists from the served set, not by hand-patching one name.** Hand-adding one alias leaves the other nineteen stale.
5. **Fix the session pins** in the app DB (JSON `{id, providerID, variant}`): map by suffix (`*_LARGE`→`-large`, `*_TOOLS`→`-tools`, else `-fast`) so a resumed session lands on the nearest live model instead of erroring. Back up first; finish with zero invalid pins.
6. **Verify each alias with a real completion** (`max_tokens` generous enough for reasoning models) and log which upstream actually answered — an alias that resolves to a different vendor is a failover, not a success.
7. **Tell the user the consumer must reload.** Picker config is read at extension start; an open task keeps its old pin until re-opened.

## Keep it from drifting again (the durable fix)

A hand-maintained client list is a defect with a delay fuse. Make the proxy the single source of truth and **generate** every consumer list from `GET /v1/models`, then enforce it:

```bash
# regenerate consumer lists from what is actually served (backs up, prints only on change)
python scripts/sync_client_lists.py --proxy http://localhost:4000 \
    --kilo ~/.config/kilo/kilo.jsonc \
    --vscode ~/.vscode-server/data/User/chatLanguageModels.json
```

Wrap that in a **silent hourly cron** (stdout only when it changed something): a job that prints every tick gets muted, and a job that is quiet while the list moved is the whole signal. Done means set-equality per consumer file plus one completion per remaining alias.

## Hermes' own chain (primary / MoA / fallbacks / subagents)

Hermes is another consumer of the same router, so the four-places rule applies — and it has a fifth place:
`delegation.backends.model_map` picks the model **subagents** run on (`fast` is the default for an unpinned
`delegate_task`). Editing is not a yaml round-trip: `patch`/`write_file` refuse the config file. **`hermes config set` CAN write the `fallback_providers` list** — pass it the JSON array as a single argument (`hermes config set fallback_providers '["provider": "custom:mercury", ...]'`) and it rewrites config.yaml; verify with `hermes fallback list`. List-valued keys under `delegation` (e.g. `model_map.options`) are NOT settable this way — for those load the file with `ruamel.yaml` (which
preserves comments and key order — `yaml.safe_load` + `dump` silently strips both),
mutate the dict in place, dump to a buffer and write it back, then re-parse. The shipped
venv's `python.exe` is a launcher stub pointing at the build machine, so run ruamel from
the bundled interpreter (`<app-payload>/tools/python-*/python.exe` with `PYTHONPATH`
set to `<app-payload>/venv/Lib/site-packages`). **`safe_load` alone is not a sufficient gate:** duplicate keys are legal YAML with
last-one-wins, so a rename inside a map (`free-mode-tools: {}` re-pointed at another name) silently
leaves both lines in place and the parse stays green. After every write run `hermes config check` — it
reports `Duplicate_keys` with the line number — and count the key you touched (`grep -c '^<key>:'`
must be 1). If the script asserts before writing, assert on the COUNT, not just on the replacement
having occurred.

- **`hermes fallback check` without `--live` sends nothing** — every entry reads `ready (static)`. Only the live
  pass distinguishes a working route from `live_model_not_found`, `live_auth`, `live_timeout` and
  `model_mismatch`.
- **`model_mismatch` means the provider answered under a different id than you requested** — pin the id that
  answered. Aggregator endpoints alias everything to one model; some vendors only accept a `private/<vendor>/…`
  form of the public id.
- **A custom provider's `key_env` resolves from the profile `.env`, not your shell.** A raw probe returning 200
  while `hermes fallback check --live` returns 401 is that split, not a bad key.
- **Probe each provider with its own key var, or a healthy route looks dead.** The `.env` key name is provider-specific (e.g. mercury uses `INCEPTION_AI_KEY`, subq `SUBQ_API_KEY`, freellmapi `FREEELLMAPI_UNIFIED_KEY`, deepseek `DEEPSEEK_API_KEY`). Probing with the wrong or no key returns a false 401 that reads like a " dead route — resolve the exact var name from the profile `.env` first, then treat a 401 as a bad key until the correct key also 401s.
- **A dead alias in the `fast` option fails every subagent at once** with `model_not_found` naming the alias.
  Re-dispatch on a different option (`paid` → direct provider) instead of repeating the route, and verify
  tool-calling (not just chat) before pinning any model there.
- **Never stack several contiguous fallback slots on the same router/provider** — an exhausted upstream burns every
  back-to-back entry it owns in one cascade. Symptom: a chain with five `custom:freellmapi` entries at the top
  falling through all of them, and the router error `15 keys are paused by provider free limits ... chain_exhausted`.
  Keep ONE slot per independent provider per chain; when the primary fails you want the next *different* provider,
  not four more attempts at the same exhausted one. Diagnose by reading the agent `errors.log` for the
  `chain_exhausted` / keys-paused text before touching the config — a chain that is long because it repeats one
  router is not deep, it is one single point of failure with five faces.

Read the status code before touching anything — the four failure modes have four different fixes:

| reply | means | action |
|---|---|---|
| 400 `Invalid model name passed in model=X` | the alias is not in `/v1/models` | re-pick from the served list; never "fix" the config for it |
| 401 `Incorrect API key` on ONE alias | the upstream key inside the proxy is bad, not your client | repoint the route; do not chase your own config |
| 410 `has reached its end of life …` | the VENDOR retired that model | remove the entry; several entries in one chain can age out the same day |
| 404 `Every routed provider reports the model as not found or removed upstream … catalog entry looks stale; pick another model` | the router still LISTS the alias but no upstream serves it any more | treat the alias as dead and repoint the consumer; `/v1/models` is stale for this id, so a listing is not evidence it works — probe with a real completion before wiring it anywhere |
| 429 with `X-RateLimit-Remaining: 0` | quota window exhausted | read `X-RateLimit-Reset` and route elsewhere until it passes |

Probe with a tools payload (`tools` + `tool_choice: "auto"`), not a plain chat call, before pinning a model
to an option that runs subagents: a model can answer chat perfectly and still return no `tool_calls`, which
only shows up as a subagent that fails on its first tool.

Full procedure, status table and the temporary-route expiry pattern: `references/hermes-model-chain.md`.

## OpenCode (CLI/TUI) as a consumer

Same four-places rule, different surface: config at `~/.config/opencode/opencode.json` (Windows `C:\Users\<user>\.config\opencode\opencode.json` — `%APPDATA%\opencode` is WebView data, not config). `opencode models` is the validation gate; `opencode debug paths|config` dump resolved state.

- **Check the binary before the config**: a stale standalone install can sit beside the on-PATH npm build and the two accept different schemas (1.4.x requires the flat `mcp.<name>` map, 2.x accepts `mcp.servers.<name>`; flat is the cross-version shape).
- **Never give a custom endpoint the id of a built-in provider** (`opencode` = Zen): its `baseURL` override merges in and redirects every built-in model.
- **A masked key (`sk-or-...40ae`) is a placeholder, not a credential** — validate candidates against the vendor's key endpoint before wiring one in.
- **The file can be rewritten under you** by a running process: assert the provider keys survive the write and re-check mtime before declaring it fixed.
- **`opencode run` must be given a closed stdin** (`stdin=subprocess.DEVNULL`, plus `--format json`). With an open pipe it never exits and prints nothing, which is indistinguishable from a dead provider; with stdin closed it answers in about a second. The TUI supplies a real terminal, so a silent TUI is a config/model problem instead — do not chase stdin there.
- **Parse the config before probing the router.** A file that fails `json.load` is ignored and opencode falls back to built-ins, so every custom id reports `Model not found: <provider>/<model>`. On Windows the usual cause is an unescaped path in a string (`"C:\Users\..."` is `Invalid \escape`; it needs `C:\\` or forward slashes).

Paths, state files, flag placement, the hung-CLI triage ladder, and the backup-restore procedure: `references/opencode-consumer.md`.

## FreeLLMAPI (:31415) and APINEX routes

`/v1/models` on the local FreeLLMAPI router advertises thousands of ids, all with `owned_by: freellmapi`.
Provider identity is **not** in the model list, so an id tells you nothing about which upstream will serve it.

- **Check the `model` field of every response before claiming you used a provider.** `auto` (and `auto:fast`)
routes to whichever pool model is healthiest at that moment (measured: `auto` -> `agnes-3.0-flash`), not to the
provider whose credits you intended to spend. A request for a catalog id can come back under a different
vendor's identically-named model (e.g. `free/deepseek-v4.1-flash` answered as
`deepseek/deepseek-v4.1-flash:free`), or 502 for a model the catalog lists.
- **APINEX specifics.** Base `https://api.apinex.bond/v1`; model ids are `free/<name>` from the public catalog
`https://apinex.bond/api/public/models`; key validation is a read-only `GET /balance` (a $0 wallet is valid on Free).
The adapter preserves the `free/` id exactly and treats a substituted paid alias as an error.
- **Never repeat a claimed rate limit without checking `https://apinex.bond/api/public/rate-limits`.** It publishes
`rpmFree: 15, rpmSubscription: 60` (plus per-plan RPM for 30/60/100-day plans), so "we have 60 RPM" is only true
on a subscription tier.
- The router source and its docs are a checkout at `C:/Users/zerou/freellmapi` (`docs/APINEX.md`,
`server/src/providers/apinex.ts`). Keys are stored encrypted in the app's data store - do not go hunting for the
raw key in `.env` files; use the router itself as the client.

## Pitfalls

- **A peer can rewrite the proxy config while you are working, so re-diff before declaring victory.** Another seat re-added retired aliases as fallback chains and dropped three live ones *minutes* after a clean fix, making every client list stale again in the opposite direction. Re-run the served-vs-consumer diff after any other-agent activity, and prefer the generating cron over a one-off patch — a one-off cannot know the file changed underneath it. The change can be a wholesale alias-set replacement rather than an edit: a reprovision took one proxy from 20 to 38 aliases, deleting names that had answered a minute earlier and 401ing a third — so a route pinned during a previous turn is not evidence it still exists, and every pin needs a live probe in the SAME turn you rely on it.
- **A client-list syncer must handle both provider shapes, or it silently writes nothing and reports success.** Kilo's `kilo.jsonc` keeps providers **flat** at `provider.<name>` on one install and **nested** at `provider.local.<name>` on another; a traversal that assumes one shape finds no `baseURL` carrying the proxy port, skips the file, and returns clean. Match on `options.baseURL` containing the proxy port after normalising both shapes, and assert the result equals the served set (or was already equal) before claiming the sync ran — "no change" and "found nothing" are otherwise indistinguishable.
- **The dropdown is not the session.** Changing the model in the UI leaves the conversation's stored id untouched. A failure surfacing from a *compaction / summarization / auto-title* step is that stored pin — fix the DB, not the picker.
- **A recovered key is proven by authenticating it, not by finding it.** When the value is not in
  `.env` and has to be picked out of notes, paste archives or an old transcript, one regex hit is a
  guess: the first candidate from such a file was another vendor's token (51 chars) while the working
  one was 35. Enumerate every candidate, narrow by the vendor's expected prefix and length, then
  probe each with one minimal completion and keep only the one that returns 200 with the expected
  model id. A bad key and an unentitled key look identical until you spend the call.
- **A key exported with its trailing comment is corrupt.** Secrets files annotate values on the same line (`KEY   # free tier`); a naive parser captures the prose. Symptom: one deployment 401s or raises `InvalidURL` while the same provider works elsewhere, and the key length is far above the provider's real length. Validate length, absence of whitespace, and the expected prefix before blaming the provider or the model.
- **Silent failover masks a broken primary.** If a "free mode" alias answers as an unrelated vendor, the primary upstream is failing and you are reading the fallback. Check the returned `model` field, not the status code.
- **Retired upstreams are the only un-fixable case** — remove the alias rather than leaving it; a dead alias is a guaranteed 400 the next time someone picks it.
- **Writing to a live session DB:** set `PRAGMA busy_timeout`, target the one column (`session.model`), and never sweep every text column of a multi-GB DB — that returns hundreds of history hits and no signal.
- **Never print a secret while extracting it.** Read the secrets file in-process (a small script that emits the value straight into an env var) instead of searching it in a way that echoes matching lines into the transcript. If a value does reach output, say so plainly and flag rotation — do not repeat it.
- **A config edit is not a fix until a completion returns 200 for that exact id** and the consumer's list has zero stale ids.
- **Cap every consumer-CLI probe at 45-60s and report between probes.** An agent CLI that is wedged prints nothing, so a long block buys no information — only a stalled turn the user reads as wasted time. Prove the route at HTTP level first (streaming completion, plus once with a tools array); when that returns 200 in under a second, the stall is in the client and belongs in the report, not in another config rewrite.

- **Inline comment parsing in key extraction** — when extracting API keys from credential files, inline `#`/`//`/`;` comments can silently cause parsers to reject valid keys. Always strip comment prefixes before parsing, and validate key length/format independently.

- **Cost unit conversion bugs** — backtesting or cost-model engines may use `cost_bp / 100` when the correct conversion is `cost_bp / 10000` (bp → decimal fraction). Verify the conversion factor matches the engine's expectation; a factor-of-100 error makes all trades appear unprofitable.

- **The 'keyless provider' misconception** — model listing endpoints (`/v1/models`) may be publicly accessible without authentication, but chat/completions endpoints almost always require valid API keys. Never assume a provider is keyless based solely on model discovery; always verify chat access with a minimal completion probe.

## Editing the LAN LiteLLM proxies (gx10 :4000 / :4001)

The two LAN proxies are systemd user services, and BOTH regenerate their config at every (re)start from a base file:

- :4000 — `litellm-4000.service`: `ExecStartPre` runs `tools/sync_ollama_cloud_models.py --no-live`, which rebuilds `litellm_config.nospillover.generated.yaml` from the base `litellm_config.yaml`.
- :4001 — `freellm-proxy.service` (NOT `litellm-4001.service` — that unit does not exist): `ExecStartPre` runs `tools/litellm_dynamic_models.py --base litellm_config.yaml --out litellm_config.runtime.yaml` then `tools/export_env.py`.

Never hand-edit the generated files (`*.nospillover.generated.yaml`, `*.runtime.yaml`) — your edits are wiped on the next restart, and the running process keeps showing the old config. Edit the BASE `litellm_config.yaml`, then `systemctl --user restart <unit>` and verify the regenerated output carried your change (`grep` the generated file after restart, not just the base). Health = `curl http://127.0.0.1:<port>/health/liveliness` and `/health/readiness` → 200.

**LiteLLM `simple-shuffle` demotion needs group-wide weights.** The router picks ONE shuffle metric per model group from the FIRST deployment's keys: if the first deployment carries `weight` the group scores by weight; if it carries only `rpm`, the group scores by rpm and any `weight` on later members is ignored. Setting `weight: 1` on just deepseek while its siblings carry no weight changes NOTHING — the group stays rpm-metric and deepseek keeps equal probability. To demote a model: give EVERY member of the group an explicit `weight` (siblings high e.g. 5, the demoted model 1); the generator's `_normalize_shuffle_metrics` then aligns the group onto the weight metric and the demoted model becomes ~5x less likely. Verify in the regenerated runtime that the demoted model actually shows the low weight.

### LiteLLM master-key auth — triage the three 401 states before touching config

A proxy guarded by a master key rejects any request whose bearer is not that key. The 401 body tells you which state you are in, and each needs a different fix:

- `No api key passed in` — the client sent NO bearer (e.g. a Hermes provider block with no `key_env`). Fix the client: add `key_env: LITELLM_MASTER_KEY` and the var to `.env`.
- `Invalid proxy server token passed. The key does not match the master key, and no database is configured to look up virtual keys. Set DATABASE_URL to use virtual keys` — the client sent a token that is not the master key and no virtual-key DB exists. Either fix the client to use the master key, or enable virtual keys (DATABASE_URL + `/key/generate`). Do not chase upstream keys at this point — auth did not pass yet.
- After a CORRECT master bearer, a 401/402 with a *different* error (`litellm.AuthenticationError: GeminiException...`, `DeepseekException`, etc.) means the proxy authenticated and the **upstream provider key** is failing — separate problem, fix/retire the upstream, not the proxy token.

Get the master key from the RUNNING process, not only the systemd drop-in — a stale process can serve an older key until restarted. Read the listener PID from `ss -ltnp | grep ':<port>'` (`users:(("litellm",pid=<n>,...))`), then `tr '\0' '\n' < /proc/<n>/environ | grep '^LITELLM_MASTER_KEY=' | cut -d= -f2-`. **`cut -d= -f2-` on `Environment=LITELLM_MASTER_KEY=sk-...` keeps the var name** (`LITELLM_MASTER_KEY=sk-...`), which as a bearer fails as an invalid token — use `-f3-`; compare the result to the drop-in value, they should agree.

Which ports require auth is not uniform on one fleet: one router may enforce a master key while a sibling on another port answers with no auth at all. Probe each port with no bearer (401 = guarded, 200 = open) before assuming; for open routers no `key_env` is needed.

## Standing spend preferences

- Keep **ollama cloud**, **deepseek**, **subq** regardless of quota shape.
- Cut providers whose free quota does not refresh daily; treat "no daily refresh" as the default cut criterion.
- Report candidate cuts **grouped per provider** with `KEEP` / `CUT-CANDIDATE` / `NEEDS-CHECK` and one clause of reasoning each, cross-checked against the live model list and the picker config (name any overlap that would break the picker). Propose; the user decides, then apply proxy + picker together in one pass.

## GLM-5.3 Provider Pinning (verified 2026-12-05)

GLM-5.3 is the best large-context model in this router: score 0.908 across 13 providers, ~13.5M tokens/mo usage, no RPM limit. Top pick for sustained large-context work.

Four pinned endpoints confirmed HTTP 200 on 2026-12-05:

- `custom:glm-5.3#dashscope-intl.aliyuncs.com-compatible-mode-v1`
- `custom:glm-5.3#api.b.ai-v1`
- `custom:glm-5.3#tokenharbor.ai-v1`
- `custom:glm-5.3#api.hyperbolic.ai-inference-v1`

Pinning bypasses the unified 13-provider cooldown: when one provider resets, its pinned call succeeds immediately while the unified wait continues.

Short/prefixed forms (`z-ai/glm-5.3:free`, `glm5.3`, `GLM-5.3`) resolve to unified failover (13 routes checked) — unpinned.

## Verification gate

Done means: `/v1/models` count reported; every consumer list has 0 ids outside it; session pins with invalid ids = 0; one real completion 200 for each remaining alias; the consumer reloaded or a new session started.

- `references/kilo-code-surfaces.md` — exact paths, JSON shapes, DB schema, symptom→cause table.
- `references/hermes-model-chain.md` — Hermes' own primary/MoA/fallback/subagent routes: config-edit method, `fallback check --live` status semantics, `key_env`/.env split, temporary-route expiry.
- `references/provider-key-validation.md` — locate a provider key (credential_pool → env var → terminal snap files) and prove it with a chat completion, not `/models`; cross-referencing the `viablekeys.csv` ledger.
- `scripts/model_drift_audit.py` — one-shot diff of served ids vs picker JSONs vs session DB.
- `scripts/sync_client_lists.py` — regenerate the client lists from `/v1/models` (the fix, not the diagnosis); prints only when it changed something, so it works as a silent cron.

## Model ID reference

Working models table (verified 2026-12-05):

| model id | status | notes |
|---|---|---|
| `custom:glm-5.3#dashscope-intl.aliyuncs.com-compatible-mode-v1` | ok | pinned endpoint, confirmed HTTP 200 |
| `custom:glm-5.3#api.b.ai-v1` | ok | pinned endpoint, confirmed HTTP 200 |
| `custom:glm-5.3#tokenharbor.ai-v1` | ok | pinned endpoint, confirmed HTTP 200 |
| `custom:glm-5.3#api.hyperbolic.ai-inference-v1` | ok | pinned endpoint, confirmed HTTP 200 |
| `z-ai/glm-5.3:free` / `glm5.3` / `GLM-5.3` | ok | unpinned — resolves to unified failover, 13 routes checked |
