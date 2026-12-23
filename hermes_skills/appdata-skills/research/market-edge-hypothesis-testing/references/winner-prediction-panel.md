# Cross-sectional winner-prediction panel

Recipe for "rank the universe by probability of being a future top-decile performer", and the
checks that decide whether the ranking means anything. Reference implementation:
`C:/Users/zerou/diag/public_trades/winner_prediction.py`.

## 1. Universe

- Screen a public exchange listing API for breadth, then filter:
  `https://api.nasdaq.com/api/screener/stocks?tableonly=true&limit=6000&offset=0&exchange=nasdaq`
  (and `exchange=nyse`). Needs a browser User-Agent plus `Origin`/`Referer` of the site.
  Response rows carry `marketCap`, `lastsale`, `volume` as strings with `$`/commas.
- Keep `marketCap >= 1e9`, `price >= 3`, alphabetic symbols only, dedupe. That trims ~6,500
  raw tickers to ~2,500 investable names.
- Fetch bars with threads (10 workers ≈ 1,200 symbols in ~35 s):
  `https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range=7y&interval=1d&includeAdjustedClose=true`
  — keep only names with >400 bars, and **use the adjclose series** for returns.
- **Survivorship is built in** (today's listings only). Record it as a limitation; it makes any
  pre-crash sub-period untestable, because the breadth test (`len(universe) >= 200` per date)
  fails in earlier years.

## 2. Features (all backward-looking, computed on the same close)

| name | formula |
|---|---|
| mom21 / mom63 / mom252_21 | `C/C.shift(k)-1`, and `C.shift(21)/C.shift(252)-1` for 12-1 |
| vol20 / vol60 | rolling std of daily returns × √252 |
| atr | `(high.rolling(14).max()-low.rolling(14).min())/C` |
| dist_hi252 | `C/high.rolling(252).max()-1` |
| vol_ratio | `volume.rolling(5).mean()/volume.rolling(60).mean()` |
| rsi14 | 100 − 100/(1+RS), RS from rolling means of positive/negative returns |
| ma50_gap / ma200_gap | `C/C.rolling(k).mean()-1` |
| compress10 | `(high.rolling(10).max()-low.rolling(10).min())/C` |
| dd60 | `C/C.rolling(60).max()-1` |
| up_days20 | fraction of positive days in last 20 |
| skew20, big_up20 | rolling skew; count of days with return >5% in last 20 |

Cross-sectionally rank **every** feature per date (`groupby(date).rank(pct=True)`) before use —
that removes the market-wide drift and makes coefficients comparable across regimes.

## 3. Label and sampling

- Label: forward `H`-trading-day return, then cross-sectional percentile; `winner = pct >= 0.9`.
- **Sample step must equal H** (`STEP = H`), otherwise windows overlap and the effective sample
  collapses (see the SKILL.md rule). With 7 years of daily data and H=63 you get ~22 independent
dates, which is the real budget — split 70/30 by date.

## 4. Evaluation, in this order

1. Univariate Spearman IC per feature against the forward percentile, averaged over dates, with
   `se = sd/sqrt(n_dates)` and a t-stat. This is where most ideas die.
2. Logistic regression (numpy, L2, plain gradient descent is enough for 16 features) on standardised
   ranks; report test AUC and the top-1% mean forward return vs the universe mean (lift, in pp),
   plus the fraction of dates where the top-1% beat the universe.
3. Per-date breakdown — a mean lift hiding one huge date is not a signal. Print every date.
4. Vol quintile table: `P(top decile)` and `P(bottom decile)` per bucket, plus mean forward return.
5. Pick concentration: distinct symbols, most frequent symbols, and which theme they belong to.
6. Vol-neutralised re-run: per date regress forward return on the vol rank, re-rank residuals,
   repeat 1-3.

## 5. Measured shape (what "promising but unproven" looks like)

- Univariate: best feature was short-term *reversal* (IC −0.044, t −1.9); 52-week-high proximity
  −0.007; classic momentum +0.02. Nothing individually predictive.
- Multivariate: AUC 0.72-0.77, top-1% forward return roughly 3-7× the universe mean, and in one
  test window every sampled date beat the universe — on **7 independent dates**.
- Mechanism was dispersion + theme: P(top decile) 0.023→0.225 across vol quintiles while
  P(bottom decile) rose 0.036→0.206, and the picks were 52 distinct high-beta names (space,
  quantum, miners).
- Bear-market cells: untestable with a survivorship-biased universe. Say so.

## 6. What makes it real

Point-in-time universe including delisted names; residual-return target after removing the theme
factor; purged CV over ≥100 independent periods; cost and capacity on mid-caps.
