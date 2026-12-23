# Top-strategy-per-class simulation from the canonical closed-pick ledger

The question this answers: *if we traded only the top strategy of each asset class, or a mix of the top 1 / top 3 strategies per class (exclusively per class vs mixed across classes), what would $1,000 or $5,000 be worth — final value, max drawdown, Sharpe?*

## 1. Data source (live; do not use a local clone)

| URL | What it is |
|---|---|
| `https://findtorontoevents.ca/audit/data/resolved_closed_picks_net.json` | **The row-level ledger to simulate.** Dict: `schema` (`audit.canonical.v1`), `generated_at`, `source`, `counts`, `classes`, `cost_model`, `rows_sha256`, `rows[]` |
| `https://findtorontoevents.ca/audit/data/audit3_ledger.json` | Official cell/class verdicts (`summary.n_proven/n_weak/n_kill/n_insufficient`, `classes[]`, `cells[]`), `generated_at` |
| `https://findtorontoevents.ca/audit/data/strategy_perf_by_class.json` | DB-side per-(class, strategy) tracking (`by_class`, 1,085 cells) — broader population, NOT the canonical net ledger |
| `https://findtorontoevents.ca/audit/data/dashboard_data.json` | 22 MB payload with `picks.recent_closed` including `take_profit`, `stop_loss`, `exit_price` — use it to prove a price-scale corruption |

Row fields in `resolved_closed_picks_net.json`: `id`, `join_key`, `entry_price`, `symbol`, `asset_class`, `direction`, `strategy`, `source_system`, `closed_at`, `exit_reason`, `pnl_gross_pct`, `pnl_net_pct`, `cost_bps`, `won`, `lost`, `pnl_pct`, `status`.

Cost model measured in the file: CRYPTO 9.97 bp, EQUITY/ETF/BOND 5 bp, FOREX 2 bp, COMMODITY/FUTURES 15 bp, MUTUAL_FUND 8 bp (round trip). `pnl_net_pct` already includes it.

Coverage on 2026-12-22 19:15 UTC: 8,457 rows, period 2026-02-17 → 2026-12-22; CRYPTO 6,378 | EQUITY 1,121 | ETF 619 | FOREX 278 | BOND 44 | COMMODITY 12 | FUTURES 5. `rows_sha256 aadd531536e01b16e3f997fb27843baa188d4b67062161c523ee2ca55d7314d4`.

## 2. Clean the ledger

```python
bad = (df.pnl_net_pct > 50) | (df.pnl_net_pct < -30)   # 21 rows on 2026-12-22
df = df[~bad]
```

Why: the ledger has price-scale corrupted rows (entry price wrong by 5-100x): `ETHUSDT entry 59.41 -> exit 1,544.26 (stop 1,522.08)`, `BNBUSDT entry 5.561 -> exit 433.2`, `SOLUSDT entry 1,565.05 -> -96.3%`, `WIFUSDT SHORT entry 0.1142 -> exit 0.8693 = -99.1%`. Measured effect on the published CRYPTO row: PF 1.1156 → 0.8638, sum +1,292.91% → -1,447.55%; 9 positive rows add +3,447.55 %-points and 12 negative rows -707.08. Verify any suspect row by comparing `entry_price` with `take_profit`/`stop_loss`/`exit_price` in `dashboard_data.json` → `picks.recent_closed` (matched by `id`). Every class is negative on sanitized rows.

Parse `closed_at` for ordering only — it mixes two formats:
- `YYYY-MM-DD HH:MM:SS EST` (no tz info; treat as America/New_York wall time, `pd.Timestamp(s[:-4]).tz_localize('America/New_York').tz_convert('UTC')`)
- ISO `2026-12-22T16:25:24Z` / `...+00:00` (UTC)

## 3. Select top-1 / top-3 per class

