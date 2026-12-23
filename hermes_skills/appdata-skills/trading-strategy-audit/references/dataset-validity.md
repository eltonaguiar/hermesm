# Dataset validity: proving a table is the history it appears to be

Before any statistical work, settle whether the table actually contains the history you are about
to describe it as having. Row count and `MIN`/`MAX` of a date column both answer a different
question than the one being asked, and each fails in a direction that flatters the dataset.

Measured on one production backtest table: 32.7M rows, `MIN(entry_time)` in 2020, `MAX` in 2026 —
which reads as six years of coverage. It held **one five-month window**. 89.5% of the rows were
`OPEN` with `NULL` pnl, and 99.3% of the *resolved* rows sat in 2026-01..2026-05, with 78% of all
of them in a single month. No 2024, no 2025, and the newest data was six months stale.

---

## 1. Row count is not history

A table grows in two ways that look identical from `COUNT(*)`: new observations, and rows that
were inserted and never moved to a terminal state. The second kind is not a sample — it has no
outcome, so it contributes to no statistic you can use.

```sql
SELECT status, COUNT(*) n,
       SUM(pnl_pct IS NULL) null_pnl,
       MIN(pnl_pct) mn, MAX(pnl_pct) mx
  FROM <table>
 GROUP BY status ORDER BY n DESC;
```

Report **resolved** rows (`status` in a terminal set, pnl non-NULL), not total rows. A table that is
90% `OPEN` is a queue, not a track record. Quote both numbers side by side so the ratio is visible
rather than buried.

## 2. `MIN`/`MAX` on the date column is computed on rows you did not filter

The span is almost always widened by the rows that matter least. Unresolved positions can carry a
recent `MAX` while every usable observation is older, or an old `MIN` from a single import artefact.
The headline span therefore describes the table's *insert* history, not its *outcome* history.

Compute the span over the resolved set only, and compute it per year rather than as two endpoints:

```sql
SELECT YEAR(<date_col>) y, COUNT(*) resolved, COUNT(DISTINCT <date_col>) days
  FROM <table>
 WHERE status IN ('WON','LOST','CLOSED','EXPIRED')   -- the terminal set for this schema
   AND pnl_pct IS NOT NULL
 GROUP BY y ORDER BY y;
```

**A hole in the year list is the finding.** Years with zero resolved rows are not "sparse" — they
are absent, and any claim of "N years of history" that spans them is false. Measured: the six-year
claim reduced to 2020 6,570 · 2021 630 · 2022 450 · 2023 650, then nothing until 2026 — under 8,300
rows across four years, against 3.4M in one five-month window.

## 3. Month granularity exposes a single-cluster sample

Yearly counts can still look evenly spread when they hide one dominant month. Run the month split
on the resolved set before designing any test that assumes many independent periods:

```sql
SELECT DATE_FORMAT(<date_col>,'%Y-%m') m, COUNT(*) n
  FROM <table>
 WHERE status IN (...) AND pnl_pct IS NOT NULL
 GROUP BY m ORDER BY m;
```

Measured: 01 → 1,700 · 02 → 57,742 · 03 → 591,598 · **04 → 2,665,132 (78%)** · 05 → 83,055. A
sample that is three-quarters one month cannot show persistence, because persistence is defined
across periods. At most it is a high-power cross-sectional sample — say that, and do not let it
borrow the authority of a multi-year test.

## 4. Per-group coverage, not just the total

A healthy total can conceal classes that began existing only recently. Cross-tab the terminal set
against the grouping variable you intend to report on:

```sql
SELECT <group>, MIN(YEAR(<date_col>)) first_year, COUNT(*) n
  FROM <table> WHERE status IN (...) AND pnl_pct IS NOT NULL
 GROUP BY <group> ORDER BY n DESC;
```

Measured: of seven asset classes, five had **zero** resolved rows before 2026 while the total looked
robust. A per-class verdict published on that data would have been a 2026-only statement dressed as
a long-run result. Check coverage per group or the weakest group inherits the strongest group's
sample size.

## 5. Freshness is a separate question from length

Both must be stated. A table can hold a long span that ended months ago, which is worse than a short
recent one for anything forward-looking.

```sql
SELECT MAX(<date_col>) newest_resolved, NOW() server_now, DATEDIFF(NOW(), MAX(<date_col>)) days_stale
  FROM <table> WHERE status IN (...) AND pnl_pct IS NOT NULL;
```

Measured: newest resolved row was six months behind the server clock — so the system's apparent
output had stopped half a year earlier, which is far more important than the row count.

## 6. Compare candidate datasets explicitly before committing to one

When two tables could both answer the question, tabulate span, resolved count, freshness and
coverage per group, then pick on evidence. Measured outcome: a 32.7M-row "six-year" table lost to a
smaller live ledger that was both **longer-reaching and fresher** — the small table won because the
large one was 78% one month and six months stale. The instinct to choose the bigger table is what
this comparison exists to override.

## 7. What to do when the span is short

The honest verdict is **INSUFFICIENT HISTORY**, stated with the number (`0.78 years against a 5-year
minimum`), not a verdict borrowed from a neighbouring dataset and not a longer test run on the same
rows. Cancel the planned multi-year analysis rather than execute it on data that cannot support it —
running it produces a confident-looking artefact whose only real content is the sample defect.

Also resist the reverse error: a large resolved count inside one month is a reason to describe the
sample precisely, not a reason to call the dataset worthless. Both the "six years of proof" and the
"34 million trades" phrasings were wrong for the same underlying reason, and the correction is a
measured sentence about what the table actually contains.

## 8. Raw OHLCV CSV panels: future timestamps and phantom spikes are the normal state

Downloaded multi-asset OHLCV CSVs (Yahoo-style per-ticker dumps) routinely arrive with rows that
are not market history: timestamps beyond today (2030/2031 rows in a 2026 export), single-day
"returns" of 50–15,000% from split/NaN-anchor fills, and identical bad dates across many symbols.
Three cheap gates catch nearly all of it before a backtest touches the panel:

1. **Drop any timestamp after the current date.** Future rows are usually garbage appends or
   synthetic seed rows; keeping them silently extends the "history" into a period that cannot have
   traded.
2. **Compute returns only where both the previous close and the current close exist and are
   positive.** A NaN previous close produces a phantom +200–2,000% single-day move; require both
   anchors before accepting the return. This alone removes the bulk of the spike count.
3. **Reject any |daily return| > 50% as a bad tick** (splits, bad fills) unless the asset is a
   known multi-bagger on that exact date — for equities/ETFs a >50% daily move is a data error,
   not a market event. Flag, don't silently delete, so the spike count is reported.

Also scan for the **shared-date corruption signature**: the same calendar day spiking in ten or
more symbols (e.g. 2007-05-07, 2007-01-18 appearing in a dozen tickers) is a corrupted block in
the vendor export, not coordinated market news. A real cross-sectional move shows up in a handful
of correlated names; a bad row shows up in everything at once.

After cleaning, **restrict the backtest universe to symbols with full common-window coverage**
rather than padding missing days. An inner-joined panel is only as deep as its shallowest symbol,
and a panel where 15 of 37 symbols have full coverage but the rest start years later should be cut
to the full-coverage subset — equal-weight averaging over a sparse matrix quietly changes the
universe every period. Report the surviving row count and the cleaning gates beside any result.

**A full-sample t-stat that is strongly positive while the OOS window is strongly negative is a
legitimate finding** (the effect died in the recent period — e.g. momentum underperforming
2021–2026) and is not a license to re-tune the lookback until OOS turns positive. State it as-is;
it is the honest answer and matches a "0 of N money-ready" program state.
