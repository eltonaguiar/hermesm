# DSR convention traps: why two analysts disagree about the same row

A Deflated Sharpe Ratio is not one number. It is a ratio whose numerator and bar both move with estimator
choices, and those choices are usually unstated. Before quoting any survivor count, pin all four of these.

## 1. N (trial count)

SR0 scales with the number of trials. Denominators seen in one repo on one day: 110, 177, 237, 536, 658.
A row can be "CANDIDATE" at 237 and dead at 536. Quote the N in the same sentence as the pass count.

## 2. t estimator: iid vs overlap-corrected

Rows can look significant on iid t and die on overlap-corrected t (measured: one ETF row published an
annualised t of 6.89 while its overlap-corrected t was 2.26 across 255 clusters on 765 trades, taking its
DSR from .9999 to .288). Report both, and say which one the gate deflates.

Day-clustered SE (finite-sample corrected), where S_g is the sum of trades in day g, n the trade count,
G the day count, mu the pooled mean:

    var_mean = G/(G-1) * sum_g (S_g - n_g*mu)^2 / n^2
    se       = sqrt(var_mean)
    t        = mu / se

Pitfall: do not divide by n twice. The expression above is already scaled by n^2 inside the variance;
variant code that computes `sum(...)/(G-1)` first and then multiplies by `G/(G-1)` again inflates t by
sqrt(G) and produced |t| = 285 on a real ledger before it was caught.

Design effect = (clustered SE / naive SE)^2, and effective n = n / design effect. A placeholder
effective-n formula such as ((n/G)^2)*G is dimensionally wrong: it returned 428,212 for 62,338 trades
(correct: 38,338 at design effect 1.626). Diff any derived column your own helper prints before quoting it.

Newey-West on the daily mean series with 5 lags cuts t by 35-40% on trade-level data even when day
clustering barely moves it; treat a row that survives both as robust and one that survives only iid as
unproven.

## 3. SR0 dispersion basis: per-trade vs annualised

SR0 is built from the cross-sectional SD of Sharpe estimates. Measure that SD on per-trade Sharpes and you
may get ~0.25; annualise each row first and the same rows give ~1.9 (7.6x), because a handful of rows with
near-zero volatility blow up after multiplying by sqrt(trades per year). Measured consequence on one book at
N=536: SR0_ann 2.75 (per-trade basis) versus 5.86 (annualised basis) - a 2.1x bar difference on identical
data. Annualising the dispersion does not add information; it transfers authority to the noisiest rows.

Rule: build SR0 from per-trade Sharpes, winsorise rows with fewer than ~30 trades or |annualised Sharpe|
> 5, and publish the choice.

## 4. Moment convention in the SE

SE = sqrt(freq * (1 - skew*SR + ((kurt-1)/4)*SR^2) / (n-1)) using empirical skew and Pearson kurtosis.
Assuming Gaussian (skew 0, kurt 3) instead changes individual scores (0.98 vs 0.91 observed on one row) and
can move a row across the 0.95 line. State which one produced the number.

## 5. Cross-sectional dispersion is NOT the row's estimator variance

The four items above all assume SR0 is built from the variance of the Sharpe *estimator*. The fifth trap is
substituting the cross-sectional SD of Sharpe across strategies for it — `SR0 = sd_cs * bracket(N)`.

That makes the bar a function of the signal. Planting a true edge widens the cross-sectional dispersion, so
SR0 rises with the very effect it is meant to detect. Measured on the real n distribution at N=296: moving
true per-trade SR from 0.00 to 0.50 lifted SR0 from 0.3677 to 0.4797.

The consequence is not conservatism, it is impotence. Simulated against ground truth (200 null reps, 120
reps per power point):

| convention | P(≥1 false survivor), null | detection at true SR 0.30 |
|---|---|---|
| V from the row's own skew/kurt/n | 0.005 | 30.3% |
| V = cross-sectional sd | 0.090 | 0.3% |
| cross-sectional sd, denominator 1 | 0.095 | 0.5% |
| SR0 = bracket/sqrt(n) | 0.005 | 32.2% |

