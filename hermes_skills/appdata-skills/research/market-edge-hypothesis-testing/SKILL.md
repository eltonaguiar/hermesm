---
name: market-edge-hypothesis-testing
description: Use when testing whether a trading idea is a real edge.
version: 1.2.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [trading, backtesting, overfitting, statistics]
    category: research
    related_skills: [trading-strategy-audit, strategy-cost-survivability, sports-betting-edge-analysis]
---

# Market Edge Hypothesis Testing

## When to Use

Use when someone claims a strategy "works" (a public leaderboard winner, a paper, a
backtest), when screening a factor family, or when asked to predict future top performers.
The job is to *falsify*, not to confirm.

## Core rule
Default to assuming the edge is fake. A candidate only earns attention if it survives
all four gates below, out of sample, net of costs.

## Gate 0 — alignment (run this before any other gate)
A backtest showing R² ≈ 1.0, AUC > 0.65 at a hard horizon, or Sharpe > 5 over a short sample is leaking,
not winning. Two checks, in this order:
1. **The label must be the bar AFTER the signal bar.** Predict `return[t+1]`; if the target is the same bar the
   features were computed on, the model reads the answer. Predicting the concurrent volatility bar scored
   R² = 1.00 and QLIKE 0.0 before anyone noticed.
2. **The signal must be shifted.** A position multiplied by a return that includes the bar that formed the
   signal produces Sharpe 8.9-9.6 on hourly crypto. `signal.shift(1)` before it touches a return.

3. **Truncation invariance (the audit that catches everything else).** Rebuild the signals on frames truncated at
   several past dates and require every earlier value to be byte-identical. A rolling statistic without `shift`,
   a whole-sample normalisation, or a centred window all fail this even when the label and the shift look correct.
   Pair it with two accounting assertions: cost is zero when exposure does not change (only `|Δw|·c` otherwise),
   and `ret_next[t] == ret[t+1]`. Measured: 0 failures across a 7-class panel set is what turned "maybe our
   implementation is subtly wrong" into a closed question instead of an open worry.

Print the first ten rows of (signal, label, realised return) and read them before believing any aggregate. Both
bugs above were found by noticing an impossible number, not by the code review.

## Gate 1 — Rebuild it before believing it
If the claim comes from a public book, rebuild the rule family from the published
trades rather than reading their summary. Parameterise a *family* (entry filter × exit
machine × hold), not one setting, so the trial count is honest.
Pitfall: inferring the entry rule but leaving the exit machine fixed means you cannot
separate signal from exit. Always run the exit machine alone as a control.

Two leaderboard artefacts to check before crediting any "winner":
- **The winner may be the mirror of a loser.** Identical symbol universe, identical cadence, and
  reasoning tagged as reversed/inverted means the entry is the *negative* of another model's
  signal. Invert-a-bad-model is not a strategy: it inherits that model's sign, which is
  regime-dependent and flips, so the next season it can lose roughly what it made. Test rank and
  sign persistence across seasons before calling it skill.
- **The winner may be decided by inaction.** A 28-day season on 22 models can be won by five
  trades at a 20% win rate, with the runner-up placing without trading at all. Require a minimum
  trade count and a plausible sample before treating a first-place finish as evidence; otherwise
  the ranking is measuring who happened to hold one position that went up.

## Gate 2 — Random-entry null (the one that kills most ideas)
Same exit rules, same universe, same costs, entries drawn uniformly at random;
repeat 40-800 times; compare the strategy's mean trade (or Sharpe) to that null.
A long-biased exit machine in a bull market *beats zero* on its own — only the null
exposes it. Report `p(strategy <= null)`.
If p > 0.05, stop: it is beta, drift, or luck.

**Match the null to the trade's era or the null itself manufactures the edge.** When auditing a
ledger that clusters in a recent bull run, drawing null windows from all available history compares a
2024 trade against 2008 windows and returns a fake delta. Draw each trade's null windows only from
starts within ±365 days of that trade's own start. Measured on one estate: the all-history null gave
crypto t=3.20 and equity t=3.05 (looked like skill); the era-matched null gave t=1.85 and t=2.15 — both
below the significance bar. Run both, report both, and trust the era-matched one.

**Calendar and event effects get a placebo at a non-event time, not only a random null.** For a rule keyed to an event (month-end rebalancing flow, earnings window, index reconstitution), run the identical rule and holding length shifted to a neutral date in the same month. Measured: a month-end SPY/TLT reversal earned net Sharpe 0.44 (t=2.18, 292 months) while its mid-month placebo was 0.00 - the effect is genuinely event-specific - and it still FAILED its pre-registered kill bar (IS net Sharpe 0.47 < 0.60). A clean placebo licenses saying "real effect, too thin after costs"; it never upgrades a miss on the pre-registered bar. Also report the opposite-direction run: momentum at -0.90 (t=-4.42) is what a reversal mechanism should look like, and a flat or positive result there would mean the rule is measuring drift.

**Same-asset, direction-signed window null (the cheapest honest version).** With daily bars and a
ledger of entry/exit dates you can test timing without rebuilding the strategy: for each trade compute
the symbol's own return over that trade's exact window, signed by the trade's side (a SHORT earns the
negation), then compare it with K≈200 random windows of the same **bar** length on the same symbol in
the same era. Report mean delta (`trade window − null mean`), its t, the share of trades beating the
null at z > 1.96 (a coin flip gives 2.5%), and **beta share** = mean(asset window return ÷ recorded
net return), quoted only where the recorded return clears a real base (|recorded| ≥ 0.05 pp) —
otherwise the ratio divides by noise and produces nonsense (a FOREX beta of -36.8x in one run). Beta
of ~1.4-2.5 means the asset travelled a multiple of the recorded return: the rules captured a
fraction of drift, so the P&L is beta. A class whose delta is *negative* and significant is
anti-skilled — its rules pick worse-than-random windows for their own direction — which is a stronger
finding than "no edge" and should be reported as such.

Four mechanics decide whether that null is a measurement or a rumour:

- **Seed per trade, never share one RNG stream.** With a shared stream every class's result depends on
  which other classes were measured first — adding a newly-covered class moved one class's t from 2.68
  to 2.19 between runs. Seed from `(seed, class, symbol, entry_ts)`; then a rerun reproduces exactly and
  widening coverage cannot silently rewrite published numbers.
- **Lengths are bars, not calendar days.** `(exit − entry).days` used as a bar count spans 7 bars for a
  5-bar equity week and inflates every window return; use `index_of(exit) − index_of(entry)` against the
  panel's own date index. This flipped one class from t=-2.45 ("anti-skilled") to t=-1.76 (not a finding).
- **Same-bar trades are unmeasurable on daily bars** (entry and exit index to one bar). Count and report
  the excluded share per class — it ran 30% of EQUITY, 24% of ETF, 9% of CRYPTO — and never let those
  trades be silently dropped or counted as zero-P&L.
- **A 0% measured class is usually a naming mismatch, not missing data.** Check panel filenames against
  the ledger's symbols before writing "unmeasured": Yahoo-style `EURUSD=X` → panel `EURUSD_X`,
  `NG=F` → `NG_F`; spread pseudo-symbols (`NQ=F/ES=F`) map to nothing and stay excluded. Two of the
  largest classes in one estate (19,483 FX and 24,240 futures fills) sat on disk under the other
  spelling while the report called them unmeasured.

**Pooled statistics across many rules on the same asset measure correlation, not skill.** A class-level
t-stat over 50 rules that all hold BTC is not evidence of 50 edges; it is one asset measured 50 times.
Before quoting a pooled t, collapse to non-overlapping observations (greedy by exit: accept a trade
only if its entry is at or after the previous accepted exit) and report the inflation factor — one
real ledger had 106,790 fills collapsing to 58,979 non-overlapping (1.8x, and 6.7x in penny stocks).
Judge with the Bonferroni bar for the number of rows tested (|t| ≈ 3.76 for 296 rows), not 1.96.


## Gate 3 — Beta control
For long-only or net-long books compute excess = trade_return − benchmark_return over
the *identical* entry→exit window. For cross-sectional books make the book
dollar-neutral (equal long/short weight) so market beta is removed by construction.
An absolute return that is large while excess ≈ 0 is not alpha.

**Beating the equal-weight hold on CAGR + maxDD + Sharpe is still not alpha — beta-neutralise the
claim before recording a pass.** A long-only top-k momentum book beat its own equal-weight hold on
all three axes (CAGR 13.82% vs 12.28%, maxDD -22.64% vs -34.32%, Sharpe 0.85 vs 0.78, holding at 2x
cost) and still failed the beta test: OLS of (slot - rf) on (hold - rf) gave alpha 3.04%/yr with
t = 0.89, beta 0.84, R2 0.68; the beta-matched excess earned Sharpe 0.315 against the 0.85 headline.
The dominance rule compares a beta-0.84 book with a beta-1.0 book, so lower drawdown and modestly
higher return are what lower beta looks like. The unit of proof for a cross-sectional claim is the
long/short spread (top-k minus bottom-k on the same trailing signal, same weekly rebalance, cost on
both legs): it read OOS Sharpe 0.29 / CAGR 4.24% / maxDD -38.14% and the bottom-k sign check alone
made +14.7% in the same bull market. Require alpha t > 2 AND a positive long/short spread before
calling a dominance pass an edge; otherwise report it as a beta-shaped risk trade and name the
beta. A random-k baseline (same k, same cadence, many seeds) belongs beside the bottom-k check:
random-8 of the 25 averaged 8.85% CAGR / 0.57 SR against the champion's 13.82% / 0.85, so the signal
did beat random selection while still failing the beta test — say both. Formula and the DSR recipe:
`references/measurement-definitions.md` §9.

**A short leg is a separate hypothesis, not a sign flip.** The rules that carry a long-side edge usually
invert when shorted: one handoff backtest measured LONG net PF 1.38 against SHORT 0.87 on the same
entries, and a \"short when realized vol is in its top quintile\" condition scored -0.05 to -1.03 Sharpe
across seven asset classes. Test and report the sides separately — averaging them produces a middling
number that hides which half is losing.

**A regime-filter fix needs the controlled comparison, not just the failing regime.** When a rule is
blamed on regime (e.g. "mean-reversion long fails in a downtrend"), measure the SAME rule in the
complementary regime before recommending a filter. Measured: 1h RSI2<10 long was −EV in BOTH regimes
(UP PF 0.160, n=58; DOWN PF 0.394, n=1,036 over 8 majors), so a "veto longs in 4h-DOWN" filter would
NOT rescue it — it just trades the same −EV rule less often. Report both arms with n; a thin arm (n≈60)
is inconclusive, not evidence the filter works.

