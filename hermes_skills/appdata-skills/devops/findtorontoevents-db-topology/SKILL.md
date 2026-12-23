---
name: findtorontoevents-db-topology
description: Use for findtorontoevents/torontoevent DB or backup work.
---

# findtorontoevents / torontoevent database topology

Use before writing any DB-touching workflow, backup job, or migration script for
`eltonaguiar/findtorontoevents_antigravity.ca`.

## Two hosts, only one is authoritative

- **mysql.50webs.com** (162.210.101.36, db host .70): user `ejaguiar1_<db>`, password
  `<db-suffix>1234560`. Holds a mirror of 8 databases plus `ejaguiar1_backtests` and
  `ejaguiar1_backups`.
- **GoDaddy cPanel** `p3plzcpnl508313.prod.phx3.secureserver.net`, shared IP 132.148.176.163
  (torontoevent.net): user `johndoe` (also `admin`). Holds the 9 authoritative databases:
  crypto, deals, events, favcreators, memecoin, news, sportsbet, stocks, tvmoviestrailers.

`johndoe` is REFUSED by 50webs; the `ejaguiar1_*` users are refused by GoDaddy.
`ejaguiar1_crypto` exists only on GoDaddy; `backtests`/`backups` exist only on 50webs.
Backups taken from 50webs can therefore miss rows that only exist on GoDaddy.

**Do not take "authoritative" on trust for a given database — measure both copies.** Measured: 50webs
`ejaguiar1_stocks` holds 477 tables / 57.3 GB while the GoDaddy copy holds 300 tables / 31.9 MB, and
`ejaguiar1_favcreators` is 59 tables / 207 MB against 58 tables / 34.7 MB. For those two the RICHER copy
is on 50webs, so a GoDaddy-only dump is a backup of the pruned mirror, not of the database. Run the
`information_schema` comparison (recipe: `references/backup-coverage-and-verification.md`) and state the
direction per database before claiming a backup is complete.

## GoDaddy blocks remote MySQL unless the client IP is whitelisted

cPanel -> Remote MySQL -> Add Access Host. Consequences:

- **GitHub-hosted runners can never be whitelisted** (their IPs rotate per run). Do not
  design a runner-side dump that assumes ubuntu-latest.
- gx10's static public IP is already whitelisted; verify with a `mysql.connector`
  `SELECT 1` before assuming it.
- A PHP dumper running ON the web host sidesteps this entirely (it connects to localhost).

## Backups: what actually exists today

- `db-backup-email.yml` runs on `[self-hosted, gx10]` and dumps the 9 GoDaddy databases with
  `tools/godaddy_db_dump.py` (mysql.connector only - that host has **no `mysqldump` binary**).
- There is **no email step**: deleted 2026-12-08, INCIDENT_OVERALL #36 (50webs SMTP rejects
  external relay with 550). Backups are GitHub artifacts, 90-day retention.
- Known gap: `backtests` + `backups` are not covered; they need a second pass with
  `--host mysql.50webs.com`.

## What a backup can and cannot cover

- **`COUNT > 0` is not a backup test.** The archive step only fails when zero `.sql.gz` files were produced,
  so a 165-byte dump (a mysqldump header, no tables) and a 3 KB dump both count as a healthy backup and the
  job goes green. Gate on a per-database floor instead — a table count that matches the source, or a byte
  floor well above an empty dump — or the report says "9 files" while two contain nothing.
- **An "empty" database is a legitimate result, so do not read a tiny file as a fault before checking the
  source.** Measured: `ejaguiar1_deals` genuinely holds 0 tables / 0 MB, so its 165-byte dump is correct.
  Compare against the source's own `information_schema` count rather than against a sibling database's size.
- **GitHub artifact storage cannot hold this estate.** One artifact is capped at 10 GB and artifacts also
  share the plan's storage quota and expire at the retention setting in use (90 days here); the stocks
  database alone is ~57 GB at source, dominated by `bt_backtest_trades` (~31.5 GB) and `at_local_picks`
  (~24.9 GB). Artifacts are the right store for the small databases (the seven non-stocks DBs total ~60 MB
  compressed per run); the two giant tables need object storage (S3/R2/B2) or a written-down exclusion.
  Never describe an artifact dump as "the full database backup" — say which tables it covers.
- Coverage-check recipe (download the artifact, decompress each file, diff table sets against the source):
  `references/backup-coverage-and-verification.md`.

## Credential resolution in the dumper

Order: `GODADDY_DB_USER`/`GODADDY_DB_PASSWORD` -> the GoDaddy block in `~/dbpasses.txt` on the
runner -> `DB_PASSWORDS_JSON`. Two traps that cost a run:

