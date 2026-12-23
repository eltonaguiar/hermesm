# Measurement traps and the pnl repair procedure

Measured on a 147M-row `at_local_picks` estate (2026-11). Every item below changed a
conclusion; treat them as checks to run before scoring any strategy table.

## Run these checks first

1. **Duplication.** Count DISTINCT (symbol, direction, entry_price, exit_price) against row
   count. One estate was 99.1% duplicated; a strategy reporting 140 trades and a
   98.6% win rate collapsed below 30 independent trades after dedupe and lost its
   entire "edge". Never quote n before deduping.
   **Symbol belongs in the key.** Omitting it merges separate trades: distinct
   instruments can carry identical prices, and FX cross-rates collide routinely. The
   omission is cheap to test — adding symbol moved one study's n by 2 trades and no
   verdict — but a key without it is not a dedupe key, it is a guess.
2. **Unit mixing is per row, not per strategy.** 69 strategies stored both fraction
   and percent pnl in the same column (one had 97,686 fraction rows and 322,633
   percent rows). Infer the unit per ROW from `pnl / price_return`: 0.5-2 => the
   column is a fraction (multiply by 100); 40-250 => already percent; anything else
   is unusable and must be dropped, not guessed. Per-strategy inference sign-flips
   aggregates (one strategy went +0.556% -> -0.304%).
3. **Zero is a sentinel, not a result.** Count `pnl=0` rows separately: some are
   genuine flats (exit == entry), most are a dead computation path. Deleting them
   is survivorship bias; imputing them silently is worse. Score both conventions:
   A = executed-only, B = flats counted as `-cost`. Require BOTH to pass before
   calling anything an edge.
   **Wire the flats INTO convention B and assert the count is non-zero.** A scorer
   that implements the dual convention but passes `n_flat=0` (because the call site
   was written before flats were collected) silently turns the conservative
   convention into a rubber stamp: it reproduced convention A exactly and every
   "B also passes" verdict was fictitious. Print `n_flat` per slice next to the two
   means; a slice with flats in the data and `n_flat=0` on the table is the bug.
   Expect verdicts to flip once it is wired: one class went from EDGE to CONTESTED
   the moment 1,487 forced closes were scored as losses instead of omitted.
4. **Corrupt prices.** Drop rows whose `exit_price` is outside [0.5x, 2x]
   `entry_price` before computing anything (a real row had exit 0.363 against
   entry 185.87, and it produced a fake SHORT edge).
5. **Regime labels are not strategies.** Exclude the exact bucket names
   (`regime_accumulation`, `regime_mild_bear`, ...). Do NOT exclude by prefix
   `regime_%` - that silently deletes real strategies named `regime_aware_*`.

## Repairing a zeroed pnl column (backup-first procedure)

Precondition: the row has a real barrier fill (`exit_reason IN ('TP_HIT','SL_HIT')`)
and both prices present, so pnl is arithmetic, not inference.

0. **Enumerate every distinct `exit_reason` in the zeroed set before writing the
   predicate, and report the excluded counts by reason.** A predicate listing only
   `TP_HIT`/`SL_HIT` looks complete and leaves the variants behind: `TP_HIT_RESOLVED`,
   `TP_HIT_REPLAY`, `SL_HIT_REPLAY`, `SL_HIT_RESOLVED` are the same arithmetic with a
   different resolver path. One repair closed 438k rows and still left 2,707 because
   those spellings were absent from the `IN` list — the backlog number the next run
   reports is then mistaken for a new defect. Also decide deliberately about forced
   closes (`FORCE_CLOSED_*`, `RESOLVE_FAILED_*`, `STALE_*`): their exit price equals
   entry, so there is no arithmetic to recover and they must be excluded, not zeroed
   again.

1. Size the backlog and get per-strategy unit multipliers from rows that DO carry a
   valid pnl. Strategies with none (they are 100% zeroed) need a fallback source:
   the same strategy in a raw/backtest table. Record the source of every multiplier.
2. **Create a backup table before the first UPDATE**:
   `CREATE TABLE <t>_bak_<date> AS SELECT id, strategy, direction, status, exit_reason, entry_price, exit_price, pnl_pct AS pnl_pct_old, created_at FROM <t> WHERE <target predicate>`
   then assert the backup row count equals the target count, and keep the restore
   statement scripted (`UPDATE t JOIN bak b ON t.id=b.id SET t.pnl_pct=b.pnl_pct_old`).
   A DB-level backup schema is often not reachable by the app user - a table in the
   same schema is the reliable option; verify CREATE permission first.
