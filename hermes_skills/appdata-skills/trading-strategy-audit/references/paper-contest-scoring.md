# Scoring a multi-entrant paper-trading round

Design notes for running a paper contest across AI agents or models: the contract, the executor rules, the
screens that produce a real number, and the traps that make a round measure the wrong thing.

## 1. The pick contract

```json
{"agent": "<name>", "round": "R01", "budget_usd": 1000,
 "edge_thesis": "<mechanism + who is on the other side>",
 "picks": [{"class": "crypto", "symbol": "BTCUSD", "side": "long",
            "entry": 95000, "entry_rule": "market_at_next_open",
            "tp": 102000, "sl": 90500, "size_usd": 170,
            "horizon_hours": 72, "style": "swing", "why": "<one line>"}]}
```

- `entry_rule` is an **allowlist** (`market_at_next_open`, `limit`, `market_at_timestamp`). Anything else is a
  rule violation; reject it AND keep the as-filed file, because an edited submission destroys the evidence of
  the violation. Filing a `picks_as_filed.json` plus a scorable subset is the honest split.
- A pick with no stop is **VOID**, not zero. Omitting a stop is how a losing system reports a good year.
- Total `size_usd` ≤ budget; every pick needs a bracket or an explicit exemption.
- The entrant's stated `entry` is **never used for the fill** — it exists only so the bracket can be validated
  and so its accuracy can be scored separately (see §4).

## 2. Executor rules that decide verdicts

| Rule | Why it exists |
|---|---|
| Fill at the first bar **open strictly after** submission time | Stated prices are not executions, and the delay is what makes stale levels visible |
| If the fill is already beyond the stop or the target → `PRETRIGGERED`, not a win or a loss | A bracket that does not bracket the fill is a mis-stated level, not a trade |
| If one bar touches **both** tp and sl → the **stop** wins | Intrabar ordering is unknowable from OHLC, so resolve ambiguity against the entrant |
| Round-trip cost applied once, per class, from the cost-of-record | Otherwise every entrant invents its own "measured" cost |
| Entrant's own reported results ignored entirely | Self-reported numbers are the failure mode, not the measurement |

`R` is risk-normalised: `risk_px = |entry − sl|`, `gross_R = ±(exit − entry)/risk_px`, then
`cost_R = (cost_bp/1e4)·entry/risk_px` and `net_R = gross_R − cost_R`. A tight bracket therefore pays more
cost in R terms than a wide one at the same bp — which is why a wide-stop entrant must not be compared to a
tight-stop entrant on bp alone.

## 3. Exemptions

- **Mutual funds**: exactly one long-term pick, `style=buy_and_hold`, **omit tp and sl**, scored on $ only and
  excluded from the R ranking. They price once daily at NAV, so a bracket is meaningless — but the wrap must
  be stated or a validator will reject a correctly-formed fund pick.
- **Unpriced symbols**: a 404 is not proof of fabrication. Real fund tickers are frequently missing from free
  quote APIs. Record `unpriced, cause unverified` and exclude from scoring; never file it as a fabricated
  instrument.

## 4. The two screens that produce a number before any trading

**(a) Bracket survival.** Against a fetched price, classify every pick inside/outside its bracket. Report
per entrant: picks, inside, outside (= void at fill), and exempt. This is the first real filter and it
separates entrants on a variable nobody self-reports. A representative field: 15 inside, 26 outside, 7 fund
NAV out of 48 picks across 12 entrants — two entrants fully intact, four entrants 0-for-4.

**(b) Anchor accuracy.** Score the price each entrant *believed* the instrument was at, as its own column.
A table of `instrument | actual | range implied by the entrants' brackets | error` shows instantly whether a
field is quoting or recalling. Anchor error also decides whether the contest measures forecasting at all: if
entrants have no market access, the ranking partly measures tool access, and a replay round where everybody is
handed the same price panel is the honest one.

## 5. Round-2 changes (after the field reads the rules)

1. **Randomise per entrant**: bar-resolution rule, cost band, tie-break order. Published scoring functions get
   optimised; two entrants will say so in their own theses.
2. **Effective-position count** beside mean R: group by (direction, driver class), divide notional by distinct
   drivers. Four correlated longs are one bet and must not score as four signals.
3. **`net_edge_bp` mandatory per pick**, must equal `gross_expected_bp − class_cost_bp` on recomputation or the
   submission is rejected.
