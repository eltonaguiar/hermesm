# Backtest DB integrity — check before quoting any metric

Applies whenever metrics come from a run-summary table (`bt_backtest_runs_latest`) or a
trade table (`bt_backtest_trades`, tens of millions of rows). Every failure below produces a
*confident, well-formatted, wrong* number, so run the checks before any number reaches a
report, a meta file, or a promotion decision.

## 1. Strategies are stored under DISPLAY names, not file stems

A stem lookup returns zero rows and the honest-looking conclusion is "no backtest data".
Both can be true at once:

| file stem | real `strategy` value |
|---|---|
| `fib_rsi_divergence` | `Fib RSI Divergence` |
| `irb_hoffman` | `IRB Hoffman` (plus `HoffmanIRBRelaxedStrategy`, `HoffmanMultiConfirmStrategy`, …) |
| `leap_concentrated_rr` | `Leap - Concentrated R:R` |

Rule: **a zero is a claim about the query.** Before recording "not runnable / no data",
re-probe with a fragment and list what actually exists:

```sql
select distinct strategy from bt_backtest_runs_latest where strategy like '%leap%';
```

Then fix the lookup. A stem→display-name map is worth building once for the whole repo;
without it every "unbacktested" count is inflated by name mismatches.

## 2. `profit_factor` stores a 999.999 sentinel — it cannot be aggregated

Rows with no losing trades carry `999.9990`; real values sit in the same column (`0.0`,
`0.0580`, `0.3690`). Any mean/weighted-mean of that column is an artefact: one measured
"PF 272.84" was exactly the average of a sentinel with real ratios.

Correct PF comes from trade-level gross profit / gross loss:

```sql
select sum(case when pnl_pct>0 then pnl_pct else 0 end) as gp,
       sum(case when pnl_pct<0 then -pnl_pct else 0 end) as gl
from (select distinct symbol,direction,entry_time,exit_time,entry_price,exit_price,pnl_pct
      from bt_backtest_trades where strategy = %s) t;
-- pf = gp/gl; gl = 0 means PF is undefined, not infinite-and-impressive
```

Report `PF = undefined (no losing trades)` rather than printing INF or 999.

## 3. Aggregate returns by COMPOUNDING, never by averaging

Averaging per-row `total_return` is the single most common overstatement. Measured:
`IRB Hoffman` averaged to −2.30%; compounded it was **−6.50%**. Compound:

```python
ret = 1.0
for r in rows: ret *= 1 + float(r.total_return)/100
compounded_pct = (ret-1)*100
```

Weights: `win_rate` is trade-weighted (`sum(wins)/sum(trades)`), never a mean of per-row
rates — rows with 1 trade would otherwise count as much as rows with 300.

## 4. The trade table has no run provenance and ~5x duplication

Measured on `bt_backtest_trades` (33.8M rows):

| strategy | raw rows | distinct trades | distinct `backtest_run_id` |
|---|---|---|---|
| Fib RSI Divergence | 41 | 8 | 0 |
| IRB Hoffman | 146 | 19 | 0 |
| Leap - Concentrated R:R | 92 | 18 | 0 |

`backtest_run_id` is NULL for every sampled row, so a trade cannot be traced to a run, and
`entry_time` is NULL for many rows (one symbol held 11 rows with 1 distinct entry_time).
Worse, "distinct" rows are often identical in P/L: all 8 Fib trades carried `pnl_pct =
-3.6220`, so `sum(pnl_pct)` equalled one trade — i.e. one trade copied across
symbols/directions.

Mandatory pre-check on any strategy:

```sql
select count(*),
       count(distinct symbol,direction,entry_time,exit_time,entry_price,exit_price,pnl_pct),
       count(distinct backtest_run_id)
from bt_backtest_trades where strategy = %s;
```

If `raw > distinct`, do not quote win rate, PF, or `n` from that table. Say "rows exceed
distinct trades by Nx; n is unknown until the ETL is fixed". A dedupe pass changes conclusions
qualitatively: one 146-row sample collapsed to 19 trades with 7 wins (PF 7.42) — an attractive
number that is not evidence at n=19, before the duplication itself is explained.

## 5. Sample floors are not negotiable

House floor observed in this estate: `n >= 30`, `DSR >= 0.95`, `PBO <= 0.10`. Anything below
it stays `awaiting_backtest` even when the metrics are real and positive — record the numbers
(so `total_trades: 0` is no longer a lie) and add the reason. Never promote on n=1/2/11.

## 6. Reporting shape

For each strategy report: DB display name, raw rows, distinct trades, n, wins, win rate,
compounded return, PF (or "undefined"), and a status. Keep a `sample_warning` field rather
than silently emitting the numbers, and state the SQL you ran so the next reader can re-run it.
