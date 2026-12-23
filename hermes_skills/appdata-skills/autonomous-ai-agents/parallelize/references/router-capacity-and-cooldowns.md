# Router capacity and cooldowns (FreeLLMAPI :31415)

Everything here is measured from `%APPDATA%\FreeLLMAPI\freeapi.db` and the live router, and is the
procedure that actually restores capacity. Read this before diagnosing "the fleet is dead".

## 0. Check the installed build FIRST — the key-wide bench is fixed in v0.16.67

```powershell
(Get-Item "$env:LOCALAPPDATA\Programs\freellmapi-desktop\FreeLLMAPI.exe").VersionInfo.ProductVersion
```

- **<= 0.16.55**: one model-tier 402/403 benched EVERY model on that key for 24 h. Sections 1–3 apply in
  full.
- **>= 0.16.67**: only the model that failed is benched. Update, then do the one-time repair — the legacy
  rows survive the upgrade, so clear them once (`DELETE /api/fallback/penalty-inspector`, i.e.
  `router_admin.py --clear`) and set the ceiling to ~10 min. After that, the pacer/pool/guard machinery is
  latency tuning, not a correctness fix: domains still decide how many backends a wave really has, but a
  single tier error no longer takes a key's whole roster with it.

Do not keep publishing the pre-fix blast radius as current behaviour once the host is updated.

## 1. What a bench actually is

`rate_limit_cooldowns(platform, model_id, key_id, set_at_ms, expires_at_ms, source)`.

- A failure does not bench a model — it benches **the whole relay KEY, every model that key serves**.
  Bursts share one `created_at` and one `key_id`, which is how you recognise them:
  `SELECT key_id, count(*), min(created_at) FROM rate_limit_cooldowns GROUP BY key_id ORDER BY 2 DESC`.
- `source` classes: `credit` (402, router's guess), `tier` (403 model/plan gate), `heuristic` (90 s /
  ladder guesses), `authoritative` (provider Retry-After — the only one that is real).
- Defaults are a DAY: `PAYMENT_REQUIRED_COOLDOWN_MS` / `MODEL_FORBIDDEN_COOLDOWN_MS`, shortened only when
  `routing_cooldown_ceiling_ms` is set. A fresh install therefore turns one bad request into a day of
  dead routes, persisted across restarts.

## 2. Set the ceiling through the admin API (durable)

The dashboard API wants a session bearer token. Two ways to get one, in order of preference:

1. **Ask the app for one:** `POST /api/auth/desktop-session` with `{}` returns `{token}` — no password,
   loopback-gated. This is the documented path and it writes nothing into `sessions`.
2. **Mint a row yourself** (fallback when the endpoint is unavailable). `sessions` stores only
   `sha256(token)`, so a token can be MINTED but never recovered:

```python
h = hashlib.sha256(token.encode()).hexdigest()
con.execute("INSERT INTO sessions (token_hash,user_id,expires_at_ms,created_at,auth_source,reauthenticated_at_ms)"
            " VALUES (?,?,?,?,?,?)", (h, 1, now_ms + 1800_000, ts, "desktop", None))
```

Minting leaves a row behind if the run is interrupted, so prefer (1) unless it 401s.

Then, with `Authorization: Bearer <token>`:

```
PUT    /api/fallback/routing   {"strategy": "reliable", "cooldownCeilingMs": 600000}
DELETE /api/fallback/penalty-inspector      # clears every active penalty
GET    /api/health                          # per-platform key counters
```

Gotchas that cost real time:

- `PUT /api/fallback/routing {"cooldownCeilingMs": N}` ALONE returns 400 (`strategy` is required).
  Send both fields.
- Check the PUT status before reading anything back: the helper's error path returns a string, not an
  HTTP code, so `if status == 200` silently treats a network failure as success.
- Guard the mint itself: if the INSERT raises, the `finally` block that deletes the session then raises
  `UnboundLocalError` and the session row survives. Initialise the hash to `None` and only delete when set.
- Delete the minted session afterwards; interrupted runs strand sessions, so sweep
  `sessions WHERE auth_source='desktop' AND created_at < now-1h` on the way IN as well. Format the cutoff
  in the SAME clock basis the app writes with (local), or a DST shift makes it delete the wrong rows.
- Admin routes return 401 to the unified API key — minting is the only path in.

Verify the ceiling took: `SELECT value FROM settings WHERE key='routing_cooldown_ceiling_ms'` and check
that new rows have `expires_at_ms - set_at_ms ≈ ceiling`, not 86,400,000.