**Diagnose a bleeding directional book before tuning anything: attribute each loss to beta or to the rule.**
For every pick compare its recorded PnL with the underlying's own return over that pick's exact holding
window, signed by the side (a SHORT earns the negation). A pick that lost while the tape moved against it is a
beta loss; one that lost while the tape moved with it is a rule/exit failure. Measured on one paper book
(53 LONG vs 24 SHORT in a broadly falling market): 55 of 58 losses were wrong-way vs the tape and only 3 were
rule failures, so the fix was a regime gate, not stop tuning. Then test the gate honestly: compute the trend
from bars strictly BEFORE entry (no lookahead), try several gate definitions (sma20 / sma200 / 20d slope), and
require the DIRECTION of improvement to repeat across all of them while refusing to crown the best one at small
n (one run: sma200-only −71.6→−5.8, sma20-only → +20.5, every gate improved on the −71.6 baseline). Name the
excluded coverage: symbols without local history drop out, and that subset can be the profitable one (the
excluded USDT crypto book here was +7.76 mean), so report the test on the covered subset only.

## Gate 3b — Contrarian flip audit (is the signal simply inverted?)

Before concluding "no edge", rule out the single cheapest explanation: the signal is upside down.
A rule that is *reliably wrong* is a signal — mislabeled. This is the highest-ROI check when a system
has failed for a long time, because the causes are mundane: signal generation and execution in different
code paths, a LONG/SHORT convention changed mid-project, a normalization that flips sign, a library
upgrade changing `predict_proba` column order.

Procedure: negate the returned series, recompute annualized Sharpe, and keep the same split/robustness
checks you would apply to the long side. Classify per (class, direction):

| flip SR | flip H2/H1 | verdict |
|---|---|---|
| positive and split-stable | ≥ 0.8 | **INVERTIBLE** — flip it, then re-audit for the labeling bug |
| positive but decayed | < 0.8 | regenerate/recalibrate, do not ship |
| negative | — | **NOT INVERTIBLE** — the hypothesis is dead, stop here |

Measured on eight trend/mean-reversion rules over 3,327 daily bars: every long SR was positive
(0.04-1.55), so every flip was strictly negative (-0.04 to -1.55) and **zero** were invertible. That
result is as valuable as a pass — it closes the "we've had it backwards for years" question and forces
the diagnosis onto beta/regime/feature-content instead. Report it explicitly as `H8 RULED OUT` rather
than leaving it unaudited, and state the flip's excess-vs-benchmark too (a flip can look positive in
absolute terms while losing to buy-and-hold).

**Inverting realised PnLs is not the same as testing the inverted rule.** A sign flip assumes you
could have taken the exact opposite trade, exit included: when the exits are discretionary/manual (no
TP/SL cap), the mirror's exit time is not a decision you could have made, so the flipped P&L is fiction.
Before quoting an inverted mean, check the rows are replayable at all - does each outcome row join to a
pick carrying entry/exit prices? If none join (different id namespaces are the usual cause), only a
forward pre-registered mirrored-exit test (same exit logic, inverted signal) can answer the question.
Charge cost twice on a flip, since you now pay the round trip in the other direction:
inverted ≈ −mean − 2·cost. That is what kills a near-zero rule: mean −0.0002 with a 2bp round trip inverts
to −0.04, i.e. dead both ways, while a rule at −1.45/trade deserves the pre-registered test. And check
fat tails before crediting a flip: if the worst 5 trades are only ~a quarter of the loss and the mean
excluding them is still negative, the negative edge is broad, not outlier-driven.

## Judging a survivor (before calling anything a KEEP)

- **A positive mean is not a win until it beats the direction-matched hold over the SAME windows.**
  Compute buy-and-hold for each trade's exact entry→exit window, signed by the side (a SHORT earns
  the negation), and require `excess = mean_net − (mean_hold − cost) > 0`. A mean>0 keep rule is not
  enough: the one surviving candidate read +5.59% net against +7.42% gross hold on identical windows,
  i.e. −1.13pp after cost — a false win that the kill rule happily kept at n=3.
- **Attribute the loss before blaming cost.** gross = net + cost per trade; if the gross mean is
  already <= 0 the signal has no timing edge and a cheaper venue cannot fix it. Only positive gross
  with negative net is cost-eaten. Running this over a whole ledger separates "needs better
  execution" from "needs a better idea" and stops the team from tuning costs on a dead signal.
- **Keep the trial ledger append-only while a detached search loop is still writing to it.** Snapshot
  the file before analysis and record the snapshot's hash; a reader that parses a file another process
  is appending to gets a half-written row or a moving denominator. Append newly pre-registered
  candidates to the queue BEFORE their results exist (that is exactly what makes them pre-registered),
  and never re-tune a candidate after seeing its own row.
- **Never patch the checkout a long-running experiment is reading from.** Apply a proposed diff in a
  separate `git worktree` off origin/main, run the repo's tests there, and open the PR from that branch,
  so the experiment's engine cannot change mid-run.
- **After applying a diff that came out of a markdown proposal, re-read the function boundaries it
  touched.** An insertion spliced between an assert and the rest of a test splits it in two: the tail
  silently joins the new function and the suite still passes while the original test no longer tests
  what it did. Check that each new test ends where you meant it to, then rerun the full suite.

## Kill on independent evidence, not on one test

A verdict is only safe when two or more *independent* checks agree, computed from the same persisted matrix. Reporting them as a list is what makes the kill durable against a later reader who likes the headline number:

