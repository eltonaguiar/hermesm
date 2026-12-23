# Multiplicity and artefact traps in edge research

Named failure modes that each manufacture a false "edge", with the detection and the fix. Every
one of these has produced a confident wrong answer at least once.

## 1. The MDE / t-statistic circularity

`MDE = 2 * SE` and `t = delta / SE`, so **`|delta| > MDE` and `|t| > 2` are the same condition.**
A gate written as "exceeds BOTH the MDE and |t|>2" is one gate stated twice, and it makes the
filtering look twice as strict as it is. It will hold in 100% of cells, which is the tell.

- Report ONE of them. If a methodology lists both, one is decorative.
- A real second gate must be a different quantity: out-of-sample sign agreement, cost-adjusted net,
or a null distribution.

## 2. Insufficient history is the most destructive defect, and the easiest to under-rank

It does not weaken a result, it **reverses** it. Adding 6.5x more bars (1000 -> 6,575) produced:
three of five "candidates" flipped sign or collapsed to one third of the effect, and every survivor
fell below the transaction-cost floor.

- Rank data-sufficiency ABOVE statistical corrections when triaging. A short window produces
tight-looking t-stats that are simply wrong, whereas overlap or entry-timing produce inflated ones
that are directionally right.
- Tell: effects that shrink by ~3x and keep the same sign are plausible-but-too-small. Effects that
**flip sign** were noise fitted to a short window.
- An API that caps page size (1000 rows per response) silently truncates any wide date range. Verify
actual bar counts and assert no gaps before trusting any statistic.

## 3. Overlap inflates t only at horizons above one bar

At `H=1` there are no overlapping forward windows, so overlap correction changes essentially nothing
(measured: naive -4.37 vs Newey-West -4.40, i.e. the naive figure was slightly *conservative*).

At `H>1` the inflation is severe — measured **t=6.74 collapsing to 0.92** under a non-overlapping
variant, an 11.5x gap across a 768-cell grid (46/768 clearing on overlapping t, 4/768 on non-overlapping).

- Always report a non-overlapping t alongside the overlapping one when `H>1`.
- Do not attribute a failure to overlap without checking `H`. At `H=1` that explanation is wrong and
sends you to fix a non-problem.

## 4. Entry price: vacuous on contiguous bars, material on gapped ones

Entering at the signal bar's close is an optimistic assumption, but how much it matters depends on
whether the next bar opens where the prior one closed:

- **Contiguous 4h crypto bars** (max close-to-open gap ~1e-3): next-open entry moves t from -4.37 to
  -4.35. Vacuous.
- **Daily equities and FX**, which gap overnight and over weekends: the same change is material.

Test it rather than assuming it in either direction.

## 5. Baseline-correct, or measure the market instead of the pattern

A pattern's raw forward return is uninterpretable without the unconditional forward return over the
same window and symbols. The diagnostic is direction symmetry:

> **If a bullish pattern AND its exact bearish mirror both show positive forward returns, you have
> measured the drift, not the pattern.**

Measured example: `three_white_soldiers` +1.42% and `three_black_crows` +1.04% at the same horizon,
against an unconditional +0.91%. The "edge" was +0.5% and +0.13% respectively, and neither survived cost.

Always compare pattern bars against **non-pattern bars on the same data**, never against zero.

## 6. A class-level average can pass while no member is measurable

An aggregate can clear every significance test and still be untradeable, because the average is taken
over cells too small to be stable individually.

- **Rule: if no strategy in the class reaches `n >= 30`, label the class verdict an aggregation
  artifact, not an edge.** Report the top strategy's share explicitly; a "top share 0.0%" means the
  class average is over fragments.
- This is the same trap as a peer's single candidate at `t=2.33` inside a 200-hypothesis search: real
  in aggregate, unsupported at the level where a position would be placed.

## 7. A reproduced gross magnitude is not a confirmation

Matching someone else's number is the weakest form of replication, because drift and regime can supply
the magnitude on their own. Measured: an independent reimplementation produced GLD Bollinger returns of
+60 to +187bp against a peer's claimed +65bp — an apparent confirmation — and then collapsed to +75bp
with `t=0.83` out of sample, confined to a single instrument during a secular bull.

Replication requires, in order: same sign, same magnitude, **out of sample**, at the same cost tier.
Gross magnitude alone is a coincidence candidate.

## 8. Absurd t-stats are artefacts, and the direction reveals which

FX daily candlestick patterns produced `t = 46` and `t = -44`. A statistic that large is a bug report,
not a discovery. The signature:

> **The effect points OPPOSITE to the pattern's classical meaning.**

A hammer is a bullish reversal; if it "predicts" down with `t=-44`, the statistic is measuring where the
close sits inside the bar's range, not the pattern. Confirm with a decile sweep of close position
(measured: d0 -> d9 went +0.507% -> -0.543%, fully explaining the effect).

Any `|t| > 10` on daily price data should be treated as a construction error until proven otherwise.

## 9. Untestable is a distinct verdict from unprofitable

Some classes cannot be measured at all, and saying so is more useful than a marginal result:

- **Penny stocks**: halts, gaps and fat tails inflate the standard error until nothing is resolvable,
  *and* 100bp+ spreads are independently lethal. Zero of 60 cells cleared the bar. The finding is
  "untestable", not "no edge".
- **Mutual funds**: forward-priced NAV plus T+1 settlement makes close-to-close NAV returns
  unachievable by construction — the backtest measures a trade nobody can place.
- **Futures**: a naive continuous series creates fake gaps at every roll. Verify back-adjustment first
  (if `Adj Close == Close` exactly, it is not adjusted) or the roll artefacts dominate every result.
