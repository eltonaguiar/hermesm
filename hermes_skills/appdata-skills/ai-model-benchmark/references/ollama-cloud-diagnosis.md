# Ollama Cloud (ollama.com) diagnosis

Scope: deciding whether an Ollama Cloud key works and why chat calls fail. Applies to any
OpenAI-compatible cloud endpoint that splits model-listing from inference auth.

## Endpoint behavior matrix

| Probe | Result | What it means |
|---|---|---|
| `GET /v1/models` (no auth) | 200 | **The catalog is public.** A 200 here proves NOTHING about the key. |
| `POST /v1/chat/completions` with key | 401 Unauthorized | Key is wrong/expired/not for this account. |
| `POST /v1/chat/completions` with key | 429 "monthly usage limit reached" | **Key is valid** but the account's credit allowance is exhausted. Add credits or wait for reset. |
| `POST ...` with a bare model id (e.g. `qwen3:8b`) | 404 "model ... not found. Try ...:cloud" | Cloud model IDs require the `:cloud` suffix. List `/v1/models` and use the exact id (e.g. `glm-5.3-flash:cloud`). |

So: never validate a key with `/v1/models`; it is public. Always validate with a chat call using
a real `:cloud` model id. Treat 429 as a credit problem, not a key problem.

## Diagnosing account spend

The authenticated `GET /api/usage` endpoint returns 7-day bucketed usage:
`{totals:{usage_usd, request_count, input_tokens, output_tokens}, buckets:[...]}`.
Use it to check whether a quota was burned by a runaway loop before blaming the provider.
A single day with tens of thousands of requests and a large `usage_usd` (vs other days near zero)
is an automation loop hitting the endpoint, not normal use — find and kill it before topping up.

## Keys: try all stored candidates, report which worked

Keys live in several places and only some are valid. Gather every candidate (`OLLAMA_API_KEY`
in `.env`, `OLLAMA_ALT` / `OLLAMA_CLOUD_KILO_KEY` in `dbpasses.txt`, keys the user pastes)
and test each against the chat endpoint. Report only the winner and its source — never print key
values. In practice the 57-char `OLLAMA_ALT` line worked while the 82-char `.env` value returned 401
(the .env line was stale). A user-pasted key may be for the same account and hit the same 429.

## Credits top-up unblocks instantly

After the account owner adds credits at `https://ollama.com/settings`, the same key and model id
immediately return 200 (verified). Re-test after a top-up before declaring the endpoint dead.

## Wiring into Hermes

Add a provider with `key_env` pointing at a working key env var:
```yaml
- name: ollama-cloud
  base_url: https://ollama.com/v1
  api: https://ollama.com/v1
  key_env: OLLAMA_CLOUD_KEY
  models:
    glm-5.3-flash:cloud: {}
    gpt-oss:20b:cloud: {}
  model: glm-5.3-flash:cloud
```
Set it via `hermes config set custom_providers '<json list>'` (hand-editing config.yaml is refused).
