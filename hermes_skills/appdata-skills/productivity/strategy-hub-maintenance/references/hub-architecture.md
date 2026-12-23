# Hub architecture & files (fte repo)

## Generator entry points (`tools/strategy_hub.py`)
- `benchmark_vs_spy(s)` — vintage-cohort compounding over the row's own trade window; returns `{benchmark, window, strat_ann_pct, bench_ann_pct, excess_ann_pct, verdict, ann_method}`.
- `last_closed_trade(s)`, `staleness_days(s)` — staleness chip on the page.
- **Key-family fallback (both functions)**: trade rows may stamp `entry_ts`/`exit_ts` (native), or `entry_date`/`exit_date`, or `entry_utc`/`exit_utc`. Read all three families in order (`_ts` → `_date` → `_utc`) and use the first that parses. A ts-only read silently drops date/utc-keyed rows → no benchmark, no staleness. The fallback is what recovers rows like BOND_TLT_TREND (date-keyed) and the 6 utc-keyed rows.
- `spy_series()` — cache priority: `data/cache/hub_scan/SPY_1d.csv` (full history 1993→present) → `data/cache/live_daily/SPY.csv` → `data/research_cache/SPY.csv`. A 2021-only cache copy previously deflated every benchmark.

## Cron chain
- `tools/cron_explore_strategies.py`: refreshes caches (yfinance/FRED/Binance), measures registry rules, runs parameter sweeps, validates candidates, then step 6 executes `python tools/strategy_hub.py`.
- `.github/workflows/strategy-exploration.yml` commits the result as 'chore: strategy exploration … [skip ci]'. This is the clobber source — it runs from its own checkout and regenerates the hub regardless of what PRs merged.

## Key outputs (docs/strategy_hub/)
- `strategies_hub.json` — machine source of truth; `strategies.html`, `strategies.json`, `drilldown_v4.html`, `strategies_enhanced.html` — rendered pages; `all_trades.{csv,json}`, `trade_log.csv` — trade aggregates; `submissions/*.json` — inputs.

## Repo relationships
- fte repo = source of record. Review repo `antigravity_review_Nov192026` serves the public Pages site (flat-at-root), manually synced — `tools/sync_hub_to_review_repo.py` when explicitly approved. Per-class baselines (BTC/GLD/TLT/FOREX zero) are proposed, not yet applied.

## Deployed-copy freshness fingerprint (check before trusting the public page)
- The review-repo hub is a MANUAL mirror and goes stale after every hub regen on fte main. A fresh deployed copy carries `ann_method` stamps on every benchmark row and matches main's anchors; a stale one has 0 stamps and pre-P1/fallback-less values.
- Fast probe: fetch deployed `strategies_hub.json`, count rows with `benchmark.ann_method` present (expect == rows with a benchmark), and spot-check anchors (HERMES-N07 must read 8.6 LAGS, not 3.6 BEATS). If stamps are 0, the deployed site is showing obsolete verdicts — sync before attributing anything to it.
- Do not use the deployed copy as the source of truth for any analysis; fte main is authoritative.

## Anchor values (recompute after regen)
- HERMES-N07: 8.6 LAGS (window 1993-02-04..2026-12-04)
- PC-09: 11.9 LAGS
- BOND_TLT_TREND: 8.7 LAGS (date-keyed recovery)
- ETF-SWEEP-1: 9.0 BEATS, NAV drawdown ≈ 86% (strategy drawdown 1.15)
