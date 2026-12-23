# Edge falsification checklist

A gate sequence for deciding whether an ML/statistical edge is real, and whether it is
tradable. Apply in order; stop at the first failure and report it honestly.

## 1. No-lookahead protocol
- Features at bar t use only data ≤ t; label is the sign/return of t+1..t+h.
- Expanding walk-forward; purge and embargo of h bars around each train/test boundary.
- Fit scalers on the TRAIN slice only.
- Verify with a code read: no `.shift(-k)`, no `.iloc[i+k]`, no full-series `.mean()`/`.std()`
  inside feature construction.

## 2. Multiple testing
- Count every config tested (assets × models × horizons × cost levels) and report `n_configs`.
- Bonferroni α = 0.05 / n_configs; also run a permutation test (≥400 shuffles) on the metric.
- One pass among dozens is a candidate, not a result.

## 3. The strict gate
Pass only if ALL hold: edge (hit − base) > 0, p_perm < α, net Sharpe > 1, bootstrap
P(strategy Sharpe > buy-and-hold Sharpe) > 0.5, and positive in ≥2 of 3 disjoint sub-periods.

## 4. Cost ladder — mandatory, two points
Report a floor AND a realistic ceiling per class. A pass at a floor that fails at a realistic
ceiling is NOT tradable — say "real signal, cost-dead". Typical round-trip ranges:
ETF ~5–7bp, large-cap equity ~1–12bp, forex ~7.5–12bp, futures ~5–20bp, crypto ~20–52bp.
Turnover matters more than edge size: a daily long/flat flip pays the cost every day, so a real
+2–6pp hit-rate edge can still net to zero.

## 5. Breadth test
A single pass must be retested on ≥6 related instruments with the same pipeline. If it repeats,
the edge is real (not a lucky cell); then re-run the cost ladder on the breadth set.

## 6. Volatility / magnitude results
- Always compare R² against the naive persistence baseline (predict RV_{t+1} = RV_t) on the same
  OOS mask. Raw R² on a persistent series is inflated by autocorrelation; report R² AND lift.
- Build RV from DAILY bars (Garman-Klass / Parkinson). Hourly-bar RV omits the overnight gap, so
  equity-vs-24/7-crypto volatility conclusions drawn from hourly data are confounded.

## 7. Predictability ≠ monetisability
Before claiming a signal is usable, test the intended use and report the metric delta:
- Vol forecast → position = target_vol / sqrt(RVhat), capped; compare strategy Sharpe to unscaled.
- If the overlay lowers Sharpe, the predictability is real but not monetisable that way.
- Label each finding "risk/sizing signal" or "trade signal" explicitly.

## 8. Report shape
For every claimed edge: metric, denominator (n), cost used, sub-period consistency, and the
multiple-testing correction. Per class, state direction (tradable?), volatility (predictable?),
and a one-line verdict such as "no cost-surviving edge" or "real signal, cost-dead".
