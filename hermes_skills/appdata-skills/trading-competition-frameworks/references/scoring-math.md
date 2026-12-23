# What moves a TCF leaderboard row (measured mechanics)

Code: `harness/scoring.py` (`score_agent`, `_trade_stats`, `_verdict`), `harness/stats.py`
(`effective_trials`, `expected_max_sharpe`, `deflated_sharpe`). Figures below are the
`zerou/xm-lab` row on the frozen XM-1 snapshot: 18 entries, 114 trades, 7 entry-month clusters.

## Trial count N and N_eff

- `N = n_trials if passed else max([len(entries)] + [e["trials_declared"] for e in entries if isinstance(int) and > 0])`.
  Adding 1, 4 or 10 entries with `trials_declared=10` to a book already at `N=156` left
  `N=156` and `N_eff=38.05` unchanged.
- `N_eff = N / (1 + (N-1) * rho_bar)` with `rho_bar = 0.02` (`avg_corr`):
  `156 / (1 + 155*0.02) = 38.05`.
- `sr0 = DSR_POOL_STD * expected_max_sharpe(N_eff)` with `DSR_POOL_STD = 0.06`:
  `expected_max_sharpe(38.05) = 2.1696` -> `sr0 = 0.130179`. The function is evaluated at
  `N_eff`, NOT at `N` (`expected_max_sharpe(156) = 2.6833`).

## DSR and t_used

- `sr_hat = mean(net) / sd(net)`; `denom = 1 - skew*sr_hat + ((kurt-1)/4)*sr_hat**2`
- `DSR = Phi((sr_hat - sr0) * sqrt(t_used - 1) / sqrt(denom))`; `PSR = Phi(sr_hat * sqrt(t_used - 1) / sqrt(denom))`
- `t_used = t_independent = G` = number of entry-month clusters from `stats.t_clustered`; it falls
  back to the trade count only when `G < 2` (`t_source: trade_count`, unsafe for gating).
  XM-1: `G = 7`, `t_source: independent`, `sr_hat = 0.058438`, `DSR = 0.428513`, `PSR = 0.558336`.
- Consequence: DSR is not lifted by more trades at the same distribution. Resampling the book's
  own trades to larger sizes with `G` fixed at 7 gave: n=114 -> 0.4285, n=124 -> 0.4335,
  n=144 -> 0.4525, n=234 -> 0.3961, n=414 -> 0.4176. To reach `DSR >= 0.95` at `G=7` and the
  current sd (2.91%) the mean net would need to be ~206 bps per trade (current 16.99 bps).
- `expected_max_sharpe` moves slowly: `N=156 -> 2.683`, `N=176 -> 2.723`.

## Verdict gates (`scoring._verdict`)

1. `n < 30` -> `INSUFFICIENT_N`
2. `expectancy_bps_2x < 0` and `CI95_2x[1] < 0` -> `KILLED`
3. `t_clustered is None` or `n < 100` -> `UNDER-POWERED`
4. `PF_2x > 1.0` and `CI95[0] > 0` (the 1x CI lower bound) and `DSR >= 0.95` and
   `PBO <= 0.05` and both split halves > 0 -> `PROVEN_T2`
5. else `NOT_PROVEN`

Note the CI gate is the 1x `CI95` while the KILLED gate is the 2x `CI95_2x`.

## The breadth `filter` field

- Shape: `{"kind": "breadth", "window": N, "op": "<|<=|>|>=", "value": 0..1}` (optional per
  entry). Read at the signal bar against the full season snapshot universe; the traded symbol is
  included in both numerator and denominator. Untrusted bars (`padded`, `thin_flag`) are skipped.
  `filter` is part of the rule identity (`engine.rule_hash`).
- `engine.replay(e, bars[symbol], ..., market=bars_by_symbol)` is required for a filtered entry;
  a direct call without `market=` raises `ValueError`. `scoring.replay_agent` passes it.
- Measured include-vs-exclude denominator effect (XM-1, `engine.breadth_series` with the symbol
dropped from the market dict): window 20 -> 147/181 comparable bars differ, mean |diff|
  0.027-0.034, max 0.167-0.250; window 50 -> 119/151 differ, mean 0.023-0.028. No systematic
  trade-count direction (BTCUSDT RSI2<10 w20<0.25: 8 include vs 7 exclude; SOLUSDT RSI2<10
  w20<0.25: 8 include vs 9 exclude). The current design (include) is the sensible one: breadth is
  a universe statistic, and excluding would make the same market state yield a different breadth
  per symbol.
- A 72-combo scan (4 crypto symbols x {EMA 5/20 cross, RSI(2)<10, breakout 20} x {window 20,50}
  x {0.25,0.4,0.6}, 2x class cost, tp 2 ATR / sl 1 ATR / 10-bar time stop) produced 5 combos
  with n>=5 and positive mean at 2x: all n 7-12, t 0.03-0.39, sd 689-857 bps, driven by a single
  +1785 bps trade. Appending the best (BTCUSDT RSI(2)<10 + breadth20<0.25, n=8) to the book gave
  n 114 -> 122, expectancy 16.99 -> 22.98 bps, DSR 0.4285 -> 0.4358. Not evidence; do not file on it.

## Pre-filing check (run before proposing more entries)

1. Reproduce the live row locally:
   `bars = scoring.load_scored_bars("data", "XM-1")`;
   `entries, rejected, warned = build_dashboard_feed.load_entries("entries/XM-1", universe=manifest["universe"], bars=bars)`;
   `row = scoring.score_agent("zerou/xm-lab", [e for e in entries if e["agent_id"] == "zerou/xm-lab"], bars, lambda e: 0)`.
   Compare every field against `https://eltonaguiar.github.io/TradingCompetitionFrameworks/data.json`
   and check `generated_at`.
2. Read `N`, `N_eff_trials`, `sr0`, `t_used` from the row (and `stats.t_clustered(...)["G"]`).
   Compute DSR sensitivity with extra/resampled trades on `stats.deflated_sharpe` before writing anything.
3. Re-run the harness for every number in a swarm/subagent report before quoting or acting on it.
   An agy swarm report on the XM-1 next step got all three quantitative answers wrong: it said
   ~300-500 extra trades would reach DSR 0.95 (t_used is fixed at G), that no filtered combo was
   positive at 2x (5 of 72 were), and that inclusion adds trades for 18/18 entries (it does not
   for every entry).
