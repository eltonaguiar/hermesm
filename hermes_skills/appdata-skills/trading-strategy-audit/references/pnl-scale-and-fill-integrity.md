# PnL scale and fill integrity

Run these checks **before** ranking strategies or publishing any expectancy figure. Each one, ignored,
produces a confident number that is wrong.

## 1. `pnl_pct` may be stored in two units, 100× apart

Never assume the column's scale from its name. Derive it per strategy from the prices, which cannot lie:

```python
r = (exit_price - entry_price) / entry_price          # flip sign for SHORT
scale = median(pnl_pct / r)                          # per strategy
# scale ~1   -> pnl is a FRACTION; multiply by 100 for percent
# scale ~100 -> pnl is already PERCENT
```

Real example from one book: `luxalgo_confluence` stored `2.7705` for a +2.771% move (percent) while
`vt_equity_two_day_rsi_reversal` stored `0.03170` for a +3.172% move (fraction). Half the strategies
there write fractions and half write percents, so a raw `AVG(pnl_pct)` across strategies compares
numbers two orders of magnitude apart.

Rule: normalise to one unit at analysis time, and **report the per-strategy scale you detected** so the
finding is falsifiable. The durable fix is a writer-side CHECK constraint, not a reader-side guess.

## 2. Zero-PnL rows are not outcomes

Count rows whose `pnl_pct` is exactly 0 and break them out by `exit_reason`. In one book 30.1% of
"resolved" rows were exactly 0.00%, produced by `FORCE_CLOSED_TOXIC` and
`RESOLVE_FAILED_MAX_RETRIES`. Left in, they drag win rate toward 50% and dilute expectancy toward zero —
and they flatter a strategy whose real losses happen to be unresolvable.

Exclude them explicitly and state the excluded count. A strategy's true denominator is *resolved with a
real price*, not `status IN ('WON','LOST','CLOSED')`.

## 3. Replay fills are synthetic — detect them by barrier equality

A resolver that replays prices writes the exit **at the barrier level**, not at a traded price:

```sql
SUM(ABS(exit_price - take_profit) <= ABS(take_profit) * 0.000001) / COUNT(*)  -- exact-TP share
```

- Near 0% on TP hits ⇒ exits are real market prices; the win/loss is genuine (though still possibly a
  regime artifact).
- Materially non-zero (observed 42.9% on `TP_HIT_REPLAY`) ⇒ fills assume zero slippage **and** assume TP
  touched before SL within the same bar. Treat that expectancy as gross and optimistic; it is an upper
  bound, not an estimate.

Distinguish the two before calling anything an edge — the same table can hold both.

## 4. Resolution rate gates the whole claim

`resolved_with_real_pnl / total_picks` per strategy. One book resolved 519 of 4,567 picks (11%) with
2,542 still OPEN and 1,490 force-closed: the measured set is not the population, so the expectancy is
unfalsifiable regardless of its confidence interval. Below roughly 30% resolution, report "cannot be
measured yet" instead of a number, and name re-resolution as the prerequisite.

Also check resolution *recency*: a book that resolved ~1,000 rows/month and then 42 in a week has a dead
resolver, and every "recent performance" figure is stale by construction.

## 5. Statistical gates that survive this data

For each candidate report: `n`, win rate, **mean, median, 5%-trimmed mean**, bootstrap 95% CI lower
bound, and worst trade. Edge requires CI-LB > 0 **and** median > 0 **and** trimmed mean > 0 — a positive
mean with a negative median is a tail, not an edge (observed: mean +11.04% vs median +1.04%, worst
−94.7%). Require per-month sign stability and per-symbol consistency before believing it.

Single-symbol, single-regime results are artifacts by construction: 98.6% win rate at exactly 2:1 R:R
over 140 trades **on one ticker** is a trend that ran, not a strategy. Say so plainly.

