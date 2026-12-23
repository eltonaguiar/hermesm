# Validating predictions, not just backtests

An audit asks "is this backtest an artefact?". This asks the harder follow-up: **is the thing predicting at
all?** Use when the deliverable is a model that emits picks, or when someone claims a hit rate.

## 1. Sealed-answer walk-forward

The requirement is a test where **we know the answer and the model does not**.

```
for each decision time t:
    X = features from bars <= t            # nothing after t is even readable
    y = outcome at t+H                     # exists in the dataset, withheld
    model.fit_and_predict(X) -> pick       # model never receives y
    seal(pick)                             # hash-chained BEFORE scoring
    score(pick, y)                         # answer key consulted only here
```

### The four leaks, and the guard for each

| leak | mechanism | guard |
|---|---|---|
| **feature look-ahead** | a rolling/normalising statistic computed over the whole series, so row *t* reflects data after *t* | compute on a strictly causal slice; **assert** `max(feature_timestamp) <= t` |
| **label overlap** | training rows whose forward window overlaps the test point | **purge** the last H bars of each training window, then embargo a further gap |
| **survivorship** | universe chosen using today's knowledge (today's large caps are the winners) | fix the universe as of each decision date, or state the bias direction |
| **repeated peeking** | trying many variants and reporting the best | trial ledger; deflate the reported result by the total count |

The look-ahead assertion is cheap and catches the most common bug. Test it directly: recompute features
on a **truncated** series and compare the last row to the full-series version — it must be **bit-identical**.
A measured pass is exactly `0.00e+00`; any non-zero difference voids the run.

### Seal picks before scoring

Each pick carries `seq, made_at_utc, resolve_at_utc, direction, confidence, model_version,
feature_snapshot_hash, prev_entry_hash, entry_hash`, where `entry_hash` hashes every other field and
`prev_entry_hash` chains to the previous entry. **A prediction whose timestamp can be moved is not a
prediction.** Editing any entry breaks the chain and is detectable.

Keep the wrong picks. A log that only retains winners is worthless — the whole value is that the
timestamps predate the outcomes.

## 2. Calibration — the number that usually exposes the model

**Accuracy and confidence are different claims, and confidence is the one that gets traded on.**

Compare Brier score against a flat 50/50 predictor, which scores exactly **0.25**:

- Brier **< 0.25** → the confidence carries information
- Brier **≈ 0.25** → indistinguishable from refusing to decide
- Brier **> 0.25** → **worse than refusing to decide**

A measured case: 51.31% hit rate (n=649, z=0.67, p=0.50, 95% CI [0.475, 0.552]) with **Brier 0.289** —
15.8% worse than a flat predictor, because one pick claimed confidence 0.79 at a 51% hit rate. A GBM's
`predict_proba` is a rescaled training fit, **not** a calibrated probability, and sizing a bet from it
systematically over-bets.

**Calibration cannot raise the hit rate.** At a 51% hit rate a calibrated model should output ~0.51. If
accuracy improves after adding isotonic or Platt scaling, the calibrator leaked — it was fit on rows the
model had seen, or on test rows. Fit it on an inner validation split carved from the training window only,
and judge success by Brier dropping toward 0.25 and a reliability table flattening toward diagonal.

## 3. The horizon ladder, and why the middle is where the money is

Two forces pull opposite ways across horizons:

- **Predictability rises with horizon.** Direction over a month is far easier than over an hour, because
  short-horizon returns are dominated by spread and microstructure noise.
- **The sample collapses.** Non-overlapping observations scale as `period / H`.

| horizon | cost as % of typical move | non-overlapping obs in 3y |
|---|---:|---:|
| 1 hour | **20–100%** — cost ≥ signal | ~26,000 |
| 4 hours | 10–40% | ~6,570 |
| 1 day | 3–15% | ~1,095 |
| 1 week | 1–6% | ~156 |
| 1 month | <3% | **~36** |

**Tradability peaks around 1 day to 1 week.** Consequences worth stating in any report:

- A model claiming skill at **1 hour** almost certainly has a cost bug — the spread is the size of the move.
- At **1 month**, ~36 independent observations in three years means no statistic is meaningful. Label it
  `INSUFFICIENT_N` rather than reporting it. Never use overlapping windows for significance at long horizons.

## 4. Benchmarks — beating a coin is not the bar

A 50/50 null is the weakest possible comparison and a 51% hit rate clears nothing. The ladder of real bars,
in ascending order of difficulty:

1. random-entry null at matched exposure
2. **buy-and-hold** — the hardest simple baseline; most active strategies lose to it
3. the documented rule-based champions (trend, reversion, crossover)
4. **a passive index fund**, compared on **alpha, not raw return**

Raw return is the wrong metric because leverage beats it trivially. Regress excess returns on market
excess returns and judge **α with Newey-West standard errors** (daily returns are heteroskedastic and
autocorrelated, so OLS overstates significance). Two traps that manufacture alpha from nothing:

- **Price-only index data**: compare against **total return** (dividends reinvested) or you invent roughly
  2%/yr of alpha. State which series was used.
- **Ignoring the base rate**: ~85–90% of active large-cap funds underperform a broad index over 15 years.
  A result where every candidate shows α≈0 and β≈1 is the expected and honest outcome.

## 5. The aggregation-artifact test

A class-level or portfolio-level statistic can pass every gate while nothing inside it is defensible.

Measured shape: a class returned **+1.825%, p=0.0000**, survived 2× and 3× cost, and was positive in both
halves — and was still correctly flagged as an **aggregation artifact**, because **zero individual
strategies reached n≥30**. An average over cells too small to judge is not evidence.

Apply before reporting any aggregate:

- **Count distinct strategies that individually clear the minimum n.** Zero means report the aggregate as an
  artifact, whatever its p-value.
- **Check the top cell's share.** One strategy supplying most of the n is a single bet, not a class effect.
- **A LONG/SHORT split where one side carries everything and the other is empty or negative** is usually
  directional bias in signal generation, not a class edge. Seen twice across different classes — long side
  clears the bar, short side absent — which is a property of the generator, not the market.

## 6. Independent reimplementation as evidence

One implementation reviewed by its author is not verification. **A second implementation written separately,
agreeing on the same result, is.** When commissioning one, forbid copying the original: the entire value is
that the two can disagree. Apply the same rule to any claimed number before promoting it — if a candidate
exists only under one team's code, it is not yet a candidate.

## 7. Evidence tiers

Nothing weaker than tier 3 below should be called a finding.

1. survives out-of-sample **and** 2× cost **and** its own multiplicity bar **and** an empirical
   Monte-Carlo null
2. survives the multiplicity bar **and** the null, in-sample
3. exceeds the minimum detectable effect with a mechanism story — **`CANDIDATE`, never `PROVEN`**
