# Derived-artifact gates must require the writer's own provenance block

A gate that checks only the VALUES a mirror publishes cannot tell a fresh artifact from a
one-run-stale copy.

Measured 2026-12-08: the review mirror's `docs/forward_progress.json` at 18:33:08Z satisfied every
intrinsic check (`trials`, `t_min`, marks, verdict state) while the FTE writer had begun emitting a
`gate_provenance` block at 19:29:09Z. `tools/forward_progress_parity.py --check` returned rc 0
"PASS (8 tests)" on the stale copy, so a mirror one writer-run behind was indistinguishable from a
fresh one and the family denominator the bar was derived from stayed unpublished.

## Rule

When the upstream writer publishes its own reconciliation (denominators, enforced hurdles, mark
age), the mirror gate must:

1. require the block (absent = FAIL, naming the block);
2. assert `family_trials[family].declared == computed` and `computed == registry` denominator;
3. require every registry test to appear in the block and no unknown test to appear;
4. compare each test's `trials` / `t_min` to what the runner enforces;
5. have `--sync` validate the authority artifact through the SAME check, so a pre-contract or
   self-inconsistent upstream copy is refused rather than adopted;
6. prove it both ways: stale copy rc 1 naming the missing block, synced copy rc 0. Add one
   acceptance case per failure mode (missing block; block certifying an old bar; declared != computed).

## Sync + verify order

```
python tools/forward_progress_parity.py --check      # fails on the stale mirror
python tools/forward_progress_parity.py --sync       # adopts authority, re-renders tables
python tests/test_forward_progress_parity.py         # all cases
python tools/forward_progress_parity.py --check      # rc 0
```

Then commit only the forward surfaces (`tools/`, `tests/`, `docs/forward_progress.*`,
`docs/strategies.html`, `docs/prereg_forward_audit.json`, `diag/`), push, wait for BOTH the Pages
and hardening-gates runs to conclude success, and probe the LIVE JSON for the block plus the
rendered page for the new `generated_at` — the deploy lags the push and a 200 page does not prove
the new artifact landed.

## Related

Same family as "Two derivations of one published number: assert equality, publish UNKNOWN": a
number the writer states about itself is only trustworthy when a gate compares it to the registry,
not when a human reads it.
