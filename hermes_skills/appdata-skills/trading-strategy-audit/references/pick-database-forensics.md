# Pick-database forensics

Concrete recipes for auditing a live trading-pick database before any strategy is called profitable. Written against the `ejaguiar1_stocks` estate (`at_local_picks`, `at_raw_picks`, `trading_picks`, `bt_backtest_trades` on `mysql.50webs.com`), but the checks generalise to any writer-fed pick table.

## Schema worth knowing

- `at_local_picks`: `id, symbol, direction, entry_price, take_profit, stop_loss, confidence, strategy, source_system, source_file, asset_class, status, exit_price, exit_reason, pnl_pct, signal_timestamp, created_at`; indexes on status, strategy, symbol, system, signal_ts.
- `bt_backtest_trades`: ~27M rows, `backtest_run_id, source_db, source_table, symbol, asset_class, direction, strategy, entry_price, exit_price, take_profit, stop_loss, entry_time, exit_time, pnl_pct, status, confidence`. **`entry_time` has no usable index** — a `GROUP BY month` on it kills the connection; iterate over `backtest_run_id` or bounded `LIMIT/OFFSET` slices with `SET SESSION max_execution_time`.
- Status values are `OPEN / ACTIVE / WON / LOST / CLOSED / EXPIRED` — there is no `RESOLVED` status. `status='RESOLVED'` returning error 1054 is usually a quoting bug, not a schema surprise.

## Defect 1 — mixed PnL units (exact detection)

```python
# ratio of stored pnl to the return implied by the prices; sign-flip for shorts
r = (exit_price - entry_price) / entry_price
if direction.upper().startswith("SHORT"):
    r = -r
ratios[strategy].append(pnl / r)           # only rows with pnl != 0 and both prices > 0
med = median(ratios[strategy])
scale = 100.0 if 0.5 <= med <= 2 else 1.0   # fraction -> percent, or already percent
```

Observed in one table: an equity strategy stored `0.0317` for a +3.17% move while a crypto strategy stored `2.7705` for a +2.77% move — ratio 1 vs 100 on the same move. If a strategy's ratio lands outside both bands, **refuse to score it** rather than guessing a scale.

## Defect 2 — pseudo-outcomes

`exit_reason` values that are not outcomes: `FORCE_CLOSED_TOXIC`, `RESOLVE_FAILED_MAX_RETRIES`, `STALE_NO_DATA`, `STALE_DATA_NO_PRICE`. They carry `pnl_pct = 0` and in one 6-month window were ~30% of all "resolved" rows. Never delete them silently and never average them in as flat — use the dual-convention rule below.

## Defect 3 — labels in the strategy column

Six values (`regime_accumulation`, `regime_crash`, `regime_mild_bear`, `regime_mild_bull`, `regime_strong_bear`, `regime_strong_bull`) come from `source_system='regime_terminal'`, `source_file='regime_terminal/data/active_signals.json'`. They are regime labels; clustering the strategy column against `source_file` is what reveals it. Ranking them as strategies produced a fake `+11%/trade` "winner". The same rows are useful as a **conditioning variable** (which regime each real strategy earned in).

## Decision rule that survived independent review

```
A = executed trades only          (drop flat rows)
B = all rows, flats booked at -cost
one-sided moving-block bootstrap on the NET mean, alpha = 0.025, block ~ n^(1/3)*2
EDGE       : p <= alpha and net > 0 under BOTH A and B
CONTESTED  : passes one, fails the other  -> report as contested, do not deploy
KILL       : upper CI below zero under both
```

Why both matter: one FX strategy read `+0.255%/trade` executed-only (p=0.0023) and `-0.082%/trade` on all-rows (p=0.98) — the same trades, opposite conclusions, purely from how its 74% flat rows were booked. Neither convention is "right"; the disagreement is the measurement.

## Cost model used (round-trip, bp of notional)

`FOREX 3, FUTURES 5, ETF 6, EQUITY 10, COMMODITY 10, STOCKS 12, BOND 12, CRYPTO 25, MEMECOIN 60`. State it beside any figure and subtract before calling an edge; re-state it when quoting someone else's number.

## Reporting shape

Per strategy and per asset class: `n_exec, n_flat (flat%), netA%, pA, netB%, pB, verdict`. Per asset class add the concentration caveat — a class can look positive off a single ticker (one equity class read `+1.33%` while 140 of its 190 executed trades were one strategy on one symbol).

## Resolution health is part of the audit

Count real (non-flat) resolutions per day before trusting any track record. A table can hold millions of all-time resolved rows while producing only 4-6 real outcomes a day; at that rate no new per-asset claim reaches significance in the near term. Report the stall as the finding rather than widening the window to manufacture n. Also count the recoverable backlog: rows with `exit_price > 0` but `pnl_pct` null or zero can be re-resolved arithmetically from data already on disk.

## Remote access pitfalls (each one cost real time)

- **Do not wrap a quote-bearing script in single quotes for ssh.** The inner quote closes the outer one, MySQL receives an unquoted identifier and answers `1054 Unknown column` — which reads like a schema problem instead of a quoting bug. Write the script locally, `scp` it, run it.
- **Base64-in-a-command is fine for short scripts and unreliable for multi-KB ones** (the echo echoes instead of decoding). Prefer `scp` for anything longer than a few dozen lines.
- **Never render any part of a credential file.** Regex masking still prints values on lines that have no key to mask. Print only line numbers, labels and value lengths. The authoritative credentials are the ones a working job already uses — read the default user out of that job's own code rather than re-deriving a user from the password file, and parse the password in-process with a strict regex, never echoing it. Repeated failed auth risks locking the account; do not brute-force pair combinations against a production host.
- **Verify the resolver is still running** (`exit_reason` families succeeding by day) — a live-looking dashboard can be frozen weeks back.
