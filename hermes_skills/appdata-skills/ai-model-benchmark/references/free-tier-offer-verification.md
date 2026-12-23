# Free-tier offer verification

Companion to the classification step in SKILL.md: how to turn a lead (roundup
blog, X thread, "insane free tokens" post) into a defensible FREE CLOUD row.

## Claim shape → where to verify → what it usually is

| Claim shape | Verify at | What it usually turns out to be |
|---|---|---|
| `"Free" usage tier, $X/month limit` in an API rate-limit doc | Provider's pricing page | A **spending ceiling** on a paid account (geography-gated), not free tokens. No signup credit exists. |
| `"<Model>-Flash is $0"` / "free Flash models" | Provider's own per-model pricing table | Repriced to a normal paid rate months ago; the $0 claim lives on in blog posts and aggregator indexes. |
| `"1M tokens/day free"` for a fast-inference vendor | Vendor pricing page | Often converted to a **one-time promo credit** behind a payment method, expiring in ~30 days, with no permanent free tier. |
| `"N free tokens, no card, just sign up"` from an X post | The provider's own signup/quickstart docs | Either SMS/phone KYC before a key is issued, a promo credit, or nothing at all — some routers have no "free" wording anywhere on their site. |
| `"Playground / models marketplace is free"` | Provider changelog + the page itself | Programs retire outright (a models playground shut down mid-2026; a CLI's free Google-login tier ended). Roundups keep listing them. |
| `"Router gives away millions of free tokens"` | The router's own pricing page | A paid top-up service with no documented free grant. Treat as unverified marketing. |
| `"$X/month of API credits included with your paid plan"` | Vendor's own credits doc | **Real and often the single best deal** — but requires an existing paid subscription of a specific tier, a minimum subscription age, both accounts on one email, and credits expire per billing cycle. |
| Serverless/inference platform "free tier" | Platform pricing page | Compute/neuron credits rather than tokens (e.g. a daily neuron allowance); measure in that unit, do not convert to tokens from memory. |

## Procedure

1. Harvest leads from aggregators (free-offer indexes, "best free LLM API"
   posts, `top N` videos) and social threads — treat the union as candidates
   only.
2. For each candidate, fetch the provider's own page and read the rendered
   text:

```python
goto_url("https://provider.tld/pricing"); wait_for_load()
t = js("(() => document.body.innerText)()") or ""
```

   Aggregators are frequently Cloudflare-blocked to plain fetches; the driven
   browser gets through. For long pages, write the text to a workspace file
   once and print slices from it — do not re-navigate to re-read.
3. Extract the four facts: card required, replenishing vs one-time, the
   number with its unit, which models it covers.
4. When the offer is described as unlimited, look for one hands-on "I tested
   it, here is the catch" write-up. The real gate is usually KYC or an
   undocumented per-minute cap, not the token balance.
5. Report with a verification status per row plus a separate "claims that did
   not survive" section. Never repeat a marketing number as fact.

## OpenRouter zero-price inventory (public, no auth)

The catalog is public and each entry carries its own pricing, so the live free
inventory is one request — do not quote a roundup's model count:

```python
import json, urllib.request
d = json.load(urllib.request.urlopen(urllib.request.Request(
    "https://openrouter.ai/api/v1/models",
    headers={"User-Agent": "Mozilla/5.0"}), timeout=30))["data"]
free = [m for m in d
        if float(m["pricing"]["prompt"]) == 0 and float(m["pricing"]["completion"]) == 0]
for m in sorted(free, key=lambda x: -(x.get("context_length") or 0)):
    print(f'{m["id"]:<58} ctx={m.get("context_length")}')
```

- Count and lineup rotate; `:free` suffixes and a zero-priced `openrouter/free`
  router both appear here, so report the number you actually measured.
- A free SKU's rate limits live in the docs, not the catalog: free variants are
  capped per minute and per day, and the daily cap usually jumps (roughly 20x)
  after a one-time credit purchase. A paid model in a `models` fallback array is
  billed at that model's price — the router-level "free" flag does not protect
  a fallback.
- A vendor can serve a model free only inside named agent harnesses. That is a
  distribution choice, not an API free tier: it is unusable from a plain script
  and should be recorded as harness-only.

## Live probing of a provisioned free key (quota console vs API)

When the user already has a free-tier account (e.g. Alibaba DashScope free quota,
OpenRouter free models) and asks which models are usable and how many calls remain:

- **The endpoint lists far more models than the key can use.** `/v1/models` on a
  free account returns the full catalog (often 3–10× the free set). Only models with
  "Remaining quota" in the vendor console are actually free; everything else bills if
  called (Stop-on-Exhaust makes them effectively unavailable).
- **Cross-reference, then probe each candidate with a real completion** — existence
  in the models list is not proof of usability. POST a tiny chat completion; 200 with
  content → usable; `error-url`/`model_not_found` → wrong route or model id (some
  console models need a dedicated route, not the standard chat route); `Insufficient
  Balance` 402 → listed but not free.
- **Quota is in tokens, not calls.** Read `usage.total_tokens` from a probe: a tiny
  probe is ~40–100 tokens, a heavy review prompt ~10–20k. 1M tokens ≈ ~500 typical
  calls or ~50 heavy review prompts. Console numbers round to 0.01K (~10 tokens), so
  small test calls may not visibly move the display — that is not evidence the quota
  was untouched.
- **Quota is usually not exposed via API** — the console screenshot is the only source
  of remaining amounts; treat it as authoritative and explain calls are token-billed.
- **Empty `content` with nonzero completion tokens = the whole budget went to
  `reasoning_tokens`.** Not a failure — but if you need the reply text, raise
  `max_tokens` or switch models.
- **Vendor model ids change** (dated suffixes like `qwen3.8-max-0902`). Probe the
  exact id from the live models list, not a name from memory.

## Reporting shape the user wants

- One ranked table: offer, what you actually get (numbers + context), card,
  catch. Verified rows first.
- A short "what I'd run" stack (2-4 providers, each doing a distinct job) with
  base URLs, since most free tiers are OpenAI-compatible.
- A "claims from social that did not survive verification" list with the reason
  for each — this is the part that saves the user money and trust.
