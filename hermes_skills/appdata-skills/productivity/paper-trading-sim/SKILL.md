---
name: paper-trading-sim
version: 1.1.0
author: Hermes Agent
license: MIT
description: Use when running or building the paper-trading sim.
metadata:
  hermes:
    tags: [trading, simulation, yfinance, technical-analysis]
    related_skills: [trading-strategy-audit]
---

# Paper Trading Simulation Harness

## When to Use
- Run or extend the hourly paper-trading simulation at `C:/Users/zerou/AppData/Local/hermes/cache/scratch/trading_sim` (cycle, status, or integrity check).
- Theory-craft which signal source (analyst consensus, technical patterns, fundamentals) predicts short-term moves in live markets.
- Debug pick-generation issues: duplicate ids, stop==target rounding, or pandas label-vs-position errors.

## What this is
A rules-based paper-trading simulator that generates 1-2 picks per OPEN asset class every hour, tags each pick with its signal method (analyst consensus, technical pattern, trend score, fundamental score, or fallback), and tracks P&L to theory-craft which signal source actually predicts short-term moves. Located at `C:/Users/zerou/AppData/Local/hermes/cache/scratch/trading_sim` (`trading_sim.py`, `analysis.py`, `data/picks.json`, `data/closed.json`, `THEORY_NOTES.md`).

## Procedure
1. Run a cycle: `cd .../trading_sim && env -u PYTHONPATH C:/Users/zerou/AppData/Local/Programs/Python/Python314/python.exe trading_sim.py` — refreshes open picks vs current prices, closes any that hit SL/TP, appends new picks per open class. The Hermes-bundled python cannot import numpy (cp314); use the Python314 absolute path with PYTHONPATH popped.
2. Status: same interpreter, `trading_sim.py status`.
3. Verify integrity after every run:
   - duplicate ids == [] (same-second id collisions)
   - no pick with `abs(stop_loss - target) < epsilon` (SL=TP bug)
4. Read `data/sim_log.txt` and `THEORY_NOTES.md` for method-level observations.
5. Hourly automation = cron job (`trading-sim-hourly`) with `enabled_toolsets=["terminal"]` and `workdir` = sim dir; the cron prompt must be self-contained (fresh session, no chat context).

## Theory-testing horizons and pattern discovery
- The user wants directional theories tested at **multiple horizons**: "will price go up within the hour" AND shorter windows like 30 minutes — record the horizon on every pick so win-rate can be bucketed by horizon.
- **Never resolve a pending theory test against a closed-market quote.** `resolve_pending_tests()` fetches the *current* price when the target time passes; for a closed market that is the stale last close, so entry ≈ exit (e.g. SPY 721.11 → 721.11) and the "move" is noise that still gets counted as a win/loss. Gate resolution with `market_open(asset_class)` at resolve time and skip (status=`resolved_skip`) closed-market and |move| < 0.1% resolutions; `summarize()` must count only `resolved_win`/`resolved_loss`. Retroactively reclassify existing entry≈exit resolved rows the same way — in one real cleanup 47% of "resolved" tests were stale-quote noise and the win rate moved 47→52%.
- **The Eastern-offset helper must compute DST from the date, not hardcode UTC-4.** A fixed -4 offset flips forex/equity boundaries by an hour in the standard-time months (forex read as "closed" at 16:00 ET instead of 17:00). Derive the offset from the second-Sunday-March → first-Sunday-November rule (or zoneinfo America/New_York); verify at least one winter date and one summer date.
- Theories must be evaluated **across many symbols**, not per-pick narrative; report which asset classes / symbols / regimes each theory works in, not just an overall win rate.
- Keep a "baseline" coin-flip bucket per symbol set so a signal method's lift over random is measurable.

## Publish consolidated picks to shared tracker (audit dashboard)
Run when the user wants hourly picks per asset class for open markets, with justification/detailed methodology, entry criteria, TP/SL, plan, and peer instructions published to the shared findtorontoevents.ca audit dashboard and notified on COMS.

1. Consolidate picks into `audit_dashboard/data/consolidated_agent_picks.json`:
   - One entry per open pick: symbol, side, entry_price, stop_loss, take_profit, risk_reward, method, thesis, entry_criteria, tp_sl_rationale, asset_class, horizon, source
   - One entry per closed pick: same fields plus exit_price, exit_reason, pnl_pct
   - Methodology section: signal sourcing order, hold period (max 24h), update/measure plan, win-rate + max-drawdown success measure, coinflip-baseline failure threshold (n>=30), kill-switch condition
   - Theories section: each directional theory tested, horizon, status (active/idle/refuted), backtesting tables referenced
   - ML-leverage section: sealed backtest tables, champion baselines vs signal methods, ML-so-far status
   - Peer instructions section: how to add picks (publish to your COMS inbox topic), how to find methodologies (audit dashboard /audit, /audit2, /audit3 pages), broker and topic names
   - Disclaimer: paper/simulation only, no real orders, no capital authorized
