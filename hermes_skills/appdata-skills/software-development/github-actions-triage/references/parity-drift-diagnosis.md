# Diagnosing drift between two implementations of the same rule

For parity tests that pipe the same records through a JS and a Python implementation and fail on any
divergence (tier, gate verdict, score band).

## Procedure

1. **Read the CI artifact, not just the exit code.** These tests usually upload a baseline JSON holding
   `total_picks`, `divergent_count` and the first N divergences with `js_result` / `py_result` per
   record. That gives the exact record id and the shape of the disagreement (null vs a value, different
   tier, different gate name).
2. **Reproduce on the same input the workflow uses.** Copy the payload URL out of the workflow's fetch
   step and download it; a gitignored payload is never in the checkout. Fetch the implementation files
   from the default branch (the python tool, the node CLI, the shared gate module) into a scratch tree
   and run the parity tool there. The divergence COUNT will differ from CI because live data rotates —
   that is expected; what must reproduce is the mechanism.
3. **Isolate one record.** Dump the divergent record to its own JSON and evaluate both sides with the
   identical input, empty registries, one call each. If they still disagree, it is a code drift, not
   correlation/order state. If they agree in isolation, the divergence is stateful — the loop threading
   a registry differently on each side.
4. **Find the binding condition by mutation.** Flip one field at a time on the isolated record (score,
   trust_score, confidence, asset_class, tier, direction) and print the verdict for each. The field whose
   smallest change flips the verdict names the gate. Raising `trust_score` from 5 to 6 flipping the
   verdict while score/fwdWr/confidence do nothing says "trust floor", not "score floor".
5. **Compare the parameter sources.** The usual drift class is one side hardcoding defaults while the
   other merges a config file — the numbers must agree by hand and eventually stop agreeing. Grep the
   other implementation for the key the first one uses (`commodityConfidenceMin`, `trustScoreMinOther`),
   and check the config JSON too: an absent key plus a hardcoded fallback on one side is itself the bug.
6. **Patch, re-measure, quote both numbers.** Re-run the parity tool on the same payload and require the
   divergence count to reach 0 (or account for every residual). Report the intermediate step too
   ("68 -> 67 after the commodity floor -> 0 after the trust floor") so each cause's share is visible.

## Pitfalls

- **Read the PASS predicate before comparing detail functions.** A divergence in the reported tier looks
  like a tier-mapping bug but is usually a pass/fail disagreement; the tier mapper only runs after a pass.
  Read `passesX(pick)` on both sides first — one may be `evaluate(pick, {})` with no registry while the
  other threads an accumulating one.
- **Tier mappers that fall through to the same default on both sides cannot diverge.** If both end in
  `else 'grade-a'`, stop looking there.
- **Local runs need the package skeleton.** These repos import `tools.x` — an empty `tools/__init__.py`
  plus the directly imported modules is enough; chase `ModuleNotFoundError` one file at a time rather
  than cloning the world.
- **A local reproduction count larger than CI's is not a contradiction** when the payload rotates between
  runs. State the sampling difference, then show the single-record case matching the CI artifact exactly.
- **Fix the drift at its source, not per-call-site.** Two ports each loading their own defaults will
  re-diverge; the durable fix is one source of truth (config file) plus a test asserting the two
  parameter dicts are equal key-by-key.
