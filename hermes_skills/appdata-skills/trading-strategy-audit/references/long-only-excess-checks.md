# Long-only excess checks (champion-beat vs buy-and-hold)

When a candidate passes gates on per-trade stats, the decision-critical question for
a LONG-ONLY rule is whether it beats simply holding the same asset — not whether it
beats the weakest champion row. These checks are mandatory before any promotion claim.

## 1. Champion-beat is a different claim than B&H-beat

A long-only candidate can show a strong positive t against a class champion yet have
NEGATIVE excess vs buy-and-hold of the same underlying over matching windows.
Observed: BTC MTF candidate t=10.6 vs CRYPTO champion t=2.71 (looks like a decisive
beat), but per-trade excess vs holding BTC over identical entry→exit windows was
-0.98%/trade with t=-6.95 — the timing filter DESTROYED value even though BTC rose
1,100% over the period. Always compute both, report both, and never promote long-only
on champion-beat alone.

Compute excess as: `net_trade_return - (close[exit]/close[entry] - 1)` for each
trade, using the same entry/exit dates, net of the same cost. A significant negative
mean excess means the signal adds no timing value over the underlying.

## 2. Overlapping trades are implicit leverage — use non-overlap reconstruction for total returns

Strategies that generate one trade per qualifying bar (e.g. momentum/breakout with a
hold longer than the signal spacing) produce overlapping positions. Summing
concurrent positions as full-size exposure gives ~(hold/signal-interval)× leverage;
compounding that yields absurd totals (e.g. -100% on a strategy with +6.7% per-trade
mean) that are artifacts of the simulation assumption, not the signal. For an honest
portfolio-level or B&H comparison, reconstruct NON-overlapping positions (skip new
signals while a position is open) and compound those. Per-trade stats are valid as-is;
total-return claims must come from the non-overlap reconstruction.

## 3. Multiplicity bar: |t| > ~4.2, not 2

With a search space of thousands of parameter combinations (e.g. ~3,500 source-class-
strategy combos), the Bonferroni-corrected threshold is p < 1.4e-5, i.e. |t| > 4.2.
A candidate passing the usual gates at t≈2–4 is still plausibly data-snooping noise.
State the corrected threshold alongside any "beats champion" verdict.

## 4. Verify the champion is re-derivable before claiming a beat

If the hub champion row claims n>0 but has zero trade records in the ledger (not
re-derivable), the comparison is INCOMPARABLE — not a beat. Check the champion row's
ledger exists and reconciles before comparing against it.

## 5. Single-asset trade-level alpha ≠ portfolio allocation

Single-asset/single-stock signals (BTC momentum, one-stock RSI/breakout) are trade-
level alpha, not a sized multi-asset portfolio. State this caveat in every report;
sizing/correlation across assets is a separate, untested step.

## 6. Preserve artifacts against concurrent bot activity

The hub repo is actively rewritten by other agents/bots (rebase/checkout cycles can
wipe untracked files). After generating submission files, verify the rows in the
rendered `strategies_hub.json` (not just the file you wrote), and commit the artifacts
to a branch promptly — untracked working-tree files can vanish before you return to them.
