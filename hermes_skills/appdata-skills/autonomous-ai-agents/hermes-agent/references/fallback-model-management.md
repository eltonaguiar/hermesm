# Fallback Model Management

## When to add fallbacks

Add fallback providers when `agent.log` or `errors.log` shows:
- "No fallback model group found"
- "fallbacks exhausted"
- Repeated 503 (service unavailable), 404 (model not found), or 400 (bad request) errors on the primary model
- Vision, compression, or auxiliary tasks failing because no fallback chain is configured for the auxiliary provider

## Procedure: add and validate fallback providers

### 1. Check current fallbacks

```bash
hermes fallback list
```

Or read `config.yaml`:

```yaml
fallback_providers:
  - provider: <name>
    model: <name>
```

### 2. Add a fallback provider

`hermes fallback add` and `hermes fallback remove` are **interactive pickers** — they take no positional arguments and cannot be scripted from an agent session. For a scripted change, set the whole chain in one non-interactive call; the value is parsed as a JSON list:

```bash
cp <hermes_home>/config.yaml <hermes_home>/config.yaml.bak-$(date +%Y%m%d-%H%M%S)
hermes config set fallback_providers '[{"provider":"deepseek","model":"deepseek-flash"},{"provider":"nvidia","model":"meta/llama-3.2-90b-vision-instruct"}]'
hermes fallback list     # confirm what actually landed
```

Back the file up first: a bad bulk write of a nested list is then one copy away from reverted, instead of a corrupted config on a live gateway.

If file tools block `config.yaml` as security-sensitive (the `patch` tool refuses it), edit via terminal with Python — never heredoc large text on Windows (WinError 206):

```python
import re
p = '<hermes_home>/config.yaml'
with open(p, 'r', encoding='utf-8') as f:
    content = f.read()
old = '''fallback_providers:
  - provider: existing
    model: existing-model'''
new = old + '''
  - provider: <new_provider>
    model: <new_model>'''
content = content.replace(old, new, 1)
with open(p, 'w', encoding='utf-8') as f:
    f.write(content)
```

### 2b. Audit the chain — dead-by-construction entries are the norm

A `hermes fallback list` / `hermes fallback check` result is **config/auth-only** — it prints "ready" for any provider whose key parses, including one whose billing is exhausted. `hermes fallback check --live` sends a real request per entry and is the only check that catches billing 402 / auth 401 / dead endpoints. Run the live check before trusting any chain; on this box deepseek passes static and fails live with 402 (Insufficient Balance).

This user has a standing fallback order (paid-but-reliable first, then free): **mercury → subq savant → ollama cloud → kilo code router → nvidia → openrouter → nous**. Wire newly-validated keys in that order and keep the proven-healthy provider at the head — do not rank by list position or by what is cheapest.

A long fallback list is not depth. Each entry that cannot work costs a failed attempt and a visible warning on *every* request, so a chain of eight with six dead entries behaves like a chain of two. Before trusting the list, check each entry for the three ways it can be dead:

```bash
# 1. which credentials actually exist (names only, never print values)
grep -oE '^[A-Z0-9_]+_(API_KEY|KEY|TOKEN)' <hermes_home>/.env | sort -u

# 2. for provider: ollama-launch entries, is the model actually pulled?
#    CAUTION: ollama-launch often points at ANOTHER host. `ollama list` reports the
#    LOCAL daemon and is then the wrong inventory — query the provider's own endpoint.
python -c "import yaml;d=yaml.safe_load(open('<hermes_home>/config.yaml'));print(d['providers']['ollama-launch'])"
curl -s <providers.ollama-launch.base_url>/api/tags     # e.g. http://192.168.2.52:11434/api/tags

# 3. is each keyed provider reachable? HTTP 200 on /models = alive
curl -s -o /dev/null -w '%{http_code}' --max-time 12 \
  -H "Authorization: Bearer $KEY" https://<provider-host>/v1/models
```

Rules that follow from the audit:

- **An entry whose provider has no key in `.env` can never succeed.** Remove it rather than leaving it in the chain as decoration — it only adds a retry hop.
- **A "custom" provider row with a wrong base URL passes a static check but 404s on `/v1/models`** (e.g. Kilo: `api.kilocode.ai/v1/models` → 404, redirects to `kilo.ai/api/v1/models`). Resolve the endpoint by following redirects (`curl -sIL`) before wiring the provider.
- **An `ollama-launch` entry needs the exact model name present on the host that provider points at.** Read `providers.ollama-launch.base_url` first: when it is a LAN address (e.g. `http://192.168.2.52:11434`), `ollama list` on your own machine describes a *different* model set and will happily confirm a model the provider does not have. Query `<base_url>/api/tags` and use a name from that list verbatim. A single host can also lack a whole capability — a 23-model LAN box with no vision model at all means every vision fallback on it is dead.
- **A provider whose billing/quota is exhausted fails regardless of a valid key.** Exhausted billing is not fixable from config — drop it from the primary slot and let a working provider take over.
- **Order the survivors by proven reliability, not by preference.** The model that is actually serving the current session belongs at the top of the chain.

### 2c. Two failure paths that survive a config fix

Repairing the primary and the fallback chain is necessary but not sufficient. Two other layers routeto providers independently:

**Mixture-of-Agents has its own aggregator provider.** With `moa.enabled: true`, every user turn is aggregated by `moa.aggregator` — and the same value is duplicated under `moa.presets.default.aggregator`. If that provider is the dead one, turns keep failing with the same billing/auth warning even though the chain is clean:

```bash
python -c "import yaml;d=yaml.safe_load(open('<hermes_home>/config.yaml'));print(d['moa'].get('aggregator'));print(d['moa']['presets']['default']['aggregator'])"
hermes config set moa.aggregator.provider deepseek
hermes config set moa.aggregator.model deepseek-flash
hermes config set moa.presets.default.aggregator.provider deepseek      # both copies
hermes config set moa.presets.default.aggregator.model deepseek-flash
```

Some `moa.*` paths are absent from the recognized-path list and are refused with a notice — re-run that one with `--force`. Forcing is safe here because the parent section already exists; it is a bare write, not a section creation.

**A desktop-picker selection overrides `config.yaml` for that chat.** A session's model is fixed when it starts; if it was chosen in the desktop model picker (a `provider::model` entry, sometimes with a `~` alias), editing the config default changes nothing for the running chat. Identify which layer is failing from the log line, which names both the model and the provider:

```bash
grep -h "chat_completion_helpers" <hermes_home>/logs/*.log | grep -i "refused\|fallback" | tail -5
# e.g. 'Profile default: ~deepseek/deepseek-pro-latest via kilocode refused for billing/credits — using fallback deepseek-flash via deepseek'
```

That message is the authoritative answer to "why do I still see fallback warnings after fixing the chain" — it distinguishes a config-level primary from a picker pin. Do **not** switch models mid-session to clear it (that breaks prompt caching); end the chat, choose a working model in the picker, or start a new one. A fresh process is the cheap proof that the config fix is real: `hermes chat -q "Reply with exactly: OK"` should answer in seconds with no warning.

### 2d. Delegation routes are a separate layer from the fallback chain — audit them too

`delegate_task` children do **not** use `fallback_providers`. They route through
`delegation.backends.model_map.options` (a list of `{name, provider, model}` entries) and a
`default` — every child spawned without an explicit `option=` takes the `default` entry. If that
entry's provider is exhausted/dead, every subagent dies instantly with the same billing/auth error
before doing any work (measured: three parallel cleanup children all 402'd on a deepseek-flash
default). Audit it with the same live discipline as the fallback chain:

```bash
hermes config get delegation 2>&1 | sed -n '/options:/,/default:/p'   # see the map
hermes fallback check --live                                     # re-use for the same providers
```

Rules:

- **Keep every `option` on a proven-healthy provider.** The `default` must be the most reliable,
  not the cheapest. When a provider dies (billing 402), re-point its `option` at a healthy one and
  leave the dead provider in the map only if an explicit caller must still reach it.
- **Small-context models can fail with context_overflow, not billing.** A provider that answered a
  live probe fine may still reject subagents because the inherited conversation is too large for its
  window (measured: gpt-oss-20b via pollinations failed with "conversation has grown too large" on a
  trivial routing test). For subagent duty prefer providers with large context; verify with an actual
  `delegate_task(option=...)` child, not just a curl probe.
- **Prove each route with a real child.** Dispatch a trivial `delegate_task(option=<name>)` that
  replies with a fixed token and require completion. `delegate_task(action='list')` shows nothing
  until children finish — read the live transcript file for the outcome if you need it sooner.
- **Local model routes** (e.g. `localfree` → gx10 Ollama `gpt-oss:20b`) work when the local server
  is up, and are a free fallback tier. Gate them on the tool-call probe from §4b first.
