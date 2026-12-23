## When to Use

Use when the Section 4 board (e.g. R2 cost-model item) or any audit review asks for a PF sensitivity under a uniform cost add-on (5 bps / 2x stress) computed from the row-level closed-picks ledger.

# PF-under-cost sensitivity recipe (R2 cost-model work)

Compute per-class profit factor under a uniform cost add-on from the row-level audit ledger, when the board asks for a 5 bps (or 2x stress) sensitivity.

## Steps

1. Fetch the row-level net ledger: `https://findtorontoevents.ca/audit/data/resolved_closed_picks_net.json` (meta dict; rows live under the `rows` key — the bare URL returns the meta dict, not a list).
2. Record provenance before trusting numbers: `generated_at`, `rows_sha256`, and the meta sha of the payload you fetched — the live sidecar drifts (Koda flagged a pinned-snapshot-vs-live mismatch), so always state which snapshot the sensitivity is computed on.
3. Rows have `asset_class` (not `class`), `pnl_gross_pct`, `cost_bps`, `pnl_net_pct`. Net PnL already has the per-row round-trip class cost deducted.
4. Class cost table lives at `cost_model.class_cost_bps` (e.g. CRYPTO 9.97bp, EQUITY/ETF/BOND 5bp, FOREX 2bp).
5. PF = gross wins / gross losses (infinite if no losses).
   - base = PF(pnl_net_pct)
   - +5bp RT = PF(x - 0.0005 for x in pnl_net_pct)
   - 2x stress = PF(x - class_cost for x in pnl_net_pct)  # cost applied a second time
6. Report per class: n, base, 5bpRT, 2x stress.

## Known result (2026-12-15, 9,768 rows)

- 5bp RT is immaterial vs class cost: PF shift ≤0.001 across all 7 classes.
- CRYPTO 0.811/0.811/0.811 n=7,836; EQUITY 1.041/1.041/1.041 n=1,012; ETF 1.011/1.010/1.010 n=600; FOREX 0.425 n=258; BOND 0.581 n=37; COMMODITY 0.278 n=20; FUTURES 2.348 n=5.
- Conclusion to carry to the board: a uniform 5 bps is not a meaningful promotion gate — only measured fills would change verdicts; label any 5bps figure as a comparability sensitivity, not a measured cost.
