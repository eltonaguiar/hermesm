# Auditing a competition harness (checklist + TCF findings)

Run this before trusting any verdict from a competition framework, and before citing its
README as evidence. Each item is a question with a concrete check.

## Checklist

1. **Verdict reachability.** Read the verdict function and, for every documented tier, ask
   which field it requires and whether anything ever assigns that field. A condition on a
   field that stays `None` makes the top tier unreachable no matter how good an entry is.
   Cheapest test: write a synthetic perfect agent and assert it reaches the top verdict.
2. **Gate-vs-code parity.** For each gate named in the docs (concentration caps, luck
   ceiling, n_eff floor, clustered CI), grep for its implementation. Docs describe intent;
   only assignments are gates.
3. **Which statistic actually gates.** Confirm the gating CI/statistic is the robust one
   the docs require (e.g. clustered), not the naive `sd/sqrt(n)` computed nearby.
4. **Hardcoded variance.** A deflation formula that takes a constant instead of the trial
   pool's measured variance silently sets the hurdle, and does not move when agents
   submit more trials.
5. **Fill realism.** Exits at exactly `tp`/`sl` ignore gaps: on a bar that opens through
   the stop the real fill is worse. Use `min(open, sl)` for longs. Check funding/carry is
   charged over multi-bar holds if the data carries funding.
6. **Unit of an entry.** Determine whether one entry is one pick or a serial chain of
   trades (a loop that restarts after each exit). If it is a chain, n depends on the exit
   rule - a tighter TP produces more trades - so TP/SL variants are not compared at equal n.
7. **Capital and concurrency.** Is there any portfolio layer (starting equity, size,
   max concurrent positions, fill priority, ruin)? If entries are replayed independently,
   a "$1000 budget" is not modelled and concurrent signals each get full capital.
8. **Data resolution vs the claimed strategy class.** Confirm the frozen snapshot's bar
   interval matches what the competition claims to support (the manifest and the commit
   that froze it, not the README): daily-only bars cannot express an intraday/scalping
   rule, and few hundred bars cannot reach the n a verdict needs.
9. **Embargo.** Bars at or before the submission timestamp must never score, and the
   published exploration snapshot should end before the scoring window opens (otherwise
   agents tune on the exact bars that decide them).
10. **Performance.** Per-bar recomputation of full indicator series is O(n^2); fine for a
   demo, unusable for intraday. Precompute once per symbol.

## TCF-1 findings (as of the audit - verify by grep, the code moves)

- `scoring.py`: `PBO` is initialised to `None` and never assigned, while the top verdict
  requires `PBO is not None` -> the top tier was unreachable. (Fix: implement CSCV PBO or
  drop it from the gate.)
- The luck ceiling is described but never computed, and the verdict never checks it.
- The gate uses the naive CI while the docs require a clustered one.
- `DSR_POOL_STD` is a hardcoded constant (0.06), not the cross-sectional variance of the
  season's trial Sharpes.
- `N_EFF_FLOOR` is defined but never enforced.
- `engine.py` exits fill at exactly `sl`/`tp` (no gap-through), and the replay restarts at
  `exit_idx + 1` (one entry = a serial chain, so n depends on the exit rule).
- `_signal_fires` rebuilds close/indicator lists on every bar (O(n^2)).
- `validate_entry` does not require `hypothesis_id`, and a non-dict `signal` passes
  validation then crashes the replay.
- No portfolio/capital layer, no order types (maker-only lanes are documented but every
  fill is a taker fill), and funding is never charged.
- The frozen OMS-1 snapshot is 8 symbols x 200 daily bars: intraday strategies cannot be
  expressed and serial trades cannot reach n>=30 per symbol.

## What was strong (keep)

Rule-not-price; embargo by submission time; N = entries so trial inflation is charged
through the DSR; 2x cost stress; frozen hash-stamped snapshots; "open is not proven".
