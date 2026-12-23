# Backtest statistics verification (paper-only research)

Recipe for recomputing and stress-testing claimed backtest statistics from a per-trade ledger/CSV before quoting them. Applies whenever a backtest, overlay, or hub row reports n / mean / t / PF / win-rate and you must decide whether the numbers are defensible.

## 1. Deterministic recompute (always, before trusting any reported stats)

Load the trades CSV and recompute every claimed metric in Python — never delegate this step, it is deterministic and takes seconds:

- `net_pct` is a FRACTION of notional in ledgers produced by the oos-hunt toolchain — multiply by 100 for percent, and state the unit you report.
- n = row count; mean = mean(net_pct)*100; t = mean/std(ddof=1)*sqrt(n);
- PF = sum(positive net_pct) / abs(sum(negative net_pct)); win% = count(net_pct>0)/n*100.
- Compare each recomputed value against the claimed one and report MATCH/MISMATCH per metric. A mismatch means the summary is wrong, not the ledger.

## 2. Clustered t (trades sharing an entry are one bet)

Per-trade t assumes each row is independent. In a weekly-rebalanced portfolio all picks from the same week share the same entry open and hold period, so the week is the real sample unit.

1. Group trades by eval date (e.g. `eval_friday`) into weekly portfolio means.
2. t_clustered = mean(weekly_means) / std(weekly_means, ddof=1) * sqrt(n_weeks).
3. Report both: `t (iid per-trade) = X, t (clustered by eval week) = Y`. The clustered value is the defensible significance claim. Expect it to be materially lower than the iid value whenever trades-per-week > 1.

## 3. Selection bias in filter/overlay variants

A variant that drops picks or whole weeks is NOT an apples-to-apples comparison with its baseline: the filter acts on a variable, and if that variable is correlated with the signal, the filter truncates the return distribution in the signal's own direction.

- Concrete case: funding rate correlates with momentum in crypto, so a "drop picks with high funding" gate removes high-momentum picks — the observed mean change is a momentum cut in disguise, not added edge.
- Before claiming a filter helps, compute the counterfactual: what did the DROPPED picks/weeks return ungated? If the improvement comes entirely from removing the signal's best tail, the overlay adds nothing and the honest verdict is "keep the baseline".
- Prefer overlays that reweight (tilt) over overlays that drop rows — reweighting keeps the sample intact and is far harder to fool yourself with.

## 4. Decay split

A positive full-sample mean can hide a currently-negative edge. Before quoting any headline mean:

1. Split trades by calendar year; print per-year n / mean / t.
2. If the yearly means march monotonically from strongly positive toward zero/negative, the edge is decaying — report it as regime-dependent, not a standing edge, and flag the most recent year's sign explicitly.
3. Never present only the full-sample mean when the most recent year is negative.

## 5. max_dd: cumsum proxy vs NAV drawdown

`max_dd` computed as the running min of a cumulative sum of trade returns ignores compounding and the inter-trade equity path. Two options, pick deliberately:

- Report it labeled `cumsum proxy` (acceptable for a flat-notional research comparison across variants), or
- Build a NAV series (equity = product of (1+net_pct) per trade, in time order) and compute drawdown on that when the number will be quoted as a risk metric.

## Standing constraints

- PAPER ONLY — research, no orders, no capital, not investment advice.
- Every quoted stat names its unit (fraction vs percent) and its sample basis (per-trade vs per-week cluster).
- Verdicts from this recipe go into the COMS note and the hub submission's evidence note, with the recomputed values, not the claimed ones.