# ML direction/volatility predictor — audit red flags

Use when auditing an ML model that claims to predict price direction (daily/hourly) and when deciding
whether it is ready for a live/forward test. This checklist separates "coin flip wearing a percentage"
from a real, cost-surviving edge.

## 1. Lookahead audit (before trusting any number)

- Features at bar t use only data ≤ t (rolling/shift only).
- Label = sign(close[t+h]/close[t] − 1).
- Walk-forward: train slice = data[:i−h] (purge/embargo h so overlapping labels can't leak), test =
  data[i:i+step]; scaler/model fit on the TRAIN slice only.
- Pooled OOS metrics across folds (hit, base rate, AUC, Wilson CI, Brier).
- A live fit on all data predicting the NEXT bar is fine; a metric computed on training rows is not.

## 2. The calibration-bucket trap (most common false "certainty")

If buckets are built from `pred = (p >= 0.5)`, every bucket above 0.5 is all-long, so
`hit == base_rate` **by construction** — the table measures nothing, and the p<0.5 half is omitted.

- Correct calibration: per bucket, compare mean predicted p to realized frequency, and include p<0.5.
- "certainty 51–54%" is the raw p, not calibrated confidence. AUC 0.509–0.524 is a coin flip.

## 3. Mislabeled in-sample R²

A "HAR OOS R²" that fits beta on all data then computes R² on the same data is IN-SAMPLE. Label it IS;
real OOS needs a walk-forward forecast. Negative values often just mean a level-space R² is the wrong
statistic.

## 4. Cost is the gate, and 5bp is not real

- Run every candidate at two costs: a floor (≈5bp) and a realistic round-trip (ETF ≈6.7bp, forex
  ≈7.5bp, equities up to ≈12bp, crypto 20–52bp, commodity ≈20bp).
- A pass at 5bp that falls below ~0.5 Sharpe at 12bp is **cost-dead**, not an edge. Daily long/flat
  turnover is what kills it.
- "Real signal, too small to collect": a statistically real edge (p≈0, 3/3 sub-periods positive) can
  still be untradable. Before calling it dead or live, test a low-turnover harvest (trade only
  high-confidence p, e.g. >0.6 / <0.4, hold several days).

## 5. Multiple testing + breadth

- One pass in N configs is a candidate, not a result. Apply Bonferroni (α = 0.05/N), then repeat the
  exact config across 6–8 related instruments; an edge that repeats across peers is breadth, one that
  doesn't is a lucky cell. Watch symbol-set changes: comparing an 11-symbol rho to an 8-symbol
  prediction silently changes the verdict.

## 6. Predictability ≠ profitability (volatility)

- OOS R² > 0 on realized variance shows the signal is forecastable, not that a vol-target overlay
  improves Sharpe. Measure the overlay's Sharpe vs buy-and-hold; in trending samples vol-targeting
  often LOWERS Sharpe because it cuts size in the high-vol regimes that paid.

## 7. Reporting

- State the metric denominator and the cost point used.
- Distinguish "passes backtest" from "ready to trade": a directional predictor with AUC 0.51–0.52 and
  hit ≈ base is not ready; a risk/vol model can be paper-shadowed (sizing/stops), not traded for direction.
- 1-hour horizon: gross edge/trade is small (~7.5bp) vs 6.7bp ETF / 20–52bp crypto — thin to negative.
