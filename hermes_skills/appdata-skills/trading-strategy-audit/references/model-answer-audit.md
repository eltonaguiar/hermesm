# Auditing a model-generated proof methodology

When someone hands you a written "how to prove a strategy" document — from a model, a peer agent, or a
prompted panel — the text is a *claim about method*, and it has to clear the same bar as a claim about
results. This file is the checklist for that, in the order that catches the most damage per minute.

## 1. Units and range first — one impossible quantity invalidates the answer

Before reading any threshold, check that each statistic can hold the value being demanded of it.

- **DSR, PSR and PBO are probabilities in [0,1].** A gate of "DSR > 1.5" cannot be met by any strategy, so
the document rejects everything including its own worked example. A process that cannot pass is not
conservative; it is broken.
- **PBO's pass mark is not 0.5.** 0.5 is the point where in-sample selection is no better than a coin flip.
Treating 0.5 as a pass is the same error as no gate at all.
- **Tail ratio `|P95|/|P5|` of a symmetric distribution is ≈1.0**, not 1.5 or 2. A document whose "acceptable"
tail ratio starts at 1.5 has shifted the scale and will fail symmetric strategies while passing nothing it
intended to.
- **A gate defined in absolute terms where the quantity is scale-dependent** ("net Sharpe > 0.75 at 2× cost")
rewards a mediocre strategy that barely decays and fails a strong one that decays more. The relative form
("retains ≥50% of 1× net Sharpe and stays positive") is the one that means something.

When one impossible value appears, **re-derive the rest of the document rather than spot-checking it**. A model
that mislabels a probability as a ratio is also the model that mislabels a crash as a robustness pass. Do not
adopt the thresholds that happen to be right — the document is not a source.

## 2. Model consensus on a number is worth nothing

Measured across six independent answers to the identical question: **no two set the same numeric gate.** DSR
ranged 0.80–0.95, PBO 0.10–0.50, IR 0.30–0.50, break-even 2.0–4.0×, capacity 1×–10× planned AUM.

Consequences, both operational:

- **Gate with a written protocol that carries ONE fixed gate sheet**, and cite it. Never average model
  thresholds, never take the median, never "use the loosest one that still passes our survivor".
- **Source model answers for three things only**: falsifier ideas you had not listed, prose that explains a
  gate to a human, and a lower bound on what other practitioners accept. Never for a threshold, never for a
  sample size, never for a cost assumption.
- **When a model is looser than the protocol, the model is wrong by construction.** State that in the review
  rather than silently preferring your number.

## 3. Citations: verify the TITLE, not the surname

Fabrication hides in the title and the sample window, never in the author names — an invented title is paired
with real researchers, which is why it survives a casual check.

- Search the exact title. Zero results = unusable, full stop; do not soften it to "obscure".
- **Real author, wrong paper** is the most common defect: a genuine name attached to a genuine *different*
  topic. Three examples caught in one review round: a valuation paper cited for trend following; a
  factor-model-testing paper cited for the volatility risk premium; an asymmetric-volatility paper cited for
  mean reversion. Each resolves to a real PDF and supports nothing.
