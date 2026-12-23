# Strategy Hub evidence audit — timestamps, P/L, reproducibility

Use when reviewing the hub's financial evidence QUALITY (not the UX): what the numbers mean and what can be independently checked.

## Snapshot discipline
- Fetch the SERVED artifacts, not disk: `GET http://localhost:8099/strategies_hub.json?cb=<ts>` (+ `trade_log.csv`, `strategies.html`) and save them. sha256 vs `docs/strategy_hub/*` on the local checkout diverges because the service regenerates from another clone and changes between requests. Quote the snapshot's `generated_at` and row count with every finding.
- The page regenerates mid-session (row counts rose while reviewing). Re-fetch once, pin that generation, audit against it — never mix counts from different generations.

## Stamp quality (timestamps)
- `stamp_kind` splits the closed log: `intraday` (real clock), `date_only` (daily bar), `unknown` (no parseable stamp). Expect date_only ≈ 90%+ of rows.
- Date-only ET strings (e.g. "2026-12-04 19:00 EST") are DERIVED from 00:00 UTC (prior-day 19:00 ET); they are bar stamps, not fill times. Only intraday rows can answer "did the stop fire at 09:31?".
- Unknown-stamp rows (empty symbol/no timestamps, net_pct only) are unverifiable; exclude or fix them before using their averages.
- Open positions: entry may be date-only (hermes forward book) or intraday (cursor T-CONTROL-SPY); say which. `signal_ts` vs `entry_ts` only exists on some rows.

## P/L semantics
- Closed ledger rows are ALL realized (they carry exit_ts/exit_px/net_pct); net_pct is after round-trip cost, gross_pct before. State "ledger P/L is realized" on the page.
- Only open positions carry unrealized marks (Forward Lab / Live Signals): last close + unrealized net. Mismatches appear when the same book is rendered in two tabs with different freshness ("pending first mark" vs marked).

## Reproducibility levels
- Level 1 — internal recompute: the generator recalculates n/mean/t/PF from `evidence.trades[]`; check `headline` vs `ledger_vs_headline` ≈ 0.
- Level 2 — independent reproduction: requires code_path resolving to a repo file plus the exact cached bars. Rows without code_path (e.g., buffy submissions) are claims, not reproducible artifacts.
- Bracket exits need tp_px/sl_px/tie_break to be re-derivable; most trades record none.

## Deliverables
Quantify everything (counts, splits, examples), name the snapshot, and separate "verified internally" from "not independently reproducible".
