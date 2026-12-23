# Executing a written strategy spec on real bars

For when the artifact is a specification (a markdown strategy doc with a `target_weights`-style function)
rather than a repo: you must turn prose into running code and measure it before believing any number in it.

## Harness shape

Two files are enough: a backtester and a spec runner.

- `backtest.py` — load adjusted daily bars per ticker, walk the trading calendar, call the strategy's weight
  function with data sliced up to the decision date, fill on the next bar, charge the stated cost per side,
  and emit CAGR / maxDD / Sharpe / worst-12m / hit / turnover. Return the net stats and the turnover the
  cost was charged on, so a zero-turnover run is visible rather than looking like a flat strategy.
- `run_spec.py` — regex out the fenced python block under `## Implementation`, `exec` it in a clean
  namespace, pull `target_weights`, read the universe, and run three windows: in-sample, out-of-sample, full.

Call the strategy with the argument type the spec's docstring declares. If the contract says
`datetime.date`, pass `d.date()`; a pandas `Timestamp` against a `DatetimeIndex` comparison raises
`Cannot compare Timestamp with datetime.date` and that is the harness's fault, not the spec's. If the spec
still crashes on the documented type, that *is* the spec's fault — a claimed fix (`normalise with
pd.Timestamp`) that does not appear in the shipped code is a defect to report, not to patch silently.

## Silent-zero failure modes (all produce 0.00% CAGR with no exception)

- **Column names.** `yfinance` with `auto_adjust=False` returns `Adj Close` with a space. Lowercasing alone
  leaves `adj close`, the strategy's `df['adj_close']` raises or returns nothing, and every call yields `{}`
  — an equity curve of exactly zero. Normalise to `str(c).lower().replace(" ", "_")` on load and cache.
- **Universe scraping.** Pulling `[A-Z]{2,5}` tokens from a `## Universe` section picks up `US`, `ETF`,
  `ADV`, `OHLCV`, `AUM` from the prose. Prefer the `UNIVERSE = [...]` literal inside the implementation
  block; fall back to the section with a stoplist. Fetch failures for junk tickers are noise that hides the
  real load result.
- **Date filtering inside the spec.** A spec that filters `df[df['date'] <= as_of]` assumes a `date` column
  that an index-based DataFrame does not have; check which the spec expects before blaming the data.

Any of these makes a decent strategy look worthless, and a worthless one look identical. Assert turnover > 0
and at least one non-null weight before reading the metrics.

## Benchmark parity is mandatory

Run the same windows on the benchmark (SPY or the stated index) as buy-and-hold. Without it you cannot
tell a survivor from beta. Reported honestly, a typical outcome is: in-sample the strategy beats the index
on Sharpe, out-of-sample the index wins on both CAGR and Sharpe, and the strategy's only durable advantage
is a shallower drawdown. Say that in those words; it is a risk-control result, not an edge.

## Reporting the field

Prefer a compact per-spec line (IS CAGR / DD / Sharpe | OOS CAGR / DD / Sharpe) over prose, put the
benchmark in the same table, and list separately the specs that could not run at all with the exact error.
A spec that lost its implementation block during a revision round scores perfectly with a text judge and
is worthless in practice — that gap is the finding.
