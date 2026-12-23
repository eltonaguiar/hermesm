# Free-tier provider audit (dbpasses.txt vault)

Verdicts from live completion tests of every AI/LLM key found in `dbpasses.txt`, for deciding
what to wire into FreeLLMAPI. "Works" = a real chat completion returned 200 — never just a
model listing.

## Wired and serving (verified)
| Provider | Base URL | Free models verified |
|---|---|---|
| DeepInfra | `https://api.deepinfra.com/v1/openai` | `deepseek-ai/DeepSeek-V3`, `meta-llama/Llama-3.3-70B-Instruct`, `mistralai/Mixtral-8x7B-Instruct-v0.1`, `Qwen/Qwen2.5-72B-Instruct` — ALL answer 200, no `:free` suffix in catalogue |
| NUMES.AI | `https://api.numes.ai/api/v1` | `deepseek/deepseek-v4.1-flash:free` answers 200; `amazon/ergo-1.0:free` is flaky (intermittent 429 "provider capacity exhausted" — retry a few times) |
| OpenRouter (free key) | `https://openrouter.ai/api/v1` | 12 `:free` models listed; some intermittently rate-limited upstream (429); a `:free` slug can 404 if the model is actually paid-only — drop the `:free` hint from the error |
| AMD Token Lab | `https://api.tokenlab.amd.com/v1` | `DeepSeek-V4-Flash`, `DeepSeek-V4.1-Flash`, `Gemma-4-31B-IT`, `MiniCPM5-2B`, `Qwen3.8-27B` — all answer 200 with the `tl-` key. **API accepts the NO-suffix ids** (`DeepSeek-V4-Flash`); the catalog displays dated ids (`…-0731`/`…-1017`) that 404 on the API. Decision models (`Clef`, `d3`, `d3-flash`) are NOT chat — they use `POST /v1/systemone` with a `state`/`questions` payload and answer `structured_decision`; wire those separately, never as chat models |
| Regolo AI | `https://api.regolo.ai/v1` | `gpt-oss-120b`, `gpt-oss-20b`, `glm5.3`, `qwen3.8-27b`, `deepseek-v4.1-flash`, `gemma4-31b`, `mistral-small-4-119b`, `qwen3.5-122b`, `qwen3.5-9b` — all answer 200. **This is a 30-day trial, not a permanent free tier**: the catalog shows per-1M prices (€) and most models are "Included in subscription plans" (usage multipliers per model). Wiring is fine for the trial window; treat it as expiring, not durable. Wired in Hermes as alias `regolo` (`key_env=REGOLO_API_KEY`, `base_url=https://api.regolo.ai/v1`, model `gpt-oss-120b`) |
| UncensoredLabs | `https://uncensoredlabs.dev/v1` | `ul_` keys; prepaid-credit model (balance endpoint `GET /v1/credits` shows $ balance), NOT a recurring free tier. Models `deepseek-v4.1-flash-fast`, `minimax-m3.1-flash`, `glm-5.3-flash-abliterated`, `qwen4-35b-a3b-abliterated`, `deepseek-v4.1-flash-1017-abliterated` answer 200; `kimi-k3.1-pro` 402 "input reservation" until more credit. `GET /v1/models` is the approved-catalog list — requesting an unapproved id gives a 404 naming the valid ids. Wired in Hermes as alias `uncensored` (`key_env=UNCENSOREDLABS_API_KEY`, model `deepseek-v4.1-flash-fast`) |
| AMD Token Factory | `https://developer.amd.com.cn/radeon/api/v1` | `rc-` keys (China Radeon Cloud — distinct from Token Lab's `tl-`); 16 models incl. `DeepSeek-V4-Flash`, `Gemma-4-31B-IT`, `GLM-5.3-Flash`, `Qwen4-35B-A3B`, decision models `Clef`/`d3`/`d3-flash` (systemone, not chat). Verified 200 through the router as a `platform='custom'` row. Usage/quota is readable via `GET /v1/usage` (returns `daily_cost_limit_usd` (often 5), `daily_cost_used_usd`, `daily_reset_at`/timezone, and a `new_user_campaign_until` date — a day-limited cost cap, not a token grant; no card means it's a ceiling, not spend) |
| Infron | `https://llm.onerouter.pro/v1` | **works after a ≥$5 top-up** (the balance is held as anti-abuse, never consumed by free calls; free requests draw from a separate 1,000/day pool resetting 00:00 UTC). The current free lineup is only 3 ids — always enumerate `/models` fresh: `qwen/qwen3.8-27b:free`, `z-ai/glm-5.3:free`, `moonshotai/kimi-k3.1-pro:free`. Older `:free` ids are deprecated/sunset (`deepseek/deepseek-v4.1-flash:free`) or renamed (`google/gemma-4-31b-it:free`) — don't reuse examples found in docs. Needs browser UA vs Cloudflare (403/1010 otherwise) |
| Apinex (APInex) | `https://api.apinex.bond/v1` | **works once free allowance is unlocked** — linking Telegram (or a top-up) flips `GET /v1/subscription` to `allowed:true` with a daily token allowance (25M+ after a $10 top-up, less before). Verified 200 on `free/deepseek-v4-flash-0731`, `free/glm-5.3-flashx`, `free/gpt-6-luna`, `free/deepseek-v4.1-flash`. Not every catalog `free/*` id is usable — some are `allowFree:false` subscription-only (`free/gemini-3.8-flash` → 402); verify each id before wiring. The daily dashboard check-in caveat still applies if on the no-subscription path |
| Google Gemini | `https://generativelanguage.googleapis.com/v1beta/openai` | rotated key is `AQ.`-prefixed OAuth-style bearer, NOT the old `AIzaSy` API key — all three old `AIzaSy` vault keys now return 400 "Please pass a valid API key". The `AQ.` key authenticates (404 on `gemini-2.0-flash` proves auth passed; only the model name is stale). **Only current model names serve**: `gemini-2.5-flash` = 200/OK, `gemini-3.8-flash` = 200 (empty content at tiny max_tokens), `gemini-2.0-flash(-lite)` = 404 decommissioned. For a rotated key of a new format, authenticate against ANY current model name — a 404 is proof the key works |