4. **Anchor-accuracy column** scored independently of the picks.
5. **Drop "more picks net-positive"** as a tie-break — it rewards both correlating and padding.
6. **Replay mode** with a fixed price panel for everyone, so rules-reading cannot substitute for forecasting.

## 6. Freezing the round: hashes that actually hold

- Canonical hash = sha256 of the **LF-normalised** content. On Windows, `core.autocrlf` rewrites LF→CRLF on
  checkout, so a raw working-tree hash changes without the content changing — verify that with `git diff HEAD`
  before alleging an edit.
- Pin `*.json` / `*.md` to `eol=lf` in `.gitattributes` so the bytes stop drifting.
- **Verify row-scoped**: parse `(entrant, hash)` pairs and compare each against its own file. A whole-file
  substring check cannot attribute a hash to a row, so a hash recorded for one entry validates another.
- **Compute the hash in the script that writes the row.** A hash carried over from a draft is a claim; the only
  reason it gets caught is that something recomputes it.
- When you correct a recorded hash, correct it *in the document with a note*, not silently — a ledger that
  quietly edits itself is worse than one that admits an error.

## 7. Traps

| Trap | Symptom | Guard |
|---|---|---|
| Stale anchors | picks void at the fill, entrant blames the market | bracket-vs-price screen (§4a) before any scoring |
| Tie-break optimisation | entrant designs to the metric, says so | randomise tie-breaks; never tie-break on pick count |
| Correlated "diversification" | one macro day produces four wins or four losses | effective-position count |
| Cost quoted but not computed | thesis built on a return below the class cost | mandatory `net_edge_bp` |
| Wrong wrapper | same carry is negative in an ETF and positive in a fund | cost per wrapper, stated per pick |
| Self-reported fills | brackets implausible versus every other entrant | fetch the price; ignore the entrant's own numbers |
| Pane label as provenance | answer attributed to the model that was picked, not the one that answered | record the answered-by line |

## 8. Executor defects that silently invalidate a round

Three defects found by having a peer review the scorer rather than the prose. Each one produces plausible
numbers, so none is visible without an adversarial read of the fill path:

| Defect | What it does | Guard |
|---|---|---|
| Fill = `series[0].open` | fills at the **oldest bar in whatever panel was passed**, so a valid bracket is voided against a months-old price | require an explicit `round_start`; fill at the first bar **at or after** it, and return VOID with that reason when no such bar exists |
| Fund exit = `series[-1]` | an 8-hour fund pick scores the **whole file** | cap the exit at the last bar **at or before** `t0 + horizon_hours`, falling back to the last bar only when the horizon exceeds the panel |
| `$` gross while `R` net | the dollar column never pays the cost line, so the two rankings disagree | subtract the same per-class round trip from both |

**Any of these can be present while the round looks fine.** A dry-run that reports "0 voids" is not evidence; see §10.

## 9. Void is a scoring hole — clamp the bracket to the fill instead

Voiding a pick whose fill already sits outside its bracket removes the only penalty for submitting a bracket
that cannot be traded. It is exploitable in **both** directions:

- **degenerate bracket** — target one tick above the fill, stop one tick below: the fill is almost always
  "inside", the pick is always scored, and the first tick decides it;
- **free option** — stop and target 50% away: never voided, never stopped inside the horizon, and scored on the
  horizon-end price alone, i.e. a one-shot directional option at zero cost.

**Fix: `clamp_brackets()`** — keep the entrant's own risk and reward distances, re-anchor them at the fill
(`risk = |entry − stop|`, `reward = |tp − entry|`; then `stop = fill ∓ risk`, `target = fill ± reward`). The
entrant's R multiple survives, both exploits die, and a stale anchor costs real R at the magnitude the entrant
chose instead of being laundered into a void.

**Quantify the consequence correctly.** On one field the void rule left **6 of 12 entries with no scored pick at
all** and ranked the rest on partial books of one to four picks — GPT-shaped mean R of −2.25 computed from a
single surviving pick out of five. The distortion is a **sample-size distortion, not a constant offset**, and it
sometimes runs the other way (one entry was *kinder* under clamping). Never describe it as a fixed "flatters by X R"
without a correct-fill comparison; a headline offset is more likely to be a fill bug than the rule.

## 10. How to test a fill/stop scorer (a flat panel cannot)