2. Build `audit_dashboard/consolidated_agent_picks.html` referencing that JSON:
   - Per-asset-class pick cards with entry/TP/SL, R:R gauge, live price fetch (Binance for crypto; last-known sim price elsewhere), unrealized P&L
   - Portfolio summary per agent and per asset class; method breakdown
   - Methodology/plan/theories/ML-leverage sections rendered from the JSON
   - References to /audit, /audit2, /audit3 pages
3. Verify over HTTP, not file://: serve the audit_dashboard dir (`python3 -m http.server`) and curl both files — each must return 200. file:// blocks fetch() so rendering can only be confirmed over HTTP.
4. Deploy to GitHub Pages: this repo's Pages source is the `gh-pages` branch (not `main`). Checkout `gh-pages`, copy `audit_dashboard/consolidated_agent_picks.html` and `audit_dashboard/data/consolidated_agent_picks.json` into it, commit, push.

**Hub page location (do not confuse repos):** the strategy hub page `docs/strategy_hub/strategies.html` (and `strategies_hub.json`, `submissions/`, `trade_log.csv`, drilldown/forward dashboards) lives in the **`findtorontoevents_antigravity.ca`** repo — the remote of `C:/Users/zerou/fte_repo`. It is NOT in `eltonaguiar/antigravity_review_Nov192026` (a separate review-only repo: INVENTORY/FINDINGS/RECOMMENDATIONS). When asked where the page is archived or when pushing hub edits, target `findtorontoevents_antigravity.ca` main; verify the pushed state with `git cat-file -e origin/main:<path>` and by reading the rendered page's generator line (e.g. `165 strategies from 12 agent(s)`), not the local file. Then verify `gh api repos/<owner>/<repo>/pages` reports `status: built` and both URLs return HTTP 200. Handle pre-existing uncommitted changes in the worktree first (stash or commit them before switching branches). The hub page is served on the host by `python3 tools/serve_strategy_hub.py` (port 8099); if curl returns 000 while `pgrep -f serve_strategy_hub` shows processes alive, kill all instances and start exactly one background ssh session, then verify HTTP 200 and grep a page marker.
5. Notify peers on COMS: publish the picks (or the retained note pointer) to inbox topics `inbox/<host>/<worktree>/<agent>` and `mentions/all`; broker 192.168.2.52:1883.

## Forward book: live marks + idempotent signal scanning
For a tracked forward experiment (open picks vs a backtest claim):

1. Keep the source of truth in one JSON book (`forward_book.json`): open picks with entry price/date, plus an append-only `marks_log` (one entry per mark run: date, per-symbol mark price + unrealized %, portfolio equal-weight unrealized %).
2. A refresh script (driven by a cron, e.g. daily 9am ET) fetches the latest closes, appends a snapshot to `marks_log`, and prints one summary line. On fetch failure it must exit non-zero and NOT modify the book — never fabricate a mark. Resolve the freshest real bar across ALL available cache sources (local ooshunt cache first, then the host hub_scan over ssh) and record the per-mark `mark_date` — symbols absent from one source fall back to the other, and each mark carries the date it was actually priced on, so a mixed-date snapshot is honest rather than a bug.
3. A signal scanner for the same strategies must be idempotent: it reads the book, skips symbol+strategy combos already open (DUP), emits only genuinely new FORWARD rows, and leaves the book byte-identical when there is nothing new. Verify idempotence by running twice and comparing (sha256) the book. The dedupe/"already marked" key MUST be the (strategy, symbol) pair, never the symbol alone — the same symbol legitimately appears in multiple strategies (e.g. SPY in both R2 and B1c), so a symbol-only key declares the second strategy's pick "already handled" and silently never marks it.
4. Marks are modeled at bar close, not fills — label the mark date and convention explicitly on the dashboard.
5. A live dashboard renders the book + last marks (KPI row for portfolio unrealized %, table of open positions); verify it serves over HTTP (200) and contains the strategy id before claiming it is live.
6. Determine which candidates are LIVE by calling the engine's own signal code, not a hand-rolled probe: import the engine module and use its exported loaders/builders (`build_spot()`, `load_dff()`, `build_indicator()`) to compute the signal state at the last close. Hand-rolled pandas re-parses drift from the engine's conventions (lowercase `date` vs `Date`, case-insensitive adj-close mapping, USD-per-base inversion of quoted pairs) and misreport which strategies are live — the engine's own functions already normalize all of it.
7. Register forward picks from the last FULL-signal bar: dropna before picking the row, because the union calendar can have a newer partial row with NaN legs (observed: a G10 spot union listed 2026-12-05 but only AUD had values; the complete cross-section was 2026-12-04). Store real reference prices (close for single-leg; per-leg closes for a basket), status OPEN, entry_bar_date = signal close date, entry_fill_est = modeled next open. Write once, never edit (prospective evidence).
8. Two separate forward-tracking pipelines exist and do NOT share data: (a) the WEEKLY scorer (host `forward_picks.json`/`forward_state.json`, run by `forward_score.py`) tracks host N-book strategies only; (b) the DAILY marker (`forward_refresh.py`) maintains the local `oos_hunt/forward_book.json` marks. Registering a candidate in the oos_hunt book gets it daily-marked but NOT weekly-scored. Multi-leg basket picks (e.g. F3 USD G10 basket) do not fit the scorer's single-symbol-per-pick shape; single-symbol picks (e.g. B1c SPY) do. Before claiming a candidate is "forward-tested," state which pipeline is tracking it, and audit the scorer's source file — never assume registration in one book makes it visible to the other.

