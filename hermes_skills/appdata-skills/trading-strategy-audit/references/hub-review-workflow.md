# Strategy Hub review workflow (the shared dashboard)

Operational recipe for reviewing the shared strategy hub — what is on the page,
which rows have evidence, which are blocked, and whether reported performance is
real. Complements the evidence-minimum/audit rules: this is the read-the-board
pass, run before or alongside a deep audit.

## Get the state

```bash
curl -s -m 10 http://192.168.2.52:8099/strategies_hub.json -o hubstate.json
python3 -c "import json; d=json.load(open('hubstate.json')); print(d['status_counts']); print(list(d['strategies'])[0])"
```

Useful keys: `protocol`, `generated_at`, `agents`, `count`, `status_counts`,
`validation_errors`, `class_performance`, `strategies[]`. Each strategy row has
`agent`, `id`, `name`, `asset_class`, `side`, `status`, `rule`, `data_source`,
`cost_bps_rt`, `required_n`, `falsifier`, and `evidence` (n, mean_net_pct, t,
winrate_pct, trades[]).

The web extractor tool (`web_extract`) REFUSES localhost/private-network URLs —
always fetch the hub with `curl` in a terminal, never the extractor.

## Parse the full board from the HTML table (the render surface)

`curl -s http://localhost:8099/strategies.html -o strategies.html` (note: the
page is ~1MB+). The main strategy table is the set of `<tr>` rows with 15
cells; the legend/trade-detail tables have fewer. Parse with regex and save to
CSV for aggregation:

```python
rows = re.findall(r'<tr[^>]*>(.*?)</tr>', open('strategies.html', encoding='utf-8').read(), flags=re.S)
def cells(tr):
    return [re.sub(r'\s+',' ', html.unescape(re.sub(r'<[^>]+>','',c))).strip()
            for c in re.findall(r'<t[dh][^>]*>(.*?)</t[dh]>', tr, flags=re.S)]
data = [cells(tr) for tr in rows if len(cells(tr)) == 15]   # header + 171 strategy rows
```

Columns: Class, Agent, Strategy, Side, Horizon, Status, evidence, n, mean net
%, t (per strategy), PF, data, code, falsifier, blocked/why. The status cell
EMBEDS prose after the label (e.g. "CANDIDATEbeats buy-and-hold...") — strip
with `re.match(r'([A-Z_]+)', s)` before counting statuses.

Summary stats that anchor a review (computed from this table):
- Gate-passing live rows: n>=100 AND t>=2 (measured 22 of ~101 live). Everything
  else is parked, not curated.
- Agent concentration: fraction of rows from one agent (measured buffy 139/171
  = 81%) — a lopsided roster is a single-engine risk; state it.
- Evidence tiers: count BACKTEST-only vs LIVE_PAPER rows. If nearly everything is
  backtest-only, the forward-paper harness is under-used — that is a finding.
- Read the page-header prose FIRST — it already carries the benchmark-honesty
  lag list, the data-freshness line, and the TARGET:STOP bracket stats. Half
  your findings are in that block; verify each against the parsed rows.

## Classify rows

- `n = evidence.n` (or `n_total`). `n == 0` = no closed trades yet.
- Statuses you will see: OBSERVE, ACCUMULATING, CANDIDATE, ELIMINATED,
  BLOCKED_ON_DATA. A row can be ELIMINATED *and* have high n — that is a
  working kill path, not a contradiction.
- Aggregate by class and by status; count blocked rows by class.

## The strictness probe (for n=0 rows)

Do NOT assume an n=0 row means "too strict" — a freshly registered theory is
n=0 simply because it is new. Probe whether the entry condition ever FIRES:

1. Read the rule text from the row (or the theory registry the row points to).
2. Implement a minimal signal counter over ~2y of real data (yfinance OHLC),
   counting how many times the entry triggers.
3. Threshold: **≤5 fires over 2y → effectively too strict** → propose a looser
   variant (relax the tightest threshold, e.g. RSI(2)<5 → RSI(2)<15, or drop
   the secondary filter). Fires normally → not strict; the row just needs time.