## Verified working, in the router (probed this pass)

Tested Dec 2026. Keys resolve from the vault; catalog-platform keys already sit in the router's `api_keys`.

| Provider | Base URL | Working chat model(s) | Notes |
|---|---|---|---|
| Groq | `https://api.groq.com/openai/v1` | `qwen/qwen3.8-27b` | gpt-oss ids return 200 with empty content — use qwen. Fast. |
| NVIDIA NIM | `https://integrate.api.nvidia.com/v1` | `minimaxai/minimax-m3.1-flash` | most catalog ids 404 (gemma, starcoder); verify each id |
| Mistral la Plateforme | `https://api.mistral.ai/v1` | `codestral-2508`, `codestral-latest`, `ministral-14b-2512` | free keys being wound down — treat as expiring; some ids 429 rate-limited |
| Cloudflare Workers AI | `https://api.cloudflare.com/client/v4/accounts/{acct}/ai/v1` | `@cf/meta/llama-3.3-70b-instruct-fp8-fast` | daily free allocation; older llama ids deprecated (410); `GET /models` unsupported (405) — test chat directly |
| Zhipu / GLM | via router (no plaintext key in vault) | `glm-4.5-flash` | served 200 through router; `glm-4-flash`/`glm-4-air` not in router catalog |
| SubQ | `https://api.subq.ai/v1` | `subq-savant-1.4`, `subq-savant-latest` | `-snap-*` ids don't support chat completions |
| AxForge | `https://api.axforge.ai/v1` | `qwen3.8-flash-next`, `mimo-v2.6-flash` | verified via router |
| B.ai | `https://api.b.ai/v1` | `glm-5.3-flash` | claude ids 429; glm routes fine |
| Radium | `https://api.radium.cloud/v1` | `hal-2.0` | clarke/hal-1.0 partial |
| Runcrate | `https://api.runcrate.ai/v1` | `zai-org/GLM-5.2` | MiMo ids 429 |
| VLM.run | `https://gateway.vlm.run/v1/openai` | `google/diffusiongemma-26b-a4b-it` | catalogue is mostly vision/OCR — few chat ids |
| SiliconFlow | `https://api.siliconflow.com/v1` | `XingChenAGI/Xing4.1-Preview` **free ($0/K, 1M ctx, 500 RPM, limited-time)**, `deepseek-ai/DeepSeek-V4.1-Flash`, `Qwen/Qwen3.8-27B`, `moonshotai/Kimi-K3.1-Pro`, `MiniMaxAI/MiniMax-M3.1-Flash` | pay-as-you-go: 402 "insufficient balance" until funded (user added $5). Wired in FreeLLMAPI as platform `siliconflow` (key id 86, 6 models) + Hermes alias `siliconflow` |
| Hyperbolic (Pro) | `https://api.hyperbolic.ai/inference/v1` | `nemotron-3-ultra-550b-a55b`, `deepseek-v4-flash-0731`, `deepseek-v4.1-flash`, `glm-5.3`, `glm-5.3-flash`, `minimax-m3`, `kimi-k3`, `hy4-preview`, `mimo-v2.6-flash` — all 200 | **$5 one-time top-up = Pro + balance (no subscription; money is spendable, not eaten).** Model ids are bare (`nemotron-3-ultra-550b-a55b`), NOT prefixed (`nvidia/...` → 404). `step-5-preview` was 503 at test time (transient). Wired as custom row id 115, base_url updated to new endpoint |