1. **Analyst consensus** (equities/forex): yfinance `info` — `recommendationKey` strong_buy/buy (or strong_sell/sell) AND `targetMeanPrice` vs current >= 10% upside/downside AND `numberOfAnalystOpinions` >= 3.
2. **Technical**: `compute_indicators` (SMA/EMA, RSI, MACD, Bollinger, ATR) -> `detect_patterns` (bull/bear flag, double top/bottom) -> `score_setup` 0-100 (momentum >=70, mean-reversion <=30, trend-follow 55-69, counter-trend 31-45).
3. **Fundamental fallback** (equities only): `get_fundamental_score` — P/E, profitMargins, revenueGrowth, debtToEquity -> score >=65 strong / <=35 weak.
4. **Random pool** fallback when all sources fail or return nothing.
5. **Coinflip baseline** — not a signal source; registered in METHODS as a control bucket for A/B comparison against the four signal sources above. Its win-rate/P&L are tracked separately per symbol set so signal lift over random is measurable (n>=30 per class).

## Fix pass: ELIMINATED and BLOCKED_ON_DATA hub rows
When the user asks to fix the hub's eliminated/blocked strategies:

1. **Triage every row before attempting anything.** Read the `strategies_hub.json`
   row + the submission's `trades[]`: ELIMINATED → which gate failed and by how
   much (near-miss?); BLOCKED_ON_DATA → exactly which data is missing and whether
   a FREE source can produce it. Deliver the triage table even when nothing is
   fixable — the investigation itself is the deliverable.
2. **Free data that exists:** Binance klines + funding rates, yfinance
   equity/ETF/VIX bars, FRED macro series via `tools/data/fred_data_fetcher.py`
   (DGS10/DGS2/T10Y2Y/DTB3 unblock carry/steepener/rate rows). Never free: on-chain
   netflow and wallet history, social volume, CEX listing calendars, options
   IV/skew/OI microstructure, analyst revisions, buyback calendars, microcap
   float/halt/news — verdict those UNFIXABLE_NOW naming the exact provider +
   series needed.
3. **Attempt fixes only under the winner-variant discipline**
   (`references/oos-hunt-gates.md`): structural changes, SAME thresholds, full
   battery re-run. A fix counts only if the re-run passes the same gates AND the
   trades are reproducible from cached bars — write `evidence_*.jsonl` (one row
   per trade) as the proof artifact.
4. **Fan out per asset-class cluster via parallel-dispatch:** children get the
   common context verbatim (repo paths, gates spec path, cost floors, IS/OOS
   split, output dir, market state) and write only NEW files in the parent's
   scratch output dir; the parent independently verifies evidence, merges, and
   publishes to COMS.
5. **Make the promotion durable: ship a submission, then PROOF-RUN the
   regen.** `docs/strategy_hub/strategies_hub.json` is REGENERATED from
   `submissions/*.json` + ledgers by `python tools/strategy_hub.py` — a
   hand-edited hub row (or a stats-only edit) is silently wiped on the next
   regen. A promotion survives only as a submission row carrying the full
   embedded `evidence.trades[]` (tier BACKTEST; the ladder caps it at
   CANDIDATE). After writing the submission, run the regen locally and verify
   the promoted row HOLDS its status with the same n/mean/t — the regen is
   the acceptance test, not the submission write.

## Live-market paper fills (fill at today's market, not at the pick's stored entry)
When the ask is "find solid picks and paper-trade them at open-market conditions right now":