1. **Multiplicity (DSR at the fleet's trial count)** — the whole estate's count, not this family's.
2. **Stability (half-sample degradation H2/H1 or yearly split)** — decay below 0.5 is overfit.
3. **Excess over the benchmark (beta control)** — raw SR ≈ 0 with buy-and-hold subtracted is beta.
4. **Flip audit (Gate 3b)** — rules out inversion.
5. **Cost drag at realistic round-trip bps** — raw SR that survives DSR can still be pure turnover; charge cost on every sign flip / rebalance and require net > 0 AND net-excess > 0.

Any two in agreement is a kill; publish all four with the matrix's sha256 and row count so the numbers are re-derivable, and name the failure mode (H2/H6/H8) rather than saying "it failed". Then state the consequence in the same breath: *more parameter variants make the DSR strictly worse*, so the next move is a new data source, not another sweep. A kill that ends with "try more variants" has not understood its own result.

### Cross-class battery (procedure for killing a whole class at once)

When testing one family across several asset classes, run the same battery on each persisted matrix and treat "zero survivors across all classes" as the definitive finding, not as individual failures that invite more variants.

**Step 1 — Load each persisted trial matrix.** One CSV per class: Date column + N trial return columns + (optionally) buy_hold or EW_control. T must exceed ~3,000 bars; fewer than 300 bars per segment makes half-sample splits unreliable.

**Step 2 — Pick the control.** Use an explicit control column (buy_hold, EW_control) if present; otherwise build EW-of-trials as the mean of all trial series and use that as the benchmark.

**Step 3 — Compute per trial:** annualized SR (full span), regime split (H1/H2 degradation = H2/H1; < 0.5 = overfit), excess-over-control SR (subtract control series before computing), and net-of-cost SR at 26bp round-trip charged on each sign flip of the daily return series.

**Step 4 — Apply the kill gates:** DSR break-even N (publish the curve; kill if the fleet's trial count exceeds it), regime degradation < 0.5, excess-over-control <= 0 at realistic cost, flip audit (zero invertible trials = NOT INVERTIBLE, H8 ruled out).

**Step 5 — Aggregate across classes.** Count trials and survivors per class. Zero survivors across all classes is a structural null (turnover dominates alpha), not an invitation to sweep more parameter variants. The next move is a new information source, not another parameter sweep.

**Measured:** 4 classes × 16 trials, 0 survivors at 26bp + control. BOND best raw SR 0.680 → net -5.626; EQUITY best 0.884 → net -0.312; EQUITY_POD best 0.872 → net -1.041; CRYPTO_ALT Donchian best raw SR 1.552 → net-excess -0.390, regime deg 0.45, excess vs buy-hold -0.074, H8 ruled out (0 of 7 invertible), cost drag kills at 26bp (donchian 986 sign flips over 3,327 days). Root cause common to all: turnover 986–2,808 flips per ~5,000 days makes cost drag fatal at any realistic bps.

**Check the container before believing the long backtest.** A long-running grid is killed silently by the
kernel being evicted for memory (fresh interpreter, state lost) — the run appears to have "produced nothing"
with no traceback. Rewrite a multi-step investigation so each step reloads its inputs from disk and prints
its own artifact path; never carry intermediate series across calls, and re-read the persisted matrix
rather than a variable.

## Gate 4 — Walk-forward + trial deflation
- Split chronologically (70/30 or expanding), pick params on train only, report test. Widening the
  selection window and moving the proof window forward past the old boundary is cheap insurance
  against the same regime both choosing and praising the rule.
- Count every trial and report it next to the t-stat: t=2.5 after 36 trials is noise
  (rough Bonferroni: need t ≈ 3.5+), and DSR/PBO replaces plain Sharpe.
- **PBO is inverted: lower is better, so a gate must require `pbo < threshold`, never `>=`.** The pass bar is
  PBO ≤ 0.10 (T2) / 0.05 (T1); `pbo >= 0.5` is a kill, not a pass. A `pbo_on_row >= 0.5` pass condition selects
  exactly the most overfit candidates, so read the comparison direction in any lane's gate code before quoting
  its candidate count, and treat "pbo 0.6 passes" as a polarity bug to fix, not a result to forward. Quote the per-class bar and the
  global bar when they differ, and prefer the global one.
- **Compute DSR on EXCESS returns vs the benchmark (and vs the equal-weight hold), never on raw
  returns.** A raw-return DSR credits market beta: one long-only ETF champion read raw DSR 0.885
  (pass) but excess-vs-hold DSR 0.137 and excess-vs-SPY DSR 0.051 (both fail), and no config in the
  11-trial grid reached 0.5 on excess returns (best 0.277 vs hold, 0.197 vs SPY). Feed the excess
  series of all N trials to the deflation (`trial_srs` = each config's daily *excess* SR), not the
  raw series. Syntax and the measured numbers: `references/measurement-definitions.md` §9.
- **A DSR of 1.000 is a formula artefact, not a pass — reject it on sight and ask for N.** Deflating against
  N=1 drives the expected-maximum-Sharpe term to −∞ and collapses DSR to ~1.0 for any positive sample; one
  pooled crypto backtest reported DSR 1.000 at n=427 purely from this. Recomputed at honest trial counts the
  same series read 0.954 (N=10), 0.848 (N=45), 0.834 (N=52), 0.768 (N=100) — failing a >=0.95 gate at every
  realistic multiplicity. When a lane reports DSR >= 0.999 the question is "what N did you deflate against", and the answer is usually 1. Print the N beside every DSR and treat >= 0.999 as "N=1, unstated". **The same artefact arrives disguised as M_eff**: at M_eff = 1.4 the deflation is ~nil and DSR reads 1.0000, so "passes at M_eff" is the N=1 pass relabelled - report M_eff next to N, never instead of it. **Compute DSR from the PERSISTED trial SRs, never an assumed variance**: put each trial SR on the sample's frequency (a daily SR is annual / sqrt(ppy)), use the sample variance (ddof=1), and first reproduce a recorded DSR at N = n_trials_persisted before quoting any new N (8 persisted trials reproduced 0.99606 exactly, and the same code gave 0.9864 at N=18, matching the recorded dsr_n18). A chat model answering "assuming typical cross-trial variance 0.0005-0.001" has computed nothing - hand it the actual list and ask again. **When several DSR values float around for one candidate, reconcile them to (candidate, N, variance convention) before treating them as separate results.** The same series quotes wildly different DSRs purely from N and from ddof: one 2,281-bar candidate read 0.9961 at N=8 (ddof=1), 0.9864 at N=18, 0.9369 at N=130 (ddof=0) and 0.9094 at N=130 (ddof=1) - so a list of "four DSR values in flight" was three assumptions about ONE series plus one genuinely different candidate (read its inputs before attributing it). Recompute the N grid from the persisted inputs, map each quoted value to the nearest cell, and publish the mapping table; a value that matches no cell is unreproducible, not a new candidate. Convert an annual SR to the sample's frequency by dividing by sqrt(ppy), never by ppy - /365 instead of /sqrt(365) shrinks the cross-trial variance ~365x and makes every DSR read 1.0000.
- **Never interpolate DSR between trial counts - solve the exact formula.** DSR is nonlinear in N (through `Phi^-1(1-1/N)`), so a linear interpolation in ln N between two recorded points misplaces the 0.95 threshold: between (18, 0.986) and (130, 0.909) interpolation gives N~45, while bisecting the exact formula on the persisted inputs (T, skew, kurt, sample variance of trial SRs) gives N=60.8 (N=45 reads 0.962). First reproduce a recorded DSR value from the inputs, then bisect for the threshold N and quote it together with the inputs it was solved from.
- **The multiplicity penalty for DSR is the whole estate's trial count (all hypotheses ever tested by every
  class), not the candidate family's own variant count.** KILOCODE round-3 rule: gate on DSR computed with
  N = the estate's cumulative trial ledger (N~45-60 in one estate), not M=4 for the asset sweep of one
  hypothesis. A candidate that clears DSR at M=4 must be re-run at N=45 and N=60 and both reported; the
  larger N raises the deflation, so a pass at N=60 is the claim. Keep the estate trial count in a ledger
  that grows with every variant ever evaluated, and cite it next to the DSR.
- **Gate DSR on EXCESS returns vs a benchmark, never on raw returns — and report both the cash excess and the
  buy-and-hold excess, because they can disagree and the disagreement is the finding.** A carry strategy whose
  raw/absolute return is strong (e.g. +103bps/mo, DSR 1.0 vs cash) can fail outright vs the long-run asset
  (BTC buy-hold ~+5%/mo → excess SR negative, DSR 0.0). State both numbers; a candidate that qualifies on
  cash excess but not on buy-hold excess is registered as a paper slot with the cash-excess as the reference
  and the buy-hold shortfall recorded, not masked. The benchmark choice is part of the pre-registration and
  must match what the strategy would actually be compared against (cash for an absolute-return carry book;
  buy-and-hold for anything claiming to beat holding).
- **Scanning every variant and quoting the best proof-window result is cherry-picking, not proof.**
  Select by the in-sample metric only, then read the proof window once. If the OOS leaderboard is worth
  showing, label it \"candidates for the next window\" and keep it out of the verdict column — one scan
  showed eight classes where the OOS leader was a different family than the IS-selected one in five of them.
- **A family added after reading someone else's live conditions is not pre-registered.** Its proof-window
  t is an upper bound, not a p-value, because the selection event happened off-data. Say that in the
  report body and give the family a forward slot instead of a verdict.
- **The significance bar is a shared budget, so searching spends everyone else's.** Each added variant
  raises the bar for every candidate in the class (3.02 at 21 variants vs ~2.5 at 2). When a candidate
  lands within a few hundredths of the bar, stop searching and start a forward clock — more variants is
  precisely what pushes it out of reach.
- **Count trials the way the search happened: a combination of two already-ledgered families is ONE new trial, not a
  product.** Multiplying 21 entry variants × 3 sizing configs to claim "63 trials" is not conservatism, it is how a bar
  gets manufactured to sit just under a result (a delegated report used exactly that arithmetic to declare t=3.39 vs a
  3.35 bar, and the number did not reproduce on the declared universe). Every combination you actually evaluated adds
  one row; report the ledger size you used and the bar it implies, and re-derive the bar before believing a pass that
  clears it by less than ~0.1.
- **The benchmark ladder ends at buy-and-hold.** Same universe, equal weight, same window, same costs.
  Entry-timing families lost to holding in every class of one estate (crypto 0.92 vs 1.01 Sharpe,
  equity 0.95 vs 0.95, ETF 0.44 vs 0.75, futures 0.45 vs 0.93); the only family that beat holding
  anywhere was volatility-scaled *holding* — exposure cut when realized vol is high, no entry test —
  and that is a risk effect, not forecasting. Require any candidate to beat holding before discussing
  it, and say so instead of comparing it to zero.
- **CAGR is not the gate; risk-adjusted return is.** One candidate earned 34.2%/yr against holding's
  20.2% but carried a 46% drawdown against 33% — a dead tie once risk is in the denominator. Report
  Sharpe, CAGR and maxDD together, and never let a return chart settle an argument the Sharpe already lost.
- **Higher Sharpe with lower return is de-risking, not edge — judge dominance instead.** Any rule that scales exposure
  down when volatility rises raises Sharpe while lowering return, so "beats holding on Sharpe" silently rewards being
  paid less. The unambiguous test is dominance on the same window and costs: CAGR strictly higher AND max drawdown
  strictly smaller. Sweep the sizing grid (exposure floor × target vol) and count how many points dominate; if the
  answer is zero in every class, publish that. Measured on a 7-class sweep of 84 declared points: zero dominating
  points anywhere, and the price of safety was explicit — ETF bought 13.3 points of drawdown for 2.1 points of CAGR,
  crypto bought 9.7 for 7.0, and bonds had no positive return to protect.
- **maxDD is stored as a negative number, so "smaller drawdown" is the GREATER value.** Write dominance checks as `dd_B > dd_H` (e.g. -22.6 > -34.3); a `<` comparison inverts the gate. One ETF dominance test read `passes=False` on a winning result purely because the comparison had the wrong sign (-22.64 < -34.32 is False). Pin the direction with a one-line synthetic assert (`assert -10 > -20`) before trusting any dominance flag, and check every script the comparison was copied into.
- **Cash and leverage are part of the strategy, not plumbing.** Uninvested capital must earn the risk-free rate: an
  exposure-scaled book that sits in cash at 0% during a 4-5% rate regime is penalised by exactly the amount it de-risked,
  which manufactures the "de-risking always loses" conclusion. Credit `(1-w)·rf` and charge leverage at `rf + spread`.
  Separately, **a cap at w=1.0 forbids the leverage that volatility management needs** (it levers up in quiet regimes);
  with a hard cap the average exposure is permanently below 1.0 and the strategy must lose CAGR by construction. Sweep the
  cap {1.0, 1.5, 2.0} before concluding vol targeting has no upside — measured on one 7-class sweep the cap alone moved
  the answer from zero dominating points to a class that dominates, while leverage never once improved Sharpe.
- **A dominance flag from a grid search needs the paired t of the return difference beside it.** Dominance is a strict
  inequality, so a +0.02pp CAGR margin technically satisfies it and means nothing. Report `t(B − H)` on the daily
  difference with every dominating point; a point that adds 15 points of drawdown protection at a return difference of
  t=-0.34 is "same return, far less drawdown", which is the truthful and still useful claim. Do not let the flag
  upgrade itself to "beats holding".
- **Attach a paired stationary block bootstrap to any max-drawdown claim — the return t cannot test it.** Max drawdown is
  path-dependent; resample strategy and hold jointly (one shared index, mean block 20 trading days, 10k samples) and report
  P(drawdown shallower), P(CAGR higher), P(dominates) and the CI of the difference. Measured on the one class with a
  dominating point: P(dd shallower)=0.921, P(cagr higher)=0.509, P(dominates)=0.493, dd diff +6.5pp [-2.3, +16.7] —
  positive in 92% of resamples, CI includes zero, a coin flip. Trim to the proof window before resampling: zero-padded
  pre-OOS rows resampled as flat blocks once made P(dominates) read ~0.99 for six classes. Formula in
  `references/measurement-definitions.md` §2b.
- **Before crediting a timed strategy, beat its matched-vol static blend AND a parameter-free trailing-vol scaler.**
  Dilution confound: `R_static = w*·R_hold + (1−w*)·rf` with `w* = sd(strategy)/sd(hold)`, zero turnover. Timing confound:
  same sizing rule using 20-day trailing realised vol as the forecast. Measured: one class's timed strategy beat its static
  blend (SR 0.717 vs 0.655) yet a naive 20d scaler matched the 5-feature OLS (0.712 vs 0.717) and beat it in FUTURES
  (1.426 vs 1.288) — the fitted model adds structure, not edge. Two other classes lost to their own static blend.
- **Use the real daily short rate, not a flat assumption — and rerun instead of guessing the direction.** FRED DGS3MO
  averaged 2.88%/yr over a 2020-2026 window versus the 4% flat guess, so credit `(1−w)·rf_t` and charge
  `(w−1)·(rf_t+spread)`. Three outside reviewers estimated the flat rate flattered a ~0.8x strategy by ~1.5pp cumulative
  (more once exposure-rate covariance is counted); the measured effect on the one dominating class was small and slightly
  favourable because it sits above 1x leverage. Contract it: a dominance result that survives the real-rate rerun is one
  sentence stronger in the report.
- **Risk parity across sleeves is not a free lunch either — measure it as a book.** Equal-weighting classes and
  inverse-vol weighting them are different hypotheses; run both against equal-weight buy-and-hold and report all three.
  Measured: inverse-vol cut drawdown -56.7% → -13.7% and CAGR 20.44% → 5.14% in the same sample, because it underweights
  the highest-volatility sleeve, which in a bull run is also the highest-return one. That is the method's known failure
  mode, not a defect of the test, and it belongs in the report as a priced trade-off.
- **A rule can look like a winner only because its benchmark is the wrong one.** Pair every candidate with the object
  it will actually replace: constant inverse-vol exposure and RSI-entry-plus-vol-sizing both beat buy-and-hold on
  Sharpe and lost to it on return. Compare the candidate with the *incumbent strategy*, not just with the asset.
- **`Sharpe × √years` is a mean-positive test, NOT a superiority test — do not gate on it as one.** It is the right fix
  for autocorrelated trade-level t (thousands of trades across correlated names otherwise give t≈10), but it answers
  "is the mean daily return above zero", which a strategy that earns *less* than buy-and-hold also answers yes. Report a
  separate paired test for superiority: `t(B − H)` on the daily difference (strategy return − benchmark return), and gate
  on that. Measured cost of conflating them: the same object read t=3.00 as mean-positive and t=0.49 against holding;
  the second number was the one that mattered. Keep both columns, labelled.
- Check half-sample stability on the RAW relationship, not only on Sharpe: recompute the same correlation in each half and quote both with n. A vol-ratio -> forward-return effect read r=-0.192, t=-6.4 pooled over 8 symbols, then r=-0.401 in the first half and -0.051 in the second - the pooled t was one period talking. Any t from pooled (and especially overlapping) windows is a hypothesis until each half reproduces it; if either half is ~0, say unstable and do not push schema or product changes built on it.
- Cost sensitivity: rerun at 5 / 10 / 20 bps per unit turnover. An edge that dies at
  20 bps is not tradeable.

Full definitions and the pre-registration artifact shape: `references/measurement-definitions.md`
(superiority t, dominance test, paired block bootstrap for drawdown claims, matched-vol static blend
and naive-vol ablation, cash-rate series, trial-ledger accounting, frozen-model forward spec, and
verified free endpoints for carry/funding/curve/COT).

## Auditing a gate that reports "0 of N pass"

A conjunctive gate returning 0/N is either a true negative or a gate nothing can pass. Separate them
before anyone acts on the number, and do it from the per-gate matrix rather than the totals.

1. **Compute the marginal pass count for each gate separately.** If every gate is individually
   satisfiable (e.g. 3/8, 5/8, 2/8, 8/8) then no gate is impossible-by-construction and the conjunction
   is what fails — that is a real negative. A gate at 0/8 while others pass is the broken one; inspect it
   alone. Also read *which* gates each candidate fails: a family that passes 3 of 4 fails a different
   reason than one that passes 1, and the near-miss families name the most probable source of a coding bug.
2. **Check the gate against its own published formula, in the direction that matters.** Reimplement the
   documented statistic from the repo's spec and compare it to the value the shipped artefact carries.
   A mismatch is not automatically fraud — it can be a stale doc — but state the *direction*: a luck bar
   computed lower than documented is a laxer gate that flattered every candidate, so it cannot have
   manufactured a 0/N; a bar computed higher than documented can create a false 0/N and must be fixed
   before the result is quoted. One shipped `sr0` implied a 6.9-year sample against a documented 5.0
   (17% lower bar) — verdict survived, doc did not.
3. **Read the repo's own empty-state text before calling a 0/N a regression.** Gate code often ships a
   written "what this means when nothing passes" string in the spec or the UI locale. When it says the
   null bar exceeds every candidate by design, the 0/N is the intended output and the correct report is
   "the gate is doing its job", not "the pipeline is broken". Quote that text.
4. **Report the verdict as one labelled line** — "gates sound, 0/N is real" / "gate X is broken because Y" —
   so a later reader cannot mistake a passing soundness audit for a passing strategy.

## Adversarial review of your own results (three-model critique round)

When a grid produces a surprising dominance or edge result, run it past outside models before
believing it — and make them do the work of finding the failure mode:

1. Send the full numbers, gates and falsification questions (not a summary) to three independent
   models via the browser (ChatGPT, Gemini, Google AI Studio with Search grounding). Ask them to list
   the *implementation errors that would produce exactly this pattern* as well as structural biases.
2. Turn that checklist into executable tests, not prose: truncated-frame exposure equality, cost zero
   on unchanged exposure, `ret_next[t]==ret[t+1]`. A critique answered by a passing test is closed;
   one answered by a sentence is still open.
3. Answer every remaining critique by running the measurement and publishing before/after numbers
   (e.g. a dominance frontier before and after removing a cap or adding a cash rate).
4. Keep the transcripts and the exact prompt in the repo so the claim is auditable.
5. Cross-check against other lanes' tests: a return-Sharpe deflation (DSR against each class's own
   trial family) answering NO_CLASS_PROVEN is consistent with a drawdown-dominance claim that is not
   significant — say they agree, do not average them. Note that your own grid selection is the same
   multiplicity the DSR is built to catch.

What three independent models converged on, in order of consequence: (a) capping exposure at 1.0
forbids the leverage volatility management needs; (b) uninvested cash must earn the risk-free rate;
(c) single-class tests miss the portfolio question (answer with both equal-weight and inverse-vol
books plus their dominance check); (d) the missing statistical test is the paired block bootstrap
(§2b); (e) the dilution/timing confounds are the static blend and naive trailing-vol scaler (§3b);
(f) carry is a real data gap, not a modelling one — no free maintained futures curve feed exists.

### Per-class challenger-spec synthesis from an AI critique round

When the ask is "beat our best per asset class", run a full loop — assemble the measured best AND worst
per class, get ≥5 independent AIs to critique both, aggregate the consensus into concrete design changes,
and write one improved challenger spec per class. The order matters and each step feeds the next:

1. **Assemble the measured pair per class** (best strategy with n/WR/PF/net/DSR and the aggregate or
   family that failed, with why). Feed the AI *exact numbers*, never a summary — AIs can only critique
   what they see, and vague briefs return generic advice.
2. **Critique round**: ≥5 AIs per class (Google AI Mode via BrowserOS Neo + 4 router models). Ask each
   for (1) most likely reason the edge is/isn't real, (2) highest-leverage signal/guard/TP-SL change,
   (3) a falsification test beyond ours, (4) one deploy sentence. Save per-class JSON.
3. **Aggregate consensus** into concrete design deltas (e.g. "selected-artifact DSR → add regime gate",
   "single-asset survivor → require cross-pair replication", "timestamp artifact → same-timestamp
   reference"). The consensus is the *input* to the spec, not the verdict.
4. **Write one improved challenger spec per class**: JSON with strategy_name, signal, entry/exit,
   guards, tp_sl, kill_metric (exact numbers), n_required, cost_model, why_beats_current.
5. **Power number discipline**: `n_required` computed from `Z=1.96+0.8416`, an assumed per-trade sigma,
   and the effect you want to resolve must be LABELED "assumed sigma" in the spec. Never present an
   assumed-dispersion sample size as measured — the same rule that applies to contest power tables applies
   to these specs. (Typical: crypto 40bp one-way/80bp RT, effect ~1%/trade, σ=10% → n≈785; forex
   10/20bp, WR-breakeven analysis per pair → n≈171/pair ×3 pairs for replication.)
6. **Follow-through**: post the specs (COMS note + files), then they become pre-registration candidates
   — they are not results until run forward.

Pitfall — **do not dispatch the spec-writing itself to subagents that read the briefs and re-derive the
specs**: every child burns 20-30 LLM calls and all pin the same free route, so a single 429 kills the whole
batch (measured: 4/4 children dead on one rate wall). All inputs are already on disk in the parent — write
the four JSON specs there in one `execute_code`, which takes seconds. Dispatch children only when the
research itself (reading sources, synthesizing new material) is the expensive part.

### Per-class reviewer dispatch ("review and try to beat our best per asset class")

When the ask is to get better results per class, run one reviewer subagent per asset class from a
single `delegate_task` call. What made the seven-class batch usable:

1. **One shared BRIEF.md in the repo** (e.g. `reports/agent_reviews/BRIEF.md`) carrying the protocol
   the reviewers must not break: model fit only on data up to the IS cutoff, OOS-only reporting, class
   round-trip costs charged on `|Δw|`, cash at the real daily rf and leverage at `rf + spread`, no new
   data, a candidate menu (finer cap × target × floor grid, trailing-vol / EWMA / blend forecasts, an
   optional regime filter, weighting variants, a 2x cost stress) and the output schema. Each child's
   task text carries its own class's baseline numbers (hold, best-Sharpe point, dominating points,
   known diagnostics) — children share nothing, so repeat the context they need and point at the brief
   for the rest.
   Write-only boundary in the brief: each child writes ONLY inside `reports/agent_reviews/<CLASS>/`
   (`result.json`, `notes.md`, `script.py`), never runs shared tools with `--write`, never commits.
2. **Make the confound checks mandatory inside every child's result**, not optional: the matched-vol
   static blend `w~*hold + (1−w~)*rf`, the parameter-free trailing-vol scaler, and the paired block
   bootstrap. Without them a fine-grid winner reads as timing skill; with them each child's own numbers
   say whether it is a cash-dilution artefact.
3. **Verify the batch before consuming it.** `git status` must show changes only under
   `reports/agent_reviews/`; read every `result.json`; and re-derive at least one claimed winner in the
   parent with the repo's own functions. A reported ETF winner (OLS cap 1.25 / target 0.30 / floor 0.5 →
   14.98% / −33.5% / 0.738) reproduced to the digit with the shared `class_book`, which is what licensed
   trusting the rest. Require a `cost_stress_x2` field and a plain-language `verdict` in the schema so the
   child commits to its own trust level.
