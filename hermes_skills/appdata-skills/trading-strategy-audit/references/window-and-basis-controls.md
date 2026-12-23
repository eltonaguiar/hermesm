# Window, basis and benchmark controls

Controls that decide whether a measured edge is real. Apply them in this order; each one only matters if the previous
survived, and each has killed results that looked significant.

## 1. Overlapping windows inflate t-statistics

Trades that overlap in time are not independent observations. Recompute every statistic on **non-overlapping** trades
(greedy: accept a trade only when `entry_ts >= max(exit_ts seen so far)`) and report the overlap ratio beside the naive
number. Measured example: a t of 14.5 (n=1,859) became 2.7 (n=127, overlap 14.6x) on a 21-day-hold rule over one
instrument. A t-stat without a non-overlap recompute is not evidence.

## 2. Duplicate strategy ids

Fingerprint each strategy's return series (hash the `(entry_ts, exit_ts, symbol, round(net_pct,6))` tuples) and count
distinct series, not ids. Sibling ids that are byte-identical are one strategy, and every multiple-testing correction
built on the id count is too lenient.

## 3. Price identity before significance

For every trade with prices, check `side * (exit_px/entry_px - 1) * 100` against the recorded `gross_pct` within
`max(0.05pp, 2% of recorded)`. Report the pass fraction. A strategy that reconciles on 6.6% of its rows is void no
matter how small its p-value; one that reconciles on 100% still needs the tests below.

## 4. Declare the price basis in-band

The common failure: the ledger is built on **unadjusted** closes while the reconciliation gate compares against an
**adjusted** panel, so the gate reports a low match rate that is really a basis mismatch. Diagnose by comparing ledger
entry prices against both panels on the same date — the basis whose median discrepancy is ~0.1% is the one actually
used (adjusted typically shows several percent). Then:

- state the basis in the data file or a sidecar declaration (`price_basis`, with the evidence for how it was determined);
- charge one cost convention per asset class and record it, because cost fields inside one ledger commonly range from 0
to 60 bps, making `net_pct` incomparable between strategies;
- remeasure the headline on the corrected basis and report how much each named strategy moved (a total-return recompute
  can erase a positive mean entirely).

## 5. Buy-and-hold is the benchmark that matters

For every long-only single-instrument rule, compute the CAGR of simply holding that instrument over the same
first-entry..last-exit window and report the excess in pp/year. In a 77-strategy sweep, 63 lost to buy-and-hold with a
median shortfall of -4.0 pp/year. Be careful with the "winners": a strategy that merely loses less than a structurally
decaying volatility ETN (VXX/UVXY bleed 38-73%/year by construction) has not found alpha, and one that is *long* the
decaying instrument can look superior purely by losing less.

## 6. Universe selection is an edge you did not earn

Inspect the symbol set. A "cross-sectional" rule trading three names is a directional bet on those names. Compare the
same rule family on a broad panel versus the narrow hand-picked one: the gap in median t is the survivorship premium
(measured: 2.68 broad vs 4.04 narrow, i.e. +1.36 t-points of hindsight). Re-run on a point-in-time universe or label
the result unverifiable.

## 7. A single split is a sample of one

A 70/30 chronological split can land entirely inside the one regime where the rule fails - or the one where it shines.
Before publishing a verdict, re-run on non-overlapping multi-year windows and report per-window CAGR and Sharpe against
the same benchmark. Expect the honest shape: the rule wins most windows, loses one badly, and the loss is the price of
the protection it offers in the others.

## 8. Report drawdown, not just return

Once a rule is only equal to the benchmark on CAGR, the remaining question is what it does in a crisis. Report max
drawdown, longest underwater period, and the return in each identifiable stress window (crash, vol spike, rate shock)
against the benchmark. "Drawdown defence at market return" is a different, defensible claim from "has an edge" - and it
is the one that survived every control above.

## 9. Cost realism at survivable size

Before calling a carry trade a business, size it so the worst observed trade costs at most a fixed fraction of the book
(e.g. 2%) and compute the resulting annual contribution. A +1.0%/trade mean with an -82% worst trade becomes ~0.5% of
book per year - a carry trade, not an edge. Report breakeven slippage too (mean net x 100 bps): it tells you whether
cost, or something else, is the binding constraint.