- Eligibility: `n >= 30` closed trades for that `(asset_class, strategy)` in the sanitized ledger.
- Rank by cumulative net PnL% (`sum(pnl_net_pct)`). Mean-per-trade ranking keeps the same top-3 SET in every class but **flips CRYPTO top-1** to `prediction_market_consensus` (mean +0.7506%, n=79, 9 days) over `momentum_breakout` (mean +0.6283%, n=129); geometric-mean ranking also swaps ETF #3 (`momentum-factor` for `rsi-divergence-scout`). (Corrected 2026-12-22 after peer review: an earlier version of this line claimed mean ranking selects the same sets in every class — that came from a `rank(metric="mean")` bug that re-sorted the output by total.)
- On 2026-12-22:
  - CRYPTO: top1 `momentum_breakout` (n=129, +81.06%), then `prediction_market_consensus` (79, +59.30%), `bb-squeeze-breakout-scout` (33, +4.57%)
  - EQUITY: top1 `donchian-stock-breakout` (48, +84.81%), then `vol-contraction-scout` (70, +56.19%), `Breakout Momentum` (38, +49.69%)
  - ETF: top1 `rs-breakout-scout` (86, +51.01%), then `adx-trend-scout` (46, +12.54%), `rsi-divergence-scout` (57, +1.46%)
  - FOREX: top1 `london-breakout-scout` (64, -5.36%), then `Breakout Momentum` (37, -16.91%), `forex_zscore_200d_fade` (33, -23.20%) — all negative
  - BOND / COMMODITY / FUTURES: no strategy reaches n=30 (max n = 7 / 4 / 5) → INSUFFICIENT_N
- The raw ungated ranking is dominated by tiny-n `consensus` strategies sitting on the corrupted rows (`strong consensus (alpha_engine, kimi)` n=8 +1,010%) — the n>=30 gate is what removes them; under the gate raw and sanitized rankings are identical.

## 4. Simulate

Per bucket `(asset_class, strategy)`:

```python
b = df[(df.asset_class == cls) & (df.strategy == strat)].sort_values("ts")
v0 = initial * weight                      # equal weight across all buckets in the scenario
eq = v0 * np.cumprod(1 + b.pnl_net_pct.values / 100)
```

- Exclusive = one class only (top-1: 1 bucket at 100%; top-3: 3 buckets at 1/3 each).
- Mix = equal weight across all selected buckets in all classes (top-1 × 4 classes = 25% each; top-3 × 4 classes = 12 × 8.33%).
- Daily portfolio equity: index each bucket's equity at its trade dates, `normalize()` to dates, reindex over a daily UTC range starting one day before the first trade, `ffill().fillna(v0)`, sum across buckets.
- Metrics: `final_1000`, `final_5000` (exact 5×), total return, CAGR `(final/initial)**(365/days)-1`, max DD `max(1 - equity/cummax)`, Sharpe `mean(daily returns)/std(daily returns, ddof=1)*sqrt(365)`, PF over trade returns, win rate, best/worst trade, fixed-stake `initial + mean over buckets of sum(pnl_net_pct)`.
- Prepend the day-before point with the initial value so the first day's return is included, otherwise the first trade is silently dropped from Sharpe.

## 5. Measured results (2026-12-22, $1,000 → / $5,000 →)

