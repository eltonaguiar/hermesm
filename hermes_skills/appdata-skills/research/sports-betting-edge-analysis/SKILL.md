---
name: sports-betting-edge-analysis
description: Use when testing sports betting markets for real edge.
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [windows, macos, linux]
metadata:
  hermes:
    tags: [sports-betting, odds, edge, backtesting, statistics]
    category: research
    related_skills: [trading-strategy-audit, strategy-cost-survivability]
---

# Sports betting edge analysis

Test a betting market for edge with historical odds and results, and compare sports on the same metric
(flat-stake ROI with its standard error), so "which sport has an edge" is answered with evidence.

## When to use

- "Which sport can I find an edge in", or comparing leagues, markets, or a tipster/system claim.
- Validating a pick strategy against closing odds before putting money behind it.

## Data sources (keyless, verified)

- **Soccer** - football-data.co.uk CSV:
  `https://www.football-data.co.uk/mmz4281/<yy><yy+1>/<league>.csv` (e.g. `2425` for 2024/25; leagues
  `E0` `E1` `D1` `I1` `SP1` `F1`). Results plus B365 closing odds (`B365H/D/A`, `B365>2.5`, `B365<2.5`)
  and other books' columns.
- **Tennis** - tennis-data.co.uk yearly `.xlsx`. The files live under an obfuscated path: scrape
  `https://www.tennis-data.co.uk/data.php` for `href=".../YYYY/YYYY.xlsx"` (ATP) and `YYYYw/YYYYw.xlsx`
  (WTA), then read with pandas + openpyxl. Columns include `B365W/L`, `PSW/L`, `MaxW/L`, `AvgW/L`,
  `Surface`, `Series`, `Round`, `WRank/LRank`.
- Read what a column actually is (closing price, a single book, the maximum across books) before
  comparing any two of them.

### Live / upcoming lines (keyless)

- ESPN's scoreboard JSON carries the current DraftKings line for games that have not started:
  `https://site.api.espn.com/apis/site/v2/sports/<sport>/<league>/scoreboard`
  (`football/nfl`, `basketball/nba`, `hockey/nhl`, `basketball/mens-college-basketball`)
  → `events[].competitions[0].odds[0]` with `details` (e.g. `"CLE -3.5"`), `overUnder`,
  `spread`, `provider.name`, and `homeTeamOdds/awayTeamOdds.moneyLine` when the book publishes it.
- The *same* endpoint cannot backtest: completed events come back with `odds: null`. Do not plan
  an ATS study on it — it is a live-slate source only.

## Live slate screen (when the ask is "any bets tonight?")

A slate screen is a **hypothesis generator**, not evidence: it is the one shape of this work
that has no history behind it yet. Run it in this order.

1. **Pull the slate and the current line in one call** (ESPN above), then keep only events whose
   start time is still ahead — a feed fetched at 12:54 ET is full of 13:00 ET games that are about
   to lock, and quoting a price you can no longer get is worthless.
2. **Build the rating from this season's completed games only**, game by game in date order. For
   Elo: 1500 start, K≈20 scaled by margin (`log1p(mov)/log(10) + 1`), home edge ≈55 Elo, and
   spread ≈ Elo-diff / 25. Walk it forward — predict each week with ratings from prior weeks only —
   or the validation is in-sample.
3. **Validate the rating before you use it**: report walk-forward MAE in points, the correlation
   between predicted and actual margin, and straight-up accuracy. That tells you whether the
   number is fit to compare against a line; it does **not** tell you it beats one.
4. **Sign the line against the home team** (see the `details` pitfall) and print model spread,
   market spread, and the difference side by side, sorted by absolute difference. A threshold of
   ~2.5 points is a reasonable "worth writing down"; anything smaller is inside the model's own MAE.
5. **Label every output paper and unvalidated** until historical closing lines are in hand. A
   model-vs-line gap with no ATS backtest is a question, not a pick — and the number to quote is
   the walk-forward MAE, because it bounds how much of the gap is noise.

Do not upgrade the language later: "the model disagrees with the market by 4 points" stays a
statement about disagreement until an ATS sample says otherwise.

## Procedure

1. Load matches that have both a result and the odds you will bet; drop the rest.
2. Expand each match into one bet per candidate outcome (home/draw/away, or each player to win), so ROI
   is computed per bet, not per match.
3. Flat-stake ROI `mean((odds-1)*won - (1-won))` with `se = std/sqrt(n)`. Quote the se every time: a
   2% ROI on 20k bets (se about 1%) is a maybe, not an edge.
4. Always compute favourite and underdog lines, plus odds bands (1-1.5, 1.5-2, 2-2.5, ... 8+). The
   favourite-longshot bias is the default structure: short prices near breakeven, long prices deeply
   negative.
5. Test line shopping: the same bet at the single book vs the best available price. In tennis that is
   the difference between -4.6% and +2.5% - the edge lives in the price, not the pick.
6. Slice any survivor by year, surface, tour, and tournament tier before believing it. An aggregate
   positive built from one hot subset is not repeatable.

## Measured baselines (re-measure; the window moves)

- **Soccer** (6 leagues x 5 seasons, B365 closing): no positive edge on any outcome or band -
  home -7.3%, draw -4.6%, away -8.4%, favourite -4.6%, underdog -5.6%, 8+ longshots -21.7%.
- **Tennis** (ATP+WTA 2022-2025): favourite -8.1%; underdog -4.6% at one book but +2.5% (se 1.2%) at
  best price. Grass +6.3%, hard +3.6%, clay -1.7%; Masters 1000 +8.3%, Grand Slams -5.4%.

