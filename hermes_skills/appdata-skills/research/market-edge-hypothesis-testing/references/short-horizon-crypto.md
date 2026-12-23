# Short-horizon crypto: data, gate, and measured results

Depth for the "short-horizon prediction" section of SKILL.md. Everything here was measured on this host
against Binance spot, paper only.

## Data

- 1m klines: `https://api.binance.com/api/v3/klines?symbol=BTCUSDT&interval=1m&limit=1000`, paginate
  backwards with `endTime=<oldest_ms - 1>` and a ~0.08 s sleep. 180 days ≈ 260 requests ≈ 85 s per symbol
  (~259k rows). Resample to 5m/15m/1h with `resample(...).agg(o=first, h=max, l=min, c=last, v=sum, n=sum, tb=sum)`.
- `tb` (taker buy base volume) is the only order-flow column in free klines; `tb/v` is the cheapest taker-imbalance proxy.
- Cache the CSVs once under a scratch dir and reuse — re-fetching per experiment dominates wall time.
- The endpoint answers from this host; `data-api.binance.vision` is the fallback mirror if the main host 451s.

## Feature set that was tested (all causal, computed at bar close t)

| family | columns |
|---|---|
| momentum | `log(c).diff(k)` for k in 1, 3, 5, 15, 60 bars |
| realised vol | rolling std of 1m/5m log returns over 12 and 48 bars |
| volume | z-score of `log1p(v)` over 48 bars |
| flow | rolling mean of `tb/v` over 12 bars |
| range | `(h - l) / c` |
| vwap deviation | `c / rolling VWAP(12) - 1` |

The missing families are the ones the literature says carry the 5m signal: L2 order-book imbalance,
microprice, funding tails, open-interest delta. None are in klines, which is why "no edge with klines" does
not yet settle "no edge at 5m".

## Gate used (pre-registered)

Pass requires ALL of: `n_traded >= 150`, `edge_pp > 0`, binomial `p_binom < alpha` with alpha = 0.05/variants
(1.04e-3 at 48), `sharpe > 1.0`, `positive_subperiods >= 2/3`, and `sharpe > max(momentum, buy-and-hold)`.
Cost floor: 10 bp round trip; re-run at 5/10/20 bp.

## Measured: direction (BTCUSDT, 3y of 1h bars, 48 variants × 3 cost tiers = 144 rows)

| variant | hit | net Sharpe @10bp | n | verdict |
|---|---|---|---|---|
| 60m LOGIT base | 0.540 | +0.01 | 63 | few trades, p≥alpha |
| 60m LOGIT flow | 0.533 | −0.49 | 90 | subperiods fail |
| 180m HGB base | 0.590 | −1.72 | 183 | no hit edge |
| 180m LOGIT flow | 0.528 | −1.33 | 53 | no hit edge |
| 5m LOGIT base | 0.552 | −3.62 | 45,795 | net Sharpe far below 0 |
| 5m LOGIT flow | 0.516 | −5.21 | 45,795 | net Sharpe far below 0 |

**0 of 48 configs passed.** Hit rate and net Sharpe are anti-correlated across the grid: the highest accuracy
sits on the highest-turnover, worst-Sharpe configuration. Weight by net expectancy, never by hit rate alone.

## Measured: volatility (180 days, hourly RV = sum of 12 squared 5m returns, one row per hour)

HAR predictors `[log RV_t, mean(log RV, 24) shifted 1, mean(log RV, 24) shifted 24]`, OLS, walk-forward
with a 1-bar purge, target `log RV_{t+1}`:

| symbol | n OOS | QLIKE HAR | QLIKE random walk | improvement | log-R² HAR | log-R² RW |
|---|---|---|---|---|---|---|
| BTCUSDT | 3,417 | 0.6448 | 0.7915 | 18.5% | 0.611 | 0.521 |
| ETHUSDT | 3,418 | 0.7665 | 0.9375 | 18.2% | 0.507 | 0.374 |

This is the durable result: predictable second moment, unpredictable first moment. Anything built on a
directional forecast should be re-derived as a sizing/stop rule on top of this instead.

## Vol targeting test (last 40% of sample, 15% annualised target, leverage cap 3x, 10 bp)

| symbol | raw Sharpe | raw maxDD | vol-targeted Sharpe | vol-targeted maxDD |
|---|---|---|---|---|
| BTCUSDT | −0.95 | −35.0% | −6.34 | −39.8% |
| ETHUSDT | −1.19 | −31.8% | −3.36 | −26.0% |

Both assets drew down ~52-53% over that window, so this is a bear-regime sample and cannot speak to bull
regimes — state that limitation, do not generalise it either way.

## Cost of a wrong aggregate

A perfect-looking run is almost always a mis-join, not a discovery. In one session the same harness produced
R² = 1.00 (target was the concurrent bar) and Sharpe 8.9 (momentum included the traded bar) within ten minutes
of each other. Both were fixed by shifting one index. Before reporting anything at the top of a grid, re-read
the row alignment.