## 3. Clear only what you can justify (never by age)

Delete a `credit`/`heuristic` row when either is true:

- **LEGACY**: `expires_at_ms - set_at_ms > 1.5 * ceiling` — written before the ceiling existed, so it can
  never be honest. This is the 24 h flood.
- **RECOVERED**: a `requests` row exists for the same `platform` + `model_id` with `status='success'` and
  `created_at` AFTER the bench was **set** (`set_at_ms`). Direct proof the claim was false.

Two rules that a review caught the hard way:

- **Per-model evidence only. Never disprove a bench from a sibling model.** Free tiers are metered PER
  MODEL (a $0.10/mo or a shared €20/mo wallet), so one model succeeding on a key says nothing about a
  different model's credit bench. Measured: on one key `gemini-3.7-flash` was 2 ok / 22 fail while
  `gemini-3.5-flash-lite` on the same key was 20 ok / 2 fail. A key-level rule deleted 46 truthful
  benches, each deletion re-probed a dead route and re-benched it — the churn loop the tool exists to
  stop. Do not add "any success on this key disproves the burst" back.
- **Compare against `set_at_ms`, not `created_at`.** On this instance `created_at` predates the actual
  write by ~11 minutes (up to 47), so "success after created_at" can be a success that happened BEFORE
  the bench existed. The duration test already uses `set_at_ms`; use the same column for the evidence
  test or the two paths disagree about what "after" means.

Also treat a burst as one write even when the router stamps rows across several seconds: group by
`(key_id, set_at_ms window)`, and build the delete list with `set(...)` so a row proved twice is deleted once.

Never delete `authoritative`. Never delete on age alone: a genuinely exhausted key then gets cleared and
retried every cycle, which is the loop you were trying to break. Back up the DB before any write.

## 4. Quota domains: why model counts lie

The quota unit is the credential, not the model name. Derive the domain from the `key_id` that has been
writing cooldowns for that model:

```sql
SELECT key_id, platform, count(*) FROM rate_limit_cooldowns
 WHERE model_id=? GROUP BY key_id, platform ORDER BY 3 DESC LIMIT 1;
```

Assign one child per domain. Measured: `fr-luna` and `fr-ds-direct` resolved to the same key;
`fr-nv` and `fr-cmd` resolved to the same platform — a "6 distinct models" wave had 2 real backends.

## 5. Build capacity from the catalogue instead of the pinned tokens

When the ~20 delegate tokens look exhausted, the fleet is usually fine and the catalogue is not being
used. `route_pool.py` does this:

1. Pick platforms with recent successes (`requests.status='success'` in the last N hours) — that single
   filter skips every dead platform.
2. Exclude models with `out_of_credits`/`forbidden` history and models on an active cooldown.
3. Require `COALESCE(supports_tools,0)=1` and `COALESCE(context_window,0)>=64000`, then re-check the
   **SERVED** id after probing — the router substitutes, and a 3,276-token or tool-less substitute is
   rejected by Hermes at spawn.
4. Probe concurrently and **force the tool call**, then inspect the response:

```python
body = {"model": m, "messages": [{"role": "user", "content": "s"}], "max_tokens": 16,
        "tools": [{"type": "function", "function": {"name": "noop", "parameters": {"type": "object", "properties": {}}}}],
        "tool_choice": {"type": "function", "function": {"name": "noop"}}}
# a route that merely TOLERATES `tools` still fails here
if not (resp["choices"][0].get("message") or {}).get("tool_calls"):
    reject("NO_TOOL_CALL")
if not resp.get("choices"):
    reject("EMPTY")          # 200 with no choices is not liveness
```

`tool_choice="auto"` is not enough: with 45 candidates it returned **200 for 16 models that never
produced a `tool_calls` block** — they answer chat and die in a child with "model lacks tool-calling".
The catalogue flag `supports_tools=1` is a claim, not evidence; only a returned tool call is.

5. Context: take the **minimum** of every known window for (requested id, served id), scoped to the
   candidate PLATFORM — not `max()` across all rows. One `SELECT max(context_window)` let a model pass on
a sibling key's 64K row while the deployment it was actually served by had 6,553 tokens.

6. Exclude `@cf/*` (Workers AI) ids outright: the catalogue row advertises 64K, the served deployment
   is 6,553, and Hermes rejects it at spawn after the pool has already counted it as capacity.