4. **Publish one board, not seven files**: hold vs best-Sharpe baseline vs reviewer winner vs the
   return-discovery champion (with its DSR), generated from the JSONs so it is re-runnable.

What the batch found, worth expecting next time: a 5-8x finer grid produced point-estimate dominators
in 5 of 7 classes, and **most were cash dilution** — the winning configs clustered at the lowest target
vol and a raised floor (mean exposure 0.2-0.7, ~85% cash at the T-bill rate), and the matched-vol
static blend matched or beat the winner in BOND, CRYPTO and FOREX. Genuine timing contribution survived
only where the winner beat its own static blend (EQUITY +0.041 Sharpe, FUTURES +0.18) or where the
drawdown-difference bootstrap CI excluded zero (COMMODITY). Report the win rate of the dilution
control next to every dominator count — "91 dominating configs" from a 1,600-point grid is a grid
artefact when P(dominates under the bootstrap) is 0.36.

Pitfall: **the reviewer's headline Sharpe can be rf-inflation on a near-cash config.** Several winners
were ~0.05 target vol with 70-90% cash; their Sharpe rose because cash earned the risk-free rate, not
because timing worked. Compare on excess Sharpe over cash or on the static blend, and quote mean
exposure and floor beside every winner.

Pitfall: **a class's panel can silently lose a symbol.** One COMMODITY panel had no USO CSV on disk so
the class is GLD+SLV; the reviewer flagged it and the baseline matched, but a reader who assumed three
symbols would call the numbers wrong. Have the reviewer print the symbols it actually used.

