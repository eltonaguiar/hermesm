# Backtest-vs-Live Reconciliation (proved edge gate)

When a strategy hub has both backtest data (per-strategy `evidence.trades` aggregates) and a live/forward paper book, the gate is **directional corroboration + magnitude consistency**:

1. **Group by asset class** (infer from symbols: `=F` → futures, crypto tickers, forex pairs, equity tickers, `VXX` → vol).
2. **Per-class backtest stats**: strategy count, total trades, win rate, mean net %, cumulative net P&L, max DD.
3. **Per-class forward stats**: forward trades in the same asset class, forward win rate, forward mean net %, forward net P&L.
4. **Live positions check**: current open positions by asset class, avg net %.
4. **Verdict table**:
   - ✅ Corroborated: backtest + forward + live all same direction (e.g., Crypto backtest +1.75% mean, forward +0.13% mean, direction matches).
   - ⚠️ Partial: direction matches but magnitude gap is significant (Crypto 13× smaller forward mean).
   - ❌ Discrepancy: backtest positive, forward negative (ETF: backtest +0.80%, forward -1.13%).
   - ✅ Absence consistent: no forward exposure in a net-negative class (Forex, Penny).
   - ⚠️ No data: zero forward trades despite many backtested strategies (Equity: 45 strategies, 0 forward trades).
5. **Side breakdown**: SHORT vs LONG profitability in forward book often reveals the true edge (e.g., SHORT win 52.2% +$1245 vs LONG win 33.2% -$786). Cross-tabulate by asset class.

## Verdict rigor — three gates before concluding a discrepancy

Before calling a backtest/forward divergence a flip or an edge, apply these —
they separate a real finding from a false alarm:

1. **Population match**: the forward book often trades only a small subset of
   the backtested population (e.g. 18 forward ETF trades from 2 long-only TA
   strategies while the +0.8% backtest edge came from a 36-strategy
   momentum-sweep blend). If the forward book did not deploy the edge carriers,
   the live result measures the subset — a population-mismatch artifact, not a
   systematic sign-flip. List which hypothesis/pod ids produced the forward
   trades and compare to the backtest population before attributing a reversal.
2. **Cost magnitude vs swing size**: compute per-trade cost drag in BOTH books.
   If cost is ~0.07%/trade and the diagnosed swing is ~2pp, fees/execution
   cannot be the cause — look at population/regime instead.
3. **Sample size vs required_n**: a real loss on n=18 (3/18 wins) has zero
   evidentiary weight against a class edge when required_n=100 and the window
   is one ~2-week drawdown. Report it as negative for the specific few
   strategies traded, not for the class.

## Direction asymmetry — separate drift from skill

- **Concentration check**: if 100% of short-side P&L comes from a single
   candidate hypothesis (one family, one class — e.g. H-119 crypto RSI
   mean-reversion), the asymmetry is hypothesis-specific, not portfolio-wide.
- **Matched same-side buy-hold leg**: compare each short to a buy-hold of the
   same symbol over the same window. If mean net is +0.55% vs a matched leg of
   +1.46% (negative excess, only ~42% beat the leg), the profit is bear-side
   drift, not timing skill.
- Report backtests LONG/SHORT separated; class-level aggregates mask both
   strategy concentration and direction effects.

**Record**: per-class table + verdict + discrepancies in `backtest_vs_live_reconciliation.md`. A strategy with backtest edge but zero forward exposure is itself a finding (signal generation broken, or regime filter too tight).