| Scenario | n | WR | PF | $1,000 → | $5,000 → | Max DD | Sharpe | CAGR |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| CRYPTO top-1 exclusive | 129 | 48.1% | 1.18 | $1,536.84 | $7,684.19 | 82.7% | 1.31 | +140.2% |
| CRYPTO top-3 exclusive | 241 | 53.1% | 1.25 | $1,437.67 | $7,188.36 | 68.5% | 0.98 | +71.0% |
| EQUITY top-1 exclusive | 48 | 56.2% | 1.65 | $1,968.63 | $9,843.14 | 40.8% | 1.54 | +137.4% |
| EQUITY top-3 exclusive | 156 | 53.9% | 1.60 | $1,704.75 | $8,523.74 | 17.3% | 1.99 | +97.5% |
| ETF top-1 exclusive | 86 | 55.8% | 1.62 | $1,605.55 | $8,027.73 | 19.1% | 1.84 | +83.0% |
| ETF top-3 exclusive | 189 | 50.3% | 1.32 | $1,235.98 | $6,179.89 | 9.8% | 1.41 | +30.1% |
| FOREX top-1 exclusive | 64 | 39.1% | 0.67 | $947.19 | $4,735.95 | 7.0% | -2.00 | -12.2% |
| FOREX top-3 exclusive | 134 | 32.1% | 0.35 | $859.66 | $4,298.29 | 14.0% | -3.33 | -17.6% |
| MIX top-1 × 4 classes | 327 | 49.5% | 1.31 | $1,514.55 | $7,572.75 | 56.0% | 0.97 | +66.3% |
| MIX top-3 × 4 classes | 720 | 48.6% | 1.30 | $1,309.51 | $6,547.57 | 35.4% | 0.97 | +39.0% |
| MIX top-1 × 3 positive classes | 263 | 52.1% | 1.33 | $1,703.67 | $8,518.35 | 60.2% | 1.08 | +92.0% |
| MIX top-3 × 3 positive classes | 586 | 52.4% | 1.36 | $1,459.47 | $7,297.33 | 40.3% | 1.14 | +58.9% |
| Whole book, all 8,436 rows sequential | 8,436 | 40.0% | 0.84 | <$0.01 | <$0.01 | 100.0% | 0.50 | — |

Month-end $1,000 path highlights: CRYPTO top-1 peaked at $7,554 on 2026-09-30 and ended at $1,537 on 2026-11-30 (last trade 2026-11-05). EQUITY top-1 peaked ~$2,248 in May and ended $1,969 (2026-12-21). ETF top-1 peaked ~$1,624 in Nov and ended $1,606 (2026-12-10). Mix top-1 peaked at $2,969 on 2026-09-30 and ended $1,515.

## 6. Walk-forward (rank before 2026-10-01, trade 2026-10-01 → 2026-12-22)

Training 4,950 rows, test 3,486 rows. Top-1/top-3 selected on training rows only (n>=30):
- CRYPTO: `momentum_breakout` (train n=96, +232.18%), `bollinger-squeeze`, `unknown`
- EQUITY: `donchian-stock-breakout` (37, +84.51%), `Breakout Momentum`, `rs-breakout-scout`
- ETF: `rs-breakout-scout` (62, +35.17%), `adx-trend-scout`, `rsi-divergence-scout`
- FOREX: `london-breakout-scout` (64, -5.36%), `Breakout Momentum`

| WF scenario | n | $1,000 → | $5,000 → | Return | Max DD | Sharpe |
|---|---:|---:|---:|---:|---:|---:|
| WF CRYPTO top-1 | 33 | $203.44 | $1,017.21 | -79.66% | 81.5% | -7.07 |
| WF CRYPTO top-3 | 205 | $378.92 | $1,894.62 | -62.11% | 63.3% | -4.75 |
| WF EQUITY top-1 | 11 | $985.67 | $4,928.33 | -1.43% | 15.8% | 0.07 |
| WF EQUITY top-3 | 22 | $954.69 | $4,773.44 | -4.53% | 7.9% | -1.09 |
| WF ETF top-1 | 24 | $1,164.61 | $5,823.04 | +16.46% | 8.0% | 2.67 |
| WF ETF top-3 | 55 | $1,032.52 | $5,162.60 | +3.25% | 6.3% | 0.92 |
| WF FOREX top-1 / top-3 | 0 | $1,000.00 | $5,000.00 | 0.00% | 0.0% | n/a |
| WF MIX top-1 | 68 | $838.43 | $4,192.14 | -16.16% | 21.3% | -2.30 |
| WF MIX top-3 | 282 | $827.13 | $4,135.64 | -17.29% | 18.7% | -4.30 |

FOREX's selected strategies had no trades after 2026-10-01. Conclusion: only ETF top-1 stayed positive; the in-sample top-strategy edge does not persist. The audit3 ledger agrees: 52 tested cells → 0 PROVEN, 0 CANDIDATE, 44 WEAK, 8 KILL, 318 INSUFFICIENT_N.

## 7. Pitfalls learned

