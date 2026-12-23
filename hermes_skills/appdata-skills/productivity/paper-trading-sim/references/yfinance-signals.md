# yfinance signal fields (analysis.py)

## Analyst consensus (get_analyst_signal)
- `recommendationKey` — string: strong_buy / buy / hold / sell / strong_sell
- `targetMeanPrice` — mean analyst price target
- `currentPrice` (fallback `regularMarketPrice`) — live price
- `numberOfAnalystOpinions` — count; require >= 3 before trusting consensus
- Signal rule: buy when rec in (strong_buy, buy) AND (target-current)/current >= 0.10; sell when rec in (strong_sell, sell) AND upside <= -0.10

## Fundamentals (get_fundamental_score)
- `trailingPE` — >0 and <20 = cheap (+10); >40 = rich (-5)
- `profitMargins` — >0.15 strong (+10); <0 negative (-10)
- `revenueGrowth` — >0.15 (+10); <0 (-5)
- `debtToEquity` — >200 high leverage (-10); <50 (+5)
- Start at 50; clamp 0-100. Score >=65 strong, <=35 weak.

## Quirks
- `.info` can take seconds per symbol and raises on delisted/obscure tickers — always catch and fall back to the random method pool.
- Forex tickers like `AUDUSD=X` may return sparse/empty `info`; the analyst branch is skipped gracefully when fields are missing.
- `history(period="3mo")` returns fewer than 50 rows for newly listed symbols — `score_setup`/`detect_patterns` return neutral/empty below that threshold.
