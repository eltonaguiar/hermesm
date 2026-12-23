# Measurement definitions that decide verdicts

Formulas and shapes worth copying verbatim. Each one exists because the naive version read
as success when the strategy had no edge.

## 1. Superiority t (the one to gate on)

Given a strategy's daily return series `r_b` and the benchmark's `r_h` on the same window:

```
d = r_b - r_h                    # paired daily difference, aligned by date
t_vs_bench = mean(d) / (std(d) / sqrt(len(d)))     # require len(d) > 60
```

Require `t_vs_bench >= class_bar` **in addition to** the Sharpe, cost and trade-count checks.

What not to use as the gate: `sharpe * sqrt(years)`. That is `t(mean daily return > 0)`. Both a
strategy and its benchmark pass it in a bull market, so it cannot separate them. Emit both fields
and label the second one explicitly (`t_daily_means = "t that mean daily return > 0 (NOT
superiority vs buy-and-hold)"`) so a downstream reader cannot misread the number.

Caveat on the paired test: it answers "more return", not "better risk-adjusted". That is why
dominance (below) runs alongside it, not instead of it.

## 2. Dominance (the criterion Sharpe cannot express)

```
dominates(strategy, hold) :=  strategy.cagr > hold.cagr  AND  strategy.max_dd > hold.max_dd
                             # max_dd is negative, so ">" means a shallower drawdown
```

Sweep the sizing surface (`exposure = clip(max(floor, target_vol / predicted_vol), floor, 1.0)` with
`floor ∈ {0, .4, .6, .8}` and `target_vol ∈ {.10, .15, .20}`), state the comparison count, and report
the number of dominating points per class. Also report the best point that keeps >= 80% of the
benchmark's CAGR — that is the sentence a mandate discussion actually needs, e.g. "13.3 points of
drawdown for 2.1 points of CAGR".

A grid search can only ever claim "dominates in the prove window"; never label it proven.

## 2b. Path-dependent dominance: paired stationary block bootstrap

Dominance is a strict inequality on two path-dependent statistics, so the paired daily t on the
return difference does NOT test it. The test is a Politis-Romano stationary bootstrap with one
shared index applied to both series:

```
for each of B=10,000 samples:
    draw geometric block lengths with mean L=20 trading days, circular wrap, one index series
    es = cumprod(1 + strategy[idx]);  eh = cumprod(1 + hold[idx])      # same idx for both
    mdd(eq) = min(eq / maximum.accumulate(eq, axis=1) - 1)
    cagr(eq) = eq[:, -1] ** (252 / n) - 1
report:
    P(dd shallower) = mean(ds - dh > 0)
    P(cagr higher)  = mean(cs - ch > 0)
    P(dominates)    = mean((ds - dh > 0) & (cs - ch > 0))
    95% CI of dd diff and cagr diff from the bootstrap distribution
```

- **Trim to the proof window BEFORE resampling.** A panel that zero-pads rows before OOS_START and
  then takes `.mean(axis=1)` carries those zeros; resampling 5,400 rows instead of 1,730 turns the
  zeros into long flat blocks and inflated P(dominates) to ~0.99 for six classes. After the trim the
  frontier numbers reproduce exactly. Assert `len(series)` against the expected OOS bar count.
- A single config's bootstrap is conditional on that config; it does not undo grid selection. Say so
  and put the selection multiplicity (DSR / trial ledger) beside it.
- What a measured result looks like: 7 classes, best-Sharpe config each (COMMODITY at its
  pre-registered cap 1.5 / target 0.20). COMMODITY P(dd shallower)=0.921, P(cagr higher)=0.509,
  P(dominates)=0.493, dd diff +6.5pp with 95% CI [-2.3, +16.7]. Read: the drawdown edge is positive
  in 92% of resamples but its CI includes zero and the joint dominance probability is a coin flip —
  the point-estimate dominance does not survive resampling. Other classes: drawdown P=1.000 but CAGR
  P=0.02-0.09 (risk trade, not dominance); FOREX 0.286 and BOND 0.069.

## 3b. Matched-vol static blend and naive-vol ablation

Comparing a strategy averaging ~0.8x exposure against a 1.0x buy-and-hold confounds dilution with
timing. Build the matched-vol static portfolio and compare:

```
w* = sd(strategy_daily) / sd(hold_daily)            # realised OOS vol ratio
R_static = w* * R_hold + (1 - w*) * rf              # no turnover, constant weight
R_naive  = same sizing rule with predicted_vol = 20-day trailing realised vol * sqrt(252), shift(1)
```