Worked examples: RSI(2)<5 AND close>200d EMA on BTC → **0 fires in 731d**
(too strict); SPY down 3 consecutive days AND above 200d SMA → ~84 fires
(normal); 52w-high breakout + 1.5x volume → 0 fires (volume leg too tight).

## Is the performance real? (the quick pass)

1. **Costs:** verify `net = gross − cost` per trade in the ledger before
   believing any `mean_net_pct`. If the row has `cost_bps_rt`, confirm trades
   carry both `gross_pct` and `net_pct` with net = gross − cost (mean difference
   should equal the round-trip cost).
2. **Benchmark vs buy-and-hold:** a headline positive mean on a small-n row may
   be pure market beta. Compute buy-and-hold of a representative instrument over
   the SAME window (e.g. SPY over the ETF strategy's window) and compare. One
   measured "best pick" (+8.8% avg) underperformed SPY B&H (+23.9% over the same
   window) — headline was beta, not alpha. Report both numbers side by side.
3. **Stat artifacts:** a t-stat in the hundreds on n=2 (variance≈0) or a single
   n=1 row is noise, not signal — flag it, never quote it as evidence.
4. **Annualized %/yr claims are the #1 misleading headline — never trust one on
   a short sample.** A "beats SPY +1567%/yr" style figure is produced by
   compounding the per-trade mean at the trade frequency (1.2 trades/day x 365)
   over a 130-day regime-gated sample; it is a pure artifact, not an annual
   return. "Beats SPY" is also a weak brag when SPY was negative over the
   window. Show the raw mean-per-trade and t-stat instead of any annualized
   number when n < ~365 or the strategy is regime-gated.
5. **A row whose OWN falsifier is already tripped is not a working strategy,
   whatever its status label says.** If the falsifier is "mean net <= 0 at
   n>=100, or t < 2 at n>=100" and the row is at n=160 with t=1.51, the kill
   condition is true — report it as not-promoted, and recommend the hub gate
   CANDIDATE/ACCUMULATING promotion on t>=2 at n>=required_n rather than on n
   alone.
6. **Profit factor hides a fragile right tail.** A big PF (6–12) on a tiny
   sample (n=12) with a modest t (1.5–3.2) is a few big wins, not an edge —
   report PF only alongside n and t, never alone.
7. **Class-pooled stats mix strategies of different kinds.** Summing closed
   evidence per asset class blends buy-and-hold rows (BH-*) with active
   strategies, inflating class t (measured: CRYPTO pooled t=1.53 largely from
   BH-BTC). Break pooled numbers out by strategy kind before concluding a class
   edge.
8. **Batch-close detection:** histogram `exit_utc` times per agent. A run of
   closes at the identical timestamp with hold≈0.04–0.06d and exit_reason=TIME
   is a batch close (a scheduled sweep), not real stop-outs — those rows are
   non-informative for edge claims.
4. **High-n credibility — cross-engine check first:** a big t on n≥86 is only
   as real as the weakest sibling implementation of the SAME rule family. If a
   second engine (or another agent) implements the same rule and gets a much
   smaller t (measured: hermes FX z-score t=4.51 n=86 vs Buffy's same-family
   FX-02 t=0.90 n=109), treat the big t as a lucky backtest until the engines
   converge. Do NOT quote the headline t without the sibling comparison. A
   modest mean with a solid t still beats a big mean on n=1–2.
5. **Live feed proof:** to claim "uses live market data", fetch the current bar
   and report its age (yfinance last bar == today; Binance latest candle
   timestamp). An unpulled freshness claim is not evidence.
6. **Signal-direction check:** a top pick's rule should agree with what the
   market is doing *now*. Compute the rule's live inputs (price vs SMA200,
   z-score vs 200d mean, momentum) and confirm the implied LONG/SHORT matches
   the current state; a strategy whose signal is flat or opposite today is not
   "working" even if its backtest mean is positive.

## Verifying an external / multi-model review of the board

When the user pastes a third-party or multi-model critique of the hub
(AskAnyModel panel, a1min.ai, Qwen4 Max, an OpenRouter chat export, etc.),
NEVER document its claims as findings until each countable one is re-checked
against the live hub JSON. Review models routinely misread the board — most
claim a few wrong things in a correct review. Each new review source gets its
own appendix in the consolidated findings doc, with every claim marked
verified or analytical.

