---
name: parallelize
---

# Model health pre-flight and gateway rules (added 2026-12-07)

Companion to `references/dispatch-width-and-failover.md`, which covers width/failover mechanics. This file covers what to check before composing a wave and how to handle blocked routes.

## Gateway rule (user-mandated)

HTTP 402/404 failures on a model+provider must NOT be re-dispatched on the same route.
- 402 = no billing/tokens on that provider — retrying the same route is futile.
- 404 = the model is gone from that provider — the route itself is dead.
- Recover failed tasks on a distinct verified-healthy route instead.
- Re-dispatching the same child on the same route wastes wall clock and corrupts stability tracking (a blocked route counted twice looks like two separate failures).

## Model health pre-check

Before composing a wave, probe each candidate route with a nonce PONG call (temp 0, max_tokens 16):
- Include a unique nonce in every prompt so `response_cache` cannot serve a fake success.
- Routes that timeout, ignore instructions, return non-200, or answer with a different model than requested are dead for this wave — do not include them.
- Re-probe routes that previously timed out once; a transient timeout can clear.

## Dispatch stability tracking

After each wave, record completed/failed per batch and the routes used:
- Re-dispatch failures on distinct verified routes, never on blocked ones.
- Track batch outcomes as a stability metric: e.g. "Batch 1: 2/3 complete + 1 recovered on alternate route; Batch 2: 0/4 all blocked routes."
- A wave is not progress until a child returns — dispatched-and-waiting and dispatched-and-doomed look identical from the outside. Never report a wave as "running" in place of a result you owe.

## Pointer

Related depth: `references/dispatch-width-and-failover.md` (measured width/failover matrix, context floor gate, dry pool, output_schema constraints, poisoned pool cleanup).