"No measurable edge yet" is a legitimate and valuable finding when these checks fail. Lead with the
integrity evidence rather than ranking noise, and name the fix (normalise writer, exclude zero rows,
re-resolve with slippage) as the prerequisite work.

## 6. Stored PnL vs price-recomputed PnL can disagree in SIGN — that is a measurement failure, not an edge (or a loss)

Always compute expectancy twice: once off the stored `pnl_pct`, once off `(exit-entry)/entry`
(± SHORT). If the two readings point opposite directions, the ledger cannot support *either* claim and
the verdict is **measurement failure attributable to the data pipeline**, not "proven loser" and not
"proven edge." Measured on a 15,233-row closed EQUITY dump: stored-pnl deduped n=930 gave mean −0.763% /
PF 0.620 / t=−4.89 ("loses") while price-recomputed deduped n=925 gave mean +0.378% / PF 1.133 / t=+0.37
("flat"). Publishing only the first reading would have shipped a false "proven negative" — the honest
sentence was "the `pnl_pct` field is corrupted (fraction units on one strategy + systematic drift on the
regime_* families); the population is flat at best, and the deliverable is a data fix, not a strategy
call." The tell to run first: recompute per strategy and diff the two means; a large per-strategy gap
(regime_mild_bear stored +0.537% vs recomputed +1.629%) flags the field before any aggregate reading.

## 7. Duplicate re-logs make de-duplication a degree of freedom that flips the verdict

Positions get re-inserted under identical `(symbol, entry, tp, sl, exit, strategy)` — one AAPL trade was
logged **30×**. This is not cosmetic: whether you dedupe changes the answer, because the duplicated rows
concentrate in a particular outcome. Measured: deduping by price-signature removed 254 of 1,184 decided
rows, and the removed copies had mean −3.884% / WR 27.9% while the survivors were positive — so naive
dedupe *moved the aggregate toward the winners* and a different dedupe policy would move it the other
way. Rules: (a) report the duplicate count and the removed-rows' own mean/WR beside the deduped stat, so
the reader sees the degree of freedom; (b) quote BOTH raw and deduped aggregates rather than the one that
flatters; (c) a strategy whose entire positive result rides on which copy you keep is not a survivor —
mark it forward-only at best. Heavy re-logging is itself a data-quality finding worth surfacing above any
strategy verdict.

## Querying the estate remotely

Credentials and the DB live on the Linux box; drive it without ever printing a secret or fighting shell
quoting.

- **Base64 the script, never inline it in a quoted ssh argument.** A heredoc passed inside `ssh '...'`
  loses every `'` in the payload — `WHERE status='RESOLVED'` arrived as `status=RESOLVED` and MySQL
  answered `1054 Unknown column 'RESOLVED'`. Encode locally, `echo <b64> | base64 -d > /tmp/x.py`
  remotely, then run it.
- **Take credentials from the path that already works** — the cron/tool invocation that successfully
  queried the DB minutes earlier names the user and the password line-matching regex. Do not
  reverse-engineer a credentials notes file by structure: an adjacent `user:`/`pass:` pair belongs to a
  different database, and brute-forcing pairs risks a host/auth lockout. Stop after a couple of failures
  and find the working path instead.
- **Never print a credentials file, not even "masked".** Ad-hoc `sed` masking misses unlabelled lines and
  leaks values into the transcript. Print only label + `len=` and, at most, a character-class shape.
- **Cast `Decimal` to `float` before any statistics** — `pymysql` returns `Decimal` and
  `Decimal / float` raises `TypeError` mid-analysis.
- Set `SET SESSION max_execution_time` and keep a `read_timeout`; unindexed scans on a multi-million row
  table drop the connection (`2013 Lost connection`) rather than returning slowly, so bound every query
  and prefer indexed columns (`signal_timestamp`, `status`) over `entry_time`/`created_at`.
- SSH host aliases differ from `hostname`: try `<name>.local` with the account that owns the repo dir
  before concluding the box is unreachable.
