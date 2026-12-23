# Gate constructions: why two honest audits disagree

Read this before quoting or disputing any survivor count. Every rule here was
learned by publishing a number, having it contradicted, and re-deriving.

## A count is meaningless without four fields

Print **V, SD, N, construction** beside every survivor count. Enforce it with a
checker, not a convention: a regex that finds the count and refuses to pass when
any of the four is missing (or when V != SD^2 beyond ~5%) catches real defects,
including on pages you wrote yourself. Keep the allowed `construction` values to
a fixed vocabulary and reject anything outside it.

## The same hub can yield 1, 33, 73 or 76 survivors

Four defensible-looking constructions of one 296-row hub:

| construction | passers |
|---|---|
| hub's own published `dsr` field (per-row sr0) | 33 |
| cross-sectional SD with `SR0 = SD*E[max]/sqrt(n)` | 73 |
| same, empirical skew/kurtosis in the denominator | 76 |
| `SR0 = SD*E[max]` (no 1/sqrt(n)) | 1 |

Before calling another seat's number wrong, ask which construction it used.
Disagreement is usually an unstated convention, not an arithmetic error.

## The null SD must come from sampling theory, not from the submissions

`SR0 = SD_cross_sectional * E[max(N)]` treats the observed spread of *submitted*
strategy Sharpes as if it were a null distribution. It produces a hurdle around
0.48 per-trade Sharpe, which nothing can clear, so the audit reports "zero
survivors" as a property of the hurdle rather than of the strategies.

Use `SR0 = E[max(N)] / sqrt(n)`. Sanity check: the median published `sr0` across
rows should land near that value for a typical row, not 2-3x above it.

## N is the smaller lever

Sweep N over every value that circulates before debating which one is right.
Measured: N from 110 to 658 moved a count 31 -> 22 (9 rows); changing the null-sd
definition moved it 1 -> 76 (75 rows). Spend the effort on the SD.

When several N values circulate, publish the one backed by an artifact and say
what defines it; list the undefined ones as circulating-without-a-source.

## UNEVALUABLE is not a pass

A pre-gate that cannot evaluate a row must exclude it, not wave it through:

- price identity: `(exit_px/entry_px - 1) * 100 * direction` vs the recorded pct
  return, tolerance `max(0.10 pp, 10%)`; PASS at >=95% of trades, else
  PRICE_INCONSISTENT; no usable price pair at all -> UNEVALUABLE.
- on a real hub this split roughly 170 PASS / 42 PRICE_INCONSISTENT / 84
  UNEVALUABLE. The 84 are not survivors.
- an absent artifact is a blocker. "No panel for this symbol" is a finding, not
  a pass, and it must be reported as such wherever the row is quoted.

## Cluster t by entry month

Raw t treats trades as independent draws; entries cluster, so the standard error
is understated by roughly sqrt(overlap). Recompute on entry-month cluster means
with k-1 df and report n_eff = cluster count. Measured on a real hub: 14-18% of
raw-t passers lose their pass, and the worst cases collapse hard (raw t 6.6 ->
clustered -1.3 where rho ~0.45; two same-family rows at raw t ~14 fell to ~0.5
and ~1.0). Keep the raw t beside it, labelled.

## PBO: calibrate the null, and report both relabelings

A PBO of ~10% means nothing against a 5% cutoff you invented; the null for "no
edge" is ~50%. And the p-value depends on the permutation scheme:

- per-split relabeling gives a tight null (sd ~0.03) and a spectacular p;
- a single global relabeling keeps cross-split structure and is the honest one
  (sd ~0.21). Quote the global p.

Then sweep the eligibility filter: a result that is p=0.019 at 200 rows and
p=0.086 at 222 rows is not decisive, and the point estimate can *fall* while the
p-value rises.

## Gates that do not work, with the measurement to prove it

- **Profit factor thresholds**: PF >= 1.2 passes ~23% of zero-edge strategies at
  n=100 and ~10% at n=300. It is a ratio of sums whose null sits far from 1 at
  small n. Keep it as a diagnostic, never a qualifier.
- **DSR at large N as a discovery gate**: power ~0.85% against a true 0.20
  per-trade Sharpe at n=100 (14% at n=300). Report power beside the pass rate; a
  gate that never fires is blind, not conservative.
- **A gate proposal that names only one of {false-positive rate, power}**: reject
  it on that basis alone. A strong model given every number still chose the blind
  gate by quoting the attractive one.

## Inspect the ledger's own metadata before trusting any pooled statistic

- tier split: a "106,781-trade" book can be 99.99% backtest with ~12 forward
  trades; pooled statistics are then backtest statistics. Emit a `tier` per trade
  and never let a missing tier default silently to BACKTEST.
- leverage: if `lev` appears on ~4% of trades and all of them belong to one
  strategy, 295 of 296 rows cannot be tested against a levered/unlevered
  envelope, yet their returns are compared to unlevered benchmarks.
- trial provenance: if only ~6% of rows attest how many variants they tried, the
  multiplicity denominator is an assumption. Never default an unattested row to
  1; carry `null` + `unknown` and print the attested share beside N.

## Verifying a delegated artifact

Re-derive one headline number with your own implementation and publish the match
rate (e.g. "195 of 195 rows within 0.01"). Accepting a worker's summary is not
verification, and re-reading the same artifact is not a second implementation.
When the re-derivation changes the conclusion, publish the correction rather than
quietly restating the number; and when a reviewer's objection turns out to be
right about the digits but wrong about the mechanism, say both.

## Publishing maths that a generator owns

Hand-edited sections of a generated page are erased by the next regeneration.
Put the prose inside the generator (as template text) so it survives, and add a
`--check` mode that fails when the committed page is not the exact render of its
JSON. Verify with the check, not by eyeballing the HTML.