- **`pd.Series(eq, index=b["ts"].values)` drops the timezone** — `.values` on a tz-aware Series yields naive UTC `datetime64`. Reindexing that against a tz-aware `pd.date_range(..., tz="UTC")` produces all-NaN, `fillna(v0)` then makes every bucket flat and every scenario prints exactly the initial amount ($1,000 → $1,000, Sharpe None). Use `index=pd.DatetimeIndex(b["ts"])` and assert the final value differs from the initial one.
- **`r.mean` on a Series row from `groupby(...).iterrows()` is the pandas method, not the column.** Use `r["mean"]` (same for any column named like a DataFrame/Series method).
- **A `rank(metric=...)` helper must sort the final output by the metric.** Building per-class rankings sorted by `metric` and then re-sorting the combined list by `total` makes every metric return the total ranking, and any "metric robustness" claim built on it is false. Print the top-k for each metric and assert they differ where expected (CRYPTO top-1 under mean) before publishing a sensitivity claim.
- **`browse`/chat-site answer containers differ per site** when harvesting a peer review: DeepSeek `.ds-assistant-message-main-content` (not `.ds-message`, which also holds the reasoning), Qwen `.qwen-markdown`, Inception `div.prose-chat` (last), MiMo all non-empty `.markdown-prose` elements joined. See the `ask4ais` skill.
- **`closed_at` mixes `... EST` and ISO `Z` strings**; parse in one helper and check `ts.min()/ts.max()` before grouping.
- **Keep the output artifacts inside a repo (or another durable path) as soon as they are produced.** Downloaded JSON and venvs under `AppData/Local/hermes/cache/scratch` can disappear mid-session; the report, `results.json` and the input snapshot belong in the committed folder.
- **Do not rank on small n.** The raw top of the CRYPTO table is 8 trades on corrupted rows; the n>=30 gate removes them. Report the gate and the dropped classes explicitly.
- **`$5,000` is not an independent simulation** when fractional sizing is assumed: it is exactly 5× the $1,000 path (ratio 5.0000). Compute it as a column, not a second model, and note that integer-share/lot-minimum rules would change it.

## 8. Committed implementation (reproduce)

`eltonaguiar/PORTFOLIO_AND_SCREENCONTROL` → `02-portfolio-multi-asset/top_strategies_2026-12-22/`:
- `analyze_top_strategies.py` — analysis, writes `results.json`
- `render_report.py` — renders `REPORT.md` from `results.json`
- `REPORT.md` — full findings and appendix of the 21 excluded rows and all 58 eligible strategies
- `results.json` — every number (selections, scenarios, month-end milestones, walk-forward, outliers, sensitivity_scenarios)
- `resolved_closed_picks_net.json` — input snapshot (3.59 MB)
- `PEER_REVIEW.md` — 4-model peer review (DeepSeek, Qwen, Inception Mercury 3, Xiaomi MiMo): consensus, verdicts, optimisations, alternatives, kill tests, claim verification, corrections, freebuff review
- `peer_review_verify.py` — t-stats, trading days, closes/day, metric sensitivity, √252 Sharpe, data flags → `peer_review/verification.json`
- `peer_review_verify_freebuff.py` — rebuilds freebuff's Strategy Hub selections + capital book → `peer_review/freebuff_verification.json`
- `peer_review/` — `prompt_sent.md`, `{deepseek,qwen,inception,mimo}_answer.md`, verification JSONs, freebuff report + COMS note copies

```bash
cd 02-portfolio-multi-asset/top_strategies_2026-12-22
python analyze_top_strategies.py   # needs pandas + numpy
python render_report.py
```

On this Windows host the default `python` (Hermes venv) lacks pandas; use `C:/Users/zerou/AppData/Local/Programs/Python/Python314/python.exe`.

Committed state on 2026-12-22: findings at commit `01d10b8dbd51ebd4a90f278c9828ef564a40864e`, peer review + corrections at `8459a2dc1bc52d98c29b03579019d035bf632545` in `eltonaguiar/PORTFOLIO_AND_SCREENCONTROL`.

## 9. Peer review of this analysis (2026-12-22, 4 external models)

