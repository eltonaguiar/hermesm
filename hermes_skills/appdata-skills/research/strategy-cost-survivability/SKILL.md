---
name: strategy-cost-survivability
description: Use when a backtest edge must be tested net of costs.
---

# Strategy cost survivability

Turn a gross backtest claim into a net-of-cost answer, with turnover measured rather than assumed.

## When to use

- A strategy's OOS Sharpe/CAGR is quoted gross and the card asks whether it survives transaction costs.
- A filter/overlay trades a sleeve in and out, so turnover is concentrated in transition months.
- You need a defensible breakeven (bps/side) instead of a hand-waved "costs are small".

## Method

1. Reproduce the gross backtest first. Match the filed artifact's fingerprint (OOS Sharpe/CAGR) before charging costs; if it does not match, say which variant matches and which does not.
2. Build a monthly (or daily) weight path with explicit targets and within-period drift. Traded notional at a rebalance is `sum_i |w_target,i - w_drift,i|`; that is the base for cost, not half-sum turnover.
3. Charge per-side cost on traded notional: `net_ret = gross_ret - traded_notional * bps/1e4`. A sell plus a later buy is two charges, so do not also multiply by 2.
4. Sweep 0/1/2/5/10/25/50/100/150/250/400 bps/side and report net Sharpe, net CAGR, and annual drag.
5. Solve two breakevens: (a) bps where net Sharpe equals the unfiltered portfolio's gross Sharpe; (b) economic breakeven = annualised gross return advantage / annualised traded notional * 1e4. They should agree within a few percent.
6. Stress the card's literal turnover premise separately (e.g. fixed 80%/month) so a wrong premise is answered, not silently corrected.
7. Add a 1-2 day execution lag and reconstruction variants (vol window, cap treatment, redistribution rule) to show the answer is not an artifact of one modelling choice.
8. Bootstrap paired monthly differences (12-month blocks) for the Sharpe difference; report a Newey-West t-stat for the mean return difference. Do not subtract the risk-free rate from a *difference* series - it shifts the mean and fakes insignificance.

## Per-trade ledger variant (many candidates, no weight path)

When the input is a closed-trade ledger (one `pnl_pct` per trade) rather than a sleeve weight path, skip
the turnover machinery and use the breakeven form directly:

`breakeven_bps_per_side = mean_net_pct * 100 / 2`  (a round trip is two sides)

Then sweep a cost grid `net = mean_net_pct - 2 * bps / 100` at 0/5/10/20/30/50/100 bps/side and count how
many rows stay positive. Report headroom against the row's *declared* cost.

Two rules that make this useful rather than ornamental:

- **Here you DO multiply by 2.** The weight-path method charges traded notional per fill and warns against
a second factor of 2; a per-trade ledger's `pnl_pct` already contains the full round trip, so the cost
to subtract is 2 x bps. Getting these two conventions backwards shifts every breakeven by 2x.
- **Say when cost is not the binding constraint.** On a real candidate set, most rows can clear 50 bps/side;
the binding constraints are usually the passive benchmark and the sample/falsifier gates. Layering
cost x benchmark x `required_n` x falsifier-evaluable and reporting the per-layer counts tells the reader
that a cost-cutting programme would move one row while fixing the benchmark gap moves seven. Report that
ordering instead of a cost verdict alone.

### Fixed TP/SL geometry: the breakeven win rate is arithmetic

When the ledger carries explicit targets (TP, SL, time stop) rather than only realised `pnl_pct`, the cost question has
a closed form and should be stated as one:

`WR* = (SL + c) / (TP + SL)`   where `c` = round-trip cost as a fraction

Compare it with the realised win rate. On a 539-trade book (5m, TP 0.6%, SL 0.4%, 10 bps fee + 2 bps slippage per
side → `c` = 0.24%): `WR* = (0.004 + 0.0024) / 0.010 = 64.0%` against **36.2%** actual. No parameter tuning closes
that gap, because a single win pays 0.60% of which 0.24% is friction — `c / TP = 0.4`.

