# Rolling up the trading ledger: what the numbers actually mean

Measured against `ejaguiar1_stocks.bt_backtest_trades` on 2026-12-22. This is the methodology
record for `rb_*` tables in `ejaguiar1_backups`, and the list of traps that make a naive
strategy leaderboard wrong.

## The table is not what the catalog says

- `information_schema.TABLE_ROWS` claimed 27.2M rows. A real count of the id buckets gives
  **39.2M** — 30% low. Never size a scan from the estimate.
- Only **11.6%** of rows are resolved (`pnl_pct IS NOT NULL`): 4.53M of 39.2M.
- **572 strategies have zero resolved rows**, holding **19.2M rows** — roughly half the table.
  In a 2M-row slice, only **18%** of rows had both `entry_price>0` and `exit_price>0`, so most
  rows cannot be price-verified at all.

## The bug that invalidates the obvious metric

`pnl_pct` is **inconsistently scaled**. Two real rows:

| symbol | direction | entry | exit | true move | stored `pnl_pct` |
|---|---|---|---|---|---|
| BNBUSDT | LONG | 438.7000 | 441.77857143 | +0.7017% | 70.1749 |
| XRPUSDT | LONG | 0.7503 | 0.7419 | −1.1167% | −1.1167 |

Over 40 recent rows of one strategy the ratio stored/true had **median 1.000 and mean 35.65**,
with **35% at exactly 100×**; across a 2M-row slice it was 1.0%. So the column mixes percent and
percent×100, sometimes within the same strategy and week.

Consequences:

- **Averages and sums are wrong by up to 100×** and are not comparable across strategies.
- **Profit factor is also wrong**, because gains and losses can be in different units — a
  strategy whose winners are stored ×100 and losers ×1 gets a fantasy PF.
- Any leaderboard built on `pnl_pct` alone is unusable. This is why the v1 rollup's headline
  numbers (e.g. "avg +16.9%/trade") were retracted.

### The fix

Recompute from prices, never trust the column:

```sql
((exit_price/entry_price) - 1) * 100 * CASE WHEN direction IN ('LONG','BUY') THEN 1 ELSE -1 END
```

`rb_v2_*` uses that expression, reports `n_priced` (how many rows it could verify) and
`n_scale_anomaly` (rows where the stored value is ~100× the price-implied one, 95–105 band), and
keeps `sum_pnl_raw` only so the two can be compared.

## Rules for publishing a strategy number

1. **Never publish `avg_pnl` or `sum_pnl` from `pnl_pct`.** Use the price-implied value, and say
   which one it is.
2. **Never publish a win rate over all rows.** The denominator is `n_resolved` (or better
   `n_priced`), never `COUNT(*)`. A NULL pnl is "unknown", not a loss.
3. **Show the sample beside the number.** With 253 strategies over 500 resolved trades and 572
   with zero, a PF without `n` invites the small-sample mistake: 106 strategies showed 90–100%
   win rates on **13,471 resolved trades between them** — noise, not edge.
4. **Profit factor needs both sides in the same unit** (see above) and needs costs modelled
   before it means anything; a gross PF of 1.28 on 1.7M trades is not a tradable edge.
5. **Deduplicate before counting.** Duplicate rows exist: same symbol, direction, entry_time,
   exit_price and pnl repeated dozens of times. Counts and win rates inflate accordingly.
6. **Treat anything unverifiable as unverified**, and carry that label into the table rather
   than dropping the rows silently (82% of one slice had no usable prices).

## What is worth keeping from 57 GB

- Per (strategy, asset_class) and per (strategy, month): n_resolved, n_priced, wins over priced,
  price-implied sum/avg, gain and loss sums, PF, first/last trade. That is a few hundred KB.
- An inventory of the 477 tables with row estimates.
- A record of the anomalies themselves: how many rows were 100×, how many unpriceable.

## Chunking, because the host kills long scans

A full-table `GROUP BY` over 27M+ rows dies at ~120 s (`2013 Lost connection`). Walk the primary
key in 2M-row windows and merge partials in the client; each window takes ~9 s and a lost
connection costs one window, not the run. Sum gains and losses across windows so PF stays exact
rather than averaging averages.
