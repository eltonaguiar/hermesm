# Cross-sectional crypto momentum test harness

Reusable recipe for testing a cross-sectional long-only (or short) momentum strategy on Binance USD-M perpetual futures, with the full falsification battery. Verified 2026-12 on 38 perps.

## Data access (no keys)

- Universe: `GET https://fapi.binance.com/fapi/v1/exchangeInfo` → filter `quoteAsset == "USDT"`, `status == "TRADING"`, exclude leveraged tokens (symbols ending UPUSDT/DOWNUSDT/BULLUSDT/BEARUSDT).
- Daily klines: `GET https://fapi.binance.com/fapi/v1/klines?symbol=<SYM>&interval=1d&limit=1000` — each bar `[openTime, open, high, low, close, volume, closeTime, quoteVol, ...]`; use index 1 for open, 4 for close, 7 for quoteVolume.
- Funding history: `GET https://fapi.binance.com/fapi/v1/fundingRate?symbol=<SYM>&limit=<N>`; annualized funding ≈ mean(rate) × 3 × 365 (3 settlements/day).
- Do NOT rely on `fapi` from a US-hosted runner on live prices — HTTP 451 geo-block. For paper fills use Coinbase ticker instead.

## Alignment

- Build a close matrix indexed by epoch-ms timestamps. Symbols list at different dates, so on a given date only a subset is tradeable.
- Require a minimum coverage (e.g. ≥20 of 38 symbols) per date; do NOT require full-universe dates or you throw away most of the sample. Treat NaN as "not tradeable" and skip when picking.
- Sanity-fetch: print a couple of symbols' last close + last-30d return to confirm the regime before interpreting results.

## Backtest loop (must be cost-aware)

- Signal: trailing lookback return `C[t] / C[t-lookback] - 1` (only over valid bars).
- Rank the cross-section, take top-k (k=5 typical); equal-weight the winners. For short side, negate.
- Rebalance weekly (every 7 bars) but the signal at close t, hold from t+1; charge cost on `|Δw|` at rebalance using per-side bps.
- The portfolio return is `Σ w_prev · R[t]` (apply yesterday's weights to today's return) plus the cost penalty.
- Cost ladder is mandatory (5/10/20/40 bps) — an edge that dies at 20 bps is not tradeable.

## Falsification battery (run all)

1. **Benchmark** = equal-weight buy-and-hold of the universe, same window + costs. Momentum must beat it, not just zero (a bull market makes any long book positive).
2. **IS/OOS split**: chronological split (e.g. at 2026-01-01). Report both. A candidate that decays from IS to OOS is not proven.
3. **Decay gate**: split the full backtest in half; require 2nd-half Sharpe ≥ ½ × 1st-half Sharpe. A flip to negative (1st +1.145 → 2nd −0.836) is a hard fail.
4. **Random-entry null**: same costs, random k picks each rebalance, ≥200 seeds. Report percentile of observed Sharpe vs null. 100th percentile means signal is non-random.
5. **Time-shift (block) null**: roll the signal matrix by a random lag (np.roll on the cross-section), preserving cross-sectional structure while destroying signal→return alignment. The honest placebo.
6. **Cost ladder** + the two nulls → then a verdict.

## Verdict discipline

- Never report "profitable" — report "survived gate X, failed gate Y".
- In a severe bear (BTC −30%/30d), long momentum historically fails the decay gate even when it beats nulls, and reversal/short/vol-targeted/carry all fail too. The honest position is flat/cash; fabricating a live pick from an IS-era edge is exactly the trap the gates exist to prevent.
- State the measured sample size next to every aggregate and name asset×horizon cells that were NOT run rather than implying a clean sweep.