5. Group survivors by platform (= domain) and write `docs/route_pool.json`; map each domain to a delegate
   `option` (`pool-<platform>`) in `delegation.backends.model_map.options` so agentic children can use
   them. Refresh those options only when no wave is in flight — rewriting them mid-wave strands children
   that have not resolved a model yet.

When a model's quota domain is ambiguous, prefer the platform that the POOL verified over the platform
listed in `models` (the catalogue files many relay models under `custom` even when another platform
served them). Pool models otherwise collapse into one `platform:custom` domain and the guard under-counts
capacity that exists.

Measured: 56 candidates → 38 live → 11 distinct domains, and 10 concurrent requests across 10 domains
succeeded 10/10 in 85 s wall with 0 new cooldown rows, while the pinned `fr-*` set managed 2.

**Then re-measure the same pool with the forced-tool probe: 45 candidates → 9 live → 5 domains.** The
chat-capacity number (32/12) is roughly 4x the dispatch-capacity number. Always quote the tool-forced
figure when claiming how wide a wave can be; a pool that says 12 domains but probes 5 is how a 10-wide
wave becomes a 7-child partial delivery that looks like a dispatcher failure.

A pool is a SNAPSHOT of a decaying fleet: rebuild it immediately before each wide wave, and treat
"11 domains" from an hour ago as unknown until re-probed.

## 6. Failure taxonomy — classify before retrying

| signature | meaning | action |
|---|---|---|
| 402 "available to accounts that have purchased credits" | model-tier gate, misclassified as account bankruptcy | this is the upstream bug; locally it is a `tier` row, not a reason to avoid the model forever |
| 402 "insufficient balance" / "no active plan" | genuine account state | do not probe; respect the bench window |
| 403 "free quota has been exhausted" | per-model daily quota | wait for reset; a retry inside the window re-benches the key |
| 429 "Trial key … 1000 API calls / month" | hard monthly cap on that credential | remove from rotation, it is a budget not a rate limit |
| 404 `model_not_found` | id form is wrong or the entry is stale | probe the exact string; bare ids usually work (`kimi-k2.6`), vendor prefixes often do not |
| 502 on every attempt | upstream broken for that id | mark the route unusable; another id form will not fix it |
| "context window … below the minimum 64,000" | served model is too small for Hermes | filter on the served model, not the request |

## 7. What to quote after a fix

Report three separate numbers, because they move independently:

1. active cooldown rows by source (did the flood clear?),
2. bench duration in minutes (did the ceiling take? 10.0 vs 1440.0),
3. rows added by the wave you just ran, split by key (did the blast radius shrink?).

A wave that delivers fewer rows but the same deliveries did not fix anything; a wave that delivers the
same rows with a 10-minute expiry only shortened the hangover.

## 8. Verify artifacts parent-side; a child's digest is not evidence

Status and disk disagree in both directions, so verification has to be mechanical:

```python
# parent, after the batch
for p in artifacts:
    raw = open(p, "rb").read()
    h = hashlib.sha256(raw).hexdigest()
    ok = h.startswith(child_reported_sha256[:16])   # compare, never trust
```

Measured classes from one 9-child wave:

| class | evidence |
|---|---|
| verified | 5 of 7 files: parent hash == child-reported hash |
| **fabricated digest** | a child reported `sha256 3f0762b5` for a file that did not exist |
| invalid identity | a file existed but its `model_self` was `"placeholder_model_id"` |
| unverified | a real file, but the child reported no hash at all |
| failed-but-delivered | status `failed` (429 on a later call) with a real, hash-matching file |

Publish the **split**, never the count: `dispatched | files on disk | sha256-verified`. "9 dispatched"
and "7 delivered" are both wrong summaries of the same wave.

## 9. Guard passthrough: a wrapper that drops a flag silently changes semantics

`wave_guard.py` wraps the pacer, so every pacer flag needs a guard twin or the wrapper quietly runs a
different policy than the one you tested:

- `--max-concurrent` — without it the guard used the pacer's hardcoded 6 and refused a 10-route wave a
  config cap of 10 allowed.
- `--no-probe` — without it the guard probes and therefore writes the benches it is supposed to protect
  against.
- `--force` — without it any route with a recent 402/403 cannot be probed THROUGH the guard at all.

Rule: when you add a flag to the tool a wrapper calls, add the passthrough in the same commit and
re-run the wrapper's refusal cases. Three separate one-line omissions in one session is the pattern,
not bad luck.

