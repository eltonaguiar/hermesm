# Verified provider endpoints for FreeLLMAPI's platform catalogue

Every row was confirmed by an actual HTTP request: either a real model list came back, or an
auth error naming that host. `api.<name>.ai` is a guess more often than not — several
providers answered correctly on a completely different domain.

## OpenAI-compatible chat providers

| provider | base URL | notes |
|---|---|---|
| google (Gemini) | `https://generativelanguage.googleapis.com/v1beta/openai` | OpenAI-compat surface; keys are now `AQ.`-prefixed (OAuth-ish bearer) after a rotation — old `AIzaSy` keys 400 "invalid API key"; `gemini-2.0-flash` is decommissioned (404), use `gemini-2.5-flash` (200) or `gemini-3.8-flash`. **Native `v1beta` completions require the `x-goog-api-key` header** — `?key=` query or `Authorization: Bearer` returns 401 "API keys are not supported by this API" even for a VALID key; probe with the header or you will mis-declare a live key dead |
| cloudflare workers ai | `https://api.cloudflare.com/client/v4/accounts/<ACCT_ID>/ai/v1` | token authenticates fine (GET `/models` → 405 = method not supported, auth passed); use POST `/chat/completions`; daily free cap ~10k neurons → 429 |
| g4f | `https://g4f.space/v1` | free tier: `auto` serves `particle-ai/particle-1:free`; explicit `srv_monk1pkz433a519ff2be:openrouter/free` answers 200; paid names (`gpt-4o-mini`/`gpt-4`) are 402 |
| groq | `https://api.groq.com/openai/v1` | many catalogue ids decommissioned; pick from live `/models` |
| mistral | `https://api.mistral.ai/v1` | 402 once credits are gone |
| nvidia | `https://integrate.api.nvidia.com/v1` | `/models` includes non-chat (starcoder etc.) → 404 on chat |
| cerebras | `https://api.cerebras.ai/v1` | 402 when free quota is gone |
| openrouter | `https://openrouter.ai/api/v1` | PAID and FREE keys are different rows; the paid one exhausts; `baidu/ernie-5.5-flash-preview:free` and `nvidia/nemotron-3.5-lightning:free` both answer 200 on the FREE key |
| numes | `https://api.numes.ai/api/v1` | free: `amazon/ergo-1.0:free`, `deepseek/deepseek-v4.1-flash:free`; free tier flaky (`provider_overloaded` 429s) — retry with backoff |
| infron | `https://llm.onerouter.pro/v1` | needs browser User-Agent (Cloudflare 1010 otherwise); balance gate `https://api.onerouter.pro/v1/balance`; standard `:free` models need $5+ held balance (never consumed) |
| apinex | `https://api.apinex.bond/v1` | free `free/*` models need $7+ top-up (25M tokens/day); daily check-in is dashboard-only — NO API route exists (all probed /checkin* → 404); some `free/*` rows are subscription-only (`allowFree:false`) |
| deepseek | `https://api.deepseek.com/v1` | `/v1/models` works; chat needs `deepseek-chat` |
| aimlapi | `https://api.aimlapi.com/v1` | largest catalogue seen (~1,500 ids) |
| siliconflow | `https://api.siliconflow.com/v1` | **not** a platform id in the app catalogue |
| modelscope | `https://api-inference.modelscope.cn/v1` | `ms-` token lists models but **401s on chat**; needs an inference access token |
| nous | `https://inference-api.nousresearch.com/v1` | Hermes-* models |
| deepinfra | `https://api.deepinfra.com/v1/openai` | verified free chat models: `deepseek-ai/DeepSeek-V3`, `meta-llama/Llama-3.3-70B-Instruct`, `mistralai/Mixtral-8x7B-Instruct-v0.1`, `Qwen/Qwen2.5-72B-Instruct` — all answer 200 |
| qwen (DashScope intl) | `https://dashscope-intl.aliyuncs.com/compatible-mode/v1` | |
| kimi / moonshot | `https://api.moonshot.ai/v1` | **`.ai` works, `.cn` 401s** for the same key (platform console keys `sk-ms-…` answer `.ai` only); `api.moonshot.cn` returns 401 "Invalid Authentication" even for a valid key — probe `.ai` first |
| cohere | `https://api.cohere.ai/compatibility/v1` | native API is `/v1/models` + `/v1/chat`, not `/v1`; trial keys cap at 1000 calls → 429 "You are using a Trial key" — the trial is **per-account**, so a brand-new key does NOT reset an exhausted trial |
| fireworks | `https://api.fireworks.ai/inference/v1` | account-level suspension **412** (e.g. `CREDIT_DEPLETED`) kills every key on the account regardless of freshness — fix at the billing page, not by rotating keys |
| lucidity | `https://composite.lucidity.sh/v1` | ~1,420 ids; `api.lucidity.ai` is dead |
| xkiro | `https://api.xkiro.com/v1` | `xkiro.com/register` |
| router9 | `https://api.router9.com/v1` | `api.router9.ai` is NXDOMAIN |
| novai | `https://aiapi-pro.com/v1` | `novai.ai` is dead |
| septor labs | `https://api.septorlabs.com/v1` | `api.septor.ai` is NXDOMAIN |
| silvr ai | `https://api.silvrai.net/v1` | `silvr.ai` is an unrelated shopping app |
| speka | `https://speka.me/v1` | `speka.io` is a parked page |
| typhoon | `https://api.opentyphoon.ai/v1` | live; earlier "nothing decisive" was a client timeout |
| sealion | `https://api.sea-lion.ai/v1` | key-gated |
| zhipu (BigModel) | `https://open.bigmodel.cn/api/paas/v4` | intl: `https://api.z.ai/api/paas/v4`. **Path is not `/v1`** |
| logfare | `https://logfare.ai/v1` | `api.logfare.ai` is a dead end |
| unorouter | `https://api.unorouter.com/v1` | |
| llm.kiwi | `https://api.llm.kiwi/v1` | |
| meldport | `https://api.meldport.com/v1` | |
| opencode zen | `https://opencode.ai/zen/v1` | anonymous chat returns 429 `FreeUsageLimitError` |
| aclide | `https://aclide.com/v1` | |
| onomeo | `https://onomeo.com/v1` | `api.onomeo.com` 404s |
| sail research | `https://api.sailresearch.com/v1` | primary path is `/v1/responses`, not chat |
| volcengine ark | `https://ark.cn-beijing.volces.com/api/v3` | CN account required |
| iflytek spark | `https://spark-api-open.xf-yun.com/v1` | |
| baidu qianfan | `https://qianfan.baidubce.com/v2` | CN account required |
| amd radeon | `https://developer.amd.com.cn/radeon/api/v1` | **China site only**; global `radeon.ai` is marketing |
| zro (moonmath) | `https://zro.moonmath.ai/v1` | `moonmath.ai/v1` is a different, 401ing host |
| waterfall | `https://api.getwaterfall.org/v1` | x402 USDC pay-per-call, **no free key exists** |
| bytez | `https://api.bytez.com/models/v2/openai/v1` | auth-only check `GET /models/v2/list/tasks` → 200 = valid key; fresh accounts serve an EMPTY catalog → documented ids (`Qwen/Qwen3-4B`, `google/gemma-3-4b-it`) 404 "Model does not exist" until models are added via the dashboard; **not** a platform id in the app catalogue |
| gonkabroker | `https://proxy.gonkabroker.com/v1` | custom platform row (api_keys id 108) + 3 model rows wired 2026-12-06 (new key). Free tier ~6 RPM per model (429 `rate_limit_exceeded` beyond). Verified: `deepseek-ai/DeepSeek-V4-Flash-0731` (200, fast), `zai-org/GLM-5.3-Flash` (200, reasoning model — content arrives after reasoning; give max_tokens headroom), `MiniMaxAI/MiniMax-M2.7` (200, served as `free/minimax-m2.7`). Top-up: https://app.gonkabroker.com/?topup=1 |

