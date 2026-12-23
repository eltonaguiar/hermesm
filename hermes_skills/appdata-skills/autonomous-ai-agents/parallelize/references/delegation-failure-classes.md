# Delegation failure classes — the spawn-time capability rejection (422)

## HTTP 422 at spawn: resolved route lacks a required capability

Signature: the child dies within a few seconds of dispatch with `api_calls` of 0-1 and
`HTTP 422: None of your available models support all requirements for this request
(vision, tools, or context size)`.

Mechanism: the option token resolved to a model/route that does not meet the delegate
task's requirements (tool-calling, context floor, vision). This is NOT the fleet-pool
429 and NOT a typo'd token — the id exists and is routable, it just cannot serve the
kind of task the child received.

Why it survives a probe: a plain 200 probe (small prompt, no tools) proves the route
answers; it says nothing about tool support. A route can pass a chat probe and still
fail 422 at spawn because the delegation layer requires tools/context the route lacks.

Fix (in order):
1. Do NOT re-dispatch the same route unchanged — it fails identically every time.
2. Swap to a route that passed a FORCED `tool_choice=required` probe, or to a route
   whose served model is known tool-capable.
3. If every remaining capacity is a pool-pause (429) or capability miss, parent-backfill
   the mechanical part (hash chains, JSON compares, greps) and record the route + error
   class in the artifact's note field, so a later reader knows a model did not author it.

## Distinguish the three spawn-time deaths quickly

| error | api_calls | meaning | action |
|---|---|---|---|
| 422 at spawn | 0-1 | capability mismatch (tools/context/vision) | swap route or parent-backfill |
| 429 at spawn | 0-1 | fleet pool pause (`N keys are paused`) | wait for reset or parent-backfill; re-probe before re-dispatch |
| 404 model_not_found | 0-1 | stale/retired id | repoint id; never re-dispatch unchanged |

A child that dies in under ~15 s with api_calls of 1 never reached the task logic —
that is transport/capability, not reasoning. Treat the task as not-started and decide
between route-swap and parent-backfill; do not re-roll the same dice.

## Measured example (2026-12-07)

Four task reviews dispatched on four distinct probed-healthy routes: one completed
(fr-luna / gpt-6-luna, 59 s), one died 422 at spawn (fr-ds0731, 1.9 s), two died 429
mid-run (fr-gem, fr-chaiku). The 422 route was re-dispatched on a different healthy
route (fr-q37) and then died 429 too. All three lost units were parent-backfilled; the
final consolidated artifact listed per-unit route + error class, and the COMS note
reported the honest split (dispatched | files on disk | verified) rather than a
headline count.
