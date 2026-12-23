# Data provenance gates

Before any edge claim, prove the dataset contains the history you think it does.
A large table is not a long history, and row counts are the cheapest thing to
inflate. Run all six gates before you compute a single pnl statistic.

This applies to every dataset in an audit — the live picks ledger *and* any
"backtests" table offered as a deeper history. A backtests table is the single
most common false escape from an insufficient-history verdict, because it is
large, it is real, and it usually covers the same short window as the ledger.

## Rule 1 — Resolve first, then count

A row with no outcome carries no information about edge. Partition by status and
keep only resolved states before any aggregate:

```sql
SELECT status, COUNT(*) FROM <table> GROUP BY status ORDER BY 2 DESC;
```

Expect a dominant unresolved bucket. If `OPEN` / `PENDING` / NULL-pnl is the
majority, every full-table average is measuring mostly nothing. Filter explicitly
with a status whitelist rather than `status <> 'OPEN'`, because the vocabulary is
usually inconsistent — the same state appears under several spellings
(`WON` and `WIN`, `LOST` and `LOSS`, plus `closed` / `expired` / `TP_HIT` /
`SL_HIT`). Enumerate the real values from the query above and whitelist all of
the resolved ones; a `<>` filter silently drops the aliases you did not notice.

## Rule 2 — MIN/MAX(timestamp) is not a history span

```sql
-- MISLEADING on its own
SELECT MIN(entry_time), MAX(entry_time) FROM <table>;
```

The extremes are routinely set by the unresolved rows. A table can report a
multi-year span while every resolved observation sits inside a few recent months.
Never quote this span as "N years of history"; quote the span of **resolved** rows.

## Rule 3 — Profile by year AND by month

A single `GROUP BY YEAR` hides the most common pathology: one month carrying the
bulk of the sample. Do both levels, and read the share of the largest bucket:

```sql
SELECT YEAR(entry_time) y, COUNT(*) n FROM <table>
 WHERE status IN (<resolved list>) GROUP BY y ORDER BY y;

SELECT DATE_FORMAT(entry_time,'%Y-%m') ym, COUNT(*) n FROM <table>
 WHERE status IN (<resolved list>) GROUP BY ym ORDER BY ym;
```

Red flags, each disqualifying a "deep history" claim:

- Consecutive **missing years** between the extremes (no rows at all in a
  calendar year that falls inside the advertised span).
- A single month holding a large majority of resolved rows.
- Every analytic class/group having zero resolved rows before the most recent
  period — that means the "history" exists only for one class.
- Pre-period counts in the hundreds against post-period counts in the millions.

State the real number: "N resolved observations, X% of them inside M months, with
the largest single month at Y%" beats "six years of data" every time.

## Rule 4 — Check the trailing edge

Compare the newest resolved row against the current date. A table that stops
months ago cannot validate anything about now, and a stale dataset is strictly
worse than a shorter live one for forward tracking. Rank candidate datasets by
`(recency of newest resolved row, resolved count, span)`, not by raw row count or
advertised span. When a large historical table turns out to be staler than the
live ledger, the ledger is the better dataset — say so plainly instead of running
the "deeper" analysis.

## Rule 5 — `information_schema.table_rows` is an estimate

InnoDB reports a sampled row count. Confirm with `SELECT COUNT(*)` before quoting
a total; the two can differ by millions. Quote the counted number and say which
one you used.

## Rule 6 — Batch on the primary key when the filter column is unindexed

Timeout errors (`Lock wait timeout`, `Lost connection during query`, error 2013)
on date-bucketed aggregates usually mean a full scan of an unindexed column, not
a broken server. Check `SHOW INDEX FROM <table>` first. If the date column is not
indexed, walk the integer primary key in fixed-size ranges and merge the partial
aggregates in Python:

```python
lo, hi = MIN(id), MAX(id)          # both indexed
for a in range(lo, hi, BATCH):
    rows = query("SELECT DATE(ts) d, symbol, SUM(pnl), COUNT(*) "
                 "FROM t WHERE id BETWEEN %s AND %s AND status IN (...)"
                 "GROUP BY d, symbol", (a, a+BATCH-1))
    # merge weighted by COUNT(*): a group can straddle two batches, so never
    # average the partial averages together
```

Shared-hosting MySQL can also fail these with `OS errno 28 - No space left on
device` writing `/tmp/MY*` temp tables. That is a transient temp-space burst from
concurrent load on the shared host, not a query defect: retry the batch, and
distinguish it from a real timeout by whether small queries still succeed.

## Gate checklist (all must pass before an edge test)

1. Status partitioned; unresolved excluded by whitelist.
2. Span quoted from resolved rows only.
3. Year profile shows no missing interior years.
4. Largest month is not a majority of the sample.
5. Newest resolved row is recent enough for the question.
6. Counted total, not `table_rows`.

Failing any of these is a **dataset-depth finding**, not a strategy verdict.
Report it as such — do not downgrade it to "inconclusive" and do not let it be
mistaken for evidence that the strategies fail.
