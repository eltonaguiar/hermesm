# Profitability of picks the pipeline already wrote

When a strategy has an emitter writing rows into production (`trading_picks`, `at_signal_outcomes`),
the first profitability question is answered from that table — not from a fresh backtest or a
rehearsal. Rows already landed are the population the user means when they say "our picks".

## The five numbers that decide viability

Query by `source_system` **and** `strategy`, so you measure one emitter rather than the whole book.

```sql
SELECT COUNT(*) closed_n,
       SUM(pnl_pct > 0) wins, SUM(pnl_pct <= 0) losses,
       ROUND(100.0*SUM(pnl_pct>0)/COUNT(*),1) win_rate_pct,
       ROUND(AVG(pnl_pct),3) avg_pnl, ROUND(SUM(pnl_pct),2) total_pnl
FROM trading_picks
WHERE strategy='<name>' AND pnl_pct IS NOT NULL
  AND status IN ('TP_HIT','SL_HIT','LOST','TIME_EXIT','EXPIRED');
```

Then derive both of these — reporting a win rate alone invites the wrong fix:

- **expectancy** = `win_rate*avg_win − (1−win_rate)*avg_loss`
- **breakeven win rate** = `avg_loss / (avg_win + avg_loss)`

A 1.15 payoff ratio needs **46.6%** wins. An emitter running 14.3% at +4.48% wins / −3.90% losses
is negative by construction (−2.70% per trade). Without the breakeven number the reader concludes
"bad entries, tune the signal"; with it, the exits are obviously the cause.

Report `SUM(pnl_pct)` as "sum of per-trade percentages, not a compounded return", and never present
it as a portfolio figure — position sizing differs per row.

## Segment by recency, then read the exit reasons

A lifetime win rate can hide a broken present: the same emitter showed 14.3% lifetime but **0 wins in
63 trades over the last 30 days** across all four of its strategies. If several sibling strategies
of one family are simultaneously at zero, that is a mechanism failure, not variance.

```sql
SELECT strategy, COUNT(*) n, ROUND(100.0*SUM(pnl_pct>0)/COUNT(*),1) win_rate,
       ROUND(AVG(pnl_pct),3) avg_pnl
FROM trading_picks
WHERE created_at >= NOW() - INTERVAL 30 DAY AND pnl_pct IS NOT NULL
GROUP BY strategy HAVING n >= 10 ORDER BY avg_pnl DESC;
```

Then read `exit_reason` on closed rows. When nearly every closure is `stop` **and** the emitter's own
logic is "stop checked first, no take-profit", the outcome distribution is a hard left wall against a
time-capped right tail: the win rate is a property of the exit rule, not evidence about the entries.
Name that before proposing a signal change — the cheap fix is a symmetric take-profit and a wider
stop, not different entries.

## Admission filters can make a strategy unmeasurable

A consumer that counts only `status IN ('TP_HIT','SL_HIT')` cannot count a strategy whose spec has no
take-profit: it accrues stop-outs only, i.e. **only losers**. Writing rows to satisfy such a cohort to
turn a watchdog green fabricates a biased sample that will "prove" a false negative.

Check the consumer's `WHERE` clause before believing "0 forward rows" means the producer is broken,
and when producer output and consumer filter structurally disagree, report the conflict and change the
admission rule or the strategy spec — never the data.

## Status labels drift — say which meaning you are using

After a bulk relabel (`closed` → hit/lost by `pnl_pct` sign), `TP_HIT` means "profitable close", not
"a take-profit level was touched". State the definition in the report; a reader who assumes real TP
events will mis-size the result.

## Reading a production schema without a DB client

When the database is reachable only from CI, add a throwaway `workflow_dispatch` workflow that prints
`information_schema.COLUMNS`, the index list, and a few `GROUP BY` counts, dispatch it, read the job
log, then delete the file in the same session. Two rules learned the hard way:

- **Never trust a schema from an analysis doc.** A six-month-old doc listed `strategy_name`,
  `entry_time`, `result`; the live table had `strategy`, `opened_at`, `outcome` plus an `intrabar_*`
  family. Confirm against `information_schema` before writing any INSERT.
- **Reserved words break aliases.** `SELECT ... ROUND(exit_price,4) exit` is a MySQL syntax error;
  `exit_px` is not. One bad alias kills the whole report midway, after you have already printed the
  numbers you needed — order the queries so the critical ones run first.
