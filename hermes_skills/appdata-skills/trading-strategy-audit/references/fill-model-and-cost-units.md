# Fill model, cost units, and the zero-cost-gate trap

Apply these before quoting any "does this strategy survive costs?" verdict.

## Verify the cost field's UNIT before applying any haircut
A `cost_bps` field is BASIS POINTS (1 bp = 0.01%), not a raw percent. Applying it as a raw percent over-charges by 100x and makes strategies falsely "die to cost" (observed: a pass set of 5/24 became 21/24 once the unit was corrected). Before applying any cost/slippage model, verify the unit by re-deriving one stored P&L: assert `net ≈ gross − cost_bps/100` (to ~1e-4) trade-by-trade. If the stored net already equals gross minus cBps/100, the P&L is net-of-fee and the field is bps — never treat it as a percent.

## A zero-cost field means the cost gate is a NO-OP — "survival" is an artifact
If a strategy's `cost_bps == 0`, the cost gate never penalizes it, so it "survives" at ANY cost scale. That survival is an empty-gate artifact, not proof. Check whether its stored P&L already embeds the real fee (e.g. net already contains ~20 bps while the field says 0) — if so, re-price it with the true fee before calling it a survivor. Never auto-promote a strategy on the strength of a cost gate that never fired for it.

## Conservative fill model recipe (date-resolution data)
1. Next-open slippage: add one adverse tick per side. Tick = max(0.01, 0.001 x price) for equities/ETFs; max(0.005, 0.001 x price) for crypto (symbol ends in -USD). Long: entry up one tick, exit down one tick.
2. Fees: subtract 2 x cost (both sides) at the verified unit.
3. Crypto funding: for -USD symbols add funding drag ~= 0.01%/day x hold_days.
4. Re-score BEFORE vs AFTER: mean net, win-rate, and a CLUSTERED t where cluster = number of distinct entry dates (use sqrt(N_clust)). Pooled t over-counts independence when many trades share few dates; clustering is the honest statistic.
Report per strategy: t_before, t_after, pct of trades that flip to a loss, survives (t_after >= 2). Name the 3 most-destroyed by delta-t.

## Data-shape traps (verify before computing)
- A net stored as a FRACTION vs a PERCENT — one strategy stored net as a fraction and needed x100. Check a sample against gross magnitude before aggregating.
- `side=None` on many trades — read the strategy-level `side`, not the per-trade field.
- `symbol=None` = multi-asset (universe lives in the spec); it gets zero slippage, so its "survives" is trivial/unverified — label it as such.
- Dateless trades — hold_days falls back to 1, which understates funding drag; count them and say how many were affected.
