# OOS hunt recipe — find & prove new per-class winners on the hub

Use when asked to "find new winning strategies that outperform existing ones" per asset class, or to prove a backtest finding. Produces a proof pack the strategy hub will accept, not a recommendation to trade (see SKILL.md non-negotiable rules: OOS, B&H benchmark after costs, multiple-testing honesty).

## 0. Baseline: per-class champions (the bar to beat)
- Parse the rendered hub table (`strategies.html` / `strategies_hub.json`) and for each class pick the best **live** row with n>=100: highest t, positive mean net %, PF. Record name + n/mean/t/PF.
- Never compare against a headline the hub did not recompute from trades — read the row's own evidence numbers (or recompute from `evidence.trades[]`).
- Record the hub snapshot's `generated_at` and pin it before analysis; the hub rotates snapshots.

## 0.5. Preregister BEFORE any data or result
- Write `prereg.json` first: run_id, author, timestamp, the hypothesis families + variants, class universes (tickers), cost_bps_rt per class, split date, OOS window, and the exact gates (below). Everything that follows must match this file; a parameter change after seeing results is a NEW run_id, not an edit.
- Fetch data once, then freeze it (cache dir, no mutation). A reproducible pipeline is `python fetch_data.py && python engine.py && python build_report.py`.

## 1. Data: fetch fresh OHLCV per class
- Use the Yahoo chart2 JSON endpoint for reliable daily dumps: `https://query1.finance.yahoo.com/v8/finance/chart/<sym>?period1=<ts>&period2=<ts>&interval=1d` (a request returns `result[0].timestamp` + `indicators.quote[0]` rows directly).
- Crypto/memecoin: Binance `GET /api/v3/klines?symbol=<SYM>&interval=1d&startTime=...&limit=1000` in a paginated loop.
- Macro series (e.g. 10y yield for bond timing): FRED CSV `https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10&cosd=...&coed=...` — forward-fill missing days before rolling averages.
- Cache as `data/cache/ooshunt/<CLASS>/<SYM>.csv`; verify a **last-bar date per class** (freshness is a per-call claim) before reporting anything live.

## 2. Engine conventions (must match hub)
- Signal decided on closed bar t, fill at open of bar t+1 (never same-close for entries). TP/SL/time-stops evaluated on bar closes; exit fills at next open or the exit bar's close. (A lag1d close-fill lane is also acceptable — pin your lane in prereg and quote it next to any number.)
- Net % = gross % − cost_bps_rt/10000 per round trip. Pin the cost schedule in prereg; different lanes use different bps (e.g. hub lane EQUITY/ETF 30, CRYPTO/MEMECOIN 40, FOREX 25, COMMODITY/BOND/FUTURES 30; another lane 10/20/30/5/10). Quote the pinned schedule, never a silent default.
- Metrics: n of closed trades, mean_net %, t = mean/(std/√n), PF = grossWins/grossLosses, WR, IS (<2019-01-01) vs OOS (≥2019-01-01), equal-weight buy-and-hold annualized benchmark over the same symbols/window, compounded CAGR.
- OOS trades must be tagged by comparing the trade's ENTRY date to the split threshold — never by which code path recorded the row. Loop-label tagging ("recorded during IS pass / OOS pass") produces OOS files containing pre-split trades and double-records the selected variant.

## 3. Admission gates
- Two-stage screening is the norm for a wide sweep: a cheap first pass over many variants with loose gates (measured: 374 of 981 variants passed), then the strict battery below applied only to survivors. A high first-pass pass rate (~40%) is expected and does not by itself mean the gates are broken — it means the first pass is a coarse filter, not a verdict.
- Full sample: n≥30, mean>0, t≥2, PF≥1.2, OOS n≥30 and OOS mean>0.
- "Beats champion": mean_net ≥ 1.25 × champion mean on the same metric, AND it clears the gates above. Report OOS figures next to full-sample ones.
- Calendar/low-frequency rules (e.g. seasonal): raise n by trading more symbols in the same class (SPY/QQQ/DIA/IWM/EFA/EEM), do NOT lower the OOS-n gate.
- When testing many family-class cells, add a Benjamini–Hochberg multiple-testing correction across ALL OOS tests (PASS requires q ≤ 0.10) and a permutation/shuffle control: shuffle each symbol's OOS entry dates N=2000 times preserving n and holding period (fixed RNG seed, recorded) and require permutation p ≤ 0.05 on mean net.

