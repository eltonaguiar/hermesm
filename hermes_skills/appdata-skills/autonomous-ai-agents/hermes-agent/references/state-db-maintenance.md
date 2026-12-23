# state.db safe maintenance (measure / reclaim / vacuum)

Hermes keeps sessions and messages in `%HERMES_HOME%/state.db` (SQLite, WAL).
When it is large, measure what the bytes actually are before deleting anything —
most of a multi-GB file is live rows, and VACUUM cannot remove live rows.

## Measure first

```sql
PRAGMA page_count; PRAGMA freelist_count;          -- file pages / free pages
SELECT name, SUM(pgsize) FROM dbstat
 GROUP BY name ORDER BY 2 DESC LIMIT 20;           -- bytes per table+index
```

`dbstat` is compiled into the bundled Python's sqlite3. Open the live file
read-only (`sqlite3.connect('file:state.db?mode=ro', uri=True)`) so a running
gateway is never blocked.

Observed shape on a 2.5 GB store (useful as a calibration point):

| MB | object |
|---|---|
| 1,171 | `messages` |
| 740 | `state_meta` (admission retry receipts) |
| 365 | `messages_fts` + `messages_fts_trigram` |
| 110 | indexes, `system_prompts`, `gateway_routing` |

That store had ~108 free pages, so `hermes sessions optimize` could only return
39 MB. **VACUUM is a compactor, not a reducer**: it hands back free pages only.
Shrinking means deleting rows first, then VACUUM.

## The admission receipts are the biggest safe win

`state_meta` keys `gateway.admission.result.v1.<admission_id>` each store the
full message list of one settled turn — multi-MB on long sessions, single rows
up to 10 MB. They exist so an exact retry of the same request can replay the
answer.

- `settled_result()` returns `None` when the blob is missing, i.e. it degrades to
  "unsettled receipt". A session that can never be retried therefore does not
  need its blobs.
- The official sweep (`prune_retired_tombstones`) only deletes a receipt when its
  admission row is *retired*, and `sessions.auto_prune` never retires rows whose
  session still exists. Sessions ended by `startup_orphan_reap` / `ws_orphan_reap`
  keep their receipts forever — on the observed store that was 6,552 rows / 540 MB.

Reclaim them (dry-run the count first, then write):

```sql
SELECT COUNT(*), COALESCE(SUM(LENGTH(m.value)),0)/1048576.0
FROM state_meta m
JOIN session_admissions a ON m.key = 'gateway.admission.result.v1.' || a.admission_id
JOIN sessions s ON s.id = a.target_session_id
WHERE s.end_reason IN ('startup_orphan_reap','ws_orphan_reap');

DELETE FROM state_meta WHERE key IN (
  SELECT m.key FROM state_meta m
  JOIN session_admissions a ON m.key = 'gateway.admission.result.v1.' || a.admission_id
  JOIN sessions s ON s.id = a.target_session_id
  WHERE s.end_reason IN ('startup_orphan_reap','ws_orphan_reap'));
```

**Two orphan classes, one statement.** Besides the reaped-session receipts above,
receipts whose `admission_id` has no `session_admissions` row at all are pure
garbage — no session, no admission, nothing can ever replay them. On a 2.15 GB
store that second class alone was 6,225 rows / 44 MB and the combined delete
7,475 rows / 142 MB. Cover both in one atomic pass:

```sql
DELETE FROM state_meta WHERE key LIKE 'gateway.admission.result.v1.%' AND (
  NOT EXISTS (SELECT 1 FROM session_admissions a
               WHERE state_meta.key = 'gateway.admission.result.v1.' || a.admission_id)
  OR EXISTS (SELECT 1 FROM session_admissions a JOIN sessions s ON s.id = a.target_session_id
              WHERE state_meta.key = 'gateway.admission.result.v1.' || a.admission_id
                AND s.end_reason IN ('startup_orphan_reap','ws_orphan_reap')));
```

Safe because `state_meta` has no triggers and — measured, not assumed —
`PRAGMA foreign_key_list(state_meta)` returns an empty list, so a delete there
cannot cascade into `messages`. Check both before writing:

```sql
SELECT name FROM sqlite_master WHERE type='trigger' AND tbl_name='state_meta';
PRAGMA foreign_key_list(state_meta);
```

Confirm afterwards with `PRAGMA quick_check`, an unrelated row count (`messages`
must be unchanged) and a re-run of the SELECT (expect 0). This runs fine against
a LIVE store — open it read-write with `isolation_level=None`, set
`PRAGMA busy_timeout=120000` and wrap the delete in `BEGIN IMMEDIATE`/`COMMIT`;
measured ~50 s for 7,475 rows while the gateway was writing.

**Expect freelist, not a smaller file.** The delete releases pages
(`freelist_count` jumped 131 → 34,760) and the file size does not move until an
offline VACUUM. Say "freed N pages / M MB of freelist" in the report; claiming
"shrank state.db" is false at that point.

## Offline compaction

