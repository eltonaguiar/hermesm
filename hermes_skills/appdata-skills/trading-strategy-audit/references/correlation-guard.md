# R10 cross-asset correlation guard

Rule: every candidate sleeve reports factor betas (SPY, HYG, TLT, GLD, named carry proxy);
pairwise return correlation above 0.6 merges sleeves; correlated trials count once.

## Minimal deterministic implementation

Use a stdlib-only script (`tools/correlation_guard.py`) so CI can run it without numpy/pandas:

- Input JSON: `required_factors` plus `sleeves{name: {periods[{entry, exit, ret, factors{...}}]}}`, with factor returns measured over the **same entry→exit window** as each sleeve period.
- Per sleeve: align periods with all required factors, require `n_aligned >= min_n` (e.g. 24), then OLS `ret = alpha + betas·factors` via normal equations + Gaussian elimination; report `alpha_bp`, betas, R², n.
- Pairwise correlation: average sleeve period returns by exit month (`YYYY-MM`), intersect months across the two sleeves, compute Pearson r; merge when `|r| > threshold` (0.6) and overlap `>= min_n`. Report near-threshold pairs explicitly rather than rounding them into a merge.
- Union-find over merged pairs (chains merge transitively); `independent_trial_count` = number of clusters; `trials_reported` = number of input sleeves.
- `--strict` exits 2 if any sleeve has insufficient aligned periods or a missing factor, or any pair has undefined correlation — an uncertified sleeve must never silently pass. Output JSON always includes `flags` explaining failures.

## Ingestion pitfalls (learned from strategy-hub ledgers)

- **Units differ between ledgers.** Detect with price fields: for each row compute price-based gross return and divide by `net_pct`; a median ratio near 0.01 means `net_pct` is in percent units (multiply by 0.01), near 1.0 means it is already fractional. Store `unit_factor` and the ratio in the input snapshot rather than trusting a global convention.
- **Ledgers with blank entry/exit dates cannot join a correlation matrix.** `FX_CARRY_LONG_HIGH_YIELD`-style rows had blank dates and no way to align to factor windows — mark them `INSUFFICIENT_DATA`, do not fabricate dates from row order.
- **Compute factor returns over the sleeve's own rebalance window** (adjusted-close return from entry date to exit date; nearest trading day on/after each date), not over calendar months. Using month-end closes shifts the factor alignment and attenuates betas.
- **Name the carry proxy.** Long AUD/JPY daily close is a transparent carry factor proxy; state it and the fetch date in the snapshot. A carry ledger being tested as a candidate cannot also serve as its own exogenous factor.
- **Factor attribution is not an edge verdict.** Results can show positive mean returns with negative alpha vs the 5-factor model and R² ~0.6–0.7; report that separately and do not promote based on the guard.

## Verified snapshot behavior

On five strategy-hub ETF sleeves, three factor-heavy sleeves formed one merged cluster via pairwise correlations near 0.9 and 0.63, leaving two standalone sleeves (5 reported → 3 independent). All five carried SPY betas roughly 0.54–0.78 and R² 0.61–0.74, with negative alpha vs the factor model. The guard's value is making the trial denominator honest before a forward slot is registered; it replaces counting every sleeve as an independent trial.
