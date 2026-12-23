# ML directional-edge playbook

Standing programme: find a machine-learning model that predicts market direction well enough to trade after costs. This file records what has been tested, the one surviving signal class, how experiments are tracked, and the data limits — so a new session does not re-run dead ends.

## The edge gate (apply to every candidate)

- Report three numbers together: hit_rate (>0.55), total_return vs buy-and-hold (must beat it), and Sharpe (>1). A candidate passes only if ALL three hold.
- Always print the base rate (always-long / always-up) next to hit rate. A 54% hit rate against a 54% base rate is not skill — it is the base rate.
- Score at several cost tiers (0 / 5 / 25 / 50 bp round trip). A config that only survives at 0 bp is not an edge.
- Count every config tried and deflate (Deflated Sharpe / Bonferroni against the true trial count). The best Sharpe out of dozens is expected by chance; require DSR where N = the real cumulative trial count, not the number you report.
- Use non-overlapping fixed-H blocks for clean Newey-West t-stats; use purged + embargoed walk-forward when labels overlap (train [0:cursor], test [cursor:cursor+step], drop training labels that resolve after the test start).
- Prove the harness both detects and does not fabricate: plant a known edge (it should light up) and shuffle labels (it should collapse toward 50%). Without both controls a null result is ambiguous.

## What is already NULL — do not re-run as if new

Single-asset absolute direction dies after costs across every free data class: price/technical (GBM / RandomForest / Ridge / Logit / HistGB / XGBoost), funding rate, cross-asset lead-lag (DXY/VIX → SPY/BTC), macro, sentiment, microstructure-derived technicals, and aggressor order flow (Binance taker_buy_volume → signed imbalance / CVD; in-sample contrarian IC looked real at ~−0.11 and was distinct from past return, yet 0/27 OOS configs passed). Expect the same for any price-only single-asset model; treat a fresh single-asset run as confirmation, not discovery.

## The one surviving signal class: CROSS-SECTIONAL ranking

Absolute direction is the wrong target. Relative ranking across many assets at once is the only place a signal has been statistically detectable.

- Method: build a wide close panel (dates × symbols). Causal factors: 12-1 momentum = close.shift(21)/close.shift(252) − 1 (skip last month), 1m and 3m momentum, 5-day reversal (negated), low-vol (negative rolling std). Target = forward H-day return ranked cross-sectionally. Compute a per-day cross-sectional Spearman rank IC and a Newey-West t on the IC series.
- Calibration on a ~249-symbol US equity panel (2021–2026): only 12-1 momentum had a real IC (~+0.030, NW t ~+2.2). Short/medium momentum, 5-day reversal, and low-vol were noise (|t| < 1).
- But a real IC is NOT a tradable edge: long-short top vs bottom quantile, non-overlapping H-day buckets, 5 bp/side gave net Sharpe ~0.22 at a 5-day horizon — well below equal-weight buy-and-hold (~0.86). It fails the gate.
- The honest next step from here is a portfolio-construction layer (multi-factor blend + volatility scaling), judged against buy-and-hold Sharpe, not raw IC — not another single-model directional predictor.

## TradingView / public strategies: re-test, never trust

- Marketing "win rate" claims (60% / 86% / 99%) collapse under independent re-testing with random-entry controls and real costs; the large majority show no edge before or after costs.
- Before believing any Pine or published strategy: reproduce it on several markets and timeframes at the next bar's open, compare against random entries at the same moments, and subtract spread + commission. A result that holds on one chart only is usually luck.
- Independent re-test libraries useful for calibration: trackedsignals.com (re-tests TradingView indicators/strategies with random-entry controls and costs) and copyorders.com (hundreds of TradingView rules across crypto). Academic consensus: leakage-aware LSTM / Transformer / GBM do not beat naive baselines; long-horizon "97% directional" figures merely track the positive base rate of long-horizon returns.

## Tracking experiments: split backtests from forward predictions

- Pure backtests go to a backtests DB: one row per walk-forward run (asset, timeframe, horizon, model, features hash, walk-forward params, cost tier) plus per-run metrics and a trial registry that stores config_hash and the cumulative trial count (the DSR denominator).
- Forward / live predictions go to the main stocks DB, sealed and hash-chained: write the forecast BEFORE the outcome exists, chain self_hash to the previous row's hash, and resolve only after resolve_at has passed. This is what makes a forward log honest.
- This user's DBs: backtests → ejaguiar1_backtests (bt_ml_runs / bt_ml_metrics / bt_ml_trades / bt_ml_trials); forward → ejaguiar1_stocks (lm_forward_predictions / lm_forward_model_status). Never insert ML metrics into the pick-tracking tables (wrong schema, and no ML strategy passing the gate means no TP/SL pair to validate).
- DB access: the passwords live in /home/eaguiar2015/dbpasses.txt on the gx10 host. Run DB queries and DDL from that host, reading the password from the file (the Windows host's default creds are IP-blocked). Never print the password.

## Data availability and limits

- Binance klines carry taker_buy_volume for the full history — use it for order-flow features, but note it tested null OOS.
- Binance futures data endpoints (openInterestHist, globalLongShortAccountRatio, takerlongshortRatio) only expose ~30 days free — too short for a backtest; use them for forward paper-tracking only.
- ejaguiar1_stocks.equity_daily_ohlcv is a usable cross-sectional equity panel (~249 symbols × ~1367 daily bars).