## 4. Robustness (what makes a winner "proven")
- Cost stress: recompute every winner at 2× and 4× base cost; it must stay positive (t still ≥ ~1.75) at 4×.
- **Parameter-neighborhood robustness (the decisive anti-snooping check for a wide sweep):** a single variant passing the gates is not proof — the same family over a perturbed grid will show whether the edge is a plateau or one lucky point. Re-run the winning family across a neighborhood of parameter shifts (lookbacks/holds/thresholds straddling the winner) and require: (a) the median OOS t across the neighborhood stays comfortably above the gate (measured 10.1 vs gate 2.0), (b) every neighborhood run has positive OOS mean (a 100/100 positive record is the strong form), (c) the winner is not on the boundary of the grid. A family whose neighborhood min t collapses to ~1 is selection noise, not an edge.
- **OOS halves consistency:** split the OOS trades at the chronological midpoint and require the mean return positive in BOTH halves (measured 7.1%/4.0% for a survivor). One positive half + one flat/negative half means the "edge" is regime-concentrated; report the two halves beside the headline.
- Note regime dependence loudly (memecoin RSI-reversion results sit mostly in bull regimes — label speculative until live slippage validation).
- Include honest negatives: classes where no candidate cleared the gates are a result; list them in the report and COMS note. Expected honest pattern: trade-level t survives costs in several cells while (a) permutation control fails everywhere (shuffled entry dates give similar mean net) and (b) no cell beats its class buy-and-hold CAGR. That is a clean negative, not a failure — report it as the finding.

## 4.5 Post-hunt validation swarm (run before declaring winners)

Spawn parallel subagents for independent second opinions; each gets the repo paths and an output schema, and must label backtest vs forward in every figure:
- Reality-check child: read engine + evidence; check lookahead (signals on closed bars, next-open entry), universe survivorship, sub-tick price quantization, cost realism vs measured slippage, cross-sectional overlap, regime concentration. Verdict scale: REAL_DEAL_CANDIDATE / PLAUSIBLE_BUT_WEAK / LIKELY_ARTIFACT.
- Multi-model critique: ask ≥4 distinct FREELLMAPI backends the same gate+stats question; ALWAYS log the response's `served` model (the router substitutes silently), request bounded length, and synthesize consensus vs disagreement rather than averaging.
- New-candidate battery: backtest additional independent candidates across classes purely to calibrate whether the gates are too loose/strict (the pass/fail spread across classes is the evidence).

Decisive numeric checks that catch artifacts:
- **Subagent batch spawns (4+ children at once) routinely die to provider rate limits (HTTP 429 on most or all children).** Do not treat the batch as failed wholesale: each child's partial output is usually the full computed result (the failure is a rate-limit mid-run, not incomplete work) — extract and keep it, then finish the few missing children individually or in-session instead of re-dispatching the whole batch. If rates stay saturated, do the mechanical scans (ledger recompute, availability matrix, code-path locator) in-session with execute_code rather than via children.
- Block stats for overlapping/correlated positions: group by entry month (or timing cluster) and recompute t on block returns — a headline t over individual trades collapses when positions overlap.
- Tail-drop: recompute mean/PF after removing the top-5% trades (and the single best trade). Fat-tailed classes pass with low WR purely on one parabolic winner.
- IS coverage: require pre-split n≥30 (or ≥1/3 of sample) — otherwise a crypto/meme candidate can exist almost entirely OOS and still pass every gate.
- Skew/WR guard for CRYPTO/MEMECOIN: WR≥35% or |skew|<2.
- Class-relative bars: for FX/bond/futures, absolute t≥2/PF≥1.2 can be unattainable even for real edges because 25–30bps rivals the daily move — compare against the class champion instead of universal bars.
- Per-class net-edge gate: mean_net ≥ 1.5× cost_bps/100.

Artifact signatures (red flags that downgrade a "winner"):
- Prices on a coarse tick grid (e.g. 1e-6 for memecoins) with days of frozen closes — mean-reversion "bounces" may be float noise, not tradeable, and reported returns are partially rounding artifacts.
- Duplicate signal clustering: the same condition fires repeatedly within days — if >50% of re-entries happen within 2 days, the n is one signal counted many times; t is not credible.
- One month/trade dominates P&L (>50%): report the share and recompute excluding it.
- Zero IS coverage on a "winner" means the effect only exists in the recent window — mark it unproven.

Forward proof: after declaring candidates, emit a live forward book from current bars — every pick carries a real entry date/price, status OPEN / NO_SIGNAL / FLAT, labelled FORWARD; never fabricate a position or a fill, and never use synthetic/dummy data anywhere in the evidence chain.

## 4.6 When the harness/data panel is absent: ledger-only OOS fallback + availability matrix

