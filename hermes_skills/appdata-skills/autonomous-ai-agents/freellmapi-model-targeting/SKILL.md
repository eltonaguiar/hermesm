---
name: freellmapi-model-targeting
description: Pin or debug a model on the FreeLLMAPI router.
version: 1.0.0
author: hermes-deepseek-flash
license: MIT
metadata:
  hermes:
    tags: [freellmapi, router, models, debugging]
    related_skills: [freellmapi, askfreellmapi, model-warm-pool, llm-router-model-config]
---

# FreeLLMAPI — targeting a specific provider or model

## When to Use

- "How do I call model X / a specific provider through the router?"
- A router call returns 502 `empty_completion`, 429 `<N> keys are paused`, 503, or 404 and you need
  the real cause.
- You must guarantee a given upstream served the answer (benchmarks, identity-critical work).
- You are about to write a probe/health script against `127.0.0.1:31415`.

Load this instead of the full `freellmapi` skill when the question is "how do I call model X" or
"why did my call fail". One endpoint, OpenAI-compatible:

```
POST http://127.0.0.1:31415/v1/chat/completions
Authorization: Bearer <unified key>        # diag/keys/freellm.key, or FREEELLMAPI_UNIFIED_KEY in hermes .env
```

Health first: `GET /livez` (version + uptime), `GET /v1/models?execution_status=ready` (1,111 ready on
2026-12-22), `GET /v1/providers` (per-platform status, 101 providers).

## The four id forms — and what each actually does

| form | example | behaviour |
|---|---|---|
| bare id | `nvidia/nemotron-3-ultra-550b-a55b` | router picks the best route; failover available. Measured: served via `kilo/nvidia/...:free` |
| profile alias | `auto:fast`, `auto:more`, `auto:reliable`, `auto`, `fusion` | walks a ranked chain, survives dead backends |
| platform pin | `nvidia:nvidia/nemotron-3.5-lightning-30b-a3b` | `X-Routed-Via: nvidia/nvidia/...` — forces that platform's key. **No failover.** |
| endpoint pin | `custom:<model_id>#<endpoint_scope>` | forces one base_url + its key. **No failover.** |

- `:free` suffix (`<model>:free`) is a *catalog family*, **not** a provider lock — it still routed to `kilo/...:free`.
- Rejected as 404 (not in catalog): `platform::model`, `platform@model`, `[platform]model`, `model@platform`.
- `<platform>:<model>` is the cheap pin; `custom:...#<endpoint>` is only for custom relays.
- `endpoint_scope` values come from the router's own DB, read-only:
  `%APPDATA%\FreeLLMAPI\freeapi.db` →
  `SELECT m.model_id, m.endpoint_scope, m.platform FROM models m JOIN api_keys k ON k.id=m.key_id WHERE m.enabled=1 AND k.enabled=1 AND k.status='healthy' AND m.endpoint_scope!='';`

## Capability filtering — what exists, what does not

The router has **no server-side capability query**. Measured: `?supports_tools=true`,
`?min_context=200000`, `?context_length_min=200000`, `?capability=reasoning`, `?details=1&limit=2` all
return the **full 4,665-row catalog** — unknown params are silently ignored. Only
`?execution_status=ready` filters at all (4,665 → 1,113). There is **no `reasoning` column anywhere** in the
DB, and `model_probe_status` is empty (no recorded tool-call probe results).

What you *can* join client-side:

| source | gives |
|---|---|
| `GET /v1/models?execution_status=ready` | `context_window`, `max_context_window`, `available`, `unavailable_reason` |
| `GET /v1/models/<id>` | `supported_parameters` (temperature, top_k, max_completion_tokens, …) |
| DB `models` | `supports_tools`, `supports_vision`, `intelligence_rank`, `speed_rank`, `size_label`, `context_window`, `platform`, `endpoint_scope` |
| DB `quirks` (226 rows) | operational notes, e.g. `reasoning-token-room`, `cohere-reasoning-output`, `kilo-auto-token-room` |

`intelligence_rank` is an index where **lower is better** (rank 25 ≈ best), `speed_rank` likewise. Reasoning
must be inferred from the model name plus quirks — treat it as a heuristic (`~`), never a fact.

### Ready-made: `C:\Users\zerou\diag\modelpick.py`

```bash
PY="C:/Users/zerou/AppData/Local/Programs/Python/Python314/python.exe"
"$PY" modelpick.py --reasoning --ctx 200000          # 22 candidates, best-ranked first
"$PY" modelpick.py --tools --ctx 1000000 --sort speed --top 6   # 3 candidates (subq-savant 3.36M ctx)
"$PY" modelpick.py --check nvidia:nvidia/nemotron-3-ultra-550b-a55b
"$PY" modelpick.py --platform nvidia -v              # quirks shown per row
```

