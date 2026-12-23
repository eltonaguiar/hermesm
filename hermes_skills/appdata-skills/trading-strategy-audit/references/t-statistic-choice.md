# Which t-statistic, and which DSR series, is the one being judged

Use when a candidate's verdict hinges on a `t` bar, or when a published DSR/Sharpe has to be reproduced.

## A per-trade `t` and a calendar-time `t` are different tests of the same rule

- The gap can decide a verdict, so measure both before arguing about which is "correct".
- Measured example, monthly-rebalanced trend rule (seven class panels, long while `close > SMA200`):
  - 135 closed episodes (months to years each): `t` = 1.48, holdout 2.218
  - equal-weight 1/7-per-panel book, monthly: `t` = 4.69, holdout 1.51 (Newey-West lag 3: 1.68)
  - same book, daily: `t` = 4.52, holdout 1.55 (NW lag 21: 1.69)
- The holdout failed the 2.24 bar on **all three**, so the statistic choice did not rescue that candidate;
  the same basis switch moved a *different* candidate from 2.214 to 2.458 (monthly) / 2.676 (daily).
- Rules that follow:
  - Print every statistic with its unit and its `n`. A `t` without "per trade" or "per month" is not a claim.
  - Use Newey-West (lag >= 3 monthly, >= 21 daily) and a stationary block bootstrap; overlapping monthly
    signals autocorrelate. Report the bootstrap CI for the mean, not only a p-value.
  - A basis switch that flips one family member and not another can only be adopted by re-filing the gate
    for the **whole family before the measurement**. Adopting it because the weakest line then passes is
    the multiple-testing sin the DSR exists to catch.
  - The exact-`t` critical value at the holdout's `n` is usually *stricter* than the normal-approximation
    bar the registry filed (2.331 vs 2.24 at df=39). Quote both when a candidate "misses by 0.02".

## Reproducing a published DSR: reproduce the series first

Four constructions of the same rule gave 0.983, 0.995 and 0.134 — all legitimately "the DSR":

| construction | periods | DSR at N=146 |
|---|---|---|
| gross, position-months only, months keyed by each panel's own month-end **date** | 502 buckets / 397 months | 0.983 |
| net of 3 bps per transition, equal-weight book, every month | 397 | 0.995 |
| the same book, **holdout only** | 58 | 0.134 |

- The date key splits one book into up to four sub-books a month (ETF Friday vs crypto/FX Sunday), 3.8
  panels per bucket instead of 7. That same artefact turned a -13.8% max drawdown into -36.8%.
- Dropping flat months and charging no cost both raise the DSR; charging 3 bps *per month held* instead of
  per transition lowers it. State which one you did, in the artifact, next to the number.
- A DSR is a full-sample statistic. If the gate's verdict is the holdout, compute the holdout DSR too — it
  is the one that can demote.

## Benchmark a long-only rule per panel, against that panel's buy-and-hold

- Equal-weight book vs equal-weight buy-and-hold, same months, all seven panels live: CAGR 11.95% vs 15.28%,
  Sharpe 0.97 vs 1.02, max DD -13.8% vs -29.4%.
- Per sleeve: SPY -19.9% vs -52.2% drawdown, ES_F -20.5% vs -52.8%, with CAGR roughly equal. The filter
  bought the drawdown, not the return — say so, because a `t` on returns does not measure that.
- Never benchmark an episode against buy-and-hold over the *same* entry/exit dates: both are close-to-close
  over identical prices, so the episode can only lose by its cost. It is a tautology, not a finding.
