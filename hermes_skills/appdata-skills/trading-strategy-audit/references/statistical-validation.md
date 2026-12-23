# Statistical validation — what makes an edge claim survive scrutiny

Distilled from a multi-asset edge study where every naive result was wrong until corrected. Apply
before reporting any edge, hit-rate, or predictability claim.

## 1. Baseline correction — the trap that invalidates everything else

**Never test a pattern's forward return against zero. Test it against non-signal bars.**

A rising sample makes every directional pattern look profitable. The tell: a bullish pattern and its
exact bearish mirror both show a positive forward return. If `three_white_soldiers` (bullish) is +1.42%
and `three_black_crows` (bearish) is +1.04% at the same horizon, that is drift, not signal — no pattern
can predict up in both directions.

Procedure:

```
baseline = mean forward return over ALL bars in the same window
reported = pattern_mean - baseline      # excess, not raw
```

Always report the baseline table alongside results. A pattern claiming +1.4% against a +0.91% baseline
has not found 1.4% of anything.

## 2. Overlapping forward windows inflate every t-statistic

Forward windows of H bars overlap for consecutive signals on the same series, so observations are
**not independent** and a Welch/Student SE understates true variance. This routinely turns a t of 1.5
into a reported 4.4.

Guard, in order of preference:

1. Recompute on **non-overlapping** observations only (take every H-th signal) and report both t values
   side by side.
2. **Stationary block bootstrap** with block length >= H.
3. **Newey-West** standard errors for regression-based tests (also required for alpha, see §6).

A result that only exists with overlapping windows is not a result.

## 3. Entry-timing optimism at short horizons

Entering at the **close of the signal bar** assumes execution at the exact price that defines the
signal. At a 1-bar horizon this can be the entire measured effect.

Always run a **next-bar-open** variant. Report the decay. If the edge vanishes on the next open it was
never tradable — you cannot buy at the price that confirms the pattern.

## 4. Bonferroni bars — always state the trial count

The bar depends entirely on how many things were tried, so an unstated trial count makes a p-value
meaningless.

| trials m | two-sided bar (α=0.05) |
|---:|---:|
| 1 | 1.96 |
| 48 | 3.28 |
| 144 | ~3.5 |
| 200 | 3.66 |
| 336 | ~3.7 |
| 768 | ~3.9 |
| 1800 | ~4.1 |

`m = patterns x horizons x symbols x variants`. A 30-name universe with 12 patterns and 5 horizons is
**1800** implicit trials, not 60 — the universe size multiplies in.

At p=0.0198 across 200 trials you expect ~4 hits by pure chance. **A single hit at that level is what
noise produces.** Compute `p x m` and report expected false positives; it is the most persuasive number
in the whole analysis.

Trial count is a **lower bound** — informal variations considered and discarded during development are
not counted, so the true bar is higher than the nominal one.

## 5. Universe expansion does not buy statistical power

Adding symbols to raise `n` raises the trial count almost as fast, so the ratio barely moves:

```
0 symbols added   200 trials   bar 3.66   n needed 2.47x
24 symbols added  296 trials   bar 3.76   n needed 2.61x
```

The cheap path is the opposite: **stop opening new tests and accumulate more history on the single
fixed hypothesis**. Expanding the universe is the intuitive move and usually the wrong one unless it is
pre-registered as *confirmation* of one hypothesis rather than as new tests entering the count.

## 6. Cost tiers — the test most edges die on

Report net after at least three round-trip assumptions, because the verdict flips between them:

| tier | when it applies |
|---|---|
| 6bp | model-implied / tight futures |
| 25bp | house default |
| 50bp | 2x stress — the gate should kill here |
| 100bp | penny stocks, wide-spread ETFs |

`+65bp gross` survives 50bp; `+13bp gross` dies at 25bp. Report the number that dies, not just the one
that survives. If the implied cost from reported figures is implausibly low (e.g. 6bp for a commodity
ETF), say so — energy ETFs and penny names routinely run 10-100bp.

## 7. Beat the index on alpha, not raw return

Raw return comparison is broken because leverage beats it trivially — 2x SPY returns ~2x SPY, which is
exposure, not skill.

```
r_strategy - r_f = alpha + beta*(r_market - r_f) + e
```

- `beta ~ 1, alpha ~ 0` -> the strategy is the market wearing a costume. Most land here.
- `alpha > 0` with t above the multiplicity bar -> genuine excess return.

Two required corrections:

- **Total-return benchmark, dividends reinvested.** Price-only SPY flatters every strategy by ~1.5-2%/yr
  and manufactures alpha from a bug.
- **Newey-West standard errors**, not OLS. Daily returns are heteroskedastic and autocorrelated.

Base rate worth stating to the user: **over 15-year windows roughly 85-90% of active large-cap funds
underperform the S&P 500 after fees.** The prior should be that the strategy will not beat it.

## 8. Report order that keeps the conclusion honest

1. Trial count and its Bonferroni bar — before any result.
2. Baseline table.
3. Every cell with `n`, raw mean, baseline mean, **excess**, t, MDE.
4. Net after each cost tier; name which tier kills it.
5. Which cells clear the bar — expect this to be empty.

If nothing survives, **say that first**, not last. "Buy the index" is a valid and valuable finding, and a
programme that quantifies why each attempt failed is worth more than one that ships a fragile strategy.

## 9. Labels

`BLOCKED_DATA` / `BLOCKED_STRUCTURE` are legitimate outcomes and must not be filled with fabricated
numbers. A class that cannot be tested (NAV-only funds, options without historical chains, penny stocks
where spread exceeds any edge) gets a named data requirement, not a result. The strongest available
label is **CANDIDATE**; nothing is **PROVEN** without out-of-sample, cost-adjusted, multiplicity-corrected,
null-tested evidence.
