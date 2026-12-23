# Router health: model lifecycle, attribution, and our own repair tools

Read-only SQL against `%APPDATA%\FreeLLMAPI\freeapi.db`. Open with `file:...?mode=ro` and
`timeout=25`; the desktop app holds a write lock, so reads are safe and writes are not.
Everything below answers a question the UI cannot: *which model is dead, which key failed, and
what did that cost.*

## Table map (only the columns that matter for health work)

| table | useful columns | gotcha |
|---|---|---|
| `models` | `model_id, platform, enabled, key_id, source, endpoint_scope, supports_tools, context_window, rpm_limit, rpd_limit` | `source` is `catalog` (vendor feed) or `user` (whatever the last "check models" discovered for a key) |
| `requests` | `id, request_id, requested_model, model_id, served_model, platform, key_id, status, created_at, error` | the only place `key_id` lives for a call |
| `request_attempts` | `request_id, model_id, platform, outcome, error_summary, key_label, key_ordinal` | **no `key_id`** — join `requests` for it; `key_label` is a display string, not a join key |
| `rate_limit_cooldowns` | `key_id, platform, model_id, source, set_at_ms, expires_at_ms, created_at` | `source` ∈ authoritative / tier / credit / heuristic; `authoritative` is a provider-stated retry-after and must never be deleted |
| `provider_quota_state` | `platform, key_id, metric, remaining_value, reset_at` | `reset_at` is an ISO string, not ms — and most rows are stale |
| `catalog_model_tombstones` | `model_id, platform, source, reason, created_at` | only `source='upstream_eol'` (an explicit 410) writes here |
| `model_probe_status` | — | exists and is typically **empty**: there is no scheduled liveness probe |
| `settings` | `key, value` | `catalog_applied_version`, `catalog_last_sync_ms`, `routing_cooldown_ceiling_ms` |

## Error strings are a taxonomy — name the class before tuning

| response body | actual meaning | wrong conclusion it invites |
|---|---|---|
| `N keys are paused by provider free limits, first returns in under a minute` | **fleet state**: N keys are in provider-imposed pause | "per-key concurrency limit" — there is no such limiter |
| `All models exhausted: N routes checked (N model lacks tool-calling)` | the token's model family has no eligible route (often: model does not support tools) | "the router is broken" |
| `Model '<id>' is disabled` | that catalogue row has `enabled=0` | "the provider is down" |
| `Every routed provider reports the model as not found or removed upstream` | catalogue entry is stale; upstream dropped the id | "my key died" |
| `502 ... All N routed attempt(s) failed with upstream provider error` | id exists, providers fail | "wrong model id" |
| `200` with `choices: []` or empty `content` | `empty_completion` — a real provider defect worth counting | "success" |

`outcome` in `request_attempts` carries the same taxonomy. Distribution in a healthy-but-degraded
install ran roughly: ok ~81%, rate_limited ~5%, out_of_credits ~3%, client_abort ~3%,
forbidden ~2%, model_not_found ~1.6%, upstream_error ~1.5%, empty_completion ~0.9%, timeout ~0.4%.
A shift in `model_not_found` is the earliest signal of a provider swapping its lineup.

## Attribution: compute per-(platform, key, model) cost after a wave

The response tells you `model`, never which key or platform served it. Recover it after the fact:

```sql
SELECT r.requested_model, r.served_model, r.platform, r.key_id, a.outcome
FROM request_attempts a JOIN requests r ON r.id = a.request_id
WHERE r.created_at > datetime('now','-45 minutes');
```

Group by `(platform, key_id, model_id)` for attempts/ok/failures and separately by
`key_id, source` in `rate_limit_cooldowns` for rows written in the window. Two facts fall out that
the aggregate hides: a key can be `0/34 ok` while another is `21/22 ok` on the same model, and
`requested_model != served_model` rows expose silent substitution (`openrouter/free →
nvidia/...:free`). Prefer the callable version, `tools/wave_attribution.py --minutes 45`, which
writes `docs/wave_attribution.json` with substitutions, per-backend rows, and cooldown rows by key.

## Model lifecycle: what is automatic, what is not

- **Vendor catalogue feed: automatic.** `settings.catalog_applied_version` + `catalog_last_sync_ms`;
the app checks about twice a day and on demand ("Check for updates"). Rows land with `source='catalog'`.
- **Per-key discovery: manual only.** Rows with `source='user'` are frozen at the last "check models"
press. A provider that swaps its lineup keeps its retired ids `enabled=1` until someone presses the
button again. Check the split with `SELECT source, count(*) FROM models GROUP BY source`.
- **Removal: only on an explicit 410.** `catalog_model_tombstones` fills only from upstream EOL
answers. A model that disappears as `404` is never retired and keeps being routed.
- **No liveness probe.** `model_probe_status` has zero rows in a normal install, so nothing re-tests
a model on a schedule.

