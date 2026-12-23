# Burned holdouts, the reversed-sign control, and empty-class labels

Three checks that decide whether a "candidate" number is real. Use them before promoting or
publishing any per-class result.

## 1. A holdout the whole programme has scored on is in-sample

Count how many hypotheses have already been evaluated on the OOS window. Once dozens have, that
window is burned: an OOS figure measured on it is a selection figure, not an out-of-sample test.
The remedy is procedural, not statistical:

- Fold the burned window back into the in-sample set.
- Judge every fixed-parameter rule only on a prospective forward-only paper clock.
- Pre-register the promote/kill thresholds before the forward window starts; no tuning while it runs.

When three independent models were asked to fix a programme stuck at 0 validated classes, all
three led with this same response: stop reusing OOS, move to a sealed forward window.

## 2. Run the rule inverted before calling a long-only result alpha

If the bottom-ranked cohort also beats the benchmark, the return is market beta, not signal.

- Measured on a 25-ETF cross-sectional momentum candidate: OOS CAGR 13.82% vs 12.28% hold,
  maxDD -22.64% vs -34.32%, Sharpe 0.85 vs 0.78, held at 2x cost — but the **bottom-5 sign check
  also made +14.7% OOS**. The honest claim is "lower drawdown at similar beta", never "edge".
- A sign-reversal control is cheap: rank the same score, take the bottom N, run the same costs and
  window. If it is close to the top-N number, beta is the whole story.

## 3. Deflate at the selection grid, not the OOS instance count

A champion is picked from every config evaluated per symbol, so the DSR trial count must be
`configs per symbol x symbols`, not the OOS instance count per class.

- One class went from DSR 0.70 at N=48 to 0.18 at N=352; the other classes collapsed to ~0.
- Using the OOS instance count alone flatters every candidate — it is the most common way a
  per-class DSR looks like it passes.

## 4. Empty asset class = label mismatch until proven otherwise

When a class renders 0 rows / null bucket / `INSUFFICIENT_DATA` with a dash, grep the writers'
asset-class strings against the reader's bucket key before reporting "no data".

- One programme wrote `MEMECOIN`, `PENNY`, `CHEAP_STOCK`/`CHEAP_STOCKS` while the dashboard read
  `MEME` and `PENNY_STOCK`. Three classes showed empty rows while the ledger rows existed under
  other spellings.
- Compare the distinct `asset_class` values in the source table against the taxonomy the report
  groups by. Fix by choosing one canonical name and migrating writer + reader + backfill together.
- Also check label aliasing at the boundary: an alias map applied to one surface but not another
  (e.g. `MEMECOIN -> MEME` in a page builder but not in the verdict JSON) produces the same
  empty-class illusion.
- Migrate **readers-first**: put `normalize()` at the read boundary, then change writers, then
  backfill the DB. Changing writers first can un-quarantine dozens of strategies that the old
  spelling had safely parked. And add the missing class keys to the trial-count table or DSR is
  skipped for exactly those classes.

## 5. DSR belongs on the EXCESS-return series, and beta-neutralise before saying alpha

A long-only sleeve's **raw**-return DSR can pass while its excess-over-benchmark DSR collapses.
Measured on an 11-config ETF cross-sectional-momentum grid:

| quantity | value |
|---|---|
| best-config raw DSR (vs zero) | 0.953 — would pass a 0.95 gate |
| DSR on excess over SPY | 0.123 (best excess Sharpe negative) |
| beta vs SPY / vs EW hold | 0.69 / 0.86 (R² 0.58 / 0.70) |
| OLS alpha vs SPY / vs hold | +4.2%/yr, t=1.08 / t=1.27 |
| Sharpe raw → beta-neutralised (`r − β·r_SPY`) | 0.94 → 0.39 |
| bottom-8 basket | beta 0.87, CAGR 8.0%, Sharpe 0.48 |
| top8−bottom8 spread | Sharpe 0.32, CAGR 4.15% |

Checklist for any "momentum / trend / rotation alpha" claim:

1. DSR on the **excess-return series** vs the named benchmark, not the raw return.
2. OLS alpha with t, beta and R² vs SPY **and** vs the hold (they give different answers).
3. Sharpe after beta-neutralising; a Sharpe that roughly halves is a beta-timing / drawdown
   sleeve, not alpha — promote nothing, track drawdown and excess only.
4. Bottom-k sign check (see §2): if the wrong end also earns, it is beta.
5. The drawdown cushion can be real even when alpha isn't: in the worst-decile SPY weeks the
   top-8 lost −2.77% vs SPY −4.43% (corr falls to 0.57 from 0.76). Say "drawdown reduction at
   similar beta", and gate on forward excess CI, not on CAGR.

## 6. Effective N for correlated symbols: do not count 4 legs as 4 trials

For N correlated sleeves/symbols the effective sample is
`N_eff = N / (1 + (N−1)·mean_pairwise_corr)`. Four crypto symbols whose monthly funding-carry
returns had mean pairwise ρ≈0.53 (BTC-ETH .62, BTC-BNB .55, ETH-BNB .58, BTC-XRP .48,
ETH-XRP .45, BNB-XRP .40) give **N_eff ≈ 1.4 — one bet, not four**. Report N_eff beside the DSR
and use the whole estate's trial count for the multiplicity penalty, not the local config count.