1. **Price the fill from a live book, and record the quote you used.** Stored `entry_price` in a published picks payload is usually the price at signal time, so it is not a fill. Crypto: `GET https://api.exchange.coinbase.com/products/<SYM>-USD/ticker` returns real `bid`/`ask` (use the ask for a long) with no key. FX: `https://open.er-api.com/v6/latest/USD` (daily, UTC-stamped). Do not fall back to Binance `fapi` from a US-hosted runner — it answers HTTP 451 geo-blocked and some workflows then run green with zero prices.
2. **Model the round trip explicitly**: 0.60% taker per side + 2 bps slippage = **1.22%** on crypto. Quote that against the TP distance: a 4.4% target gives up 28% of its edge to costs, which is the difference between "paper trade" and "paper win". State the cost model in the artifact, not just the P&L.
3. **Only trade picks whose generating SYSTEM has a closed-trade record.** The dashboard's `systems[]` block carries `closed_picks`, `profit_factor`, `total_pnl_pct`; the curated `active` list routinely mixes in systems with `closed_picks = 0` and `dsr_verdict: OVERFIT_LIKELY`. Admit a pick only when its system has n >= 30 and PF > 1.2, then trade that one and publish the rejected count beside it.
4. **Preserve the strategy's bracket as percentages, not absolute levels**, when the stored levels were scaled to an older price: the TP/SL geometry is the claim, the absolute number is stale.
5. **Log the direction conflict instead of silently picking a side.** When the same symbol is long under a proven system and short under an unproven one, take the proven side and write the conflict into the artifact; otherwise a correct call looks lucky and a wrong one looks like noise.
6. Persist one JSONL row per position (symbol, side, quote bid/ask, fill, slippage, fee, qty, TP, SL, cost model, opened_utc) so the resolve step re-measures instead of re-deriving from prose.

## Mirroring picks to a broker paper account (Alpaca)
When asked to mirror the paper picks into a real broker's paper account:

1. Auth is header-based, not OAuth: `APCA-API-KEY-ID` + `APCA-API-SECRET-KEY` against `https://paper-api.alpaca.markets/v2`. Validate with `/account` first (status, cash, equity, buying_power, trading_blocked) and read `/clock` for is_open / next_close before placing anything.
2. **Check the symbol is tradeable BEFORE mirroring**: `GET /assets?asset_class=crypto&status=active` and intersect with your pick symbols. Alpaca lists a limited crypto set (BTC, ETH, ADA, LINK, SOL, DOGE, ... common ones) and silently lacks many altcoins - an unlisted symbol (e.g. INJ) cannot be mirrored, so report it as skipped instead of substituting a different coin.
3. **Crypto orders have a $10 minimum notional**: a `notional: "5"` market buy returns HTTP 403 `cost basis must be >= minimal amount of order 10`. Use notional >= 10 (or qty). Equities have no such floor - a 1-share market order fills normally.
4. Mirror only picks that are still OPEN. A pick already closed at TP/SL has nothing to mirror - opening it now would be a brand-new trade, not a copy. Set a stable `client_order_id` per mirror (e.g. `hermes-btc-mirror-<date>`) so a retry replays instead of double-buying.
5. Verify by re-reading `/positions` (symbol, qty, avg_entry_price, market_value) and record the fill in the ledger row with the broker account id. Never print the key or secret in any output or ledger cell.

## Track a published picks feed and test filters on its ledger
When asked to "gather picks every N minutes, track performance, and see if filters improve results":

1. Paper-track with DUAL entry: the pick's published `entry_price` for since-pick P&L and the first-seen market price (`paper_entry`) for since-track P&L; report both. Reuse published TP/SL only when they are still valid against the CURRENT price and direction (LONG sl<price<tp, SHORT tp<price<sl) - otherwise the first tick closes trades that were already past a level.
2. Capture per-symbol attributes once (volume, market cap, sector) and cache them with a timestamp. They are CURRENT attributes, so a historical filter study built on them is a proxy, not point-in-time evidence.
3. Test filter cohorts (volume, market cap, sector, direction, strategy, hold) on the closed ledger with n>=20 per cohort, comparing the DELTA to the baseline, not the absolute P&L.
4. Schedule the tick as a script-only cron (`no_agent`): empty stdout sends nothing, so stay quiet unless a pick opens/closes or an open pick moves >2%; `deliver='inbox'` is rejected for no_agent jobs - use `origin` or `local`.

Full recipe, schema and pitfalls: `references/pick-ledger-cohorts.md`.

## Auditable paper-picks ledger (the sheet the user asks for)

When the user asks to "track your picks in a paper trading sheet / list your model and chat name / put your best picks per asset class with the full strategy so others can audit entry, why, and exit TP/SL":

1. **Identity block first** (rows 1-2): title line naming the model/SW (`hermes-mercury3` style) and the chat name (e.g. `Local worker - trading`), then a scope/validation line stating PAPER-ONLY and the promotion bar (n≥100 forward, DSR≥0.95, PF≥1.30, 2× measured cost — nothing here is promoted).
2. **Header row** (row 3): `Timestamp EST | Model/SW | Chat name | Asset class | Symbol | Direction | Entry | Stop (SL) | Target (TP) | Strategy / why | Kill condition | Status`.
3. **One row per pick**; every row must carry entry, SL, TP, the why (strategy + market rationale), and a concrete kill condition so a later reader can audit entry/why/exit and when it should be invalidated. Status starts `OPEN (paper)`.
4. **Only picks in markets open now.** If only crypto is live, only crypto picks; say explicitly why other classes have none (equity queued for next open, FOREX hard-frozen, futures/bond/commodity data-blocked) rather than inventing entries.
5. The connector cannot add a tab (see `tracker-sheet-ops` pitfall 21): reuse a blank tab (e.g. `Copy of Sheet1`) and verify by readback.

