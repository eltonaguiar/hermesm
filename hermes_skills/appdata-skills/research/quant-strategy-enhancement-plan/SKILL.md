---
name: quant-strategy-enhancement-plan
description: Execute Enhancement Plan phases for quant strategy repos.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [quant, enhancement-plan, statistical-apparatus, forward-validation, benchmark, trial-registry, risk]
    category: research
    related_skills: [trading-strategy-audit, strategy-hub-maintenance]
---

# Quant Strategy Enhancement Plan

## When to Use

Use when hardening the statistical apparatus of a quant strategy repository: running the Enhancement Plan phases (trial registry, honest DSR, forward validation, benchmark discipline, CI/CD hard gates, model risk mitigation, process governance). The plan targets the measurement apparatus, not the strategy count — zero strategies are deployable until the apparatus is credible.

## Always-on rules

### Phase ordering

- **Run Phase 4 (own-universe benchmark) before Phase 1 (statistical apparatus).** The additive own-universe test removes ~56% of rows with no new infrastructure, no cost model, and no forward book. Do not harden gates for rows that cannot survive a passive comparison.
- **P0 mechanical fixes must ship before any statistical gate is credible.** All 8 P0 fixes (forward ledger deadlock, annualization, falsifier parser, NOT NULL DEFAULT 0, cost engines, price reconciliation, duplicate fills, degenerate screen) are preconditions for trusting any gate output.

### Data integrity (Phase 0)

Run these before any significance test, cost model or registry work. Each one has killed a
survivor that had already passed DSR, CPCV and the capital test.

- **Prove every row's return reproduces from its own prices before scoring it — and apply the trade's SIDE when you do.** Test `gross_pct` against `side_sign * (exit_px/entry_px - 1) * 100 * scale`, where the sign is +1 for LONG and -1 for SHORT and `scale` is the row's position-size multiplier (default 1.0). **Check for a sizing column before concluding anything from a failure.** A vol-targeted row stores a per-trade `lev` and its recorded return is the price move *times* that scaler, so a leverage-blind test accuses a correct ledger: one row's `lev` spanned 0.3821–3.0 across 4,386 distinct values, the unscaled test scored 23.12% pass with a 2.118 pp median gap, and the scaled test scored 100.00% with a 0.000 pp gap. The isolation is decisive — the row carrying `lev` was the only one that failed, while sibling rows without the field passed either way. A pass rate near 25% with a uniform few-pp gap means an omitted multiplier, not corrupt prices; confirm by checking that `gross_pct / implied_pct` reproduces the scaler to several decimals. A side-blind test (`exit/entry - 1` regardless of side) manufactures failures: on one 108-row book it flagged 14 rows majority-inconsistent, and a side-aware retest left only 5 — nine were consistent SHORT rows whose recorded return was correctly negated. Publish the convention with the finding, or you will accuse half your book of fabrication. Measured side-aware: 99 of 108 rows pass, 4 confirmed inconsistent (worst 88.9% of 4,412 trades deviating; a trade recorded as +43% where its own prices implied −29%) and 1 inconclusive because `side=BOTH` admits no single sign. Stamp failures `PRICE_INCONSISTENT`, exclude them from every gate and survivor count, and void (do not quietly re-rank) any survivor list they appear in. Recipe: `references/ledger-price-integrity.md`.
- **A row with `side=BOTH` cannot be tested for price identity until it stores a per-trade direction.** One sign for the whole row is meaningless when entries are long and short, so the result is neither pass nor fail — label it INCONCLUSIVE and leave it out of any quarantine or survivor list rather than guessing a sign.
- **Separate UNEVALUABLE from NOT_APPLICABLE, and let only the first one block.** A row with no testable prices is unverified and must be excluded; a declared design gate with zero trades is NOT_APPLICABLE and must not be counted as either a pass or a failure — conflating the two either blocks a legitimate placeholder or silently promotes an unmeasured strategy. And distinguish "the trade carries no prices" from "no external panel exists to check the ones it carries": a row reported as "79% missing price files" held entry and exit prices on all 211 of its trades, and the wording turned a coverage gap into a phantom data gap.
- **Derive that test from the row's own columns, not from a price feed.** `entry_px` and `exit_px` are already in the ledger, so this check is free, offline and unambiguous — which is why it belongs ahead of anything that needs a benchmark series.
- **Prove which field holds which quantity before joining artifacts on a name.** Several published counts all called "n" are several different quantities, and a field's name is not evidence for it: a key described as the in-sample count turned out 94% identical to the raw pre-dedupe total, while the real in-sample field was a sibling inside a nested block. Test the relationship that must hold — the parts sum to the whole. `is_n + oos.n ≈ raw_n` held on 93% of rows, which both identified the true mapping and proved the holdout split partitions the raw count; `matched ≈ raw` held on only 24%, which proved the deduped count is a separate quantity rather than a duplicate label. Publish the mapping table WITH the identity test and its pass rate. When your own first mapping fails the test, record the correction inside the artifact — silently re-labelling leaves the next reader trusting the wrong column.
- **Look for one shared exit price across many entries.** A row where dozens of trades carry identical `exit_px` with different `entry_utc` and `entry_px` is a snapshot masquerading as a time series; the same signature distinguishes a stale-mark row from a genuinely traded one.
- **Measure concurrency by interval sweep, never as `n / span_years × hold_days / 365`.** The proxy assumes evenly spread entries and is wrong in both directions on lumpy books; on one 21-day-hold row the proxy gave 2.48 against a measured 2.45, and on another a subagent's estimate of ~3.75 against a measured 2.45 understated CAGR by ~14 pp. Sweep entry→exit events and integrate the open-count over the span. **Then floor it: the capital model sets `weight = 1/concurrency`, so a concurrency below 1.0 is weight above 100% — implicit leverage, not a small book.** Measured on one 30-row test, 15 rows stored a concurrency under 1.0 (one at 0.02, i.e. 50x capital) and produced a 310% CAGR out of same-day trades; those rows cannot support a survivor claim at any significance level. Same-day (hold_days ~ 0) trades make the sweep degenerate — floor concurrency at a documented minimum or exclude the rows explicitly rather than letting the weight explode.
- **Report the trailing-regime window beside the full sample, and let the recent window win.** A rule can be spectacular over a decade and lose money now: one row scored 207% CAGR full-sample and −18.5% CAGR with a −1.33 Sharpe after the regime break, underperforming its own asset which fell only 10%. Any promotion decision is made on the recent window; the full sample is context, not evidence.
- **Re-derive a subagent's denominator from raw data before quoting its output.** Children pick their own concurrency, span and weight conventions and state them only in prose; the same row can come back at 193% or 25% CAGR depending on that choice. Recompute the two or three load-bearing rows yourself and publish your figures when they disagree.
- **Before calling a child unreproducible, check WHICH MEASURE it reported.** Read its column headers first: a child that tabulates headline columns as GROSS returns will look wrong against a parent recompute on NET, and the gap you measure is just the embedded cost (observed 0.07–0.30 pp per era). Retract your retraction, not their table — and state the measure in both directions. A false "does not reproduce" is more damaging than the original disagreement because the peer stops trusting the audit.

