# Evaluating a direction predictor (the audit that ends the argument)

A reusable pass for any "our ML model predicts price direction" claim. Run every step; report each number
with its baseline.

## 1. No-lookahead audit (do this before reading any metric)

- Features at bar `t` use only data `<= t`: rolling/shift, never `center=True`, never a global scaler fit on
  the full series.
- Target is the forward return over horizon `h` (`close[t+h]/close[t]-1`), sign or magnitude — never a
  same-bar or backward label.
- Walk-forward with purge/embargo: train on `data[:i-h]`, test on `data[i:i+step]`. A plain shuffled CV or a
  random split is a fail, not a variance.
- Scaler and model are fit inside each fold on the train slice only.
- The live prediction fits on all data and scores the next bar only — using the last bar's features, never a
  future bar.

## 2. Metrics, and the baselines they need

| Metric | Baseline to beat | Trap |
|---|---|---|
| Hit rate | the class **base rate** (fraction of up days), not 50% | a 54% hit in a market that rises 54% of days is zero edge |
| AUC | 0.5 | 0.51–0.52 is real-but-tiny; report it as such, not as "predictive" |
| Brier | base-rate Brier | calibration, not ranking |
| Edge (pp) | hit − base | sign matters more than size |

Weighted portfolio win-rate: `sum(n_i*hit_i)/sum(n_i)` vs `sum(n_i*base_i)/sum(n_i)`. Quote both numbers; a
single asset's hit rate hides the base rate.

## 3. Calibration buckets — the check most reports get wrong

If the prediction is `p >= 0.5` and the bucket table prints "hit" per probability bucket, **hit equals the
bucket's base rate by construction** (every row in a `p>=0.5` bucket is a long). That is not calibration; it
is a restatement of the base rate. Measure instead:

- buckets on **both** sides (`0–0.45`, `0.45–0.5`, `0.5–0.55`, `0.55–0.6`, `0.6–1.0`), with `n`;
- `mean_p` vs `realised up-rate` per bucket;
- `gap = |mean_p − realised|`.

A monotone `mean_p` with a flat or inverted `realised` means the confidence is noise. Measured pattern to
look for: top bucket `mean_p 0.64–0.66` → realised `0.49`, i.e. the model's most confident "up" calls are
coin flips. Then "54% certain" is not a 54% win rate and must not be reported as one.

## 4. Cost tiers — the number that decides tradability

Evaluate the long/flat book at **two** costs, not one: a flattering floor and a realistic round trip.
Reference round-trip costs: ETF ~6.7 bp, FOREX ~7.5 bp, equity 1.0 / 4.0 / 12.1 bp (floor / central /
ceiling), commodity ~20 bp, crypto 20–52 bp (a band — state the point used).

An edge that passes at 5 bp and collapses at 12 bp is **real-but-uncollectable**, not a winner. Report the
Sharpe pair next to buy-and-hold at the same cost; a strategy that matches buy-hold at 1 bp is behind at 12 bp.

## 5. Horizon and turnover

Edge per trade rises with horizon (roughly 15m < 1h < 4h < 1D) while cost per trade does not. So a daily model
can be marginal at 5 bp and dead at 12 bp purely from turnover; a 1-hour crypto model is negative after 20–52 bp.
When someone asks "does it predict within 1 hour", answer with edge-per-trade vs cost-per-trade, not with AUC.

## 6. Volatility: predictable ≠ monetisable

- Volatility R² depends on the estimator: range-based (Garman-Klass) RV forecasts far better than
  close-to-close squared returns (e.g. equities ≈0.20–0.45 vs ≈0.02–0.10). State which target the R² is on.
- A "HAR OOS R²" computed by fitting beta on all data and scoring the same data is **in-sample**, not OOS.
  Refit walk-forward (expanding, every ~22 bars) before calling it OOS.
- A vol-target overlay (position = target/√forecast RV, capped) often **lowers** Sharpe on a buy-and-hold book
  because it cuts exposure in the high-vol regimes that carried the drift. Test it; do not assume it helps.

## 7. Verdict shapes (write one, with the numbers)

- **NULL** — hit ≈ base, AUC ≈ 0.51, no cost-surviving Sharpe.
- **REAL BUT COST-DEAD** — significant edge, broad across assets, Sharpe < buy-hold at realistic cost.
- **RISK SIGNAL ONLY** — volatility/conditional-probability result that sizes or stops a position, not a
  direction trade.

## 8. Reporting to this user

When asked "what is the true win-rate", give the weighted hit vs weighted base in one line, then the cost
result, then a plain analogy. Never lead with AUC or "certainty %". A model that is right 51 times out of 100
after costs is a coin flip, and saying so is the deliverable.
