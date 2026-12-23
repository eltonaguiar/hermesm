# Continuous strategy discovery lane

The recurring "keep finding strategies and testing them on open markets" loop: a harness in a lane
directory, one hypothesis per iteration, an append-only log, and a cron job that keeps it running.

## Where the rules live

- The repo protocol is `docs/STRATEGY_DISCOVERY_PROTOCOL.md` in the trading repo. Read it before
designing a lane: it fixes the novelty gate (|rho| < 0.2 vs the existing library), the cost table,
walk-forward expectations, and the submission checklist.
- The working checkout can lag origin/main - read `origin/main:<path>` when the file matters.

## Lane layout

```
<lane dir>/daily_ohlcv.json      cached bars
<lane dir>/discover.py          harness (families, backtest, stats)
<lane dir>/results_<ts>.json     per-iteration artifact
<lane dir>/ITERATION_LOG.md     append-only: family table + hypothesis verdicts
```

## Data: which markets are open

- Crypto is 24/7 and Binance public klines need no key:
  `https://api.binance.com/api/v3/klines?symbol=BTCUSDT&interval=1d&limit=1000` returns arrays
  `[openTime, open, high, low, close, volume, ...]`. Cache to JSON; 8 liquid USDT pairs give
  enough cross-section for a pooled verdict.
- Equities and futures are closed on weekends and outside session hours. Check the clock before
  claiming a market was tested; on a weekend the honest scope is crypto only.

## Harness conventions (match the protocol)

- Signal from close[t]; hold at t+1 (next-bar execution). Never let a bar's close both trigger
  and fill.
- Cost per side charged on |position change|: 6 bps/side baseline for crypto, then sweep 3/6/12
  (and beyond) before trusting any Sharpe.
- Walk-forward per symbol (70/30), pick params on IS with a minimum active-bar filter, then pool
  the OOS return streams across symbols for the family verdict.
- Annualise daily crypto Sharpe with sqrt(365).
- Keep families small and interpretable (EMA cross, Donchian, RSI mean-revert, Bollinger fade,
  momentum, trend+pullback composite) so a winner has a nameable mechanism.

## Standing priors from the first sweep (re-measure every run)

- 50-day momentum flip was the survivor: OOS Sharpe ~0.95 at 12 bps round trip, still ~0.91 at
  24 bps - the edge is not a cost artifact.
- 20-day Donchian breakout positive but weaker (~0.64).
- RSI mean reversion, Bollinger fade, and the trend+pullback composite were all negative after
  costs in the OOS window - reject unless re-measured positive.
- A 252-day-median volatility filter HURT momentum (0.64 vs 0.95): do not assume a regime filter
  helps; measure it against the unfiltered twin.

These are priors to re-test, not conclusions - the window moves every run.

## Reporting pitfalls

- maxDD on a concatenated per-symbol OOS stream is not a portfolio drawdown. Label it indicative
  or build an equal-weight portfolio series.
- Picking params per symbol on IS is multiple testing. Before promoting anything, add deflated
  Sharpe / PBO (CSCV) and purged folds with embargo.
- The novelty gate (|rho| < 0.2) needs daily-return export of the library strategies. If it was
  not computed, say so - an unstated gap is how look-alikes get promoted.
- Always-on flip strategies carry deep drawdowns. Test a cash regime separately and report the
  drawdown reduction against the return given up.

## Running it continuously

- Create one cron job (`cronjob_manage`, action=create) with `continuity: true` so each run sees its
  own previous output and can dedupe. The prompt must be self-contained: lane dir, the market-open
  check, the data refresh, one next hypothesis from the log, the log append, and a short reply
  format. Deliver to inbox.
- The prompt should name one hypothesis to test per run (DSR/PBO, cash regime, cross-sectional
  momentum, volatility-scaled momentum, funding tilt) - a lane that re-tests the same family every
  hour produces nothing.
- ITERATION_LOG.md is the memory of the lane; append the family table and verdicts so the next
  run starts from them instead of from scratch.

## Multi-asset extension (same harness, seven classes)

- Keyless daily data: Yahoo chart API
  `https://query1.finance.yahoo.com/v8/finance/chart/<symbol>?range=5y&interval=1d` (send a browser
  User-Agent) for equities (`AAPL`), index ETFs (`SPY`, `QQQ`), FX (`EURUSD=X`), futures and
  commodities (`ES=F`, `GC=F`, `CL=F`, `ZN=F`), bonds (`TLT`, `IEF`, `LQD`, `HYG`) and mutual funds
  (`VTSAX`); Binance klines for crypto. stooq.com answered with an HTML block page, not CSV - do
  not build a lane on it.
- Cost per side differs by class; one number for everything makes cross-class ranks meaningless:
  equities 2.5, FX 0.5, commodities 1.5, index/rates futures 1.0, bonds 1.5, mutual funds 0,
  crypto 6 bps.
- Rank strategy *instances* (symbol x family x IS-picked params) per class by OOS Sharpe with a
  minimum active-bar count, not only families - the class-level top-5 is what "top 5 strategies
  per class" means.
- Build the class portfolio as the equal-weight average of the top-5 OOS streams, aligned from
  the end on the shortest length. Report its Sharpe/P&L/PF, and the per-class best P&L separately;
  they answer different questions.
- "Repeatedly strong" = a family's appearance count across the per-class top-5 lists, not its
  Sharpe in one class. Last run: Bollinger 9, trend_pullback 8, RSI 8, Donchian 4, momentum 3 -
  momentum was the crypto/commodities specialist, the rest broad but shallow.
- Test variations of every family - including the ones earlier runs scrapped - with FIXED params
  on the same OOS window so they stay comparable to the baseline: 200-SMA trend filter on RSI,
  RSI-2 Connors entry with 5-day-MA exit, ADX<20 range filter on Bollinger, skip while band width
  expands, volatility-scaled momentum, 2xATR stop on pullback. Filters reliably moved the scrap
  families up (overall Sharpe -0.14 -> 0.07, -0.04 -> 0.14, -0.48 -> -0.38) but none became a
  standalone edge, and vol-scaling did not help momentum. An improved-but-still-weak family is an
  overlay candidate for the portfolio, not a promotion.
- Mutual funds are ranked buy-and-hold (CAGR / Sharpe / maxDD), not with the timing harness: the
  question is how to pick one, so pair the ranking with the selection criteria - goal fit first,
  expense ratio only against same-category peers, minimum initial plus ongoing contribution
  against the budget, passive vs active, never the fee alone.
