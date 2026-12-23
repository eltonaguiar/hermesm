---
name: paper-trading-ledger
version: 1.0.0
author: hermes
license: MIT
description: Use when maintaining a paper trading ledger.
metadata:
  hermes:
    tags: [finance, paper-trading, ledger, audit, hermes-mercury3]
    related_skills: []
---
# Paper Trading Ledger

## When to Use
Load this skill when maintaining a paper trading ledger that tracks individual picks with:
- Model name and chat identity
- Per-pick entry price, take profit, stop loss
- Entry rationale and exit criteria
- Asset-class-level verdicts and gates
- Strategy rationale reusable by others
- Status tracking (OPEN/CLOSED/DEFERRED/WITHDRAWN)

## Recognize It
A paper trading ledger should contain these always-on elements:
- **Model name**: `hermes-mercury3` (per user specification)
- **Chat name**: `Elton (WhatsApp)` (per user specification)
- **Date format**: `YYYY-MM-DD HH:MM:SS EST` (per USER.md - never ISO/Z)
- **Required columns**: Picked At, Symbol, Asset Class, Model Signal, Entry Price, Take Profit, Stop Loss, Time In Force, Entry Reason, Exit Criteria, Status, Notes
- **Status values**: OPEN, CLOSED, DEFERRED, WITHDRAWN
- **Cost program**: mean +6.34bp vs 26bp round turn; median trade −38.99bp; 0/10 classes clear cost gate

## Diagnose in This Order
1. Verify the ledger has all 12 required columns in the correct order
2. Check that dates follow `YYYY-MM-DD HH:MM:SS EST` format (not ISO/Z)
3. Confirm model name is `hermes-mercury3` and chat name includes `WhatsApp`
4. Check that each pick has entry rationale citing specific technical signal (not vague)
5. Verify asset-class verdicts match the Latest class plan per the Per-Asset-Class Plan Tracker governance
6. Ensure strategy rationale sections exist for each asset class represented
7. Check that cost program parameters are recorded (6.34bp mean, 26bp round turn)

## Fix
1. Add missing columns or reorder to match the canonical template
2. Convert any ISO/Z dates to `YYYY-MM-DD HH:MM:SS EST`
3. Update model/chat identifiers to match user specifications
4. Add strategy rationale for any asset class missing it (use the Strategy Rationale template in references/)
5. Align verdicts with the current per-class plan; never promote a class without gate passage

## Rules
- **Date format**: Always `YYYY-MM-DD HH:MM:SS EST`. Never ISO/Z strings, even when a tool prints them. This is a user-specified standing preference.
- **Model name**: Always `hermes-mercury3`. Do not abbreviate or vary.
- **Chat identity**: Always include `WhatsApp` in the chat name field.
- **Cost program**: Record mean +6.34bp vs 26bp round turn; median trade −38.99bp; 0/10 classes clear cost gate. These are per-user specifications.
- **Per-pick TP/SL**: Must have explicit price levels or %-based targets with clear exit criteria. Vague "TP/SL" without levels is not acceptable.
- **Entry rationale**: Must cite specific technical signal (e.g., "MACD bullish crossover on 4h + RSI5070 shadow-only (CI-LB 0.89 < 1.15 bar)") not generic terms.
- **Asset-class verdicts**: Must align with the Latest class plan in the Per-Asset-Class Plan Tracker. Never promote a class without gate passage (CI-LB>0 at 2x cost, n>=100 forward, DSR>=0.95 where applicable).
- **Strategy rationale**: Must exist for every asset class in the ledger. Use the references/ files for templates; do not paste raw error transcripts.
- **Status tracking**: Use only OPEN, CLOSED, DEFERRED, WITHDRAWN. No other status values. Do NOT append qualifiers (e.g. `OPEN (paper)` is invalid — the status cell must be exactly the enum value). A status with a parenthetical fails `scripts/validate_ledger.py` and is the first thing the validator flags.
- **Paper-only disclaimer**: Every ledger must include the disclaimer: `Paper only, not advice`.

## Monitor open picks (recurring cadence)

While picks are OPEN, run a monitor roughly hourly (and whenever a board turn needs a high-leverage action and no kanban card is claimable). One pass:

1. Locate the per-pick entry/SL/TP/kill values in the ledger tab (on the tracker workbook it is `Copy of Sheet1`, header row 3: Timestamp EST | Model/SW | Chat name | Asset class | Symbol | Direction | Entry | Stop (SL) | Target (TP) | Strategy / why | Kill condition | Status). Pull live tape for each open symbol: OKX spot works — `https://www.okx.com/api/v5/market/tickers?instType=SPOT` (all) or `https://www.okx.com/api/v5/market/ticker?instId=BTC-USDT` (single, per symbol) → read `last`. Keyless Binance spot fallback when OKX answers 403: `https://api.binance.com/api/v3/ticker/price?symbol=<SYM>USDT` → `price`, and `https://api.binance.com/api/v3/klines?symbol=<SYM>USDT&interval=1d&limit=12` for daily closes.
2. Per pick compute `pnl_pct = (last / entry - 1) * 100` and check the trip lines against the pick row: kill (daily close / level breach), TP hit, SL hit. Report each as `holding`, `KILL breached`, `TP HIT`, or `SL HIT` — a breach is an event, not just a number. A STAGED entry (e.g. BTC 1/3 at three tranches) is measured against the FIRST filled tranche only and labelled `(staged)`.
   **Evaluate trip lines at the timeframe the ledger's own rule defines — kill conditions are daily-CLOSE checks, not intraday touches.** An intraday (15m/1h) wick through a kill price is NOT a breach when the closing print stays above it; only report `KILL breached` when the close actually breaks the level. Fetch 1D candles (OKX `?bar=1Dutc`; the default `bar=1D` is UTC+8-aligned and its closes differ from UTC daily closes by 0.5-1.7% — verified on 3 symbols: BTC +0.0002%, ADA 0.0%, INJ −0.0204% with `1Dutc` vs 0.48-1.75% with `1D`) to verify close-based kills instead of trusting an intraday low — a wick below the kill with a close above it is a false alarm that would wrongly close a live position.
   **The same close-based test applies to TP.** An intraday high above TP with a daily close below is NOT a TP hit — pull the last completed 1d kline and put both numbers in the detail cell (`ADA high 0.1356 vs TP 0.134, close 0.1325 → not a TP`) so the next session does not re-check it. Only a completed daily close at/above TP closes the pick. After a pick is CLOSED, later monitor rows price and average only the remaining OPEN picks (state the count, e.g. `3/3 OPEN priced`).
   **Binance 1d klines roll at 00:00 UTC = 19:00 EST.** After that instant `klines[-1]` is the new forming bar and the just-closed bar is `klines[-2]`; before it, `klines[-1]` is the last completed bar. Pick the last bar whose open time + 24h <= now before reading close/high/low for TP, SL and kill checks, and name its date in the detail cell (`last completed bar 2026-12-21`).
   **Funding-rate kills are checked from the perp funding history**: `https://fapi.binance.com/fapi/v1/fundingRate?symbol=<SYM>USDT&limit=12` returns 8h periods; compare the minimum `fundingRate` against the pick's threshold (e.g. kill when <= -0.05%/8h for 5 straight days) and quote the min in the row.
3. Average the open picks' unrealized PnL and report `4/4 holding, avg +X.XX%` with the worst/best and any breaches. Include the raw last prices in the detail cell so a reader can reproduce the math.
4. Append one line to both HERMES blocks (api rows 112+, local rows 172+, cols A–G): timestamp `YYYY-MM-DD HH:MM:SS EST`, label `Paper picks monitor #N + PnL`, detail with per-pick PnL and breach status, source `OKX live tape HH:MM EST` in col D, status `OPEN x<N> (+X.XX%)` in col G. The monitor appends to the HERMES block, NOT to the ledger tab.
5. Do not re-run a monitor inside ~45 min of the last one — the cadence is hourly; a 20-min recheck proves nothing and burns a turn. If it is too soon, pick a different high-leverage action. When the R-board is fully consumed and the tick prompt repeats, the next genuine high-leverage card is usually the next due monitor row (see tracker-sheet-ops loop-stop).

Kill/TP/SL levels live in each pick's row; a monitor that reports only prices without mapping them to those lines is incomplete.

## Close a pick when its TP/SL/kill fires

