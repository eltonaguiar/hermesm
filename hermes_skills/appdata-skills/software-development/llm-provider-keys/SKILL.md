---
name: llm-provider-keys
version: 1.0.0
author: Hermes Agent
license: MIT
description: Use when verifying or fixing AI provider API keys in Hermes.
metadata:
  hermes:
    tags: [api-keys, credentials, providers, hermes-gateway]
    related_skills: [hermes-agent, llm-router-model-config]
---

# LLM Provider API Keys — locate, verify, repair

## When to Use
- A gateway fallback provider fails auth (401 INVALID_TOKEN, "sign in again", etc.) and you must check whether the key is the cause.
- The user asks to verify a provider key or cross-reference it against a key inventory (e.g. `Desktop/viablekeys.csv`).
- You need to find where a given provider's key actually lives on this Windows host.

## Procedure
0. **Never report a key dead from one probe.** Enumerate EVERY key-shaped token across EVERY copy of the vault (live store, `*_clean`, `Temp/<audit>/`, repo mirror — full paths, newest `mtime` first) and probe each distinct value against the real completion endpoint. Only when every distinct value fails do you say the provider is out; a single 401 is an observation, not a verdict. Getting this wrong is the most expensive mistake in this skill: it sends the user hunting for a key they already have, and they are right to push back on it.
1. **Find the credential source**: read `AppData/Local/hermes/auth.json` → `credential_pool.<provider>` → `.source` (usually `env:VAR_NAME`) and `.base_url`. Never print values — mask (prefix + suffix) in output.
2. **Resolve the actual value**: the env var is injected at gateway startup, so it is frequently NOT in your interactive shell. Resolved snapshots live in `AppData/Local/hermes/cache/terminal/hermes-snap-*.sh` as `declare -x VAR="..."`; grep those files (masked).
3. **Cross-reference known key stores**: `Desktop/viablekeys.csv` (label column), `~/.config/<app>/` configs and their `*.bak*` files, `diag/providers.json` (catalog: `configured` marks providers that have a key present), and desktop-app AppData dirs (`Local Storage/leveldb`, `Cache/Cache_Data`).
4. **Test against the REAL completion endpoint — never only `/models`**: many gateways serve `/models` publicly, so it returns 200 even with a dead key. Use `POST <base_url>/v1/chat/completions` with a one-line prompt, `max_tokens` >= 300 (reasoning models burn a small budget on hidden reasoning and return 200 with empty `content`), header `Authorization: Bearer <key>`. Diagnosis: 401 INVALID_TOKEN = dead key; 200 = valid; 402 = valid but out of credit; 400 carrying a billing `code` (`Arrearage`, `BudgetLimitExceeded`, `insufficient balance`) = valid key on a blocked account — read the JSON error `code`, not just the status, and report the billing state instead of hunting a new key.
5. **Make a fix stick**: persist at the Windows user level with `setx VAR "value"`. Verify via `reg query "HKCU\\Environment" /v VAR` — in git-bash use a single backslash inside the double-quoted path; `//v` fails with "Invalid syntax". `setx` only affects newly started processes: the running gateway keeps its startup env until restart, so never claim the fallback is live until the environment refreshes.