## Verified dead ends (do not re-test without a state change)
| Provider | Base | Failure | What would unblock |
|---|---|---|---|
| SambaNova | `https://api.sambanova.ai/v1` | 402 payment method required (both keys) | add billing |
| Fireworks | `https://api.fireworks.ai/inference/v1` | 412 account suspended (spending limit) | clear billing |
| Together AI | `https://api.together.xyz/v1` | **no free tier despite $0/$0 catalog prices.** A fresh `tgp_v1_` key authenticates (200 on `/models`, 274 ids) but every chat completion — including the 98 models listed at input=$0/output=$0 — returns 402 "Credit limit exceeded, please add credits". The $0 price card is a listing artifact, not a free tier; the platform gates ALL inference behind a positive credit balance. Do not wire Together as a free source; only as a paid fallback | new key won't help — no free tier exists |
| AIMLAPI | `https://api.aimlapi.com/v1` | 1529 models, none free-tagged; candidate free ids 404 | n/a |
| OFOX | `https://api.ofox.ai/v1` | 402 insufficient credits ($0) | top up |
| Upstage | `https://api.upstage.ai/v1/solar` | 403 API key suspended (insufficient credit) | charge account |
| Z.ai / GLM | `https://api.z.ai/api/paas/v4` | 429 insufficient balance / no resource package | buy resource package |
| DeepSeek | `https://api.deepseek.com/v1` | 402 insufficient balance | top up |
| Kimi / Moonshot | `https://api.moonshot.cn/v1` | 401 invalid authentication | new key |
| Chutes | `https://llm.chutes.ai/v1` | free tier discontinued; paid-only now | n/a |
| GitHub Models | `https://models.inference.ai.azure.com/v1` | DNS `getaddrinfo failed` from this host | network fix, not a key issue |
| AIHubMix | `https://aihubmix.com/v1` | key authenticates (`GET /v1/models` 200, 628 ids) but the account has no balance: paid chat returns 403 `insufficient_user_balance`, and `model` `tinsel-alpha-free` returns 200 whose `content` is a gate notice ("accounts that have not been recharged can only try 10 times… increase free quota after recharging") | top up at console.aihubmix.com/topup to unlock paid/free quota; do NOT wire as a working free source on a zero-balance account |
| Perch AI (perchai.app) | `https://app.perchai.app/api/...` | NOT an OpenAI-compatible provider: no public API. Hosted models go through `POST /api/perch-terminal/model-call` authenticated with a Supabase OAuth access token (from `perch login` / `cli-auth-session.json`) plus a per-turn `x-perch-turn-ticket`. `pk_` keys are rejected 401 by the real `/api/v1` surface; the only route to an OpenAI-compat endpoint is the community `perch2api` bridge on :8790, which requires a logged-in session file, not a key | set up a logged-in Perch CLI session + run the bridge, or skip |
| Cerebras | `https://api.cerebras.ai/v1` | 402 payment required — free quota gone; does not reset without billing | add billing |
| SiliconFlow (old key) | `https://api.siliconflow.cn/v1` | 401 invalid token — **fixed with new key `sk-wbbss…` (see wired table); now works once funded ($5)** | funded account (user topped up $5) |
| Meganova | `https://api.meganova.ai/v1` | free tier insufficient — manta-mini/flash answer but don't follow instructions; everything else 403 | top up / paid tier |
| Baseten | `https://inference.baseten.co/v1` | only decision-models; no chat ids | n/a |