Two checks make the cost claim auditable instead of asserted:

- **Recover the gross edge: `gross ≈ mean(net) + c`, then divide by the standard error of the mean
  (`stdev / sqrt(n)`).** A gross edge under ~1 SE of zero is not an edge before costs, and cutting costs cannot fix it.
  State the ratio too (`cost was 15.7x the gross edge`) — it is the legible form of "the strategy is friction".
- **The realised exit means must sit exactly `c` inside their nominal levels**: stop exits average about `-(SL + c)`,
  target exits about `+(TP - c)`, with the same offset on both sides. When they do, the ledger charges what it declares
  and the decomposition is trustworthy; when they do not, the declared `c` and the realised one differ and every number
  downstream is built on the wrong cost. Report the per-exit-reason means with their n before quoting any headline.

Treat `c / TP > ~0.2` as hostile geometry regardless of win rate, and do not propose tightening the stop as a fix — a
tighter stop raises the required win rate faster than it raises the realised one.

See `trading-strategy-audit` -> `references/gate-layering-and-pbo.md` for the layering table and the
per-row PBO check that belongs beside this sweep.

## A published class baseline PF is gross until proven otherwise

A per-class "honest" table (n, PF, win-rate, avg pnl %) built from resolved TP/SL rows is almost always **gross of
cost**: the pnl is `(exit-entry)/entry` and the bps overlay was never applied. Convert it before comparing any
challenger to it, or you are comparing a costed strategy to a free one.

From a row's `PF`, `avg_pnl_pct` and `wr_pct` you can reconstruct the winner/loser split without the trade list:

- gross loss per trade `x = avg / (PF - 1)` (so gross gain `= PF * x`); skip rows with `PF <= 1` — there the loss
  already outruns the gain and no cost is needed to condemn them;
- charge the class round-trip cost `c` on both sides: `PF_net = (PF*x - W*c) / (x + (1-W)*c)`, `W = wr_pct/100`;
- report `avg_net_pct = avg_pnl_pct - c` beside it — the sign flip is what a reader sees first.

Measured on a live multi-class ledger: only EQUITY (1.146 -> 1.052) and FUTURES (1.333 -> 1.250) stayed above
PF 1 net; CRYPTO (1.028 -> 0.883), COMMODITY (1.066 -> 0.988), FOREX (0.627 -> 0.538), ETF (0.080 -> 0.073) all failed.
Two habits follow: quote **both** gross and net wherever a baseline is published, and check the n of a survivor
against the gate bar — a class that passes costs at n=103 is below an n>=150 requirement and is not a survivor.
Also state the population: rows restricted to TP/SL-resolved trades silently drop TIME_EXIT exits, and a table that
covers half the resolved population can look better than the full one for that reason alone.

## The delivered number must be the net one

A cost sweep that lives only in an audit artifact is not enough: whatever number the monitor/cron emits is the
number people will quote. If the registration declares a cost (`cost_bps_rt`) and the production path charges
nothing, the delivered figure is a claim the code does not support.

- Read the cost **from the registration** rather than hard-coding it, so editing the registration changes the charge.
- Keep gross and net equity curves both, emit both, and deliver net with gross in parentheses plus the bps and the
  measured turnover: `CAGR net 11.2% vs SPY 10.8% (gross 12.4%, costs 10.0bps, turnover 0.918)`.
- Monthly full-book replacement (`turnover ~0.9`) means 10 bps costs roughly 1.2 pp of CAGR and 25 bps can erase the
  whole edge. Compute the sweep before describing an edge; the honest shape is usually "halves the crash, does not
  pay extra".
- Re-derive the costed figures with the independent implementation too, not just the gross ones - agreement after
  costs is a stronger statement than agreement before them.

## Execution convention is the other half of the claim

Cost is one modelling assumption; execution timing is the other, and it bites harder because it is easy to model the
convenient version without noticing.

- Read the registration's own words for *when* a rebalance executes - "on the last trading day of the month, at the
  next session's open" is a different strategy from "at the month-end close" - and model what it says, not the
  variant the existing code already computes.
