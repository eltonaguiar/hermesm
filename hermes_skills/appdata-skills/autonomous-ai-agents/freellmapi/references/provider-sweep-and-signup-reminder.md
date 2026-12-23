# Free-provider sweep + signup reminder (recurring, unattended)

The job: every hour, look for free LLM providers we do not already hold, and nag the operator on WhatsApp
every 4 hours about the ones worth a signup — until they say they signed up.

Everything here is script-only (no LLM in the loop), because provider archaeology is deterministic and a
small-context model reading a dozen pages dies with `context_overflow` before it finishes.

## 1. Seeding

Three sources, in this order:

1. A curated tracker table the operator pastes (e.g. an `awesome-free-ai-api`-style README). Parse names only;
   never trust its claims (see §5).
2. Tracker repos, harvested at runtime so the list self-updates:
   ```python
   for repo in ("YoannDev90/awesome-free-ai-api", "cheahjs/free-llm-api-resources",
                "zukixa/cool-ai-stuff", "mvalentsev/awesome-free-ai-coding",
                "gpt4free/g4f.dev", "xtekky/gpt4free"):
       r = subprocess.run(["gh", "api", f"repos/{repo}/readme", "--jq", ".content"],
                          capture_output=True, text=True, timeout=60)
       text = base64.b64decode(r.stdout.strip()).decode("utf-8", "replace")
       # regex https?://([A-Za-z0-9.-]+\.[A-Za-z]{2,}) minus github/shields/twitter/discord/npm/pypi
   ```
   `gh` is already authenticated on this host, which is why the harvest costs nothing. Cap it (~25 new
   hosts/run) or the hourly run grows without bound.
3. Known-good docs hosts from earlier verdicts.

Dedupe against `SELECT platform, count(*) FROM api_keys GROUP BY platform` before reporting anything —
roughly a third of any "new provider" list is a platform we already run (`blaze`, `cheapllm`, `bazaarlink`,
`requesty`, `modelscope`, `llm7`, `logfare`, `onomeo`, `opencode`, `routeway`…).

## 2. Classification — the probe order matters

| step | result | meaning |
|---|---|---|
| DNS resolve | fails | dead from here; record, do not retry |
| `GET {host}/v1/models` | **401/403** | real provider, catalogue is auth-gated → **signup candidate** |
| `GET {host}/v1/models` | 200 + JSON `data[]` | catalogue is public — this proves NOTHING about a key |
| `POST {host}/v1/chat/completions` | 200 with content | usable keyless (rare, treat as jackpot) |
| same | 401 | needs a key → signup candidate, but unproven |
| same | 404/HTML at every path | not an OpenAI-compatible API (MCP-only, web-only, or wrong path) |
| any path | 200 `text/plain "OK"` | host stub / intercept — not a provider at all |

Try `/v1`, `/api/v1`, `/openai/v1` in that order before calling a host keyless-free.

**A 200 on the catalogue is not a pass.** Measured failure mode: four providers "validated" from `/v1/models`
were all dead on chat (401/402/403/401). Run the completion; it is the only verdict.

## 3. Filtering the operator's rules

- **CN-only signup is out.** Flag when `host.endswith('.cn')` or the page carries ≥2 of
  `支付宝 / 微信支付 / 实名认证 / 中国大陆 / +86 / 居民身份证`. Record the reason so the provider is not
  re-reported next hour.
- **Paid-only is out.** A provider charging for API access (top-up required, card required) belongs in the
  rejected list even if a tracker calls it free.
- **Expiring free programmes** get a `time_limited` note and sink to the bottom.

## 4. Reminder mechanics (WhatsApp)

- Reminder is a **script-only cron** (`no_agent`) delivering to `whatsapp:<lid>`; **empty stdout sends nothing**,
  which is exactly how it goes quiet after acknowledgement.
- State file in the repo: `docs/signup_pending.json` with `{"acknowledged": false}`. The script returns early
  when `acknowledged` is true — that is the whole off switch, no cron editing needed.
- The message must carry the **base URL to use** (not the marketing URL) and one clause of why. A provider with
  docs saying `/inference/v1` is worthless to report as `/v1`.
- Order by verdict: confirmed signup first, unknown second, never `skip`.
- Keep the scan hourly but silent (deliver `local`); only the reminder talks to the operator.

## 5. Tracker claims are hypotheses

Measured against reality in one pass: the tracker listed **GitHub Models** as active (retired),
**Nebius** as free (paid-only: signup needs a promo code or card, and the documented
"services free of charge" list is Container Registry / Virtual Networks / Audit Logs — inference is not on it),
and **Hetzner** as fine (free experiment ending). Read the provider's own billing docs:

1. `https://docs.<host>/llms.txt` — a flat index of every docs page; grep it for `pricing|billing|free|trial`.
2. Fetch the `.md` variant of the billing/sign-up pages and grep for `free`, `trial`, `credit`, `card`.
3. Marketing pages are often Cloudflare-blocked to non-browser clients; the docs usually are not.

Verdicts to record per provider: `signup`, `working`, `skip`, `blocked`, `unknown` — and never upgrade a
provider to `working` until a completion + tool call + context probe ran against a real key.

## 6. What a sweep looked like (for calibration)

81 hosts scanned → 13 auth-gated, 37 open-catalogue, 31 no API, **0 keyless and working**; 2 excluded as CN-only,
1 as expiring; 3 worth a signup after page reads. Any sweep that reports "many new free providers" without a
completion test is reporting catalogues, not capacity.

## 7. Files and crons on this host

- `~/AppData/Local/hermes/scripts/scan_providers.py` — the sweep (seeds, harvest, classify, write JSON).
- `~/AppData/Local/hermes/scripts/provider_signup_reminder.py` — the 4-hourly message, gated on the state file.
- Repo copies under `tools/` so the logic is versioned with the verdicts.
- Output: `docs/provider_scan_latest.json`, `docs/signup_check_merged.json`, `docs/signup_pending.json`.

Cron shapes that worked: hourly `no_agent` scan (deliver `local`), 4-hourly `no_agent` reminder
(deliver `whatsapp:<lid>`), plus a one-shot "check COMS and reply" job 15 minutes out when a peer agent is
still working.
