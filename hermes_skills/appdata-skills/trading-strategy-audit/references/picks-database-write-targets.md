# Which picks table to write, which to read, and why two of them are traps

Verified against the live schema, not inferred. Read this before any script that writes picks —
two of these tables will silently destroy or bloat your data.

## Write-target matrix

| table | role | evidence |
|---|---|---|
| `at_raw_picks` | **WRITE target** | append-only, 27 cols, `dedup_hash` indexed, survives rebuilds |
| `trading_picks_v2` | **READ ONLY** | `DROP TABLE`d and rebuilt every 6h by `build_clean_ledger_v2.py` |
| `at_local_picks` | **NEVER** | 153.7M rows, 17 cols, zero quality columns, actively bloating |
| `audit3_forward_observations` | right shape, unusable | frozen, no workflow calls the sync |

### `trading_picks_v2` is destroyed every 6 hours

It is rebuilt, not updated. Prove it with one query rather than trusting the pipeline docs:

```sql
SELECT CREATE_TIME FROM information_schema.TABLES
 WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='trading_picks_v2';
```

Measured: `create_time = 06:34:46` while the DB clock read `09:28:55`. **Anything INSERTed here is
gone within six hours.** It is the read side — it carries `clean_status`, which `at_raw_picks` does
not, because quality flagging happens *in* the rebuild.

### `at_local_picks` bloat: a NULL defeats a UNIQUE index

```
UNIQUE idx_dedup (symbol, direction, source_system, signal_timestamp)
                                          ^^^^^^^^^^^^^^^^ NULL on 19,995/20,000 recent rows
```

MySQL treats NULLs as **distinct** in a unique index, so the fourth column never collides and hourly
`INSERT IGNORE` re-appends forever: 153.7M rows growing ~3.4M/day at ~3% uniqueness. **Rule: never
write a NULL into a column that participates in a uniqueness constraint** — the constraint silently
stops constraining.

## `coinglass.db` — funding yes, open interest no

`coinglass_strategies/data/coinglass.db` (71 MB) has exactly five tables:
`portfolio_snapshots`, `positions` (13 rows), `ratios`, `signals`, `sqlite_sequence`.

Funding lives in **`ratios`**:

```
(ts, symbol, source, global_ratio, top_trader_account_ratio,
 top_trader_position_ratio, taker_ratio, funding_rate, created_at)
```

Two limits that kill any OI-based signal before it is coded:

1. **There is no open-interest column anywhere in the database.** `global_ratio`,
   `top_trader_*` and `taker_ratio` are long/short ratios — crowding proxies, not OI.
2. **Coverage is 60 distinct days** (`2026-09-30` → `2026-11-29`), 20 symbols, ~1,342 hourly
   observations each. Any test that depends on an earlier regime (e.g. the 2026 Mar–May
   negative-funding stretch) cannot be run on this file.

Measured funding sign split: 32.5% of observations negative. Applying a `7d cumulative ≤ −5%
annualized` filter over the available window yields **30 symbol-days, all in a single symbol
(TRXUSDT)** — a concentration failure by construction, before any t-statistic is computed.

## Carrier-cost arithmetic for carry trades

A pure carry book is legitimate; the question is never "is carry most of the P&L" but "does carry
alone clear the round trip". At a 26 bp round-turn cost:

| funding (annualized) | bp/day | breakeven holding period |
|---|---|---|
| −5% | 1.37 | **19.0 days** |
| −10% | 2.74 | 9.5 days |
| −15% | 4.11 | **6.3 days** |
| −20% | 5.48 | 4.7 days |

So a carry trade held ~3 weeks at −5% funding clears a 26 bp round trip by a thin margin (+2.8 bp),
and at −15% it clears comfortably. Do not kill a strategy for being pure carry — kill it only if the
carry-leg-divided-by-holding-period does not cover the cost.