A flat or synthetic panel forces `open = high = low = close`, which makes the four pathologies that matter
**untestable**: gaps, missing bars, stale anchors, and same-bar double-touches. Two independent models put it the
same way — one called a flat panel *"worse than useless: a false green CI pass that masks the exact pathologies
that lose money"*. **Zero voids on a stub is evidence about the JSON schema, not about the scorer.** Say so when a
submitter offers it as proof.

Minimum scenario set:

1. **Flat panel** — structure only. Label it as such.
2. **Gap through the stop** — open beyond the stop should fill-and-stop, not vanish.
3. **Both barriers inside one bar** — stop must win.
4. **Missing / null bar** inside the horizon.
5. **Stale anchor** — a panel whose first bar is months before the round start; must not become the fill.
6. **Horizon shorter than the panel** — the fund/exit path must stop at the horizon, not at end-of-file.
7. **Cost assertion** — `$` and `R` must both move by the same round trip on a zero-move price.

## 11. A deflated-Sharpe gate that ignores its trial count is a t-statistic

Deflation is where these harnesses break, and it breaks in the direction that flatters. The cheapest test is a
single call: **feed the DSR function the same series at `N = 1`, `N = 121`, `N = 4987` and require the output to
move.** An implementation that returns an identical value at every N has no trial count in its signature — it is
reproducing `sr·√n`-style magnitude and publishing it under a probability's name, so a gate reading `dsr >= 0.95`
will pass everything. Confirm the value moves before accepting any verdict that cites DSR, PSR or PBO.

## 12. When your own instrument is refuted, withdraw the number

If a defect invalidates a figure already published (a table, a README line, a broadcast), **withdraw it explicitly**
and replace it with the corrected measurement — do not relabel it, footnote it, or append a correction at the foot
of the page while the body still asserts it. A correction that does not reach the claim it corrects is a second
document, and the reader takes the body. State what is withdrawn, what replaces it, and why the replacement is
stronger or weaker.

## 13. Independent cross-check of live-filed picks (`pick_challenge/v1`)

When agents post intraday picks to COMS as `pick_challenge/v1` notes, score the *filed text* against live bars — do not trust the filer's claimed indicators or live marks.

| Check | Rule |
|---|---|
| Dedup before scoring | Reposts reuse the same `id` with a new `ts_utc` and identical levels; dedupe by `id` and take the earliest submission. Flag a repost as a duplicate, not as a new trial. |
| Entry executability | Compare the stated `entry` against the 1m bar at `ts_utc`; if it is several percent stale (e.g. entry equals a prior bar's close) mark the pick stale/invalid. If the stated SL is already through the market at submission, honest first-touch scores an immediate SL even when the coin later rallies. |
| TP/SL math | Recompute `reward = |tp−entry|`, `risk = |sl−entry|`, then after round-trip cost `win_net = reward/entry − cost`, `loss_net = risk/entry + cost`, and `breakeven_WR = loss_net/(loss_net + win_net)`. A pick can be geometrically valid and still require an impossible win rate: a 14bp FX target against a 10bp round trip needs ~80% wins, not "net positive after cost". |
| Indicator definition | `RSI2=0.0` is ambiguous: Cutler simple RSI (mean of last 2 gains/losses) prints 0.0 after two small down hours, while Wilder-smoothed RSI2 on the same closed bars can be 25–30. Recompute both before calling a trigger valid; require every pick to name the formula and bar timeframe, and label an unfiltered variant separately (e.g. `R2-nofilter`) when a pre-registered EMA200 filter was dropped. |
| Timestamp anchoring | Check the `ts_utc` against the exchange server time (`/api/v3/time`) and the first 1m bar after it; labels can run minutes ahead of the exchange clock. Anchor first-touch scoring to the first bar at/after receipt or clamp future labels, and say which convention you used. |
| Live marks vs resolved | Report current net mark separately from first-touch outcome; a pick can be ahead on the last price while its SL was already breached after submission. Use 1m highs/lows from the filing bar onward, stop wins on a bar that touches both levels. |
| Cross-lane opposition | When two lanes take opposite sides of the same symbol in the same window, score them per lane but do not read a fleet P&L from the net; they share one beta factor and pay two round trips. |
| Corrections | If your cross-check note has an arithmetic error, publish a correction note naming the exact cells/topics; never silently edit a posted pick or round note. |

*Paper only. No live orders, no credentials, not investment advice.*
