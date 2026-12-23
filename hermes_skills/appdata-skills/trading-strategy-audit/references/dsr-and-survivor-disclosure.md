# Survivor counts, DSR construction, and what "unverifiable" means

Use when any audit produces a number of the form "N strategies clear the deflated-Sharpe
hurdle". These are the rules that decide whether that number is comparable to another seat's,
and the calibration tests that catch a miscalibrated hurdle before it is published.

## A survivor count is not publishable without its basis

Every published count must carry the four fields beside the number:

| Field | Meaning |
|---|---|
| **V** | dispersion of trial Sharpes that sets the hurdle (a variance) |
| **SD** | the same dispersion as a standard deviation; `V = SD²` within tolerance |
| **N** | the trial count the hurdle was evaluated at |
| **construction** | which variance, which bracket, which denominator |

Measured on one real 296-row hub: **33 / 73 / 76 / 1** passers at N=296 under four defensible
constructions of the *same data*. A count with no basis is a claim about a file, not about the
book. Enforce it in code (a `require_basis()` that raises, plus a page checker in CI), because a
gate that only lives in prose is bypassed by the next builder.

## The normalisation test: would a real edge clear your own hurdle?

Deflated Sharpe for iid returns:

```
SR0 = SD * E[max(N)] / sqrt(n)          # correct: SD over sqrt(n) is the null s.d.
SR0 = SD * E[max(N)]                    # WRONG: treats observed dispersion as the null
```

The unnormalised form is the common error and it is silent: on the same hub it produced
`SR0 ≈ 0.478` as a *per-trade* Sharpe at n=296 — a bar nothing can clear — which reported **1**
passer where the correct construction reported **33**.

Calibration check, run before publishing any DSR number: take a plausible true edge
(e.g. 0.20 per-trade Sharpe) and ask what fraction of strategies with that edge clear the hurdle.
If the answer is ~0% at every sample size, the hurdle is miscalibrated, not strict. Also sanity-check
the false-positive rate at zero edge: the correct construction gives ~0% at N=296, which is far
stricter than the nominal 5% and is itself worth stating.

## Power numbers worth remembering

- Profit factor ≥ 1.2 passes **~23%** of zero-edge strategies at n=100 and **~10%** at n=300. It
  is a ratio of sums whose null sits far from 1 at small n; retire it as a promotion gate and keep
  it as a diagnostic.
- DSR at N=296 has **<1% power** against a true 0.20 per-trade Sharpe at n=100, ~14% at n=300, and
  ~96% at n=1,000. A "no survivors" result at small n is a statement about the test, not the book.
- A t-statistic at n≥300 (t≥2.0 one-sided) keeps ~1% false positives and ~91% power at sr=0.20 and
  is the defensible front gate; state both its false-positive rate *and* its power, always.

## State the clustering convention or the t is not quotable

Trades overlap: a strategy that fires daily with 21-day holds is one bet repeated. Two corrections
are common and they disagree by 3-5×:

- **Overlap-adjusted n_eff** (n divided by the overlap factor): produced t = 2.71 on a row where
- **entry-month cluster means** (k = 112, ρ = 0.64, n_eff = 169): produced t = 0.56.

Same trades, similar effective samples, wildly different t. Publish both, or neither. Also note
that a hub can carry `n_clusters == n` and `design_effect == 1.0` while publishing a
cluster-adjusted `t` — those three fields cannot all be true, and it is worth checking.

## Price identity: present prices are not verified prices

Recompute `implied = (exit_px/entry_px - 1) * 100 * direction` and compare with the recorded
`gross_pct` (tolerance: `max(0.10 pp, 10%)`). Two different failures hide under "missing prices":

- **Row has no price pair** → not testable, genuinely missing data.
- **Row has prices but no external panel** → the row is *unverified*, not unpriced. Measured on one
  hub: all 211 trades carried entry and exit prices, while only 44 (20.85%) had a panel — and that
  44 was exactly one year of a six-year record, so every price-identity statistic described one
  calendar year rather than the strategy. Say "no external panel", never "missing price files".

