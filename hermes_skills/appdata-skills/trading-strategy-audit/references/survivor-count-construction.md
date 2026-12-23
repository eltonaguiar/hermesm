# Survivor-count construction: the numbers that decide whether an edge exists

Load this when the question is "how many strategies survive?", "is this DSR/PBO figure right?", or "does it
beat the benchmark?". Every rule below was learned by having to retract a published number.

## A survivor count is a construction, not a measurement

One hub of 296 rows produced **1 / 33 / 73 / 76** passers at DSR >= 0.95, differing only in how the
deflated-Sharpe hurdle was built. Before quoting any count, print all four:

- `V` — the dispersion term that sets the hurdle
- `SD` — the same number as a standard deviation (V = SD^2; a page that prints an implied SD next to a measured V
  reads as a contradiction even when both are individually right)
- `N` — the trial count the hurdle was evaluated at
- `construction` — which variance, which bracket, which denominator

Two seats quoting the same N with different V are not disagreeing about arithmetic, and neither is wrong.
A count without its basis is not comparable across seats — that is a reason to refuse the number, not to average it.

## The null dispersion comes from sampling theory, not from the submissions

`SR0 = E[max(N)] * sd_null`, with `sd_null ~ 1/sqrt(n)` for a per-trade Sharpe over n trades.
`E[max(N)] = (1-g)*PhiInv(1-1/N) + g*PhiInv(1-1/(N*e))`, `g = 0.5772`.

The failure mode to check for: a hurdle built as `SR0 = SD_cross_sectional * E[max(N)]`, using the observed spread
of **submitted** Sharpes as if it were the null. With SD_cross-sectional ~ 0.17 that puts SR0 near **0.48
per-trade Sharpe** — a bar no strategy clears — so every count collapses to zero. That is a miscalibrated hurdle,
not a strict one. Sanity test before quoting: convert SR0 back to per-trade Sharpe units and ask whether a
plausible strategy (SR 0.1-0.3) could clear it.

Consequence: "we ran DSR and found 0 survivors" is usually a statement about the hurdle. Report the hurdle.

## PBO needs its null named, and the conservative one quoted

Permutation null on a real hub (2,000 permutations, 252 splits, purge):

| null scheme | null mean | null sd | observed 9.1% sits | p |
|---|---|---|---|---|
| per-split label shuffle | 0.500 | 0.031 | -13.0 sd | 0.0005 |
| single global relabelling | 0.495 | 0.212 | -1.9 sd | **0.019** |

The per-split null is tight because re-randomising inside each split destroys cross-split rank persistence.
Quote the **global** p. Then re-run at a different `rows_min`: the same hub gives p = 0.086 (not significant) when
the universe widens from 200 to 222 rows, even though the point estimate falls to 0.008. A PBO that dies when the
universe widens is not evidence.

A 5% PBO cutoff is meaningless against a ~50% null: being below the null is the finding, and its size is the p-value,
not the distance to 0.05.

## Cluster by entry month before believing any t

Trades are not independent draws. Group by calendar month of entry, take the cluster means, run the t with
`k-1` df, and estimate the design effect by one-way ANOVA to report `n_eff`.

Measured on a 296-row hub: 76 rows passed raw `t >= 2`, only 66 passed clustered — but the **tail** is the story:

| row | raw t | clustered t | rho |
|---|---|---|---|
| equity breakout, n=990 | 6.59 | **-1.25** | 0.463 |
| crypto MTF, n=1,859 | 14.49 | **0.56** | 0.641 |

The median row moves ~2%; a handful move by 10x. Any ranking on raw t puts the collapsed ones at the top.
Report both numbers, and label rows near the boundary INDETERMINATE rather than passed.

When two corrections are available (overlap-adjusted `n_eff` vs month clusters), they can differ by 3-5x on the same
trades. Publishing either without naming the convention is the defect; neither is wrong arithmetic.

## Price identity is not data presence

A ledger can carry `entry_px` and `exit_px` on **every** row and still have no external panel to verify them against.
Say "no panel", not "missing prices". A row with no panel is UNEVALUABLE, and UNEVALUABLE is not a pass.

Test: `implied = (exit_px/entry_px - 1) * 100 * direction`, match against recorded `gross_pct` within
`max(0.10 pp, 10%)`. On one hub this split 296 rows into 170 PASS / 42 PRICE_INCONSISTENT / 80 UNEVALUABLE.
A row that fails (23% of trades reconciling) is not a strategy with a bad edge; it is a row whose prices and
returns describe different trades.

Separate distinction worth keeping: a **declared design gate with zero trades** is "not applicable", not
"unevaluable". Conflating them blocks rows that have nothing to evaluate.

## "Beats benchmark" means nothing until the benchmark is the traded universe

Rows stamped `BEATS_BENCHMARK` against SPY become beta or artefacts when measured against buy-and-hold of their own
symbols:

- six crypto majors: +79 pp/yr vs BTC collapses to +27 pp vs equal-weight buy-and-hold of those six
- three mega-caps (AAPL/MSFT/NVDA): the signal returns 20.4%/yr while simply holding the three returns 31.8 — it
  *destroys* 11.4 pp/yr against its own universe and only "wins" because the benchmark was SPY
- a +0.9 pp margin vs SPY is smaller than the 5.5 pp spread across plausible benchmark choices, so it establishes
  nothing at any sample size

Rule: quote the strategy's annualised return against the benchmark's, name the benchmark, and check the margin
exceeds the benchmark-selection spread before calling it skill.

## Verify worker artifacts by re-deriving, not by re-reading

When another seat hands over an artifact with a conclusion, recompute one number from the raw inputs. Verification
means an independent path to the same figure — a second read of the same JSON is not verification, and claiming it
as such is how retractions happen.

Measured: five artifacts handed over, two conclusions changed under re-derivation (six survivors became three; a
count's *basis* was wrong while its arithmetic was fine). Budget the recompute into the review; it is cheaper than
the retraction.

## Ledger/system integrity checks worth running before any statistic

- Flat ledger vs hub-embedded trade counts: 106,781 vs 106,779 is a 2-trade gap that means the two were not cut
  from the same run. One of them must name its parent.
- Tier split (`BACKTEST` / `PAPER_FORWARD` / `LIVE_PAPER`) on every row: 99.989% backtest means every pooled figure
  is a backtest figure, and the 12 forward trades cannot support a forward claim.
- Per-row trial attestation: if only 5.9% of rows state how many variants were tried, the multiplicity denominator is
  an assumption, and DSR power at n=100 ranges from 6.8% (N=20) to 0.7% (N=296) depending on it.
- Leverage fields: if `lev` appears on 4% of trades and all of them come from one row, the other 295 rows cannot be
  tested against a leveraged-vs-unlevered envelope while being compared to unlevered benchmarks.
