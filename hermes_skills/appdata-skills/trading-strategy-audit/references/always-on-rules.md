# Always-on rules for a strategy audit

They apply to every audit, including the small ones. The measured calibration figures behind each rule live in
`control-battery.md`; this file is the checklist a session should carry from the first minute.

## 1. Report the funnel, never a single number

Quote survivors after each control (advertised -> dedupe -> non-overlap -> multiple testing -> OOS -> universe ->
benchmark). A t-statistic on its own is not a finding.

A second implementation agreeing on identical inputs proves the arithmetic, not the specification: both read the same
rule text and the same price files, so a wrong rule or a bad series is reproduced faithfully by both. Say that when you
report the agreement, and treat "two implementations agree" as a coding-error check, never as validation of the idea.

The inverse case is information too. When the two disagree, classify before fixing anything: either one implemented a
different rule than the registration states (re-read the rule text out of the registration — not from memory of your own
tool), or the cost convention differs (a 12 bps round trip charged as 12 bps per leg is 24). Bracket the cost: if the gap
lines up with double the floor, the other reading was stricter and the candidate survived a harsher assumption, which is
a finding about the candidate rather than an error in either implementation.

## 2. One train/test split is a sample of one

Before publishing "nothing beats the benchmark", re-run the same rule over non-overlapping multi-year blocks (5-year
windows work well) and report CAGR/Sharpe per window. If the verdict flips with the split, the verdict was about the
split.

When that happens, correct the earlier claim **inside the artifact and the page**, not only in the next message. A
conclusion that reverses when the split moves is a statement about the split — say so where the wrong number was
published.

## 3. Score defensive rules on drawdown before killing them

A rule that holds cash or rotates into defensives usually loses the CAGR race and can still be worth running. Report:

- max drawdown of the rule's own curve vs the benchmark's;
- longest time underwater, in months;
- named crisis windows (credit crash, pandemic half-year, rate shock) with both returns.

Make the falsifier a risk condition ("worse drawdown than the benchmark in any >=10% benchmark drawdown window"), not
"underperforms", because it is measurable from the curve alone.

## 4. Declare the price basis in-band

Write down basis (raw/unadjusted vs adjusted/total-return), data vintage, and the cost convention in a file next to
the ledger. Without it two competent agents produce two different reconciliations and neither can be adjudicated —
that failure is itself a finding worth reporting.