The timed strategy must beat BOTH `R_static` (else the "skill" is dilution) and `R_naive` (else the
fitted model is not earning its complexity).
Measured: COMMODITY timed SR 0.717 vs static 0.655 and DD -33.8 vs -40.9 (timing adds there), but
naive 20d vol SR 0.712 ≈ OLS 0.717, and in FUTURES naive 1.426 > OLS 1.288. CRYPTO (static 1.198 >
strategy 1.068) and EQUITY (1.227 > 1.210) show the static blend winning — dilution explains them.

## 2c. Cash rate is a series, not a constant

Credit `(1-w)*rf_t` and charge `(w-1)*(rf_t + spread)` with the real daily short rate (FRED DGS3MO
via `api.stlouisfed.org/fred/series/observations?series_id=DGS3MO&api_key=...&file_type=json`,
key in the host key file). Over 2020-2026 the 3-month T-bill averaged 2.88%/yr against a flat 4%
assumption — near 0% in 2020-21, ~4-5% in 2023-26. The flat rate overstates cash yield on an
under-1x book (three models estimated +1.5pp cumulative, +2.5-3.5pp with exposure-rate covariance)
but understates the cost of borrowing above 1x. Do not assume the direction: rerun. Measured: going
from flat 4% to real DGS3MO left COMMODITY dominance unchanged (CAGR 14.23-14.61% vs 14.18% hold,
DD -33.8% vs -48.6%), the measured effect slightly in the strategy's favour because it spends much of its
life above 1x.

## 8. Free endpoints for the missing signals (verified live)

- Carry / funding: Binance `GET fapi.binance.com/fapi/v1/fundingRate` (max 1,000 rows, 500 req/5min),
  Bybit v5 `GET api.bybit.com/v5/market/funding/history` (200 rows, paginate with both timestamps).
- **Funding carry (delta-neutral) test shape** — Binance USD-M funding plus BOTH legs' daily klines:
  `fapi.binance.com/fapi/v1/fundingRate?symbol=X&startTime=<ms>&endTime=<ms>&limit=1000` (paginate from the last
  fundingTime+1; ~3 settlements/day → ~6,500 rows for 2021-2026), spot `api.binance.com/api/v3/klines` and perp
  `fapi.binance.com/fapi/v1/klines` (`interval=1d`, 1,000/call, paginate by `startTime = last_open + 86400000`).
  Daily P&L per pair: `w * [(S_t/S_{t-1}-1) - (P_t/P_{t-1}-1) + sum_of_day_funding_rates]`; cost 15 bps one-way per unit
  pair turnover; idle capital earns DGS3MO; weights decided at t close earn t+1. Unit tests that pin the plumbing:
  positive funding pays the short-perp leg, negative funding costs it, a perp drop below spot is a gain, top-k picks
  the highest-funding symbol, cost applies on turnover only. Measured outcome: raw funding ~8.2%/yr mean but
  0.62-2.65%/yr in 2025-26, OOS net 3.24% vs cash 4.44% → FAIL; bottom-funding sign check loses.
- Treasury curve: `home.treasury.gov/.../pages/xml?data=daily_treasury_yield_curve&field_tdr_date_value={YYYY}`
  (no key; par yields — bootstrap zeros before computing roll-down).
- CFTC COT: Socrata JSON, no auth: `publicreporting.cftc.gov/resource/6dca-aqww.json` (legacy),
  `72hh-3qpy` (disaggregated), `gpe5-46if` (financial futures).
- Futures term structure: no free maintained historical curve feed exists — CME `/ftp/settle/`
  retired Apr 2024, EIA NYMEX RCLC1-4/RNGC1-4 stopped Apr 2024, Nasdaq CHRIS frozen. Treat as a
  data gap, not a modelling gap; Cboe VIX futures curve CSV
  (`cdn.cboe.com/data/us/futures/market_statistics/historical_data/VX/VX_{YYYY-MM-DD}.csv`) is live
  but single-product.
- Cross-sectional minimum: 2-9 symbols per class is not a valid cross-section (legs hold 1-3 names).
  Minimum 20-30 per class, or 30-40 for a vol-normalised pooled book; smallest valid addition is
  ~20-25 liquid ETFs or ~25 USD-M crypto perps on one class.