A gate should distinguish three outcomes, not two: PASS, PRICE_INCONSISTENT, and **NOT_APPLICABLE**
for a declared design gate with no trades (which is not the same as UNEVALUABLE, and neither counts
as a pass).

## "Unverifiable" is a third verdict, not a soft fail

When a strategy has no ledger rows, no closed round trips and no entry dates, the honest label is
**UNVERIFIED**, and the statistics are NOT COMPUTABLE rather than failed. Measured: a strategy that
survived a beta-exclusion screen had **0 rows in three separate ledgers** (29.6 / 37.8 / 10.9 MB
scanned) and only 3 open same-day legs. Calling that "failed" invents a measurement; calling it
"passed" invents a track record. The book it belongs to is then *unevidenced*, not smaller.

## BEATS_BENCHMARK is not an edge verdict

A hub field named `BEATS_BENCHMARK` usually means "beat SPY (or BTC) buy-and-hold", not "beat the
universe it trades". Re-benchmarking against the strategy's own universe flips verdicts: a momentum
row at +79pp/yr vs BTC collapsed to +27pp vs an equal-weight buy-and-hold of its own six majors;
a three-name row that "beat SPY by +13pp" **destroyed 11.4 pp/yr** against simply holding those
three names. A margin smaller than the spread across plausible benchmarks (measured ~5.5 pp) cannot
establish skill at any horizon — quote the margin and the benchmark, never the verdict word.

## The benchmark is chosen by the strategy's SEMANTICS — and the DSR gate runs on excess vs that benchmark

A delta-neutral carry book (spot long + perp short) has no directional exposure: its carry PnL is
funding income net of fees, so the alternative when the signal is off is CASH. Gate its DSR on
excess-vs-CASH; benchmarking it against buy-and-hold of the underlying is a category error, and a
zero DSR vs buy-hold is informational only — recorded, never a kill trigger. State in the
pre-registration which benchmark is the gate and which is informational, before computing. Also
verify the collateral assumption before crediting any hidden yield: where margin collateral earns no
interest and the other leg is fully deployed, the cash-excess benchmark already captures the
opportunity cost — do not add a phantom APY to the return stream.

## PBO: report the conservative null and its sensitivity

PBO's null under no edge is **~50%**, not 5%, so "below 50%" is not by itself evidence. Two nulls
are available and they differ by an order of magnitude in p:

- per-split label shuffle → tight null (sd ~0.03), p ≈ 0.0005
- **global relabeling** → sd ~0.21, p ≈ 0.019 (quote this one; the per-split null destroys
  cross-split rank persistence the design relies on)

Then check universe sensitivity: widening the ranked set (rows_min 30 → 10) lowered the observed
PBO from 0.091 to 0.008 yet **raised** p from 0.019 to 0.086 — the null's spread grew faster than
the effect. A conclusion that flips on the universe filter belongs in the report, not the appendix.

## Provenance: the trial count is the largest lever

DSR power at n=100 moves from 6.8% (N=20) to 0.7% (N=296). If rows do not state how many variants
were tried, the denominator is an assumption. Add `variants_tried` + `variants_tried_source`
(declared / inferred / unknown), default to `unknown` (never 1), and print the attested share beside
N. Measured on one hub: **14 of 237 rows (5.9%)** attested — i.e. 94% of the deflation burden rested
on an unstated assumption.

## Reconciling sibling artifacts that disagree

Two files can describe the same rows and disagree on status because one of them **recomputes** from
its own ledger and cannot see a quarantine/price-identity gate. Measured: exactly the four
quarantined rows differed, and the export showed them as OBSERVE/ACCUMULATING/ELIMINATED, so a row
withheld for bad prices looked like a low-ranked one.

Fix with a reconciler that stamps only the gated status, leaves every other field untouched,
records the ledger value it overrode, rewrites the counts block, and ships a `--check` that exits
non-zero — then wire `--check` into CI **and** update the page pills that quote those counts
(a page can keep advertising `OBSERVE: 92` after the data says 91, and the render gate will catch
it only if the check runs).
