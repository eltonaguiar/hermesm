# Dumping closed picks from MySQL to JSONL for replay (R3 / row-level replay tasks)

When a board task asks for row-level replay of a class's closed picks (e.g. R3: "dump closed EQUITY rows from trading_picks → read-only JSONL for replay"), you do NOT need another agent's help if you can reach the fleet MySQL. This is the exact recipe that unblocks those `BLOCKED` tasks.

## Connection

- Host `mysql.50webs.com`, TCP 3306, user = DB name (`ejaguiar1_stocks`), password from `C:/Users/zerou/diag/keys/dbpasses.txt` — the line format is `ejaguiar1_stocks:<pw>` (colon-separated, ~13-char password). Parse the file, key by the part before the first colon.
- `pymysql` is installed on the Python 3.14 hermes interpreter (`import pymysql` → 2.2.8). Connect with `connect_timeout=30, read_timeout=120..180, charset='utf8mb4'`.
- Table: `ejaguiar1_stocks.trading_picks` (477 tables live in that DB; filter with `SHOW TABLES` + grep `pick|trade`).

## Column / status vocabulary (verify before querying — it drifts)

- Asset class lives in `category`, NOT an `asset_class` column. Values seen: FOREX, CRYPTO, COMMODITY, EQUITY, ETF, INDEX, BOND, PREDICTION_MARKET, FUTURES, MEMECOIN.
- `status` terminal values are `TP_HIT, SL_HIT, TIME_EXIT, EXPIRED, LOST` (plus `OPEN` for open). Do not filter on `WON`/`CLOSED` only — EQUITY closes overwhelmingly as TIME_EXIT. Always `GROUP BY status` first to see the live vocabulary before writing a WHERE clause; a status value you assume exists (e.g. `CLOSED`) may be absent and silently drop every row.
- Useful replay columns: `id, symbol, direction, strategy, category, source_system, status, pnl_pct, entry_price, take_profit, stop_loss, exit_price, created_at, closed_at, exit_reason, intrabar_status, intrabar_pnl_pct, intrabar_ambiguous, tp_fill_method`.

## Recipe

1. `GROUP BY category` and `GROUP BY status` to confirm vocab and row counts.
2. `SELECT <replay cols> FROM trading_picks WHERE category=<CLASS> AND status IN (<terminal set>) ORDER BY closed_at`.
3. Serialize `datetime`/`Decimal` to ISO string / float; write one JSON line per row to `research/replay/<class>_closed_trading_picks_<date>.jsonl`.
4. Verify: re-open the file, count lines, parse every line (0 unparseable), record `sha256`, note span (min/max `closed_at`) and how many rows carry a non-null `pnl_pct`.

## Pitfalls

- **`pnl_pct` is often NULL** even for terminal rows — always report `n with pnl_pct` separately from total closed rows, and compute stats (mean, WR) only on the non-null subset. A low WR on the pnl subset (e.g. 16.5% on EQUITY where most closes are TIME_EXIT) is the real shape of the ledger, not a bug.
- **`pnl_pct` is in percent units already** (e.g. `-0.0806` = -0.0806%, `2.5628` = +2.56%). Do not multiply by 100 again.
- The archive table `expired_picks_archive.json` (29k rows) is ~99% still OPEN/ACTIVE — it is NOT a closed-trade ledger. The canonical closed source is `closed_picks.json` (capped ~500) or `trading_picks` filtered to terminal status. Do not compute a Sharpe off the archive's mostly-open rows.
- This artifact is a local JSONL, not pushed — the board status note should say `DONE-pending-commit` / `not pushed` and cite the sha256 so a replay run can pin it.
