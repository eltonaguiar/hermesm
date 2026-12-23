# Validating a backtest engine against itself

Before quoting any library's performance number as a measurement, prove the library agrees with a
reference implementation you wrote. This is cheap (one trivial rule, one dataset, five
implementations) and it is the only way to know whether a later "edge" is the market or the harness.

## The harness

One rule, one dataset, one metrics function, N engines.

1. **Pick a rule with no degrees of freedom** so the comparison cannot be tuned into agreement —
   e.g. *long the index when close > 200-day SMA, flat otherwise*.
2. **Lag the signal one bar everywhere** (`signal.shift(1)`). Without this an engine may fill on the
   bar whose close produced the signal, and every engine will disagree for a reason you did not test.
3. **Write the baseline first, in numpy/pandas only.** It is the reference; every library is compared
   against *it*, never against another library.
4. **Compute metrics in ONE function** (CAGR, max drawdown, Sharpe at rf=0, bar count) and feed every
   engine's return series through it. If each engine reports its own metrics you are comparing metric
   definitions, not strategies.
5. **Record wall-clock seconds per engine** — a 3 s vectorised engine and a 0.02 s metrics library are
   different tools with different places in a workflow.

Skeleton:

```python
def metrics(ret):                      # one implementation, used for every engine
    ret = ret.dropna()
    eq = (1 + ret).cumprod()
    years = len(ret) / 252
    return dict(cagr=eq.iloc[-1] ** (1/years) - 1,
                mdd=(eq / eq.cummax() - 1).min(),
                sharpe=ret.mean() / ret.std() * 252**0.5,
                bars=len(ret))
```

## What the disagreement looked like

Same 1,255 daily bars, same 200-day trend rule, lag-1 signals:

| Implementation | CAGR % | MaxDD % | Sharpe | Verdict |
|---|---|---|---|---|
| hand-rolled baseline | 10.96 | −10.02 | 1.019 | reference |
| `quantstats` (fed the baseline series) | 10.96 | −10.02 | 1.019 | exact — metric library, no execution model |
| `ffn` (fed the equity curve) | 10.93 | −10.02 | 1.02 | agrees; CAGR day-count convention only |
| `vectorbt` (5 bp fees) | 9.25 | −11.98 | 0.87 | differs |
| `vectorbt` (fees = 0) | 9.46 | −11.8 | 0.888 | **still differs → not a cost effect** |
| `bt` (algo stack) | 9.31 | −11.69 | 0.888 | differs |

Two conclusions:

- **Metric-only libraries agree exactly; execution engines do not.** `quantstats`/`ffn` take a return
  or equity series and compute, so feeding them the baseline is a pure arithmetic check. `vectorbt` and
  `bt` own fill timing, position accounting and fees, and land ~1.5 pp of CAGR away on identical signals.
- **A fees=0 run attributes the gap.** Moving vectorbt from 5 bp to 0 bp changed CAGR by 0.21 pp of the
  1.71 pp gap, so the residual is fill/accounting semantics. Run the zero-cost variant before writing
  "costs explain the difference".

## Library API traps that silently change the number

Each of these produced a wrong or missing number without raising anything you could recognise as
"wrong answer":

- **`ffn.calc_stats` wants a price / NAV series, not returns.** Fed daily returns (which go negative)
  it returns `cagr=inf`, `max_drawdown=-inf`, `sharpe=nan` — numbers that look like a broken strategy.
  Feed `(1 + ret).cumprod()` instead. Any metrics library that reports `inf`/`nan` on plausible input is
  usually being handed the wrong quantity, not failing.
- **`bt` 1.1.x has no `bt.indicators` module** — only `bt.algos`. Build the rule as a boolean selection
  matrix and use the algo stack:
  `bt.Strategy(name, [bt.algos.SelectWhere(sig), bt.algos.WeighEqually(), bt.algos.Rebalance()])`.
- **`bt.Backtest(...).run()` returns `None`.** The entry point is the module-level `bt.run(bt.Backtest(...))`.
  A `None` result then fails downstream as `'NoneType' object has no attribute 'strategy'`, which reads
  like a broken backtest rather than a wrong call.
- **`bt`'s result `.prices` is a `Series` for a single-security strategy** and a `DataFrame` for
  multi-asset. `prices.columns` raises `'Series' object has no attribute 'columns'`; branch on
  `hasattr(prices, 'columns')`.
- **`vectorbt.Portfolio.from_signals` does not lag for you.** Pass `entries`/`exits` already shifted
  (`(close > ma).shift(1).fillna(False)`), or the portfolio trades the bar that produced the signal.
- **`talib` and a pandas rolling mean agree to the last bit** (`max_abs_diff = 0.0` on a 200-period SMA).
  When an indicator library and a hand-rolled series disagree, the bug is in your alignment, not the library.

## The null is not zero — random entries inherit market beta

A permutation control that compares the strategy to *random entry timing* must be read against the
null's own mean, not against zero. Measured on a rising window: the rule's full-sample Sharpe was
**1.019**, 300 random-entry permutations averaged **0.612** with a p95 of **0.999**, giving
**p = 0.04**. The rule cleared the 95th percentile by 0.02 — barely — and most of its absolute Sharpe
was simply being long a market that went up.

So report `real_sharpe`, `null_mean`, `null_p95` and `p` together. A Sharpe of 1.0 in an equity bull
window is approximately the null; the same Sharpe through a drawdown is not.

## Limits

- This harness validates **agreement**, not profitability. Two engines agreeing on a number says nothing
  about whether the rule has an edge.
- Combinatorial purged cross-validation was **not** completed in this harness — `skfolio`'s
  `CombinatorialPurgedCV.split` rejected the input across several attempts. Do not cite CPCV as run
  until a full path executes end to end and prints per-path Sharpes.
