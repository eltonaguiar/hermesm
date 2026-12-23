# Deriving monthly-return sleeve inputs from Binance

Use when the R10 correlation guard's input JSON is not yet prepared and you must build `periods` (entry/exit/ret) from live market data instead of a supplied ledger.

## Steps

1. Fetch 1M klines per symbol: `https://api.binance.com/api/v3/klines?symbol=<SYM>USDT&interval=1M&limit=48`. Each kline is `[open_time, open, high, low, close, volume, close_time, ...]`; close is index 4.
2. Build aligned monthly closes per symbol, then monthly returns as `closes[i]/closes[i-1] - 1` (oldest → newest).
3. Align all symbols to the same trailing window: `n = min(len)` across symbols; keep the last n months for each.
4. Compute the pairwise Pearson matrix with a plain implementation (mean-centered covariance / product of stds). NaN/zero-std pairs → treat as undefined (None), never 0.
5. Effective N for the sleeve: `N_eff = N / (1 + (N-1) * mean_pairwise_corr)` — this is the multiplicity denominator to report for the guard, not the raw symbol count.
6. Observed baseline (2026-12-15, n=47 months, BTC/ETH/BNB/XRP): mean pairwise corr 0.576, N_eff 1.47; BTC-ETH 0.801 (>0.6 merge threshold), BTC-BNB 0.662, ETH-BNB 0.622, BTC-XRP 0.558, ETH-XRP 0.529, BNB-XRP 0.283. Artifact: `diag/cross_asset_corr_matrix.json`.

## Pitfall

- Treat HTTP/parse failures as retryable: wrap the fetch in a retry loop (3-4 tries, backoff). Do not silently fall back to an empty series — a missing symbol changes the covariance matrix and the merge verdict.
