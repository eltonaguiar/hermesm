# Dashboard / leaderboard audit

When the evidence is a live dashboard or a copy-trading leaderboard rather than a repo-held CSV export (for the export case use `picks-export-audit.md`), work this procedure before quoting win rate, PF or "best system".

## Procedure

1. Open the dashboard with browser tools and take an accessibility-tree snapshot (`snapshot -i`).
2. Find the system leaderboard rows: rank, system name, trades, WR, PF, median, concentration, expectancy, last pick, status.
3. Extract the forward trades: open positions with system, P/L, winners/losers.
4. Classify every system into one bucket:
   - **DEAD** — stopped trading, no recent activity. Do not mirror; archive permanently.
   - **MONITORING** — active but not yet cleared for sizing. Watch, do not size.
   - **ACTIVE** — currently trading. Check metrics before mirroring.
5. Disqualify on any of these:
   - 100% WR with 0 closed trades — likely stale or open positions, not verifiable
   - n < 100 — statistically insufficient
   - PF < 1.5 — net-negative or breakeven at realistic costs
   - WR < 50% — worse than random
   - MDD > 20% — drawdown beyond reasonable risk
   - DEAD status

## Two rules that decide most cases

**The best mirror is not the highest win rate.** A system at 72.2% WR that is DEAD with 82% concentration is riskier than one at 58.1% WR, MONITORING, with 2,425 trades. Rank on trade count and status first, performance second.

**Never quote headline aggregates without recomputing from rows.** A "+152.19% total PnL" across 2,425 trades routinely hides concentration or an exit-mix problem that dilutes the edge — one exit label can carry ~40% of closes while contributing nothing. Recompute per-trade net from the rows, apply the cost grid, and check the exit mix before repeating any headline number.

## Failure mode this catches

A leaderboard where the top row is a stopped system with a perfect win rate and no closed trades. It looks like the best performer and is the least verifiable thing on the page.