## Not LLM providers — a key adds no chat capacity

| provider | what it actually is |
|---|---|
| puter | no OpenAI-compatible surface at all; only `POST /drivers/call` |
| varosity | `varosity.ai/api/v1` is media generation; chat 404s |
| speechify, typecast, rime, speechflow | TTS; OpenAI-shaped paths but no `/v1/models` |
| nutrient | document-processing API |
| pinecone | vector database |
| parallel, keenable | search, explicitly never chat |
| roboflow | computer-vision platform |
| tinyfish, serpsearch, linkup, outcrawl, exa, tavily, firecrawl, brave | search / scraping |

## Keyless is a myth for chat

Every provider tested served `GET /v1/models` **publicly with no auth header** and then
returned **401 on `POST /v1/chat/completions`**. A public model listing is the norm, not a
sign of a keyless tier. The single exception observed was **Pollinations**
(`https://text.pollinations.ai/openai`), which completed a chat request with no key.

## Deposit-gated free tiers

Several providers' "free" tiers are unlocked by a one-time top-up (INFRON $5, Apinex $7). The deposit is **held, never consumed** by free-model requests — free calls never drain it — so once funded, the free tier runs indefinitely. Two caveats: (1) wire these only AFTER the top-up exists, else every `:free` row 429/402; (2) Apinex additionally requires a **manual daily check-in** in the web dashboard to activate each day's 25M-token quota — there is no API route (probed /checkin*, /quests/* all 404), so automation means browser-driving the dashboard or buying the $5/mo subscription that removes check-in entirely.

## Hyperbolic — all models paid, no free tier (2026-12)

Endpoint `https://api.hyperbolic.ai/inference/v1` (old `api.hyperbolic.xyz/v1` retired → 404
decommissioned). Keys are `sk_live_` only; the old key format 401s on the new host. **Free Tier
accounts cannot use inference at all** — a $5 one-time deposit (Pro) is required, and every one of
the 10 models bills per token from that balance. There is no `:free` variant, no free model id.

The provider is Cloudflare-guarded (needs a browser UA) and `sk_live_` keys authenticate but a
$0 balance yields `402 insufficient_balance` — a valid key is not a free tier. **A "successful"
router completion on one of these names is NOT evidence Hyperbolic served it** — free providers
(NVIDIA NIM, Moonshot, Qwen, OpenRouter) carry the same model ids and win the fallback ranking, so
the router answers from them while Hyperbolic sits dead-last in the chain. To verify Hyperbolic
itself, call its endpoint directly with its own key, not through the router.

## Writing these into the app

A correct base URL is necessary but not sufficient — the provider must also exist as a
platform id in `catalog_applied_json`. SiliconFlow, DeepSeek, AIMLAPI and Together are real,
working providers that the app's routing table does not contain, so their keys can be used
directly but never through the router. See `adding-provider-keys.md`.