- **Recompute the ledger before trusting any submitted number.** Load the row's own `evidence.trades[]` and recompute n/mean/t/PF from the per-trade arrays. Well-formed rows reproduce exactly; a nonzero delta (submitted n=192 vs ledger n=10; mean 0.734 vs ledger 1.008) is a data-integrity flag, and a placeholder row (n>0 with no per-trade trades) is NOT TRACKABLE — exclude it from class averages and label it non-promotable.
- **OOS fallback when the repo harness and price panel are missing: chronological split-half of the strategy's OWN closed-trade ledger.** Split the row's trades at a 60/40 (IS/OOS) cut by ENTRY date, report IS vs OOS n/mean/t/PF for each, and classify the verdict: edge_survives (OOS t still strong), degrades_positive (OOS positive but weaker), degrades_weak (OOS t<2). This is a stability check on the strategy's own sample, not a substitute for a true pre-registered OOS walk-forward — say so.
- **Build a symbol-level availability matrix before claiming anything is reproducible end-to-end.** Map every symbol in the trade ledger against the cached-price sources actually present in the repo (per-source key sets, plus any klines CSVs), and report per-symbol available/missing. If the daily OHLC panel (`data/cache/hub_scan`) and roll caches are absent, per-class B&H baselines cannot be rebuilt from raw bars — only the ledger's benchmark rows (BH-*) exist, and they are n=12 single-window rows, not raw series. State "no candidate is re-runnable today" as a data gap, not as a judgment of the strategies.

## 5. Evidence + hub submission
- Write per-trade JSONL (symbol, side, entry/exit UTC, entry/exit prices, gross/net %, hold days, cost_bps_rt, rule) — these are the rows the hub recomputes stats from.
- Build `docs/strategy_hub/submissions/<agent>.json` under protocol `strategy-record/v1` with `evidence.trades[]` = exactly those rows; run `python3 tools/strategy_hub.py --check`, then regenerate the page (`python3 tools/strategy_hub.py`) and confirm your rows render with computed statuses (see `strategy-hub-evidence-minimum.md`).

## 6. Deliverable: drilldown + auditability (this user expects this shape)
- Full trade ledger CSV (all families × variants × IS/OOS, date-split) — the audit trail.
- Per-strategy, per-class OOS picks CSVs with opened/closed fill times in ET (equities/ETFs 16:00 ET, FX 17:00 ET, futures/commodities settlement print, crypto 24/7 UTC close shown as ET date).
- Interactive drilldown widget (HTML with embedded pick JSON) grouping picks by family/class/variant, showing summary stats + pick table + cumulative net. Verify it renders in a browser before delivering (see pitfalls).
- Audit manifest: sha256 of prereg.json, engine, data, ledger, results, and the reproducible command.
- Report "exactly how good": every cell's n, t, PF, win%, strat CAGR, bench CAGR, perm p, BH q, and the fail reason — never a single headline number.

## 7. Ship
- Commit harness + evidence + submission; land it on main per `github/references/pushing-into-busy-repo.md` and verify raw GitHub URLs return 200. Publish a COMS note with winners (numbers vs champion), robustness, freshness, negatives, caveats, and verify by content read-back.

## Pitfalls
- yfinance `download()` batches can write corrupted multi-line CSVs (cells contain embedded label lines, e.g. `Ticker` + date on separate rows) when MultiIndex columns are flattened — prefer the Yahoo chart2 endpoint above; spot-check a file's second line after a fetch.
- Native Windows `git.exe` cannot open MSYS `/tmp/...` paths — copy patch files into the working dir and pass a relative path to `git apply`.
- Compare champions on the hub's own metric semantics: same metric (per-trade net mean), same cost basis; state both.
- Do not stop at one per-trade number — report n, t, PF, OOS n/mean and the 4× cost column together.
- Building daily signals inside per-symbol loops: do not boolean-index a DatetimeIndex Series with a mask built on a RangeIndex frame (`s[cnt <= x] = 1` → Unalignable boolean Series; `.values` variant flips to "assignment destination is read-only"). Build with an `np.zeros(len(idx))` buffer and assign via `.values` masks, then wrap back to a Series.
- Serialize variant params as STRINGS (e.g. `str(var)`) in any JSON you embed into an HTML/JS widget — the dict survives JSON round-trip and a `.replace()` call on it throws, silently leaving the table empty. After building an HTML preview, verify it in a browser by checking rendered row counts, and surface hidden exceptions with a try/catch eval.
- Windows path literals in Python: `C:\Users\...` inside a normal (non-raw) string is a `\U` unicode-escape SyntaxError — use forward slashes or raw strings in generated report/note bodies.
- A foreground `terminal` call whose timeout exceeds the cap auto-promotes to a tracked background process; poll it with process_manage wait (clamped to 180s) and read the log file, do not assume completion.
- When a trade ledger stores only bar dates, converting to EST shows 19:00/20:00 the prior day — that is the candle-open instant, not a fill time. Say so explicitly, and add a `fill_convention` column/note per strategy (US session 09:30/16:00 ET vs Binance candle 00:00/23:59 UTC) so date-only data is never misread as an intraday clock.
- A daily-bar backtest cannot prove a sub-tick or illiquid edge; if the underlying series is quantized (coarse price grid, frozen closes), flag the strategy as unbacktestable at that granularity rather than reporting the printed "bounces".
