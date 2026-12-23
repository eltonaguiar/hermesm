# Per-class edge verdicts and the tracking ledger

Rules and traps for turning `at_local_picks` into per-asset-class verdicts that
survive scrutiny. Companion to `pnl-repair-and-measurement-traps.md`.

## The ledger

`edge_test_ledger` (same schema, `ejaguiar1_stocks`):

    PRIMARY KEY (run_id, asset_class, strategy, scope)
    columns: generated_at, window_months, n, flats, mean_A, p_A, mean_B, p_B,
             cost_bp, verdict, scope, source

`scope` is one of `class`, `strategy`, `direction`, `cost_stress`, `stability`,
so a verdict flip at 2x cost or a strategy concentration stays visible
historically instead of living only in the moment. Ingestion is idempotent
(`ON DUPLICATE KEY UPDATE`) - re-running with the same `run_id` corrects a row
rather than adding a second one.

Rotate ONE class per hour (`edge_hourly.py` picks the oldest ledger entry).
Scanning every class every hour re-reads six months of a 147M-row table for no
new information.

## Verdict gates (all must hold for EDGE)

1. Both conventions pass: A = executed rows only, B = flats scored at -cost,
   `p_A <= 0.025` AND `p_B <= 0.025`.
2. `n >= 30` INDEPENDENT trades after dedupe on `(symbol, direction, entry, exit)`.
3. Survives 2x class cost at `p <= 0.025`.
4. Both window halves non-negative.

CONTESTED = one convention only, or passes but fails 2x cost or the halves.
KILL = both bootstrap bounds below zero.

## Traps that produced wrong verdicts

**`dual()` has no sample-size gate.** It stamps EDGE on 24 trades if the
bootstrap likes them. Gate the verdict separately: `n < 30` => `too-thin`,
regardless of p-value. Keep the raw label in `verdict_raw` for audit. This bit a
class-level run (UNKNOWN, n=24, B=+1.066%, p=0.0008) that would otherwise have
been reported as the find of the session.

**Class-level cost stress mixes the sides.** A class can look dead at 2x cost
only because its short side is bleeding while the long side is fine. Always
re-run the surviving side alone at 2x/3x before declaring the surface dead.
Measured example: CRYPTO class B=+0.230 (p=.088) and dead at 2x, while CRYPTO
LONG is +0.581 (p=.0000, n=1078) at 25bp, +0.331 (p=.028) at 50bp, +0.081
(p=.334) at 75bp. The long side is real but its entire margin is the cost
assumption - that is a different conclusion from "no edge".

**A class EDGE with no strategy at n>=30 is unattributable.** FUTURES scores
EDGE on 66 independent trades (B=+1.736%, stable across both halves, survives
3x cost) yet not one strategy reaches n>=30. You cannot deploy what you cannot
name; report it as a promising but unattributable class, not a signal.

**Concentration test.** If one strategy is >60% of a class's independent trades,
the class verdict IS that strategy's verdict. FOREX: 73.7% in
`forex_rsi2_mean_reversion`, and the class dies at 2x cost.

**Duplicate rate is a finding, not housekeeping.** 70.1% of FOREX resolved rows
and 62.1% of EQUITY rows collapse on the dedupe key; a class whose "sample" is
mostly re-resolutions has an n far smaller than its row count suggests.

## Follow-up: what the class winners actually are (2026-11-28)

**FUTURES +1.736% is spread across ~15 strategies, none above n=7.** The class
mean is real arithmetic over 66 independent trades, but attribution shows
commodity_tsmom_12m n=7, seasonal_momentum n=7, futures_tsmom_winner n=6,
agricultural_spread n=6, futures_connors_rsi2 n=5, then a tail of n=1-2.
Several print p=0.0000 - that is the bootstrap, not evidence: a moving-block
bootstrap over 5-7 points with a tight range produces zero favourable resamples
by construction. Conclusion: not one rule repeating, and not a signal either -
it is a pile of small samples that happen to be positive.

**CRYPTO long-only +0.581% belongs almost entirely to the unlabelled bucket.**
LONG by strategy: `(blank)` n=327 mean +1.169% pB=0.0000 median +1.700%, then
every named strategy negative - luxalgo_confluence n=176 -0.365%,
claude_ml_moderate_mut n=69 -0.865%, tsmom_28d n=29 -1.366%,
claude_ml_conservative_mut n=18 -0.939%; only high_trust_momentum n=21 is
positive (+0.377%, pB=0.35). So the one crypto result worth money is produced by
picks that carry no strategy name - a labelling gap, not a deployable edge.

**MEMECOIN's p=.0000 is a barrier-fill artifact.** 28 independent trades, 86%
win rate, mean +1.196% at a 60bp cost basis. Exit mix: **TP_HIT 23, SL_HIT 4,
TRAILING_STOP 3**. Stored pnl tracks the recomputed price return almost exactly
(ratio median 1.000, range 0.975-1.004), so the arithmetic is real - but an 86%
win rate in a fat-tailed class is the signature of recording the barrier price
as the fill with no slippage, no partials and no failed fills. Tight sd (2.288)
with median +1.35% says the same thing: small targets, always reached.
Before trusting any small-cap/meme bucket, check the exit mix - a TP_HIT share
above ~70% is a resolver signature, not a strategy.

## Baseline snapshot (2026-11-28, 6-month window)

    FUTURES     n=66    B=+1.736  p=.0000  EDGE (unattributable, no strategy n>=30)
    EQUITY      n=78    B=+0.933  p=.0580  no-edge
    CRYPTO     n=1690   B=+0.230  p=.0876  no-edge class; LONG-only EDGE at 1x cost
    FOREX       n=684   B=+0.039  p=.1056  CONTESTED (dies at 2x, first half negative)
    BOND        n=31    B=-0.462  p=1.0000  KILL
    COMMODITY   n=162   B=-1.048  p=.9848  KILL (SHORT side drives it)
    ETF         n=60    B=-1.697  p=1.0000  KILL
    UNKNOWN     n=24    B=+1.066  p=.0008  too-thin