- **A delegation option can resolve to the wrong URL inside its provider block — check WHICH field
  is live.** A local route that fails with "Connection error" while a direct curl to the real host
  succeeds usually means the referenced provider block has a stale loopback endpoint in one URL
  field. This box's `ollama-launch` block carried `api: http://127.0.0.1:11434/v1` (Windows-local
  daemon, down) alongside `base_url: http://192.168.2.52:11434/v1` (live gx10) — delegation used the
  `api` field, so every `localfree` child died before the gateway log line confirmed it:
  `provider=ollama base_url=http://127.0.0.1:11434/v1 ... error=Connection error`. Fix with
  `hermes config set providers.<key>.api <live-url>` (never hand-edit config), then prove with a
  real child on that option. When diagnosing, read the gateway log line to see exactly which
  base_url was attempted rather than assuming it matches the host you think is configured.

### 2e. Free-tier providers: validate with a REAL key and a REAL model call

A catalog showing `pricing: {prompt: "0", completion: "0"}` means the provider *declares* the model free — it is not proof the route works or is reachable with the credentials you hold:

- **A guest/anonymous token is not an inference key.** Hermes's anonymous Nous state (`providers.nous` with `auth_method: anonymous` and an `anon_…` token) is a placeholder: catalog reads succeed but every `/chat/completions` returns 401 "invalid, blocked or out of funds" unless the account is a logged-in guest with the welcome-trial claim. The inference endpoint needs a real `sk-nous-…` key. Check `hermes doctor` — "Nous Portal auth (not logged in)" is the tell.
- **Probe every candidate model by id, not just the provider.** Two "free" models on the same provider can behave differently: `stealth/tinsel-alpha` answered 200, while `upstage/solar-mini-4-5:free` returned 400 "missing tags" (some `:free`-suffixed models require extra request parameters). A 404/400 on one model is not a verdict on the others.
- **A 401 at probe time is an auth gate, not a price signal.** You cannot confirm "really free" until auth succeeds; until then the honest statement is "declared $0, untested because auth fails", not "free and working".
- **Router profile aliases are re-probeable — do not carry an old verdict.** A router model like `auto:reliable` on freellmapi that returned 400 "Invalid model name" in an earlier session can start working after the router updates (verified: it later answered 200 and routed to a free model). Probe the exact alias again with a real completion before writing it off or before removing it from the chain; "this failed once" is not a durable fact about a router alias.

**Finding rotated keys on gx10.** Credentials rotate; the source of truth for this box is the Linux file `~/dbpasses.txt`. Rotated entries carry a marker line like `KILOCODE_API_KEY - Rotated Dec 5 2026` and the key itself is the **line immediately below the marker**. Pull it over SSH and mask it in any output:

```bash
ssh -i "<key>" eaguiar2015@gx10-c9b9.local "awk 'NR>=<line> && NR<=<line> {print}' ~/dbpasses.txt"
```

After replacing a dead key, re-run the live probe (HTTP 200 on the actual model route) before adding the provider to the chain — a key that parses is not a key that authenticates.

### 3. API keys live in `.env` / credential store, never in config.yaml

Each `fallback_providers` entry takes only `provider` + `model`. Resolve keys from `.env`:

| Provider | Env var |
|----------|---------|
| deepseek | `DEEPSEEK_API_KEY` |
| mistral | `MISTRAL_API_KEY` |
| together | `TOGETHER_API_KEY` |
| cerebras | `CEREBRAS_API_KEY` |
| deepinfra | `DEEPINFRA_API_KEY` |
| sambanova | `SAMBANOVA_API_KEY` |
| cohere | `COHERE_API_KEY` |
| nvidia | `NVIDIA_API_KEY` |
| featherless | `FEATHER_API_KEY` |
| mercury | `INCEPTION_AI_KEY` |
| subq | `SUBQ_API_KEY` |
| freellmapi | `FREEELLMAPI_UNIFIED_KEY` |
| kilocode | `KILOCODE_API_KEY` |
| g4f | `G4F_API_KEY` |
| ollama-cloud | `OLLAMA_CLOUD_KEY` |

Redacted entries in secrets files (marked `«redacted:…»`) cannot be used — skip them.