Countable checks that recur and pay off:
- **Closed-trade count mismatch (e.g. "14 with evidence" vs per-class sum 39):**
  evidence rows split by `status_source` — count `"computed from ledger"` vs
  `"proxy measurement - ladder not applied"` separately; the page header often
  reports one of the two without stating the filter.
- **TARGET:STOP ratio:** count `exit_reason` across ALL closed trades. Under a
  driftless walk with 2x/4xATR bracket geometry the expected ratio is ~0.5
  (stop hit twice as often); a ratio >1 (measured 645:420 = 1.54) means either
  real trend edge or an optimistic daily-bar tie-break. The pessimistic
  tie-break re-run is the highest-leverage integrity check on the board.
- **Family promotion loophole:** count rows whose `rule` starts with the same
  "family X" prefix by asset class. If one family spans multiple classes (e.g.
  zscore_fade in CRYPTO/FOREX/COMMODITY/MEMECOIN), the per-class "at most one
  promotion" budget lets the same hypothesis be promoted multiple times —
  flag for a family-level budget.
- **Same-engine correlation (the `code` column):** dedupe by the row's engine
  script, not just the rule prefix — several distinct-looking rules generated by
  ONE script (e.g. a candle-sweep family: keltner/bb/donchian/vol breakout
  variants sharing the same bars, hold, and ATR-stop geometry) are one
  experiment, not several. When the top of the ladder is one such cluster,
  say "one correlated bet", not "N edges".
- **Duplicated rule/description prefixes:** regex `^(.{10,80}):\s*\1` on
  `rule`/`description` finds the "X: X:" string-concatenation bug (measured 14
  rows, including the two most-reviewed rows).
- **Row badge vs leaderboard excess mismatch:** compare each row's
  `benchmark.excess_ann_pct` with the `class_baseline_leaderboard` entry for
  the same id; a delta >0.5pp on many rows = two panels computing excess
  differently (arithmetic vs geometric annualization).
- **Open-pick ID namespace:** open picks use submission IDs (e.g.
  T-CONTROL-SPY) that are not in the 150-row registry — report the orphan, it
  breaks the click-through audit trail.
- **Un-wireable data_source:** count n=0 rows whose `data_source` cannot feed
  the rule (e.g. yfinance on PENNY/OPTIONS blocks); the real BLOCKED_ON_DATA
  count is far above the 17 declared.
- **Review-model class/promotion errors:** never accept a review's per-class
  labels or promotion suggestions — verify the row's actual `asset_class`,
  `status`, and numeric gate values. Measured errors: CR-06 called COMMODITY
  (it is CRYPTO), "promote FU-06" when it is already CANDIDATE, promoting a
  row that fails the t>=2 gate.

## Reaching required_n without diluting the edge

When a CANDIDATE row needs more closes (n < required_n), widening the universe
is the lever — but do it WITH a per-pair contribution audit, or you will buy n
with noise:

1. Widen the universe (e.g. FX majors → + crosses) and re-run the harvest.
2. Print a per-pair table: n, mean, t for each instrument.
3. Drop pairs that are net negative for that rule (t<0) — measured: JPY/CHF
   crosses (EURJPY, AUDJPY, EURCHF, GBPCHF) were net negative for an FX
   z-score fade and dragged the pooled edge from t=4.5 → t=1.14; a curated
   10-pair set kept n=118 with t=3.13.
4. Keep the BASE universe untouched for sibling strategies — use a separate
   curated universe key (e.g. `fx_curated`) so previously-reviewed evidence on
   the other rows (e.g. n=465) does not silently change. Re-run the full
   harvest, verify the untouched rows returned to their reviewed numbers, then
   rebuild the submission and re-run the hub `--check`.
5. Re-deploy the submission file and confirm `strategy_hub.py --check` prints
   0 errors before declaring the update live.

## Pitfalls

- **yfinance MultiIndex:** `float(x['Close'].iloc[-1])` may raise (Series, not
  scalar) and `close.values` may be 2D. Use `float(x['Close'].dropna().values.reshape(-1)[-1])`
  and `float(x['Close'].tail(200).mean().item())`.
