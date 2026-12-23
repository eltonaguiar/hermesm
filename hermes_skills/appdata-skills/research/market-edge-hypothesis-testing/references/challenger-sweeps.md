# Challenger sweeps: beating the class incumbent with a gate-graded ledger

Use when the ask is "beat our best strategy per asset class". The deliverable is a trade ledger a
validation gate can judge, not a table of PFs you computed yourself.

## Procedure

1. **Read the incumbent's honest number first.** Take it from the intrabar/forward source, not a sleeve
   headline: on one estate the daily number was 17x the honest PF on the same book (ETF daily 1.416 vs
   intrabar 0.080). "Beat 1.03" and "beat 1.4" are different tasks, and the honest one leaves far more
   room for a challenger to look good for the wrong reason.
2. **Pre-register parameter-light variants, in the runner's own docstring, before running.** No grid
   over lookbacks: a grid turns one idea into dozens of trials, and then the deflation bar eats the
   winner you were hoping to find.
3. **Signal on bar close, fill at the next bar's open, both sides.** An exit that fills on the signal
   bar is the alignment leak Gate 0 exists to catch — write the loop so an exit can never share the
   entry bar's index.
4. **Charge the repo's own cost model per trade** (`alpha_engine/backtest/costs.py`;
   `CryptoCostModel.conservative` = 10 bps taker + 10 bps slippage per side ≈ 40 bps round trip) and
   stamp it into every row (`cost_model: "crypto_conservative_40bps_rt"`) so a later reader cannot
   double-charge it or pretend the result was gross.
5. **Count trials as variants × symbols** and pass that number to the gate explicitly. Seven variants
   over eight symbols is 56 trials, not 7.
6. **Let the gate decide, and publish rejects.**

## Measured outcome (shape of the honest answer)

Crypto, 4h bars, 3 years, 8 majors, 40 bps round trip, 56 declared trials:

| variant | n | WR | PF | total |
|---|---|---|---|---|
| MA50200_LS | 310 | 0.326 | 1.410 | +701% |
| DONCH20_L | 563 | 0.352 | 1.073 | +120% |
| KELT_LS | 1152 | 0.340 | 1.045 | +120% |
| DONCH20_S | 639 | 0.382 | 0.897 | -212% |
| TSMOM30 | 4458 | 0.264 | 0.865 | -921% |
| BBZ2_LS | 1916 | 0.615 | 0.731 | -1181% |
| RSI2_L | 955 | 0.547 | 0.684 | -331% |

The winner beats the class baseline (PF 1.028) and still rejects: DSR 0.405 against a 0.95 bar, class
PBO 0.2. Seven of seven reject. A high-WR variant (BBZ2 0.615, RSI2 0.547) with PF < 1 is the classic
trap — win rate says nothing once losses are larger.

The report line that matters: *"the sweep found nothing; the PF is the multiple-testing artefact."*

## Gate ledger schema — check `ledger.load.used` before reading any verdict

The validation gate (`tools/copy_trading_validation_gate.py`) reports `insufficient_data` rather than an
error when it drops every row, so a silent schema miss reads as "no edge" instead of "you built the
file wrong".

- Close time is read from `closed_at`, then `closed`, then `exit_at`; a parse failure counts as
  `dropped_no_time`.
- **Epoch milliseconds are dropped.** `datetime.fromtimestamp(1797192000000)` raises OverflowError,
  which the parser swallows into `None`. Emit ISO strings (`2026-12-13T00:00:00Z`) or seconds — never ms.
- Require `input == used` and `dropped_no_time == 0` before quoting anything; with `used == 0` the
  `strategies` list is empty and the overall verdict is meaningless.
- Return codes: `2` is a real verdict path (reject/insufficient), not a crash — read stdout JSON, not the
  exit code.
- Accepted return fields: `net_ret_pct` / `ret_pct` / `net_return`, or `pnl` over `notional_usd`, or
  `entry_px`/`exit_px` + `side`.

## Runner shape that avoids the usual mistakes

- Pure stdlib (urllib + lists) is enough for a 50k-bar sweep and dodges the venv/pandas question entirely.
- Cache bars to disk per symbol (`bars4h/<SYM>.json`) — a 3-year 4h pull is 7 paged requests per symbol
  against Binance and should happen once, not per iteration.
- Keep the trade segmentation loop explicit: `pos` from the previous close decides the fill bar, and the
  loop advances `i = j` when a trade closes, so overlapping trades on one symbol cannot be emitted.
- Report per-variant n / WR / PF / avg% / total% / sd% from the same rows that go into the ledger, so the
  summary and the gate cannot disagree.
