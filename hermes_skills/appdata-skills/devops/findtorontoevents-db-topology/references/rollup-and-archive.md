# Rolling a 57 GB MySQL estate into a tens-of-MB archive

Applies to `ejaguiar1_stocks` (mysql.50webs.com) and its siblings. Goal: a rebuildable archive in
`ejaguiar1_backups` (and optionally a GitHub repo) that answers "what did we try, and how did it do".

## 1. Measure before designing

```sql
-- inventory: rows + bytes, no scan
SELECT table_name, IFNULL(table_rows,0), IFNULL(data_length,0), IFNULL(index_length,0)
FROM information_schema.tables WHERE table_schema = DATABASE();

-- approximate distinct counts for indexed columns, instant
SELECT table_name, index_name, column_name, IFNULL(cardinality,0)
FROM information_schema.statistics WHERE table_schema = DATABASE();

-- date span without a full scan (works on any table with a PK)
SELECT created_at FROM t ORDER BY id ASC  LIMIT 1;
SELECT created_at FROM t ORDER BY id DESC LIMIT 1;
```

Watch for `Decimal`/`datetime` leaking into `json.dump` — cast explicitly or pass `default=str`.

`statistics.cardinality` is an index estimate and can be wildly stale: it reported 19,011 distinct
`strategy` values where the real chunked `GROUP BY strategy, asset_class` found 1,192. Quote it only as
"at most about N"; get any number you will publish from an actual aggregate.

Check the destination before designing into it: `ejaguiar1_backups` already contains 467 tables /
~33.7 GB, among them `stocks__bt_backtest_trades` — a ~30.7 GB copy of the giant table frozen at an
earlier date. Compare its max id / max timestamp against the live table before assuming it is current,
and leave dropping it to the owner.

## 2. Budget the host's query time

Measured on mysql.50webs.com (MySQL 8.4.7, shared host):

| Work | Rows | Time |
|---|---|---|
| `COUNT(*) + AVG(pnl_pct)` over an id range | 2.0M | ~9 s |
| `GROUP BY strategy` over an id range | 2.0M | ~7 s |
| unbounded `GROUP BY` over the whole table | ~27–39M (estimate vs measured) | killed at ~120 s (`InterfaceError 2013`) |

The 27.2M figure for `bt_backtest_trades` is `information_schema`'s estimate; the chunked aggregate
summed to **39.2M** rows, so row counts from the catalog are a rough budget only — never a number to
report or to size a run from.

So: chunk on the primary key, e.g. `WHERE id BETWEEN ? AND ?` in 1–2M row slices, and upsert each
slice's aggregate into the target table. Keep every statement bounded.

## 3. Target shape

- `strategy_stats(strategy, asset_class, n, wins, sum_pnl, avg_pnl, first_entry, last_exit, ...)`
- `strategy_monthly(strategy, ym, n, wins, sum_pnl, avg_pnl)`
- `run_index(backtest_run_id, n, strategies, symbols, sum_pnl, span)`
- `open_positions` — current unresolved/ACTIVE picks only
- `table_inventory(table_name, rows, mb, captured_at)` — provenance for what the archive replaced

All InnoDB / utf8mb4, natural PK on `(strategy, asset_class)` or `(strategy, ym)` so re-running is an
`INSERT ... ON DUPLICATE KEY UPDATE`, never a duplicate.

## 4. Two-connection write pattern

Cross-database `INSERT ... SELECT` is denied, so:

1. connect as `ejaguiar1_stocks`, run the chunked aggregate, `fetchall()` the slice (small);
2. connect as `ejaguiar1_backups`, upsert those rows with `executemany`.

Nothing larger than the aggregate ever leaves the host, so the 57 GB size stops mattering.

**Connection lifecycle.** The scan is minutes long and the server's idle timeout is shorter, so a
connection opened before the scan is dead when the write begins (`OperationalError: MySQL Connection not
available`). Open the destination connection inside each write function, ping the source with
`reconnect=True` every fifth chunk, and persist the aggregate to JSON straight after the scan so a failed
write can be retried without recomputing:

```python
def write_stats(agg):
    dst = conn(DST)          # fresh; never reuse the pre-scan handle
    ...
agg = load_agg() or build_strategy_stats(src)
save_agg(agg)                # retry costs seconds, not minutes
write_stats(agg)
```

**Make the cache atomic and self-healing, or one crash becomes a permanent failure.** A dump interrupted
mid-write leaves a truncated JSON file that the next run cannot parse, so the retry dies before touching
the database. Write to `CACHE + '.tmp'` and `os.replace()` it into place, and make `load_agg()` swallow a
parse error as a *cache miss* (`unlink` and rebuild) instead of raising. Serialise datetimes with
`default=str` on the way out, and normalise them back (`x.strftime(...)` if it has the attribute) before
binding them to a `DATETIME` column.

## 5. Verification

- row count in the archive == distinct (strategy, asset_class) pairs seen in the source;
- `SUM(n)` across archive rows == source row count for the same table (catches dropped chunks);
- re-run a chunk and confirm the archive is unchanged (idempotency);
- spot-check one strategy's sum_pnl against a direct bounded query on the source.

## 6. What the archive measured, and how to read it

The strategy + monthly + inventory rollup for the whole 57.3 GB database lands at roughly 600 KB
(~1.2k `(strategy, asset_class)` rows, ~1k `(strategy, month, asset_class)` rows, 477 inventory rows) —
four orders of magnitude smaller than the source, which is the argument for rolling up rather than
replicating.

Reading it correctly is the part that goes wrong:

- **Resolved share first.** Sum `n_trades` and `n_resolved` across all rows: if only ~12% resolved, a
  "win rate" over `n_trades` is meaningless and one over `n_resolved` is a minority sample. State both
  numbers before interpreting anything.
- **Bucket by sample size, not by PF.** Sorted by `n_resolved` the list shows the strategies that actually
  traded; sorted by `profit_factor` the top is groups holding a few hundred trades — 100+ strategies at
  90–100% win rate shared only ~13.5k resolved trades between them.
- **Separate three populations.** Dead (0 resolved, often half the rows), catastrophic (large n, PF far
  below 1, cumulative pnl deeply negative), and plausible (large n, PF near or above 1, before costs).
  Only the third deserves a price-level check against real bars, and none of them is a verdict until that
  check is done.
