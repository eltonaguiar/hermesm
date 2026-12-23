---
name: audit-ledger-json
description: Efficient analysis of audit ledger JSON files (audit3_ledger.json and friends) - replaces the ~191x/week repeated inline JSON queries with one CLI.
version: 1.2.0
author: Hermes Agent
license: MIT
tags: [audit, ledger, json, analysis, finance, trading, performance]
---

# Audit Ledger JSON Analyzer

`audit_dashboard/data/audit3_ledger.json` was read ~191x per week with a fresh inline
Python snippet every time. Use the committed CLI instead of rewriting the snippet.

## When to Use

- Reading `audit3_ledger.json` (or another `audit*_ledger.json`)
- Extracting summary / kill-rate / coverage numbers
- Breaking excluded rows down by asset class or exit reason
- Checking a single reason's win rate and worst symbols

## The Tool

`tools/analyze_ledger.py` (committed in `findtorontoevents_antigravity.ca`):

```bash
python3 tools/analyze_ledger.py                      # full human-readable breakdown
python3 tools/analyze_ledger.py --summary            # headline numbers
python3 tools/analyze_ledger.py --summary --json     # machine-readable
python3 tools/analyze_ledger.py --class CRYPTO       # excluded rows for one class
python3 tools/analyze_ledger.py --reason invalid_row # one reason + its detail
python3 tools/analyze_ledger.py path/to/other_ledger.json
```

Defaults to `audit_dashboard/data/audit3_ledger.json` when no file is given. Exits 1
with the available options listed when a class or reason name is unknown.

## File Structure (learned the hard way)

The ledger is a **dict, not a list of trades** - `json.load(...)` then `for t in ledger`
iterates string keys and dies on `t.get(...)`.

```
schema, generated_at, source, source_generated_at, not_money_ready_disclaimer,
conventions,
summary:              # CELL-level verdicts over strategy cells
  n_rows, n_cells_total, n_cells_tested, n_proven, n_candidate, n_weak,
  n_kill, n_insufficient, kill_rate_pct, n_proven_symbols, ... 
coverage:             # ROW-level counts over closed picks
  denominator, scored_rows, total_closed_picks, valid_closed_picks,
  unscored_rows, scored_share_of_total_pct, window, resolver_anomalies,
  excluded_summary:
    total, by_reason, by_class, by_class_and_reason, reason_detail, notes
selection_alpha, forward_gate
```

Two traps:

1. **`summary` is about cells, `coverage` is about rows.** `n_kill`/`n_weak` count
   strategy cells (7 / 58 today), not trades - a "win rate" computed from them is
   meaningless. Kill rate 10.77% = 7 kill / 65 cells tested.
2. **Per-row breakdowns are nested under `coverage.excluded_summary`**, not at the
   top of `coverage`. `coverage.by_reason` and `coverage.by_class` do not exist;
   `coverage.excluded_summary.by_reason` / `.by_class` / `.reason_detail` do.

`reason_detail.<reason>` carries `n`, `win_rate`, `mean_pnl_pct`, `sum_pnl_pct`,
`long`/`short`, `top_symbols`, `first_closed`, `last_closed` for each excluded cohort
(auto_expired, invalid_row, mirror_duplicate, non_performance_exit, paper_trade).

## Quick Inline Query (when you only need one number)

```bash
python3 -c "import json;d=json.load(open('audit_dashboard/data/audit3_ledger.json'));c=d['coverage'];print(c['scored_rows'],'/',c['total_closed_picks'],'scored; kill rate',d['summary']['kill_rate_pct'],'% over cells')"
```

## Caveats

- `cohorts_overlap` is true: a row can be both integrity-excluded and auto-expired,
  so reason counts sum to more than `excluded_summary.total`. Do not add them up.
- auto_expired rows have win_rate 0.0 and pnl 0.0 by construction (timeout, not a
  win or a loss) - they are dropped before scoring, never counted against a strategy.
- The ledger is NOT money-ready evidence: `not_money_ready_disclaimer` in the file
  says so, and `n_proven` is 0. A passing class is not a passing strategy.

## Live endpoints and the row-level closed-pick ledger

The dashboard data is published; download the live copy instead of trusting a checkout
(the local clone's data dir can be days behind):

- `https://findtorontoevents.ca/audit/data/audit3_ledger.json` — this ledger (cell/class verdicts)
- `https://findtorontoevents.ca/audit/data/resolved_closed_picks_net.json` — the row-level
  canonical closed-pick ledger the ledger is built from (~3.6 MB): dict with `schema` (`audit.canonical.v1`),
  `generated_at`, `counts` (`input_rows`, `kept_rows`, `excluded_rows`, `excluded_by_reason`:
  invalid_row, mirror_duplicate, non_performance_exit, paper_trade, quarantined_ledger), `classes`,
  `cost_model`, `rows_sha256`, and `rows[]` = {id, join_key, entry_price, symbol, asset_class,
  direction, strategy, source_system, closed_at, exit_reason, pnl_gross_pct, pnl_net_pct, cost_bps,
  won, lost, pnl_pct, status}. Use this (not the cell summary) for per-trade simulations / equity curves.
- `https://findtorontoevents.ca/audit/data/strategy_perf_by_class.json` — broader DB-side
  per-(class, strategy) tracking (`by_class`, ~1,085 cells); NOT the same cost-adjusted population and
  includes much more history than the canonical ledger.
- `https://findtorontoevents.ca/audit/data/dashboard_data.json` — full ~22 MB payload;
  `picks.recent_closed` carries take_profit / stop_loss / exit_price.

**Price-scale corruption trap in the row-level ledger.** A small number of rows carry an
entry price wrong by orders of magnitude and therefore +/-hundreds of percent of pnl (measured
2026-12-22: 21 of 8,457 rows, e.g. ETHUSDT entry 59.41 with exit 1,544.26; BNBUSDT entry 5.561
with exit 433.2; SOLUSDT entry 1,565.05 at -96.3%; WIFUSDT SHORT entry 0.1142 at -99.1%).
Nine positive rows added +3,447.55 %-points, flipping the published CRYPTO row from
PF 0.8638 / sum -1,447.55% (clean) to PF 1.1156 / sum +1,292.91%. Filter them before computing
any class statistic (`pnl_net_pct` outside [-30%, +50%]), verify against dashboard_data's
TP/SL/exit, and list what you dropped. Full simulation recipe: `class-strategy-review` →
`references/top_strategy_simulation.md`.

## Locating the scripts

`analyze_ledger.py` and `probe_models.py` live in the `tools/` of the
findtorontoevents checkout at `C:\Users\zerou\findtorontoevents_antigravity.ca\tools\`.
Before reporting a script missing, check that checkout's `tools/` directly -
searching diag/, other clones, or skill dirs and concluding 'missing' is wrong;
several clones of this repo exist on this host and only one carries the file.