Reviewers: DeepSeek (DeepThink + Smart Search), Qwen (Qwen3.7-Plus), Inception (Mercury 3), Xiaomi MiMo (MiMo-V2.6-Pro), driven in the user's Chrome (`ELTONSMAINCHROME`) via the opencode `browse` CLI; same 12,733-char prompt (`peer_review/prompt_sent.md`). Raw answers: `peer_review/{deepseek,qwen,inception,mimo}_answer.md`; full document: `PEER_REVIEW.md`; verification: `peer_review/verification.json` (from `peer_review_verify.py`).

### Consensus verdict
- In-sample ranking/simulation is selection-biased and is NOT evidence; only walk-forward counts. Only ETF `rs-breakout-scout` is positive OOS (+16.46%, n=24, max DD 8.0%, Sharpe 2.67) → candidate, not proof. FOREX kill.

### Required checks before quoting a dollar result
| Check | Exact value measured on 2026-12-22 |
|---|---|
| Per-trade naive t (hurdle 3.0) | momentum_breakout 0.92; donchian-stock-breakout 1.46; rs-breakout-scout 1.91; bb-squeeze-breakout-scout 0.15; vol-contraction-scout 1.15; Breakout Momentum EQ 1.87; adx-trend-scout 1.12; rsi-divergence-scout 0.05; london-breakout-scout -1.46; Breakout Momentum FX -2.25; forex_zscore_200d_fade -3.07; prediction_market_consensus 3.10 |
| Distinct trading days / closes per day | prediction_market_consensus 9 days, 8.78/day; momentum_breakout 45 days, 0.72/day; donchian 41 days, 0.17/day; rs-breakout 64 days, 0.30/day; MomentumEMA 73 trades on 1 day; penny_stock_picks 81 trades over 3 days |
| √252 Sharpe for EQUITY/ETF (report uses √365) | EQUITY top-1 1.538 → 1.278; EQUITY top-3 1.993 → 1.656; ETF top-1 1.842 → 1.530; ETF top-3 1.410 → 1.171; FOREX top-1 -2.003 → -1.664 |
| Recovery needed from max DD | CRYPTO top-1 82.72% → +478.7%; MIX top-1 56.03% → +127.4%; EQUITY top-1 40.81% → +68.9%; MIX top-3 35.40% → +54.8% |
| Best-trade dependence | bb-squeeze sum +4.57% → -8.13% without best (+12.70%); rsi-divergence +1.46% → -6.81% without best (+8.27%); donchian best +19.49% = 23.0% of sum (the +37.44% trade is EQUITY `smart_money_accumulation`, not donchian) |
| Ranking by mean (after bug fix) | CRYPTO top-1 = prediction_market_consensus: $1,000 → $1,773.31 (+77.33%, max DD 11.32%, Sharpe 9.30, only 9 days / 79 trades); MIX top-1 by mean $1,573.67 (+57.37%, max DD 19.13%, Sharpe 1.92); EQUITY/ETF/FOREX top-1 unchanged |
| Data flags | MomentumEMA n=73, WR 0.0%, mean -2.10%, all 2026-12-22; penny_stock_picks n=81, WR 7.4%, mean -12.04%, 2026-12-16..22; `unknown` n=276, WR 29.3%, mean -0.79% |

### Optimisation thresholds the reviewers converge on
- In-sample t >= 3.0 (entry-date clustered), OOS t >= 1.65; Deflated Sharpe > 0.95 with N = all trials; PBO <= 0.10 (CSCV S=16); White Reality Check / Hansen SPA p < 0.05; lower 95% confidence bound of mean > 0.
- Eligibility: >= 30 distinct entry dates AND >= 30 distinct trading days, >= 20 independent events, >= 6 months history, >= 5 trades in prior 3 months; >= 12 months OOS or >= 30 OOS trades.
- Stationary block bootstrap (10 trading days or 20 trades, 10,000 resamples): 95% CI lower bound of CAGR > 0; report CI for Sharpe and max DD.
- Daily OHLC mark-to-market max drawdown; max DD < 25%; √252 for EQUITY/ETF, √365 for CRYPTO, √260 FOREX; subtract risk-free rate.
- Concurrency-aware sizing (1/k per open leg or cap = 1); vol targeting 10-15% annualised per strategy; caps 20% per strategy / 25% crypto; pairwise correlation < 0.7; effective n >= 3.
- Cost stress 0.5x/1x/2x and 2x/3x; next-open fills; slippage max(5bp, 0.1xATR); breakeven cost >= 2x modelled.
- Benchmark alpha vs SPY/BTC/ETF-momentum/random-entry with t > 2; positive in >= 2 of 3 vol regimes; kill if no trades in 60 days.

