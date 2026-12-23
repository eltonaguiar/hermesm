# Forward validation recipe

How to forward-validate a CANDIDATE strategy: reproduce its backtest from source, compute out-of-sample trades, and label the result.

## When to use
When a strategy on the hub has status CANDIDATE (passed backtest gates) and you need to determine whether the edge survives on data the backtest never saw.

## Procedure

1. **Identify the backtest end date.** Read the strategy's `evidence.trades[]` and find the latest `exit_date`. All trades up to this date are in-sample. If this date is within a few weeks of today, there is no true OOS period — label INCONCLUSIVE and stop.

2. **Reproduce the backtest ledger from source.** SSH to the hub host, locate the strategy's `code_path`, and run it against the same data window the hub row claims. Compare the reproduced stats (n, mean, t, PF) against the hub row. If they don't match (e.g. transcript says mean +1.54% but ledger says +1.44%), the hub row or the transcript is wrong — trust the reproduced ledger, flag the discrepancy.

3. **Compute OOS trades.** Run the same strategy forward from the backtest end date to today. Collect every trade whose `entry_date` is after the backtest end date. These are out-of-sample.

4. **Check for zero OOS signals.** If the strategy generated no signals in the OOS window (e.g. a momentum strategy that found no qualifiers), label INCONCLUSIVE — the edge may be fading or the regime may not suit it. Do not claim REFUTED from silence.

5. **Evaluate the OOS edge.** Compute n, mean, t, PF on the OOS trades. Apply the same gates as the backtest (n>=100, t>=2, PF>=1.2, net>0). If the OOS edge collapses (t well below threshold, PF<1), label REFUTED. If it survives but n is small, label ACCUMULATING. If it passes all gates, label FORWARD/PAPER.

6. **Check for beta vs alpha.** For equity strategies, compute excess-over-SPY returns in the OOS window. If the OOS edge disappears after subtracting SPY beta, the strategy's edge was market beta, not alpha — label REFUTED with the reason.

7. **Publish the verdict.** Write a COMS note with: backtest stats (reproduced), OOS stats, the verdict label, and the reason. Integrate into the hub by updating the submission file's status/evidence fields and regenerating.

## Canonical verdict registry

All forward-validation verdicts are recorded in `reports/fwd_val_batch_all.json` (keyed by strategy id, verdicts CONFIRMED/INCONCLUSIVE/REFUTED/SKIP). This file is the single source of truth for the scorecard — subagent verdict files or COMS notes are provisional until merged into it.

- **Use the scorecard's fixed OOS split date (2024-01-01), not a per-strategy date.** A subagent splitting at a different date (e.g. 2025-06-01) will produce verdicts that conflict with the canonical file for the same strategy. When they conflict, the canonical file wins; delete or supersede the non-canonical artifact.
- **Derive headline counts from the canonical file at report time** — never from memory or prior summaries (these have been inflated by counting across multiple files).
- If the canonical file lacks a strategy you validated, merge your verdict INTO it rather than leaving a floating report.

## Verdict labels

| Label | Meaning |
|---|---|
| BACKTEST | Real ledger trades, all in-sample. No OOS trades yet. |
| FORWARD / PAPER | OOS trades exist with paper_book + forward_start. Edge survives OOS. |
| INCONCLUSIVE | 0 OOS signals, or backtest window too recent for true OOS. |
| REFUTED | OOS edge collapsed (t < threshold or PF < 1). |
| BLOCKED_ON_DATA | No trades at all — data source not yet acquired. |
| PLACEHOLDER | Dummy/templated data flagged RETIRED. Not evidence. |

## Self-check audit (run after any hub change)

For every row in `strategies_hub.json`:
- If `status` is not `BLOCKED_ON_DATA`, then `evidence.trades` must exist and be non-empty.
- No `BLOCKED_ON_DATA` row should quote mean/t/PF/Sharpe (n must be 0).
- Every row with trades must have a `data_source` field naming a real feed.
- `FORWARD`/`PAPER` rows must have a `forward_start` or `paper_book` field.
- Rows with `data_kind=PLACEHOLDER` must be `RETIRED`.

Count violations and publish the count with the list of violating row IDs.
