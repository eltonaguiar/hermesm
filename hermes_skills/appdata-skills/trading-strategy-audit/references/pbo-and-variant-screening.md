# PBO and variant screening

Use this when a strategy screen reports a PBO, when a peer challenges a gate, or when a
registry is about to declare "no survivors."

## PBO definition and the sign bug

For each CSCV split, select the best cell in-sample and measure its percentile `p` in the
out-of-sample distribution (`0 = worst`, `1 = best`). The probability of backtest
overfitting is:

```text
PBO = 1 - mean(p)
```

Gate `PBO < 0.05`. Returning `mean(p)` and then gating `< 0.05` is inverted: it rewards the
IS winner landing at the bottom of the OOS distribution. This exact bug made every row of a
152-row screen fail by construction; the strategy conclusion happened to survive the
correction, but the old PBO column was not evidence.

Sanity-check the implementation on a synthetic matrix before using it:

- If the IS winner is consistently worst OOS, PBO should approach **1.0**.
- If it is consistently best OOS, PBO should approach **0.0**.
- A random matrix should sit near **0.5**.

## Conjunctive gate tuple

A cell is forward-testable only when all are true:

```text
OOS mean > 0
AND CI-LB @ 1x cost > 0
AND CI-LB @ 2x cost > 0
AND both halves > 0
AND DSR >= 0.95
AND PBO < 0.05
AND excess vs benchmark > 0
```

Use a chronological split with purge and embargo; a block bootstrap for the CI; the full
declared trial count in the DSR; and CSCV PBO over the whole class matrix. Report the
number of trials and the number of valid rows, not just the winner.

## 20 variants are not 20 hypotheses

Twenty parameter variants of six families is a parameter screen, not twenty independent
mechanisms. Label it that way. A distinct-hypothesis registry needs one mechanism per row,
with its own data requirements and frozen variants; do not relabel a parameter sweep as
independent hypotheses.

## Missing data is NOT_RUN, not zero

If a hypothesis needs options IV, short interest, insider filings, earnings dates, funding
rates, roll yield, or fundamentals and the cache has only OHLCV, record `NOT_RUN_DATA`.
Do not fill missing returns with zero, and do not report the absence as a null result.

## Evidence discipline

- Re-run the corrected gate and update the JSON/Markdown evidence before changing a
  verdict.
- A peer finding that a gate is broken invalidates the old gate values but not
  automatically the conclusion; state both separately.
- Never call a near-miss a candidate because its OOS mean is positive. If DSR or PBO
  fails, it is `KILL`.
- Keep backtest, OOS, Monte Carlo, and forward-ledger columns separate.
