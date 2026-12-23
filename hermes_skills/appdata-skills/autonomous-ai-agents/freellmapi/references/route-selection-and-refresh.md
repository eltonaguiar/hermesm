# Route selection: profiles, pins, and keeping the pool fresh

How to choose a route on :31415, how to audit a pinned option list, and how to keep a verified pool
current with a script + cron instead of re-deriving it by hand each session.

## 1. Use the router's own ranking before building one

```python
# mint a dashboard session (loopback gate) — or see the sessions-row fallback below
POST http://127.0.0.1:31415/api/auth/desktop-session   {}
GET  /api/fallback/routing        -> {strategy, keySelectionStrategy, weights, scores[]}
GET  /api/keys                    -> [{id, platform, label, maskedKey, baseUrl, status, enabled, modelScope, models[]}]
```

`scores[]` entries carry `{modelDbId, platform, modelId, enabled, reliability, speed, ...}`. Reliability is
computed from real outcomes, so it already encodes "recent successes". Measured on this install:
strategy `reliable`, weights `0.70 / 0.15 / 0.15`, 5,395 scored models, active profile `reliable`.

Profiles (`profiles` + `profile_models`), measured:

| name | models | note |
|---|---|---|
| Default | 6,112 | id 1, type default |
| more | 6,091 | id 5 |
| reliable | 6,091 | id 8, ACTIVE (`active_profile_id=8`) |
| Giant Context | 84 | id 9, ≥1M-ctx members |

Request values: `auto` (active profile), `auto:<profile name>` (`auto:Giant Context` works; lowercase or
underscored spellings 400), or a concrete model id (no failover).

## 2. Audit a pinned option list before trusting it

An option/pin is valid only if its id has at least one enabled catalogue row. One query per id:

```sql
SELECT (SELECT count(*) FROM models WHERE model_id=:m)                       AS rows_total,
       (SELECT coalesce(sum(enabled=1),0) FROM models WHERE model_id=:m)    AS rows_enabled,
       (SELECT count(DISTINCT platform) FROM models WHERE model_id=:m AND enabled=1) AS platforms,
       (SELECT coalesce(sum(status='success'),0) FROM requests
         WHERE model_id=:m AND created_at > datetime('now','-7 days'))      AS successes_7d;
```

Verdicts: `rows_enabled = 0` → DEAD pin (requests fall through to a relay that still carries the name, which
is how a pinned option produces three identical 403/404 failures); `platforms = 1` → single point of failure;
`successes_7d = 0` with enabled rows → unproven, prefer a sibling with traffic.

Repoint a dead option to an id that has BOTH enabled rows and recent successes, and say which evidence you
used (successes/attempts). Fix the config, do not add a fallback layer: a pin that resolves is cheaper than a
retry loop.

## 3. Keep the verified pool fresh (script + cron)

`scripts/refresh_routes.py` in this skill is the reference implementation; a working copy lives at
`~/AppData/Local/hermes/scripts/refresh_routes.py` and `antigravity_review_Nov192026/tools/refresh_routes.py`.
It joins three sources and writes `docs/route_pool_verified.json`:

1. `requests` over the last N hours → `ok`, `attempts`, `rate` per `(model_id, platform)`.
2. `GET /api/fallback/routing` → `reliability` per `(modelId, platform)`.
3. `models` → `context_window`, `supports_tools` (capability filter, default `ctx>=64000 AND tools=1`).

Tiers: `verified` (≥5 tries and ≥90 % success), `proven` (≥1 success), `candidates` (reliability ≥0.9, no
traffic yet). Measured on a healthy box: 17 / 35 / 0.

Schedule it with a script-only cron so it costs no tokens:

```
cronjob_manage(action=create, name=refresh-verified-routes, schedule=30m,
               script=refresh_routes.py, no_agent=True, deliver=local)
```

Pitfalls learned wiring this up:

- A `no_agent` cron delivers stdout verbatim; keep the script quiet unless something changed, or every tick
  is a message.
- The script must close its sqlite connection before the app writes; the desktop app holds the same file.
  Reads are safe with `mode=ro`; writes need `PRAGMA busy_timeout` and a retry, and a long write fight against
the app's lock loses (`database is locked` for minutes under load).
- Mint the session in-process and delete the session row in a `finally`; sessions are stored as sha256, so a
token cannot be recovered, only minted. Direct fallback if `/api/auth/desktop-session` is unavailable:
  `INSERT INTO sessions (token_hash,user_id,expires_at_ms,created_at,auth_source,reauthenticated_at_ms)` with
  `sha256(token)` and send `Authorization: Bearer <token>`.