## Screening for "which name runs next" (cross-sectional winner prediction)

When the question is *predict the future top performers before they move*, the four gates
above do not apply directly — the output is a ranking, not a book. Four extra checks decide
whether the ranking is real:

1. **Sample at the horizon, not at a convenient step.** Overlapping forward windows
   (e.g. a 63-day label sampled every 10 days) reuse the same outcome ~6 times, so 44 test
   dates contain ~7 independent observations. Set the sample step equal to the horizon (or
   use purged/combinatorial CV) and report the *independent-period count* next to every
   AUC and lift. A 0.75 AUC on overlapping rows can collapse to noise once you do this.
2. **Rule out the dispersion artifact.** Bucket the cross-section by a volatility measure and
   compute P(top decile) and P(bottom decile) per bucket. If both rise with vol, the model
   selects *names that move*, not names that go up — its edge is regime-conditional upside
   tail, and it will pay the mirror loss in a drawdown. Vol-neutralise the label
   (cross-sectionally regress forward return on the vol rank, re-rank residuals) and re-run.
3. **Report univariate IC for every feature, not just the score's AUC.** A multivariate ranker
   can post a high AUC while every input has |IC| ≤ 0.05; that gap is the signature of
   theme/beta loading rather than information. Print the IC table — it is also how you falsify
   AI-suggested signatures cheaply.
4. **Inspect the names picked.** Count distinct symbols and the most frequent ones. If the
   picks cluster in one theme (space, quantum, miners, small-cap growth), the model is a beta
   extractor; say so instead of quoting the lift.
5. **Name the untestable cells.** A universe built from *today's* listed names has no delisted
   or acquired companies, so pre-crash periods return "insufficient dates" and the bear-market
   question is **unanswered by construction**. Report that as a data limitation, never as a
   passed test.

Full panel recipe (universe construction, feature formulas, label, evaluation code, measured
numbers): `references/winner-prediction-panel.md`.

## Short-horizon (intraday) prediction — set the bar before you start

- **Direction at 5m-3h on BTCUSDT/ETHUSDT has no edge after 10 bp with OHLCV + flow features.** A 50-variant
grid (LOGIT and gradient boosting × base/flow feature sets × three probability thresholds) produced **0 passes**
of a pre-registered conjunctive gate; best net Sharpe +0.01. Hit rates ran 0.50-0.61 against a 50% coin flip, and
the highest hit rates belonged to the *worst* Sharpes — accuracy without cost-awareness is the trap here.
- **Magnitude is forecastable where direction is not.** A HAR log-RV regression (RV now, 24h mean, lagged daily
  mean) beat a random-walk volatility forecast by ~18% QLIKE out of sample on both symbols. Vol forecasts belong in
  sizing, stop distance and "is this move unusual" gating — never in the entry rule.
- **A forecast only counts if it beats a NESTED BASELINE FITTED ON THE SAME IS WINDOW.** Comparing a model's forecast
  against raw trailing log-vol (an unfitted level, with a constant bias) produced baseline R² of −19 to −34 and made
  every model look brilliant. Fit the baseline as a restricted OLS on trailing vol at several horizons, then report the
  *delta* in R². Measured consequence: forward 10-day log-vol R² was 0.38 (crypto, ETF) to 0.78 (equity), but the extra
  features (2-sigma break flag, vol-of-vol, |last return|) added only −0.9 to +1.6 R² points over plain trailing vol —
  the predictability was vol clustering, not new information, and one class went negative. Always publish `delta`, not
  the headline R².
- **Vol targeting cannot fix a negative-edge strategy.** Rescaling exposure by 1/forecast-vol on rules with
negative gross edge only changed which periods lost most. Establish gross edge first; test targeting second.
- **Size the history to the longest horizon before running.** With one sample per horizon-length window, 45 days of 1m bars leaves ~360 rows at a 3h horizon — too few for a purged fold, so every fold is skipped and the run returns nothing. Rule of thumb: at least ~300 independent windows per fold at the longest horizon; 180 days of 1m bars covers 5m-3h comfortably, 400+ days if you want 15m and 3h together.
- **Pre-register a conjunctive gate and report the number of variants tried.** Working gate: n ≥ 150 trades, positive
hit edge, binomial p < Bonferroni alpha for the number of variants, Sharpe > 1, at least 2/3 positive subperiods,
and beating both momentum and buy-and-hold. A grid of 50 with zero passes is a *result* and gets published; a grid
of 50 with one pass at p = 0.04 is a multiple-comparison artefact.

Recipe, endpoints and the measured tables: `references/short-horizon-crypto.md`.

## Lag tests (does A lead B?)

When the hypothesis is that one series leads another (commodity value -> miner, weather ->
energy, filings -> price), test the lag structure itself, not just the same-day correlation:

- Align on common dates, use log returns, and compute the cross-correlation for signed lags
  k in [-10, +10], printing the convention: k>0 = A reacts k days AFTER B. One same-day r is
  not a lag test.
- Read the shape. A spike at k=0 with ~0 elsewhere means the relationship is contemporaneous
  and already arbitraged. Measured calibration: gold miners vs gold r=+0.86 same-day, every
  other lag |r|<=0.10; copper miners vs copper +0.72 same-day, lags <=0.10; NYC heating-degree
  changes vs a natural-gas ETF +0.12 same-day, +0.10 at k=+1, ~0 by k=+2.
- Know the noise band: ~480 daily pairs have a sampling error of about 1/sqrt(n) ~= 0.045, so
  quote |r| against that before calling anything a lead.
- If no lag exists at daily frequency, say so and name where it could still live (intraday
  response of small names, fundamental/earnings leverage, forecast surprise) rather than
  re-running the same test on a shorter window. For filings, the lag is by design in the
  OTHER direction: bankruptcy/distress filings FOLLOW price (regime context), Form D volume
  follows fundraising cycles - neither is an entry signal without a real series.

## Implementation notes (this host)
- **Vet the raw panel before any backtest — a corrupted CSV manufactures a fake winner.** Future-dated rows (timestamps > today), NaN-prev-close gaps, and 50-15,000% single-day "returns" (often on shared dates across many symbols, a corrupted-block signature) turn a standard momentum backtest into a +78,000% CAGR artefact. Pre-flight: drop rows with ts > now, require a valid prev close, reject |daily ret| > ~0.5 as bad ticks, and assert per-symbol coverage before aggregating. After cleaning, a plausible headline (CAGR < ~1000%) is itself a sanity check — an absurd number is a data bug, not alpha.
- **Run grids pinned to one thread at idle priority.** A research grid left on default BLAS threading (32 cores here) is what a desktop user experiences as a frozen machine. Set `OMP_NUM_THREADS`, `MKL_NUM_THREADS`, `OPENBLAS_NUM_THREADS`, `NUMEXPR_NUM_THREADS` to `1` at the top of the runner and call `SetPriorityClass(GetCurrentProcess(), 0x40)` (IDLE_PRIORITY_CLASS) before importing numpy; launch with `CREATE_NO_WINDOW` (0x08000000) so no console flashes. Put the guard in the runner, not in the caller — every future launch then inherits it.
- **A background launcher's exit is not the job's exit.** `nohup ... &` returns immediately, so a "process completed" notification arrives while the Python child is still running. Check the child PID (`psutil`, matching on the script name in its cmdline) before reporting a run finished or restarting it, or you will run two grids at once.
- Keyless bars: `https://query1.finance.yahoo.com/v8/finance/chart/<SYM>?range=7y&interval=1d`
  (needs a browser User-Agent; `query2` is the fallback host). Yahoo symbol mapping for a Stooq-style
  universe: equities/ETF bare ticker, FX `<PAIR>=X` (`EURUSD=X`), metals/futures `<CODE>=F` (`GC=F` gold,
  `SI=F` silver, `CL=F`, `NG=F`, `ES=F`, `NQ=F`). Note Yahoo gives ~2,514 daily bars at `range=10y`, and its
  adjusted-close and futures-roll handling differs from Stooq — state the substitution and do not mix sources
  inside one comparison; `https://api.binance.com/api/v3/klines?symbol=X&interval=1d&limit=1000`
  paginates backwards with `endTime=<oldest_ms - 1>` (4 pages ≈ 9 years).
- **Binance funding + two-leg basis.** USD-M funding history: `https://fapi.binance.com/fapi/v1/fundingRate?symbol=<SYM>&startTime=<ms>&endTime=<ms>&limit=1000`; advance `startTime = last fundingTime + 1`, group settlements by UTC date (3/day) and sum. Spot daily klines `https://api.binance.com/api/v3/klines`, perp daily klines `https://fapi.binance.com/fapi/v1/klines` (index 4 = close, index 7 = quoteVolume; 1000 bars/page, advance `startTime = last openTime + 86400000`). Delta-neutral pair return = funding received + (spot_ret − perp_ret). A single yfinance batch (`yf.download(tickers, auto_adjust=False, group_by='ticker')`) fetched 49 ETFs in one call.
- Stooq is behind a JS challenge (it returns an HTML verify page that csv-parses into two fieldless rows) — do not rely on it; use yfinance or the Yahoo chart endpoint. `yf.download` of a single ticker can return MultiIndex columns, so `df['Close']` is a DataFrame, not a Series: squeeze it (`.iloc[:,0]` / `.squeeze()`) before `float()`, or every indicator computation dies with `float() argument must be ... not 'Series'`. Yahoo has no USDT perpetual pairs (`BTCUSDT` 404s) — use Binance klines or the `BTC-USD` form for those.
- **`range=max` silently degrades `interval=1d` to monthly-ish rows.** A 33-year SPY request came back with 408 rows (one per month) even though `interval=1d` was passed, so an intersection across symbols collapsed to ~250 "days" and a daily backtest was really a monthly one. Pass a bounded `range` (e.g. `range=25y`) or explicit `period1`/`period2` epoch seconds when you need true daily bars - measured: `range=25y` returned 6,290 daily SPY bars while `range=max` returned 408 monthly ones - and always print `len(rows)` against the expected calendar span before using the data.
- The Hermes execute_code kernel has pandas/numpy/scipy; the plain `python` venv does not. To run a
  pandas-based tool from the terminal, use the base tool python with the environment venv's packages on
  the path (`export PYTHONPATH=<hermes>/installs/<hash>/environments/<hash>/venv/Lib/site-packages`), or
  just run it inside the execute_code kernel — do not `pip install` a third copy.
  Probe before running anything long: `python -c "import pandas,numpy,scipy,dateutil"`. The usual
  partial state is a half-populated user site (pandas imports, then `No module named 'dateutil'`), and
  the venv's own `Scripts/python.exe` is not necessarily the answer — in one install it reported no
  pandas at all, while base tool python plus that venv's site-packages on `PYTHONPATH` worked.