- **Real author, invented title**: a known name plus a plausible-but-nonexistent paper ("<Author> (2017),
  *Volatility Risk Premium*") when their actual paper on that area has a different title and year.
- **Fabricated author sets** exist too — three plausible surnames in the right field order. If the author
  string does not appear in a search alongside the topic, the paper does not exist.
- **Check the sample window against the paper.** A cited window that runs past the published sample is a tell
  that nobody opened the source.

### The structural tells that need no search

- **Two adjacent rows swap two well-known results.** Cross-sectional momentum cited for time-series momentum,
  and a paper *titled* about time-series momentum cited for the cross-sectional row. No one who has read
  either paper produces that; a skimming reader sees seven plausible author-year pairs.
- **Failure modes are generic.** "Regime shifts", "structural breaks", "coupling dissolves during crises" are
  what you write when you do not know the literature. The answers that know it name **"the 2008 carry-trade
  unwind"**, **"2014–2019 whipsaw in choppy regimes"**, **"profit only pre-publication"**. Specificity of the
  failure mode is the cheapest available proxy for whether the source was read.
- **A stated formula violated in the same paragraph as its illustration.** One document gave
  `MinBTL ≈ 2·ln(N)/SR²` and then claimed 45 trials over 5 years yields a noise Sharpe of 1.0; at N=45, Y=5 the
  expected maximum is ≈1.23, and 1.0 would need ≈12 trials (45 trials need 7.6 years). **Quote the rule, not
  the illustration** — illustrations are where arithmetic errors concentrate because nobody re-derives them.

## 4. Power and duration: the arithmetic to recompute

Trade-level requirement: `n = (z_α+z_β)²·(σ/μ)²` (≈7.85 at α=0.05, 80% power).

Forward-duration requirement for a Sharpe, which is where the crude form is wrong:

```
Var(SR_hat) ≈ (1 + SR²/2)/Y   =>   Y = 6.185·(1 + SR²/2)/SR²   (one-sided 5%, 80% power)
```

| True Sharpe | crude `6.185/SR²` | corrected |
|---|---|---|
| 0.5 | 24.7 y | **27.8 y** |
| 0.75 | 11.0 y | **14.1 y** |
| 1.0 | 6.2 y | **9.3 y** |
| 1.5 | 2.8 y | **5.8 y** |
| 2.0 | 1.5 y | **4.6 y** |

**The crude form understates the required duration by ~50% at the Sharpes retail strategies actually have**, so
a document quoting "6 years for a Sharpe of 1" is the optimistic version and every downstream statement built
on it inherits the error. Recompute before repeating, including when the number came from your own earlier work.

Companion bound, useful as a five-second pre-test: `MinBTL ≈ 2·ln(N)/SR²` years. At SR 1.0: N=10 → 4.6 y,
N=100 → 9.2 y, N=1 000 → 13.8 y, N=10 000 → 18.4 y.

**Deflated Sharpe: never interpolate N between two published (N, DSR) points.** N enters through
Φ⁻¹(1−1/N), so a ln-linear interpolation is wrong by tens of percent: between (18, 0.986) and (130, 0.909) it
returns N≈45, while recomputing the formula exactly with the persisted inputs (T=2281, skew 0.758, kurt 13.8,
trial-SR sd 0.0233) gives **N_max = 60.8** at DSR 0.95 (N=45 → 0.962, N=130 → 0.909). Recompute from the
persisted inputs and first reproduce the stored DSR to several decimals (0.99606 vs 0.99605 here) or the
inputs are wrong.

The multiple-testing correction has **two halves**, and models only ever discuss the first: the trial count
(use **M_eff = (Σλ)²/Σλ²**, the participation ratio of the trial correlation matrix, not the raw count) and
the **trial-SR variance**. A variance estimated from near-duplicate configs is understated, which inflates
DSR even at a correct N. Likewise, a PBO computed inside one near-identical family (M_eff ≈1.3–1.4) is rank
noise; PBO is only meaningful on a diverse cross-lane registry.

**For model-written SQL, check identifiers against the real schema before reading the logic** - an invented
column, a PostgreSQL function (`gen_random_uuid()`) in a MySQL schema, or a nested aggregate
(`AVG(POWER((x - AVG(x))/STDDEV(x), 3))`) reads perfectly and fails only at execution.

Corollary that must be said out loud in any plan: **a multi-hour session cannot produce proof**; it produces
plans, draft rankings and construction checks. If a document's protocol implies otherwise, the protocol is
ahead of what its own arithmetic allows.

## 5. Order of gates: data integrity precedes every statistic

A protocol that ranks data integrity first is telling you something true: statistics computed on a
survivor-conditioned universe measure the *data*, not the strategy. The verdict rule to quote —
*"if you cannot certify ≥99% of universe-months as PIT-valid with delisting returns present, stop"* — makes
such a programme **red before any statistic is consulted**, and the empty ranked list becomes the correct
outcome rather than a shortfall of the strategies.

Useful consequence when reviewing a mixed answer: a protocol with integrity-first ordering supersedes any
answer that leads with "DSR ≥ 0.95 and PBO ≤ 0.10" for a universe whose point-in-time status is unverified.

## 6. Provenance of the answer itself

- **A pane's model label is not the model that answered** (see the `ask4ais` skill): record the `answered by`
  line, and never build a per-model comparison out of UI headers.
- **A handed-over file may be an excerpt.** Compare sizes and diff against the authoritative copy before
  auditing: a protocol received at 20 KB was a 50 KB document cut at section 2, so the review covered half the
gates and would have "found" omissions that were simply not in the excerpt.
- **A document that has been handed over twice is a duplicate** — check before re-auditing, then use the second
  read to test the *illustrations* rather than re-reading the prose. That is how the MinBTL contradiction above
  was found.

## 7. What to write in the review

One table per answer: gate | its threshold | the protocol's threshold | verdict (looser / equal / stricter /
impossible). Then the errors worth naming, each with the arithmetic that shows it. Then the items worth
adopting, phrased as gates rather than advice. Then one sentence on what the answer got *right* — a review that
finds nothing good in a document that mostly works is as unreliable as one that finds nothing wrong.
