# Joining the displayed set to the scored set, and stating a number

For dashboards and pick feeds that show one population and grade another. `control-battery.md` proves an
edge exists; this file is about the join that decides whether the shown items are gradeable at all, and how
to report the result so it cannot be read as agreement.

## State the construction with every number

V (what is measured), N (how many observations), and construction (weighting, costs, test) travel with the
number or the number means nothing:

- V = the per-trade field being aggregated (e.g. `pnl_pct` per closed trade);
- N = resolved rows, plus the number of distinct emitters and how many have n ≥ 30;
- construction = one observation per trade, equal weight, no compounding, costs in or out;
- test = `t = mean / (sd/√n)` against zero, two-sided.

## A mean without a test is an anecdote with a decimal point

Always quote n, the mean, and |t| **against a multiplicity-corrected threshold**. Testing k sources at
α=0.05 puts the bar at |t| ≈ 2.58 for k=5, not 1.96; state which k you corrected over.

Observations overlap (same symbol, same hours), so effective N is below the row count and is usually
unknown. Report the halved-N sensitivity beside the headline: a t of −4.36 becomes −3.08 at half the
effective sample, and a claim that survives that is a claim worth making.

## A flat class is not a safe class

n in the hundreds with |t| < 0.3 is a **precise** result: indistinguishable from zero. Reported without
that framing, a neutral mean reads as "fine". Zero before costs is negative after them, so state it as
"exactly zero, gross of costs" rather than "roughly break-even".

Same for the reverse error: a win rate above 50 % on a small n is a coin flip that landed well, not an
edge. Check the t before promoting a source to "the good one".

## Check whether the cost field exists before calling a figure gross

A net-of-cost field that is populated on **0 of N rows** means every published number is gross. Verify
count of non-null, not presence of the key — a schema field with no values is a plan, not a measurement.

## Join the displayed pool to the scored book by source

Do this before describing any feed as a track record. Two numbers decide the story:

- distinct sources in the active/displayed pool vs in the resolved/closed book;
- share of displayed rows whose source has **any** resolved history.

A measured example: 85 sources displayed, 19 resolved, overlap 18 — **81.7 % of displayed rows came from
sources with zero resolved picks**, and the two sources producing 85 % of the closed book held 1.6 % of
the displayed rows. The display and the evidence were different populations, not different views of one.

Consequences to state plainly:

- "Does the output reach the page?" and "can its value be established?" are different questions with
different answers (yes / for 18.3 % of rows).
- The useful action is usually **making the displayed emitters resolve**, not pruning the display. 67
  sources emitted and never closed; a source that never resolves cannot contribute a track record.
- The displayed set rotates between builds among unscored emitters, which is why "what is shown" and
  "what the book says" never meet.

## Provenance labels must be written by the producer

A payload label that only appears in *consumer* code cannot be traced back to the code that wrote the row.
Check both spellings: a producer writing `source_system = "inverse_loser_mutation"` while the ingest layer
relabels it `inverse_mutations` (and one downstream branch keys on the singular) means a join by name fails
silently. Emit the label at write time in one place, or the join is guesswork.

## Per-row display is not evidence of per-row quality

For every displayed item, state the emitting source's closed n and |t|. A pick from a source with no
resolved history is a hypothesis, not a position; a pick from a source with t < −2.58 is a warning the
page is printing as a recommendation.
