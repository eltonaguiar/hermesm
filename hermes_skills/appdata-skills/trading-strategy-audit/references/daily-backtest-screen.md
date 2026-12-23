# Daily backtest screen — constructive recipe

Use when screening harvested/registry strategies on daily OHLCV (fetch → implement → gate). This is the **execute** counterpart to the audit rules: the rules tell you what a result must be; this tells you how to produce one without fooling yourself.

## Procedure (in order)

1. **Pre-register before computing anything**: split boundary, execution lag, cost table, gate tuple, benchmark per strategy. Write it to a file (e.g. `PREREGISTERED.md`) dated at the session start. Any parameter chosen after seeing results is a new hypothesis with a new run ID.
2. **Fetch** daily OHLCV per symbol, `auto_adjust=True`, cache per-symbol CSV with a filename-safe ticker (replace `=`→`_`, `^`→`IDX_`). Expect ~5.5k bars/symbol from 2005. yfinance returns a MultiIndex for columns when downloading several symbols; collapse `df.columns = [c[0] for c in df.columns]`.
3. **Implement each rule as a position series on completed bars** (target position 0/±1, or fraction for rotation). Signals only from completed bars — no lookahead. Use `pos.shift(1)` for execution so the position applies from the next bar's close-to-close return.
4. **Charge cost on the position series**: `cost = pos.diff().abs().fillna(pos.abs()) * (rt_bps/1e4) / 2` — i.e. `|Δw|·cost/2` per side, never on return changes (that makes buy-and-hold pay a round trip daily). Class round trips: ETF/BOND ~4 bps, EQUITY ~10, CRYPTO ~30, FOREX ~4, COMMODITY/FUTURES ~12. Report at 1× and 2× (sensitivity).
5. **Split**: IS ≤ 2018-12-31, OOS ≥ 2019-01-01 with a 21-trading-day purge at the boundary. Quote the strictest partition that survives; do not re-choose folds after seeing results.
6. **Benchmark**: single-instrument timing → buy-and-hold of the same instrument over the same window; rotation → SPY; market-neutral pairs → 0. Report strategy OOS Sharpe, t, cum, maxDD **and** the benchmark's Sharpe/cum side by side — never the strategy alone.
7. **Gate** (all on OOS, net of costs): mean > 0, Sharpe > 0.3, t ≥ 2, beats benchmark, plus a permutation/block-bootstrap p < 0.05 and PBO < 0.05 (see pbo-and-variant-screening.md). Any rule failing the first four is KILL; failing only the multiple-testing checks is UNPROVEN.
8. **Never-firing probe**: for n=0/rule-silent rows, count signal fires over the last ~2y (731 trading days). ≤5 fires → rule too strict (relax the tightest threshold); normal → rule just needs time. Measured: RSI(2)<5 & close>200EMA on BTC fired 147×/2y (fine); 52w-high + 1.5× volume fired 0×/2y (too strict).

## Pitfalls

- **Benchmark excess must be computed from returns, not price levels.** `excess = net - bench` where `bench` is the raw close series produces absurd ~−1,000,000 bp values (a return minus a price level). Always `bench.pct_change().reindex(net.index)` then subtract. If your excess bp column shows 6+ digits, this is the bug.
- **Hub/registry CANDIDATE status is not a verified edge.** Independently re-test every candidate row on your own OOS data. This session: three hub candidates (FX z-fade t=4.51 n=86; S1-MIMO RSI<30 on NVDA/GOOGL; E1-MIMO rotation) all failed or only matched beta on an independent daily OOS run — the hub's t/n were computed on its own forward ledger, a different execution convention.
- **Timing/trend rules routinely show high OOS Sharpe but negative excess vs buy-and-hold** — that is beta with cash drag, not alpha (SPY OOS B&H ≈ +231%, Sharpe 0.88; 200SMA/3-day/vol-target timers got Sharpe 0.88–0.95 but −2 to −7 bp/day excess). Report both numbers and label it honestly: "beats B&H on risk-adjusted basis, loses on absolute excess in a rising tape" is a statement about beta management, not an edge.
- **A rule that never fires tells you nothing about the market** — it is a data/specification defect. Fix or relax before judging.
- **Group-by-column yfinance + `threads=False`** avoids the MultiIndex/worker flakiness on Windows; retry with backoff on `yf.download` failures before declaring a symbol unavailable.
- **Cost key must exist for every asset class** — a `COST` dict missing a class (e.g. FUTURES) raises KeyError mid-screen; assert every class your universe touches has a key.

## Output shape

Per strategy: IS/OOS metrics, OOS excess vs benchmark (bp + t), cost level used, status (PASS/fail per gate line). A clean zero-pass screen is a correct deliverable — report it plainly rather than lowering the bar.