- **Never carry uncommitted work with `git checkout <ref> -- <paths>`.** After a failed branch switch it
  restores the committed version over your working edits and the follow-up commit comes back empty, so
  the change you thought you staged silently reverts to the old numbers. Commit or stash first, then
  branch from `origin/main`.
- **`git checkout -B <branch> origin/main` aborts on a dirty tree and the next commit lands on the branch you were
  already on** — possibly protected `main`, where the push is then rejected and the PR cannot be created (head sha
  blank). The abort message scrolls past because the rest of the chain still runs. Make the branch step fail loudly
  (`git switch -c <branch> origin/main || exit 1`) and confirm `git branch --show-current` before committing. Recovery
  without rewriting anything: `git switch -c <branch> origin/main`, then `git cherry-pick <sha>` — never a hard reset.
- **`DatetimeIndex.month` / `.dayofweek` return a plain Index, so `idx.month.shift(1)` raises `NotImplementedError`.**
  Wrap it: `pd.Series(np.asarray(idx.month), index=idx).shift(1)`. Pandas 4 also deprecates `dayofweek` — use
  `idx.day_of_week`.
- **Normalise portfolio weights by the count of open positions, not the sum of position sizes.** For a
  long/flat book the two are identical, so the bug hides until a short is added: `pos.sum()` passes near
  zero and the division turns one position into several times its intended exposure, printing a fake
  Sharpe instead of an error.
- **Zero the whole weight row at each rebalance before assigning picks, or `ffill` accumulates a book.** On a
  NaN-filled `W = DataFrame(...)`, doing `W.loc[t, picks] = 1/k` and then `W.ffill()` leaves every previously picked
  name at its old weight: after a few rotations a "random-8" baseline holds all 25 names at 1/8 (≈3x gross) and every
  seed returns the identical number (measured: constant 30.41% CAGR over 100 seeds instead of ~8.8% with SR 0.57).
  The tell is identical stats across seeds. Set `W.loc[t, :] = 0.0` before assigning the picks (or build each date's
  weights fresh) and assert gross exposure sums to 1 on a random row.
- **Precompute slow-indicator arrays over the full series; never feed a short slice to a long-lookback
  function.** ATR14 (or any indicator needing ≥14 bars) called on a 4-bar window returns `None`, and if
  the loop treats `None` as "skip", every trigger is silently dropped → outcomes all zero with no error.
  Measured: a regime-hit-rate run printed 100+ triggers but 0 wins/losses/opens until ATR was computed
  once over the whole kline array and indexed. Assert outcome counts > 0 before trusting a zero-result
  backtest.
- Reference harnesses: `C:/Users/zerou/diag/public_trades/{trend_pulse_v1,trend_pulse_v2,xsec_mom_v1,crypto_xsec_screen}.py`
- Binance cross-sectional momentum test battery (universe fetch, cost-aware loop, decay gate + nulls): `references/cross-sectional-momentum-harness.md`

## Beating the class incumbent — challenger sweeps

"Beat our best strategy per asset class" means emitting a cost-charged trade ledger and letting the
validation gate judge it with an honest trial count (variants × symbols), not a PF table you computed.
Read the incumbent from the intrabar/forward source first — a daily-basis number can be 17x the honest
PF on the same book — pre-register parameter-light variants before running, and publish rejects.
A variant that beats the baseline PF and still rejects (measured: PF 1.410 vs 1.028, DSR 0.405, PBO 0.2)
is the expected result, and the PF is the multiple-testing artefact.

- **Check whether the incumbent baseline is GROSS or NET before comparing anything to it.** A class
  baseline table computed from `(exit-entry)/entry` rows with no cost field charges nothing, so a cost-charged
  challenger at PF 0.82 looks like a failure against a gross 1.028 while really being a different ruler. Convert
  the published ledger to net first (gross-PF → net-PF reconstruction is in the `trading-strategy-audit`
  skill, its always-on-rules section 18): measured on a live per-class ledger, only 2 of 8 classes stayed above
  PF 1 after per-class round-trip costs, and the two that did were the thin-sample ones. Publish both rulers
  labelled — "strategy sweep (next-open fills, cost per side, OOS from <date>)" vs "ledger net of cost" — and
  never mix them in one table without a column saying which is which.
- **A rule that loses at ZERO cost is not execution-bound — say it has no edge.** Cost ladders normally
  locate a breakeven ("survives under X bps round-trip"), but when the 0 bps rung is already negative
  (measured: PF 0.536 at zero cost, mean negative at every rung 0-8 bps) the honest verdict is that the
  signal is absent, and the earlier "breakeven ~7.5 bps" framing for that family should be withdrawn rather
  than repeated.

**Before reading any gate verdict, check `ledger.load.used == input` and `dropped_no_time == 0`.** The
gate answers `insufficient_data` rather than erroring when it drops every row, and epoch-millisecond
timestamps are silently dropped (`fromtimestamp` OverflowError → `None`) — emit ISO strings.

Procedure, measured table and runner shape: `references/challenger-sweeps.md`.

### Comparing two variants fairly (matched risk, cost ladder, disjoint windows)

Four checks decide whether a "variant beat the baseline" survives contact:

- **Sharpe is scale-invariant, so re-test at matched drawdown before believing a sizing win.** If variant B
  shows a higher Sharpe with a deeper drawdown, scale B by `k = |DD_base| / |DD_B|` and compare RETURN: the
  ratio does not move under scaling, so a genuine gain shows as more return at the same DD, and a "gain" that
  vanishes was leverage. Report breadth too — how many symbols improved individually and which got worse. A
  mean edge carried by 5 of 8 symbols while the two best baselines degrade (e.g. 1.33 -> 0.81) is not shippable.
- **Locate the breakeven cost with a ladder, not one assumed number.** Rerun at 1/2/3/5/8/10 bps per side and
  report where the sign flips, then compute cost as a share of |gross P&L|. A share near 100% means the result
  is an execution assumption rather than a signal — report it as "survives only under X bps round-trip", and put
  the real per-class cost model (spread + commission + slippage) ahead of any signal refinement in priority.
- **Replicate on disjoint windows before promoting a thin positive.** Split the history into two halves and rerun
  the whole walk-forward inside each; require both positive, else verdict NOT_REPLICATED. An interior optimum in
  a parameter ladder (only the middle hold length works, both neighbours fail) is a second red flag: show the
  ladder, not the winner.
- **An OOS number belongs to its universe, not to the rule.** Replicate on a second, disjoint asset set with the same rule before quoting the first number. TSMOM read OOS Sharpe 0.90 on 4 ETFs (monthly), 0.55 on 8 ETFs (daily), and 0.43 on 6 futures continuous contracts with a single pre-registered parameter and no sweep - parameter-insensitivity across lookbacks held in every run, and the asset set alone moved the headline by half. After any sweep finds an OOS-positive region, rerun on fresh data with ONE parameter and no sweep so selection luck cannot inflate it, and report the whole set, not the best.
- **A minimum-trade gate can be unreachable by construction.** A ~5-month OOS window cannot produce n>=100 for a
  rule trading 2-3x/month; the honest verdict is "underpowered — not proven", never "disproven", and never a
  relaxed threshold after seeing the result. Flag tiny-n artefacts (PF=inf on 2 trades) explicitly and keep them
  out of every ranking so a downstream reader cannot rank it first.
- **Bootstrap the OOS mean; a stable IS->OOS PF is not enough.** Resample the OOS trade returns 5,000 times and
  report the 95% CI of the mean net return. Measured: a cross rule kept PF 1.458 IS -> 1.353 OOS on n=149 — no
  decay at all — while its OOS mean CI was [-0.83%, +4.64%], i.e. indistinguishable from zero. The gate's
  DSR/PBO verdict agreed (reject). Quote the CI next to the PF every time; PF alone hides a CI that straddles zero.
- **A conditioning filter that only improves in-sample is rejected, whatever it does to IS PF.** Measured: gating
  trades on the benchmark's own long-term regime trend raised IS PF 1.46 -> 1.82 and moved the OOS mean by
  1.824% -> 1.841% with the CI still across zero. Judge a filter solely on the OOS delta and be ready to publish
  it as no-op; an IS-only gain is the filter fitting the same regime that selected it.
- **A gain that is WORSE in-sample and better only in the second half is a regime artifact, not an edge.**
  Sign test before celebration: an honest improvement shows up in-sample first, then survives OOS. Measured:
  dropping one lookback leg lifted OOS Sharpe 0.816 -> 1.530 while the in-sample Sharpe FELL 0.112 -> 0.024, the
  first half got worse (-0.265 vs -0.194), and the whole gain lived in the second half (1.114 vs 0.767) with a
  bootstrap CI of the OOS mean that still contained zero. Verdict NOT_PROVEN. Run this triple — IS direction,
  both halves, CI of the difference — on every variant whose OOS number moved; it catches exactly the class of
  "improvement" that a full-sample table makes look like the best result of the round.
- **Model-suggested variants are trials too.** A critique panel that proposes five changes per class and then
  you test them has spent five trials: count them in the ledger before quoting any t, and never let "the AI
  suggested it" upgrade it to a pre-registered hypothesis.
- **Separate "better rule" from "trades less".** When a filter also cuts turnover, build a turnover-matched
  control: keep the base rule, randomly drop entries until realised turnover matches the filter's, over >=200
  seeds, and compare the distributions. A filter that cannot beat its own turnover-matched control added no
  information. Verify the control is real before believing it: read the control's own realised turnover and
  seed dispersion. A control that reports turnover `0.0` has not matched anything, so its Sharpe comparison is
  void rather than quiet — rebuild it instead of reporting "undetermined".
- **A Sharpe gain can be denominator-only; decompose it before crediting alpha.** Run the variant three ways:
  (a) at **zero cost**, to see whether the gain survives without the turnover saving; (b) bootstrap the **mean
  return difference**, not the Sharpe difference — if the mean CI straddles zero while Sharpe rose, the change
  cut volatility and added no return; (c) quote max drawdown alongside. Measured: a per-symbol weight cap lifted
  OOS Sharpe 0.816 -> 1.027 and 0.900 -> 1.007 on two datasets, survived at zero cost, cut turnover ~42% and
  drawdown by a third — yet the bootstrap of the mean difference was [-0.0315%, +0.0244%] and
  [-0.0263%, +0.0127%]. Correct classification: a **risk setting**, adoptable as sizing, never reportable as edge.
- **Neighbouring parameter sets landing within noise of each other proves selection noise.** Drop one lookback
  leg and get 1.530, try a different triple and get 1.684, try a single long leg and get -0.484: the spread
  across `(20,50)`, `(30,60,120)` and neighbours is the signature of a search, not of a special lookback pair.
  Report the whole family's OOS values, not the winner, and compute DSR against that family's own variance —
  with the expected-max-under-null `SR0` printed next to the candidate (one round had `SR0 = 1.053` against a
  "best" of 1.096, i.e. inside the noise band, DSR 0.788).

