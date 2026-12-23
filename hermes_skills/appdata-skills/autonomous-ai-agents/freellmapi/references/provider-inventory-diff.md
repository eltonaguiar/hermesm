# Comparing our provider set to FreeLLMAPI's (provider/model only)

Use when asked "which providers do we have that FreeLLMAPI doesn't", or to inventory keys across
`dbpasses.txt` / litellm (`:4000`/`:4001`) / FreeLLMAPI. Report **provider/model names only** — the
user wants the names, not the secrets. Never print, decrypt, or copy key values; if a masked
fingerprint is ever needed, show first5…last5 only.

## Sources (three different shapes)

1. FreeLLMAPI's own DB — `%APPDATA%\FreeLLMAPI\freeapi.db` (SQLite; live with a `-wal`, open
   read-only):
   - `api_keys(platform, label, status, enabled, encrypted_key, iv, auth_tag, ...)` — `platform`
     and `label` are plaintext; key material is AES-GCM encrypted (key in `.encryption-key`).
     Do not decrypt.
   - `models(platform, model_id, ...)` and `embedding_models(platform, ...)` add platforms that
     have no key row.
   Read distinct `platform` from both; that is their provider set.

2. Our litellm configs — `~/freellm/litellm_config*.yaml` (`model_list[].litellm_params`):
   - `api_base` non-empty → the real provider is the host; map it (below).
   - `api_base` empty → the native provider is the model prefix (`gemini`, `groq`, `anthropic`, …).
   The prefix `openai` does NOT mean `api.openai.com` when `openai/...` is pointed at another
   api_base host — always prefer the host.

3. `~/freellm.txt` — a FreeLLMAPI export, one JSON object:
   `{"version":…, "exportedAt":…, "source":…, "keys":[{"platform","key","label"}, …]}`.
   Diff the `platform` values only.

## Commands

```python
# FreeLLMAPI platforms (read-only; keys untouched)
import sqlite3
con = sqlite3.connect(r"C:\Users\<you>\AppData\Roaming\FreeLLMAPI\freeapi.db")
plats = {r[0] for r in con.execute("select distinct platform from api_keys")}
plats |= {r[0] for r in con.execute("select distinct platform from models")}
```

```python
# Our providers from litellm configs (on the Linux host that serves :4000/:4001)
import glob, urllib.parse as u, yaml
host2plat = {
 "api.aimlapi.com":"aimlapi","api.anyapi.ai":"anyapi","api.bluesminds.com":"bluesminds",
 "api.cloudflare.com":"cloudflare","api.deepinfra.com":"deepinfra","api.hypereal.cloud":"hypereal",
 "api.kilo.ai":"kilo","kilocode.ai":"kilo","ai-gateway.kilo.ai":"kilo","api.llm7.io":"llm7",
 "api.meganova.ai":"meganova","api.subq.ai":"subq","api.z.ai":"zhipu",
 "inference-api.nousresearch.com":"nousresearch","integrate.api.nvidia.com":"nvidia",
 "oai.endpoints.kepler.ai.cloud.ovh.net":"ovh","opencode.ai":"opencode",
 "text.pollinations.ai":"pollinations","openrouter.ai":"openrouter",
 "localhost:11434":"ollama","localhost:8000":"hosted_vllm"}
prefix_map = {"gemini":"google","nvidia_nim":"nvidia","zai":"zhipu"}
hosts = set(); native = {}
for f in glob.glob("/home/<user>/freellm/litellm_config*.yaml"):
    d = yaml.safe_load(open(f)) or {}
    for m in d.get("model_list") or []:
        p = m.get("litellm_params") or {}
        model = str(p.get("model", "")); base = str(p.get("api_base", "") or "")
        pre = model.split("/")[0] if "/" in model else model
        if base: hosts.add(u.urlparse(base).netloc)
        else:    native[pre] = native.get(pre, 0) + 1
ours = {host2plat.get(h, h) for h in hosts} | {prefix_map.get(p, p) for p in native}
not_theirs = sorted(p for p in ours if p.lower() not in {x.lower() for x in plats})
```

The union across `litellm_config.yaml` / `.runtime.yaml` / `.nospillover.generated.yaml` is what
`:4000`/`:4001` can serve; the runtime file is the largest. State that in the answer.

## Naming quirks to map, not match

