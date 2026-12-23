# Passive / long-term allocation research (index + bonds)

Use when the request is to validate a *long-term, passive* allocation (broad index fund + bond sleeve) rather than to hunt alpha. The ten-step proof standard still applies, but the framing is different: this is beta, not alpha.

## The framing rule

A low-cost broad index + bond portfolio **is** a buy-and-hold strategy; the only active decision is the rebalance rule. So the goal is **not** "beat buy-and-hold" (circular). The correct question is: *which passive allocation gives the most robust risk-adjusted REAL return across markets and periods, after fees?*

- Bonds do **not** earn their place by raising return — they earn it by cutting max drawdown and sequence-of-returns risk. Whether that trade is worth it is a risk-preference decision, not a return-maximisation one.
- Never quote a specific backtest CAGR for a named allocation without a committed data cache and stated execution convention. A plausible-looking "60/40 returned X%" figure with no reproducible source is the failure mode this domain already suffers from.

## The four robustness tests (pre-register, then report even on failure)

| Test | Run over | Pass condition |
|------|----------|----------------|
| A — Cross-market | US, Developed ex-US, EM, home market, global blend — each separately | Positive real return after fees in the majority of regions; result must NOT hinge on one market's exceptional decade (e.g. US 2010–2020) |
| B — Cross-period | Rolling 10y windows + named stresses: Depression, oil shock, dot-com, GFC, COVID crash, rate-shock (2022: stocks AND bonds fell together) | Survives majority of regimes; worst drawdown visibly below the equity-only benchmark. A result that only works in a bond bull market is not robust |
| C — Net-of-fee | ER + spread/rebalance + tax + platform fee | Positive real return after all costs; report breakeven fee; margin < 2x modelled cost = fragile |
| D — vs buy-and-hold | 100% equity B&H, and a static same-allocation B&H | Judged on risk-adjusted terms (Sharpe/Sortino/max DD/recovery), NOT raw return. If it does not improve the worst-case vs 100% equity, bonds are not earning their place |

## Pre-registration template

```
STRATEGY_ID:            index_bond_<alloc>_<rebalance>
HYPOTHESIS:             <X>/<Y> low-cost global equity+bond delivers positive real return
                        after fees with smaller worst drawdown than 100% equity, robustly.
UNIVERSE:               <index funds per region>
TIMEFRAME:              <start..end> + named stress windows
REBALANCE:              annual | threshold +-N%
COST MODEL:             ER + spread + rebalance + tax + platform = <bps/yr>
BENCHMARKS:             100% global equity B&H ; static <X>/<Y> B&H
PASS CRITERIA:          A cross-region ; B cross-period ; C net-of-fee ; D vs benchmark
FAIL means:             report clean negative for that test; do NOT tune to pass
EXECUTION CONVENTION:   rebalance cadence, bar-close, lag applied
DATA CACHE:             <committed csv path>
SEED:                   <int> (in config, not command line)
```

## Metrics to report (all, per region and regime)

CAGR (nominal + **real**), volatility, Sharpe, Sortino, max drawdown, recovery time, worst rolling 12-month return, % of rolling 10y windows positive in real terms, breakeven fee, turnover, tax drag. Passes only if positive risk-adjusted AND worst-case tolerable AND clears fees with margin.

## Pitfalls that manufacture false confidence

- Single-market overfit — a result driven by one country's decade is not global evidence.
- Recency bias — the 1982–2021 bond bull made bonds look like free insurance; 2022 broke that as rates rose.
- Survivorship bias — fund comparisons must use the full opportunity set at period start (SPIVA's denominator); index returns are survivorship-free by construction.
- Currency — unhedged foreign equity adds FX volatility; a home-currency investor sees it in the return.
- Tax — in taxable accounts tax drag can exceed the expense-ratio edge.
- Home bias — over-weighting the domestic market (e.g. a single sector-heavy index) concentrates risk.
- Beta/alpha confusion — calling a passive index return "beating the market" is a category error; the claim is "capturing the market's long-run real return at minimum cost."

## Cited evidence (dated data points, not permanent laws)

- **SPIVA U.S. Scorecard Year-End 2025**, Report 1a: All domestic funds vs S&P Composite 1500 — 91.47% underperformed over 5y, 90.43% over 10y, **95.01% over 20y**; large-cap vs S&P 500 — 92.89% over 20y (net-of-fee returns). Direct evidence that paying for skill rarely beats owning the index cheaply over long horizons.
- **SPIVA Year-End 2024**: 65% of active large-cap U.S. funds underperformed the S&P 500 in 2024 vs a 64% 24-year average; over 15y ending 2024, no category had a majority of active managers outperform.
- **UBS Global Investment Returns Yearbook 2025** (DMS database, 35 markets since 1900): global equity annualized real return ~3.5%, equity risk premium vs bills ~4.3% — a small, hard-won premium over cash that only shows over decades and is volatile.

## Deliverable shape

Write the note as a testable protocol plus cited evidence, with an explicit verification-status table separating VERIFIED (cited) from NOT CLAIMED (needs a fee-net, data-cached backtest). A clean negative on any test is a valid deliverable — do not manufacture a near-pass by lowering the bar.