- **Options**: needs historical chains and implied-vol surfaces; an options edge lives in the vol
  surface and cannot be approximated from the underlying's bars.

## 10. Pool the multiplicity budget across the whole programme

The bar rises materially when every stream is counted together:

| trials | Bonferroni bar (two-sided, alpha=0.05) |
|---:|---:|
| 48 | 3.28 |
| 192 | 3.65 |
| 768 | 3.99 |
| 1,800 | 4.19 |
| 4,184 | **4.38** |

A candidate that clears 3.3 will fail 4.4. A leaderboard of eight asset classes has a winner **by
construction**; the question is whether the lead exceeds what that many comparisons produce from noise.
Count classes, patterns, horizons, directions, entry conventions and variants — not just "the number
of patterns".

## 10b. The multiplicity penalty counts the WHOLE estate's trials, not this candidate's grid

Individual multiplicity (a candidate's own grid: assets × horizons × fee models) understates the bar. The
gate uses the full estate count — every hypothesis any agent has run (N ~ 45-60 on a mature estate) — as
the deflation N, so a candidate that passes at N=4 must be re-evaluated at the estate N. Expect most
candidates to fall: at N=60 the expected-maximum-Sharpe null is far higher than at N=4.

**Correlated instruments inside one candidate are not independent trials.** Compute the effective count
`N_eff ≈ N / (1 + (N−1)·ρ̄)` from the mean pairwise correlation: 4 symbols at ρ̄=0.53 behave like ~1.4
independent trials. Report N_eff beside the raw symbol count and penalise by it.

## 11. Statistically real and economically collectable are different claims

Equities produced short-horizon mean reversion with `t = -11.2` and a net of +20 to +45bp. Spreads are
25-50bp. The effect is real and uncollectable.

Before promoting anything, state the edge in bp next to the cost in bp. A result that is significant and
smaller than the spread is a **finding about the market**, not a strategy.

Cost tiers worth reporting for every candidate: 6bp (optimistic), 25bp (typical), 50bp (stress).
A candidate that flips sign at 50bp is not tradable.

## 12. Capacity versus signal — the one test that separates the two diagnoses

When a model or rule underperforms, there are two possible causes and they demand opposite responses:

> **Vary the training window (e.g. 150 / 300 / 500).**
> If performance **rises** with window size, the failure is **capacity** — more data helps.
> If it is **flat**, the failure is **signal** — no amount of data helps.

Run this before commissioning any data-acquisition work. It is one parameter sweep and it decides
whether the next month should be spent collecting history or abandoning the hypothesis.

## 13. Class imbalance masquerading as skill

Report the predicted-class split. A model predicting UP 90% of the time in a rising market scores ~51%
without any skill at all — it has learned the drift prior. Compare against a majority-class baseline,
not against 50%.

## 14. Calibration is a separate gate from accuracy, and Brier is the metric

A gradient-boosted classifier's `predict_proba` is **not a calibrated probability** on a low-signal
directional task. Measured: 0.79 stated confidence at a 51.3% hit rate — 28 points overconfident, and a
Brier score **worse than a flat 50/50 predictor** (0.289 vs 0.250).

- Report **Brier score and a reliability table**, not accuracy. A model that always says 50% scores
  0.25 and beats an overconfident one that is right slightly more often.
- Calibration **cannot improve the hit rate** — it makes the confidence number honest so it can size a
  position. If calibration appears to raise accuracy, there is leakage.
- Fit the calibrator (isotonic / Platt) on an inner validation split carved from the **training** window
  only, never on test rows.

## 15. Prediction without cheating: the sealed-answer harness

To make a claim that a model "would have predicted" something, the outcome must exist but be
unreadable at decision time:

```
for each decision time t:
    X = features from bars <= t only     # nothing after t is readable
    y = outcome at t+H                   # exists, withheld
    model.fit_and_predict(X) -> pick
    seal(pick, hash-chained)             # fixed BEFORE scoring
    score(pick, y)                       # answer key consulted only here
```

Four guards, each independently testable:

| leak | guard |
|---|---|
| feature look-ahead | recompute features on a truncated series; last row must be **bit-identical** |
| label overlap | purge the last `H` bars from training, then embargo |
| survivorship | fix the universe per decision date, or state the bias direction |
| repeated peeking | trial ledger; deflate the reported result by the count |

The bit-identical assertion is the cheapest high-value check in the whole pipeline: it catches
full-sample normalisation, centred rolling windows and future-looking joins in one line.

**Hash-chain the picks before scoring** (`prev_entry_hash` -> `entry_hash`). A prediction whose
timestamp can be moved is not a prediction, and a log that keeps only winners is worthless.

## 16. A "DSR" that passes more rows at a larger trial count is PSR

Deflated Sharpe requires `SR0* = sqrt(V) * E[max Z_N]` (V = cross-sectional variance of the
candidates' Sharpes, N = trials). If the implementation sets `SR0 = 0` and uses N only in the
numerator (`sqrt(N-1)`), it computes the **Probabilistic** Sharpe Ratio, not the deflated one.

> **Label test: under a true deflation, raising N can only lower the pass count. If a "DSR"
> passes *more* rows at the larger N, it is PSR wearing the wrong name.**

- Inspect the methodology block for `SR_benchmark`/`SR0` and for a `sqrt(V)` term; their absence
  settles it without recomputing anything.
- Re-run the same candidates at class N, 46, 100, 1000. A monotone-declining pass set is deflated;
  an increasing one is not. Observed: a report claiming "12 survivors, deployable YES" was PSR and
  collapsed to 8/164 at class N, 1 at N=46, 0 at N>=100 under the real deflation.
- Withdraw a published "deployable" verdict in place when the method is wrong — do not let the
  stronger claim stand because a weaker one is still defensible.