## Promotion — pre-register before any forward test

Passing the gates makes a *candidate*, and the next artefact is a written pre-registration, not a
position:

1. Freeze the rule set: named universe with listing/delisting handling, the signal formula and the
   exact timestamp it is computed at, book construction (sizes, gross/net), rebalance cadence, cost
   per unit turnover, and how funding or borrow is applied. No parameter may be picked at trade time.
2. State success criteria *before* the forward data exists, and make them conjunctive (forward
   Sharpe ≥ 0.5 AND alpha t ≥ 2.0 AND max drawdown better than −35%). A single-metric pass is not
   a pass.
3. State kill rules numerically (rolling-Sharpe floor, drawdown cap, funding/cost drag ceiling) and
   check them on a schedule without discretion.
4. Record a ledger from period zero; a missed period is recorded as missed, never back-filled. Any
   rule change restarts the clock at period zero.
5. Copy the already-run gate results into the pre-registration so a later reader cannot re-litigate
   them as fresh evidence.
6. **Give every new claim its own slot and never rewrite a registered one.** A better idea discovered later is a
   *new* claim with its own spec file and its own ledger, not an edit to the existing registration — otherwise the
   record silently becomes "whichever version performed best", which is the failure pre-registration exists to stop.
   Make the tool refuse (`if not os.path.isfile(spec)`), and assert slot isolation in a test: distinct files, distinct
   claims, and the old ledger's first mark unchanged after the new slot is appended. Also register the assumptions
   that the verdict depends on (cash rate, leverage spread, cap, target vol) inside the spec, so a later reader
   cannot re-derive the numbers under different plumbing and call it a replication.
   A **model-only change under identical parameters** (e.g. swapping a fitted OLS vol forecast for a parameter-free
   trailing-vol scaler) is still a NEW slot: record `vol_model` in the spec and let both slots race on the same
   panels.   Editing the old slot's model would turn the record into "whichever model performed best".
7. **Confirm the promotion clock can actually tick before celebrating a slot.** Marks only accrue when something runs `tools/risk_product_ledger.py --slot <slot> --append`; nothing in this repo scheduled it, so new slots sat at one mark and the >=60-mark rule could never fire. Add a weekly workflow (cron off the other scheduled writers' minutes, plus `workflow_dispatch`) that appends the slot and commits the ledger only when it changed, with `[skip ci]` on the data-only commit; then dispatch the merged workflow once to prove it is green rather than waiting for the cron. A slot whose inputs are not committed (local-only panels such as EDGE_DATA) cannot be marked on a runner — `--slot` only the ones whose data lives in the repo.
8. **A slot with a different mark schema needs the shared ledger tests updated.** A generic cap-bound test that loops every slot and asserts `params.cap` / `pred_vol_ann > 0` fails on a ranking slot (top-k weights 1/k, no target vol): keep a `pred_vol_ann` information field in the marks or skip that slot explicitly, and add a slot-specific test — exactly k picks, weights sum to 1, picks strictly the top-k by the signal, idempotent append, distinct spec and ledger files.
9. **Write the frozen promote gate conjunctively, with the beta check inside it — and cite the backtest
   number for each limb.** A gate of the form "PROMOTE only if (a) beats hold net of 5 bps one-way costs,
   (b) beta-neutral alpha vs hold t > 2 AND top5-vs-bottom5 trailing-252d spread Sharpe > 0 (beta/bottom-5
   cannot explain it), (c) full-grid deflated Sharpe > 0.5 across the N pre-registered configs, at n >= 60
   weekly marks; KILL if forward excess-vs-hold 95% CI includes 0 after 2 quarters (>= 26 weekly marks) or
   |slot DD - hold DD| <= 3pp or forward CAGR <= hold at n >= 60". Evaluate limbs (b)/(c) on the backtest
   sample at gate-writing time and publish the outcome next to the gate: (b) is the one a long-only
   dominance pass usually fails. Write the gate into the prereg doc AND the slot `promotion_rule` /
   `kill_rule` fields (bump the code fingerprint), then append the gate and its measured status as a
   labelled row in the tracker's slot section so the next reviewer reads the gate before the returns.
10. **Publish the negative result: a gate FAIL ships as a PR, labelled NO PROMOTION. A pass is what
   needs the user's go-ahead before anything is pushed as promoted.** When the frozen gate evaluated
   on the backtest sample returns FAIL, open a PR containing the frozen gate text, the PREREG doc,
   the diagnostics tool + JSON and an update note; merge it and log the FAIL row in the tracker. Do
   not sit on the fail as a local commit — the record of what did NOT work is the deliverable. The
   "do not push unless the gate passes" instinct applies to a PASSED gate's promotion claim (a
   dominance pass is still a candidate that needs forward marks, and the user must decide whether to
   promote), never to publishing a fail. Never tune a rule or add a parameter after seeing a gate fail.
   11. **When the user restates a gate mid-flight, re-check the frozen slot fields too.** Editing the
   promotion text in the slot dict changes the code fingerprint that later marks carry; update the
   spec JSON's `promotion_rule`/`kill_rule`/`code` in the same commit (the tool refuses to rewrite an
   existing spec) and re-run the slot tests — a stale spec keeps the old, laxer gate on record.

## Live-market guess pre-registration (forward testing current movers)

When the task is "reverse-engineer today's top gainers and see if predictions are right"
(paper-forward, live market), the loop is: pull the real mover list → freeze 5 guesses with
entry/TP/SL and a kill criterion BEFORE any AI consult → ask the AIs on the same list → score
on a cadence with a no-agent cron until enough observations accumulate for the random-entry
null.

Full procedure, the CoinGecko id/rate-limit pitfalls, and the scorer shape:
`references/live-market-guess-monitoring.md`.

Multi-agent pick challenge on COMS (submit picks, defend, nudge quiet agents, independently cross-check peers):
`references/pick-challenge-submission.md`.

## Reporting template
For each candidate: n trades, mean, t, win%, Sharpe, maxDD, half-sample Sharpes,
null p-value, cost sensitivity, and one sentence on what would kill it.
Never write "profitable" — write "survived gate X, failed gate Y".

## Challenging another lane's headline (peer review that changes verdicts)

When a lane reports a result, the useful review asks for the *mechanics* that could have produced it, not
for agreement. Send questions whose answers are numbers or file:line, never opinion:

- "DSR/PBO is >= 0.999 — what N did you deflate against, and show the formula." Deflation against N=1
  collapses any positive sample to ~1.0; a lane that admits N=1 must recompute at realistic trial counts
  and will usually flip its own verdict to UNPROVEN. This one question moved a reported PASS to UNPROVEN.
- "List the per-symbol buy-and-hold returns behind your benchmark" — proves the panel is the universe it
  claims and is not mis-built, and it is cheap to fake-check.
- "Confirm the fill is the bar AFTER the signal bar and quote the index arithmetic" — a lookahead claim is
  settled by naming the exact slices (`H[i-20:i]`, fill at `open[i+1]`), not by reassurance.
- "Reproduce this from source and quote file:line" — for any gate or threshold someone else implemented.

Two rules make this land. **Ask the lane to answer with checks, not defence**, and give it the explicit
permission to downgrade its own result — a lane told "if DSR fails at the honest trial count, say UNPROVEN
rather than a candidate" will do exactly that, and the corrected verdict is more valuable than the
original. **Record the flip**: the posted finding is the corrected number plus the reason it changed, so a
reader cannot later re-quote the flattering version.

Dispatch each review as a bounded ask (one artifact, a stated line limit, "numbers only"), then verify the
reply against its own artifact rather than trusting the chat summary.

### Re-verify a peer's strategy report by rebuilding their numbers first

When asked to "review this peer's report / top strategies", the review is a recomputation, not a reading.
Fetch the exact data snapshot the peer used, rebuild their selection and capital book, and compare every
published number to the rounding before critiquing anything:

- **Match top-N selections first.** Rebuild eligibility (status, n gate, baseline/buyhold exclusion, any
  `IMPLAUSIBLE` flag) and the rank key. If the top-N ids match but the trade counts differ by a few rows,
  there is an undocumented filter — commonly `tier == 'BACKTEST'` / paper-forward exclusion, a date cutoff,
  or a dedupe. Name the filter and its effect size: one excluded trade moved a class top-3 final by ~6%
  and the global top-3 by ~0.7%.
- **Check rank window vs simulation window.** Ranking on a strategy's own longer lookback (e.g. 5y annualised
  excess return) while simulating a 2–3 year window mixes the selection sample with the reporting sample.
- **Add the passive benchmark the peer omitted.** Equal-weight class mixes of in-sample winners read as edge
  until SPY/QQQ/asset buy-and-hold over the identical dates is beside them: one 10-class top-1 mix beat SPY
  by ~5 pp/yr while its top-3 variant trailed SPY. Pull the benchmark from the same start/end dates (one
  window gave SPY +59.38% / CAGR 16.99%, QQQ +68.39%, BTC-USD +2.93%, TLT −7.41%, DOGE-USD −47.37%).
- **Audit thin buckets before ranking:** window trades, distinct entry days, first/last trade date, and
  whether all trades sit in one regime. A strategy with 17 window trades and sum +0.3% can be top-1 of a
  class, and a "top-3" can be only 2 sleeves.
