# The ten-step proof standard, failure→pivot map, and metric thresholds

The gate every candidate must clear. One failure = DEAD or NEAR-MISS per the classification below; never "passes with caveats".

## The ten steps

| # | Step | Requirement | Fail means |
|---|---|---|---|
| 1 | Temporal discipline | Train/test split strictly chronological; every feature computed from past data only; locked holdout never touched during selection | DEAD — a leak invalidates every number |
| 2 | Walk-forward | Rolling train/test windows (≥4y train / 1y test); report walk-forward efficiency and parameter stability across windows | DEAD — the edge was curve-fit |
| 3 | Multiple testing | State total configurations tried **project-wide**; report deflated Sharpe and/or White's Reality Check p; Bonferroni/Holm as needed | DEAD — an uncorrected Sharpe from a large search is noise |
| 4 | Monte Carlo | Block bootstrap of trade sequences preserving autocorrelation; report % of paths positive after costs and 5th-percentile worst case | NEAR-MISS if all else passes; <50% positive paths = not tradeable |
| 5 | Full friction | Spread (maker/taker), commission, slippage, funding/borrow, tax; state breakeven cost level and margin of safety | NEAR-MISS if all else passes; margin < 2× breakeven = untradeable |
| 6 | Significance | Bootstrap CI for mean excess return excludes zero; t-stat and p-value on daily/weekly excess | NEAR-MISS if all else passes; CI ∋ 0 = no measurable edge |
| 7 | Regime robustness | Split bull/bear/sideways and high/low vol; positive expectancy in the majority of regimes, not on average | NEAR-MISS if all else passes — a conditional edge must be pre-registered as such |
| 8 | Shuffle control | Same pipeline on permuted prices must NOT reproduce performance | DEAD — pipeline leak; fix the bug and re-test (this is the best failure) |
| 9 | Pre-registered forward test | Paper-trading protocol fixed in advance: duration, rules, tracking URL, demotion thresholds | NEAR-MISS if all else passes — nothing is deployable without it |
| 10 | Reproducibility | Fixed seeds, versioned data, documented formulas, runnable code; a second researcher reproduces the same numbers | DEAD — an unreproducible result does not exist |

## Classification

- **ACTIONABLE** = all ten.
- **NEAR-MISS** = passes 1, 2, 5, 8, 10 and fails only 4 or 6 because of sample size or cost margin. Re-test by extending history or lengthening the paper test. Never deploy, never parameter-hunt.
- **DEAD** = anything else. Archive; do not re-run with new parameters.

## Failure → pivot map

| Failed at | Interpretation | Legitimate pivot | Reject if |
|---|---|---|---|
| Significance (CI ∋ 0) | Signal indistinguishable from noise | Different signal family (carry, volatility, cross-sectional) — not a parameter tweak | Same family already tested >3× |
| Friction (dies post-cost) | Edge real but too small to harvest | Lower turnover, basket instead of single names, maker orders, futures instead of ETF | Cost margin still <2× after 3 cost-model refinements |
| Walk-forward drift | Overfitting / regime dependence | Cut parameters ≥50%, simplify, re-enter as fresh hypothesis | Same family fails WFO twice |
| Shuffle control | Pipeline leak / bug | Fix code, re-test — cheapest possible failure | Leak unfixed after two sprint cycles |
| Monte Carlo wide | Too few trades to conclude | Extend history or lower frequency so N grows | Still <60 trades after extension |
| Regime-only wins | Conditional edge | Pre-register the regime trigger, stand aside otherwise | No deterministic, auditable regime trigger |

## Metric thresholds by stakeholder

A strategy can look excellent on one lens and be uninvestable on another. All relevant lenses must pass.

| Lens | Thresholds that matter |
|---|---|
| Institutional allocator | Net Sharpe ≥1.0 over ≥5y and ≥0.7 in worst rolling 3y; max DD ≤15%, recovery ≤12m; capacity stated at target AUM; alpha ≥60% of return (not a repackaged factor) |
| Mutual-fund manager | Consistent net excess vs category benchmark; DD ≤20–25% equity / ≤10% balanced; low turnover, daily liquidity, no leverage, style not drifting |
| Prop desk trader | Expected value per trade over Sharpe: payoff ratio ≥1.5 with hit ≥40%, or hit ≥55% with payoff ≥1.0; slippage model validated against real fills; kill switch tested |
| Risk manager | Tail metrics dominate: VaR95/99, Expected Shortfall, max DD, probability of ruin; worst rolling 12m; stress 2008 / Mar-2020 / 2022 rate shock; correlation to book <0.5 |
| Quant / statistician | Deflated Sharpe after project-wide trial count; WC p<0.05; WFO efficiency ≥0.5; bootstrap CI excludes zero; shuffle control clean |

## Per-trade statistics every candidate must report

Win rate · profit factor · expectancy per trade · avg win/avg loss · payoff ratio · longest losing streak · avg holding period · trades per year · **effective N** after removing overlapping/correlated trades.

## Style reality check

| Style | Hold | Retail round-trip cost | Implication |
|---|---|---|---|
| Scalping | seconds–minutes | 0.05–0.20% | Needs tick data, L2 book, latency budget — do not claim it from OHLCV |
| Day trading | intraday | 0.04–0.20% | Needs validated fill model; daily-bar "intraday" tests are inconclusive |
| Swing | 3d–3w | 0.02–0.10% | Where retail-scale near-misses actually live |
| Position | 1–6m | 0.02–0.05% | Rebalance cost amortised; multiple-testing risk stays high |
| Long-term | 1–10y+ | 0.01–0.05% | Highest probability of positive real return — beta, not alpha |