`hermes sessions optimize` = FTS segment merge + `VACUUM`. It refuses while any
other Hermes process holds `state.db`, and `--force` is documented as able to
leave every agent refusing turns. So it needs the gateway stopped:

```
hermes gateway stop        # may refuse while sessions are live
hermes sessions optimize   # 1-5 min on a multi-GB file
hermes gateway start
```

- `hermes gateway stop` refuses when turns/cron are in flight: it lists them and
  requires `--yes`. Do not add `--yes` reflexively — either wait for the drain
  (the stop still closes the port once they finish, so poll port 8642) or
  interrupt deliberately.
- Run it from a shell OUTSIDE the gateway: a caller that is a child of the
  gateway dies with it mid-VACUUM and can leave the file half-rewritten.
- Verify after start that port 8642 answers; a start can report success while the new process fails to bind.
- **Verify the FILE moved, not just the exit code.** Read `PRAGMA freelist_count` and the file size
  before and after. A pass that exits 0 can still return almost nothing when the freelist ratio is
  under the 0.25 VACUUM gate — measured: 2.61 GB with 91,043 free pages before, 2.14 GB with 10 free
  pages after a pass that actually compacted, against an unchanged size when the gate blocked it.
  Quote `GB before → GB after` and the freelist pages; "optimize ran" is not a result.
  the new process fails to bind.

## Prune procedure (deletes real history — get consent)

### Bulk prune by filter (preferred)

`hermes sessions prune` takes `--older-than/--before/--after`, `--source`, `--title`,
`--min-messages`, `--dry-run`, `--yes`. Always `--dry-run` first: it prints
`N session(s) match (...; oldest activity …, newest activity …)`, which is the number to
quote and the proof the filter is the one you meant.

```bash
hermes sessions prune --older-than 12 --source cron --title "Hourly ·" --dry-run
hermes sessions prune --older-than 12 --source cron --title "Hourly ·" --yes
```

- `--title` is a SUBSTRING match: `Hourly` also catches `... progress loop (hourly)`. Anchor it
  (`"Hourly ·"`) when the title convention has one.
- Classify by MEANING, not just source. Sample the first ~8 user/assistant messages of each
  candidate and grep for the domain vocabulary that must survive; keep those sessions and prune
  the rest. A `source='cron'` session can hold exactly the work you were told to keep.
- Nothing is recoverable from the DB afterwards — export first. A gzip JSONL of
  `{type:session|message,...}` per session outside the repo is enough and compresses ~5x.
- **`prune` EXCLUDES archived sessions unless you pass `--include-archived`.** Most machine
  runs get auto-archived, so a plain `--older-than 7 --dry-run` can report 5 sessions on a store
  where `--include-archived` reports 239. If a prune matches far fewer sessions than the age
  buckets in `sessions` suggest, the archived flag is why — measure it first:
  `SELECT SUM(archived), SUM(pinned) FROM sessions;`
- **`prune` only deletes ENDED sessions.** It prints `Note: N open sessions also match ... but
  will be skipped`. Those need `hermes sessions delete <id>` individually; do not report them as
  deleted.
- **Size the purge by source before choosing an age cutoff.** The bulk is usually machine runs,
  not chats. Bucket message text by source and age:

```sql
WITH b AS (
 SELECT CASE
   WHEN COALESCE(s.last_activity_at,s.started_at) >= strftime('%s','now')-86400 THEN 'a <1d'
   WHEN COALESCE(s.last_activity_at,s.started_at) >= strftime('%s','now')-7*86400 THEN 'b 1-7d'
   WHEN COALESCE(s.last_activity_at,s.started_at) >= strftime('%s','now')-30*86400 THEN 'c 7-30d'
   ELSE 'd >30d' END AS bucket,
   COALESCE(s.source,'?') src, LENGTH(COALESCE(m.content,'')) n
 FROM messages m JOIN sessions s ON s.id=m.session_id)
SELECT bucket, src, COUNT(*), ROUND(SUM(n)/1048576.0,1) FROM b GROUP BY 1,2 ORDER BY 1,4 DESC;
```

  `last_activity_at`/`started_at`/`timestamp` are epoch floats, so `datetime('now','-7 day')`
  string comparisons silently bucket everything into the else-branch — compare against
  `strftime('%s','now')-7*86400`. A NULL `last_activity_at` also falls into the else-branch; use
  COALESCE. Measured shape: <1 day 68 MB, 1–7 days 453 MB, 7–30 days 16 MB — i.e. "purge older
  than 7 days" reclaimed almost nothing while cron 230 MB / subagent 88 MB / kanban 81 MB in the
  1–7 day window was the real target. Chat sources (`local`, `gui`, `whatsapp`, `cli`, `tui`) are
  where compression checkpoints and resume live; deleting them breaks resume, deleting
  `cron`/`subagent`/`kanban` rows cannot.

```bash
hermes sessions prune --older-than 1 --source cron     --include-archived --yes
hermes sessions prune --older-than 1 --source subagent --include-archived --yes
hermes sessions prune --older-than 1 --source kanban   --include-archived --yes
```