## AMD Token Lab — access model (points + window)

Free AMD AI Developer Program membership gives a `tl-` key with a **30-day access window** and a points budget. The dashboard is the source of truth for dates (it shows them on the API-key page):

- **Extend by 15 days**: requestable **once, in the last 5 days** of the 30-day period.
- **Request more points**: from the last 7 days of the period, or once ≤2 points remain.
- Rate limit is 30 RPM per key (dashboard), not the ~20 some docs quote; points are consumed per model at published rates; free beta — no card.
- Points pool seen on the dashboard is small and finite — read the actual number off the dashboard (measured: 5 points, of which ~0.001 used). A "10 points" figure from older docs was wrong for this account.

These windows are time-boxed and one-shot, so they warrant a **cron reminder** ~2 days before the first window opens (request points AND extension together). The dashboard's "created <date>" + 30-day math gives the expiry; set the reminder before the last-5-days window opens.

## DashScope / Alibaba Model Studio (Qwen) — free quota vs billing

Endpoint `https://dashscope-intl.aliyuncs.com/compatible-mode/v1` (International scope). Measured on a live key: `GET /models` 200 (107 ids), `POST /chat/completions` 400 `Arrearage` ("account is in good standing… overdue payment"), `POST /embeddings` 400 `BudgetLimitExceeded` ("budget configured in Budget Management has been exhausted"). Both are billing states, not auth failures.

Model Studio free-quota rules:
- **New-user free quota applies only to eligible models deployed with International scope in the Singapore region**; calls to models outside that scope are billed pay-as-you-go. A model that exists and answers is not necessarily free.
- **Dedicated Token Plan / Coding Plan API keys do NOT consume the new-user free quota.** After a paid plan stops, replace the plan key with a standard pay-as-you-go key (and endpoint) to draw from free quota again.
- **"Stop on Exhaust" (Free Quota Only) is enabled per model** on the Free Quota page; with it on, calls to that model return 403 once its free quota is exhausted instead of silently billing pay-as-you-go. Enable it for every model you wire.
- The API exposes none of this: no endpoint reports free-quota eligibility or remaining quota, so the console (Free Quota and API Keys pages) is the only source of truth.
- **Arrears blocks every model regardless of scope or remaining free quota.** Measured: six models each showing ~1M free tokens remaining (`qwen4-max`, `glm-5.4`, `kimi-k3.1-pro`, `deepseek-v4.1-flash-1017`, `decision-model`, `qwen4-35b-a3b`) all returned 400 `Arrearage`. Stop-on-Exhaust only caps you at free quota (403 `AllocationQuota.FreeTierOnly`) once it runs out; it does not lift an overdue-payment block. Clearing the arrears balance is the only thing that restores inference.
- Coding Plan keys carry the `sk-sp-` prefix; a plain `sk-…` key is the standard pay-as-you-go key.
- Region: `ap-southeast-1` is Singapore (AWS region code). The International endpoint `dashscope-intl.aliyuncs.com` and per-workspace hosts like `ws-<id>.ap-southeast-1.maas.aliyuncs.com` both resolve to Alibaba Cloud Singapore IPs; the workspace host serves the same model catalogue on `/compatible-mode/v1/models` (200 with the same key). Its `/apps/anthropic` surface is an Anthropic-shaped app route with no `/v1/models` listing (404 there is expected, not a dead endpoint).

