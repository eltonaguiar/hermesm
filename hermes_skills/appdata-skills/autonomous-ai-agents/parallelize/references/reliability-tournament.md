# Reliability tournament: comparing dispatch mechanisms at scale

Run a side-by-side experiment where N rounds on each dispatch path (in-line `delegate_task` vs kanban) prove which mechanism survives real provider failures. Designed for the "launch a tournament of 20 rounds each" ask.

## Harness layout (all under one diag/tournament dir)

- `topics.json` — array of round topics (rotate per round: crypto momentum, stock quality screens, forex mean-reversion, criteria review per asset class, …).
- `pool.json` — list of `[alias, delegate-option]` pairs from the warm distinct model pool (dedupe by resolved `metadata.served`).
- `roundN_briefs.json` — per-node brief dicts: `{node, model, option, lens, topic, artifact}`. Vary a per-node `lens` (stocks/crypto/forex/portfolio) over the round topic so each artifact is distinct and checkable.
- **Per-track artifact dirs — MANDATORY.** Track A writes to `inline/rNN_nodeXX.json`, Track B to `kb/rNN_nodeXX.json`, and each artifact carries `"track":"inline"|"kanban"` plus `node`/`model`/`lens`/`ok`. Identical paths across tracks cause one track to clobber the other (observed failure). After each round, count artifacts per track and confirm the track tag matches before treating the round as valid.

## Round validity rule (user-defined)

A round **does not count** if ≥3 subtasks failed/stalled at dispatch. Track `round_ledger.json` per round: `{dispatched, artifacts, clean, valid, failed_initial, note}`.

## Per-round tax

1. Probe the pool for warm distinct models (exact "1+1 → 2" probe, 10s timeout; 429/empty/timeout = DEAD, no retry).
2. Generate briefs for both tracks from the same round topic (identical spec).
3. Track A: one `delegate_task` call with 10 tasks, per-task `option` = distinct warm route.
4. Track B: `kanban create` with `--body-file` per task (never inline `--body`), `assign <id> default` (read exact IDs from `kanban list --json`, not grep of create output), then `kanban dispatch`. Run dispatch passes until all assigned tasks spawned; `skipped_per_profile_capped`/running-claimed are normal races.
5. Post-dispatch health check on both tracks (list + transcript tails at 10s and 60s; kill silent/stalled).
6. On 429/stall: purge-and-swap to a warm model NOT in flight; if router pool exhausted, fall back to verified direct providers (axforge / tokenharbor) or complete the mechanical write in-parent.
7. Verify artifacts on disk (schema + computed value + track tag), then update the ledger. Verification tiers: a node file MISSING or 0 bytes → re-dispatch that node (content is gone) with a recovery brief = Python-write + no-placeholder guard; all content fields present but a schema flag like `ok` missing or a field truncated → fix it in the parent (load, repair, write back), do NOT re-dispatch for a one-field repair.

## Gotchas learned

- Kanban worker writes clobbered inline artifacts when paths were shared — the single most damaging harness bug; disjoint dirs + track-tag assertion catch it.
- Grep-captured kanban task IDs from `create --json` can differ from real board IDs; always re-read `list --json`.
- Failures at dispatch are burst-correlated (many models 429 together) — a "5/10 failed" round is usually deep cooldown, not random death. Log the burst as the failure mode.
- A child can write its artifact then fail its reply (429) — judge by the artifact on disk, not the child's reported status.
- **Never run two kanban driver instances concurrently — they create exact-duplicate board tasks** (title repeated 2× per node), so the driver's `len(mine) != 10` check fails and the round completes with ZERO artifacts. If a round shows 17-20 tasks for a 10-task round, a second driver instance collided. Recover: archive all but the earliest-`created_at` copy per title (`hermes kanban archive <id>`), confirm exactly 10 tasks per round remain, then relaunch ONE driver.
- **Artifact on disk is not proof of content**: a child can write valid JSON whose fields are the template placeholders (`<2-4 sentence concrete strategy>`, `<specific>`), or leave a 0-byte / locked file that `exists()` reports as present. Verification must reject placeholder text and require size > ~50 B and a parseable JSON with non-empty required fields — existence alone is insufficient.