Cost is not the only convention that moves the number: model the execution the registration actually states (signal at
the period close, enter at the next session's open) instead of the convenient one. On identical data the convention
moved a rule from 11.2% to 10.3% CAGR and flipped its edge over the benchmark, and moved a full-history drawdown from
-52.1% to -48.0%. Publish the convention in the delivery line, charge the declared round-trip cost rather than zero
(turnover x bps, recomputed monthly), and show gross and net side by side so the reader can see what the costs take.

## 5. Prove a gate or monitor in both directions

Synthetic offender FAILS, honest document PASSES. Every gate that looked finished and was actually broken was
caught by the negative fixture, not the positive one. Write the negative fixture first.

Near-miss shapes that must not fire: attributed third-party data, UI labels/filter names, fee context, and documents
that explicitly disclaim an edge.

## 6. A registered rule must be checksummed

Code hashes plus a canonicalised rule-parameter hash, verified at startup, exiting non-zero on drift. An
unverifiable registration is a comment. Prove the guard both ways and decide the exit-code contract per job
(withdrawn => non-zero so the scheduler alerts; discovery-only watcher => exit 0).

Layer it, because each layer covers a different edit: code checksums, then rule hash + lock file, then an anchor
kept outside the repo (catches "rule edited *and* lock updated to match"), then a threshold assertion that parses
the numbers out of the registered text and compares them to the constants in code (all the hashing layers only
cover JSON, so a changed constant sails through them). Write the exit contract on the tool and on any page:
`0 OK | 1 falsifier | 3 rule-vs-lock | 4 anchor | 5 thresholds`. Recipe and the failure modes that bite —
defined-but-never-called checks, try/except that prints and exits 0, absence read as success, mutating tests
killed mid-run — are in `registered-claim-guards.md`.

## 7. Compare signed numbers with a fixture on both sides of zero

"Worse than" over two negatives is `<`, not `>`. Thresholds over returns, drawdowns or spreads need a fixture above
and below zero or they ship inverted.

## 8. Start the forward record before you need it

A backtest with perfect paperwork is still a backtest, and the guards only subtract evidence. The one artifact that
can add it is months observed after the registration exists, so open an append-only log early: one line per period,
keyed on the period, carrying holdings, falsifier status, the net figures and the input hashes.

- Never rewrite a recorded period. If today's tool disagrees with a stored line, report the disagreement and leave
the line standing - a log that can be improved after the fact is not a record.
- State plainly that a seeded line covering an already-elapsed period is not out-of-sample; the clock starts with the
  first period that closes after the log exists.
- Treat a stale log as a failure, not as a quiet month: a gap beyond one period must exit non-zero, because three
  missing lines look exactly like three uneventful months.
- Surface the period count wherever a human reads the claim.

Schema, idempotency rules and wiring: `forward-record.md`. Trade-level registration for a single surviving candidate —
required n, pre-filed thresholds, the `how_it_can_be_cleared` block each falsifier needs, a two-way gate check, and the
recorder that must exist before the clock can start — is the second half of that file.

## 9. Pin the inputs, or the number is not evidence

A registered rule reads a data panel. If that panel lives outside the repo or is written by anything else while
you work, the delivered number has no provenance. Copy the exact files the rule reads into the repo with a
manifest of sha256/bytes/source-mtime and the expected outputs; deliver the headline from that pinned vintage and
print the live panel's verdict next to it (`live panel: REPRODUCED | DRIFT (n files)`) rather than mixing the two.
Hash both sides of the comparison, and probe sensitivity with a single-bar change — scaling a whole price series
leaves returns unchanged and makes a working harness look broken.

## 10. Audit the data window before quoting any risk statistic

Record the first and last date of every price file the rule reads, and the backtest start date derived from them. A
window that begins where the data happens to begin has not been tested against anything before it — and risk
statistics are exactly what that omission flatters. A defensive rotation validated from 2005 has never seen the
2000-2002 bear market.

- Print first/last date per file before making any drawdown claim, and check the dates against the era you think you
  are testing. A panel where all 17 series start on the same date is an export window, not history.
- Re-run the identical rule on the longest history you can fetch. If the drawdown moves by tens of points, the
  published number was a property of the window rather than of the rule.
- Check the full-history figure against the registration's own veto. Breaching it means WITHDRAWN — the delivery
  path, the human page and the memo must all say so, and the scheduled job should exit non-zero.
- Run a point-in-time re-run before calling anything a survivor. Bootstrap-robust is an in-sample property; the
  control that removes strategies is re-running the same engine with only the universe that existed at each decision
  date. Measured: three of six bootstrap survivors went from t 4.96/4.07 to -0.71 and 1.12 on a point-in-time panel and
  were withdrawn, leaving the forward candidate set empty. Record the per-universe numbers in the registration and
  restate the survivor count to zero rather than keeping the earlier set alive in a summary.
- State the residual bias rather than burying it: a universe chosen today from names that survived is a survivorship
  choice, and naming the window's start on the page is not the same as having tested before it.
- When a longer vintage makes a live-panel comparison permanently red, suppress it with a stated reason
  (`live panel: not compared (pinned vintage is full_history…)`) instead of leaving a check that is red by design: an
  always-red check trains its reader to skip it, which is worse than no check.
- Two data paths in the same repo can disagree about how much history exists (a panel export starting 2005 next to a
  ledger trading from 1981). The claim inherits whichever path it happens to read; name the path, not just the window.
- After one claim fails the window test, audit the whole book before generalising either way: first/last date and span
  per strategy, how many span under 3-5 years, and whether the surviving set sits in short windows. Finding the defect is
  confined to one tool is as useful as finding it everywhere — it decides which other numbers may still be quoted.

## 11. A bootstrap must be compared to the null, and its draws must resolve the threshold

- p is the fraction of resamples on the wrong side of ZERO, not the fraction at least as extreme as the observed
  statistic. The second definition returns roughly 0.5 for every strategy and looks like a real answer.
- With B draws the smallest achievable p is 1/B. Before calling anything significant at a Bonferroni alpha, check that
  1/B < alpha (2,000 draws cannot certify 2e-4) and report the resolution beside the p-value.
- Block resample contiguous trades, block = ceil(sqrt(n)), so autocorrelation survives; a plain iid resample overstates
  significance for overlapping trades.
- A correction that RAISES t is suspect. Discarding overlapping trades normally lowers it, so when non-overlap
  resampling lifts a strategy from below to above the threshold, the retained subset is unrepresentative rather than
  the strategy strong: flag it method-dependent and let the bootstrap adjudicate.
- Report survivors at both levels - plain per-trade t and corrected - so the reader sees how much work the correction is
  doing (measured: 39 pass plain vs 9 corrected on one book, and only 6 survive the bootstrap at corrected alpha).

## 12. Every published figure is generated, never restated

- A number that appears in a page, memo or note must be read at render time from the artifact that owns it. Prose goes
  stale silently: a page kept saying "covers 2005-2026" and quoting a superseded drawdown while its own status line
  carried the current one, and nothing failed.
- Make the renderer refuse to print rather than print stale: if the source JSON is missing or unreadable, emit
  "figures unavailable" with a pointer and NO numbers.
- Print the convention beside every figure (close-to-close vs next-session-open, gross vs net, costs and turnover). Two
  honest conventions beat one silent choice.
- When a number moves, regenerate everything downstream in the same run, stamp the page with the generating timestamp,
  and have the renderer's warning block be generated too - a hand-written caveat is just another restatement waiting to
  be wrong.
- **Never patch a generated file by hand.** A field added to a generated JSON is destroyed the next time the generator
  runs — measured inside a single session. Add the field to the generator, regenerate, and re-run every consumer; the
  generator owns the schema, so the fix belongs in it and the test that needed the field is what proves the fix landed.

## 13. The thing that runs is not the thing you verified

A scheduled job, a deployed script and a report body are all copies, and copies drift from their sources without
anything failing.

- **Hash the deployed copy against the repo source** for every scheduled script (on Windows these live under
  `%LOCALAPPDATA%\hermes\scripts`). A stale copy keeps running old code while every guard, anchor and test still passes
  on the repo file. Measured: a monthly job executed a 4.6 KB copy of a 10.4 KB wrapper and would have printed
  superseded numbers indefinitely.
- **Classify a copy before calling it stale.** Equal source; delegation shim (a small file that subprocess-runs the repo
  script — not stale); line-ending-only difference (compare after normalising CRLF); genuine divergence. Reporting a shim
  as stale is a false positive that teaches the reader to ignore the audit.
- **A watchdog must run on a different schedule and code path from what it watches.** A staleness check placed inside
  the run it monitors cannot fire when that run never happens; it also cannot see a log that the same run just refreshed,
  so check before writing. Force one execution and read the recorded result, and exercise the failure path with a fixture
  instead of stopping a live service that other work depends on.
- **Treat a card, ticket or report body as a claim, not evidence.** Extract every path, byte size and hash it cites and
  check them before trusting the work. Note the structural limit: a verifier run afterwards sees current state, so a file
  written by someone else after the claim makes the check pass — it cannot detect original absence.

## 14. One source of truth, generated, with the prose made checkable

Four artifacts restating the same status is the failure, not the fix. Assemble one machine-readable verdict from its
sources, stamp each source's hash into it, and have every page, memo and summary read it.

- A hand-assembled verdict file drifted inside 35 minutes because a prereg revision landed after it was written. That
  timescale is the argument for generation, not for more careful editing.
- Where prose must exist, give it a precedence rule ("if this disagrees with the file, the file is right") **and a test
  that parses the prose and fails when its counts disagree** — a precedence rule with no check is decoration.
- Correct the one document a human reads rather than adding another summary. Every restatement is another thing that can
  be wrong independently.


## 15. Coverage and availability claims need normalisation before they are believed

A claim of the form "the data is missing" or "nothing covers this" is a measurement, and it fails the same way every
time: the identifiers were not normalised and only one root was searched.

- **Normalise symbols before concluding absence.** A panel that stores `AAPL_1d.csv`, `EURUSDX_1d.csv`, `GCF_1d.csv`
  and pair names like `GLD+IEF` will report zero coverage for a strategy that asks for `AAPL`, `EURUSD=X`, `GC=F` and
  the GLD/IEF pair. Strip the suffix/venue decoration (`_1d`, `=X`, `=F`, `-USD`) and split composite names before any
  set comparison. A raw-name mismatch reported as "missing data" is the same class of error as a guard that cannot
  fail: it produces a confident, wrong blocker.
- **Machine-readable artifacts must carry canonical identifiers even when the prose abbreviates them.** A verdict that
  says "MOM12, DONCH55 and EQ-09" while the ledger uses `HEN-TAC-EQ-MOM12` and `HEN-TAC-EQ-DONCH55` answers "does this
  id appear?" with no. Emit the full ids in a list field and keep the shorthand for prose, so a downstream check finds
  what a human reads.
- **Search every candidate root, and classify the negative.** A cited path can live in another repo on the same
  machine, in a kanban attachment, or in an agent workspace, and only after all of those are checked does "missing"
  mean anything. Report three outcomes — `missing everywhere`, `found in <other root>`, `changed since the claim`
  (byte size or hash moved) — because only the first is a broken claim, the second is a citation problem, and the third
  is drift.
- **Re-verify a blocker's premise, not just its conclusion.** A recorded blocker is a claim with a timestamp, and
  premises decay: one that read "the repository contains no price panel, so the forward clock cannot start" was eight
  hours stale by the time anything acted on it, and the panel had been in the repo for most of that time. Before letting
  a blocker gate work, re-run its own check against the current tree. State the difference explicitly — "not blocked by
  missing data, blocked by not having been started" — because only one of those needs a decision from anyone.
- **A stale blocker is a finding, not an inconvenience.** Mark the old artifact `superseded_by` / `superseded_reason`
  with the measured coverage numbers instead of deleting it, and write the coverage table (per strategy: symbols
  needed, symbols present, which are absent) into the new artifact so the next reader can re-derive it.

## 16. A live closed book is audited like a backtest — quote n, mean and corrected |t|

Per-source means, win rates and summed PnL are description, not findings. Run the same battery on the resolved rows
the dashboard publishes, before making any claim about whether the book works:

- **Table per source:** n, mean return per trade, `t = mean/(sd/√n)`, and the same statistic at half the effective
  sample (`t/√2`) as the overlap sensitivity. Picks that share a symbol and an hour are not independent observations,
  so effective n is below the row count and usually unknowable from the payload — say that in the table rather than
  quietly assuming independence.
- **Take the threshold from the number of sources tested, not from 1.96.** Five sources at alpha 0.05 is |t| > 2.58;
  nineteen is wider. State the correction next to every verdict, and report the halved-N column, so a reader can see
  how much of the significance is the sample size being flattered.
- **Read the sign of the aggregate, not just its existence.** "No proven edge" and "a measured negative edge" are
  different sentences, and only the aggregate t tells you which one you have. When the book's t is beyond the
  corrected threshold, stop saying unproven and say the direction. Measured on one live audit surface: 3,500 resolved
  picks, mean −0.33 pp per pick, t −4.36 (−3.08 at half the effective sample), two sources significant on their own.
- **A win rate above 50 % is not evidence.** Quote t beside it. Measured: 51.5 % WR at n=103 gave t +0.75 — a coin
  flip that landed well, and it was the one source in the book a win-rate-only reading would have called good. A
  summary table ranked by WR will promote noise; rank by t and keep n visible.
- **A cost field that exists in the schema may be empty on every row.** Count populated values before writing
  "gross" or "net". Measured: `after_cost_net_per_trade` present across 3,500 rows with **0** populated, so every
  published figure was gross of fees, spread and slippage. Absent cost data is not zero cost — it is an unpriced
  book, and costs can only deepen a negative sign.

## 17. Join the pool to the book by source before calling a dashboard a track record

§16 tests the resolved rows. It does not test whether the rows you are *shown* belong to the same population. Join them
before describing the surface as a track record:

- **Count the source sets on both sides.** `set(active_rows.source)` vs `set(closed_rows.source)`: measure the overlap
  and the row share on each side. Measured on one live surface: **85 active sources, 19 with any resolved row, overlap
  18** — so only **910 of 4,960 active rows (18.3 %)** came from a source that had ever resolved a pick, and **4,050
  rows (81.7 %) came from 67 sources with zero closed rows**, including the single largest source at half the pool.
- **Check the inversion, not just the overlap.** The emitters that decide P&L are often absent from the display, and
  the emitters that fill the display often never resolve. Measured: two sources produced **2,979 of 3,500 closed picks
  (85 %)** while contributing **77 active rows (1.6 % of the pool)**. A summary built from the display and a summary
  built from the book are then describing different systems, and neither is wrong about its own population.
- **Audit each *displayed* row against its emitter's record.** For every visible pick, quote the emitting source's
  closed n and t. Measured on nine displayed picks: six from sources with zero closed rows (ungradable, which is
  *unknown* rather than bad), one from the one source with a significantly negative expectancy, two on n=2 and n=5, and
  **none from a source whose positive expectancy survived correction**. That sentence is the honest description of a
  dashboard, and it is four arithmetic steps away from the data.
- **Join on the producer's label, not the display's.** An emitted label can be rewritten downstream: one emitter wrote
  `source_system = "inverse_loser_mutation"` while the ingest layer relabelled the rows to the plural, so every payload
  row carried a name that existed only in two consumer files. Anyone — or any check — joining back to the producer by
  name then finds nothing, and a consumer keyed on the producer's spelling (a kill/promote loop) matches nothing in the
  payload. Verify with one grep before building a per-source table:

  ```bash
  grep -rn "'<label>'\|\"<label>\"" <emitter dir> <ingest dir>   # which file actually writes this string?
  ```

  If the literal appears only in consumers, the label is a display invention and the join is not sound. Emit provenance
  where the data is created; treat a renamed label as a data-contract defect, not a cosmetic difference.
- **State the resulting limit in the deliverable.** "Value establishment for 18.3 % of displayed rows; the remaining
  81.7 % have no pf/sharpe/n/wr and none can be computed from this payload" is more useful than any per-source mean,
  and it points at the actual remedy: making the display's emitters resolve, rather than pruning the display.

A pool several times wider than the resolved book (4.5× above) is the structural reason "what is shown" and "what the
book says" never reconcile. Report the ratio; do not average across it.

## 18. Convert a win rate into a break-even win rate before judging it

A win rate means nothing without the payoff ratio. Compute the break-even rate from the book's own recorded outcomes —
`avgLoss / (avgWin + avgLoss)` on absolute magnitudes, not on nominal TP/SL — and quote it beside the observed rate:

- **42.4 % observed against 40.5 % break-even** is a real gross edge; **41.3 % against 46.0 %** is a shortfall. The same
  headline win rate reads as good or bad depending on which of those it is, and only one of them survives the next line.
- **Then subtract the round-trip cost and compare again.** Two sources cleared their break-even rate and both went
  negative at a 0.24 % round trip (+0.127 % → −0.113 %, +0.198 % → −0.042 %), while the largest by row count was negative
  before cost. "Has an edge" and "has an edge after fees" are different findings and only the second is tradeable — say
  which one you measured.
- **Rank by net, and report concentration instead of counting winners.** Of twelve sources three were net-positive, at
  n = 13, 13 and 4, while the three carrying 88 % of decided rows were all negative. The useful sentence is about where
  the volume sits, not how many producers passed.
- **Reconstruct the net PF when you have a published gross PF but no trade list.** Given gross `PF`, mean
  `avg_pnl_pct` per trade and win rate `W`, the per-trade gross loss `x = avg / (PF - 1)` (so gains `= PF * x`), and
  then `PF_net = (PF*x - W*c) / (x + (1-W)*c)` for a round-trip cost `c` in the same units. This is the cheapest way to
  turn a class-level baseline table into something honest: applied to a live per-class ledger, CRYPTO 1.028 gross went
  to 0.883 net and COMMODITY 1.066 to 0.988, while EQUITY 1.146 -> 1.052 and FUTURES 1.333 -> 1.250 survived — i.e.
  only 2 of 8 classes stayed above 1 PF once cost was charged. State the formula and `c` per class beside the table, and
  never quote a gross PF as the baseline without the net figure next to it.
- **Prefer a cost rule the repo already states, rebuilt from current data.** If a class-level cost gate exists (class
  mean must clear some multiple of the round-trip cost), rebuild it from the payload and quote its verdict beside yours;
  agreement between an independent table and the repo's own threshold is stronger than either alone, and a disagreement
  localises the defect. Measured on one payload: all six classes failed a 3× cost rule.
- **Check whether that gate is actually enforced.** The same input can be freshness-bounded and unmaintained, in which
  case the gate fails open and its silence is itself a finding — a disabled gate and a passing gate produce the same
  green page.

## 19. A significance test that cannot report a loss is not a test

Read the significance function before quoting any p-value a dashboard publishes. Two idioms together make "worse than
chance" unreachable:

```php
if ($z < 0) $p_value = 1 - $p_value;    // mirror the tail
$is_sig = ($z > 0 && $p_value < 0.05);  // then require the positive direction
```

Measured on a live predictor: 7 wins in 153 resolved signals, `z = -11.24`, and the payload reported
`is_significant: false, p_value: 0.9995, confidence: not_significant`. The strongest evidence in the book was published as
"no evidence" — which reads as "leave it running".

- **Require a two-sided p** (`2 × one-sided`, capped at 1), an explicit `direction` field (`above` / `below` /
  `at_or_near_chance`), and a first-class "significantly below chance" verdict. A negative-t result is the most valuable
  output an audit produces, so a schema that cannot express it will quietly report every bad strategy as unproven.
- **Test the function on both sides of zero** (§7), with a fixture where z is large and negative: it must come back
  significant in the negative direction. A guard that only ever fires one way is the same defect as a gate that cannot
  fail.
- **A coarse threshold ladder needs low-end rungs, and `|z|` must be rounded before comparing.** `0.45 - 0.5` is
  `-0.04999999999999999`, which drops a rung: 45/100 and 55/100 returned different p for the same `|z| = 1.0`. Add rungs
  near 1.00 / 0.674 / 0.25 and compare `round(abs(z), 6)`.
- **Confirm the resolver's direction matches the emitter's before calling a strategy anti-predictive.** A long-only
  resolver scoring a short signal records the win as a loss. Read both sides — the emitter's allowed directions and the
  resolver's target/stop construction — because a sign mismatch and a genuinely losing strategy produce the same
  headline number and only one of them is a code defect.

## 20b. Split a registered entry cell before installing a regime pause; a post-hoc clear is not a promotion

When a lead sits under the CI-LB bar and someone proposes a regime filter (vol HIGH/LOW, HMM, squeeze):

- **Measure the already-stamped features on the honest cohort first.** Use the same pre-entry stamp that defined the cell (F1 trend vs SMA, F2 momentum with/against, F4 sigma72 HIGH/LOW, F5 session) plus the same cost and cluster-bootstrap referee. Do not invent a second vol model until those buckets exist.
- **Do not guess which bucket to pause.** A mean-reversion long can be *better* in HIGH vol; pausing HIGH then throws away the stronger half. Report n, WR, net PF, net CI-LB, IS/OOS, concentration per bucket. Install a pause only when the paused slice is worse *and* the allow slice still fails or still needs a registered child id.
- **Empty failing-gates on a slice of a pre-registered cell is post-hoc, not a promotion.** Multiple cuts (F1, F2, F1×F2) on one lead inflate the chance a child clears the bar. Keep it SHADOW: new hypothesis id, independent recompute by another seat, never size on the discovering run.
- **Refuse generic "profitability prompt packs" (alt-data lags, invented pair hit-rates, HMM code with no ledger).** Map the ask onto a named condition that already has honest n/PF/CI-LB, or say the book cannot support the claim.
- **A blended cell can hide a signed child.** Trend-ALIGNED and momentum-WITH can be net-negative while CONTRARIAN/AGAINST on the same RSI×session cell clears the written gates. Quote both halves; do not keep quoting only the blend.

## 20. Consolidate surfaces into one registry before judging the estate

When several scoreboards exist (arena leaderboard, Strategy Hub, audit tribunal, pod library, PF registry), never rank
raw rows across them: each uses its own universe, trial count, cost model, annualisation and verdict vocabulary.

- **Normalise first.** One row per strategy with the same schema: `strategy_uid`, `source_system`, `source_surface`,
  `asset_class`, `family`, `direction`, `n_trades`, `n_trials`, `trial_family_id`, metrics (`sharpe`, `dsr`, `pbo`,
  `wr`, `pf`, `net_expectancy_pct`, `cagr`, `max_dd`), `data_snapshot_id`, `cost_model_id`, `verdict`,
  `evidence_status`, `artifact_flags[]`, `reproducibility`. Leave a missing value null; never impute across surfaces.
  `evidence_status` is `verified | reported | peer_measured | missing`, and no HTML page owns a definition.
- **Gauge coverage, not row counts.** Report how many rows have `n_trials`, `pbo`, a pinned snapshot and a cost model,
  how many carry an artifact flag, and how many identities overlap across surfaces. If trial accounting, PBO or
  snapshot pinning are mostly absent, adding more strategies only enlarges an un-auditable list.
- **A candidate label without trials is not evidence.** Treat a row as an artifact when several co-occur: single
  source, one source > 90 %, PF undefined, zero-width net CI, Sharpe in the thousands, n below the declared required n.
  Win rate alone is not an edge test (§18).
- **Test in order:** backtest for point estimates (frozen rule, next-open fills, real costs, point-in-time universe);
  Monte Carlo for uncertainty and selection adjustment (block bootstrap, null-max/DSR, PBO/CSCV, permutation) only on
  rows that store a return series; forward paper for confirmation. MC is not a substitute for a reconciled backtest,
  and no row gets an MC verdict before its fills reconcile and its trial family is logged.
- **Peer corrections are data, not authority.** Carry measured corrections as `[V-peer]` unless you re-ran them
  yourself (`[V]`), withdraw the superseded numbers explicitly, and do not circulate the old figures again. Accept
  structural agreement separately from numerical agreement.
- **Represent the registry in the dashboard that already exists** (the paper-trading arena page) rather than inventing
  a second dashboard; the registry is the data layer, the existing page is the view.
