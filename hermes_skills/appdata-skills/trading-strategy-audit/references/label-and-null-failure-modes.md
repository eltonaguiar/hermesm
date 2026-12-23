# Label and null failure modes

Use when a backtest reports a positive AUC/Sharpe/R² and you need to decide whether the result is a signal, a nowcast, or a null artifact.

## 1. Audit the target before the metric

A model cannot forecast a label that is already known at prediction time.

- In pandas, `s.shift(+h)` brings the **past** (`s[t-h]`), not the future. `s.shift(-h)` is forward-looking. Print the first and last target rows and align them to the feature timestamp; do not trust the comment above the line.
- Run a one-line predictor against the shipped label. If `rv20.diff() < 0` or an equivalent trivial rule scores AUC 1.000 on the shipped label but ~0.5 on the corrected forward label, the target is a nowcast. Withdraw the result; do not debate the model.
- A “persistence baseline” that scores AUC 0 or below 0.5 is a red flag for inverted polarity or a degenerate label. Repair the baseline before comparing; a model beating an inverted baseline proves nothing.

## 2. Baseline choice changes the verdict

- Compare to a **naive but non-degenerate** baseline on the same rows: persistence, trailing volatility, coin flip, or buy-and-hold. State which one.
- “0 of 16 confidence intervals exclude zero” means **no measurable incremental skill**, not “the simple model is proven superior.” Report it that way.
- A Sharpe comparison is invalid when the two arms have different volatility. Test the **mean excess return** with a paired t-test or a block bootstrap; a higher Sharpe can come entirely from lower risk.

## 3. Permutation nulls must replay the selection

A null that draws random choices is not the null for a rule that selects the best choices on the training half.

- For “pick the best 3 of 12 months on train, score on test,” permute the returns or labels, **re-run the selection on each permuted train half**, and score the selected set on the matching test half. 20,000 draws is enough; random 3-month draws are not.
- Adjust for the number of symbols and variants searched, not just the one p-value that looks best.

## 4. Costs must match the class band

- Use the estate’s measured band per class (for example crypto materially wider than equity). A 5 bp/side assumption on a class whose measured round trip is 20–52 bp can turn a losing strategy into an apparent winner, or understate a loss.
- If the conclusion survives only at the optimistic cost, it is not a conclusion.

## 5. “Parameter-free” is not “out of sample”

A rule with no fitted coefficients can still be selected after looking at the data. Out-of-sample requires a timestamped pre-registration and a split made before the result. “Evaluated on all available data because it is parameter-free” is in-sample.

## 6. Filing is part of the evidence

A row in a run table with a prose verdict in `notes` is not a structured result.

- Require metrics in the metrics table (AUC, Sharpe, n, cost, CI), not only a notes string.
- Increment the family’s trial count when adding tests; otherwise DSR/Bonferroni is computed on the wrong denominator.
- Record an artifact sha256 and the exact script/version that produced it.
- A claim that cannot be recomputed from a named artifact is an opinion.

## 7. Stop conditions

Retract or mark CONTESTED — do not leave a stale “PROVISIONAL” — when:

- the target array is not available for inspection;
- the claimed metric cannot be reproduced by the named script;
- the baseline is degenerate or inverted;
- the only support is a short forward window with no paired baseline.