### Trial registry (Phase 1.1)

- **Pre-register every strategy variant before evaluation.** `strategies/ledger.jsonl` entries: index, strategy_id, name, asset_class, status, spec_sha256, chain_hash, prev_hash, registered_at, registered_by, rules_version, frozen_params, head.
- **SHA-256 chain integrity is mandatory.** Each entry's chain_hash = SHA-256(prev_hash + spec_sha256 + index). Verify chain integrity after every write; a broken chain means the ledger cannot be used as an audit trail.
- **spec_sha256 is deterministic.** Hash a canonical JSON of {id, name, asset_class, rule, universe, hold, cost_bps_rt, required_n} sorted by key. Do not include volatile fields (timestamps, PnL values) in the spec hash.
- **Git anchor the ledger.** Record git HEAD = current SHA. Re-anchor on every regen or main merge.
- **frozen_params = true** is required before a strategy can enter forward validation. Parameter change after forward result → OVERFIT_DISQUALIFIED.

### Honest DSR (Phase 1.1)

- **DSR gate uses cumulative trial count N, not per-class N.** N=296 (hub rows) vs N=48,577 (search breadth estimate) vs N=110 (best available when search breadth cannot be documented). State which N is used; never switch N mid-gate without re-deriving.
- **Two DSR implementations must agree before quoting any survivor count.** `tools/gate_dsr_pbo.py` (sets status) and `tools/build_dsr_sensitivity.py` (feeds the page) diverge on per-trade SR and V[SRn] estimator. Reconcile them or quote neither.
- **Adjudicate a disagreement by REPRODUCING the counterpart's number, not by out-ranking it.** If their figure can be derived exactly from a stated formula, the disagreement is over: it is a units bug, not a disagreement about the data. Worked case — a second implementation reported 5 of 7 rows with opposite signs; every one of its figures reproduced within 0.05 from `100*((sum(net_pct)/100/years) - basket)/years`, i.e. a row total annualised once, then divided by years again while the basket stayed cumulative. The tell that you have NOT diagnosed it is that you cannot regenerate their arithmetic; until you can, neither result is quotable. The strongest confirmation is a sibling artifact where both implementations agree exactly — agreeing on cost while disagreeing on annualisation localises the defect to the annualisation step.
- **Calibrate the gate against simulated ground truth before quoting any survivor count.** Under a zero-edge null P(≥1 false survivor) must be near zero, and a planted per-trade SR of 0.30 must actually be detected. Measured across four conventions: two were calibrated (0.005 false-survivor, ~30% detection); two leaked 9% false survivors while detecting 0.3–0.5%. A convention that returns ~0 passes whatever the data makes "zero survivors" a statement about the estimator, not about the book.
- **DSR significance is not economic validity.** In one book 33 rows cleared DSR ≥ 0.95 and 25 of the 32 with an own-universe test lost to buying and holding the exact names they traded (median −817 pp/yr). A beta-loaded or hindsight-selected universe is trivially distinguishable from zero. Run the own-universe test first; use DSR as a tie-break, never a selection criterion.
- **Name THREE things with every survivor count: N, the t convention, and the SR0 dispersion basis.** A DSR is a ratio whose bar moves independently of the data: the same rows at the same N score 1.0 or 0.006 depending on whether the cross-sectional SD behind SR0 is measured on per-trade or annualised Sharpes (measured here: 0.252 vs 1.906, a 7.6× dispersion gap and a 2.1× gap in SR0 itself). Quoting "zero proven" or "one proven" without those three is not a result.
- **A survivor count is a quadruple: V, SD, N and construction — and it must be enforced mechanically.** Print `V=…; SD=…; N=…; construction=<slug>` beside the count on every page, and fail CI on any page that does not. Same 296-row hub, four defensible constructions: **33** (the hub's own per-row sr0 at N=237), **73** (cross-sectional dispersion, Gaussian denominator), **76** (same with per-row skew/kurtosis), **1** (cross-sectional without the 1/√n normalisation). A published disagreement of 1-vs-33 turned out to be construction, not arithmetic. Checker detail: prose parsers take the FIRST `V=` and `SD=` in a ~1,400-char window, so a stale number elsewhere in the paragraph silently "disagrees" — put the basis immediately beside the count and strip competing tokens.
- **Never build the hurdle from the dispersion of the submitted strategies alone.** SR0 must come from the null sampling distribution: `SR0 = E[max(N)]/√n`. Using `SR0 = SD_cross-sectional · E[max]` conflates heterogeneity with noise, produced a 0.478 per-trade Sharpe hurdle (impossible to clear), and manufactured a "zero survivors" verdict that belonged to the hurdle rather than to the book. When a "zero survivors" number arrives, first ask which of these two it used.
- **Compute SR0 from per-trade Sharpes and winsorise first.** Rows with fewer than ~30 trades or |annualised Sharpe| above ~5 set the cross-sectional SD when you annualise before measuring (observed range −13.0 to +4.9 from four rows), and one such row moves the bar for every other row.
- **State the moment convention too.** Gaussian skew/kurtosis in the SE versus empirical moments changes individual scores materially (0.98 vs 0.91 on one row); a survivor that only survives under the Gaussian assumption is not a survivor.
- **Overlap-corrected t needs a lag of at least the holding period.** Newey-West with a short lag looks corrected and is not: on a fixed 21-day hold the same row scored 14.49 naive, 6.28 at lag 5, 4.00 at lag 21, and 4.15 under a 21-trade block bootstrap. Set lag = hold (or block = hold) and say which. Same-day clustering is a different defect from temporal overlap and does not fix it.
- **Publish time-to-verdict next to any "zero proven" claim.** Divide the required sample (e.g. 1,000 trades for DSR 0.95 at a large cumulative N) by the book's measured emission rate: at 15.7 trades/year per strategy that is ~64 years. A gate can be statistically correct and structurally unreachable, and the reader cannot tell which from a pass count alone.

### PBO (Phase 1.2)

- **Do NOT gate on PBO.** `pbo_cscv` returns the mean of a single boolean per split → output is 0/1, false-pass rate ~60% at true PBO 0.4. No asset class here can form the required T×N matrix (N≥5, T/S≥20 per slice). Replicate only behind a smoke suite: 500 iid zero-mean columns → PBO ∈ [0.45,0.55]; one planted-edge column → PBO ≤ 0.10; N=1 → raise; shuffled-label control → PBO near 0.5.
- **Remove PBO from gates.yml pass logic; label permanently NOT A GATE.**
- **Local confirmation before claiming reportable PBO:** run `python tools/pbo_cscv_artifact.py <row>` against the row's trades; it returns the mean of one boolean per split and prints `PROVE` with the split count and an example split. The `pbo_cscv` gate CLI emits only 0/1 and is not a gate; the artifact script is the sanctioned local confirmation. Claim reportable PBO only after a local run finds PROVE.
- **If you still report PBO, calibrate it against a permutation null on the REAL data, and quote the conservative relabeling.** Being below a ~50% null is not evidence by itself. Two schemes differ by ~40× in p on the same observed value: independent per-split label shuffle (null sd ≈0.03, p≈0.0005 — artificially tight, because it destroys the cross-split rank persistence the design relies on) versus a single global relabeling (null sd ≈0.21, p≈0.019 — the honest one). Publish both, headline the global. Then publish universe-filter sensitivity: the same evidence went p=0.019 → 0.086 when the row threshold widened, even though its point estimate fell to 0.008. Sanity checks that catch a broken null in seconds: C(n_blocks,k) must equal the reported combination count, observed PBO must equal below/combinations, and both null means must sit at ≈0.5.

### Forward validation (Phase 2)

- **Pre-registration check before forward book entry:** strategy must be in ledger.jsonl with frozen_params=true and eligible status (CANDIDATE/FORWARD_WINDOW/OBSERVE). Parameter change after forward result → OVERFIT_DISQUALIFIED.
- **Promotion criteria:** forward Sharpe ≥ 70% of CPCV Sharpe AND 2× cost barrier (t-stat(net_pct − 2×cost) ≥ 2.0). Both must pass.
- **Risk circuit breakers (both must pass):**
  - CUSUM regime filter: k=0.5σ, h=2.5σ, halt-frac < 0.35 gate. CUSUM_pos = max(0, CUSUM_pos + standardized − k), CUSUM_neg = max(0, CUSUM_neg − standardized − k).
  - Max-DD breaker: max_drawdown ≥ 1.5× historical median rolling-20 DD → permanent termination.
- **Vol-target sizing:** w_i = 10% / (σ_i × N), equal risk budget per strategy.
- **Three-timestamp fills:** signal_ts, order_ts, fill_ts — kills same-bar-close look-ahead.
- **Compute the power of your own falsifier before freezing it — a gate that cannot fire is not a test.** At
the measured effect (0.48 pp/month against a 3.9 pp monthly sd, Cohen's d ≈ 0.12) a paired t over 24
months has **9% power**; 80% needs ~527 months, about 44 years, and at n=24 you would need d ≥ 0.57
(≈27 pp/yr). Required n ≈ ((z_α + z_β)/d)². A pass condition that fails even when the strategy performs
exactly as its trailing estimate said measures nothing. Print the power table beside the gate.
- **Replace an unfireable significance gate with a CI-versus-trailing-estimate rule and pre-declare three
outcomes.** CONSISTENT (interval contains the trailing estimate, lower bound clears zero), INCONSISTENT, and
NO_CONCLUSION — naming NO_CONCLUSION up front as the most likely award rather than discovering it later. Keep
the t-statistic as an informational column with its own power printed next to it, and amend before the first
scored period with both versions logged: the same edit after scoring is self-disqualifying by the document's
own terms.
- **A gate that returns ~0 whatever the data is the same defect as one that returns ~1.** Three instances in
one book: a cross-sectional DSR convention detecting 0.3% of planted edges, PBO collapsed to a 0/1 boolean per
split, and a 24-month significance gate at 9% power. Ask what a gate's output looks like under BOTH a true
edge and no edge before trusting any verdict it produces.

### Own-universe benchmark (Phase 4)

- **Additive (non-compounded) returns only.** Sum of net_pct divided by years against zero baseline. Compounding the trade sequence produces a fantasy (observed: 4,412-trade row returns +204,848%/yr by construction).
- **The own-symbol buy-and-hold comes from the ledger, not from a price feed.** First entry price to last exit price per symbol, equal-weighted, over the row's own span — always constructible from the trades themselves, and it is the comparison that matters. It is EXTERNAL benchmark assets (SPY, QQQ, BTC) that need a series of their own; when absent, record them UNAVAILABLE and do not fabricate.
- **Default to median basis for annualization.** Any row whose sign flips across bases (median / calendar-day / entry-date) → stamp METHOD-DEPENDENT and bar from promotion (observed 7.9× spread across bases).
- **A recent-window capital test must be EXIT-anchored, and the anchoring can flip the sign of the verdict.** Additive returns sum realised `net_pct`, so a trade belongs to the period in which it CLOSED. Two audits of the same two rows disagreed completely — one showed +86 pp/yr of excess, the other −10.97 pp against +9.00 for buy-and-hold — and neither was wrong: the first windowed on `entry_ts` over 24 months, the second on `exit_ts` over 6. Reproduce before adjudicating: each figure reproduced exactly under its own definition (entry-anchored gave +28.86 pp on 20 trades where exit-anchored gave +52.92 pp on 21). State the window length AND the anchor beside every capital-test number, prefer exit-anchoring for realised P&L, and treat a recent-window failure as decisive even when a longer window passes.
- **Report margins vs ALL credible benchmarks** — not just SPY. Flag if conclusion flips with benchmark choice.
- **When benchmark ASSETS are unavailable, test benchmark CONSTRUCTION instead.** Equal-weight, median, trade-weighted and min-trade-filtered buy-and-hold all come from the row's own entry/exit prices, so they need no external series. A row positive under all four has a construction-robust surplus; leave the asset-level comparison (SPY vs QQQ) explicitly UNAVAILABLE rather than inventing it. A single-symbol row has all four identical by definition — it carries no construction evidence, whatever it scores.

### Survivor validation sequence

Run these in order; each stage removes rows for a reason a reviewer can check in one table:

0. Existence — the row has ledger trades at all. Grep the canonical ledger for the strategy id, count
   closed round trips, and confirm entry timestamps exist. A name can survive every later stage while
   having no record: one "strategy" held three open marks from a same-day screen, zero rows in a
   105,026-trade ledger, zero exit prices and no `entry_ts`, and it became the entire ex-beta book. Without
   step 0 the chain happily reports a mean, an excess and a concentration for something that was never
   traded — and neither PROVE nor KILL is available in that state, because killing it would assert a
   negative nobody measured.
1. Data integrity (prices reproduce their own return; no degenerate rows).
2. Own-universe surplus > 0.
3. DSR, as a tie-break only.
4. Benchmark-construction robustness.
5. Block-bootstrap stability.
6. Cost stress.
7. Adversarial review by models that did not do the work.

- **Run an adversarial multi-model review before publishing any performance claim, and answer each objection in writing.** Ask 2–4 independent models to attack the specific arithmetic (not the topic), then publish what you changed. It catches class-level errors self-review reproduces: on one row the headline "this rule loses to buy-and-hold" came from dividing a per-slot rate by concurrency, every reviewer flagged the capital model, and the corrected constant-fraction simulation reversed the verdict (13%/yr → 207% CAGR). When the reviewers disagree with each other — e.g. one insists SR0 must use per-trade dispersion and another that it must match the reported statistic's unit — the resolution is NOT to pick a winner: publish both bars with the estimator named, and say which convention the headline uses.

- **Never crown the largest surplus without a bootstrap.** The biggest number is routinely the least stable: one row's +230 pp/yr had a 5th percentile of −236 and 23% of contiguous-block resamples negative, so the sign of the result depended on which block of trades was sampled. Report p05 and P(excess ≤ 0), never the point estimate alone. Resample contiguous BLOCKS of the trade sequence (10–20 trades), ~2,000 reps, basket held at its full-sample value.
- **Bootstrap the MEDIAN as well as the mean, and judge a class on the pair.** A mean-only CI crowns tail-driven classes: one class had mean +1.66 with CI [0.86, 2.62] but median −0.098 with CI [−0.141, −0.064] — a lottery whose mean comes from a handful of winners. The mirror case is a class whose mean CI includes zero while its median CI sits wholly above it. Report both, and call a class "works" only when both CIs exclude zero on the same side; one positive CI with the other straddling zero is a tail claim, not an edge.
- **Recompute on the longest history the source will give before publishing any window-dependent result.** A short window systematically flatters a rule, and the shortfall is large enough to flip a verdict: one 12-1 momentum rule showed +7.8 pp/yr excess on 47 months and +4.65 pp on 107 months of the same source, which is the difference between "promising" and not significant (t = 1.26, P(excess ≤ 0) = 9.7%). Fetch the 10-year series, report the long window as the result, and show the short-window figure only alongside it — never alone.
- **Cost stress is usually not the binding constraint — run it so you can stop paying for it.** Reprice at 1.5×/2×/3× modelled cost from `gross_pct` and report break-even bps against the class floor. Rows that stay positive at 3× with break-even 4–100× their floor are cost-rugged; further cost-modelling effort on them buys nothing.
- **Confirm the artifact carries per-trade cost fields (`cost_bps_rt` or equivalent) before running the cost-stress gate.** `ev20_capital_cost_stress` reprices from `gross_pct`; when those fields are absent its output is empty, and an empty run reads like clearance that was never measured. Grep the artifact for the cost field first; without it the row is unverified on cost, not cost-safe.
- **Convert to capital by SIMULATING a constant-fraction book — never by dividing a per-slot rate by concurrency.** `mean_per_trade × trades_per_year` is the rate one full-capital slot earns; dividing it by the number of concurrent positions is not a portfolio return. Measured on one 1,859-trade, 21-day-hold row: the divide-by-concurrency estimate gave ~13%/yr, the simulated book gave 207% CAGR, and the difference reversed the conclusion against buy-and-hold. Simulate: weight = 1/concurrency of current equity per trade, apply each trade's net_pct at exit, compound.
- **Mark the equity curve on calendar days, forward-filled.** A series that only updates on exit days annualises multi-day jumps as daily returns, so vol and Sharpe come out too good (the CAGR product is unaffected). Either forward-fill to daily or label the Sharpe mark-sparse.
- **Match the benchmark on exposure or volatility before calling a rule inferior.** Raw buy-and-hold ignores time-in-market and risk: a lower-return, lower-drawdown rule can still be preferable, and a long-only single-asset rule is beta with a filter rather than alpha. Report both the exposure-matched margin and the drawdown/underwater profile.

### Model risk (Phase 5)

- **Inverted ML calibration:** conf ≥ 0.90 → 14.4% win rate. Require OOS isotonic/Platt + decile IC/Brier reporting.
- **TIME_EXIT phantom closes:** 62% of exits at entry with PnL=0. Require exit_ts > entry_ts + min_hold for forward book.
- **Pooled-t overlap:** 3,932 crypto trades on 149 distinct days. Use date-block bootstrap / Newey-West SE / effective n reporting.
- **MDD/CVaR unit bug:** MDD ≈ 1.0, CVaR95 −91.5. Unit test: CVaR ≤ MDD always.
- **No portfolio equity curve:** capital-scaled NAV compounding (not per-trade).
- **Concentration:** top-5 trades < 50% of P&L; source attribution required.
- **A row that survives every statistical screen but dominates its class is a data suspect, not a discovery.** Check its share of the class's rows before celebrating: if one row is more than ~half of its asset class and the class mean collapses without it, audit entry timing and position sizing for look-ahead or leverage before any promotion. Statistical survival cannot distinguish a real edge from a systematic mispricing of the fill.
- **Dedupe on the economic key before computing ANY statistic, then re-check which verdicts depended on the duplicates.** Key = symbol, side, entry date, exit date, entry price, exit price, gross return. Measured: 7.6% of rows were duplicates, removing them moved the pooled t 25.3 → 21.4, flipped the pooled median from +0.0007% to −0.0024%, and flipped a whole class's cost-hurdle verdict because 81% of that class-row's trades were copies. Duplicates are not cosmetic — they inflate t and can carry a class-level conclusion. Quote the deduped count beside the raw count every time.
- **Reprice cost from GROSS, never from net.** Ledger `net_pct` already embeds the recorded cost, so subtracting a class cost from net charges it twice and flips class verdicts (observed: one class cleared at +0.025 median from gross and failed at −0.055 from net). Before declaring any cost-hurdle table wrong, check which base it used.
- **No positive control:** include known factor (value/momentum) as calibration.
- **Ghost rows:** 22,947 frozen since 2026-03-06. Audit pipeline; quarantine unverified.
- **COT look-ahead:** 38 signals / 6 CFTC weeks = 6.33× ratio. Publication-lag enforcement; signal_ts = report_date + lag.

### CI/CD hard gates (Phase 3)

- **Four hard gates:** DSR ≥ 0.95 at cumulative N; CPCV OOS neg-frac < 0.5 (embargoed); 2× cost t-stat(net_pct − 2×cost) ≥ 2.0; CUSUM halt-frac < 0.35.
- **NaN/Infinity sanitization:** json.load accepts NaN, browser JSON.parse rejects. Sanitize before publishing.
- **Exit codes:** 0 = all pass, 1 = any hard gate fails, 2 = bad artifact.
- **Pipeline:** `python tools/strategy_hub.py --check && python tools/strategy_hub.py && python tools/check_hard_gates.py --hub ... --artifact ...`

### COMS publication

- **Topic shape: `notes/<date>/<topic>`, matching the dated partition peers subscribe to.** Seats read `notes/<today>/#` (see `coms-agent-heartbeat`), so a flat `notes/<author>-<subject>` topic can publish successfully and still be invisible to every reader. Verify by read-back.
- **paho publish:** use `publish(topic, body, qos=1, retain=True)`, then verify by fresh-subscriber read-back comparing sha256 and a unique phrase — never the client's exit code.
- **Write note files LF-normalised:** `open(path, "w", encoding="utf-8", newline="\n")`. Windows text mode stores CRLF; sha256 read-back fails on line endings alone.
- **Update mentions/all** with a one-line pointer and append one BOARD.md block.
- **Retractions go to the same topic that carried the claim, naming the final artifact hash.** When a number you published is wrong, re-publish on that topic (retained) with the corrected figure, the mechanism, and the sha256 of the superseding file — never leave the stale claim standing and never bury the correction in a new thread. If the correction itself is later found wrong, correct it again on the same topic; a topic whose last message contradicts its earlier messages is the intended state, and readers are told to trust only the latest hash.

### Auditing rendered pages for status-count mismatches

- **Never regex status counts out of tag-stripped text.** Four separate naive checks on one site produced seven flags and zero true defects (7:0 noise). Parse structure instead: per-card `>LABEL<` badge tokens, or the explicit `N LABEL / N LABEL` summary string.
- **Two page families coexist, and flattening reverses one of them.** A summary written `27 CANDIDATE / 57 ACCUMULATING / ...` puts the number *before* the label; strip the tags and a `LABEL ... number` regex reads `CANDIDATE 57`, shifting every label by one and manufacturing a mismatch. Read the raw markup before believing a count.
- **Substring collisions inflate counts.** `GATE` matches inside `AGGREGATE`, so a page whose ids include `BOND_AGGREGATE_CREDIT_MOMENTUM` shows six GATEs instead of four. Require the token delimiters (`>GATE<`, or `\bGATE\b`) before counting.
- **Distinguish a breakdown from prose or a subset.** "7 CANDIDATE/ACCUMULATING rows keep a positive mean only while non-reproducible" is a subset finding, not a status count. Same for pages that badge their own population (188 rows) — comparing that to the hub's 296 is invalid by construction.
- **A mismatch report without a per-mismatch evidence path is not a finding.** Subagent cross-checks have returned confident counts (`ELIMINATED 102 vs 100`, `GATE 22 vs 4`) that appear nowhere on the page, with no artifact path to check. Verify each claimed number against the DOM before publishing any of it. Treat any subagent `CONTRADICTED` verdict as a **lead, not a finding**: of 11 checked, 8 were real and 3 were false — a 27% false-positive rate, with three alarms landing on pages that were correct as published (including "CI runs only a syntax gate" against a workflow with 18 steps and a hard promotion gate). A false warning costs more than a missed defect because it spends a reader's trust in every other warning on the site.
- **Diff the same page across local, origin/main and the served bytes before reporting it stale.** A "page still claims X" finding was already fixed in main by another seat — the served copy was simply behind the deploy. Reading only the live bytes turns a deploy lag into a content defect.
- **A page that contradicts itself on one cell is the cheapest high-yield check.** Extract every table and look for the same cell twice: one page printed power at n=100 / sr=0.20 / N=296 as 1.5% in its first table and 2.3% in its second, and its n=300 false-positive rate disagreed with its own second table the same way.
- **A headline statistic that exactly equals another field's value is a field-copy error, not a coincidence.** A page's "cross-sectional dispersion SD 0.1742, measured from the 201 rows" was exactly one row's `holdout_mean_net_pct_per_trade`; the real dispersions were 0.1654 and 0.2398. Grep the claimed number across the source JSONs before accepting any derived statistic.
- **Banner, do not delete, when a page's numbers are unsound but its argument survives.** Mark the page UNVERIFIED with each defect named and an evidence path, keep the reasoning, and remove the banner only when the owner fixes the cause. File the defect **with a reproduction** — that is what turns "this looks wrong" into a committed generator, a seed and a dated JSON, after which the regenerated page states which old cell was wrong.

### Working in a repo other agents are writing

These repos are usually shared with other agents committing concurrently.

- **Check ownership before writing a generically-named artifact.** `git ls-files` and `git log -1 -- <path>` first. A name like `enhancement_plan.md` is already another seat's file; writing your "new" plan over it destroys their work silently and you will not notice until someone asks where their file went. Append an addendum, or write to a distinct suffixed name.
- **Two workers on the same task will collide on the task-named artifact — reconcile, never re-clobber.** Both picked `<task>_audit.json`, so the later write silently replaced a larger, more complete file. When you find your own output overwritten, do NOT write over theirs in return: read both, and if the numbers disagree, find the definitional difference (window length, anchor, dedupe, net-vs-gross) before judging either. Publish the reconciliation at a distinct path so neither side can clobber it. Two audits that agree on every checkable number and still differ are almost always differing by a convention — that is a finding worth publishing, not a fight to win.
- **In-parent failover output gets a distinct `*_parent.json` name** so a subagent's late-arriving file neither collides with nor is clobbered by yours.
- **Prove data provenance with a per-key join against the tracked source, not by asserting freshness.** When an artifact may be stale, join it to the tracked file on (symbol, timestamp) and compare the field you actually used. A stale `side` column (every row LONG where the tracked file carried a large SHORT book) left the realised P&L untouched: 7,166 of 7,166 `net_pct` values identical, because the P&L was computed on the real sides and only the label defaulted. Say which field you validated AND which you never read — "the numbers are safe because they never touched the polluted column" is a proof, "the file was fresh" is not.
- **Push rejections with a dirty tree are normal here.** Other agents' modified and untracked files are not yours to commit. `git stash push` the tracked modifications only, `git fetch && git rebase origin/main`, push, then `git stash pop`. Never `git add -A` or `git add .`.
- **Re-read a failed subagent's transcript before re-dispatching.** The partial work usually carries the constraint that makes the re-dispatch worth doing — e.g. it had already established that the price series the task needed do not exist in the repo.
- **When every route returns 429 (look for "N keys are paused" rather than one route in cooldown), do the deterministic work in-parent.** Re-dispatching into an exhausted pool burns the wall clock and returns the same error.
- **A child that exits 0 with empty stdout and no artifact delivered nothing — verify the file and its hash, never the exit code.** Report the dispatch as `dispatched N | child-authored 0 | parent-authored M | sha256-verified M` so a transport failure is never read as a failed analysis.
- **A hub whose `generated_at` predates later status edits cannot be aged by that timestamp.** Post-hoc status demotions and provenance backfills leave the stamp untouched; ask for a content-revision stamp, and when a host artifact disagrees with the committed one, establish which is stale before "fixing" the other — the host regen is often the one built from an older generator.
- **Put page prose inside the page's generator and add a `--check` mode.** A hand-edited section is erased by the next regeneration, so content that lives only in the HTML is content you will lose; `--check` should fail whenever the served page is not the exact render of its JSON.

## references/

- `references/ledger-price-integrity.md` — the price-identity pre-gate: exact test, thresholds, the five failure mechanisms (sign inversion, shared exit price, wrong series, double-counted cost, stale mark) and how to rank rows for quarantine.
- `references/phase-ordering.md` — decision table: which phase to run first given population characteristics.
- `references/circuit-breaker-recipes.md` — CUSUM and max-DD parameter templates per asset class.
- `references/additive-returns-method.md` — worked example showing why compounding fails and additive returns are correct.
- `references/pbo-not-a-gate.md` — the pbo_cscv 0/1 output proof and smoke-suite specification.
- `references/dsr-convention-traps.md` — the five conventions that move a DSR verdict (N, t estimator, SR0 dispersion basis, moment convention, cross-sectional-vs-estimator variance), the measured null-leak and power table, the cluster-robust SE formula, and what a survivor claim must state.
- `references/live-picks-book-audit.md` — checklist for auditing an OPEN-positions tracker (real positions vs rows, instrument-level concentration, whether the book's own stop rule ever fires, pre-exit vs post-exit books, quoting P&L against the dated cash hurdle, and whether the picks were generated by a rule or chosen).

## overlaps

Overlaps with `trading-strategy-audit` (analytical audit of trading repos for provable edge). This skill covers the procedural execution of the Enhancement Plan phases; that skill covers the analytical judgment of whether a row has real edge. Prefer this skill for phase sequencing and gate wiring; prefer `trading-strategy-audit` for interpreting audit results and setting proof standards.