- Run the conventions side by side on the same pinned panel: close-to-close, open-to-open (as registered), and
  open-to-close. Report net CAGR and max DD for each, plus the benchmark under the same convention.
- Expect asymmetry. A defensive rotation's drawdown advantage is usually stable across conventions because a crash
  lasts months; the return edge is not, and a one-session entry lag routinely turns a small positive into a small
  negative. When the two disagree, the drawdown is the finding and the return is noise about execution.
- If the delivered number uses a convention the registration does not specify, either fix the production path or
  label the discrepancy on the human-facing page. An unlabelled flattering convention is the cost error in a
different coat.
- Keep the alternate convention reachable as a flag (`--execution close`) for comparison, and name the convention in
  the status line so nobody has to read the code to know which one produced the number.

## Before the sweep: the window is part of the claim

A costed number is still only a claim about a window. Check the data before charging costs, because a window artefact
survives every cost, convention and bootstrap test you can apply on top of it.

- Print the `min(date)`/`max(date)` and the directory of the files the tool actually reads, in the same artifact as the
  numbers. Grep the repo for a second price source: if the ledger reaches 1981 and the study panel starts 2005, the repo
  disagrees with itself about how much history exists, and the study is standing on the shallow copy.
- Extend the panel back through the worst known bear market for the asset class and re-run the identical rule. For a
  drawdown claim that means the dot-com bust, not just 2008; protection that holds in fast crashes routinely fails in a
  slow grinding bear market, and only the long window shows it.
- Report both windows side by side. "Holds only in the short window" is a finding, not a footnote.
- Deliver from a pinned vintage (files + `manifest.json` with sha256 and a `window` field), and report the live directory
  as a dependency. Skip the live-vs-pinned comparison when the vintage is deliberately longer, and say why - a check that
  is red by construction trains people to ignore checks.
- Verify the deployed copy, not the source: scheduled jobs run a file in the scripts folder, and a stale copy keeps
  producing the pre-correction numbers while every hash of the repo file still matches. Compare hashes normalised for line
  endings, treat delegation shims as legitimate, and treat "no source anywhere" as unprovable freshness rather than as
  verified.

Full depth, plus the recipe for proving a guard can actually fail: `trading-strategy-audit` ->
`references/data-provenance-and-live-guards.md`.

## Turnover-reduction overlays are class-conditional — measure the cost share first

A min-hold or hysteresis band (enter on strong signal agreement, exit only on weak agreement) is a *turnover* fix, so
it can only help where cost dominates the gross edge. Compute cost as a share of gross profit per asset class at the
realistic bps BEFORE applying any overlay, then expect opposite signs across classes:

- cost-dominated classes gain: measured at 5 bps/side on the same 20/50/100 momentum rule, FOREX (cost ~68% of gross)
moved Sharpe -0.72 -> -0.24, EQUITIES -0.37 -> -0.29, COMMODITIES -0.04 -> +0.07;
- signal-dominated classes LOSE, because trading less deletes signal rather than friction: CRYPTO (cost ~18%) 0.59 ->
0.48, FUTURES -0.27 -> -0.67.

- **A min-hold length is an INTERIOR optimum; sweep it, never assume monotonicity.** Same FOREX rule at 5 bps: 5d
+0.10, 10d +0.12, 20d -0.54, 30d -0.37. Reporting "less trading is better" from the first two points would have been
wrong in both directions.
- **When a class's sign is already consistent, stop re-testing it.** Hysteresis hurting crypto/futures reproduced
across every run; retesting it burns budget and adds a row to the multiple-testing count for no information.
- **Add the turnover-matched control or you cannot claim the RULE did anything.** Randomly dropping entries so the base
rule trades as little as the overlay (many seeds, report mean and sd) separates "a better rule" from "trading less".
If the matched control lands near the overlay, the gain was turnover.

## Comparing a sizing change: leverage is not skill