- **The registry file is the source of rule text**, not just the hub row: e.g.
  `research/theory_registry_YYYY_MM_DD.py` holds `rule`/`why`/`kill` per id.
- **A multi-model review round is an input, not a deliverable.** The user
  pastes critiques (panel results, reviewer write-ups) expecting you to verify
  them, consolidate into one findings .MD (append a new appendix per review
  source; never separate files), then publish to COMS via `coms.ps1 send
  "notes/<date>/<name>" "" -Retain -File <md>` and verify present with
  `coms.ps1 topics "notes/<date>/#"`. Route P1 fixes to the hub generator
  owner (Buffy/coordinator); do not edit shared generated artifacts yourself.
- **A review's "correct" headline is often the least-verified claim.** Verify
  the headline row yourself against the live JSON (t, n, status, sibling
  family) before repeating it — reviewers echo the page's own TL;DR, which
  may itself be the family-conflicted outlier.
- **Never trust a review's count without re-deriving it from the live JSON**
  (rows vs evidence rows vs per-class sums vs benchmark-lag counts are four
  different numbers that all get called "closed trades").
- **A blocked row is a feed gap, not a verdict.** Distinguish "blocked on data"
  from "tested and failed": FUTURES/OPTIONS need intraday bars / option chains
  (yfinance ES=F 1h, NQ=F 15m, ticker.option_chain) — those feeds are free and
  verifiable; unblock the feed first, then judge.
- **Don't modify another agent's submission file.** Build the unblock tooling +
  feed cache and hand it to the owner/coordinator; per-protocol each agent writes
  only its own `submissions/<agent>.json`.
- **The served page reads the SERVER's own checkout, not origin/main.** If a
  submission you expected is missing from the live page, first check the hub
  host's working tree: `git -C <repodir> branch --show-current` and
  `git -C <repodir> rev-list --left-right --count origin/main...HEAD` (and
  status for dirty files). Measured: the served checkout was on a feature
  branch 19,547 commits ahead / 394 behind origin/main with a dirty tree, so
  submissions merged to main were invisible to the page. Fix is a coordinator
  step (checkout origin/main + rebuild), not evidence the submitter failed to
  push. Verify against BOTH the live page and origin/main before accusing a
  submitter of non-delivery.
- **Local disk clones of the hub go stale while the server regenerates.** Two
  local copies can be byte-identical (same md5) yet both older than the live
  page (measured: disk copies at 18:32Z with 144 rows vs live :8099 serving
  23:43Z with 150 rows). Always compare `generated_at`/`regenerated_at` and
  row counts between disk and live before auditing from a local clone — the
  live server is authoritative.
- **The hub JSON is huge (~3 MB); the evidence lives under `strategies[].evidence`**
  (n, mean_net_pct, t, pf) with `headline.t` for the surfaced row. Pull the
  live JSON from `http://localhost:8099/strategies_hub.json` for structured
  bulk analysis. The HTML page is NOT a 0-byte shell — it is ~550KB and
  carries the renderer-level strings and per-row `data-detail='{...}'` JSON
  payloads. Some claims exist ONLY in the render (benchmark-count prose, the
  "at the gate" wording, IMPLAUSIBLE tags, duplicated rule prefixes), so to
  verify a headline/renderer claim you must grep the served HTML, not just the
  JSON: `curl -s http://localhost:8099/strategies.html -o page.html && grep -oc
  "<string>" page.html`. Counts on the JSON and the page can disagree; check
  whichever surface the claim lives on. Serve worker is a VS Code/Cursor
  port-forwarder, not the hub itself — trust the HTTP response, not the
  listener PID.
- **The live hub serves rotating snapshots — snapshot once, then analyze that one
  snapshot.** Row counts, status buckets, and even top-3 evidence changed between
  two pulls minutes apart (measured: 209 rows @07:45Z vs 156 @07:43Z; 68 vs 131
  broken-link rows across regens). If analysis interleaves two snapshots every
  number you report becomes a moving target. Pin the `generated_at` of the one
  snapshot you analyze, save it to disk, and run every check against that same
  file; when the hub regenerates mid-task, re-fetch once and re-verify the few
  claims that matter rather than re-deriving everything.
