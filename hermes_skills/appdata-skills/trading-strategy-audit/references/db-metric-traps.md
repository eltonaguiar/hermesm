# DB metric traps: empty, duplicated, and sentinel

When the numbers come from a backtest DATABASE rather than a fresh run, three traps produce confident wrong
answers. Each was measured, and each one flips a verdict on its own.

## 1. A lookup by file stem returns nothing — the DB stores display names

Code lives in snake_case files (`fib_rsi_divergence.py`, `leap_concentrated_rr.py`); the runs table stores
human labels (`Fib RSI Divergence`, `IRB Hoffman`, `Leap - Concentrated R:R`). A query by stem returns **0 rows**,
which reads as "never backtested" when the data is right there.

```sql
select distinct strategy from <runs_table> where strategy like '%hoffman%';
```

- Run the LIKE probe BEFORE writing "no data". Build a stem → display-name map once and reuse it.
- Two or more candidates = AMBIGUOUS, not a match. Report the candidates instead of picking one.
- A strategy absent from both the runs table and the trades table is the only honest NOT_RUNNABLE.

## 2. `profit_factor` carries a sentinel, so it cannot be averaged

Rows store `999.999` (or `999`) to mean "no losing trades". A column mixing `999.999`, `0.0`, `0.058` and `0.369`
averages to a number like **272.84** for a strategy whose compounded return is **negative** — a ratio that cannot
exist. The arithmetic is right; the input is not a ratio.

- Recompute at trade level: `PF = sum(pnl where pnl>0) / abs(sum(pnl where pnl<0))`.
- With no losing trades report `PF = INF / undefined`, never a large finite number.
- Do not average per-row returns either — compound them (`prod(1+r)-1`). Averaging row returns understates a
  multi-row loss (measured: −2.30% averaged vs **−6.50%** compounded) and overstates a multi-row gain.

## 3. The trade table is duplicated and often has no run provenance

Before quoting any win rate or PF:

```sql
select count(*) as rows_,
       count(distinct symbol, direction, entry_time, exit_time, entry_price, exit_price, pnl_pct) as distinct_,
       count(distinct backtest_run_id) as runs_,
       sum(entry_time is null) as null_entry_time
from <trades_table> where strategy = '<display name>';
```

Measured on one estate: 41 rows → **8** distinct trades, 146 → **19**, 92 → **18**, and `backtest_run_id` was NULL
for **every** row. The telling detail: all "distinct" rows carried the identical `pnl_pct` (every Fib trade exactly
−3.6220) and their sum equalled a single trade — one trade copied across symbols, not eight trades.

- Quote `rows` and `distinct` together, and compute every metric on the distinct set.
- NULL run ids mean the rows cannot be traced to a run: say so rather than citing them as evidence.
- Sample size counts DISTINCT trades. A 30-trade floor applies to trades, not rows — 146 duplicated rows are 19
  trades, which is not promotable.
- Identical `pnl_pct` across many rows, or `min(pnl_pct) == max(pnl_pct)`, is a duplication signature: stop and
  dedupe before reporting anything.

## 4. The eligibility flag is 0 everywhere because the writer never wrote it

A gate that admits only `forward_test_only` rows over a table where **0 of 28,724** resolved rows carry the flag
reports an empty eligible set. That is not a market result: producers set the flag on every pick, but the upsert's
INSERT column list omitted it, so the column stayed at its default. The verdict was structurally empty no matter
what the strategies did.

- Diff the gate's WHERE clause against the writer's column list before concluding anything from a zero count.
- Check the sibling fields for the same omission: a resolved-rows upsert that writes `resolver_version` but not the
  eligibility flag is the usual shape.
- Cross-check `status` against `resolution_method`: stop-hit rows marked WON at a positive return, or take-profit
  rows marked LOST at a negative one, mean the two columns come from different code paths.

## 5. A quarantine applied in one loader is not a quarantine