**A 401 on a live probe is often a wrong/missing auth header, not a dead provider.** A batch probe that wires the wrong env-var name (or none) for a provider returns a 401 for every route at once — a knife pattern that makes the whole fleet look dead. Confirm you sent the provider's exact key (see table) before concluding the route is down; re-probe the corrected key. Model-name 400s and endpoint 410/404s are real route faults, but a blanket 401 across unrelated providers is a header bug in the probe.

### 4. Validate each fallback with a real API call

Do not assume a fallback works just because a key exists. Test with `curl` or Python:

```python
import urllib.request, json
body = {"model": "<model>", "messages": [{"role": "user", "content": "Say hello in 5 words"}], "max_tokens": 20}
data = json.dumps(body).encode()
req = urllib.request.Request("<provider_base_url>/v1/chat/completions", data=data, headers={
    "Authorization": "Bearer <API_KEY>",
    "Content-Type": "application/json",
})
with urllib.request.urlopen(req, timeout=30) as r:
    print(r.read().decode())
```

### 4b. Judging whether a LOCAL model is worthy as a subagent/fallback

TPS and chain quality do not tell you if a local model can act as a subagent —
the gate for agent duty is **structured tool-call output**. Probe each candidate
with a minimal function-call request and require a valid JSON `{"name":...,
"arguments":...}` shape:

```python
PROBE = ("You are a function-calling agent. Given: 'get_weather(city: str)' "
         "call it for Toronto. Reply with ONLY a JSON object like "
         '{"name":"get_weather","arguments":{"city":"Toronto"}}')
# POST {model, messages:[{role:user, content:PROBE}], max_tokens:120, temperature:0}
# pass to http://<host>/v1/chat/completions
```

- Valid JSON tool-call + reasonable latency (seconds) = usable as a subagent
  (e.g. Strata SQ-10, gpt-oss:20b).
- Empty reply / refusal = not usable regardless of TPS (e.g. qwen3:30b-a3b
  returned nothing).
- Wire the passers as a `custom_providers` entry + a delegation `option` named
  for the route (e.g. `localfree`), then prove with a trivial child on that
  option before relying on it.

### 5. Add vision fallbacks

For vision capability, **verify the model is installed and keyed on this host before listing it** — a name in this table means nothing if the credential is absent or the Ollama model was never pulled. Test with an actual image attachment (base64 data URL, not just text):

| Model | Provider | Notes |
|-------|----------|-------|
| `meta/llama-3.2-90b-vision-instruct` | nvidia | Vision-capable, keyed via `NVIDIA_API_KEY` |
| `nvidia/nemotron-3.5-super-vl-120b-a12b` | nvidia | Vision-language; also a reasoning model (see caveat) |
| `llama3.2-vision:11b` | ollama-launch | Local, free; only if `ollama list` shows it |
| `pixtral-12b-2409` | mistral | Needs `MISTRAL_API_KEY` — absent by default |
| `gemma3:4b` / `qwen2.5vl:3b` | ollama-launch | Frequently *not* pulled; verify first |

**Reasoning-model caveat:** a vision-language model that emits `reasoning_content` can return `content: null` with `finish_reason: length` when `max_tokens` is small, because the reasoning consumed the whole budget. That is not a vision failure — raise the token cap before concluding the model cannot see the image.

#### Reading screenshots when the active model has no image input

Do not stall on it and do not guess at contents. Read them locally with a pip-only OCR engine (no system binary, no admin):

```bash
python -m pip install --quiet rapidocr-onnxruntime
```

```python
from rapidocr_onnxruntime import RapidOCR
ocr = RapidOCR()
res, _ = ocr(r"C:\path\screenshot.png")
text = " | ".join(t[1] for t in res) if res else "(no text)"
```

- PIL (`Image.open(path).size`) gives dimensions cheaply when you only need to confirm the files and their aspect.
- State the limitation plainly: OCR recovers **text**, not layout, colours or status icons — tell the user which of their columns you could and could not read.
- A model change only affects **new** sessions; the running session keeps the model it started with, so vision works from the next session onward.
- The Windows WinRT route (`Windows.Media.Ocr` via PowerShell) needs a correct `IAsyncOperation` Await helper and is fragile; prefer the pip engine.

### 6. Add anonymous / keyless fallbacks

For providers that need no API key (useful when all keyed providers fail):

| Provider | Base URL | Model |
|----------|----------|-------|
| pollinations | `https://text.pollinations.ai/openai` | `openai-fast` |
| ovh | `https://oai.endpoints.kepler.ai.cloud.ovh.net/v1` | `openai/gpt-oss-20b` |