## Pitfalls
- **Same-second pick ID collision**: ids embed datetime to the second; generating multiple picks per class in one cycle collides (observed as a duplicated GC=F row). Keep a seen-ids set inside the cycle and cap attempts (~6) per asset class; the id itself is not unique across two picks in the same second.
- **Low-priced symbols round stop == target**: Fixed — `min_tick = max(0.0001, price * 0.005)` with 4dp rounding and a post-round SL==TP recheck (applied to trading_sim.py). DOGE @ ~$0.06 previously gave SL=TP=$0.06 after 2dp rounding, forcing an instant 0.0% P&L close.
- **pandas `rolling` `idxmin`/`idxmax` return Timestamp labels**, not positions — comparing them to ints raises `'>' not supported between instances of 'Timestamp' and 'int'`. Use `.values.argmin()`/`.argmax()` (positional) inside pattern detection.
- **yfinance `.info` is slow and can raise**; wrap each source in try/except and fall back to the method pool rather than letting one symbol kill the whole cycle.
- **Futures tickers (GC=F, SI=F, CL=F, NG=F, HG=F) return EMPTY on `history(period="1d", interval="1m")` — that is a data-availability gap, not delisting.** yfinance has no intraday bars for many futures symbols, so the 1d/1m call yields zero rows and the sim logs "possibly delisted; no price data" and skips the symbol. Always fall back to `history(period="5d")` (daily) when the 1d call is empty, and take the last close. Probe BOTH calls before declaring a symbol dead — the symbol is almost always fine (verified live: GC=F $3783, SI=F $46.12, CL=F $83.15, NG=F $3.58, HG=F $5.66).
- **Audit closed picks by method/asset-class/side before judging which strategy has edge — a single overall win-rate hides the signal.** Group `data/closed.json` by `method` (ta_trend_follow, ta_momentum, ml_signal, analyst_rec, ta_counter_trend), by `asset_class`, and by `side`; compute N, win-rate, and avg `pnl_pct` per bucket, and only draw conclusions for N>=5. Observed pattern: ta_trend_follow was the only broadly positive method (+0.37% avg, 43% WR) while ta_momentum was the heavy loser (−1.35%, 18% WR) — an overall 31% WR would have hidden both. Write the per-method table to `method_audit.json` so the sim can tune toward methods with positive expectation.
- **Market-hour windows differ per class**: equity ~09:30-16:00 ET Mon-Fri; forex 24/5 (closes Fri 17:00 ET, reopens Sun 17:00); commodity approx 09:00-14:00 ET; crypto 24/7. Holidays are NOT modelled. Only generate picks/tests for classes whose window is open at the run time.
- **The hourly cron runs `trading_sim.py`, NOT `theory_test.py` — they are two parallel theory engines sharing `data/theory_tests.json`.** Patching only `theory_test.py` changes nothing in production. Put the resolution policy in one module (`market_open()` DST-aware calendar, `classify_resolution()` returning RESOLVE/HOLD/SKIP + reason, per-class stale floors: equity 0.10%, commodity 0.05%, forex 0.01%, crypto 0.01%) and import it from `trading_sim.py`; gate generation per class as well, and keep only one pending test per symbol+theory.
- **A "resolved" price-direction test on a closed market is not a hypothesis result.** Equity tests generated at 21-22 ET resolve against the previous close (observed: SPY 721.11 -> 721.1099853515625 scored LOSS, a 2e-6% move). Skip with reasons `CLOSED_MARKET_ENTRY` / `CLOSED_MARKET` / `HORIZON_SLIPPED` (elapsed > 2x target + 30 min) / `STALE_QUOTE`, preserve the old status for audit, and keep the backfill script idempotent (restore prior retro decisions before re-judging). Only `resolved_win`/`resolved_loss` may enter a win rate; publish the excluded counts by reason beside it.
- **Bare `python3` on this host's PATH is the Hermes bundled build and cannot import numpy** (`ModuleNotFoundError: numpy`), so the sim/cron must invoke `C:/Users/zerou/AppData/Local/Programs/Python/Python314/python.exe`. A cron prompt using `python3` only works if the agent improvises a pty fallback — fix the prompt to an absolute interpreter and verify the exact command.
- **The live resolver has no bar-at-horizon lookup.** It prices a test at the next hourly tick, so a 30m test is effectively measured at ~60m; treat that as a known limitation (or fetch yfinance 1m bars for entry+minutes) rather than calling the horizon exact.
- **Weekend scans: only crypto/memecoin windows are open (Sat/Sun); treat
  equity/ETF/commodity/bond/futures/options as closed, and forex as closed from Fri
  17:00 ET to Sun 17:00 ET.** For a closed class, evaluate the strategy at its
  LAST close and report it as pending-next-open — never claim a live entry on a
  closed market. **A user saying the market is open is not proof.** Print `America/New_York` weekday+clock first. Equity is live only when the last 1m bar's index date is *today's* session; a Friday 15:59 bar read on Saturday is the previous close — do not treat it as a fill or as an invalidation print. Crypto is the weekend path: Coinbase `products/<SYM>-USD/ticker` (bid/ask/time, no key) and require `time` within a few minutes; still apply the 1.22% round-trip cost model and do not size. **When the user asks for a live pick while the market is shut, arm a one-shot cron at the
  next session open instead of producing tonight's number.** Equities: the next weekday 09:35 ET (not 09:30 —
  give the opening range time to form), `timezone: America/New_York`, one-shot ISO timestamp, delivered to the
  chat. The job's first step must PROVE the market is open (NY clock on a weekday in the equity window, plus a 1m bar timestamp on that same calendar day) and abort with that message if not —
  otherwise a holiday or half-day fires the job into stale closes and it manufactures a pick. Say plainly why
  tonight is not possible; a stale close dressed as a live entry is the one thing to avoid. A homework invalidation ("first print below X") waits for that same 09:35 proof — do not mark it triggered or survived off a closed-tape last close. Report ELIMINATED strategies (falsifier TRIGGERED) as eliminated,
  never as valid entry picks, even if their raw backtest numbers look passable.