### Research-backed alternatives (names web-verified 2026-12-22)
TSMOM (Moskowitz, Ooi & Pedersen 2012 JFE 104:228-250), XSMOM (Jegadeesh & Titman 1993 JF 48:65-91; Asness, Moskowitz & Pedersen 2013 JF 68:929-985), vol-managed overlay (Moreira & Muir 2017 JF 72:1611-1644; Barroso & Santa-Clara 2015 JFE 116:111-120), 52-week-high momentum (George & Hwang 2004 JF 59(5):2145-2176), 10-month SMA tactical timing (Faber 2007 JWM; Hurst, Ooi & Pedersen 2017 JPM 44(1)), QMJ (Asness, Frazzini & Pedersen 2019 RAST 24:34-112), low-volatility (Ang, Hodrick, Xing & Zhang 2006 JF 61:259-299), pairs (Gatev, Goetzmann & Rouwenhorst 2006 RFS 19:797-827), FX carry (Lustig, Roussanov & Verdelhan 2011 RFS 24:3731-3777; Menkhoff et al. 2012 JF 67; Koijen, Moskowitz, Pedersen & Vrugt 2018 JFE 127:197-225), FX momentum (Menkhoff, Sarno, Schmeling & Schrimpf 2012 JFE 106(3):660-684), market intraday momentum (Gao, Han, Li & Zhou 2018 JFE 129(2):394-414), crypto factor models (Liu & Tsyvinski 2021 RFS 34:2689-2727; Liu, Tsyvinski & Wu 2022 JF 77:1133-1177), commodity momentum (Erb & Harvey 2006 FAJ; Miffre & Rallis 2007 JBF 31:1863-1886). Measure candidates on raw OHLCV bars, not on the ledger's own picks (semi-circular).

### Per-class kill tests (cheapest)
- CRYPTO: OOS t-test n>=30, mean>0, t>=1.65 → FAILED (n=33, -79.66%) → kill. (Inception: next 40 picks fixed $100, pass if mean>0 and t>=1.3, kill if any trade <= -25%; Qwen: train H1 / test H2, pass if OOS PF>1.1 and WR within ±10% of IS; MiMo: vol-matched alpha vs BTC <= 0.)
- EQUITY: replay 2010-2025 bars, pass if annualised alpha vs SPY > 0 with t>=2 and max DD < 35%; else next 30 picks mean > +0.5% and PF > 1.2. Cost stress 2.5x (5→12.5bp): pass if net > 0 and PF > 1.15. Forward 60 days/30 trades: kill if PF<1.0 at 2x costs or max DD>20% (MiMo).
- ETF: replay 2010-2025 or next 50 picks: pass if OOS mean > +0.2% and PF > 1.1 with t>=1.5; DSR > 0 over >= 6 ETF strategies; 3-fold rolling WF (120d train / 20d test) kill if any fold PF<1.0 or aggregate OOS t<1.5. Current OOS +16.46% n=24 = candidate only.
- FOREX: kill now (all negative, zero OOS trades).

## 10. Reviewing freebuff's sibling report (Strategy Hub ledger, 10 classes)

