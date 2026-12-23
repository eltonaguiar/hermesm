---
title: Cross-Asset Correlation Guard (OVERALL R10)
name: cross-asset-correlation-guard
description: Cross-asset corr guard R10.
---
# Cross-Asset Correlation Guard (OVERALL R10)

Implements the OVERALL Section 4 R10 rule (P1, OPEN):

> Every candidate reports factor betas (SPY, HYG, TLT, GLD, carry); pairwise |corr| > 0.6 merges sleeves into one; correlated trials count once.

## Procedure — running the guard

1. **Prepare input JSON** — `docs/review_2026-12-15/correlation_guard_input.json` must contain:
   - `required_factors`: list of factor names (default `SPY, HYG, TLT, GLD, CARRY`)
   - `sleeves`: dict of `{name: {periods: [{entry, exit, ret, factors: {...}}]}}`
2. **Run the tool** — `python tools/correlation_guard.py --input <json> --out <json> [--threshold 0.6] [--min-n 24] [--strict]`
   - `--threshold` default 0.6: pairwise |Pearson r| > threshold merges sleeves via union-find
   - `--min-n` default 24: minimum aligned periods per sleeve to certify betas
   - `--strict`: exit 2 if any sleeve has status ≠ "OK" or any pair has undefined correlation
3. **Read results** — output JSON contains:
   - `sleeves`: per-sleeve status, n_aligned, alpha (bp), betas for each factor, R², missing_factors
   - `pairs`: each pair's n_months overlap, Pearson r, abs_r_gt_threshold (merged)
   - `clusters`: union-find clusters of merged sleeves
   - `independent_trial_count`: number of clusters (this is the multiplicity denominator)
   - `gate_pass`: true only if every sleeve OK and every pair has defined r
4. **Verify tests pass** — `python -m pytest -q tests/test_correlation_guard.py` runs 4 stdlib-only tests

## Always-on rules (SKILL.md body)

- **OLS with intercept only**: y = alpha + Σ(beta_i * x_i). No bare-slope — always include intercept column of 1s. Tested with exact-coefficient recovery test.
- **|corr| > 0.6 merges**: union-find over all sleeve pairs; if ANY pair exceeds threshold, they merge into one cluster. Multiple hops transitive.
- **Independent trial count = number of clusters**: the `independent_trial_count` field is what goes into the multiplicity denominator for DSR/PBO gates. Do NOT use `trials_reported`.
- **--strict exit 2** when gate_pass is false: this prevents a partially-certified sleeve from silently passing the gate.
- **Minimum n = 24 aligned periods**: fewer than 24 and the sleeve is `INSUFFICIENT_DATA`; betas are not emitted.
- **Missing factor flagging**: if any required factor is missing for a period, the sleeve gets `missing_factors` listed and `status = INSUFFICIENT_DATA`; betas omitted.
- **Pairwise overlap minimum n = 24 months**: if a pair has < 24 overlapping exit months, its correlation is NOT certified and a flag is emitted; the pair does NOT merge.

## Pitfalls (generalizable rules + why)

- **Pitfall: OLS without intercept produces biased alpha** — The normal equations `X'X` lack the all-ones column, so the first coefficient absorbs the mean of y. Always prepend 1.0 to each x_row before calling `_solve_linear`. (If you forget, the recovered alpha will equal the mean residual, not the true intercept.)
- **Pitfall: pairwise corr with < min_n overlap is None, not 0** — The `pearson` helper returns `None` when dx≤0 or dy≤0 or n<2. Do NOT treat `None` as 0.0 or the merge logic will incorrectly merge uncertified sleeves.
- **Pitfall: unit inconsistency between sleeves** — Some ledgers store returns as fractions (e.g., 0.0123) while others store them as percent (e.g., 1.23). Normalize via `gross_over_net_median_ratio` before feeding periods into the guard, or betas and R² will be nonsensical.
- **Pitfall: sentinel n=0 for empty overlap** — If two sleeves have completely disjoint exit-month sets, `pearson` returns None and the pair gets a flag. Do NOT assume they are independent just because corr is undefined; log the gap and consider whether the sleeves trade different universes.

## Reference files (references/)

- `references/ols_recipe.md` — compact OLS normal-equation derivation with intercept, for hand derivation or student notes.
- `references/factor_betas_etf.md` — per-factor expectation table (typical SPY beta 0.5–0.8, negative alpha vs 5-factor model in the snapshot run).
- `references/correlation_threshold_0_6_notes.md` — why 0.6 was chosen, what happens at 0.5 vs 0.7, and the transitive-merge consequence.

## Verification

`python -m pytest -q tests/test_correlation_guard.py` → 4 passed.
`python tools/correlation_guard.py --input docs/review_2026-12-15/correlation_guard_input.json --strict` → exit 0, gate_pass=true.

## History

First committed 2026-12-15 as PR #2354 (squash-merged 7927486e0). Skill created to preserve the procedure and pitfalls for future sessions without re-deriving the guard from scratch.
