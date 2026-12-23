# The edge-falsification ladder

Apply these controls in order to every claimed strategy, and stop the strategy at the first rung it fails. Each rung is cheap and each one has killed candidates that passed the rung above it, so skipping ahead produces confident nonsense.

A strategy is a candidate only when it survives ALL rungs, including the two everybody forgets: universe independence and buy-and-hold.

## Rung 1 — evidence exists at trade level

Locate the row-level trades before believing a summary. A strategy with a headline t-stat and no trade list is unaudited, not proven; a strategy that appears in the summary but has zero rows in the trade ledger cannot be audited at all and must be labelled `UNVERIFIABLE`, not "thin".

Then classify the whole ledger, because most of it is untestable in ways the summary hides:

```
VERIFIABLE   = prices AND hold_days present on >=99% of trades AND exactly one cost_bps_rt value
PARTIAL      = prices on >=50% of trades
UNVERIFIABLE = otherwise
```

Measure the population that can actually be tested (in one real ledger this was 39 of 231 strategies) and report the testable population, never the advertised count.

## Rung 2 — price identity

For each trade, recompute gross from its own prices, side-aware:

```
implied = side_sign * (exit_px / entry_px - 1) * 100        # side_sign = +1 LONG, -1 SHORT
pass    = abs(implied - gross_pct) <= max(0.05, abs(gross_pct) * 0.02)
```

- Annotate a strategy with its **pass fraction**; a family is not uniformly clean just because one member is dirty (one crypto variant reconciled on 6.6% while its siblings reconciled on 100%).
- Absence is failure: null `entry_px`/`exit_px` on every trade means identity cannot be run, so the strategy is `UNVERIFIABLE` regardless of how many other tests it passed.
- Passing identity is necessary and not sufficient. A strategy can reconcile on 100% of rows and still collapse at the next rung.

## Rung 3 — remove overlapping windows

Trades whose holding periods overlap are not independent observations; a 21-day hold sampled daily represents itself ~14x. Recompute with a greedy non-overlap filter before any t-stat is quoted:

```
for trade in sorted(strategy_trades, key=entry_ts):
    if trade.entry_ts >= last_exit_so_far:
        keep(trade); last_exit_so_far = max(last_exit_so_far, trade.exit_ts)
```

Report `n_overlap`, `n_nonoverlapping`, `overlap_ratio`, mean and t on the non-overlapping set. Measured effect: t=14.49 on 1,859 overlapping trades became t=2.71 on 127 independent ones.

Sanity check that catches the same defect from another angle: if the mean return per holding period compounds to an absurd annual rate on a single asset (+127% or +159%/yr), the signal and the fill are probably sharing one bar. Check `signal_ts == entry_ts` frequency and stamp the assumed lag in any registration.

## Rung 4 — deduplicate identical series

Fingerprint each strategy's return path (hash of `entry_ts:exit_ts:net_pct:symbol` in order) and group. Distinct ids frequently carry the *same* series under two names; count distinct series, not ids, or every multiple-testing correction built on the count is too lenient.

## Rung 5 — multiple testing

With N distinct series tested, the per-test bar is `alpha / N`, and for large N that corresponds to |t| ≈ 3.7 rather than 2:

```
from statistics import NormalDist
z = NormalDist().inv_cdf(1 - (0.05 / N) / 2)
```

Report how many candidates survive `t >= z`, and say so explicitly; "t>=2" against 219 simultaneous tests is not a result.

## Rung 6 — chronological out-of-sample

Split each strategy's non-overlapping trades by time (70/30), recompute t and mean on each half, and require the held-out half to keep t>=2 with a positive mean. Classify `OOS-OK` / `WEAK` (1<=t<2) / `DEAD` (t<1). A strategy that only works in the older half is a backtest artifact.

A survivor with a tiny held-out sample (single-digit n) is not `OOS-OK`; it is untestable-in-practice and must be excluded from any registration.

## Rung 7 — universe independence (the rung that kills most "cross-sectional" claims)

Print the symbol distribution per strategy before believing a breadth claim:

```
Counter(trade.symbol for trade in strategy_trades)
```

- A rule named cross-sectional that trades three names is a three-name bet. If those names are the greatest winners of the sample period, the measured edge is inseparable from hindsight universe selection, and no amount of t-statistic repairs it.
- Quantify the premium instead of asserting it: compare the same rule family on honest broad panels (10–15 instruments) against the hand-picked versions and report the gap in t-points (measured: median t 2.68 vs 4.04, a +1.36 premium).
- The honest universe for a forward test is a point-in-time panel or a delisting-inclusive list, and the registration must name the exact symbols.

## Rung 8 — one cost convention

A ledger that charges different strategies different round-trip costs (observed spread: 0 to 60 bps, i.e. 6,000x) cannot be ranked on net returns. Re-price every strategy to one convention per asset class, recomputing from gross:

```
net = gross - cost_bps / 100
```

Pick the convention per class (equity/ETF ~10 bps, crypto ~40, commodity/futures ~8, bond ~6, FX ~4) and state it. Part of one family's apparent edge was exactly this accounting difference.

## Rung 9 — buy and hold of the same instrument

The benchmark that ends most arguments, and the one long-only directional rules are never compared against. Compound the strategy's non-overlapping `net_pct` and compare it with the price change of the same symbol between the first entry and the last exit, using the ledger's own `entry_px`/`exit_px`:

```
strat_cagr = (prod(1 + net_pct/100)) ** (1/years) - 1
bh_cagr    = (last_exit_px / first_entry_px) ** (1/years) - 1
excess     = strat_cagr - bh_cagr
```

Report excess in percentage points per year. A timing rule that beats zero but loses to holding the asset destroys value; that is its verdict, not a footnote.

Guard the compounding: any trade with `net_pct <= -100` on an unlevered position is an arithmetic defect, and a single such row makes the product negative and the CAGR complex. Scan and report those rows (`lev` null with <= -100% is an outright defect; a `lev` field that explains it is still worth flagging) before computing period returns.

## Reporting shape

Lead with the funnel — advertised → distinct series → significant → multiple-testing → OOS → universe → cost → buy-and-hold — as a table with the count surviving at each rung. Then the survivors, each with its open objection. Then the one-line verdict.

Rules for the write-up:

- "No candidate survives" is a valid and publishable result; state it plainly instead of promoting the least-bad row.
- Never let a passing rung imply a passing strategy: say which rungs were not run and why.
- Label every artifact with its gate state (for a blocked gate: `0 proven, no capital`) and keep the claim scale honest — a single-asset timing rule is directional exposure, not breadth, and must be described that way.
- When a later rung overturns an earlier verdict of your own, say so in the artifact (`verdict` field) rather than editing history away.
