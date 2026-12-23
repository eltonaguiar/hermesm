# Pick-ledger metric integrity

How to compute performance from a live pick ledger without publishing a number that is wrong in
your favour. Every rule here came from a published figure that had to be retracted.

## 1. De-duplicate before computing anything

Scanners re-emit the same pick on a schedule. In one 24h window of a single table, **78,412
"resolved" rows collapsed to 2,846 unique picks — 96.4% re-emission.** Row counts therefore
inflate win rates, sample sizes and pipeline volume all at once.

Dedupe key = the pick's own identity, not its id and not a timestamp:

```sql
-- unique pick
GROUP BY symbol, direction, entry_price, take_profit, stop_loss, source_system
```

Check whether a `dedup_hash` column exists first — if it does, group by that instead. Report the
duplication share alongside the result; it is itself a finding about the writer.

## 2. A status label is not a number

Resolution columns are commonly `NOT NULL DEFAULT 0`, so an unresolved pick is stored as a flat
0.00% and looks like a genuine break-even. Before averaging:

- treat `pnl = 0` as *missing*, not as zero return;
- state how many resolved rows carry a usable number (`pnl IS NOT NULL AND pnl <> 0`) and give
  that share next to the mean;
- rank/mean on the cleaned set; report the median too — a positive mean carried by a right tail
  with a negative median is the normal shape of a losing system.

## 3. Backfilling PnL: only from a boundary the writer actually observed

When `exit_reason` says the take-profit or stop was hit, the realised return is the boundary
distance from entry:

```
LONG  WON  -> (take_profit - entry) / entry * 100
LONG  LOST -> (stop_loss  - entry) / entry * 100
SHORT WON  -> (entry - take_profit) / entry * 100
SHORT LOST -> (entry - stop_loss) / entry * 100
```

Guards that make it defensible:

- `exit_reason IN ('TP_HIT','TP','SL_HIT','SL')` **only** — a time exit does not imply the boundary
  was reached, and treating it as a win is exactly the `EXPIRED -> WON` inflation;
- entry, take-profit and stop all present, entry > 0;
- coherent sides (LONG `stop < entry < tp`; SHORT `tp < entry < stop`) — quantify the rows that
  fail this instead of silently dropping them;
- sign check (WON computes positive, LOST negative) and `|pnl| <= 50`; print the skip counts.
- **Validate the formula empirically before trusting it**: run it against rows that already carry a
  real number and report mean absolute error plus the share within 0.5pp. Measured on ~26k such
  rows: MAE 0.004pp, 99.9% within 0.5pp, with SHORT wins the outlier (~0.65pp, small n).
- Keep a per-row audit trail (id, old, new, method) and commit it. If the run's own log is lost,
  reconstruct it with the same predicate plus a 4dp equality check, and require the recovered count
  to match the dry-run plan exactly — that match is the proof the apply wrote only what it planned.

## 4. SQL that survives a huge live table

Measured on a 76M-row table being written ~2.2k rows/min:

- **Date predicates time out; id predicates do not.** `WHERE created_at >= NOW() - INTERVAL 1 DAY`
  on an unindexed column hits error **3024** (max statement time). Ids are monotonic with time, so
  binary-search the boundary (probe `created_at` at `id = mid` ~30 times) or take `MAX(id) - N` when
  the write rate is known (~150k ids ≈ 1h at that rate).
- **A big UPDATE deadlocks under live writes** — error **1205** lock wait timeout, and an
  uncommitted 14k-row transaction rolls back *silently* (your audit table stays empty). Set
  `SET SESSION innodb_lock_wait_timeout=4`, commit **per row/batch**, retry on 1205, count rows left
  locked, and print totals — "applied 0" must be visible, never assumed success.
- **`LIMIT/OFFSET (SELECT ...)` is rejected outright.** Compute the median in the client after
  pulling the deduped rows (cheap — thousands, not millions) or use `ROW_NUMBER()`.
- Set `SET SESSION max_execution_time` deliberately and treat 3024 as "reshape the query", not
  "the DB is down".

## 5. Publishing procedure

1. Build **where the credentials live** (a staging copy plus a small `--repo` argument), never by
   exporting the DB password into a shell that logs it.
2. Copy the generated JSON/HTML artefacts back to the clean clone and commit from there.
3. Push, then **poll the live URL for the new `generated_at` and the section marker** before
   reporting success; 1–3 minutes of CDN lag is normal, a missing marker is a failure.
4. Say on the page what the data cannot support: rows with no TP/SL at all, incoherent stops,
   duplication share, resolved rows carrying no number. A number without its denominator is the
   defect being fixed.