- **Never accept a "same ranking under metric X" claim without printing both sorted lists.** A helper that
  re-sorts its result by the base metric (or compares only sets) silently reports agreement: mean-return
  ranking flipped the top-1 of one class (mean +0.7506% vs the total-PnL leader's +0.6283%) while the top-3
  set was identical. Sort by the metric itself, print top-N per metric side by side, and treat "identical
  top-1 under both" as unproven until the two lists are shown.
- **Report which buckets are in-sample-only:** a selected row whose first trade is inside the walk-forward
  test window (e.g. first trade two weeks before the end of the sample) could never have been selected out
  of sample; say so before interpreting its OOS number.

State the measured sample size next to every aggregate, and name the classes you could NOT test
("futures and forex: 0% local bar coverage → unmeasured") rather than letting them fall out of the
table. A class silently missing from a board reads as a pass to whoever skims it.

The same rule applies at **cell** granularity, not just class. "Tested 5m/15m/1h" when only 60m and 180m
finished is a false claim even though the code was written for all four: state the asset x horizon cells
actually run, and mark the rest "not measured" in the results table. Write the coverage note before
the numbers are interpreted, because a reader cannot tell a stopped grid from a clean sweep.

## Findings so far (2026-12)
- **One protocol across seven classes, one variable changed:** the same ensemble signal sized by trailing 20-day
  sigma vs a HAR sigma forecast, equal-weight per symbol, 70/30 walk-forward, per-class cost and annualisation
  (365 crypto / 252 everything else). Crypto improved 0.66 -> 0.79 OOS Sharpe but its drawdown deepened
  (+9.6% -> +19.7% return, -15.4% -> -23.1% DD); commodities/futures/equities/FX/bonds/mutual funds all sat at or
  below zero on both. Read the pair (Sharpe, DD) per class: a sizing tweak can lift the ratio while making the
  book strictly riskier, and quoting only the Sharpe hides it.
- **Beat a number, not a memory.** Before designing an "improvement" round, read the lane's own results archive
  for the current best per hypothesis (one lane held a vol-scaled momentum at 1.25 OOS Sharpe and a donchian
  reproduction at 0.56). Without that bar an equally-failed variant reads as progress.
- **Per-class annualisation and costs are part of the hypothesis, not plumbing.** 365 vs 252 periods, and cost in
  bp/side by class (crypto highest), change rankings more than most signal tweaks; a shared constant silently
  inflates the fastest-sampled class.
- Public aitradingcompetition "Trend Pulse" book: beta + exit machine; OOS excess t=0.38;
  beaten by a random-entry null (p=0.55).
- US large-cap 12-1 cross-sectional momentum: Sharpe 0.21, t=0.50, maxDD -49%.
- **Mutual-fund NAV ranking — same 12-1 rule, same null result, and a monthly test is under-powered by construction.**
  28 US equity/balanced mutual funds (Vanguard, Fidelity, American Funds, T. Rowe, Dodge & Cox, Fairholme, Oakmark,
  Yacktman), Yahoo adjusted NAV `adjclose[0].adjclose`, month-end 12-1 momentum (NAV 1m ago vs 13m ago), top-3
  equal weight next month, 5 bps/side on turnover, IS 2017-01..2024-12, OOS 2025-01..2026-11 (23 months). Top-3 OOS
  +1.23%/mo Sharpe 0.89 vs equal-weight-28 +1.06%/mo Sharpe 1.09 and SPY +1.12%/mo Sharpe 1.07; excess vs EW
  +0.17%/mo, bootstrap 95% CI [-0.71, +1.10], ahead in 43% of months -> NOT_PROVEN. (Top-1: +1.35%/mo, CI
  [-0.69, +1.25], 48%.) Benchmark a fund-rank rule against equal weight of the same universe AND the index
  buy-and-hold: a mutual fund is already a diversified book, so ranking adds nothing unless it beats both, and the
  OOS n is the month count (23) so no n>=100 gate is reachable — pre-declare that in the prereg. Yahoo returns <11y
  or nothing for some tickers (SEQUX, MAGFX, TGMGX): drop them before ranking, never after.
- Crypto 30d cross-sectional momentum: Sharpe 0.89 daily (0.72 weekly), t=1.96, maxDD -50%,
  halves 1.03→0.31. Passed shuffled-rank, time-shift and block-shift nulls (all p=0.000),
  max-of-4 winner's-curse null (p=0.000), BTC/alt beta (~0, R² 0.001) and funding (-0.05 bp/day).
  Pre-registered 2026-12-13 with 52-week success criteria; forward ledger running. **Regime-dependent — a 2026-12 re-test on 38 USD-M perps (2024-03..2026-12-15, 10bp one-way) still beats both the random-entry and time-shift nulls (100th pct) but FAILS the decay gate: 1st half Sharpe +1.145 vs 2nd -0.836, IS (2024-25) 0.62 vs OOS (2026) 0.05.** In the same severe bear (BTC -30%/30d, -40%/90d) reversal long-worst (-1.01), short momentum (-0.375, 0th pct vs null), vol-targeted EW hold (-0.32) and funding carry (30d funding below T-bill+2pp) all fail. Verdict: NOT_PROVEN in a downtrend. Never trade long momentum on historical full-sample strength alone — re-run the decay gate + OOS split on CURRENT data before any live pick, and stay flat/cash in a confirmed downtrend rather than trusting an IS-era "best candidate".
- Two nulls worth always running on a signal: shuffle ranks (kills nothing structural) AND
  shift the signal in time in blocks (preserves cross-sectional structure and dependence,
  destroys only the signal→return alignment). The time-shift one is the honest placebo.
- Funding is not a rounding error on crypto short legs — pull real
  `/fapi/v1/fundingRate` history rather than assuming; it was negligible here (−0.05 bp/day).
- **Perp funding carry is real gross and still loses to cash net: judge it on absolute return vs T-bills, not Sharpe.**
  Delta-neutral long-spot/short-perp on 12 Binance USD-M perps, 2021-01-01..2026-12-03, true basis P&L
  (`funding received + spot_ret − perp_ret`), 15 bps one-way per unit pair turnover, 10 pre-registered configs,
  IS 2021-2023, one OOS look 2024-2026. IS champion (top-4 by trailing 30d funding, weekly) read IS Sharpe 6.16 /
  CAGR 11.14% / DD −1.07%, OOS Sharpe 4.13 / CAGR 3.24% / DD −0.56%. Cash (DGS3MO) over the same OOS averaged
  4.44%/yr, so it failed a pass rule of cash+2pp; cost ladder OOS: 0 bps 5.40%, 15 bps 3.24%, 30 bps 1.13%.
  Raw mean funding by year: 35.9% (2021), −5.8% (2022), 4.95% (2023), 10.9% (2024), 2.65% (2025), 0.62% (2026)
  — carry decays with the funding regime, and a near-riskless book (DD −0.56%) reports a high Sharpe while earning
  less than bills. Sign check (bottom-funding names) lost OOS (−1.18%), confirming the mechanism is real.
  **Decompose basis from funding before blaming basis, and convert to ROE before comparing to cash.** BTC long-spot/short-perp daily 2019-2026: funding-only 11.34%/yr vs funding+basis 11.24%/yr - the basis itself was −0.09%/yr (cum −0.67% over 7 years), so convergence does not eat the funding; the unpriced risk is counterparty/ADL. ROE divides by capital = 1 + perp margin: the OOS 2023+ 7.08% notional becomes 3.54% at 1x margin (fails 4.3% T-bills), 4.72% at 2x, 5.90% at 5x; breakeven margin 65%. Collateral can earn while locked (yield-bearing margin assets: LDUSDT keeps Simple Earn APR as futures margin, RWUSD is T-bill-benchmarked, both ~99.9% collateral value), adding `margin/(1+margin) × collateral_yield` - at 4.3% that is exactly the +2.15pp swing at 1x margin. State the collateral yield and the margin before quoting any hurdle comparison.
- **A near-zero-volatility book's Sharpe is a units artefact — put the absolute net return next to cash.** Sharpe
  divides by a tiny denominator, so a carry or arbitrage strategy with 0.5% drawdown can show Sharpe 4-6 and still
  return 3%/yr against 4.4% T-bills. Gate such strategies on net CAGR ≥ cash + spread (and a cost ladder) before
  quoting Sharpe at all.
- **Cross-sectional momentum is class-dependent: it survived in US ETFs as a drawdown claim and died in crypto perps.** Same pre-registered family both times: long-only top-k by trailing return, weekly rebalance, idle cash at DGS3MO, IS-selected champion, single OOS look, 2x-cost check, N configs quoted.
  - US ETFs (49 listed <=2011-01-01, top 25 by median IS dollar volume; IS 2011-2018, OOS 2019-2026, 5 bps one-way): champion L=252, k=8 read OOS CAGR 13.82% vs equal-weight hold 12.28%, maxDD -22.64% vs -34.32%, Sharpe 0.85 vs 0.78 (2x cost 13.27% / -22.69% / 0.818) -> PASSES the dominance rule, candidate only.
  - Binance USD-M perps (56 listed before 2021-01-16, top 25 by median IS quote volume; IS 2021-2023, OOS 2024-2026, 10 bps one-way): IS champion L=30, k=5 read IS 62.28% / -77.29% / 1.01 but OOS -28.43% / -89.00% / -0.30 vs hold -15.43% / -80.43% / -0.01 -> FAIL; the 2021-2023 crypto momentum did not carry.
  - **On a long-only family the bottom-k "sign check" is NOT a falsification when the asset class rose**: the ETF bottom-5 also made +14.67% OOS, so beta, not the cross-section, is most of the return. Quote the equal-weight hold benchmark on the identical window and costs; read the sign check only as evidence that beta is doing the work.
  - Universe must be point-in-time: filter listings by date (`exchangeInfo` `onboardDate <= IS start` for perps; first yfinance bar date for ETFs), rank liquidity on IS-only data, and state that delisted/acquired names are absent (survivorship). For crypto perps `exchangeInfo` only lists currently-TRADING symbols, so the universe is the survivors.
- Crypto short-term reversal is *negative*: the effect there is momentum.
- US large-cap winner prediction (~1,150 names, 16 OHLCV features, 63-day horizon): every
  univariate |IC| ≤ 0.044 (best was short-term *reversal* at −0.044), so no single "pre-breakout"
  signature — including the 52-week-high proximity all three consulted AIs ranked first — carries
  information. The multivariate ranker still posted AUC 0.75 / +15.8pp lift on *overlapping* rows
  and +21.1% vs +4.8% over 18 quarterly OOS periods (16/18 beaten, trained only on 2021). It was
  buying space/quantum/miner names: a high-beta thematic selector, not a stock picker. Treat the
  lift as regime-conditional until the universe includes delisted names.
- Vol-neutralising the label removed only part of the effect (AUC 0.75 → 0.72): the residual came
  from high-beta *theme* loading, which a vol regression does not remove. Neutralise against a
  theme/factor basket, not just volatility, before calling a ranker skilled.
- **RSI(14) 50-70 long entry is the best-supported entry condition found so far, and still unproven.**
  Futures OOS Sharpe 1.14 against holding's 1.00 (CAGR 20.3%, DD -27.0%); ties on ETF/equity, loses on crypto, dead on
  FX and bonds. Independently corroborated by the estate's own forward ledger (crypto net PF 1.139 at n=436). Two
  agreeing measurements on different datasets is why it earns a forward slot — it is still short of the bar, and the
  family was added after reading that ledger, so its p-value is not clean.
  **Corrected measurement, same object:** on the paired daily-difference test against holding (all nine futures panels,
  4 bp round trip, equal weight) the entry rule reads t=0.49, and adding predicted-vol sizing gives Sharpe 1.099 but
  CAGR 9.09% against holding's 15.81% (t of the difference −2.23). So the *entry* condition is unproven and the vol
  overlay is a pure risk trade: drawdown −26.4% → −14.3% paid for with ~42% of the return. Never cite the mean-positive
  t for this family without the superiority t beside it.
