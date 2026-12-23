# Independent re-implementation audit checklist

When verifying a claimed trading edge, do not trust the shipped ledger or headline stats — rebuild the strategy from the raw bars with your own engine and diff digit-for-digit.

## Contract to enforce (hub/paper-trading convention)
- Signal evaluated at close of day t using ONLY data through close t; entry at OPEN of t+1.
- Stop-first tie-break: on a daily bar, if low<=stop AND high>=target (or stop only), exit at the stop price, never the target; check stop on every held bar before the time exit.
- Cost deducted exactly once per round trip (gross -> net); a 2x-cost sensitivity recompute must double, not triple, it.
- Time exit = N bars from ENTRY (entry day counts as session 1), not from the signal day.
- **One position at a time** — no re-entry while a position is open. This is the single most important guard.
- Clustered t: group by entry DATE (date only), df = n_clusters - 1, t = mean_cl/(sd_cl/sqrt(n_cl)).
- IS/OOS split on entry date at the stated cutoff (e.g. 2019-01-01); OOS stats computed only on trades with entry date >= cutoff.
- Per-symbol calendar merges (no cross-symbol misalignment when one market is closed).

## Read params from code, never from prose
Briefs and rule text drift. Extract the ACTUAL parameters (hold length, stop %, exit reason) from the engine code and verify against the ledger (e.g. a brief said 10-session hold/3.5% stop; code was 3 sessions/2% — ledger confirmed the code).

## Procedure
1. Write a from-scratch engine (do NOT import the audited engine's functions).
2. Re-derive every closed trade from raw bars: signal close t -> entry open t+1 -> exit per rule. Flag any entry_px mismatch > 0.1%.
3. Compare per trade vs the shipped ledger: entry_ts, side, entry_px, exit_px, net_pct (within 0.01pp), exit_reason. Count mismatches; report the first divergence explicitly.
4. Recompute headline stats (n, mean, clustered t, PF, OOS n/t) and compare to the claimed numbers. A last-digit difference (e.g. 0.314 vs 0.316) means the headline is stale — recompute from the ledger file, not the row.
5. Verify data hygiene: 0 NaN, 0 duplicate dates, no ffill/bfill in the read path.

## The overlapping-positions pitfall (biggest finder of false positives)
If a rule can fire on consecutive days while a position is still open (e.g. "any session in Sep 15-20" with a 10-session hold), an engine with NO open-position guard stacks overlapping trades — inflating n, clustered t, and PF. In a real case this took a strategy from 146 trades (t_cl 3.52, looked like a passer) to the contract-correct 36 trades (t_cl 1.22, below CANDIDATE). Always compute BOTH the shipped count and the single-position contract count; the contract count is the truth. A strategy engine that omits the guard is a correctness defect, not a style choice.

## Reproducibility
Make the engine re-runnable (a param for truncating the end date reproduces the snapshot-equivalent baseline; default = full data). Keep the comparison script and its output JSON next to the engine so the verdict (REAL / CORRECTED / INVALID) is independently checkable.