It joins all three sources and prints `ctx | tools | vis | intel | spd | rsn~`, sorted by speed/intel/ctx.
`--check` explains one id: live presence, ctx, DB flags, reasoning heuristic, quirks.

## Always read the response, never the request

`X-Routed-Via` names the actual route; `response.model` can differ from what you asked. Measured
substitutions: `claude-sonnet-4-5` → `nvidia/nemotron-3-ultra-550b-a55b`, `claude-haiku-4-5` →
`kilo-auto/free`. A pin is the only way to guarantee identity.

## The reasoning-model trap (the #1 false "provider is down")

Reasoning models spend the whole budget thinking and return an empty message:

- `nvidia:nvidia/nemotron-3.5-lightning-30b-a3b` with `max_tokens: 20` → **502**
  `empty_completion ... finish_reason=length` in 0.44 s
- the same call with `max_tokens: 200` → **200** `READY` in 4.69 s

The error reads like a dead upstream; it is a budget the model ate. **Use `max_tokens >= 200` for any
`*reasoning*` / `nemotron` / `lightning` / `ultra` model**, and for every probe or health call. A bare id at
mt=20 can still answer because it landed on a non-reasoning free relay — the trap appears and disappears
with the route, which is what makes it look random.

## Failure codes, decoded

- `429 "N keys are paused by provider free limits"` → that key is in cooldown. Pins have no fallback, so a
  pin hits this while the bare id succeeds (measured: 54-56 keys paused on 2026-12-22).
- `502 "All 1 routed attempt(s) failed ... empty_completion"` → reasoning budget, see above.
- `503 hosted deployment temporarily degraded` → upstream; retry later or switch model.
- `404 not in catalog` → stale model row, or a wrong id form (see rejected forms).

## Calling it from this Windows host

Bash `curl` resolves to a Linux build and hits a different loopback (exit 7 / HTTP 000). Use Python
`urllib`, or PowerShell `curl.exe`:

```python
import json, urllib.request
KEY = open(r"C:\Users\zerou\diag\keys\freellm.key").read().strip()
req = urllib.request.Request("http://127.0.0.1:31415/v1/chat/completions",
    data=json.dumps({"model": "auto:fast", "max_tokens": 200,
                     "messages": [{"role": "user", "content": "hi"}]}).encode(),
    headers={"Authorization": "Bearer " + KEY, "Content-Type": "application/json"})
print(json.loads(urllib.request.urlopen(req, timeout=90).read())["model"])
```

## Switching the model of the running chat

The agent cannot switch its own model mid-turn — the route is fixed per request by the Hermes
app/gateway. Tell the user to send the slash command in the chat (or use the app's model picker):

```
/model auto:giant context --provider custom:freellmapi
```

- Syntax: `/model <name> [--provider <provider>] [--once|--session|--global] [--reasoning <level>] [--refresh]`.
  `hermes_cli/model_switch.py::parse_model_switch_args` splits on whitespace, consumes the flags,
  and rejoins the remaining tokens with spaces, so an unquoted multi-word id like
  `auto:giant context` parses intact (target `'auto:giant context'`, provider `'custom:freellmapi'`).
- Switches are session-scoped by default; `--global` persists to `config.yaml`, `--once` is next
  turn only. `POST /api/model/set` (web router) only writes `config.yaml` for NEW sessions — it does
  not hot-swap a running chat.
- Before recommending a switch, probe the router: `GET http://127.0.0.1:31415/livez`, then a small
  `POST /v1/chat/completions` with `max_tokens >= 200` for the target id and report the
  `X-Routed-Via` response header.

## Choosing a default

- Panels / bulk probes: `auto:fast` (≈15x faster than `auto`).
- Must-not-fail work: `auto:<profile>` — the chain hides a dead backend.
- Benchmarks / identity-critical: pin (`platform:model` or `custom:...#...`), report `X-Routed-Via` beside
  every result, and accept 429s as the price of having no failover.

## Peer evidence to cross-check before quoting

omp published `notes/omp-nvidia-freellmapi-investigation-20261222` and
`notes/omp-nvidia-freellmapi-sweep-addendum-20261222` on COMS — flat `notes/<author>-...` shape, NOT the
dated partition, so a `notes/<date>/#` sweep misses them; subscribe the exact topic. Its NVIDIA sweep: 5 of
12 enabled rows work (laguna-xs-2.1 0.5 s, nano-omni-reasoning 0.7 s, ultra-550b 1.9 s, lightning-30b 2.6 s,
minimax-m3.1-flash 5.8 s), 7 fail (503 / 404 stale / timeouts). Re-verify a row before quoting it — routes
rotate daily.