## CLV test plans (pre-registration)

When asked to plan or run a closing-line-value test:

- **A CLV-vs-close entry filter is look-ahead.** The close is set at kickoff, after you bet. Split it:
  entry gate = `taken_decimal * p_fair(now) - 1 >= 3%` against the contemporaneous sharp no-vig price;
  validation endpoint = CLV against the *close*. A backtest that screens on the close keeps only the bets
  whose line moved your way and will overstate the edge.
- **CLV vs a no-vig close is literally EV**: `taken/(1/p_fair_close) - 1 == taken*p_fair_close - 1`. So the
  no-vig benchmark needs no extra theory, and the raw-close number is the vanity metric (in a 1.95/1.92 sharp
  market the raw-close CLV read ~2.2x the no-vig one). Log both, decide on the no-vig one only.
- **Low-limit markets manufacture CLV.** Gate on liquidity proxies before believing any number: main-line
  markets for major leagues only (no props/alt lines/periods/in-play), Pinnacle's own overround inside
  1.06 (2-way h2h) / 1.08 (3-way) / 1.05 (spreads-totals), taken price in [1.25, 5.00], >=3 sharp snapshots
  in 24h with <8pp implied-prob move.
- **A closing snapshot older than ~15 min pre-kickoff is stale** and is what dissolved the earlier +EV study.
  Register the window and reject outside it.
- **Quarantine, don't winsorise, outliers >15% CLV**: on a major market they are row mismatches (wrong side,
  wrong point, reposted suspended market), and counting them is how a test reports an edge that is a bug.
- Run rejected-market bets as an explicit control bucket: if their CLV matches the eligible bucket, the venue
  filter is not selecting liquidity and the metric is suspect.

### Capture implementation (closing-line writer) — free credits only, and trust the new ledger

- **The Odds API (and any metered odds feed) runs on FREE CREDITS ONLY — never paid calls.** This is a
  standing user gate: free tier is fine, spend is not. Set an automated budget-guard strictly below the
  free ceiling (e.g. cap at 450/mo when the free tier is 500/mo) so capture degrades to a probe instead of
  overrunning or billing. Arm the capture only via the repo variable that gates it, and verify the variable
  landed (`gh variable list`) rather than trusting the set rc.
- **A legacy CLV table whose rows carry closing=opening copies or zero sharp-book data is junk — do not mine
  it.** A table where thousands of rows have no Pinnacle reference and the "close" is a copy of the opening
  price cannot express bet-CLV at all; negative-CLV "edges" in the −2000%+ range are row corruption, not
  market truth. Build (or use) a dedicated bet ledger with a write-once close capture and treat only that
  as the instrument. The capture must record the entry quote and the closing quote from the same timestamped
  event window; any row where the two cannot be ordered (entry quote predates close quote) is invalid, not a
  CLV value.
- A closing-line capture that runs a writer on a schedule (e.g. every 10 min in `[kickoff-15m, kickoff]`)
  must have a freshness gate and a per-venue kill so a venue that stops publishing five cannot keep the
  aggregate looking alive.

## Pitfalls

- **A slate is not a ticket: land it as data + doc, never by injecting rows into the live ledger.** The
  public betting page's write path is usually an admin-key-gated endpoint (`action=auto_place` behind
  `ADMIN_API_KEY`) writing to a `*_bets` table; POSTing there without that explicit instruction writes
  into a production ledger you cannot cleanly undo. Commit the picks as a JSON artifact plus the method
  doc on a branch and open a PR — the owner then chooses to render it or place it. State in the PR why
  the ledger step was left out, and keep the honest label (paper, unproven ATS) inside the artifact so a
  future reader cannot mistake it for validated.
- **`details` names the favourite, not the home team.** `"CHI -16.5"` on a game where MIA is home
  means the *away* side is favoured. Resolve the token against the competitor abbreviations and
  sign the spread from the home perspective before comparing it to any model output: the number
  already carries the favourite's sign, so `home_line = num if favourite_is_home else -num`. Getting
  the mirror wrong (`-num` when the favourite is the away side) manufactures an edge of twice the
  line — a game quoted at 16.5 then shows a 25-point "edge" against a model that is only 7 points
  off. A gap larger than the model's own walk-forward MAE is the tell that the parse is inverted,
  not that the model is brilliant.
- **`details` is not always a spread — hockey publishes moneylines in the same field.** NHL
evidence looks like `"CAR -440"` (price) where NFL looks like `"CLE -3.5"` (points). Parse by
magnitude: an absolute value above ~100 is a moneyline, so convert to implied probability
(`-x → x/(x+100)`, `+x → 100/(x+100)`) and compare against a win-probability model, never against
a points-based spread. The puck line lives in a separate field.
- **A rating validated on margins is not validated against the line.** An Elo/power model can
  correlate well with the actual margin and still lose ATS; say which one you measured, and do
  not let a margin correlation stand in for a spread edge.
- **Season code is two digits at both ends** (`2425`), not `2025` or `20242025`; the wrong pattern
  silently yields zero usable rows.
- **Odds columns arrive as strings** in some files - `pd.to_numeric(errors='coerce')` before min/max, or
  `TypeError: '<=' not supported between instances of 'str' and 'float'`.
- **Best-price columns can carry stale quotes.** A Max-price edge is a hypothesis about getting filled,
  not realized profit; check whether it survives at the single book's price.
- **Do not call calibration edge.** The test is ROI at real prices, not implied-probability accuracy.
- **One league or season is a sample.** Pool enough matches that the ROI se is smaller than the effect
  you claim, and report n beside every number.
