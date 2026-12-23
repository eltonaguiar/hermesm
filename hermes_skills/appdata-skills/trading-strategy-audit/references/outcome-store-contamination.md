# Outcome-store contamination: what to quarantine before any metric is believable

For any pick/outcome table that feeds a verdict (WR, PF, DSR, money-ready labels),
the numbers are only as honest as the row population. Run these checks in order
before quoting a per-class figure.

## 1. The flag the gate reads may never be written

A gate that filters on a column is silent when the column is never populated:
every row fails the filter and the result looks like "no qualifying strategies"
rather than "the producer never wrote the flag".

- Read the INSERT/UPSERT that writes the table and check the column list against
the columns the gate reads. A flag present on the pick dict in producers is still
lost if the writer's column list omits it.
- Measure the column's distribution. An all-zero / all-NULL deciding flag means
the gate is **structural**, not selective - the verdict says nothing about edge.
- Fix the writer (carry the flag 1/0 and refresh it on duplicate key) before
  reinterpreting any verdict that depends on it.

## 2. Quarantine the retroactive-backfill cohort, then compare

Rows resolved by a backfill pass were never validated against live price, and the
same rows yield a multiple-fold PF spread by resolver version.

- The quarantine predicate: `resolved_at IS NOT NULL AND (resolver_version IS NULL
  OR resolver_version NOT LIKE 'backfill%%')`. (`%%` is required when the query is
executed through a driver that does `%`-formatting with parameters.)
- Compute every per-class metric twice - all rows and clean rows - and publish the
delta. It moves in **both** directions and each direction means something
different: a class whose PF collapses when backfill is removed had no edge, only
contamination; a class whose PF *rises* was being understated by bad rows.
- Expect the quarantine to shrink some classes below any usable n. That is a
  finding about the data, not a pass: say "cannot meet n>=100 on clean rows"
  instead of quoting the contaminated figure.

## 3. Sentinel and cap artifacts masquerade as edge

- A win rate near 100% with the mean pinned to an exact round value (a TP cap)
  and a triple-digit PF is a resolution artifact. Inspect the
  `resolution_method` mix before reading a per-strategy league table.
- Measure the split instead of eyeballing it: on one clean 28,724-row book the TP_HIT
  cohort (9,662 CRYPTO rows) read WR 99.68% and PF ~25,000, while the SL_HIT cohort
  (16,502) read WR 0 - both by construction. A class headline is that mixture, so judge
  edge on the non-capped rows (MANUAL / time exits) or in R-multiples, and quote the
  capped share beside every aggregate.
- If `resolution_method` only ever holds TP_HIT / SL_HIT / TIME_EXPIRED / MANUAL, the
  intrabar-vs-approx basis is NOT stored in this table: the resolver's `intrabar` /
  `close_approx` tag and the `_REPLAY` / `_RESOLVED` exit-reason suffixes are collapsed
  on the way in. Recover the basis from the pick JSON's exit reason before making any
  intrabar-honesty claim. Do not add a column to carry it unless the DDL is actually run
  somewhere: no workflow may create it, and an UPSERT naming a missing column fails per
  row while its try/except logs at debug - the writes go silent and the table simply
  stops updating.
- Cross-tabulate status against resolution_method. Rows marked WON with a
  stop-loss method (or LOST on a take-profit) are a small cohort usually, but
  count them: the size is the difference between a footnote and a defect.
- A median pinned to one exact value across every group is a sentinel, not a
  distribution.
- **NULL is a sentinel too: bucket before you alarm.** A guard that counts every
  NULL as data loss cannot tell an unmeasurable row from a lost one, so it goes
  permanently red and stops being read. Bucket terminal NULL-pnl rows by
  measurability first: `exit_price == entry_price` (a honesty pass NULLs fabricated
  flat closes - unmeasurable BY DESIGN), no exit price at all, and a genuine exit
  difference. Measured on one live pick table: 2,160 terminal NULLs = 1,944
  exit==entry + 131 no exit price + 85 with a real exit difference (most of the 85
  carrying implausible-scale prices; one plausible missing pnl). Alarm on the
  measurable-but-missing bucket only, print the excluded buckets beside it, and
  keep the threshold on that number. The same read exposes the writer loop that
  creates them: a resolver persisting a breakeven fallback close
  (`exit=entry`, `pnl=0.0`) that a later honesty pass NULLs - fix the writer (never
  persist an unmeasured close as a resolved outcome), not just the counter.

## 4. Enrichment columns are usually latest-value, not point-in-time

Backfilled "pillar" columns (ATR, regime, sector) are typically the symbol's
LATEST value written onto historical rows. Before calibrating brackets or bucketing
by such a column, read the writer's docstring: if it says "latest N-day ATR, not
per-row historical", any per-row use is look-ahead and any bucket analysis is
selection. Check coverage too - a column populated on a few percent of rows cannot
support a calibration study at all.

## 5. A post-hoc variant is not evidence, however good it looks

When a filter or variant chosen after seeing the rows improves OOS PF and cuts
drawdown, the correct response is pre-registration, not a promotion:

- Write the exact rule (fixed parameters), the gate (min n, t, PF, drawdown), and
  the kill rule BEFORE new rows exist, with a forward-start timestamp.
- Ship a monitor that counts only rows closed after that timestamp and prints
  NOT_YET until the gate's n is reached.
- Count the variant as a new trial against the multiple-testing denominator.
- Quote the exploratory numbers only as "not evidence yet", never as a result.
