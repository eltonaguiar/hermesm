# Live endpoint inventory — what's running where

When the ask is "list all our local model servers, their IP/base URL, and whether
they're up" (or a page/table of them), sweep instead of guessing from memory.

## Probe sweep

For each candidate port on each host, GET `/v1/models` (no auth needed for local
engines) and read the raw body — the JSON shape identifies the engine:

```bash
for p in 11434 1919 4000 4001 8000 8080 8100 8101 8102; do
  curl -s --max-time 3 "http://<host>:$p/v1/models"
done
```

## Engine signatures (JSON shape -> engine)

- **Ollama**: `{"object":"list","data":[{"id":...,"owned_by":"library"}]}`
- **FreeToken**: `{"object":"list","data":[{"id":...,"owned_by":"FreeToken","max_model_len":...}]}`
- **Strata**: `{"object":"list","data":[{"id":...,"owned_by":"strata","status":{"value":"loaded"}}]}`
- **FreeLLMAPI router (ports 4000/4001)**: `{"data":[...]}` with `owned_by:"openai"`
  and `ULTRA_FREE_*` / `free-mode` / `paid-mode` / `hybrid-model` aliases. This is a
  router, NOT vLLM, and NOT LiteLLM.
- **Empty data** (`{"object":"list","data":[]}`) = engine is UP but no model
  resident (idle) — e.g. a Strata listener with nothing loaded.

## Status semantics

- 200 + non-empty data = running / serving
- 200 + empty data = up / idle (no model resident)
- 000 / connection refused = not listening
- 404 on `/v1/models` = alive but not an OpenAI-compatible model API (e.g. a CDP
  browser debug port)

## This user's known layout

- Windows `127.0.0.1`: Ollama `11434`, FreeToken `1919` (WSL2), FreeLLMAPI router
  `4000`/`4001`, Strata `8102`
- Linux gx10 `192.168.2.52`: Strata `8101` (IQ3_S loaded), Ollama `11434`,
  FreeLLMAPI router `4000`/`4001`

## The /v1 base-URL trap

Strata (and most custom engines) answer BOTH `/models` and `/v1/models` with 200.
An OpenAI-compatible client (Zoo Code, Cline, etc.) therefore lists models fine even
when its Base URL omits `/v1` — but chat calls then go to `/chat/completions` and
404. Rule: require the `/v1` suffix in the Base URL, and validate a provider setup
with a CHAT call, not the models list.