## OpenRouter — `/api/v1/key` is the only honest health check

A dead probe on a model tells you nothing about the key; `/api/v1/key` does. It returns `label`,
`usage`, `limit`/`limit_remaining` (USD), `is_free_tier`, `rate_limit` and
`free_model_daily_requests {used, limit, remaining}`.

Read the fields as three different states, not one:

| `/key` response | meaning | action |
|---|---|---|
| `401 {"error":{"message":"User not found."}}` | credential revoked at account level | replace; retrying models cannot help |
| `200`, `limit_usd: 0`, `is_free_tier: false` | **free-only key** — paid ids answer `403 Key limit exceeded (total limit)`, `:free` ids answer 200 | keep it and use it for `:free` routes only |
| `200` with `limit_usd > 0` | paid key with credit | optional paid fallback |

The free-only state is a feature, not a fault: the $0 key limit makes it impossible to spend on paid
models, so it is safe to leave enabled. `free_model_daily_requests.limit` was measured at **1000/day**
— read `remaining` before spending it on catalogue sweeps.

### Sweep every COPY of the vault before writing a platform off

Measured: a platform had three `sk-or-v1-` credentials. The live `dbpasses.txt` held only the two
revoked ones; the working free-model key lived in a **backup copy** (`dbpass_audit/dbpasses.txt`) that
the live file does not contain. Concluding "platform dead" from the live file alone would have thrown
away a working 1000-request/day route.

Procedure when the user asks whether a provider's keys still work:

1. Enumerate candidates by **key shape, not by label adjacency** — `re.finditer(r"sk-or-v1-[A-Za-z0-9_\-]{20,}", text)`
   over every copy of the store (live, `*_clean`, `AppData\Local\Temp`, `Temp\*audit\*`). Label-adjacent
   parsing misses keys whose label line is separated, renamed, or absent in that copy.
2. Probe each one against the provider's own health endpoint (`/api/v1/key` for OpenRouter), not
   against a model id.
3. Only then decide: swap the credential into the existing key row (`PATCH /api/keys/<id> {key, enabled}`)
   rather than adding a duplicate row — the platform's model rows stay bound and no re-discovery is needed.
4. Verify through the router (a `:free` model completion), then delete any cached copy of the key you
   wrote for the test.

## A 200 completion can carry a gate notice — judge provider usability by the content, not the status

AIHubMix-style aggregators answer `POST /v1/chat/completions` with HTTP 200 whose `content` is a
billing/gate message ("accounts that have not been recharged can only try 10 times… increase the free
quota after recharging"), not a real model answer. A 200 is therefore not proof a free tier works —
parse the returned `content` and confirm it is an actual answer. When the gate is a balance/credit
gate, read the subscription endpoint first (`GET /v1/dashboard/billing/subscription` on aihubmix:
`has_payment_method`, `soft_limit_usd`/`hard_limit_usd`, `access_until`) and report the blocker
instead of wiring the row. Paid models on such an account return 403 `insufficient_user_balance`;
free models burn a tiny trial allowance until a top-up.

## Lookalike names — verify the product before trusting a key
Key prefixes are **not** a trustworthy identifier of the product or provider. `pk_` alone is used by Pearch.ai, Perch AI's property API, and Packet.ai (`pk_live_`) — and the two "Perch/Pearch" products are unrelated:
- **Pearch.ai** = a **people-search API** (`api.pearch.ai/v2/search` returns candidate profiles; the OpenAI-compat `chat/completions` endpoint exists but is for **search results**, not general chat — it is not an LLM provider and cannot be wired into FreeLLMAPI as a chat model).
- **Perch AI** (perchai.app) = an **AI chat app** with a closed gateway (above).

When the user hands over a key for a product by name, confirm the product's own docs URL (e.g. `apidocs.pearch.ai/reference` vs `developer.getperch.ai`) and hit that product's documented endpoint — never assume the key works for the other lookalike. Also verify the key actually belongs to the user's account before wiring: a 401 on the documented endpoint means the key is for a different product or account.
