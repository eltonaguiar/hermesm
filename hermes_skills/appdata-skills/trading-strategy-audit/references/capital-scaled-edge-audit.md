# Capital-scaled edge audit: the funnel that ends at zero

Use when a hub/repo publishes per-row returns and you must answer "is any of this a
real edge?" without trusting the headline. The order below matters: each stage removes
a specific class of false positive, and skipping straight to a Sharpe or t-stat is how
you end up defending a number that is an artefact of the annualisation method.

## Stage 0 — get the ledgers, not the summaries

Rows that carry an embedded per-trade array are the only ones you can audit. Extract
them once into one small file per row plus an index of all rows; do not re-parse a
multi-MB hub inside every analysis step.

Rule: **count how many rows have no ledger at all, and report it as a first-class
finding.** In practice a large fraction of "candidates" carry zero trades, so their
status is an assertion rather than a measurement. A quarter of a promotable set with
no ledger is normal in these repos and is the single most useful thing to say up front.

## Stage 1 — median and ex-top-k BEFORE any bootstrap

Compute, per row, from the raw `net_pct` array:

- `median` (the typical trade)
- `mean`
- `ex_top5_mean` = mean after dropping the largest 5% of trades
- `conc` = share of total P&L contributed by the top 5% of trades

Rule: **a positive mean with a negative median means the row is a lottery-ticket
profile, and `conc` above 100% means the majority of trades lose money on net.**
Both are disqualifying on their own regardless of t-stat. Report `conc` alongside every
mean; a row whose top 5% of trades supply 85–125% of P&L has no repeatable edge, it has
outliers.

## Stage 2 — bootstrap THREE statistics, never just the mean

Moving-block bootstrap (block = max(21, the row's holding period), ~2000 resamples),
computing the 5th percentile of each of:

1. mean
2. median
3. mean-ex-top-5%

Rule: **a bootstrap of the mean is nearly useless on these ledgers.** Heavy right skew
puts the same handful of outliers into every resample, so the mean CI sits comfortably
above zero for rows that are plainly not tradeable. Expect the three statistics to
disagree by a wide margin — in a 161-row corpus the counts were 75 / 53 / 34 for
mean / median / ex-top-5%. Only rows passing all three are worth continuing with.

Add a rotation null as a cheap ordering test (roll the trade sequence by k = 1..49 and
recompute the mean). State plainly that it is **weaker** than a true random-entry null:
it preserves the marginal distribution and only destroys ordering. A real random-entry
null needs per-symbol price history, which ledgers usually lack — say so rather than
implying you ran it.

## Stage 3 — add back the cost understatement

The recorded round-trip cost is routinely far below a realistic floor. Compute
`gap_bp = max(0, floor - recorded_cost_bp)` per row, subtract `gap_bp/100` from every
trade's `net_pct`, and re-run the bootstrap.

Rule: **`net_pct` has already baked in whatever cost the row recorded, so a row cannot
be cost-honest by construction.** Re-testing after the add-back is mandatory; a row that
passes only before the correction has no edge above its own cost assumption.

## Stage 4 — OOS, then benchmark, then capital-scaling

Filter in this order and report the surviving count at each step:

1. `oos.n > 0` and `oos.mean_net_pct > 0`
2. benchmark verdict indicates BEATS (not merely positive excess)
3. `oos.verdict == OOS_HOLDS` — `OOS_WEAK` means it failed its own cluster-t gate
4. `conc <= 50%`
5. capital-scaled NAV at realistic cost

## Stage 5 — capital-scaled NAV (the step that usually ends it)

The published annualised figure is often computed by compounding per-trade returns,
which credits **every overlapping leg with the full portfolio**. Re-derive it:

```
for each trade: accrue  net_pct / hold_days  into every day between entry and exit
per day:        r = sum(accrued) / count_of_legs_active_that_day
                nav *= (1 + r/100)
annualised = nav ** (1/years) - 1
```

Also report `avg_concurrent_legs` and `max_concurrent_legs`. A row running ~6 legs at
once has been given its capital six times over.

Rule: **compute the true excess as `capital_scaled_ann - benchmark_ann` BEFORE believing
any "excess vs benchmark" field.** In a 296-row hub the two strongest survivors published
+12.1%/yr and +10.7%/yr excess; capital-scaling cut those to +1.9% and +1.1%, and after
charging the realistic cost gap at ~36 trades/year both went **negative against their
benchmark** (−4.5%/yr and −5.3%/yr). The published excess was overstated ~6–10×.

Then subtract turnover cost explicitly:

```
cost_drag_pct = trades_per_year * gap_bp / 100
```

A strategy trading 36 times a year with an 18bp understatement loses 6.4%/yr before it
has done anything else. High-turnover rows die here and low-turnover rows survive, which
is the correct ordering — costs are the edge killer, not the signal.

## Reporting the funnel

Always publish the stepwise counts, not just the endpoint. The shape that lands with a
reviewer:

```
rows with n>=30 and a ledger           161
pass all three bootstraps              29
+ realistic cost add-back              21
+ OOS positive                         18
+ beats benchmark                      12
+ OOS_HOLDS                             4
+ capital-scaled at realistic cost      0
```

A funnel to zero is a defensible, publishable result. It converts "we think there is no
edge" into "here is the mechanism by which the numbers looked good". State the mechanism
explicitly (overlapping-leg compounding, cost understatement, outlier concentration) —
that is what makes the audit credible rather than merely negative.

## Companion defect: silent wrong-path key lookups

These audits are dominated by one failure mode: **a check that reads a key which does not
exist, and therefore reports zero instead of erroring.** It looks like rigour while being
silent. Three instances in one session, all different:

- a scorecard read `row['ann_method']` while the field lived at `benchmark.ann_method`
  (187 of 296 rows populated) — so a wired field was graded NOT WIRED;
- an analysis read `oos['mean_pct']` when the real key was `oos['mean_net_pct']`, printing
  "0 of 74 OOS-positive" for a corpus where 45 were positive;
- a grid expander ended with `return out[:MAX_VARIANTS]`, silently discarding every
  combination beyond the cap so the multiple-testing denominator was unknowable.

Rule: **before trusting any count of zero, print one real record and inspect its actual
keys.** Then assert the count is non-zero for at least one known-positive row — a
canary. If every row fails the same check, suspect the check, not the data. When you do
find this bug in your own work, record it in the output's meta so the next session does
not repeat it.

## Preregistration drift

If the repo ships a pre-registration document, diff its promised methodology against the
code that actually computes the metrics. A promised purge/embargo window with no purge in
the metrics function is a **broken written commitment**, not a missing feature, and it
means the OOS numbers were computed without the boundary the document claims. Grep the
repo for the promised terms (purge, embargo, Newey-West, SPA, bootstrap) and report the
hit counts — zero occurrences across the codebase against a documented promise is a
concrete, checkable finding.