- **The credentials file documents ONE GoDaddy block** (for a single database) while the same user
  holds privileges on all nine. A per-database lookup that only accepts an exact block name dumps
  `0/9` with "No credentials for <db>". Parse all blocks, take the first pair as the default, and
  fall back to it for databases that are not named explicitly.
- **`0 rows` is a valid result, not a failure.** `ejaguiar1_deals` (8 KB) and `ejaguiar1_crypto`
  (428 KB) are genuinely empty; a healthy run prints row counts like `events 29790`,
  `favcreators 92636`, `stocks 152488`. Judge the job by `EXPORTED n/9`, never by bytes.

Legacy PHP path (`scripts/db_export_runner.php`, running ON the web host): the credential map
accepts a THIRD element per database as a host override, used for both `mysqldump -h` and the
`mysql_connect()` fallback - that is how a database living on another provider is reached from the
web host. When the injected map is empty the script authenticates with no password and MySQL answers
`Access denied ... (using password: NO)`; that message is an empty-variable signal, not a wrong
password.

**A runner that lints clean on PHP 8.3 can still be rejected by the host at compile time.** The web host
answers *any* PHP fatal — including a compile error — with a bare HTML `Server error!` page (HTTP 500) and
no message; `display_errors` / `error_reporting` cannot surface it because the file never executes. The
discriminator is the `__ping__` branch: it exits before any dump code runs, so **a 500 on `__ping__` means
the deployed file itself is at fault**, not the request path, the credentials or the account quota. Revert
to the last version that pinged and re-apply in small steps — every attempt costs a full workflow run, so
keep the runner edits minimal and lint the generated file in the workflow before uploading
(`php -l /tmp/export_runner.php`; the Actions runner carries PHP 8.3).

**A whole-database dump needs more than a 512M ceiling.** The export holds the dump, its gzip and its base64
simultaneously, so a large database dies with `Allowed memory size of 536870912 bytes exhausted`. Set
`memory_limit` to 2048M and `set_time_limit` / `max_execution_time` to 600, and stream to a temp `.sql` on
disk before compressing rather than building the whole dump in a PHP string.

## Archiving 57 GB: roll up, do not replicate

The estate does not need to be copied to be preserved — it needs to be summarised. `ejaguiar1_stocks`
is 477 tables / 57.3 GB, but 96% of that is two append-heavy tables: `bt_backtest_trades` (~31.5 GB;
`information_schema` estimated ~27.2M rows while the chunked aggregate counted **39.2M**, so treat every
row estimate here as ±30% and size jobs from measured chunk counts), and `at_local_picks` (~24.9 GB /
~76.2M pick rows over ~13.4k strategies and ~11.1k source systems). The durable artifact is per-strategy / per-month
performance plus open positions and a table inventory — tens of MB, not tens of GB.

- **Each database has its own MySQL user and cross-database access is denied** (`SELECT command denied
to user 'ejaguiar1_backups' ... for table 'bt_backtest_trades'`). You cannot `INSERT ... SELECT` from
`ejaguiar1_stocks` into `ejaguiar1_backups` in one connection. Aggregate inside the owning database,
return a small result set, then write it with the target database's own user. Never plan a solution
that assumes one connection can see both.
- **The host kills long queries.** A full-table `GROUP BY` over 27M rows dies with `InterfaceError 2013:
Lost connection to MySQL server during query` at roughly the 120 s mark. Chunk by primary-key ranges
and upsert per chunk. Measured scaling on this host: a 2M-row id range takes ~9 s for a count and ~7 s
for a `GROUP BY strategy`, so budget roughly a minute per 10M rows and never issue one unbounded aggregate.
- **Get the statistics without scanning.** `information_schema.tables` gives rows/bytes per table,
  `information_schema.statistics.cardinality` gives approximate distinct counts for *indexed* columns
  instantly, and `SELECT <date col> FROM t ORDER BY <pk> ASC|DESC LIMIT 1` gives first/last date span
  without a `MIN()`/`MAX()` scan on an unindexed column. Build a schema+samples+cardinality bundle from
  those three sources and hand *that* to any reviewer or agent instead of the data itself.
- **Cardinality is a signal, not a number to quote.** On the varchar `strategy` index it claimed 19,011
  distinct values; the chunked `GROUP BY strategy, asset_class` measured **1,192**. A stale index statistic
  on one giant table overstates by an order of magnitude, so use it to pick which tables to inspect and
  never to answer "how many strategies did we try" — measure that with the real aggregate.