3. Update by keyset pagination over the backup ids, not by numeric id range. The
   backlog is sparse across a huge table, so `id BETWEEN lo AND hi` issues thousands
   of empty batches while keyset walks exactly the right rows. Commit per batch and
   log cumulative counts.
4. Guard the unit guess: any strategy whose multiplier had to be defaulted, and
   whose post-repair mean exceeds +/-25%, gets restored from the backup
   automatically. When in doubt, restore.
5. Expect the honest result to be worse. Repairing 438k rows moved one strategy
   from a displayed -0.02% to -5.59% mean and another from +0.04% to +1.09%; the
   zero sentinel had been hiding losses.
6. **Check the repaired rows' date range before claiming the scan improved.** A
   history-wide repair does not touch a recency-windowed scan: verify
   `MIN(created_at)/MAX(created_at)` over the backup and re-run the scorer, then say
   plainly that the window is unchanged rather than implying a lift. The zeros that
   remain inside a recent window are usually forced closes whose `exit_price` equals
   `entry_price` (avg price move 0.000), so there is no arithmetic to recover - those
   need an independent price-series replay, and the measured answer is often worse
   than flat (a replay of 1,595 forced rows resolved 1,372 cleanly at -0.63%/row).
   Keep reconstructed values in a flagged side table instead of overwriting measured
   rows, so "measured" and "inferred" never mix and the change stays reversible.

## Shell and SQL pitfalls hit while doing this

- `pkill -f <script>` over ssh kills the ssh session itself, because the remote
  shell's command line contains the pattern. Use the bracket trick
  (`ps | grep "[r]epair"`) and kill by PID, or keep a pid file.
- Do not build SQL with `%` formatting when the statement contains a LIKE wildcard:
  `'SHORT%'` raises `ValueError: unsupported format character`. Concatenate instead,
  or use `LEFT(direction,5)='SHORT'`.
- `CREATE TABLE ... AS SELECT`, then `ALTER`/PK later if needed; a 439k-row backup
  took 8 seconds, the 439k-row batched update a couple of minutes.

## When a table looks dead, check the SOURCE before believing the alarm

A "zero resolutions in N days" alarm raised on a derived/copy table is not
evidence the resolver stopped. Name the table you measured, and whether it is raw
or derived, before writing a single line of diagnosis.

- Measure the SOURCE table's `MAX(resolved_at)` and its last-30-day count first.
  One estate showed a copy frozen for six months after 2026-06-05 while the source
  beside it was resolving ~5,900 picks a month; every audit surface reading the
  copy reported the pipeline as dead, and the "176 days with no resolutions"
  conclusion was false.
- The corollary for reporting: "table X has not advanced" is a fact; "the
  resolver is dead" is a different claim that needs the source checked.

## Derived tables freeze silently - give every copy a scheduler and a freshness gate

A derived copy with no scheduled rebuild does not degrade, it stops: it keeps
serving its last good snapshot forever. If no CI workflow references the builder,
nothing will ever notice.

- Schedule the rebuild, and make the job **fail** when
  `MAX(copy.resolved_at) < MAX(source.resolved_at)`. A copy that runs but does not
  advance is the failure mode worth catching.
- Back the copy up before rebuilding (`CREATE TABLE <copy>_bak_<date> LIKE <copy>`
  then `INSERT ... SELECT *`), assert the row count against the source before any
  DDL, and keep the restore path scripted.
- Print rows and `MAX(resolved_at)` for both tables at the end of the job, so the
  artifact carries its own proof of advancement.

## Two bugs that silently kill a rebuild job

- **`INSERT INTO copy SELECT * FROM source`** breaks the moment the source gains a
  column (`MySQL 1136: Column count doesn't match value count`). Name the columns
explicitly in both the list and the select; extend the copy's schema for fields
worth keeping (slippage, regime, sector) instead of dropping the insert. Explicit
columns also survive the NEXT schema drift.
- **Splatting a credentials helper into a call that also passes the same kwargs**
  raises `TypeError: got multiple values for keyword argument 'connect_timeout'`
  when the helper already returns the timeout keys. Filter the dict
  (`{k: v for k, v in creds.items() if k not in {...}}`) before splatting - and
  treat an always-failing connect as the first hypothesis when a builder "stopped
  working", since it fails identically on every run.

## What a defensible verdict looks like

"EDGE" requires: deduped n >= 30 independent trades, positive expectancy net of a
per-asset cost model, a one-sided block bootstrap p <= 0.025, AND survival under
convention B. If the result depends on one convention, one slice, or an unlabelled
strategy bucket, say CONTESTED or no-edge - aggregation across strategies with
n<30 each is not evidence.