- **A big delete re-arms the automatic VACUUM.** Once `freelist_count/page_count` clears 0.25 the
  next `run_auto_prune_and_vacuum` compacts on its own — no manual `optimize` needed. Measured:
  after pruning 5,165 generated sessions the freelist was 329,677/564,393 pages (58%) and the
  following app restart took the file from 2.15 GB to 0.65 GB with 0 free pages. So when the ratio
  is past the gate, "restart the app and let the next pass vacuum" is a real answer — quote the
  ratio when saying it.
- `--never-active --older-than N` targets keyed gateway rows that were opened and never used (no
  messages, tokens, tool calls or title). Ordinary prune can never reach them; try it before
  concluding there is nothing left to reclaim.

### Per-session delete, and the guard that stops half of them

`hermes sessions delete <id> --yes` takes one id and costs one interpreter start (~0.7 s). For
hundreds, fan out 8–12 subprocesses; ~200 deletes take about 2 minutes and return zero failures.
A single SQL transaction is ~100x faster and keeps FTS correct (`messages_fts_delete` and
`messages_fts_trigram_delete` fire on DELETE), BUT a `BEFORE DELETE ON sessions` trigger
(`sessions_runtime_ledger_delete_guard`) aborts on any session that has rows in
`session_admissions` or `worker_executions`:

```sql
-- which of my ids are blocked, before attempting the delete
SELECT target_session_id FROM session_admissions WHERE target_session_id IN (...)
UNION SELECT session_id FROM worker_executions WHERE session_id IN (...);
```

Those sessions are gateway-runtime history; the only way past the trigger is deleting the ledger
rows, which is exactly what the guard exists to prevent. Leave them and report the number — do not
bypass a safety trigger to reclaim disk.

### One command that does the whole offline sequence

`hermesm optimize -y` (menu: "Restart Hermes Gateway & Optimize Chats") stops the gateway after
verifying the port closed, deletes the dead admission receipts above, runs
`hermes sessions optimize`, starts the gateway and verifies it answers. It refuses when the caller
is a child of the gateway (`gateway_ancestor_pid`), and the Desktop app must be closed first or its
supervisor respawns the gateway within seconds underneath the VACUUM. Its probes shell out to
PowerShell, so allow ~10–20 s per check on a slow host.

1. Copy `state.db` aside before any delete (WAL included, or checkpoint first).
2. Classify sessions by relevance; build an explicit keep-list.
3. `DELETE FROM messages WHERE timestamp < ? AND session_id NOT IN (<keep ids>)` —
   the FTS delete triggers keep `messages_fts`/`messages_fts_trigram` consistent.
4. `PRAGMA integrity_check`, then VACUUM + `PRAGMA wal_checkpoint(TRUNCATE)` with
   `busy_timeout` ≥ 60 s.

## Pitfalls

- **Doctor's "state.db is large — enable sessions.auto_prune" is size-only.** Read
  `hermes_cli/doctor_state.py`: the line is emitted when `logical > STATE_DB_SIZE_WARN_BYTES`
  (1 GiB) and never reads config, so it prints whether pruning is on or off. Check
  `hermes config get sessions` instead of believing the warning.
- **`sessions.auto_prune_max_age_days` is a legacy key that NO code reads.** The gateway reads
  `retention_days` (default 90) plus `min_interval_hours` (24), `min_vacuum_interval_days` (30)
  and `vacuum_after_prune` (`gateway/run.py` → `run_auto_prune_and_vacuum`). A config carrying
  `auto_prune_max_age_days: 30` is silently running the 90-day default — grep the payload for a
  key before trusting it, and rewrite the block with the four real keys.
- **The automatic pass will not shrink a big file even after it prunes.** VACUUM inside
  `run_auto_prune_and_vacuum` requires pruned>0 AND `min_vacuum_interval_days` elapsed AND
  `freelist_count/page_count > AUTO_VACUUM_MIN_FREELIST_RATIO` (0.25). A store at 4–15% freelist
  never self-vacuums; the freed pages just sit in the file. Only an offline
  `hermes sessions optimize` (or `hermesm optimize`) returns them.
- **Nothing else in `state_meta` is safe to blind-delete.** `gateway.local_policy.v1:*`
  rows look like session garbage but their JSON `entry.session_id` maps to live
  sessions — all 3,861 rows checked alive / 108 MB on the observed store. Parse
  each value and test the id against `SELECT id FROM sessions` before deleting;
  when they all match, report "live session state, not reclaimable" and stop.
- **Inactive message rows are large.** `messages.active=0` marks post-compaction
  copies still stored (about 40% of rows on the observed store). Deleting them is
  the biggest remaining win but can affect rewind/branch and old search hits —
  test on a copy, never on the live file.
- **The WAL can be the whole story** — a 4 MB WAL is normal; hundreds of MB means
  checkpoints are not completing, not that the data is bloated.
- Never `taskkill` the gateway to free the file; stop it through the gateway CLI
  so leases and the scheduled task stay consistent.