- **`ejaguiar1_backups` is not an empty archive — measure it before designing into it.** It already holds
  467 tables / ~33.7 GB, including `stocks__bt_backtest_trades`, a ~30.7 GB copy frozen at 2026-05-13 while
  the live table runs to today. So the estate is ~91 GB with ~30 GB of it a duplicate: report the
  target's existing contents first, and treat dropping it as the owner's decision, not a cleanup.
- **An older copy is not automatically a subset — prove it before you sync OR drop.** Bucket the id range
  (2M windows) and compare `COUNT(*)` and `SUM(id)` between two connections: identical per bucket means
  subset; different means different populations, so *neither* direction of sync is safe. Measured on
  `stocks__bt_backtest_trades`: live had 32,441,049 rows at ids ≤32,724,171 against the copy's 32,724,171,
  so ~283k rows existed only in the copy (rows live had deduplicated away) while ~6.8M newer rows existed
  only in live. Copying live down discards the orphans; copying the copy up resurrects duplicates.
  Safe sequence — **preserve, then drop**: diff id sets per window, insert only the missing rows into a
  narrow table (12 columns, never the raw JSON blob), then `DROP` only if the inserted count ≥ the missing
  count found, with that guard inside the script so a partial insert cannot authorise the deletion. Sample
  the orphans before calling them worthless (inspected ones were near-identical `sandbox_opposite`
  duplicates, but 200 sampled ids is evidence, not proof).
- **Rank by resolved sample before ranking by performance.** Only ~11.6% of `bt_backtest_trades` rows
  resolved, and the strategies that look extraordinary are the small ones: 106 strategies showed 90–100%
  win rates while sharing barely ~13.5k resolved trades between them, and just 253 strategies carried
  ≥500 resolved trades. Report `n_resolved` next to every win rate and profit factor, apply a floor
  (≥500 resolved) before ranking, and never headline a PF from a group of 300 trades.
- **The zero-resolved set is the pruning target, not evidence.** 572 strategies had no resolved row at all
  while holding ~19.2M rows — about half the table. Quantify that share before proposing any archive or
  deletion: it is the single largest reclaimable block in the estate.
- **Distrust naive outcome metrics on these tables.** Most `bt_backtest_trades` rows carry a NULL
`pnl_pct` (unresolved), so `SUM(pnl_pct>0)/COUNT(*)` reads under 1% and looks catastrophic while
per-strategy win rates run 10–71%. Exclude NULL pnl before computing win rate.
- **The destination connection dies while you scan.** A three-minute aggregation pass outlives the
  server's idle timeout, so the connection opened at the start is gone by the time you write
  (`MySQL Connection not available`). Open a **fresh** connection for each write phase, `ping(reconnect=True)`
  the source every few chunks, and dump the finished aggregate to JSON before writing — a retry then costs
  seconds instead of re-paying the scan. Write that cache atomically (dump to `<file>.tmp`, then `os.replace`)
  and treat any unparseable cache as a cache *miss* rather than an error: a crash mid-dump otherwise leaves a
  truncated file that kills every later run at load time, turning one bad minute into a permanent failure.
  The target accepts ordinary `CREATE`/`INSERT`/`DROP` as
  `ejaguiar1_backups`, and `max_allowed_packet` is 1 GB, so `executemany` in 500-row batches is never the
  constraint.
- **Much of the table count is duplicate generations.** `trading_picks` → `trading_picks_v2` →
`at_raw_picks` share the same signal window and row count, `at_pick_outcomes` duplicates in `_v2`, and
`_bak_*` / `_snapshot_*` / `_pre_pillar_migration_*` tables are backups of the database inside itself.
OHLCV tables (crypto/stock/equity/etf, ~550 MB) are refetchable and need no archive.
Recipe and DDL patterns: `references/rollup-and-archive.md`.

## Never commit a database password

`.github/workflows/db-password-leak-guard.yml` scans added lines for the weak suffix and the
`DB_PASSWORDS_JSON` values, and the repo is public. Pass credential maps through secrets
(`GODADDY_DB_USER` / `GODADDY_DB_PASSWORD`, or `DB_PASSWORDS_JSON`), or on a self-hosted
runner read the owner's `~/dbpasses.txt` GoDaddy block. Never type a DB password into a web form.

## Reading these systems without the GitHub API

GitHub Actions status and logs: drive BrowserOS neo MCP at `http://127.0.0.1:9010/mcp`
(JSON-RPC, needs the `mcp-session-id` header; reads over ~15 KB spill to a file path quoted in
the response). Useful URL shapes: `?query=is%3Afailure&page=N` and `?query=workflow:"<Name>"`.
Repo facts: `git cat-file -e <run-commit-sha>:<path>` - this is how you prove a "missing file"
is a stale runner workspace rather than a dead path.