A retroactive backfill cohort (`resolver_version LIKE 'backfill%'`, NULL `resolved_at`) can be excluded in the PF
registry while the verdict engine reads the same table unfiltered - often mitigated by a single hand-patched
strategy name, which hides one known artifact and leaves the class unnamed.

```sql
-- measure the contamination, then re-derive each class headline both ways
select count(*) resolved,
       sum(resolved_at is null or resolver_version like 'backfill%') contaminated
from at_pick_outcomes where status in ('WON','LOST');
```

- Grep every consumer of the table (`git grep -l <table> -- '*.py'`) and require the same predicate in each.
- Report ALL versus CLEAN per class; the change is not one-directional (measured: one class 2.03 → 1.02, another
  0.85 → 1.52), so neither improvement nor collapse may be assumed from the aggregate.
- If the label is absent from the dashboard payload, the fix belongs at the writers and consumers (MySQL
  plumbing), not in a downstream view - add a cohort there only when the field actually reaches it.
- Clean sample size is the next limit: after quarantine, count rows per class and say plainly which classes can no
  longer reach an n floor at all.

## 6. A win rate near 100% with a round mean is a take-profit cap

Group the return column by `resolution_method` and print n, win rate, mean, min and max. Measured: take-profit
rows at 99.7% WR / +3.078% mean, stop rows at 0.0% / -1.867%, and top strategies showing 95-100% WR with a mean
pinned to exactly 2.500% - the bracket, not skill. Rank strategies only after this table exists.

## 7. Prove the pinning test fails on the pre-fix code

When you add a regression test for any of the above, stash the fix, run the test, and restore: a test that passes
both ways documents nothing. Mocking the DB layer (fake connection/cursor capturing the executed SQL and its
parameters) is the cheapest honest test, and asserting on the captured parameter tuple catches a column that was
added to the SQL text but never bound.

## 8. A peer's published audit table is a claim about a table, not a table

When another agent (or model) pastes per-class numbers, verify in this order and stop at the first failure - the
direction of the conclusion usually survives while the per-class figures do not, and saying exactly that is the
honest report.

1. **Reproduce the group counts before reading any ratio.** Exact per-class row counts mean it really queried the
table. Counts that do not match mean a different table, a different filter, or a fabricated query - ask which,
and do not proceed on the guess.
2. **Reconstruct each metric's denominator.** A "win rate" that is `WON / all rows` is censored by the unresolved
bucket: on one outcome table where ~46% of rows were `EXPIRED`, the same class read **31.8%** as-all-rows and
**40.0%** on decided rows, and neither equals the capped-excluded WR. Print all three and name which one is quoted.
3. **Check the status vocabulary before believing a 0% WR.** A class showing 0.0% across hundreds of rows almost
never means every trade lost; it means that table names the outcomes differently (`CLOSED`, `ABANDONED`) or
stores the result in another column. Read `GROUP BY status` first.
4. **Bound the pnl column before quoting any mean.** Uncapped rows produced class means of **+3,010%** and
**+141%** beside a plausible **-1.22%** for the same table. Truncate at a declared physical bound, report the
clipped fraction, and treat any mean computed on the raw column as unreadable.
5. **Enumerate the forked stores.** There is rarely one table: `SHOW TABLES LIKE '%<name>%'` typically returns the
base table plus a `_v2` and dated `_bak_` copies, with different row counts and different `MAX(resolved_at)`.
Compare count and freshness for each, state which is canonical (the fresher one), and say which one the peer's
numbers came from - a verdict computed on a stale fork is not wrong arithmetic, it is a different dataset.
6. Only then restate the peer's conclusion. If the headline holds but the per-class table was built on a censored
denominator, a status mismatch or an uncapped column, say the conclusion stands and the figures should not be
used as evidence.

## Reporting rule

State the sample as `n=<distinct trades>`, name the table and the query, and resolve both the name mapping and the
duplicate ratio before a metric is allowed to support a verdict. A number whose provenance is a NULL run id is a
lead, not evidence.
