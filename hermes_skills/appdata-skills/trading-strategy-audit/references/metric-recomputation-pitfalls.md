# Reconciling published strategy metrics

When an audit recomputes a strategy's headline numbers, these are the traps that repeatedly
produce a confident wrong answer. Each one changes the conclusion, not just the decimal.

## Charge costs per unit of CAPITAL, not per trade

A per-trade cost applied straight to an annual trade count assumes the whole portfolio is in one
position at a time. Most systematic strategies hold several legs concurrently, so the correct drag
is `trades_per_year * cost_per_trade / concurrent_legs`. Skipping that division inflated a drag by
6.07x in one audit (6.44pp/yr reported against 1.19pp/yr true) and turned two strategies that were
flat against their benchmark (+0.76 and -0.05pp) into apparent large losers (-4.5 and -5.3pp) —
enough to retire them on an arithmetic slip.

Compute `avg_concurrent_legs` from the ledger by sweeping entry/exit events on a timeline; do not
guess it. Report the leg count beside the drag so the reader can redo the division.

## Overlapping cohorts do not chain

If a strategy re-enters every day with a 60-day hold, the daily "returns" overlap ~60x. Compounding
them as if sequential double-counts roughly the overlap factor: one pair of rows published 21.2 and
19.8 percent/yr chained to 10.95 and 10.34 on a capital-scaled NAV, i.e. ~1.93x overstated. Chain a
non-overlapping subsequence of legs instead, and state how many legs were retained
("127 of 1,859 legs") so the reader can see the filter that did it.

A capital-scaled NAV from trade ledgers: accrue each trade's `net_pct / hold_days` into every active
day, average across the legs active that day, then compound the daily series. Report the leg count
and the span, because the same arithmetic on overlapping cohorts reproduces the inflation.

## A mean bootstrap is nearly useless on skewed trade returns

Right-skewed returns put the same handful of outliers in every resample, so a mean CI excludes zero
even when the typical trade loses money. Run three statistics and require all three: the mean, the
median, and the mean excluding the top ~5 percent of trades. In one 161-row corpus, mean CI above
zero held for 75 rows, median for 53, ex-top-5% for 34, and all three for 29. Reporting the 75 would
have been wildly optimistic.

Report concentration beside it: the share of P&L contributed by the top 5 percent of trades. Above
50 percent the "edge" is a lottery profile. One row showed top-5% contributing 125 percent of net
P&L, meaning the other 95 percent of trades lost money.

State the convention, because it changes the count: `floor(0.05*n)` versus `ceil(0.05*n)` moved a
concentration headline from 31 to 35 rows of 49.

## Publish which null test actually ran, per row

A true random-entry null needs price history for each traded symbol. With ledgers covering hundreds
of symbols and price series available for only a handful, the strong null runs on a small minority
and everything else falls back to sign-permutation, which only rules out a symmetric-zero artefact —
it cannot detect that an edge is just market exposure. In one corpus 15 of 164 rows got the honest
null; six rows that passed the bootstrap were indistinguishable from random entries (one had p=0.986,
meaning every re-timing matched or beat it).

Counts split by null type belong in the output, not a footnote, or a PASS total silently mixes a
strong test with a weak one.

## DSR power and mean-test power are different instruments

A deflated-Sharpe gate and a t-test on the mean answer different questions and differ by orders of
magnitude. For the same genuinely-good strategy, `P(clearing DSR 0.95)` can be ~1e-06 while
`P(detecting the edge at 5 percent alpha)` is ~5 percent. Never quote one as if it were the other,
and never let a zero-survivor count stand as evidence of rigour without stating the gate's power.

Power scales with the coefficient of variation squared, not with the trial count: at median CV 5.53 a
0.5 percent/trade edge needs ~549 trades for 80 percent power at 146 trials, versus ~357 at 10 trials.
Measure CV from the ledgers per asset class and report it; dispersion, not multiplicity, is usually
the binding constraint. Then check the calendar: at ~12 trades/year the median row needed 16 years to
reach that n, with 19 of 109 needing over a century.

## Two silent-failure shapes that produce false verdicts

- **A gate that demands an unattainable statistic is permanently red, not rigorous.** A rule requiring
a DSR survivor at a trial count where the power is ~1e-16 generates reasons on every run forever.
When a gate has never passed, check whether its threshold is reachable before treating a zero-pass
result as a finding. An always-failing check is indistinguishable from no check.
- **Reading a field at the wrong nesting level reports it as missing.** Checking `row['ann_method']`
when the value lives at `row['benchmark']['ann_method']` yields a false negative on every row. Before
reporting a field absent, search the document for the key at all depths and report the level where it
was found.

## Re-read the cited file at WRITE time

A metric audit entry citing `file.py L255` is a claim about the file now, not when you grepped it.
Two published defects in one session were wrong this way: one quoted a line that had become the
docstring explaining the fix four minutes earlier, and one claimed a live bug in a code path whose
truncation branch never executed (all grids peaked at 8 against a cap of 20, so 536 variants ran and
0 were dropped). Before publishing any citation, reopen the file, confirm the line still says what
you are quoting, and check whether a `.bak` sibling is what you actually read.