- `z.ai` host = Zhipu → FreeLLMAPI `zhipu`.
- litellm prefix `gemini` = FreeLLMAPI `google`.
- litellm prefix `nvidia_nim` = FreeLLMAPI `nvidia`.
- `hosted_vllm` on `localhost:8000` and `ollama` on `localhost:11434` are local servers, not external keys.
- FreeLLMAPI `novai` may be Novita; verify before treating `novita` as absent.

## Pitfalls

- `api_keys.encrypted_key` is encrypted; a "diff the keys" request means diff the **platform/label**
  columns, never decrypt or print key material.
- A provider present in `dbpasses.txt` but absent from the litellm configs is NOT served on
  `:4000`/`:4001`: report it separately as "available key, not wired", not as an active provider.
- Report names in the user's vocabulary (provider/model); do not dump masked key fragments unless
  explicitly asked for fingerprints.

## Discovering new provider candidates from the repo's issues

When asked to find providers mentioned in the project's GitHub issues that we haven't wired:

- Scan ALL issues in the repo, not just a link the user supplied — a single linked issue is never the
  whole signal. Enumerate completely (below), then mine every title+body.
- A community "add N verified free providers" meta-issue is the highest-yield source: it lists
  no-card free-tier providers tested with real generation calls, plus a companion table of
  dead/retired promos. Mine both — the dead list tells you what NOT to wire.
- Read the body before treating a hostname as a provider endpoint: some issues propose catalog entries
  for client tools/agents (coding agents, MCP), not inference APIs. Filter those out.

Enumeration (GitHub API caps):
- REST `/issues?state=...&per_page=100` paginates to only 1000 items per state; `direction=asc` and
  `direction=desc` return different ends, so fetch both and union (covers ≤2000).
- Bridge any mid-range gap with the search API segmented by calendar month
  (`repo:X type:issue created:YYYY-MM-01..YYYY-MM-31`) — unauthenticated search has a tighter limit
  (~10/min, HTTP 403), so pace it and fall back to the asc/desc union.
- Drop entries carrying `pull_request`; issue and PR numbers share one sequence, so gaps in numbering
  are PRs, not lost issues.

Mining + diff:
- Extract full hostnames with a regex whose capture group includes the whole domain — a group over just
  the TLD returns `com`/`ai` tokens and is useless.
- Diff mentioned hosts/names against the configured set (DB platforms + custom base-url hosts + vault
  labels). Vault labels often reveal "have key, not wired" candidates.
- Probe candidates before recommending: `GET /v1/models` with a real Chrome UA. 401 = host alive and
  OpenAI-shaped (auth required) — a good sign. 410 = provider pivoted/dead (do not wire). 530 =
  Cloudflare blocked the probe (inconclusive). A bare 404 on a guessed sub-path is not a verdict.
- A **public `GET /v1/models` does NOT prove chat works**, and "keyless endpoint" marketing can be
  false. Probe `POST /v1/chat/completions` with a dummy bearer (`max_tokens: 8`). A response like
  `404 "Function … Not found for account <TOKEN>"` means the token **is** the account id: a real
  signup key is required, and wiring a dummy custom row would be a dead route. Only call a provider
  keyless when a completion with an empty/dummy auth actually returns content.
- **AI second opinions judge provider liveness from stale training data — trust a live HTTP probe over
  a model verdict.** The local router (qwen3.8) and g4f (nemotron) both called VoidAI/FreeInference/
  EvolveX "dead" while all three probed alive in the same session. When qualifying a provider, probes
  are ground truth; model answers are only corroboration where they match the probe.

## Classifying a supplied provider URL (three buckets, before recommending)

When the user hands you a list of provider URLs (or you mine them), classify each by live probe, then
report in three buckets:

- **Already wired** — host/platform is in the config set. Verify against the DB rows, never by name
  similarity alone.
- **OpenAI-shaped API alive** — `GET /v1/models` returns a JSON model list (200) or a JSON error with
  401 (host alive, auth required). Wireable if a key is obtainable.
- **Consumer chat UI / product** — `/v1/models` returns HTML (200 text/html) or 404. No public API
  surface, do not wire. Many "free AI" sites (duck.ai, ptero.pro, freetochat.app, chagpt.ai,
  aeliusai.com, rusherai.com, freeaimodels.online, ...) are chat UIs with no API-key mechanism. Also
  exclude agent products, benchmarks/leaderboards (coarena.ai), and GPU/compute clouds
  (gmicloud.ai) — they are not inference gateways for the router.