## Pitfalls
- **Live-probe EVERY candidate key, not just the first found** — key stores often hold several keys per provider (one rotated/live, one dead). Each candidate must be tested against the real chat-completion endpoint; wire only the one that returns 200, and purge dead variants from `.env` so a stale key cannot shadow the live one.
- **A cron auto-adjust script can silently revert your fallback chain.** A periodic `adjust_fallbacks.py`-style job overwrites `fallback_providers` with its own hardcoded `DESIRED_FALLBACK_CHAIN`. When changing fallbacks, edit BOTH the script's desired chain and the config, then run the script once to confirm it reports "already matches" (no write).
- **Delegation options must have unique (provider, model) pairs.** Duplicated pairs under multiple option names make parallel dispatch call the same model repeatedly and stall/429 together. Dedupe the options list and verify with a Counter over (provider, model) before dispatching.
- **The auxiliary compression model must have ≥64K context.** If `auxiliary.compression` resolves to a sub-64K model (e.g. a 26K model), every context-compression attempt throws ValueError and the session retries forever. Set it to a 1M-ctx model and confirm the `context_length` hint ≥ 64,000.
- A provider flagged `configured` in `diag/providers.json` can still carry a dead key in its env snapshot — configured ≠ valid.
- If the user insists a key exists but every checked store fails, keep digging (app config backups, other catalogs) before concluding it is absent — a stale backup often holds the real key.
- `/models` returning 200 proves nothing about auth; always probe chat completions. Prove it rather than assume: re-send `GET /models` with `Authorization: Bearer definitely-not-a-key`. If that still returns 200, the catalogue is unauthenticated and the listing is zero evidence of a live credential — send the real chat call.
- **A 400 "does not support completions requests" is a wrong endpoint, not a dead key.** Some providers expose non-chat models (decision/classifier/reranker APIs) on the same host behind a different path. Before retrying auth or swapping keys, read the provider's launch post or API docs for the actual endpoint and body shape, then probe that path. Classification stays the same afterwards: 401 = dead key, 402 = no credit, 400-with-endpoint-name = the model is simply not chat.
- **Search credential stores by full path, never by basename.** Several copies of the same filename (live store, `Temp/<audit>/` copy, repo mirror) make a basename-only search report a line number from the wrong file and conclude a live key is dead. Print the path with every hit, compare `mtime`, and treat a copy annotated `- Rotated <date>` as NEWER than the live file until a probe says otherwise.
- **Read the label's whole line, not just the following line.** Annotations like `LABEL - Rotated Dec 5 2026 <key> <key2>` carry two keys inline; a parser that only reads the next non-empty line silently skips them. Extract every `sk-*` token from the label line AND the next few lines, then probe each distinct value.
- **A 200 from `/models` can still block the provider from being added.** Routers validate a custom provider by parsing `GET {base_url}/models` as an OpenAI model list (`hasModelList` → `data[]`); a gateway that answers 200 with its own envelope (`{"code":500,"msg":"Request method 'GET' is not supported"}`, or `records[]`-style catalogs) throws a 502 "did not return a model list" and never saves the provider. Distinguish it from a dead key by calling `/chat/completions` directly: 200 there means the key is fine and the discovery shape is the blocker — put an OpenAI-shaped shim in front rather than retrying the add.
- **The base URL's path segment is part of the contract.** Providers that look "unreachable" are often one path element off (`/api/v1` vs `/v1`); the site root answering 308/HTML means you hit the web app, not the API. Confirm the exact base with a successful `POST …/chat/completions` before blaming auth, model ids or the router.
- **Do not stack multiple fallback entries behind the same provider/router.** If several consecutive `fallback_providers` entries point at one router (e.g. five `custom:freellmapi` models), a router-level exhaustion — `chain_exhausted`, "N keys are paused by provider free limits" — fails every one of them in a row and the user sees a visible fallback cascade on each request. Rebuild the chain with distinct providers, and live-probe each candidate (`POST <base>/v1/chat/completions`) before writing it; drop or sink the dead ones (`401` key, `410 Gone` endpoint, `400`/timeout) rather than leaving them to burn an attempt every call. Keep the chain short — only verified-healthy routes — and order it by the user's standing preference.
- **When the user says 'we hit our limit', check the original claim and then probe live — do not repeat remembered quota state.** `session_search` for the earlier statement, then call the provider's usage/spend endpoint (for Ollama Cloud: `GET https://ollama.com/api/usage?range=7d|30d` with the key; bogus key -> 401) plus a chat completion. A remembered balance/quota figure goes stale as soon as the account is topped up; proving spend is still climbing with 200s beats repeating the old number.
- **A 200 with empty `content` from a reasoning model is budget starvation, not a dead provider.** Models that return a `reasoning` field (Ollama Cloud `:cloud` models, DeepSeek-R1-style, etc.) spend `max_tokens` on hidden reasoning first; with a tiny cap you get `finish_reason: stop`, `content: ""`, HTTP 200. Re-probe with `max_tokens` >= 300 and inspect the `reasoning` field before concluding anything.
- Low-credit/subscription models return 402, not 401 — that is a different fix (add credits or switch to a free model alias).
- Never echo full key material; mask in commands and output.

## References
- `references/kilo-gateway.md` — Kilo Gateway specifics (URL, model aliases, free-vs-paid behavior, where kilo keys live on this machine).
- `references/provider-endpoint-map.md` — verified per-provider endpoints/models (DeepSeek, Kimi, SubQ, Kilo, Nous, NVIDIA, LLMTR/BİLGE) and the dbpasses key-annotation convention.
- `references/flaq-ai.md` — flaq.ai: base `https://api.flaq.ai/api/v1`, `-text-to-text` model-id suffix, POST-only catalog, why OpenAI routers reject it, and the local shim that makes it addable.
- `references/ollama-cloud.md` — Ollama Cloud: three-probe health check, the reasoning-token empty-content trap, and `/api/usage` spend semantics (no balance endpoint; identical usage across keys = same account).

## User provider preference (current)
- DeepSeek (`https://api.deepseek.com/v1`, `deepseek-chat`) is the PRIMARY provider; mercury-3 is its first fallback. Keep this ordering when editing `model.default` / `fallback_providers`, and do not regress it to mercury-primary.