## 10. Back up before upgrading the app (the store holds keys, so the backup is sensitive)

Never upgrade an Electron app that owns a SQLite store without taking a verified copy first — the DB
carries every API key, and a downgrade is not possible once the schema migrates.

1. **Copy with SQLite's online backup API, not a file copy.** The app is live and a plain copy can catch a
   half-written WAL: `src = sqlite3.connect(f"file:{db}?mode=ro", uri=True); src.backup(dst)`. Copy
   `-wal`/`-shm` afterwards only for completeness.
2. **Copy the user-data dirs too** — the DB is not the whole state: `%APPDATA%\FreeLLMAPI`,
   `%APPDATA%\freellmapi-desktop`, `%LOCALAPPDATA%\freellmapi-desktop-updater`, plus the Hermes
   `config.yaml` and any pool/gate artifacts that describe the current state.
3. **Ignore one locked file rather than failing the backup**: Chromium's `Network\Cookies` is held open by
   the running app (`WinError 32`). Nothing router-related depends on it — sessions are minted on demand.
4. **Verify by row counts, not by file size.** Open the copy and compare `api_keys`, `models`,
   `rate_limit_cooldowns`, `requests`, `request_attempts`, `settings` against live, plus `PRAGMA quick_check`.
   A backup whose counts differ from live is a backup of a different moment; say so instead of "done".
5. **Write a manifest** (version pair, source path, per-file sizes) next to the copy and put the whole
   directory somewhere git cannot reach — outside every repo, and covered by `freeapi.db`/`config.yaml`/
   `*.key`/`.env` in `~/.gitignore_global` so a sibling checkout cannot commit it later. Verify with
   `git add -n <dir>` expecting `outside repository`.

## 11. Onboarding a provider key (and why a "free" model can still 402)

Get a session first (section 2). Then:

```
GET    /api/keys                 # list; maskedKey only, never the secret
POST   /api/keys                 # {"platform": ..., "key": ..., "label": ...} -> 201, status "unknown"
PATCH  /api/keys/:id             # enabled, label, key, modelScope, proxyUrl, monthlyRequestCap,
                                 # monthlyTokenCap, groupLabel — and NOTHING ELSE
```

- **`platform` is validated against a fixed enum** (~100 slugs). A provider that is not in it cannot be
  created under its own name: post it as `platform: "custom"` and set `base_url` **directly in the
  `api_keys` row** (`UPDATE api_keys SET base_url=?, status='unknown', last_checked_at=NULL`). `PATCH`
  rejects `baseUrl`/`apiUrl`/`base_url` outright with "At least one of enabled, label, modelScope… must be
  provided", so the DB update is the only path. Re-read the row to confirm the base landed.
- **Validate the credential before adding it**, against `{base}/models` with a `Bearer` header — cheaper
  than a router health-check and it writes no cooldown rows. Read the code precisely: **401 = revoked**
  (get a new key), **402 `credit_limit` / `insufficient balance` = VALID but unfunded** (adding it buys a
  402 loop, ~144 retries/day at a 10-minute ceiling), **403 from Cloudflare (body `error code: 1010`) is
  often just a missing browser User-Agent** — retry once with a Chrome UA before calling the key dead.
- **`/v1/models` returning 200 proves authentication, not entitlement.** A funded-check and a `pricing`
  block are separate facts; quote them separately.
- **"Free" is a field, not a name.** Judge a free tier from `models[].pricing.{input,output} == 0` plus
  `running == true`, never from an id suffix (`-Free`, `:free`). Suffix matching both invents free tiers
  that were retired and misses zero-priced ids that never had the suffix. A zero-priced model can still
  402 when the account gate is unfunded, and a `running: false` model is listed but not serving.
- **A reasoning model with a small `max_tokens` returns empty content and `finish_reason: length`** while
  billing you for reasoning tokens. Budget >=900 completion tokens when probing one, then read
  `usage.completion_tokens_details.reasoning_tokens` before concluding it is broken.
- **Scope a paid-capable key on purpose.** After adding a key that can spend real credit, `PATCH`
  `modelScope` to the specific free model ids so a round-robin cannot charge the account; verify by
  listing the key again and checking the scope field, not by trusting the request.
- Delete the minted session when done (`DELETE FROM sessions WHERE token_hash=?`) and sweep stale
  `auth_source='desktop'` rows on the way in.
