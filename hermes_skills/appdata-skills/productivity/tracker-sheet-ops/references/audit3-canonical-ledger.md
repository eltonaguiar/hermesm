# Audit3 canonical ledger: headline PF / OOS numbers

The audit3 canonical ledger is the row-level source of truth for headline PF and OOS analysis on the OVERALL R-board (R1/R2). Prefer it over the raw MySQL dump for any split/statistic.

## Where the numbers live

- Row-level net ledger: `https://findtorontoevents.ca/audit/data/resolved_closed_picks_net.json` — top-level keys: `schema`, `generated_at`, `rows_sha256`, `cost_model.class_cost_bps`, `rows` (list of per-trade rows). Each row carries `asset_class`, `pnl_net_pct`, `pnl_gross_pct`, `cost_bps`, `closed_at`, `entry_price`, `symbol`, `status`, `exit_reason`.
- Class-level verdict ledger: `https://findtorontoevents.ca/audit3/audit3_ledger.json` — keys: `summary`, `classes` (list with `asset_class`, `n`, `pf`, `net_expectancy_pct`, `dsr`, `verdict`), `provenance`, `generated_at`. This is the cross-checked headline source (matches Koda-pinned sha256 `6b842323...`).

## Verification discipline (never cite unverified)

1. **Hash the fetched bytes** (sha256) and compare to the pinned hash in the board evidence. If it drifted, say so explicitly and use whatever snapshot you actually quoted. Live ledger has been stable at `6b842323f5db7df3...` (generated_at 2026-12-15T00:53:04Z, git 71eec7213fba).
2. Row-level file `generated_at` and `rows_sha256` are separate from the class ledger — check both; they regenerate on different schedules.
3. For a per-class PF table, recompute from rows (sum gross wins / |sum gross losses| on `pnl_net_pct`), don't copy the class-ledger PF into a different population without stating it.

## Cost sensitivity recipe (R2's 5bps / 2x items)

- Base PF per class from `pnl_net_pct`.
- 5bp RT stress: subtract 0.0005 from each net pnl, recompute PF.
- 2x measured-cost stress: subtract `class_cost_bps/10000` again per row, recompute.
- Observed: PF shift ≤0.002 across all 7 classes for both stresses → headline PF robust to cost-model uncertainty. Utility: `diag/pf_5bps_sensitivity.json` shape.

## OOS split recipe (R1, 60/40 by closed_at)

- Filter rows with `closed_at`, sort by it, cut at 60% → train, 40% → test.
- **Purge-gap pitfall:** purge gap = max hold. If you use GLOBAL max hold, one stale row (e.g. ~4,594h ≈ 191d in a 60d window) can wipe the entire test set to 0. The dump's hold fields can be stale/incorrect. Two remedies, use the audit3 canonical ledger (cleaner timestamps), and cap purge at per-class max hold or max(48h, class-typical).
- Report per-class train/test PF; uniform train→test degradation = no OOS edge (e.g. EQUITY 1.23→0.60, CRYPTO 0.90→0.71).
