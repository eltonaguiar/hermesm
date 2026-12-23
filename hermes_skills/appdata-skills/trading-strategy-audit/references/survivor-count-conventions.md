# Survivor counts, gates and the conventions that move them

Read this before publishing any "N strategies survive" number, or before correcting someone else's.
The measured lesson: on ONE 296-row hub the same question answered four ways gave **33, 73, 76 and 1**
passers. Nobody was doing wrong arithmetic. The count is a function of construction, so a bare count is
not a finding.

## 1. A deflated-Sharpe (DSR) count must ship four fields

Print `V`, `SD`, `N` and `construction` beside every survivor count, or do not print the count.

- `V` = dispersion of trial Sharpes; `SD` = sqrt(V). They must satisfy V = SD^2; a gate should refuse a
  pair that disagrees by more than ~5%.
- `N` = the trial count the hurdle was charged against. It is an **assumption**, not a record — expect
  most rows to have no attested provenance, and say what share is attested.
- `construction` = one of: row-variance (each row keeps its own published hurdle), cross-sectional
  (one spread across rows), cross-sectional-denom1, bracket-over-sqrt-n. Use a controlled vocabulary and
  make the checker enforce it, or every seat invents a synonym.

## 2. The null standard deviation is the lever, not N

Measured on the same hub: moving N from 110 to 658 (a six-fold change) moved the survivor count by
**9 rows**; changing the null SD definition moved it by **75 rows**. Debates about "which N is right"
are usually aimed at the smaller lever.

- For a per-trade Sharpe estimate over n trades the sampling sd is `1/sqrt(n)`, so
  `SR0 = E[max(N)] / sqrt(n)` with `E[max(N)] = (1-g)*Phi^-1(1-1/N) + g*Phi^-1(1-1/(N*e))`, g = 0.5772.
- Dividing the **cross-sectional** spread by sqrt(n) understates the hurdle and inflates passers ~70x.
- Multiplying the cross-sectional spread by E[max] **without** normalising treats the observed spread of
  submitted strategies as if it were a null distribution. At n=300 that gives SR0 ~ 0.48 per-trade
  Sharpe — a bar nothing clears. It reads as rigorous and produces "0 survivors" from any data.
- Before quoting a hurdle, ask what per-trade Sharpe it implies. If the answer is unattainable, the
  hurdle is miscalibrated, not strict.

## 3. Deflated Sharpe power is tiny at small n

Simulate it rather than asserting it: at N=296, sr=0.20, power is ~0.85% at n=100, ~14% at n=300 and
~96% at n=1000, with a zero-edge false-positive rate near 0%. Consequence: a DSR fail at n=100 carries
almost no information about edge — say "did not reject", never "no edge found".

## 4. Cluster the t-statistic by entry period

Trades are not independent: a strategy firing 40 times in one month is one bet repeated. Recipe:

1. Group trades by calendar month of entry; take the per-month mean.
2. `t_clustered` = one-sample t on the cluster means with df = k-1 (k = number of months).
3. `n_eff` = k. For a design effect, run a one-way ANOVA on the same groups and use
   `n_eff = n / (1 + (m-1)*rho)`; report `n_eff/n`.
4. Report both t's and both n's side by side, labelled.

Measured cost: the median row loses ~11% of n and ~2% of t, but the tail collapses — raw t 6.6 -> clustered
-1.25 at rho=0.46; raw t 14.5 -> 0.56 for a family whose returns arrive in a handful of months. 18% of
raw-t passers failed; 20% of promoted rows failed. Boundary rows (k of 20-30) must read INDETERMINATE,
not passed.

An independent implementation should reproduce the clustered t to within ~0.01 for every row; if it
cannot, the two seats are computing different things and both must print their row sets.

## 5. Price identity before any significance test

A t-stat computed on a series whose prices do not reproduce its own recorded returns measures the bug.

- `implied = (exit_px/entry_px - 1) * 100 * direction`; a trade matches when
  `|implied - recorded_pct| <= max(0.10 pp, 10% of |recorded_pct|)`.
- A row PASSES at >=95% of trades matching; below that it is PRICE_INCONSISTENT.
- **UNEVALUABLE is not a pass.** No panel means excluded from DSR, PBO and survivor counts.
- Distinguish UNEVALUABLE (has trades, no external panel) from NOT_APPLICABLE (a declared design gate
  with zero trades). Conflating them over-blocks legitimate rows; they must be separate verdicts.
- When a row's returns come from `net_pct` only (no `gross_pct`), the identity test silently includes
  costs — say so, and treat passing at exactly 95.0% as fragile, not passing.
- Watch the phrase "N missing price files". Check whether the trades carry entry/exit prices themselves.
  Frequently the ledger is complete and what is missing is an external panel to cross-check against — a
  different claim, which turns "unverifiable data" into "unverified prices".

## 6. Capital tests: reproduce the stored number before you correct it

When a portfolio test's weight is `1 / avg_concurrent_positions`, the concurrency term drives everything.

- First reproduce the published CAGR exactly with the stored weight. If you can, your model matches and
  a different input is a real disagreement — not your bug.
- Then vary the input. Measured: a claimed correction (3.75 -> 2.45, "CAGR 39.2%") did not reproduce —
  the artifact used 3.47, an independent interval sweep gave 3.353, and even the claimed 2.45 yields 36.6%.
- Compute concurrency as time-weighted area under the open-position count divided by days spanned, and
  check for `concurrency < 1`: that implies weight > 100% of capital, i.e. leverage nobody declared. A
  row that sweeps to 0.013 silently allocates 77x capital and prints a 300% CAGR. Flag those rows rather
  than ranking them.

## 7. Gate design: state both rates

A proposal that names only a false-positive rate is not a gate proposal. Measured baseline on iid returns:
PF >= 1.2 passes ~23% of zero-edge strategies at n=100 and ~10% at n=300 (scale-invariant, so not a units
artifact); one-sided t >= 2.0 fails closed at ~2.4% with real power; two-sided t >= 2.0 passes ~4.9%.
Never mix one- and two-sided numbers in one table.

## 8. Correction discipline

When withdrawing a number, publish the **mechanism** (which term was wrong, what it implied) alongside
the new figure, and keep the superseded construction visible in the artifact. A retraction that only
states the new number invites the same error next week; one that shows the unclimbable hurdle teaches
the reader how to catch it. If a correction changes the digits but not the verdict, say that explicitly —
it is the strongest evidence that the work is reproducible.
