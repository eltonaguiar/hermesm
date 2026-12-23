# Measurement integrity before any statistical test

Every correction in this skill (deflated Sharpe, Bonferroni, bootstrap, walk-forward) assumes
**independent observations**. If that assumption is broken, the corrections do not weaken a false
claim — they confirm it. Run these checks in this order, before computing a single t-statistic.

## Order of operations

```
quality flags -> bound outliers -> deduplicate to the observation unit
-> degeneracy guard -> null-calibrated threshold -> cost gate -> out-of-sample
```

Reversing any pair wastes the work above it. A correction applied to a contaminated series makes
the artifact look validated rather than removing it.

---

## 1. Pseudo-replication: rows are not observations

A record that is re-emitted on every scan while a position/file/session is open means `COUNT(*)`
counts re-emissions. Sample size is the *distinct* unit, not the row.

**Detect before anything else:**

```sql
SELECT COUNT(*) AS rows_,
       COUNT(DISTINCT symbol, direction, DATE(closed_at)) AS units,
       ROUND(COUNT(*)/COUNT(DISTINCT symbol, direction, DATE(closed_at)), 1) AS rows_per_unit
FROM t
GROUP BY asset_class
```

Observed ratios of 5-18x are normal in scan-log-backed datasets. A ratio of 17 turned a t=14.3 into
t=1.79, and a t=26.7 into t=1.89.

**Collapse:** `GROUP BY entity, direction, DATE(closed_at)` taking `AVG(metric)` per unit.

### Collapsing is necessary but NOT sufficient

Dedup predicts `t_expected = t_rows / sqrt(rows_per_unit)`. If the observed unit-level t is *still*
lower than that, residual variance inflation remains (units overlap in time and co-move on the same
day). Quantify it:

```python
inflation = (t_expected / t_observed) ** 2      # residual variance inflation
effective_n = n_units / inflation               # the real sample size
```

Worked case: 9,463 rows / 534 day-units = 17.7x. `t_rows 14.3 / sqrt(17.7) = 3.40` predicted;
observed 1.79. Inflation 3.6x, **effective n = 148, not 534.** Reporting 534 as the sample size
overstates precision by sqrt(3.6) = 1.9x even after dedup.

So: publish the effective n, not the unit count, and never the row count.

---

## 2. Quality flags exist — find them before trusting means

Tables that accumulate from automated pipelines usually carry `clean_status`, `is_banned`,
`is_stale`, `is_demoted`, `dedup_hash`, `reverse_split_affected` and similar. Reports frequently
query the metric column and ignore all of them.

**Always start with the flag population:**

```sql
SELECT clean_status, COUNT(*) FROM t GROUP BY clean_status ORDER BY 2 DESC
```

A 35% non-clean share is not unusual. Honouring it moved a reported 7:1 win/loss payoff ratio to
1.35:1 — the entire headline was the filter.

**Flags are not a substitute for a bound.** Outliers can be unflagged: 359 rows averaging +3,905%
carried 89% of total P&L, and only 126 of them were flagged. Apply the quality flag AND an
absolute bound (`ABS(metric) <= k`) together, and report both exclusion counts.

---

## 3. Degeneracy guard: implausibly high is a defect, not a discovery

Reject any stratum where:

- win rate is exactly 0% or exactly 100%
- standard deviation is below ~1 percentage point on n > 50
- `|t| > 50`

**Mechanism:** a 99.9% win rate at 0.80% dispersion is not a trading record — it is a resolver
writing one outcome into every row. The variance is manufactured, so the t-statistic is enormous
precisely *because* the signal is fake. Treating a very high |t| as evidence is the inversion that
lets artifacts survive every filter.

Symmetry matters: 0% win rates are as suspicious as 100%. Both appear in real datasets
(`win 0.0 sd 3.79`, `win 100.0 sd 0.74`).

**Win-rate ceiling.** Real directional strategies rarely exceed ~70-75% win rate. A ceiling of 80%
on n > 50 removed exactly the seven strata that were all either 100% win or a single per-symbol
model family — and left the survivors sitting at 51-71%, which is what a genuine signal looks like.

**Effect size:** applying the guard to one class collapsed 10,079 rows to 144 (98.6% artifact) and
made an entire asset class unmeasurable rather than merely weak. That is a finding, not a bug —
report "not measurable" instead of a number.

---

## 4. Null-calibrate the threshold; do not assume it

Bonferroni assumes a known count of independent trials. The actual search is usually far larger than
what was reported (one system published 17 comparisons while holding 3,518 source|class|strategy
combinations). Measure the null instead:

1. Extract the unit-level dataset once.
2. Shuffle the label->return mapping (keep the return distribution identical).
3. Recompute **max-t across all candidates**.
4. Repeat 500-1000x. The 95th/99th percentile of that max-t distribution is your threshold.
5. Report the empirical p-value as the fraction of null runs whose max-t >= the observed max-t.

The resulting thresholds are often non-uniform in a way Bonferroni cannot express — e.g. 5.1-6.2 at
n=5-9, 3.3-4.1 at n=10-29, 2.8-4.6 at n>=30. A flat Bonferroni value is simultaneously too lax
where the pipeline makes most of its claims and too strict where its evidence is strongest.

### Pitfall: a per-unit t is invariant to date permutation

A t-statistic computed per unit does **not change** when you shuffle dates, so a date-shuffle null
built on it measures nothing. Derive a genuinely sensitive statistic (day-clustered mean, sign-flip,
block bootstrap) or drop the arm. Reporting a null you know is degenerate is worse than reporting
fewer arms.

### Null tests separate fabrication from inflation

A useful split the null makes visible:

- Did the pipeline *invent* its best result? (real max-t inside the null -> yes)
- Did it invent most of its *claims*? (real max-t clears at large n, but most candidates rest on
  1-3 observations -> yes)

Check how many candidates have a trivially small unit count. Finding that 54% of candidates had
exactly one unit-day, and that 4 of 6 significance survivors rested on 1-3 days, explained more than
the headline p-value did.

---

## 5. Look-ahead hidden in the categorical column

A column named `strategy` can contain post-hoc labels. `regime_mild_bear`, `regime_strong_bear`
and similar are **market-regime labels applied to trades that already happened** — they cannot be
known at entry, so ranking by them is look-ahead.

**Test:** can the value be known at the moment of entry? If not, it is a cohort label, not a
strategy. Report it separately as a regime cohort and exclude it from strategy attribution.

Also check for null/empty categorical values being silently dropped by `GROUP BY`. A class whose
entire `strategy` column is NULL becomes "no strategies found" when the truth is "one unlabelled
bucket". Count NULL and empty separately.

---

## 6. What external evidence says about validation

Two findings worth carrying because they bound what correction can achieve:

- **Deflation corrects the search, not the measurement.** A deliberately leaky oracle reporting a
  Sharpe of 35 passes deflated Sharpe AND probability-of-backtest-overfitting completely, because
  both deflate for multiplicity while the series is contaminated with information. This is why
  pseudo-replication must be fixed at write time (a schema constraint on the unit of observation),
  not inferred at report time.
- **A rigorous robustness score can have no forward predictive power.** A composite of DSR + PBO +
  SPA + minimum-track-record-length, calibrated on ~359k backtests, separated signal from luck in
  synthetic data at AUROC 0.989 but showed `rho = 0.013, p = 0.40` against future returns on real
  data. Validation is a filter that removes survivors; it cannot create one.

Corollary for reporting: when history is short and the effective n is small, the honest output is
"insufficient evidence", not a ranked list. That is a publishable result.