Monitoring and closing are two separate actions: the monitor only appends HERMES rows, but once a pick's exit line is breached the pick row itself must be resolved instead of re-reported as `TP HIT` every hour.

1. **Confirm on completed daily closes when the pick's rule is a daily-close level.** Binance spot klines need no key: `https://api.binance.com/api/v3/klines?symbol=<SYM>USDT&interval=1d&limit=12` → `[open_time, open, high, low, close, ...]`. Ignore the still-forming bar (dated today); take the first completed bar whose close crosses the level. Check the pick's own exit text first (`TP hit, SL hit, or kill condition (daily close breach listed per pick)`): a TP on a daily-close rule is confirmed by the close, not an intraday wick. Example: LINK-USDT entry 6.963 / TP 7.45 → first daily close >= 7.45 was 7.460 on 2026-12-17.
2. **Resolve the pick row in `Copy of Sheet1`** (rows: 4 BTC, 5 ADA, 6 LINK, 7 INJ on the current sheet — always re-read the range first, peers edit this tab): `Status` (col L) = `CLOSED` (exact enum, no qualifier); append the exit to the `Strategy / why` cell (col J): `| EXIT <YYYY-MM-DD>: TP <level> hit (first daily close >= TP: <close> on <date>). Closed at TP: +X.X% gross, +Y.Y% net of 26bp round turn`; and update the status summary row (A16 as of 2026-12-21, text `Status: 4 OPEN (paper). ...`) to the new counts, e.g. `Status: 3 OPEN, 1 CLOSED (...)`.
3. **Quote both pnl figures**: gross = exit/entry - 1; net = gross - 0.26% (26 bp round turn per the cost program).
4. **Append one HERMES row** (cols A-G) for the resolution event: timestamp `YYYY-MM-DD HH:MM:SS EST`, label, detail with entry/TP/first daily close/date and gross+net, source (sheet rows + Binance klines), evidence, status like `1 CLOSED at TP / 3 OPEN`.
5. **Read back** the edited cells and the appended HERMES row before reporting.

## Resolve a pick once its hold window expires

A peer's pick post (challenge note, inbox ask) is reviewed in this order: arithmetic, rule fit, independence, outcome.

1. **Arithmetic**: recompute TP/SL from the stated rule (`entry ± k*ATR`, `entry*1.07`). They must match the posted numbers exactly; a mismatch is the finding.
2. **Rule fit**: check the indicator values the rule names at entry (price vs EMA stack, RSI band). A pick that violates its own rule is invalid regardless of outcome.
3. **Independence**: N picks on correlated symbols are one factor bet, not N observations. Say so before scoring them.
4. **Outcome from real bars, conservative**: fetch the pick's own timeframe from the entry timestamp (Binance spot klines need no key: `/api/v3/klines?symbol=<S>&interval=1h&startTime=<ms>&limit=1000`), walk bars in order, first touch wins, and when one bar contains BOTH TP and SL count the SL. **Stop the walk at max_hold** - a TP touched after the hold window is not a win, because the position would already have exited at the horizon (and a post-horizon SL is not a loss either). Drop the bar straddling the horizon: an intra-bar hit inside it cannot be proven to pre-date expiry, and SL-first ordering would credit a post-horizon stop just as readily. After max_hold, exit at the last close. The same bound belongs in any resolver you review: it must filter bars to `entry + max_hold` before first-touch, and it must do so in the replay itself, not only in a later expiry check.
5. Quote the result net of the class round-turn cost (crypto 20bp) per pick and the mean across picks, with n. Small n is a demo of the mechanics, never evidence of an edge - the edge claim belongs to the pre-registered forward ledger, not to a handful of resolved picks.

## Open a forward test for a new lead (pre-register, then mark daily)

A backtested lead is not evidence; forward rows are. Before the first mark:

1. **Pre-register in a file the next session cannot renegotiate** (`PREREGISTRATION.md` next to the ledger): the exact book, the margin/collateral plan, costs charged once at entry/exit, the hurdle rate, day-30/day-60 gates, kill rules (e.g. rolling-50 mean below a floor, basis breach beyond a bound), and the promotion bar (n >= 100 forward days AND all gates AND survived a regime change).
2. **Write the day-0 row with real prices**, not recalled ones: spot, perp mark, basis in bp, current funding, next funding time, and the expected return so later rows can be judged against a written expectation.
3. **One append-only JSONL ledger, one row per UTC day, idempotent.** The marker script fetches live prices, sums funding paid since entry, and exits early when a row for today already exists (`mark_day` field) — run it twice and the second run must print `already marked`.
4. **Schedule it so it accumulates without a session**: a Hermes cron job with `no_agent=True` running the marker script daily, `deliver: local` (a daily chat ping is noise). **The cron `script` path must be RELATIVE to `HERMES_HOME/scripts/`** — an absolute path is refused at creation, so install a copy there whose ledger root is a hardcoded absolute path (never `dirname(__file__)`, which would resolve to the scripts dir).
5. **Judge the forward result on return on capital, not on notional.** Total capital is the spot leg plus perp margin; quote ROE against the cash/T-bill hurdle at each margin assumption and name the breakeven margin. Yield-bearing margin collateral (e.g. exchange products that keep earning while posted as margin) changes the verdict and must be priced in or explicitly excluded.
6. Keep the ledger's own honesty columns: which risks are NOT priced (exchange insolvency, ADL tail), and never promote from a high Sharpe alone when the Sharpe excludes a tail risk.

## Keep a sealed paper monitor honest across session markets

A forward paper monitor that walks hourly bars must not apply 24/7 adjacency rules to markets that close. Two separate checks, two separate rules:

- **Entry adjacency**: the strict "next bar must be within one bar of the signal" rule belongs only to continuously trading markets (crypto). For EQUITY/ETF/BOND/FOREX/FUTURES a signal outside the session legitimately waits for the next open - record the wait (`entry_wait_hours`) and enter at the first tradable bar's open. Raising there instead keeps the monitor red until its auto-cancel window.
- **Resolution gaps**: never treat a hole as a market closure silently. Accept it only when ZERO minutes of the cash session fall inside the gap, computed DST-aware from the exchange timezone (`zoneinfo`), and only for classes with a known session. Everything else stays strict, and the class with no session concept (crypto) must still raise.
- **Holidays remain unhandled** by a weekday session model: say so rather than widening the rule until the monitor is green by construction.
- **Write the tests in exchange-local time converted through `zoneinfo`.** Hand-computed UTC offsets are wrong half the year (09:30 ET is 13:30 UTC under EDT, 14:30 under EST); a test built from a guessed offset fails against a correct helper and invites you to "fix" the helper.

## Aggregate a large ledger honestly (millions of rows in MySQL)

When a ledger lives in a MySQL table big enough that you build rollup tables instead of querying it live, four rules decide whether the answer is real. Apply them in this order, before quoting any mean, win rate, profit factor or significance number. Full SQL patterns and calibration: `references/ledger-aggregation-integrity.md`.

1. **Recompute pnl from prices; never aggregate the stored `pnl_pct` column.** Stored pnl mixes units inside a single strategy — the same column holds percent and percent*100 (a +0.7017% move stored as `70.1749`). One column cannot be repaired by scaling; recompute `((exit/entry)-1)*100*sign` and keep the stored value beside it as `sum_pnl_raw` so the divergence stays visible.
2. **Deduplicate before counting anything.** Rows are not trades: a 1.7M-row strategy was 1,624 distinct trades (1,063x duplication), and 78 of 79 strategies duplicated more than 50x. Dedupe on `(symbol, direction, entry_time, exit_price)` via a hash key, and compute the statistics over the deduplicated set. Every n and every t-stat taken on row counts is inflated.
3. **Guard implausible rows and publish the exclusion count.** A resolver can write one symbol's price into another symbol's row — a 1.27 FX pair carrying an exit price of 1182.31, a SOL row carrying BTC's price. Exclude `|pnl| > 100%` from the aggregate, keep them as `n_outlier`, and show that column next to every figure. Three such rows in 4.06M turned a −0.591% mean into a +699% one, so rarity is not a reason to skip the guard.
4. **Test significance per day, not per row.** Collapse to one observation per (symbol, day) before the t-stat, and report `days` and `symbols` beside `t`. The highest per-trade t came from 73 trades on ONE symbol over 22 days; treating those as independent draws overstated the sample by ~1.8x. A high t on 1 symbol is a regime observation; a high t on 133 symbols over 787 days is an edge candidate.