Add these via `custom_providers` in config.yaml, then add them to `fallback_providers`. They require no `.env` key.

### 6b. Changing the primary, and verifying it end-to-end

Repointing away from a dead primary is usually the higher-value fix, because a dead primary costs a retry and a warning on every single request:

```bash
hermes config set model.default "<provider>/<model-id>"
hermes config set model.provider "<provider>"
```

Hermes **auto-clears a previous provider's `base_url` and `api_mode`** when the new provider has a built-in route, and says so in the output. Set `model.base_url` explicitly only for a custom endpoint. Then verify with a real completion — a config read proves nothing:

```bash
hermes chat -q "Reply with exactly: OK"
```

A healthy primary answers in seconds with **no fallback warning**. If the output still shows a fallback notice, the primary is still failing and you have not fixed anything yet.

### 7. Restart for changes to take effect

- Gateway: `/restart`
- CLI: exit and relaunch

The running gateway holds the config it loaded at startup. Before assuming a config edit is live,
compare timestamps: if `config.yaml`'s mtime is NEWER than the gateway's start time, the live
fallback list / MoA aggregator is still the old one — a grep-clean file does not mean the running
process is clean. Read the gateway start time from `gateway_state.json` (PID + `start_time`) or the
process start time, then restart.

Restart must come from a **separate shell**: `hermes gateway stop|restart` executed inside the
gateway process SIGTERMs the caller and is blocked. Launch it externally (e.g.
`Start-Process hermes -ArgumentList 'gateway','restart'`), then verify the port is listening again
and run `hermes chat -q "Reply with exactly: OK"` — healthy means a plain answer with no fallback
warning.

## Pitfalls

- **Do not hardcode API keys in `config.yaml`** — keys belong in `.env` / credential store. A fallback entry with no resolvable key will fail silently.
- **Do not add providers whose keys are redacted** in `dbpasses.txt` or similar — they will return 401/403.
- **Do not rely on `web` toolset search APIs (Exa, Tavily) as fallbacks** without testing first — many require payment (402/432 errors) even with a key present.
- **`patch` tool blocks `config.yaml`** on this system — use `hermes config set fallback_providers '<json list>'` (non-interactive) or a terminal/Python edit. `hermes fallback add` is an interactive picker and cannot be driven from an agent session.
- **Anonymous endpoints (Pollinations, OVH) are rate-limited** — one request at a time, ≥30 seconds apart per IP. Use as last-resort fallbacks, not primary.
- **Ollama `192.168.2.52:4000` endpoint may be down** — connection refused (WinError 10061). Verify with `curl` before adding as a fallback.
- **Tool/skill changes require `/reset`**; config changes require gateway `/restart` or CLI relaunch — never mid-conversation.
- **"Your messages are disappearing" / blank replies usually mean a dead provider at the HEAD of the chain, not a client bug.** When the user reports vanishing or interrupted replies, check `logs/errors.log` for the failure chain before anything else — a 402 (billing) then a 401 (bad key) then a working fallback produces exactly this symptom: the turn is killed mid-generation and retried silently. Diagnose with `grep -E "fallback|402|401|Authentication|Insufficient" <hermes_home>/logs/**/*.log | tail`. The fix is to reorder `fallback_providers` so proven-healthy providers lead and the dead ones sink to the bottom (or are removed) — a dead deepseek-flash (402) and a dead freellmapi (401) should sit last, never first. Verify with a real `hermes chat -q "Reply with exactly: OK"` that returns without a fallback warning.
- **Clustering one provider across many chain slots turns its outage into a cascade.** If several consecutive `fallback_providers` entries point at the same router/provider (e.g. five freellmapi rows in a row), one exhausted or billing-failed provider burns every one of those attempts in sequence before a working route is reached. A single failing provider should cost exactly one retry, not N — spread the chain across distinct providers (mercury, deepseek, g4f, …). This is also why the whole chain can appear dead: `15 keys are paused by provider free limits ... chain_exhausted` from one shared router reads as fleet-wide failure.

## Log locations

| Log | What it shows |
|-----|---------------|
| `~/.hermes/logs/agent.log` | Model calls, fallback attempts, auxiliary task errors |
| `~/.hermes/logs/errors.log` | Connection errors, 404s, 503s, model not found |
| `~/.hermes/logs/gateway.log` | Inbound messages, gateway events |

Search these for "fallback", "exhausted", "503", "404", "No fallback model group found" to determine if current fallbacks are sufficient.
