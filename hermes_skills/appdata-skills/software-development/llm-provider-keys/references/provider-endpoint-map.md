# Verified provider endpoints & key quirks (probed 2026-12-06)

Live-probe each key against a REAL chat-completion call before wiring it. These
are the endpoints/aliases verified to return 200 with the current keys; health
changes daily, so a probe is still the source of truth before routing.

## DeepSeek (primary provider)
- Endpoint: `https://api.deepseek.com/v1/chat/completions` (also works without `/v1`).
- Models: `deepseek-chat` (primary default), `deepseek-reasoner`.
- Fresh key format `sk-...`, currently primary `model.default` with mercury-3 as first fallback.

## Kimi / Moonshot (platform.kimi.ai console key)
- **Working endpoint**: `https://api.kimi.com/coding/v1` with model `kimi-for-coding`.
- Standard moonshot/kimi endpoints REJECT this key: `api.moonshot.ai/v1` → 401 Invalid
  Authentication; `api.kimi.ai/v1` and `www.kimi.ai/v1` → 403 Cloudflare 1010.
- Do not extend `KIMI_API_KEY` to `api.moonshot.ai` — that endpoint takes a different key family.
- Key prefix `sk-kimi-...` (dbpasses line ~551 on gx10) is the platform.kimi.ai console key.

## SubQ
- Two different APIs on one host — using the wrong one looks like a dead key.
- **Chat**: `https://api.subq.ai/v1/chat/completions` serves `subq-savant-1.4` and
  `subq-savant-latest` (200, well under 1 s). These are the only chat-capable ids.
- **Decisions**: `POST https://api.subq.ai/v1/systemone` serves `subq-snap-1.3` /
  `subq-snap-latest`. Snap is a DECISION model and answers chat with
  `400 Model 'subq-snap-1.3' does not support completions requests` — correct behaviour,
  not an auth failure.
  Body: `{"model":"subq-snap-1.3","state":"<text to judge>","questions":{"<name>":
  {"type":"noul|choice|score","instructions":"...","criteria":{...}}}}`. `questions`
  MUST be an object keyed by name; a list is rejected `422 "questions: must be object"`.
  Returns `{answers:{<name>:{type,choice,probabilities{...},confidence}},usage}`.
  Limits: 256 questions / 2,500 options / 16 images / ~384K ctx. Useful as a router
  (one `choice` question over candidate model ids returns calibrated probabilities)
  and as a pass/fail gate (`noul`).
- `/v1/models` is PUBLIC on api.subq.ai (`200` with no Authorization header at all),
  so it never proves a key works.
- Duplicate id spellings are not equal: `subquadratic/subq-savant-1.4` 502,
  `subq/savant-1.4` 429, `subquadratic/subq-savant-1.4:free` 429 — only the bare
  `subq-savant-1.4` / `subq-savant-latest` pair serves. Disable the rest so they cannot
  become dead hops in a pool.
- Keys are labelled `SUBQ Token` / `SUBQ_API_KEY_FREE` with `- Rotated <date>`; older
  copies are revoked on the provider side (401 `API key is not active`), which reads
  exactly like a bad paste — check the console's key list for `revoked` vs `active`
  before re-hunting.

## Kilo
- Gateway: `https://api.kilo.ai/api/gateway/v1`; free alias `kilo-auto/free`
  (paid `kilo-auto` may 402 low-credit). Rotated key in dbpasses under
  `KILOCODE_API_KEY - Rotated Dec 5` marker. See `references/kilo-gateway.md`.

## Nous
- Inference: `https://inference-api.nousresearch.com/v1`; free model
  `stealth/tinsel-alpha` (1M ctx) verified 200. `upstage/solar-mini-4-5:free`
  errors "missing tags" on a bare chat completion — use tinsel-alpha.
- The anonymous portal token (auth.json `providers.nous`) is NOT a valid inference
  key (401) — a real portal/inference key (`sk-nous-...`) is required.

## NVIDIA
- Endpoint: `https://integrate.api.nvidia.com/v1`; `nvidia/nemotron-3-ultra-550b-a55b`
  verified 200. Key prefix `nvapi-...`.

## Apinex (apinex.bond)
- Endpoint: `https://api.apinex.bond/v1`; the bare `https://apinex.bond/v1` answers the same, so
  a base-URL mismatch is not the thing to debug first here.
- `GET /v1/models` with the key → 200, 49 ids, including a **`free/` tier** (`free/deepseek-v4.1-flash`,
  `free/glm-5.3`, `free/kimi-k3`, `free/gpt-6-luna`, `free/qwen-3.8-max`, …).
- **The catalogue is not the usable set.** `free/gemini-3.8-flash` answers
  `402 billing_error: "This model is currently available only with a subscription"` while its
  `free/*` neighbours run at `usage.cost_tokens = 0` in 1–3 s. Probe a real completion per model
  and wire only the ones that answer; a plan-level quota (millions of free tokens) says nothing
  about which individual model ids are serverable.
- Key location: `APINEX.BOND_APINEX_BOND_API_KEY` in `~/dbpasses.txt` on the gx10 host; call it
  from that box rather than copying the key around.
- It is not registered in Hermes' provider list, so `delegate_task` cannot target it. Drive it over
  HTTP from a script (`POST /v1/chat/completions` with `Authorization: Bearer`) and treat the
  returned text as the deliverable.

## LLMTR (llmtr.com)
- Catalog `GET https://llmtr.com/v1/models` is public (200, hundreds of ids, pricing on the row).
  A `$0` id in that list is not a usable second-opinion model until `POST /v1/chat/completions`
  with `Authorization: Bearer <LLMTR_API_KEY>` returns a real answer.
- Chat without a key is `401 Missing API key` / dummy Bearer is `401 Invalid API key`.
  Keys look like `llmtr-<hex>`; they live in the FreeLLMAPI pool (`platform: llmtr`), not in Hermes `credential_pool` unless you set `LLMTR_API_KEY`. The local `:31415` catalog will 404 `llmtr/*` until that platform is wired there — probe LLMTR directly, not the router.
- Hosted BİLGE (`llmtr/bilge-9b-base`) is a *base* completer (40k ctx, $0, "Sohbet etmez"). Instruct/system prompts come back empty or as prompt-continuation garbage; few-shot Q/A copies the last pattern. Do not put it on a double-check / critic hop. Weights for the rest of the family (1B/27B/translate/embedding) are on bilge.gov.tr; they are not on this catalog until listed.
- Never echo the key; never write it to COMS or git.

## Key location convention (this machine)
- Live keys are annotated `- Rotated <date>`; the value is usually the line directly under
  the label, but some labels carry the key(s) INLINE on the same line, and a line can hold
  two keys. Extract every `sk-*`-shaped token from the label line and the next few lines.
- The same filename exists in several places (live store, `Temp/<audit>/` copy, repo
  mirror). Always report full paths, newest `mtime` first; a rotated key that never reached
  the live store is a common cause of "the key is dead".
- Provider blocks in `config.yaml` reference a `key_env` variable that the .env file
  supplies; never commit key material to repo files.