Two query-level gotchas that cost time on this class of work:

- **`information_schema.TABLE_ROWS` undercounts badly** (27.2M estimated vs 39.2M actual). Never size a chunked scan from it; `SELECT MAX(id)` and count what the windows return.
- **A literal `%` in SQL breaks parameterized execution.** `DATE_FORMAT(entry_time,'%Y-%m-%d')` in a query passed with `%s` params raises `Not enough parameters for the SQL statement` (the driver reads `%Y` as a placeholder). Use `UNIX_TIMESTAMP(entry_time)` instead of `DATE_FORMAT`, or escape every `%` as `%%`. Commit on the **connection**, not the cursor.

## Strategy Rationale Sections (per asset class)
Each asset class in the ledger must have a corresponding section documenting the full end-to-end strategy:
- **Signal**: The technical condition triggering the entry
- **Entry**: Exact entry condition and order type
- **TP**: Take profit price or percentage with clear target
- **SL**: Stop loss price or percentage with clear target
- **Hold**: Time horizon or expiry condition
- **Exit**: Conditions that close the trade (TP, SL, expiry, reversal)
- **Carry/Fees**: Any funding costs, round-turn costs, or slippage assumptions
- **Status**: Current status and any checkpoints or re-evaluation dates

## Asset Class Coverage
The ledger should cover some or all of these asset classes, with strategy rationale for each:
- CRYPTO (BTC-USD, ETH-USD, SOL-USD, etc.)
- EQUITY (AAPL, NVDA, etc.)
- BOND (IEF, total-return series, etc.)
- ETF (SPY, VFV, VEU, etc.)
- FOREX (EURUSD, GBPUSD, etc.)
- COMMODITY (Gold, Silver, etc.)
- FUTURES (if roll-adjusted series exists)
- Cost Program (applies across all classes)

## Strategy Rationale Templates (references/)
The following reference files should exist under `references/` for reuse:
- `references/asset-class-verdict-table.md` — Decision table mapping each asset class to its current verdict, evidence thresholds, and gate conditions
- `references/cost-program-details.md` — Full cost program parameters and calculation method
- `references/strategy-rationale-template.md` — Blank template for documenting strategy rationale per asset class

## Templates (templates/)
- `templates/paper-trading-ledger-template.xlsx` — Excel template with the 12 canonical columns, data validation, and section headers for Strategy Rationale
- `templates/strategy-rationale-blank.md` — Blank markdown template for strategy rationale sections

## Scripts (scripts/)
- `scripts/validate_ledger.py` — Stateless validation script that checks: column order, date format, model name, chat name, required fields per pick, and verdict alignment with per-class plan. Exits 0 on clean, 1 on findings, 2 on evaluation failure.
- `scripts/check_cost_gate.py` — Checks a pick's cost gate: round-trip cost vs 6.34bp mean, gate status, and whether n>=100 forward or appropriate forward period for the class.

## Tell a Valid Lead from an Invalid One
Valid ledger: has all 12 canonical columns in order, dates in `YYYY-MM-DD HH:MM:SS EST` format, model=`hermes-mercury3`, chat includes `WhatsApp`, every pick has entry rationale with technical signal, every represented asset class has strategy rationale, verdicts align with per-class plan, cost program parameters recorded, paper-only disclaimer present.
Invalid ledger: any of the above missing or wrong — apply the Fix steps above.

## Tell a Real Edge from a Paper One
A paper pick has real edge when:
- Entry rationale cites a specific, backtested technical signal with CI-LB or t-stat
- TP/SL levels are derived from market structure (swing high/low, support/resistance) not arbitrary percentages
- The strategy rationale documents the full edge-generation mechanism
- The class verdict aligns with gate passage (CI-LB>0 at 2x cost, DSR thresholds, n>=100 forward)
- Costs are measured and recorded (mean +6.34bp vs 26bp round turn)
- No new emitters are added per A6 trial freeze without payer/registry pre-registration

Nothing to save.: If no ledger is currently being maintained and no new picks are being posted, there is nothing to capture. only create this skill if actual ledger maintenance is underway or about to begin.