- **Building a 20-30 name crypto perp universe (point-in-time):** `GET fapi.binance.com/fapi/v1/exchangeInfo`
  -> `symbols[]` filtered on `quoteAsset=="USDT"`, `contractType=="PERPETUAL"`, `status=="TRADING"`,
  `onboardDate <= IS start` (2021-01-15 gave 56 symbols, all with 2,174 daily bars) -> rank by median IS
  `quoteVolume`, keep 25. Do NOT build the universe from `/fapi/v1/ticker/24hr` quoteVolume: the current
  top-30 is tokenized-equity and commodity perps (SOXLUSDT, XAUUSDT, NVDAUSDT, QQQUSDT, CLUSDT) plus
  listings months old — wrong asset class and not point-in-time. Daily klines:
  `fapi.binance.com/fapi/v1/klines?symbol=X&interval=1d&limit=1000`, paginate
  `startTime = last_openTime + 86400000`, store `openTime, close, quoteVolume`. Delisted perps are absent
  from current exchangeInfo -> survivors only; state the bias. Measured 25-name CS momentum (weekly,
  lookback 30/60/90 x top 3/5/8, 10 bps one-way, cash at DGS3MO, funding unmodelled): IS champion OOS
  CAGR -28.4% vs hold -15.4%, DD -89.0% vs -80.4% -> FAIL.

## 3. Nested forecast baseline

```
full   = OLS(target ~ log_vol5, log_vol20, log_vol60, break2s, vol_of_vol, abs_last_ret)
base   = OLS(target ~ log_vol5, log_vol20, log_vol60)      # same IS window, same rows
report: R2(full), R2(base), delta = R2(full) - R2(base)
```

Rules:
- Fit both on the identical in-sample rows; never compare against a raw unfitted series (constant
  bias turns R2 into -19..-34 and flatters the model by construction).
- Treat `delta <= 0.01` as "the extra features add nothing" regardless of the headline R2.
- A negative delta in any class is a finding: publish it rather than dropping the class.

## 4. Trial ledger accounting

- One row per object actually evaluated: a family, or a family-with-overlay combination.
- A combination is **one** trial. Multiplying family count by config count is how a bar gets
  manufactured to sit under a preselected result.
- Report the ledger size, the resulting Bonferroni bar, and the candidate's distance to it. A pass
  that clears by < 0.1 is a coin toss on the bar, not a result.
- Adding variants raises the bar for every candidate already in the class. Once a candidate sits
  within a few hundredths, the only move that does not actively harm it is to stop searching.

## 5. Forward pre-registration artifact

Shape that survived review (two variants, published spec, frozen model):

```
docs/<name>_spec.json      # claim, variants, bar, promotion rule, kill rule, code fingerprint
      {
        "claim": "...drawdown reduction >= 35% at return cost <= 50%...",   # NOT "beats X"
        "variants": ["hold", "rsi_vol"],
        "forward_bar_z": 2.5,
        "promotion_rule": "at n>=60 marks: return cost <= 50% AND DD improvement >= 35% AND |z| >= 2.5",
        "kill_rule": "DD improvement < 15% at n>=60",
        "code": "<12-char sha256 of the runner + model>"
      }
docs/<name>_forward.jsonl  # one JSON row per date
      {"asof": "YYYY-MM-DD", "recorded_at_utc": ..., "code": ..., "model_fit_window": "..<IS_END>",
       "marks": [{"symbol": ..., "pred_vol_ann": ..., "hold_weight": ..., "<variant>_weight": ...}]}
```

Non-negotiables:
- **The model is fitted once and frozen at the IS boundary.** A runner that refits lets the ledger
  adapt to the outcomes it is testing.
- **One mark per date, written idempotently.** Re-running on the same date must report the existing
  row, not append a second one; test this by appending three times and asserting one row.
- **Two variants only**, so the forward bar stays near 2.5 instead of re-inflating.
- **Publish under the directory the site actually serves.** In a GitHub Pages repo that is usually
  `docs/`, not `data/`; a spec nobody can fetch is not a pre-registration. Verify with a status code
  after the deploy run concludes, not before — a 404 during an in-flight deploy is normal.
- The claim must be falsifiable in the direction that matters. "Reduces drawdown by >= 35% at <= 50%
  return cost" is testable; "beats buy-and-hold on Sharpe" is not, because de-risking always raises
  Sharpe when volatility falls.

## 9. Beta-neutral alpha, long/short spread, and the deflated Sharpe ratio

