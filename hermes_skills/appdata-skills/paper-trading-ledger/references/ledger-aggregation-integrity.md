# Ledger aggregation integrity

Depth for aggregate questions over a multi-million-row trade ledger stored in MySQL. Read this when a
number is about to be quoted as "the strategy's average", "the win rate" or "statistically significant".

## The four checks, with the queries

### 1. Recompute pnl from prices

Stored pnl columns are not trustworthy across a whole table. Measured on a 39M-row ledger: 5.0% of priced
rows carried pnl multiplied by 100 relative to the rest, inside the same strategy. Two real rows:

```
BNBUSDT LONG  438.70000 -> 441.77857143   actual +0.7017%   stored  70.1749
XRPUSDT LONG    0.75030 ->   0.74190000   actual -1.1167%   stored  -1.1167
```

```sql
SET @sign := "CASE WHEN direction IN ('LONG','BUY') THEN 1 ELSE -1 END";
-- per pair:
SELECT COUNT(*) n,
       SUM(entry_price>0 AND exit_price>0) n_priced,
       SUM(entry_price>0 AND exit_price>0 AND ABS(calc) > 100) n_outlier,
       AVG(calc) mean_pnl, STDDEV_SAMP(calc) sd
FROM (SELECT *, ((exit_price/entry_price)-1)*100*@sign AS calc
      FROM trades WHERE strategy=%s AND asset_class=%s) t
WHERE entry_price>0 AND exit_price>0;
```

Cross-check the stored column against the recomputed one with Pearson r rather than eyeballing: r near
0.2 means the stored column is unusable as a whole, r near 0.99 restricted to plausible rows means only a
discrete subset is broken. Report which subset was excluded.

### 2. Deduplicate

```sql
-- identity of one trade
MD5(CONCAT_WS('|', symbol, direction,
              UNIX_TIMESTAMP(entry_time), ROUND(exit_price, 8)))

SELECT COUNT(*) n, COUNT(DISTINCT <key>) n_uniq FROM trades WHERE ...;

-- statistics over distinct trades, not rows
SELECT COUNT(*), AVG(im), STDDEV_SAMP(im) FROM (
  SELECT MAX(pnl) im FROM trades WHERE ... GROUP BY <key>) g;
```

`dup_factor = n_priced / n_uniq` belongs in the output. A pair duplicated 1,000x with a uniform
mean is harmless for the mean and fatal for every count-based claim — standard error shrinks with
sqrt(n), so a t-stat built on rows is inflated by the square root of the duplication.

### 3. Guard plausibility

A plausible single-trade bound (100% for spot crypto, tighter for FX) also catches the class of defect where
a resolver writes the wrong instrument's price into a row. Keep three columns beside every aggregate:
`n_priced`, `n_outlier`, and the guard value actually used, so a future reader can tell whether a number was
filtered and by how much.

### 4. Cluster before testing significance

```sql
SELECT COUNT(*) n_days, AVG(m) mean_day, STDDEV_SAMP(m) sd_day FROM (
  SELECT DATE(entry_time) d, symbol, AVG(pnl) m FROM trades
  WHERE ... AND ABS(pnl) <= 100
  GROUP BY DATE(entry_time), symbol) g;
-- t_day = mean_day / (sd_day / sqrt(n_days))
```

Report `t per trade`, `t per day`, `days` and `symbols` together. Calibration from one 39M-row run: 18 of
25 net-positive strategies kept t>2 after clustering, so clustering is not guaranteed to kill a leader —
what it does reliably is expose whether the leader is a broad sample or a single instrument in a single
quarter.

## Rollup table shape that worked

One row per `(strategy, asset_class)`, binary collation on the key columns:

```sql
strategy VARCHAR(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL,
asset_class VARCHAR(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL,
n_priced BIGINT, n_outlier BIGINT, n_uniq BIGINT, dup_factor DECIMAL(10,4),
mean_calc DECIMAL(14,6), std_calc DECIMAL(14,6), sharpe_pt DECIMAL(12,6),
net_10bps DECIMAL(14,6),   -- mean minus the round-turn cost assumption
 t_stat DECIMAL(12,4),
PRIMARY KEY (strategy, asset_class)
```

**Use `utf8mb4_bin` for any identifier that can differ only by case.** The default `utf8mb4_0900_ai_ci`
collation folds `KIMI_signal_tracker` and `kimi_signal_tracker` into one primary key, which surfaces as
`Duplicate entry ... for key PRIMARY` while the two rows are genuinely distinct strategies (49,338 vs 23
rows). If the writer's own `ALTER TABLE ... MODIFY` omits the charset, it silently reverts the column to the
table default on every run — spell out `CHARACTER SET utf8mb4 COLLATE utf8mb4_bin` in the DDL *and* the
ALTER.

## Chunking a table too large for one scan

- Walk `id` windows (`WHERE id >= lo AND id < hi`) rather than `LIMIT/OFFSET`; offsets re-read the prefix.
- ~2M ids per window kept each aggregate under the host's ~120s read timeout; 20 windows covered 39M rows.
- Accumulate partial aggregates in Python keyed by the grouping tuple, then write once at the end — one
  INSERT per window re-locks the destination for no reason.
- Open a fresh destination connection per write phase; a connection left idle through a 4-minute scan is
  dropped and the first write after it fails.
