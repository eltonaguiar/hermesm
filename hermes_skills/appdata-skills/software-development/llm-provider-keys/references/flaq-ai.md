# flaq.ai — endpoint shape, model-id rule, and why OpenAI clients reject it

## Working configuration

- Base URL: `https://api.flaq.ai/api/v1` — the `/api` segment is required.
  - `https://flaq.ai/v1/...` is the marketing site (Next.js); it answers 308 → HTML, not JSON.
  - `https://api.flaq.ai/v1/...` exists as a host but has no such route: `{"code":500,"msg":"No static resource v1/models."}`.
- Auth: `Authorization: Bearer <key>`.
- Chat: `POST /chat/completions` with an OpenAI body. Returns the OpenAI envelope
  (`choices[0].message.content`, `usage`, `chatcmpl-…` id) and supports `"stream": true` SSE.

## Model ids carry an endpoint suffix

flaq names every entry by modality, so chat models are `<vendor-model>-text-to-text`:

```
gpt-6-luna-text-to-text        gpt-5.6-sol-text-to-text
gpt-6-sol-text-to-text         gpt-6.1-sol-text-to-text
claude-sonnet-4.6-text-to-text claude-opus-4.6-text-to-text
gemini-3.5-flash-text-to-text  gemini-3.7-flash-text-to-text
grok-4.6-text-to-text          qwen-3.8-max-text-to-text
```

Bare vendor names (`gpt-4o`, `deepseek-v3`) return HTTP 400 with
`{"error":{"code":"1201","message":"[model] Invalid parameter (e.g. wrong key or value)"}}` —
that error is about the model id, not the key. Reasoning models may spend the whole
`max_tokens` budget on reasoning and return `content: ""` with
`completion_tokens_details.reasoning_tokens > 0`; raise `max_tokens` before concluding the call failed.

## Catalog is POST, not GET

`POST https://api.flaq.ai/api/v1/models` (empty body, or `{"page":1,"pageSize":500}`) returns

```
{"code":200,"data":{"records":[{"provider":"openai","group_name":"gpt-6",
  "models":["gpt-6-luna-text-to-text", ...],"price_info":[...]}]}}
```

89 groups / ~249 models / 20 providers (openai, anthropic, google, x-ai, alibaba, deepseek,
moonshot, z-ai, bytedance, minimax, elevenlabs, …). A default page returns only 12 groups, so
pass `pageSize` when enumerating.

## Why an OpenAI-compatible router refuses to add it

`GET /api/v1/models` answers **HTTP 200** with
`{"code":500,"msg":"Request method 'GET' is not supported","data":null}`.
That is valid JSON with no model array. FreeLLMAPI's discovery path
(`server/src/services/model-discovery.ts :: discoverProviderModels`) does
`GET {baseUrl}/models` → `JSON.parse` → `hasModelList(payload)` and throws
`ModelDiscoveryError(502, "…/models did not return a model list in a format this gateway understands.")`.
The add therefore fails before any chat request is made, and no row appears in
`AppData/Roaming/FreeLLMAPI/freeapi.db`.

Two checks distinguish this from a bad key:
- The chat endpoint returns 200 with the same key → the key is fine, the discovery shape is the problem.
- `GET /v1/models` on the same host returns a `No static resource` envelope → the path is wrong too.

## Shim that makes it addable

`C:\Users\zerou\AppData\Local\hermes\scripts\flaq_openai_shim.py` — serves an OpenAI-shaped
`GET /v1/models` (static chat-id list) and proxies `POST /v1/chat/completions` upstream with the real key.

```powershell
$env:FLAQ_API_KEY = "<key>"
python C:\Users\zerou\AppData\Local\hermes\scripts\flaq_openai_shim.py --port 8099
```

Then register a custom provider with base URL `http://127.0.0.1:8099/v1` and a placeholder key
(the shim injects the real one). Verified: 20 models discovered, chat returns content.

## Upstream fixes worth asking for

- flaq: serve `GET /api/v1/models` as `{"data":[{"id":…}]}` or publish a `/v1` alias.
- Routers: accept `records[].models[]` envelopes, and allow a manual model list when discovery
  fails instead of blocking the provider add outright.