A variant with a higher Sharpe but a deeper drawdown may be pure leverage — Sharpe is scale-invariant, so multiplying
positions by `k` scales return AND drawdown by `k` and leaves the ratio unchanged. The fair comparison is return at
matched risk:

`k = |DD_baseline| / |DD_variant|`, then compare `variant_return * k` against `baseline_return` (same DD by construction).

Measured on crypto with a volatility-forecast sizing change: raw SR 0.79 vs 0.66, DD -23.1% vs -15.4% (looks like
leverage); at `k = 0.68` it returned 13.7% vs 9.6% at the same -15.4% DD, so the gain was real at equal risk. Then
still check the per-instrument sign count: that edge was carried by 5 of 8 symbols and degraded the two strongest
baselines, which makes it an average, not a robust improvement. Report mean, per-instrument wins, and the damaged
instruments together — any one of the three alone misleads.

## Pitfalls

- **Partial final month**: resampling a panel that ends mid-month creates a 3-day "month" with full weight. Drop it and report the stub separately.
- **80% of months != 80% turnover**: a regime filter can be out of the market most months while trading only at a handful of transitions. Measure transitions.
- **Vol window is a fingerprint**: monthly trailing-12m vol vs daily trailing-252d vol gives different weights; match the filed method before claiming reproduction.
- **Cap after redistribution**: redistributing a dropped sleeve equally can push remaining assets above the cap. State whether the cap is re-applied; run both variants.
- **Annualisation units**: daily series use sqrt(252) and 252/n CAGR; monthly uses sqrt(12) and 12/n. Mixing them silently distorts results.
- **Benchmark bar**: surviving costs vs an unfiltered portfolio is not alpha if the strategy still trails the passive benchmark and only works in one regime. Report both comparisons.
- **Resample resolution**: the number of draws bounds the smallest p you can report - require `1/B < alpha` before interpreting one (a 231-way correction needs 20,000+ draws, not 2,000), and compare the resample to the null, not to the point estimate. Comparing to the observed statistic returns ~0.5 for every strategy and looks like a real verdict.
- **A resample that RAISES the statistic is describing the subset, not the strategy.** Overlap correction normally lowers t by discarding data; when a non-overlapping subset pushes t up (measured 2.77 -> 3.80 on the same trades), the retained sample is unrepresentative rather than the edge stronger. Treat a rise as method-dependence: report plain and resampled t side by side, and do not count the row as a survivor until a block bootstrap agrees.
- **Scaling a whole price series is return-invariant, so it is not a sensitivity test.** Multiplying every close by a constant leaves every return unchanged; a perturbation built that way moves nothing and makes a working harness look broken. Probe with a single-bar change (one close moved 20%) and require both that the reported statistic moves and that the input hash changes.
- **Data coverage is not the first signal.** A rule with a warm-up cannot trade on day one: data starting 1993 with the first signal in 1994-02 is a 1993-2026 panel and a 1994-2026 test. Print both, because the gap between them is a data boundary, not performance, and quoting the earlier year overstates the test period.
- **A guard that has never gone red is a comment**: for each control, make the deliberate defeating edit and quote the output. The commonest wiring failure is a check that runs after the step which repairs the condition, so it can never observe the failure.
- **The point-in-time re-run is the control that removes in-sample survivors, and it usually removes all of them.** Re-run the identical engine, parameters and cost on an independent universe snapshot (the names actually available at the start date). Measured on one book: greedy non-overlapping t collapsed 4.96 -> -0.71/-0.49 and 4.07 -> 1.12/1.91 on two panels, and every filed forward candidate was withdrawn. A ledger that clears dedupe, non-overlap, Bonferroni and an OOS split can still be an artefact of choosing the universe today - run the re-run before calling anything robust, and budget for the survivors list going to zero rather than shrinking.

## Artifact

Write JSON (schema/method/turnover/cost_grid/breakeven/bootstrap) plus a Markdown render with an Answer block, gross baseline, cost sweep, breakeven, stress, and robustness sections. Keep the tool checked in next to the artifact.