Practical consequence: "which of my checked models are dead" is answered by scanning
`request_attempts`, not by reading `models.enabled`.

```sql
-- stale: enabled, has history, no success in 7 days
SELECT m.model_id, m.platform FROM models m WHERE m.enabled=1 AND EXISTS (
  SELECT 1 FROM requests r WHERE r.served_model=m.model_id
    AND r.created_at > datetime('now','-7 days') AND r.status='success');
```

`tools/model_health.py` in the antigravity_review repo does this properly: last success per model,
consecutive failures at the *tail* of the model's history (a streak that ended in a success is not
a streak), stale count, tombstone candidates. It is read-only unless `--disable-after N` is passed,
which takes a DB backup, sets `enabled=0` only for candidates, records what it changed in
`docs/model_health_disabled.json`, and reverses with `--reenable`.

## Two id hazards that look like provider faults

- **Case variants are distinct rows.** `DeepSeek-V4-Flash` and `deepseek-v4-flash`,
`ByteDance/Seed-2.0-code` and `bytedance/seed-2.0-code` coexist. Requesting the wrong casing 404s or
routes to a different endpoint set. Probe the exact string you will send, in the exact case, and pin
spellings rather than trusting a catalogue-derived guess:
`SELECT model_id, enabled FROM models WHERE lower(model_id)=lower(?)`.
- **One id can serve from many backends.** Count `DISTINCT endpoint_scope` per `model_id` where
`enabled=1`; seeing double digits is normal, which is exactly why per-request attribution matters
and why "requested X" is never proof that X ran.

## Quota rows go stale — say "unknown", not "exhausted"

`provider_quota_state` keeps every row it has ever seen. Filter on freshness before quoting it:

```sql
SELECT count(*), count(*) FILTER (WHERE reset_at > datetime('now')) FROM provider_quota_state;
```

In a live install the majority had a `reset_at` in the past (oldest weeks back), so a count of
`remaining_value<=0` mixes current exhaustion with historical rows. When the router itself reports
`N keys are paused`, that number comes from its own live accounting — quote it as the current
figure and use the table only for shape (which platforms, which keys), never as a present-tense
verdict.

## Repairing our own router tooling (janitor/pacer/guard)

- **A read-only run does not exercise the delete branch.** A janitor edited to drop a rule can keep a
reference to a variable that only the `--apply` path evaluates; the report run passes, and the first
real delete commits and then crashes before writing its report. Always run both: report mode **and**
`--apply` against the backup, then confirm the printed "deleted N" line and that active rows actually
fell.
- **Delete on evidence, never on age.** The only rule that survives router upgrades: same
`(platform, model_id)` has a `success` in `requests` *after* the row's `set_at_ms`. A duration test
cannot fire once every row is written at `cooldownCeilingMs`, and age alone never proved a claim
false. Never touch `source='authoritative'`.
- **A scheduled probe manufactures the rows it measures.** Probe on demand immediately before a wave
(`--no-probe` as the default planning posture), never on a timer.
- **Blast radius is breadth, not duration.** After the vendor fixed model-level benching, each failing
`(key, model)` pair still writes its own row, so a wide wave costs `keys_serving_the_model` rows per
failing model. A lower ceiling bounds how *long* a row lives; only domain separation and staggering
bound how *many* rows exist.
- **`DELETE /api/fallback/penalty-inspector` and `PUT /api/fallback/routing`** need a dashboard
session from `POST /api/auth/desktop-session`; the routing PUT requires **both** `strategy` and
`cooldownCeilingMs` or it 400s.

## Capacity: keys are not a count, they are a shape

"We have a huge provider list, so running out should be rare" is wrong in a specific, testable way.
Measure the shape before quoting a capacity verdict:

```sql
-- redundancy, not size
SELECT count(*) AS keys, count(DISTINCT platform) AS platforms FROM api_keys;
SELECT count(*) FROM (SELECT platform FROM api_keys GROUP BY platform HAVING count(*)=1);

-- per-model supply, and how much of it is currently at zero
SELECT m.model_id, count(DISTINCT m.platform) AS platforms,
       (SELECT count(*) FROM api_keys k WHERE k.platform IN
          (SELECT platform FROM models WHERE model_id=m.model_id AND enabled=1)) AS keys,
       (SELECT count(DISTINCT q.key_id) FROM provider_quota_state q WHERE q.remaining_value<=0
          AND q.platform IN (SELECT platform FROM models WHERE model_id=m.model_id AND enabled=1)) AS keys_at_zero
FROM models m WHERE m.model_id=? GROUP BY m.model_id;
```

Measured shape on a 144-key install: **99 of 100 platforms hold exactly one key**, with one
`custom` platform holding ~45. That is breadth of suppliers, not redundancy — a single banned key
deletes a whole platform and there is no second key to fail over to. For the models actually routed
to, 45–48 keys exist and roughly half sit at `remaining_value<=0` at any moment, because free tiers
meter per `(key, model)`. So **exhaustion is rare at the fleet level and routine at the request
level**, and only the second kind produces 429s. "Add more keys" helps least exactly where it looks
most helpful: a 145th key on a single-key platform does nothing for a model served elsewhere.

