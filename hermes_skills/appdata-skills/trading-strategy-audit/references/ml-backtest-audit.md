# Auditing an ML direction / volatility backtest

Rules for judging a walk-forward ML study honestly, distilled from a direction + volatility
experiment where the headline "win rate" looked respectable and was a coin flip.

## 1. Report the base rate beside the hit rate

- A win rate is meaningless without the base rate of up-moves in the **same OOS window**. Report
  hit vs base and the edge in percentage points: 51.4% hit against 51.0% base is +0.4pp — noise.
- Weight across assets by `n_oos`, not as a simple mean of per-asset percentages; one large series
  otherwise hides the small ones.
- "Beats a coin flip" is not the test. "Beats always-long / buy-and-hold after cost" is.

## 2. Confidence buckets must be two-sided and compare mean_p to realized

- If the prediction is `pred = (p >= 0.5)`, every bucket with `p >= 0.5` is all-long, so the bucket's
  "hit" equals its base rate **by construction**. It measures nothing. Include `p < 0.5` buckets too.
- Report per bucket: `n`, `mean_p`, `realized` up-rate, and `gap = |mean_p - realized|`.
- Anti-calibration is a finding: a top bucket at `mean_p 0.66` with `realized 0.49` means the model's
  *most confident* calls are worse than base. A printed "certainty %" is `max(p, 1-p)`, not a
  calibrated probability — do not repeat it back as one.

## 3. Volatility R² is estimator-dependent; label in-sample vs OOS

- Close-to-close RV and Garman-Klass (range-based) RV give very different R² on the same asset
  (e.g. equities ≈0.02–0.10 vs ≈0.20–0.45). State which target the R² is on, and prefer the one the
  strategy can actually hedge or size against.
- A HAR/OLS "OOS R²" must refit walk-forward. Fitting beta on all data and computing R² on the same
  data is in-sample; label it IS, never OOS.

## 4. Cost sensitivity decides tradeability

- Evaluate at least two costs: 1bp and a realistic 12bp per unit turnover (ETF ≈6.7bp, forex
  ≈7.5bp, crypto 20–52bp). Report net Sharpe at each and the buy-and-hold Sharpe on the same region.
- A direction edge can be statistically real (permutation p≈0, 3/3 sub-periods positive) and still be
  cost-dead at 12bp from turnover. "Real signal, too small to collect" is a legitimate verdict.

## 5. Multiplicity: a pass is a cell, not a discovery

- Count every configuration (asset × model × cost) and use Bonferroni `alpha = 0.05/N`.
- One pass among N gets a breadth test before it is called an edge: run the same model across the
  asset family and cost levels. A pass that disappears when the family widens was a lucky cell.

## 6. "Predictable" volatility is a risk signal, not a return edge

- Predicted vol sizes positions and sets stops; it does not say which way price goes. Prove the
  monetisation separately — a vol-target overlay must be measured, and it can *lower* Sharpe when the
  high-vol regimes carry the drift (position cuts remove the return that paid).

## 7. State the model and prove no lookahead

- A blend (LR + HGB) and a single LR differ materially in hit and calibration; name the model in every
  table rather than saying "the model".
- Live call = fit on all data, predict the next bar. Check features at `t` use only data `<= t` and the
  target is the forward return `t+1..t+h`; walk-forward train slices must drop the last `h` rows
  (embargo) so labels cannot overlap.

## Answer shape for the user

When asked "what is the true win-rate", lead with **one number and its base rate** ("about 51%, and
51% of days go up anyway"), then a plain-language analogy, then the cost/calibration caveats. Put the
method detail below; do not open with the table.
