# Pick-ledger tracking and cohort filter studies

Covers two jobs: paper-tracking a published picks feed, and testing whether filters (volume, market cap, sector) improve a closed-pick ledger.

## Track live picks with dual entry

Schema that works:

```sql
picks(id PK, symbol, asset_class, direction, strategy, entry_price, paper_entry,
      take_profit, stop_loss, opened_at, source, status, closed_at, exit_reason, exit_price)
snapshots(ts, id, price, pnl_pct, pnl_pick_pct, mfe_pct, mae_pct, PRIMARY KEY(ts,id))
```

- `entry_price` = the pick's published entry. `paper_entry` = market price when first tracked. Report **since-pick** (entry_price basis) and **since-track** (paper_entry basis) separately; they answer different questions.
- Why dual entry: entering at market while keeping published TP/SL closed 3 of 9 picks on the first tick because price had already crossed a level since publication. Neither close was a real trade.
- Validate brackets against the CURRENT price and direction: `LONG: sl < price < tp`, `SHORT: tp < price < sl`. If not, store NULL TP/SL and track P&L only. Geometry against the stored entry is not enough - a SHORT with TP above entry passes an entry-relative check while the market already sits below TP.
- Only enter non-crypto picks while the market is open (zoneinfo `America/New_York`, weekday 09:30-16:00); crypto is 24/7. Queue closed-market picks and enter at the next open.
- Prices: Binance `/api/v3/ticker/price?symbol=` for crypto, Yahoo `v8/finance/chart` for equities/ETFs/futures/FX, Binance as fallback.
- Profit factor guard: `pf = sum(wins)/abs(sum(losses)) if losses and abs(sum(losses)) > 1e-12 else inf`. Fresh entries have P&L ~0; a sum of tiny float losses can be 0 and raises `ZeroDivisionError`.
- Cron: script-only (`no_agent`) jobs cannot deliver to `inbox` (there is no run session to file into); use `origin` or `local`. Keep stdout EMPTY when nothing happened - empty stdout sends nothing - and append the full report to a log file every tick.

## Attribute capture

- One Binance `/api/v3/ticker/24hr` call returns every symbol's `quoteVolume`; do not loop per symbol.
- CoinGecko `/coins/markets?vs_currency=usd&per_page=250&page=N` (3 pages = top 750) maps symbol -> market cap. Strip the `USDT`/`USDC`/`BUSD`/... suffix to the base symbol first.
- Equities: Yahoo chart meta for price/volume; `yfinance` `fast_info.market_cap` plus `info` sector/industry. These are slow and rate-limited - cache with `fetched_at` and refresh daily, and cap how many new equities are fetched per run.

## Cohort filter study on a closed ledger

1. **Check `pnl_pct` units before aggregating.** If the median is -2.0 and the min -5.15, it is PERCENT, not a fraction. Mixing units turns a 2% loss into 200%.
2. Join per-symbol attributes by symbol, then compute per cohort: n, mean, median, win rate, PF. Require n>=20 before reading a cohort.
3. Compare each cohort's mean to the baseline. A raw scanner ledger is usually negative overall, so a cohort is interesting for its DELTA, not its absolute level.
4. Current attributes are a proxy, not point-in-time: today's volume/market cap is not what it was at entry. Label the output as a proxy study and do not promote it to evidence.
5. Exclude outcome-defined cohorts (`TP_HIT`/`SL_HIT`) from "which filter improves results" - they are tautological.
6. Test filters for lift; never assume a "quality" filter helps. In one 2,277-row crypto-heavy ledger, `volume > 1M` made results WORSE than low/unknown volume, the 1B-10B market-cap bucket was the worst cohort, and one high-frequency strategy accounted for most of the losses - dropping it was the single biggest lift. Direction was the largest lever (SHORT positive, LONG negative).
7. State the caveats with the table: overlapping picks, small-n cohorts, current-attribute proxy, and no cost model unless the ledger already embeds one.
