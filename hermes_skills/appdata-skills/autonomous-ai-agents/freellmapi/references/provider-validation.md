# Validating and wiring providers into the :31415 router

Hard-won on 2026-12-07, each rule paid for by a wrong conclusion that had to be retracted.

## The only valid test

`GET /v1/models` proves NOTHING. These serve it unauthenticated: SambaNova, ModelScope, crowllm,
freeinference, voidai, mnnai, dahl, zukijourney, baxia-style relays. A 200 from the catalogue is a
public model list, not a working credential.

Validate with, in this order:
1. `GET {base}/models` — only to learn ids and whether auth is even required (401/403 here means a real,
   auth-gated provider; 200 means either open or a public catalogue — assume public until proven).
2. `POST {base}/chat/completions` with a tiny prompt — the only pass/fail that counts.
3. A tool call (`tools=[{...}]`, expect `finish_reason=tool_calls`) if the route is for agentic work.
4. A long-prompt probe for context (Hermes refuses <64000 tokens).

## A model answering is not the key answering

The router substitutes platforms freely. Asking for `openrouter/free` may be served by kilo; asking for
`nvidia/nemotron-3.5-lightning:free` by kilo or custom. To prove a *specific* key serves, request an id
that exists on that platform and nowhere else:

```sql
SELECT model_id FROM models WHERE platform='<plat>' AND enabled=1
 AND model_id NOT IN (SELECT model_id FROM models WHERE enabled=1 AND platform!='<plat>');
```

Then check `requests` for `platform=<plat>, key_id=<id>, status=success`. Anything else is inference.

## Wiring quirks

- `POST /api/keys` validates `platform` against a fixed slug enum. Providers not in it (sambanova,
deepinfra, novita, together, xai, most relays) must be added as `platform="custom"`.
- `POST /api/keys` SILENTLY IGNORES `baseUrl`/`apiUrl`. Set `api_keys.base_url` directly in the DB for a
custom key, then let the health sweep discover models.
- Manual `INSERT INTO models` needs `intelligence_rank`, `speed_rank`, `size_label` (NOT NULL). Prefer
letting discovery populate rows.
- `POST /api/keys/custom/discover-models {keyId}` answers `400 "<platform> models come from the catalog,
not from the provider's model list"` for catalog-sourced platforms (cerebras, orcarouter, speka). Those
cannot be refreshed from the UI at all — not an allowlist problem, a design one.
- A **healthy key with no enabled model row** routes nothing and looks fine everywhere. Detect with:
```sql
SELECT k.id,k.platform FROM api_keys k WHERE k.enabled=1
 AND k.platform IN (SELECT DISTINCT platform FROM models)
 AND NOT EXISTS (SELECT 1 FROM models m WHERE m.platform=k.platform AND m.enabled=1);
```
Restrict to chat platforms or search/speech/embedding services flood the result.
- Keys are encrypted at rest; you cannot copy a credential between rows by SQL. Use `PATCH /api/keys/:id
{key}` (mint a desktop session first by inserting a sha256 token hash into `sessions`).
- `PUT` is not implemented on `/api/keys/:id`; `PATCH` is. Rewiring a dead key in place keeps its model rows.

## Provider notes (2026-12)

- **Apertis** `https://api.apertis.ai/v1` — works. `gemini-3.5-flash-lite` tool-calls in ~1 s, accepts
  60,010-token prompts; `gpt-oss-120b` and `gpt-6-luna` also tool-call. `claude-haiku-4.5` 502s,
  `qwen3.5-9b` throttles ("9 keys are paused"). It is a relay, so per-model capacity is volatile.
- **Together** `https://api.together.xyz/v1` — the $0 model `Prism-ML/Ternary-Bonsai-27B` works after a
  $15 minimum top-up; it is a reasoning model, needs `max_tokens>=900` or it returns empty content with
  `finish_reason=length`, and ~40% of calls spuriously 402 `credit_limit` even when funded.
- **OpenRouter** — a `$0` key limit means free ids only; paid ids answer `403 "Key limit exceeded
  (total limit)"` by design. `GET /api/v1/key` returns `free_model_daily_requests {used,limit}`.
  Revoked keys answer `401 "User not found"` on `/api/v1/key`. Check every copy of the credential store
  (including backups) before declaring a platform dead.
- **Nebius Token Factory** — paid only: signup needs a promo code or card, and inference is not in the
  documented "free of charge" list.
- **GitHub Copilot** — no API. PATs get `400 "Personal Access Tokens are not supported"`, `gh` OAuth
  tokens get `403` citing the scraping ToS. Copilot credits are client-only.

## Catalogue reality check

Of ~5,400 enabled models, only ~384 clear 64K context — most of the catalogue is <32K and Hermes rejects
it. `supports_tools=1` is a claim: ~4,650 rows advertise it while a forced-tool probe finds 2-4 domains
that actually return a tool call.
