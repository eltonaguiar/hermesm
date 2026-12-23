# Ollama Cloud (`https://ollama.com/v1`)

Hermes provider block name `ollama-cloud`, key env `OLLAMA_CLOUD_KEY` in
`AppData/Local/hermes/.env`. Models can be named with or without the `:cloud`
suffix (`gpt-oss:20b:cloud` and `gpt-20b` both resolve).

## Verify a key / health in three probes

```python
# 1. Catalogue (NOTE: unauthenticated — 200 proves nothing about the key)
GET https://ollama.com/v1/models            # header: Authorization: Bearer <key>

# 2. Real completion with a generous token budget (>=300)
POST https://ollama.com/v1/chat/completions
{"model":"gpt-oss:20b:cloud","messages":[{"role":"user","content":"What is 2+2? Answer briefly."}],"max_tokens":300,"stream":false}

# 3. Spend/usage — this IS authenticated (bogus key -> 401)
GET https://ollama.com/api/usage?range=24h|7d|30d   # header: Authorization: Bearer <key>
```

## Reasoning-token trap: HTTP 200 with empty content

Ollama Cloud models return a `reasoning` field alongside `content`. With a small
`max_tokens` (e.g. 20) the reasoning tokens consume the budget, `content` comes
back `""` with `finish_reason: stop` and HTTP 200 — looks like a broken provider
but is not. Always send `max_tokens` >= 300 for a liveness probe and read
`choices[0].message.reasoning` to confirm the model was actually thinking.

## `/api/usage` semantics

- Response: `{range, scope:"self", from, until, totals:{request_count, usage_usd,
  input_tokens, cached_input_tokens, output_tokens}, buckets:[...]}`. `range=24h`
  gives hourly buckets; `7d`/`30d` daily; `range=1d` is 400.
- It reports SPEND only. There is no remaining-balance endpoint exposed
  (`/api/account/balance`, `/api/billing`, `/api/limits`, `/api/account`, `/api/user`
  all 404). To answer 'are we over the limit', rely on a live chat 200 plus recent
  `usage_usd` growth, not on a remembered balance figure.
- Two keys that return identical usage are on the SAME Ollama Cloud account
  (a second API key, not a second account) — don't treat it as a fresh pool.
