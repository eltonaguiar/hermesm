# Paid subscriptions that cannot be routed (measured 2026-12-07)

The recurring ask: "I pay for Copilot / Grok / Cursor / OpenAI — can I wire those credits into
:31415 via a key?" Answer each with the probe below, not with hope. Full measurements from one
session, all on this host.

## Verdict table

| product | API path | measured result |
|---|---|---|
| **OpenAI** | yes, `https://api.openai.com/v1` | key valid (`GET /models` 200, 100 ids) but every model returns **429 `You have no credits remaining`**. No free API tier exists; OpenAI's "free" is the ChatGPT UI. |
| **xAI / Grok** | yes, `https://api.x.ai/v1` | only if the credits are **console.x.ai API credits**. A grok.com / Cursor "Grok build" subscription has no key. Dead keys answer `400 {"code":"invalid-argument","error":"Incorrect API key provided…"}` — that is 400, not 401. |
| **GitHub Copilot** | **no** | PAT → `api.githubcopilot.com/models` **400 "Personal Access Tokens are not supported for this endpoint"**; PAT → `copilot_internal/v2/token` **404**; `gh auth token` (`gho_`, has `copilot` scope) → same mint endpoint **403 "Forbidden… review our Terms of Service"** (anti-scraping block). Credits are subscription-included *inside* VS Code / Copilot Chat / `gh copilot` only. |
| **Cursor** | **no** | no public API at all; `cursor-agent` is a CLI, not an endpoint. Only cookie-replay proxies exist, which break on updates and violate ToS. |

Do not spend a session bridging Copilot. Even if a token could be minted it expires in ~30 min,
breaks on every extension update, and risks the user's main GitHub identity (the account here holds
`admin:org` / `admin:enterprise` on multiple orgs). Say that plainly.

## Two traps that produced wrong verdicts in this session

1. **`models.github.ai` answers `200 text/plain "OK"` to EVERY path on every IP** — `/catalog/models`,
   `/v1/chat/completions`, `/whatever-nonsense`, with and without auth, including `--resolve` against
   the IP resolved via 1.1.1.1. A 200 there proves nothing. This is why "GitHub Models is retired /
   unreachable" is the honest verdict and why a status-code-only probe is worthless.
2. **OpenAI service-account keys (`sk-svcacct-…`) are bound to an org AND a project.** Read
   `openai-organization` / `openai-project` from the response headers: two keys "for the same
   account" were actually two different orgs, and three keys mapped to two orgs. Funding one org does
   not fund the other, and a project-level budget of 0 keeps 429ing on a funded org. Listing models
   is free, so `/models` 200 says nothing about credits — only a completion does.

## What a paid key actually buys, ranked by value here

- **Together** — the only paid account that produced usable free capacity: `$15` minimum unlocks 98
  zero-priced chat models, including `Prism-ML/Ternary-Bonsai-27B` (262K ctx, native `tool_calls`,
  needs ≥900 `max_tokens`, ~40% spurious instant 402s). Already wired.
- **xAI** — a real, fast, tool-capable provider *if* the key comes from console.x.ai.
- **OpenAI** — no free tier; the only reason to fund it is a hard-reliability backstop, so wire it
  **scoped** (`modelScope` on the key) to `gpt-5-mini` / `gpt-5.6-luna` and keep it out of `auto`.
- **Copilot / Cursor** — cannot be routed. Use them interactively.

## Where free capacity actually lives

OpenRouter's entire zero-priced set was **15 models of 464** (none from x-ai, openai, google or
deepseek): `openrouter/free`, the four `nvidia/nemotron-*:free`, the two `google/gemma-4-*:free`,
`particle-ai/particle-1:free`, `recursive/flint-v1.1:free`, `~recursive/flint-latest:free`,
`scaledown/toolcall:free`, `stealth/tinsel-alpha`, `liquid/lfm-3-1.7b:free`, plus two
`google/lyria-*` (audio, no tools). Remember the id is not in our catalogue until discovery runs:
`scaledown/toolcall:free` returned 404 "not in the catalog" while the others served.

A scan of 23 "new free providers" found **zero** usable: every candidate served `/v1/models`
openly (200) and rejected chat with 401/403 (crowllm, freeinference, voidai, mnn, dahl, zukijourney).
Adding accounts on providers we already hold (a second NVIDIA NIM or Groq key) beats signing up
for new relays.