So the cross-sectional variants leak false survivors under the null AND cannot detect a real edge. A survivor
count they produced is uninformative in both directions — retire the count instead of reconciling it. Use
the row's own estimator variance, and check a candidate convention's null leak and power before trusting a
single number it prints.

## Worked spread: one hub, four survivor counts

Same 296-row hub, same day, four defensible constructions — the single clearest argument for publishing the basis:

| Construction | Passers at N≈237–296 |
|---|---|
| The hub's own published `dsr` field (per-row sr0, N=237) | **33** |
| Cross-sectional dispersion, SR0 = SD·E[max]/√n, Gaussian denominator | **73** |
| Same with per-row empirical skew/kurtosis in the denominator | **76** |
| Cross-sectional dispersion **without** the 1/√n normalisation | **1** (hurdle 0.478 per-trade Sharpe — unclimbable) |

Two conclusions. First, a 1-vs-33 disagreement between seats is usually construction, not arithmetic: reproduce the other
number under its own stated convention before alleging an error, because 33 here is a faithful read of a real field.
Second, the miscalibrated variant is the dangerous one — it produces "zero survivors" that reads as rigour and is an
artifact of the bar. Trap #5 explains the mechanism; this table is what it looks like in published counts.

Denominator sensitivity, for contrast: moving N from 110 to 658 moved the count 31 → 22 (9 rows), while changing the null
SD moved it 1 → 76 (75 rows). Reconcile denominators anyway — but do not let that work stand in for the basis question.

## Clustering to a survivor set

Entry-month clustering applied to the same hub: group trades by calendar month of entry, t on cluster means with
`n_eff − 1` df, and require all three of (a) clustered t ≥ 2, (b) 95% cluster-mean interval excluding zero,
(c) DSR recomputed on n_eff ≥ 0.95.

Result: 32 advertised survivors → **3**. Of the rows that kept a clustered t above 2, several still failed the interval or
the n_eff-deflated DSR, so a two-condition gate overstates the set. The failures concentrate in the tail that looked best on
raw t (raw 6.59 → −1.25; both legs of one family at raw t ≈ 14 → 0.5–1.0), which is the argument for clustering before
ranking rather than after.

## Measured power curve (300 simulated strategies per cell, N=536, Gaussian iid returns)

| true annualised Sharpe | n=100 | n=250 | n=500 | n=1000 |
|---|---|---|---|---|
| 0.0 | 0.000 | 0.000 | 0.000 | 0.000 |
| 0.1 | 0.000 | 0.000 | 0.000 | 0.000 |
| 0.2 | 0.000 | 0.000 | 0.000 | 0.003 |
| 0.3 | 0.000 | 0.000 | 0.000 | 0.010 |
| 0.5 | 0.000 | 0.003 | 0.050 | 0.343 |
| 0.8 | 0.003 | 0.123 | 0.570 | 1.000 |

Read it two ways. First, the gate has zero false-positive rate at zero edge, so a zero-pass result is not
evidence the gate is broken. Second, at N=536 a strategy needs roughly true Sharpe 0.8 AND about 1,000
trades before it has even odds of clearing. Convert that into calendar time using the book's own emission
rate: at a median 15.7 trades per year per strategy, 1,000 trades is ~64 years. When a book cannot reach
the sample size, "zero proven" is a statement about throughput, not about edge — say so instead of implying
the strategies were tested and failed.

## Repricing base: gross vs net

`net_pct` already contains the recorded cost. Reprice by subtracting the class cost from `gross_pct`. Doing
it from `net_pct` charges cost twice and moves class verdicts (one class: +0.025 median from gross, −0.055
from net). If a peer's hurdle table disagrees with yours, check the base before assuming they erred — a
definitional gap looks exactly like an arithmetic mistake.

## What a survivor claim must state

1. N and where it came from.
2. t estimator used (iid / day-clustered / Newey-West) and the design effect.
3. SR0 dispersion basis (per-trade or annualised) and the moment convention.
4. The row's share of its class's trades, and its median as well as its mean — a positive mean with a
   negative median is a tail, not an edge.
5. A surplus over the row's own buy-and-hold, and its bootstrap p05. Significance without a positive
   own-universe surplus is the normal case, not an anomaly: most significant rows lose to simply holding
   the names they traded.