Corollary: the router's `N keys are paused` counter is **model-scoped**, not fleet-scoped. It moves
(14 → 25 → 29) while the key count never changes. Never quote it as a supply statement about the
whole router.

## `supports_tools=1` is a claim, not a capability

Measured: **4,653 of 4,657 enabled `custom` models advertise `supports_tools=1`**, while a forced
tool-call probe over the same catalogue returned real `tool_calls` from **2–4 distinct domains** at
any moment (19 `NO_TOOL_CALL`, 6 × 502, 8 × 429 out of 44 candidates). Anyone planning dispatch width
from the flag over-estimates by orders of magnitude, and any "tool-capable models" count taken from
`models` is meaningless.

Rules:

1. Capacity = distinct domains that answered a real `tool_calls` response in the last probe. Nothing
   else. Run the forced-tool probe (`tools/route_pool.py`) immediately before a wave.
2. Never filter dispatch candidates on `supports_tools` alone; require a verified probe result, and
   treat chat-only or `<64K`-context rows as unusable for agent work regardless of the flag.
3. When reporting capacity to a user or a vendor, state the verified denominator and the advertised
   one side by side — the gap *is* the finding.

## Decision models are their own API — a chat 400 means "wrong endpoint", not "dead model"

A fourth non-chat class: providers now ship classifiers/decision models that return probabilities
instead of text. SubQ is the worked example.

```
POST https://api.subq.ai/v1/systemone
{"model":"subq-snap-1.3",
 "state":"<text or object to evaluate>",
 "questions":{"<name>":{"type":"noul|choice|score",
                        "instructions":"...",
                        "criteria":{"<option>":"<meaning>"}}}}
```

- `questions` is an OBJECT keyed by question name; a list is rejected
  `422 "questions: must be object"`. That 422 is useful evidence — it proves the path and auth shape
  are right, so a following 401 is purely credential.
- `choice` returns `{choice, probabilities{...}, confidence}` for 2–2,500 options; `noul` is a yes/no
  gate with a probability; `score` ranks 2–10. Limits: 256 questions, 16 images, ~384K context.
- The same account's CHAT models are `subq-savant-1.4` / `subq-savant-latest` (200 in ~0.4–0.8 s). The
  `snap` family answers `/v1/chat/completions` with `400 "does not support completions requests"` —
  correct behaviour for a decision model.

Useful for: picking among N real options (model/tool routing), pass/fail gates, reranking. Its output is
a prior over the option NAMES unless you supply real criteria — it knows nothing about which of your
routes is healthy, so it complements a success ledger rather than replacing it.

**Variant pruning after wiring a family.** Aliases are not all servable. One savant family of five
enabled rows measured: `subq-savant-1.4` 200, `subq-savant-latest` 200,
`subquadratic/subq-savant-1.4` 502, `subq/savant-1.4` 429, `subquadratic/subq-savant-1.4:free` 429.
Probe each alias and disable the ones that do not answer, or they become dead hops in every pool.

**Do not retire a model on one flaky completion.** A chat model that answered a "Reply: OK" prompt with
an opaque version-looking token (`rt1.0.KPgH7A`) answered `4` and `OK` correctly on two later probes with
the router naming the same model. Re-probe before writing it off; a single odd response is a flake, not
a verdict.

**SubQ's `/v1/models` is public** — 200 with no `Authorization` header, and 200 even with a bogus token.
A model list there proves nothing about the credential; only `/v1/systemone` or `/v1/chat/completions`
does. Same trap as sambanova, GitHub Models and modelscope.

## Reporting router defects to the vendor (the shape that got action)

A report that produces a fix leads with root cause and measurement, then separates what the reporter
can fix from what only the vendor can. Structure that worked:

1. **Reproduce + mechanism**, with numbers from the router's own tables and the app version read from
the binary (`ProductVersion`, or the `app.asar` sha256) — never "latest".
2. **Before/after table** for the fix, measured on the reporter's machine.
3. **Fixability split**: rows for *we can close this ourselves* vs *needs your side*, each with a
   one-line reason. This is what stops a thread becoming a wish list.
4. **Per-item write-up**: what we built, whether the problem is general or ours alone, the vendor-side
equivalent, a minimal sketch (SQL migration / response field / setting), and an **acceptance test**.
5. Mark explicitly which local patches are **ours alone** (client pacing internals, option tables,
   policy choices) so the vendor does not chase them.
6. One comment per coherent change, not per thought; put depth in a linked appendix doc rather than
   growing the thread. Verify the posted body by re-reading it (length + no secrets), and never post
   a retraction without re-probing the claim first — a wrong public retraction is worse than the
   original error, because the vendor acts on it.
