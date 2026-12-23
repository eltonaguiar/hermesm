# Recent-window capital test

Use when a candidate's backtest looks strong but you must answer "does this edge survive recent market conditions?" before promotion. This is a final filter, not a replacement for the full audit funnel (ledger forensics → statistics → gates → capital scaling).

## 1. Extract the ledger and benchmark

- Read the trade ledger CSV (entry_utc, exit_utc, entry_px, exit_px, gross_pct, net_pct, side, symbol, stamp_kind).
- Record total trades, trades with price files (n_matched), trades missing price files (n_missing_price_file). If >50% lack price files, the candidate is UNEVALUABLE — report that instead of a verdict.
- Find the buy-and-hold benchmark from the repo's published benchmark file (e.g. docs/benchmark_sanity.json `bench` field for this strategy id).

## 2. Price-identity pre-check (run first)

For each trade carrying both entry_px and exit_px:
- implied = (exit_px - entry_px) / entry_px * 100
- flag if |implied - recorded_gross_pct| > 0.01 pp
- If any flagged: PRICE_INCONSISTENT — stop, do not proceed to statistics.

If no trades carry both prices: UNEVALUABLE.

## 3. Recent-window slice

- Parse entry_utc dates; sort ascending.
- latest_entry = max(entry_date); cutoff = latest_entry - N months (default N=6).
- recent = trades with entry_date >= cutoff.
- Report n_recent, share = n_recent / n_total as a percentage.

## 4. Compute and compare

On the recent slice:
- sum_net_pct = sum(net_pct)
- mean_net_per_trade = sum_net_pct / n_recent
- win_rate = share of trades with net_pct > 0
- Compare sum_net_pct vs benchmark_full_period: does sum_net_pct > benchmark_pct?

## 5. Verdict rules

| Condition | Verdict |
|---|---|
| sum_net_pct <= benchmark_pct AND n_recent >= 10 | FAIL — edge does not survive recent window |
| sum_net_pct > benchmark_pct AND win_rate >= 50% | PASS provisional — subject to full gate |
| n_recent < 10 | INDETERMINATE — too few recent trades |
| n_missing_price_file / n_total > 0.5 | UNEVALUABLE — cannot verify against real prices |

## 6. Cite the numbers

Always print, beside the verdict: n_total, n_matched, n_recent, sum_net_pct, mean_net_per_trade, win_rate_pct, benchmark_pct, and the N-month window used. A verdict without these figures is not auditable.

## Example

EQ-03: n=211, matched=44 (20.8%), n_recent=21 (6m), sum_net=+52.92%, mean=+2.52%/trade, WR=66.7%, bench=9.3% → surface PASS on recent window but UNEVALUABLE on price verification (79% missing price files).

ETF-SWEEP-1: n=765, matched=765 (100%), n_recent=18 (6m), sum_net=−10.97%, mean=−0.61%/trade, WR=38.9%, bench=9.0% → FAIL on recent-window capital test despite passing DSR raw (0.9999) and clustered t (5.83).
