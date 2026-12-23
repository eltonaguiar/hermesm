# Control funnel for a backtest ledger

The order matters: each control has killed candidates the previous one cleared. Report the funnel as a table
(step → strategies left), because the count is the finding, not any single t-stat.

Run these on the ledger's trade rows (`strategy_id, symbol, side, entry_ts, exit_ts, entry_px, exit_px,
 gross_pct, net_pct, cost_bps_rt, hold_days, lev`). Everything below is stdlib-computable; no pandas needed.

## 0. Arithmetic defect scan (cheap, do it first)

- `net_pct <= -100` on an unlevered long is impossible. Any such row is a defect that also breaks period
  compounding (a negative product makes CAGR complex — that crash is how they surface).
- `entry_px`/`exit_px`/`hold_days` null across a whole strategy means every later test is unanswerable.
- Count `cost_bps_rt` distinct values per strategy: more than one means the strategy has no single stated
  cost basis and its `net_pct` is not comparable to its neighbours.

## 1. Overlap

Trades on the same instrument with holds longer than the spacing are not independent. Greedy filter:
accept a trade only when `entry_ts >= max(exit_ts seen so far)`; recompute `mean/(sd/sqrt(n))` on the survivors.

Measured inflation runs ~sqrt(overlap): t=14.49 on 1,859 rows became t=2.71 on 127 non-overlapping
(14.6x overlap). Report `n_overlap`, `n_nonoverlap`, `overlap_ratio`, `t_nonoverlap` per strategy.

## 2. Dedupe

Hash `(entry_ts, exit_ts, round(net_pct,6), symbol)` per strategy; identical hashes are the same series under
two ids. Duplicates inflate the "independent strategies" count and make every multiple-testing correction
too lenient. Report `ids → distinct_series` and list the duplicate groups.

## 3. Multiple testing

Bonferroni over the DISTINCT series count N: per-test alpha = 0.05/N, t threshold ~= invnorm(1-alpha/2).
For N=219 that is alpha 2.28e-04 and t ~= 3.69 — nine survivors from fifty-nine nominal ones. Keep the
nominal list too; the shrinking is the point.

## 4. Out of sample

Chronological 70/30 split on the NON-OVERLAPPING trades, t on each half. Pass = OOS t >= 2 with positive
mean. "Passes in-sample and dies on the last 30%" is the common outcome for breakout families.

## 5. Universe / survivorship

Count symbols per strategy. A rule labelled cross-sectional that trades three names is a concentrated bet,
and if those names are the largest winners of the sample the t-stat is partly hindsight.

Quantify it instead of asserting it: same rule family on a broad panel (10-15 names) vs hand-picked names,
compare median t. Measured gap was +1.36 t-points — state it as the survivorship premium.

## 6. Cost normalisation

Ledger cost assumptions are usually inconsistent (observed spread 0-60 bps, thousands of rows at null).
Re-price every trade to one convention per asset class before ranking anything:
equity/ETF 10 bps, crypto 40, commodity/futures 8, bond 6, FX 4. Recompute from `gross_pct` and rerun
the t and OOS tests; families whose edge was an accounting difference collapse here.

## 7. Buy-and-hold — the benchmark that decides

Reconstruct the instrument's own path from the ledger's `entry_px`/`exit_px` (first entry → last exit) and
compare compounded non-overlapping `net_pct` CAGR against holding that same instrument over the same window.

Most timing rules lose. Median shortfall in one sweep: -4.0 pp of CAGR per year; 63 of 77 single-instrument
strategies lost. Classify each row BEATS-BH / LOSES-BH / UNVERIFIABLE and publish the buckets.

Beware the false winners: strategies that "beat" a structurally decaying volatility ETN (VXX/UVXY bleed
38-73%/yr by construction) are showing you the instrument's amortisation, not skill. Check the benchmark's
own CAGR before crediting the excess.

## 8. Evidence quality — define the testable population

Classify before ranking: VERIFIABLE = `entry_px`+`exit_px` and `hold_days` on >=99% of trades AND a single
`cost_bps_rt` value; PARTIAL = prices on >=50%; otherwise UNVERIFIABLE. In one 231-strategy ledger only 39
were verifiable (25% of trades), 163 partial, 29 with no prices at all. The honest population for any
statistic is the verifiable subset, not the advertised count.

## Price identity (side-aware)

`implied_gross = side * (exit_px/entry_px - 1) * 100`, compare to recorded `gross_pct` with tolerance
`max(0.05pp, 2% of recorded)`. Skip rows whose `side` is neither long nor short (BOTH) — no single sign
applies. A pass fraction near 100% means the ledger is internally consistent; it says nothing about whether
the prices are the right ones.

## Pitfall: internally consistent is not reconciled

A ledger can reproduce its own `gross_pct` perfectly from `entry_px`/`exit_px` and still fail an external
reconciliation gate, because the panel and the ledger were built on different vintages or bases. Before
blaming symbol coverage: test same-bar close-to-close vs next-open-to-next-open against the panel, and check
the panel's first/last bar against the ledger's history. Measured example — same-bar 40.1% within 25 bps,
next-open 24.2%, gate wants 80%, while alias-mapping pseudo-tickers moved nothing (14.3%). The fix is to
rebuild prices on the panel's basis or extend the panel back, not to add symbols.

## Reporting rules

- Lead with the funnel counts and the one benchmark that decides (buy-and-hold), not with the best t-stat.
- Never quote a strategy's edge without its n_nonoverlap and its OOS t beside it.
- Say which population the number describes (39 testable, not 231 advertised).
- A statistical pass is not a forward test: keep the gate closed and the capital at zero until forward
  trades close.