Three diagnostics that decide whether a long-only dominance pass is an edge or beta.

**Beta-neutral alpha** — OLS of (strategy - rf) on (hold - rf) over the proof window:

```
x = (hold - rf).to_numpy();  y = (strategy - rf).to_numpy()
X = np.column_stack([np.ones(len(x)), x])
coef, *_ = np.linalg.lstsq(X, y, rcond=None)       # alpha_daily, beta
resid = y - X @ coef
t_alpha = coef[0] / np.sqrt((resid @ resid / (len(y) - 2)) * np.linalg.inv(X.T @ X)[0, 0])
alpha_ann = coef[0] * 252                            # report %, t, beta, R2, n
```

Gate on `t_alpha > 2`. Also build the beta-matched excess `strategy - beta*hold + (beta-1)*rf` and
report its Sharpe/CAGR/maxDD: the gap between it and the headline is the beta contribution.
Measured: long-only ETF top-8 vs equal-weight hold read headline Sharpe 0.85, alpha 3.04%/yr with
t = 0.89, beta 0.84, R2 0.68, beta-matched excess Sharpe 0.315 -> not alpha.

**Long/short cross-sectional spread** — long top-k, short bottom-k by the same trailing signal, equal
weight 1/k per leg, same rebalance cadence, cost charged on `sum(|dw|)` of both legs (the short leg's
turnover counts too), idle cash at rf:

```
row = sig.loc[t].dropna(); s = row.sort_values(ascending=False)
W.loc[t, s.index[:k]] = 1.0 / k;  W.loc[t, s.index[-k:]] = -1.0 / k
```

A long-only family whose bottom-k sign check also makes money in a rising market has beta, not a
cross-section. Require the spread's Sharpe > 0 before crediting alpha. Measured: top5-bottom5 OOS
Sharpe 0.29 / CAGR 4.24% / maxDD -38.14% (top8-bottom8 0.222 / 2.43%).

**Deflated Sharpe Ratio (Bailey & Lopez de Prado)** — expected maximum Sharpe across N trials from
the dispersion of the trials' own Sharpes, then a one-sided test on the candidate:

```
from math import sqrt, log, exp
from statistics import NormalDist
nd = NormalDist(); cdf, icdf = nd.cdf, nd.inv_cdf
srs = np.asarray(trial_srs);  v = srs.var(ddof=1)          # per-day SR of each of the N configs
g = 0.5772156649
sr0 = sqrt(v) * ((1 - g) * icdf(1 - 1.0 / N) + g * icdf(1 - 1.0 / (N * exp(1))))
sr  = x.mean() / x.std();  n = len(x)                      # x = candidate daily returns
sk  = x.skew();  ku = x.kurt() + 3.0                       # pandas kurt is excess
z = (sr - sr0) * sqrt(n - 1) / sqrt(1 - sk * sr + (ku - 1) / 4.0 * sr * sr)
dsr = cdf(z)
```

**Run the deflation on EXCESS returns, not raw returns.** SR0 is fitted from the dispersion of the
N trials' own Sharpes; if those are raw returns of long-only configs they all share market beta, and
the candidate's raw DSR measures beta exposure rather than skill. Replace `x` by `candidate - benchmark`
(once for SPY, once for the equal-weight hold of the same universe) and compute `trial_srs` from each
config's daily excess SR as well. Measured on the same ETF grid: raw DSR 0.8845 vs excess-vs-hold
DSR 0.137 (excess CAGR 0.92%, SR 0.142) and excess-vs-SPY DSR 0.051 (excess -2.66%, SR -0.141); the
best of the 11 configs read 0.277 / 0.197 — nobody passes. Treat the raw DSR as an updated diagnostic
only, and gate on the excess-return DSR > 0.5 in both benchmarks.

Use per-day (not annualised) SRs and the OOS daily returns for the candidate; trial_srs are all N
configs' OOS per-day SRs. Report DSR, SR_daily, SR0_daily, skew and kurt. Measured: N=11,
SR_daily 0.0533 vs SR0 0.0261, skew -0.50, kurt 7.81, n=1999 -> raw DSR 0.8845 (> 0.5 passes) — the same
candidate that failed the beta-neutral check, so DSR alone is not a promotion gate. Implement the
excess-return version as a separate field (`dsr_excess_vs_hold`, `dsr_excess_vs_spy`) beside the raw
value so the divergence is visible to the next reviewer.