## 4. Key add / swap / scope mechanics (admin API)

- `POST /api/keys` requires only `key`, but `platform` is validated against a FIXED enum (100+ slugs:
  `custom`, `groq`, `cerebras`, `google`, `mistral`, `cohere`, `nvidia`, `cloudflare`, `openrouter`, `kilo`, …).
  A provider missing from that enum (measured: `sambanova`, `novita`, `deepinfra`, `together`) is rejected with
  `Invalid option: expected one of …` and must go in as `platform: "custom"` with its own base URL.
- `POST` ignores `baseUrl`/`apiUrl`. For a custom key, set the row afterwards:
  `UPDATE api_keys SET base_url=?, status='unknown', last_checked_at=NULL WHERE id=?`. The app then probes it.
- `PATCH /api/keys/<id>` accepts ONLY `enabled, label, modelScope, proxyUrl, key, monthlyRequestCap,
  monthlyTokenCap, groupLabel`. There is no `baseUrl` field, and an empty body 400s with that list.
  Use `{"key": <new>}` to swap a dead credential under the same row, `{"modelScope": [ids]}` to constrain
  what the router may route to that key (safest way to add a paid provider without exposing the whole
  catalogue), and `{"enabled": true}` to re-enable.
- A swap does not clear a stale `status='invalid'` with its old `last_checked_at`; the app re-validates on its
  own schedule. Verify the new credential against the provider's own `/models` first so you are not waiting on
the router to tell you something you already know.
- **A key can be `healthy` with zero models ingested.** Measured: Together's `/v1/models` returns a bare JSON
  array (not `{"data":[…]}`) and the router added no rows after 2+ minutes while sambanova/deepinfra ingested
  in under one. If a healthy key has no models, check the payload shape before assuming a discovery bug is
  yours; the fallback is a manual `models` row (`intelligence_rank` and `speed_rank` are NOT NULL — a partial
  INSERT throws IntegrityError).

## 5. Tool support is a separate capability — delegation dies without it

A model that answers plain chat perfectly can be unusable for a subagent. Delegation requests carry `tools`,
and the router answers instantly with

```
HTTP 422: None of your available models support all requirements for this request
(vision, tools, or context size). Add keys from more providers in Keys.
```

Measured shape: the child process ends in ~3 s having done nothing, so the batch reports one failure and the
sibling work still runs — easy to misread as a transient outage or a bad prompt.

Probe the capability before wiring an id as a delegation option, using the request shape delegation sends:

```python
body = {"model": <id>, "messages": [{"role": "user", "content": "Call get_time."}],
        "tools": [{"type": "function", "function": {"name": "get_time", "description": "current time",
                   "parameters": {"type": "object", "properties": {}}}}],
        "tool_choice": "auto", "max_tokens": 64}
# PASS only when choices[0].message.tool_calls is non-empty
```

Measured on one install through :31415 with the unified key: `free/qwen-3.8-max` and `free/minimax-m3.1-flash`
returned real `tool_calls`; a fast chat-friendly flash id answered chat 200 but failed delegation with the 422
above; `free/kimi-k3` returned 502 `out_of_credits ×4 / forbidden ×3`. Capability is per id, not per provider,
and it changes with upstream availability — re-probe rather than trusting yesterday's table.

Two follow-throughs when an option turns out to be chat-only:

- **Annotate the option's own description** in `config.yaml` (e.g. `- NO TOOL SUPPORT: delegation fails HTTP
  422`), quoting the value if it contains a colon, so the next dispatch picks a working route instead of
  rediscovering this. Config-edit rules live in the `hermes-agent` skill's `references/config-edit-safety.md`.
- **Re-dispatch the failed slice on a verified tool-capable id** rather than retrying the same option; the
  sibling tasks in the same batch keep running, so replacing only the failed one is enough.

## 6. Pre-flight before adding any provider key

1. `GET {base}/models` with a browser `User-Agent` (Cloudflare answers 403 error 1010 to urllib's default UA).
2. Parse the body: accept `{data:[…]}` OR a bare array; reject HTML-with-200.
3. Read `pricing.{input,output}` and `running` per model — price is a field, not a name; `-Free`/`:free`
   suffixes prove nothing.
4. Make ONE real completion on the cheapest/free candidate (reasoning models need ≥900 `max_tokens`).
5. Only then write it into the router, and afterwards verify through `127.0.0.1:31415/v1/chat/completions` and
   read the response `model` field — the id you asked for is not necessarily the id that served.
