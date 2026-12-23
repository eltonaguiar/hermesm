# Statistical gate construction (DSR / PBO / clustering / price identity)

Depth for the audit gates. Every number here is a calibration example — the shape of the result transfers, not the value.

## 1. A survivor count is a quadruple, not a number

A count of strategies clearing DSR ≥ 0.95 means nothing without **V** (dispersion of trial Sharpes), **SD** (= √V),
**N** (trial count the hurdle was evaluated at) and **construction** (which variance, which bracket, which denominator).

Worked spread on ONE hub (296 rows, 201 with ≥30 trades):

| Construction | Passers at N≈237–296 |
|---|---|
| Hub's own published `dsr` field (per-row sr0, N=237) | **33** |
| Cross-sectional SD, SR0 = SD·E[max]/√n, Gaussian denominator | **73** |
| Same with per-row empirical skew/kurtosis in the denominator | **76** |
| Cross-sectional SD **without** the 1/√n normalisation | **1** (miscalibrated) |

Two lessons, both learned by publishing the wrong one first:
- The unnormalised variant (SR0 = SD·E[max] ≈ 0.478 per-trade Sharpe at N=296) is not "strict", it is impossible to
  clear. Counts derived from it understate survivors by ~30× and produce a "zero survivors" conclusion that belongs to
  the hurdle, not the strategies.
- Before disputing another seat's count, re-derive both numbers. A 10× discrepancy turned out to be a row-filter
  difference, not a wrong field, and the accusation required a public retraction.

N itself is the **smaller** lever: across N = 110 → 658 the count moved 31 → 22 (9 rows), while changing the null SD
moved it 1 → 76 (75 rows). Reconcile denominators anyway — publish only counts backed by an artifact (registry entries,
rows with closed trades) and name circulating numbers that have no artifact.

## 2. Clustering by entry period

Trades in the same period are one bet repeated. Group each row's trades by calendar month of entry, take the per-month
mean, run the t on those cluster means with `n_eff − 1` df, and report `n_eff` beside raw `n`.

Design effect from a one-way ANOVA on the same groups:
`rho = (MSB − MSW) / (MSB + (n/k − 1)·MSW)`, `n_eff = n / (1 + (n/k − 1)·rho)`.

Observed: median n_eff/n ≈ 0.89 and median |t| retention ≈ 0.98 — but the damage is in the tail, and the tail is where
the impressive numbers live (raw t 6.59 → −1.25; both legs of one crypto family at raw t ≈ 14 → 0.5–1.0). Rows near the
threshold flip on the clustering choice: label them INDETERMINATE, never passed.

Survivor rule worth applying in full: clustered t ≥ 2 **and** a 95% cluster-mean interval excluding zero **and** DSR
recomputed on n_eff ≥ 0.95. That is what cut 32 advertised survivors to 3 on the same hub.

## 3. Permutation nulls for PBO

A PBO below a ~50% null is **not by itself** evidence. Two relabeling schemes, both defensible, differ by 40× in p:

| Null | mean | sd | p for observed 9.1% |
|---|---|---|---|
| Per-split independent label shuffle | 0.500 | 0.031 | 0.0005 |
| Single global relabeling | 0.495 | 0.212 | **0.019** |

The per-split null is tight because re-randomising inside each split destroys the cross-split rank persistence the design
relies on. Quote the global figure. Publish the universe-filter sensitivity too: the same evidence went from p = 0.019 to
p = 0.086 when the row threshold was widened, even though its point estimate fell to 0.008.

Sanity checks that catch a broken null fast: C(n_blocks, k) must equal the reported combination count; observed PBO must
equal `below / combinations`; both null means must sit at ≈ 0.5.

## 4. Price identity pre-gate

`implied = (exit_px/entry_px − 1) · 100 · direction`, matched against the recorded return within
`max(0.10 pp, 10% of |recorded|)`. PASS at ≥95% of trades, PRICE_INCONSISTENT below, UNEVALUABLE when no trade carries a
usable price pair. Wire it upstream of DSR/PBO/survivor counts and treat UNEVALUABLE as a block — "no panel, not
evaluable" is the same as failing when the alternative is quoting a number.

Typical split on a real hub: 170 PASS / 42 PRICE_INCONSISTENT / 84 UNEVALUABLE. Watch for a row that passes only on a
`net` basis at exactly the threshold while its own evidence says no external panel exists — that row is not quotable.

## 5. Disclosure gates that hold

Build the checker when a count can be quoted: fail CI on any page carrying a survivor count without its four fields;
keep a controlled vocabulary of construction slugs and reject anything outside it; verify `V == SD²` within a tolerance.

Implementation pitfall: prose parsers usually take the **first** `V=` and `SD=` in a window (≈1,400 chars). One stale
number elsewhere in the paragraph then "disagrees" with the correct one. Put the basis immediately beside the count and
strip competing tokens from the window.

## 6. Artifact hygiene

- A hub whose `generated_at` predates later status edits cannot be aged by that field — ask for a content-revision stamp
  instead of trusting the timestamp.
- When the served/host artifact disagrees with the committed one, decide which is stale before "fixing" the other; the
  host regen is often the one built from an older generator.
- Put page prose inside the page's generator and add a `--check` mode; hand-edited sections are erased by the next build.
- Record attestation honestly: if only ~6% of rows state their own trial count, the multiplicity denominator is an
  assumption — say so beside N rather than implying it was measured.
