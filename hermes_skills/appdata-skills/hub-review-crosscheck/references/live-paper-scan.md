# Live paper-trade scan (open-market entry picks)

Procedure for scanning open markets for valid PAPER entries from the gate-passing shortlist. PAPER ONLY — never a real order.

## Setup
- Shortlist: built by eligibility rule `status in (CANDIDATE, ACCUMULATING) AND evidence.n >= 50 AND mean_net_pct > 0`, or backtest results with `gates_intact=true`. Written to `research/hermes_edge_lab/live_shortlist.json`.
- Paper book: `research/hermes_edge_lab/live_paper_book.json` — append-only `legs[]`; dedupe on (symbol, id); never overwrite existing legs.
- Each scan class writes its OWN `scan_out_<class>.json` (entries / no_trades / gate_fail_checks) so parallel class-scans never clobber the shared book; the coordinator merges.

## Market open/closed discipline
- Crypto: open 24/7. FX: ~Sun 22:00Z–Fri 22:00Z. CME Globex: Sun–Fri with a daily maintenance break. US equity/ETF/options: 14:30Z M-F.
- When a market is CLOSED, record the signal with `fill_status: PENDING_OPEN` and `fill_at: <next session open>`; never book a live fill with a stale price. A Saturday scan of daily bars uses Friday's close — label the quote's bar date and mark `stale: true` when the last bar is not today.

## Scan protocol per class
1. Evaluate every shortlist entry, including failing/eliminated ones — record `gate_fail_check` for rows whose gates fail (t < 2, PF < 1.2, negative mean). A rule that FIRES but fails gates must be recorded as gate_fail_check, NEVER entered.
2. Rows whose rule is a bare spec name with no machine-readable definition → `UNIVERSE_UNKNOWN`, skip. Do not guess a universe or invent signal logic.
3. Signals must come from real fetched quotes (Binance ticker / yfinance) or the cached real-exchange bars in `data/cache/hub_scan/`; record source + timestamp per quote.
4. Merge: coordinator verifies entries by independently recomputing at least the directional signal from the raw bars before appending to the book.

## Verification (mandatory)
- Grep the host for claimed entry IDs — a fabricated report leaves zero trace.
- Read the paper book back after merging; assert leg count and fields.
- Cron: `tools/market_open_scanner.py` at `35 14 * * 1-5` evaluates the pending universe at US open; keep a dry-run mode for first-day runs.

## Reporting VERIFIED live picks (mark-to-market) — "what is real"
When asked for "live picks", the deliverable is OPEN positions from the canonical forward book, marked to current market prices — never a backtest, never a candidate list. Procedure:
1. **Locate the canonical fresh book**: `tools/hermes_oos_hunt/forward_book.json` (`kind=FORWARD`, has `marks_log`). Distrust any other book until you check its `generated_at` — e.g. `audit_dashboard/data/forward_book.json` was a stale snapshot (2026-11-27) with 26 OPEN entries that were NOT current. Verify freshness before reporting.
2. **Pull passes OPEN entries with a recorded fill** (`status=OPEN` AND `entry_px` not None). Rows in `NO_SIGNAL`/FLAT state (e.g. meme-reversion RSI checks) are NOT picks — exclude them explicitly and say why.
3. **Mark to market**: fetch live bars (yfinance `history(period="5d")`) for every open symbol; record `bar_date` (the actual last bar date) alongside the mark, and the UTC fetch time. Compute `pnl_pct = (mark - entry)/entry*100`.
4. **Report the honest picture**: quote entry date, entry price, mark, mark date, and PnL per pick — including CARRYING LOSSES. A seasonal basket that is down 2–6% vs entry is still a real pick; hiding the loss is fabrication.
5. **Flag non-live artifacts**: stale snapshot books (dated days earlier) get an explicit "snapshot, not current" flag; the hub's `open_picks` may hold only a nominal control row — name it as such, don't inflate it.
6. **Source chain**: every pick's `source` field (e.g. "live bars as of 2026-12-04") plus the mark's bar date is the audit trail — include both in the COMS note.

## COMS note for live picks
- One table: symbol | side | entry | mark | PnL% | strategy | signal. Follow with honesty notes (losses carried, stale books excluded, FLAT rows excluded).
- Cite the forward-book path + generated_at + the mark source as the citation; a pick with no entry fill or no live mark is not verifiable and must not be presented as real.