Pitfall — **substring matching in the membership diff gives false positives**: platform names like
`freeai`/`freemodel` substring-match unrelated hosts (`freeaimodels.online`, `freemodels.pro`,
`chatfreeai.com`). Match on the registrable domain (last two labels) or curated exact aliases — never
`if platform in host`.

Pitfall — text-extracting JS SPAs with urllib returns CSS noise. Use `browser_exec` for page copy
(ValorGPT, Gratisfy); the API probe still works headlessly. A `page_info` timeout on a heavy SPA is a
render issue, not a dead site.

## Checking whether FreeLLMAPI already supports a candidate upstream

Before recommending a custom row, check the upstream source at `C:\Users\zerou\freellmapi` — a
provider with a built-in adapter only needs a key, not a custom row:

- Registry: `server/src/providers/index.ts` — `platform: '<id>'` entries list what is registered.
- Platform identity: `shared/types.ts` `type Platform` union (single source of truth).
- Key-prefix map: `server/src/lib/key-parser.ts` — aliases like `freeinference.org -> freeinference`,
  `amd-tokenfactory -> radeon` show which providers are recognized by key prefix.
- Changelog: `docs/en/providers/CHANGELOG.md` records newly added platforms.

A candidate absent from all three needs a `platform='custom'` row (base URL + explicit model ids);
one present only needs its key added under the built-in platform. The user may wire providers
between sessions — re-read the live DB and the upstream source fresh; never reuse an earlier snapshot.

## Candidate free-tier catalog (from scans, not yet wired)

Verified this pass; limits change — re-probe before wiring. A "free" price card or model listing is
not proof: judge by a real completion (see `free-provider-audit.md`).

| Provider | Endpoint | Verified free tier | Friction / caveats |
|---|---|---|---|
| VoidAI | `api.voidai.app/v1` | 125,000 credits/day (~3.75M/mo), 103 models, OpenAI + Anthropic compatible | Discord account ≥90 days old required to unlock the daily credits |
| FreeInference | `freeinference.org/v1` (`doc.freeinference.org`) | `glm-5.3-flash`, `deepseek-v4-flash`, `qwen3.6-35b` free (1M ctx); generous research/prototyping quota, no card | **Already a built-in freellmapi adapter** — configure a key, do not shim |
| EvolveX | `api.evolvex.gg/v1` | `/v1/models` public (71 models live), but completions need an account key — dummy bearer returns 404 "Not found for account <TOKEN>" (token = account id) | signup key from evolvevex.gg; do NOT wire a dummy custom row (dead route) |
| W&B Inference | `api.inference.wandb.ai/v1` | $100/mo cap, ~24 frontier models (GLM-5.3 1M ctx, kimi-k2.7-code, nemotron super-vl) | authorize/signup now routes through **CoreWeave Forge SSO** (wandb.ai → forge.coreweave.com → id.coreweave.com/login) |
| AwanLLM | `awanllm.com` | Lite free forever: unlimited tokens but 20 req/min; small 200/day, medium/large 10/day | too throttled for router load |
| OhMyGPT | `api.ohmygpt.com/v1` | free tier = 60 req/min; free catalog + `ohmygpt/mock` + moderation | real-model inference charges Credits (1 USD = 250K credits) — it is a router, not a free-inference provider |
| Gratisfy | `gratisfy.xyz` | aggregates ~30 free providers under one workspace; per-provider tokens, `cap=none` option | Discord + signup; per-provider caps still apply |
| Cloudy.chat | `cloudy.chat/v1` | 6 frontier flash models (ling-3.1-flash, glm-5.3-flash, deepseek-v4.1-flash, muse-ember, minimax-m3.1-flash, claude-haiku-5.5) at 1M ctx | website-builder product; API-key issuance unconfirmed |
| ValorGPT | `valorgpt.com` | 535 models, 16 free (recraft-v4.1-flash-v2, ling-3.2-flash, ernie-5.5-flash-preview, inkling-2-small, particle-1, flint, nemotron-3.5-super-vl) | chat app (login/pro); no public API-key provisioning found |
| Cehpoint | `ai-api.cehpoint.co.in/v1` | keyless, 20 req/min/IP, single model `cehpoint-ai` | free tier is dev-only; commercial licence ₹5,000/mo |
| DeepAI | `api.deepai.org` | legacy free API allowance | media/text utilities, not frontier chat |
| Hetzner Inference / IBM watsonx / Coze / A4F (offline) / PaxSenix (domain discontinued) | — | trial-credit gated or offline | skip |