Report: `updates/2026-12-22-top-strategy-portfolio-sim.md` (gx10; committed as `02-portfolio-multi-asset/top_strategies_2026-12-22_buffy/REPORT.md` with `simulate.py`, `results.json`); COMS `notes/2026-12-22/freebuff-buffy-top-strategy-portfolio-sim-1940Z`. Source: Strategy Hub (`docs/strategy_hub/strategies_hub.json` generated_at 2026-12-22T12:39:39Z, `strategies.json`, `all_trades.json`; 296 strategies; 107,069 trades total; 22,588 in window 2024-01-01..2026-12-22). Method reconstructed: eligible = active status, not buyhold, n_closed_trades >= 20, not IMPLAUSIBLE; rank by leaderboard `excess_pct` when the class is present (BOND, COMMODITY, CRYPTO, EQUITY, ETF, FUTURES, MEMECOIN), else `strategies.json` `excess_ann_pct_per_year` (FOREX, OPTIONS, PENNY); trades entry >= 2024-01-01 and exit <= 2026-12-22, **tier == BACKTEST**; capital book = per day equal weight over open legs, net% / holding days per leg, strategy = mean over its open legs, class = mean over its selected strategies, global = mean over 10 classes, compounded daily. Verification: `peer_review_verify_freebuff.py --hub-dir <dir>` → `peer_review/freebuff_verification.json`.

### Reproduced exactly (all 20 per-class finals + 4 global line-ups)
| Line-up | Freebuff | Recomputed |
|---|---:|---:|
| Top 1 per class (equal class weight) | $1,793 | $1,793.28 (maxDD -10.59%, CAGR 21.69%, monthly Sharpe 1.319, 739 trades) |
| Top 3 per class | $1,470 | $1,469.63 (-8.22%, 13.81%, 1.250, 1,929 trades) |
| 50/50 blend | $1,624 | $1,623.83 (-9.19%, 1.312) |
| Top 3 equal per strategy (29 sleeves) | $1,456 | $1,455.59 (-6.31%, 1.201) |

### Findings on freebuff's report
- **Undocumented `tier == "BACKTEST"` filter.** Their MEMECOIN top-3 count is 163; the window has 164 trades if PAPER_FORWARD is included (HERMES-N05 2026-11-28..2026-12-05, -19.356%). With it: MEMECOIN top-3 $1,769.82, global top-3 $1,460.17 (-8.82% max DD).
- **Same in-sample selection problem, no walk-forward section.** Selection and simulation use the same 2024-2026 window, and the leaderboard `excess_pct` is computed on each strategy's own longer lookback window, not the 2024-2026 window.
- **No buy-and-hold comparator for the global mixes.** Over 2024-01-01 → 2026-12-22 (yfinance): SPY +59.38% (CAGR 16.99%), QQQ +68.39% (19.18%), BTC-USD +2.93% (0.98%), TLT -7.41%, DOGE-USD -47.37%. Top-1 mix +79.3% beats SPY; top-3 +47.0% trails SPY.
- **Thin buckets:** BOND top-1 BD-CREDIT-SPREAD-V2 17 window trades, sum +0.3%; BOND_TLT_TREND 3 window trades; FOREX top-1 HERMES-02 86 trades only since 2025-09-12; PENNY only 2 strategies (so "top-3" = 2 sleeves, they note); OPTIONS is short-VXX contango carry.
- **The n >= 20 gate is on total trades**, not window trades or distinct trading days; equal weight across 10 classes makes max DD look small (-10.6%) partly because 6 of 10 classes are thin/negative (BOND +0.3%, CRYPTO -10.4% top-1); linear accrual of net% over holding days smooths daily returns and understates drawdown vs mark-to-market (they note it).
- **Verified good:** the 3 IMPLAUSIBLE CRYPTO rows were excluded (CRYPTO_BB_BREAKOUT 401.6%, R3-MIMO 344.4%, HERMES-N02 255.7%); 0/10 money-ready matches Strategy Hub `money_ready=false`; report and COMS note match.
- **Why the two reports differ:** different universe (Strategy Hub 296 strategies / 22,588 window trades vs audit3 canonical 8,457 picks), different period (2024-2026 vs 2026-02..12), different ranking (annualised excess return vs cumulative net PnL%), different capital model (daily equal-weight open legs vs 100% sequential per bucket).
