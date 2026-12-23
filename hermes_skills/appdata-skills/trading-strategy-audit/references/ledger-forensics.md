# Ledger forensics — recompute the record before judging the strategy

Use when a repo hands you a trade ledger (`trade_log.csv`, `all_trades.json`, a pick
ledger) and a claim about what it proves. The order matters: integrity first, then
statistics, then the verdict. Reporting a mean before checking the row census is how
a bad ledger gets quoted as evidence.

## 1. Census the ledger before computing anything

Record and publish these counts next to the results, not in a footnote:

- total rows vs rows carrying a return
- duplicate rows: group by `(strategy_id, symbol, entry_ts, exit_ts, side, entry_px, exit_px, net_pct)`.
  Report two numbers — **excess** rows (groups' size minus one) and **rows sharing a signature** —
  they differ by a factor of ~2 and quoting one as the other looks like an error.
- timestamp provenance: `date_only` vs `intraday` vs unknown, as a percentage. Date-only
  stamps cannot prove a signal was not computed from the same bar's close; that is the
  real look-ahead question, and it is stronger than "the paper trading might cheat".
- zero-hold rows (entry and exit on the same bar) as a share — count them only when the
  hold field is present; treating a blank as 0 inflates this by ~6 points on a real ledger.
- rows with no exit price but a non-null return.
- returns beyond ±100%: a per-trade return below −100% is impossible without leverage and
  is a data defect, not a loss.
- execution tier census: rows tagged live/paper-forward versus backtest. A "live pick
  record" is often >99% backtest rows; quote the split before using the word live.

## 2. Statistics that survive dependence

- mean, median, win rate, profit factor, and the win/loss size ratio together. A positive
  mean with a ~zero median and a double-digit standard deviation is a fat-tailed
  distribution, not an edge; say so.
- **day-block bootstrap**, not trade bootstrap: resample whole exit-days with replacement
  and recompute the mean. Trades from one day share market state, so a trade-level CI is
  too narrow. Report the CI and the number of day blocks.
- naive t-statistic is fine to print, labelled as assuming independence, specifically to
  show how much the assumption inflates significance. Do not present it as the evidence.
- Deflated Sharpe needs a trial count. If the registry itself disputes the count
  (e.g. 120 / 154 / 362 / 658 variants), compute the haircut at both ends and show the
  range; a single DSR number implies a precision the record does not have.

## 3. Never compound a per-trade return series

Per-trade `net_pct` is return on notional, with no position size recorded and overlapping
entries. Compounding it produces overflow or crosses zero, so an equity curve and any
CAGR/MaxDD derived from it are artefacts. Check for any trade below −100%: if present,
equity crosses zero and compounding is **undefined** — publish that sentence instead of a
curve. Real portfolio accounting needs size, exposure, correlation and capacity per trade.

```python
if (net < -100).any():
    note = "compounding undefined: sub-notional losses cross zero"
```

## 4. Grade the outside claims, do not restate them

When a review or a model hands you claims about the ledger, tabulate each one as
confirmed / partly true / refuted / not proven, with the recomputed value beside it.
Common patterns: a plausible win rate taken from a 12-trade subset (right ballpark,
meaningless sample); a "zero-PnL rows" percentage that does not reproduce (count exact
zeros and |net| < 0.01 separately); a strong conclusion ("an index will beat this") that
the data only supports in the weaker form ("no row earned capital authorisation").

Record who produced the review and which reviewers failed to answer — silence is not
agreement, and an errored model must not be counted as endorsing the conclusion.

## 5. Ship the recomputation, not the conclusion

Publish a stdlib-only generator (`tools/build_evidence.py`) plus its JSON output, so any
reader can rerun the numbers against the published CSV. Pandas-free keeps it runnable in
a bare CI image, and every figure on the page then traces to a line of code rather than
to prose written by an agent.