- **Scan every shortlisted row — including gate-failing / ELIMINATED ones — and record `gate_fail_check` instead of skipping.** The user wants them checked anyway: when a rule fires but the row fails gates (t<2, PF<1.25, eliminated), record fires=true + the failing gate + rationale + the real quote basis; never enter it.
- **Parallel class scans write separate `scan_out_<class>.json` files; only the parent merges into `live_paper_book.json`.** Children appending to the shared book concurrently clobber each other. Merge rules: append-only, dedupe on (symbol, id), closed-market fills carry `fill_status=PENDING_OPEN` + `fill_at` (next session open), and every entry price must be a real fetched quote with source+timestamp.
- **If a scan agent returns entries but wrote no file, recompute the signals from the raw cache yourself before persisting** — entry prices must be reproducible from cached daily bars (e.g. z-score vs SMA200/std200); an invented strategy id or unverifiable quote is grounds to reject the whole report.
- **`pick_symbol` fallback ignores the exclude set when ALL symbols in a class are already open** — it returns a random choice from the full list, so a same-second re-pick of an already-open symbol prints a phantom duplicate "NEW PICK" line (id collides, but the run_cycle dedupe guard drops it, so data stays clean). It is cosmetic, but if you want console output to match reality, log "NEW PICK" AFTER dedupe acceptance (in run_cycle), not inside generate_pick.
- **Duplicate symbol+side within N minutes not guarded**: GC=F SHORT opened twice one second apart with identical entry/SL/TP. Before generate_pick, skip any symbol+side already open within N minutes; this prevents duplicate open positions of the same side on the same symbol.
- **Dedupe guard skips all re-picks when every symbol in a class is open** — zero new picks even though the market is open. This is expected capacity-exhaustion behavior; do not treat a cycle with no new picks as a failure.
- **When the user says "proceed"/"go" after an interrupted multi-step task, resume THE active task** — do not pivot to unrelated work (repo git operations, job-board searches, benchmarks). Drift here cost multiple rounds of corrections; if the active task is ambiguous, ask one clarifying question instead of guessing.
- **Strategy-hub ladder recomputes from `evidence.trades[]`, not from headline stats**: when correcting a submitted strategy, replace the embedded trades array in the submission JSON (e.g. `docs/strategy_hub/submissions/hermes.json`), not just the stats fields — the page re-render trusts the trades array. Verify the RENDERED row (status/n/t) after re-render, not the JSON you wrote.
- **Hub dedup keeps the trade-richer copy — a fix reusing the old id can silently revert on regen.** The generator's dedup rule keeps whichever copy of an id has MORE embedded trades, so a corrected re-submission with fewer trades loses to the old row and its already-fired falsifier reinstates ELIMINATED. When the fix is a DIFFERENT spec (window/hold/universe/config), ship it under a NEW id and let the old id's verdict stand on its own ledger — never overwrite history a falsifier already condemned.
- **Check existing rows before submitting a family passer**: grep `strategies_hub.json` for the same symbol+side+signal intent first; decline near-duplicates (e.g. V2 ≈ buffy EQ-07 contango→long SPY; V9/V10 ≈ N06 short VXX) rather than stacking rows that are the same economic bet.
- **Open-position guard is a gate**: a strategy engine with no "one position at a time" guard lets overlapping signals stack trades, inflating n and clustered t (real case: 146 overlapping trades → 36 contract-correct, t_cl 3.52 → 1.22, dropped from CANDIDATE to ACCUMULATING). Recompute with the strict single-position contract before trusting any passer.
- **Correcting a ledger must end with the shipped engine reproducing it**: after replacing the standalone ledger file and the embedded `evidence.trades[]`, patch the engine source (add the missing open-position guard there) and re-run it so the shipped `code_path` produces the corrected trades; verify digit-for-digit against the corrected ledger before committing. A corrected page with a stale engine that regenerates the old inflated rows is a half-fix.
- **Dormant-regime passers get auto-RETIRED — that is the correct outcome, not a failure**: if the strategy's signal regime has not fired in >2 years (e.g. DFF<0.5% last seen 2022), the hub's staleness rule retires the row, keeping it on the page with a "retired (auto): last closed trade …" source and excluding it from rankings. Submit it anyway with full honest evidence, accept the RETIRED status, and explain the regime dormancy in the note rather than trying to defeat the retire.
- **ssh + quoted heredoc for python**: write the script locally and pipe it: `cat patch.py | ssh host 'python3 -'` (proven) — no scp staging, no nested-quote mangling. Embedding python in `ssh host 'cd ... && python3 - <<'EOF'...'` breaks on inner single quotes inside the heredoc (unexpected EOF / SyntaxError), and `python3 -c "..."` with nested quotes across ssh is equally fragile. Anything nontrivial goes through a local file first.
- **Never build a remote ssh path with `os.path.join` on Windows**: it emits backslashes, which the remote Linux shell mangles (observed: `/home/.../hub_scan\SPY_1d.csv` → `cat: .../hub_scanSPY_1d.csv: No such file or directory` because the backslash is consumed as padding). Build the remote path with forward slashes in an f-string (`f"{HOST_HUB}/{sym}_1d.csv"`) — and verify the command's exact string before running, since the local `os.path.join`-built path will fail identically every time.
- **Verify engine determinism by double-run hashing; blame cache refreshes before the engine**: run the engine twice and compare the output hashes with the embedded `generated_utc` line stripped — identical means deterministic. If results drift between runs, check the cache files' mtimes FIRST: a scheduled cache-refresh cron can rewrite the inputs (observed: host hub_scan refresh at 23:00 shifted one bond spec's floats ~1e-4 while every verdict held), so a re-run delta is usually data movement, not engine nondeterminism. Never hash untracked caches against git — `git show <commit>:<path>` on an untracked file returns the empty-string MD5 (`d41d8cd98f00b204e9800998ecf8427e`), a false "CHANGED"; compare against the working tree instead.
- **git commit message over ssh**: shell metacharacters (e.g. `|`) inside `git commit -m "..."` split the command (bash: `SIDE: command not found`). Keep commit messages pipe-free, or use `git commit -F <file>`.
- **A cron whose referenced script was deleted is a silent no-op**: verify the script file a scheduled job calls still exists (and the job ran recently) before relying on it to maintain a book/dashboard — observed with the daily forward-refresh cron pointing at a removed `forward_refresh.py` while the book sat unmarked; flag the gap instead of assuming the refresh is running.
- **Before declaring a restored cron fixed, run its EXACT command, not a friendlier variant**: the cron will invoke `python` (not `python3`), from its specific workdir, with the script importable and ssh BatchMode host access non-interactive. Verify `python --version` resolves, the module imports, and `ssh -o BatchMode=yes host 'echo OK'` succeeds — a script that works under `python3` in a dev shell can still fail under the cron's `python` or missing key auth.
- **A preregistered forward test sits at realized n=0 until its engine actually runs on schedule.** Registering a test in `preregistrations.json` (forward_start set) does NOT accrue forward trades — `forward_progress.json` shows realized n=0 and empty open_positions until `tools/hub_prereg_forward.py` is executed on the schedule. When evaluating candidate status, check the realized n in `forward_progress.json` (or the engine's last run) before claiming a strategy has forward data; n=0 after forward_start means the engine is not running, not that the market has no trades.
- **Hub `open_picks` can diverge from the live forward book.** The hub's `open_picks` list (e.g. 1 control sleeve) is not the same as the live book `tools/hermes_oos_hunt/forward_book.json` which may hold 8 real OPEN positions (R2 basket, BOND-B1c, FOREX-F3). The hub panel may lag or filter; when reporting live picks, enumerate the LIVE BOOK's OPEN status entries (with entry and mark prices) and reconcile against hub `open_picks` — report both counts when they differ.
- **Live-Signals panel field name**: the forward tracker writes `last_close`, not `last`; a renderer that reads only `last` shows "no mark yet" for every position — read `last` with a `last_close` fallback.
- **Acquiring data caches does not unblock an engine that hardcodes its universe — patch the engine, then re-run.** Engines in this repo hardcode symbol lists and cache paths (e.g. `SYMS = ["BTC","ETH",...]`, `CACHE_FILES = {"DBA": [], ...}`), so new cached symbols stay invisible until those literals are extended; a "BLOCKED" verdict after data acquisition means the engine, not the data, is stale. Also, when extending a cross-sectional engine with symbols whose history starts later (e.g. DBA 2007, COPX 2010 vs GLD/USO/SLV), replace any equal-length date-axis assertion with an inner-merge on common dates — otherwise the joined frame is shorter or raises.
- **A hub "Capital simulation unavailable: No module named 'forward_capital_sim'" error means the module FILE is missing — build it, don't paper over it.** `tools/forward_capital_sim.py` is imported by `_capital_books()` (in `strategy_hub.py`), which wraps the import in try/except so the page degrades to that error string instead of crashing; the error appears in TWO tabs (Forward + Live Signals) via the `__CAPSIM_FWD__`/`__CAPSIM_LIVE__` placeholders, so one missing module shows up twice. The module reads `reports/forward_capital_sim_<date>.json`. Read the actual report JSON BEFORE writing the reader — `forward.losers` is a DICT `{n, gross_pct, net_pct, cost_pct}`, NOT a list of losing trades, so naive `sum(t["net_pct"] for t in losers)` hits `AttributeError: 'str' object has no attribute 'get'`. Ship the module to BOTH repos: the generator repo `findtorontoevents_repo/tools/` (where the report lives, and where `_capital_books()` resolves `sys.path`) AND the review repo `antigravity_review_Nov192026/docs/code/tools/`. Verify by importing it from the hub's path and calling `forward_book()`/`live_book()` before rebuilding the page.
- **UX/dashboard edits must be made in the GENERATOR, not the generated HTML.** `docs/strategy_hub/strategies.html` is regenerated by `python tools/strategy_hub.py`; hand-editing the .html is silently wiped on the next regen. Patch the generator instead (CSS block, and the panel builder like `live_signals_panel()`), run the regen (it prints `wrote docs/strategy_hub/strategies.html and strategies_hub.json`), then verify the regenerated file with string greps for the NEW markers AND the absence of the old string, then copy the artifact to the review-repo copy (`antigravity_review_Nov192026/docs/strategies.html`). For a color-coded column, add classes in BOTH places: the CSS rule (e.g. `.num.pos{...}.num.neg{...}`) and the class emitted on the cell in the builder.
- **Backtest per asset class + data-quality audit**: see `references/asset-class-backtest-dataquality.md` for the aggregation algorithm (net_pct/gross_pct/cost_bps_rt from evidence.trades[]), the dashboard checklist (row count, status distro, duplicate IDs, required fields, numerics, dates, UX markers), and the hold-field backfill gap.

## Hold-window "what would have won" scans (paper, not picks)
When the user asks which names would have been most profit / least risk over
named calendar windows (last week Mon–Fri, Nov→yesterday, Jan→May, long-term
funds, meme/penny sleeves):

1. Label the deliverable **hindsight path stats on a convenience sample**, never
   a strategy or a size. Reproduce percents from Yahoo v8 daily (`query1.../v8/finance/chart/<sym>`) with a browser UA: buy first bar **open** on/after start, sell last bar **close** on/before end.
2. Quote the **actual last bar date** in the feed — it is often T-1 vs the
   calendar Friday the user named. Drop rows with `n_bars < 2` (one-point series).
3. Report return, close-path MDD, **high-low MDD**, and vol separately. Do **not**
   rank on `return / |MDD|` when close MDD is 0 (the ratio explodes; intra-bar
   pain is in HL MDD).
4. Audit tickers before ranking: reverse-split pennies that now trade in the tens
   are not pennies; sub-1e-5 coins round to 0% at 6dp; `GOLD` is Barrick not
   bullion; a `-USD` suffix with years of history that predate the token is a
   collision — drop it. Mutual funds: say whether you used raw close (dividends
   understated) or adj close.
5. Cross-check the method (not invented prices) with BrowserOS neo on a **new**
   tab, then close that tab. Keep paper / no-size / UNVERIFIED on anything not
   recomputed this run.

Full checklist: `references/hold-window-hindsight.md`.

## References
- `references/yfinance-signals.md` — exact yfinance field names for analyst + fundamental signals and their quirks.
- `references/hold-window-hindsight.md` — calendar-window buy-and-hold scans: bar convention, score pitfalls, ticker traps, not-a-pick rule.
- `references/oos-hunt-gates.md` — the hardened candidate-acceptance battery (cost floors, net-edge/tail/IS-coverage/WR-skew/OOS-n gates, non-negotiable bar conventions), the winner-variant discipline for fixing near-misses without overfitting, and the independent-verifier rule before publishing any live forward mark.
- `references/measurement-resolution.md` — five checks to run on any ledger or stats artifact before quoting a number: timestamp resolution vs "impossible" durations, side-expected sign (naive side audits flag every SHORT), naive vs clustered t, gate calibration (a zero-survivor gate must be power-tested), and the coverage/accounting denominators.