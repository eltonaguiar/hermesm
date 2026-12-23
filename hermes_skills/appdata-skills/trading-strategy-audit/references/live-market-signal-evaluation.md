# Live Market Signal Evaluation

## When to Use
Use when evaluating strategy artifacts or rules against current market conditions to determine which strategies have active signals and which are ruled out by market regime.

## Workflow

1. **Load strategy artifacts** — gather all strategy JSONs from the tournament/inline or research repository. Rank by specificity (concrete numeric parameters > vague descriptions).
2. **Compute live market indicators** — pull real-time price data from exchange APIs (Binance for crypto, yfinance for equities, etc.). Compute: SMA bands (20/50/200), RSI(14), z-scores (20d, 48d), momentum (12-1M), and regime flags (above-below SMA200).
3. **Check market regime** — determine if market is trending or range-bound via SMA200 alignment. Trend-following strategies require price above SMA200; mean-reversion strategies work best when price is deeply oversold against long-term average.
4. **Evaluate strategy rules against live data** — for each strategy, check its entry/exit/rules against the live indicators:
   - Mean-reversion (z-score < -2 AND RSI < 30): ENTRY if both conditions met, but note trend regime mismatch if SMA200 is far above price.
   - Regime-dependent (above SMA200): RISK-ON if price > SMA200, FLAT/ sideline if below.
   - Funding rate checks: benign funding (< 0.02% 8h) supports carry strategies; elevated funding may signal crowding.
5. **Flag actionable vs. ruled-out signals** — strategies whose entry conditions are met AND regime is compatible are ACTIVE. Strategies whose conditions are met but regime is opposite are CONDITIONAL (lower success probability). Strategies whose conditions are NOT met are INACTIVE.
6. **Document findings** — produce a short table per asset: price, key indicators, signal status, and rationale.

## Pitfalls
- **Trend regime mismatch**: A mean-reversion signal (z<-2, RSI<30) against a strong downtrend (price << SMA200) has lower success probability than in a range-bound market. Always check SMA200 alignment.
- **SMA200 lag**: The 200-day SMA is slow-moving; a recent cross may not yet be reflected in strategy rules that were written for a different regime.
- **API rate limits**: Pulling indicators for many assets sequentially can hit rate limits. Batch requests or cache prior readings.
- **RSI threshold rigidity**: RSI < 30 is the standard oversold threshold, but in strong trends RSI can stay < 30 for extended periods. Consider additional filters (volume, trend slope).
- **z-score interpretation**: z < -2 means price is 2 standard deviations below its rolling mean. In crypto, this can occur during crashes; the question is whether the trend will reverse or continue.

## Decision Table (live-market-signal-evaluation)

| Strategy Type | Indicator Conditions | SMA200 Regime | Result |
|---|---|---|---|
| Mean-reversion | z-score(48d) < -2 AND RSI(14) < 30 | Price > SMA200 (uptrend) | CONDITIONAL: oversold signal against trend |
| Mean-reversion | z-score(48d) < -2 AND RSI(14) < 30 | Price < SMA200 (downtrend/range) | ACTIVE: oversold in downtrend |
| Trend-following | price > SMA200 AND momentum > 0 | Price > SMA200 | ACTIVE: long bias |
| Trend-following | price < SMA200 AND momentum < 0 | Price < SMA200 | INACTIVE: short bias against broader market |
| Regime-independent | any | N/A | INACTIVE: wait for regime trigger |

## Live Data Computation (reference)
- **Binance API** (crypto): `GET https://api.binance.com/api/v3/klines?symbol={SYMBOL}&interval=1d&limit=200`
- **SMA**: `sum(closes[-n:])/n` for n=20,50,200
- **RSI(14)**: 100 - 100/(1 + average_gain/average_loss)
- **z-score(n)**: (price - SMA_n) / rolling_std_n
- **Funding rate**: `GET https://fapi.binance.com/fapi/v1/premiumIndex?symbol={SYMBOL}USDT`

## Example: BTC Signal Evaluation (Dec 2026)
- Price: $46,632 | SMA20: $57,910 | SMA50: $69,230 | SMA200: $70,764
- RSI(14): 20.3 | z-score(20d): -1.93 | z-score(48d): -2.07
- 30d return: -38.5% | 30d realized vol: 84%
- **Result**: Mean-reversion entry (z<-2, RSI<30) triggered, but SMA200=-34% below price → **CONDITIONAL**: oversold against strong downtrend, lower probability of immediate reversal.

## Example: DOGE Signal Evaluation (Dec 2026)
- Price: $0.0485 | SMA20: $0.0555 | SMA50: $0.0662 | SMA200: $0.0786
- RSI(14): 37.1 | z-score(20d): -1.75 | z-score(48d): -1.67
- 30d return: -33.1%
- **Result**: Nearly oversold (RSI=37.1, within 2.5 pts of <30). Watch for RSI crossing below 30 for potential entry. SMA200=-38% below price → same conditional regime as BTC.

## Related References
- `references/edge-verification-ejaguiar1-stocks.md` — edge verification for stock strategies
- `references/edge-measurement-protocol.md` — formal edge measurement protocol
- `references/strategy-code-review.md` — code-level strategy review patterns
