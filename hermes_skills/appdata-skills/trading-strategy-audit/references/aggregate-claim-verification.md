# Verifying published aggregate claims against the raw ledger

Every published mean, class table, gate verdict or dashboard headline is a claim about the ledger. Reproduce it
from the rows before you argue about it. The failure mode this prevents is arguing with a number instead of
recomputing it — and, worse, publishing a "correction" that is itself a measurement bug.

## 1. Reproduce the headline before anything else

Recompute from the ledger: `n`, mean net, win rate, profit factor, and the exclusion arithmetic the publisher
states. Two outcomes are equally useful:

- it reproduces exactly (measured: WR 50.76%, PF 1.589 both matched to the published 3 significant figures) — say
  so plainly, because a verified headline is what makes the rest of the audit credible;
- it does not — and then you have a bounded defect, not an opinion.

Check the publisher's own arithmetic closes: total − excluded − duplicates should equal the denominator handed to
WR/PF. Measured example where it closed (15,950 − 6,156 − 127 = 9,667) and a separate "valid" count that did
**not** (9,152 vs 9,667, 515 rows unexplained by any field). Two counts of "valid" differing without a reason is a
finding on its own.

Also recompute a summary block against the rows the same file ships. Measured: a "big movers" panel advertised
+1,389,503% while no row in any shipped pick list exceeded +42.7%, and the ledger's own maximum was +1,318%. A
value above the ledger maximum cannot come from the ledger — that is a proof, not a suspicion.

## 2. Class means: test a construction grid, then stop

A class table is reproducible only if you can name the row filter and the aggregation. Try a small grid and report
**which constructions match how many classes**:

| axis | variants |
|---|---|
| field | net vs gross |
| aggregation | per-trade mean vs equal-weight of per-strategy means |
| rows | all vs valid (has exit ts) vs n>=30 per strategy vs status filters |
| shape | raw mean vs trimmed (0.5/1/2/5%) vs winsorised |

Measured: exact 4-decimal agreement on 5 of 10 classes proved the block came from *this* ledger with *this* field;
a 0.7-11bps shortfall on the other 5 survived all 16 constructions tried. That is the right place to stop: publish
the bounded defect ("same source, class-specific route, none of N constructions reproduces it") and ask for the
construction, rather than inventing a mechanism. Ruling out mechanisms is part of the deliverable: shortfall/marginal
cost ratios that are not constant rule out a second cost application; a dividend story is ruled out if the
non-dividend classes are also short.

## 3. PBO / CSCV: rebuild it from the matrix, do not read the JSON

The artifact ships a matrix; the `pbo` scalar is a claim about it. Rebuild:

1. hash the matrix file and compare with the declared `matrix.sha256`;
2. split the block dimension into S contiguous blocks and enumerate all `C(S, S/2)` in/out splits (S=8 -> 70);
3. per split, pick the in-sample argmax, then take that config's out-of-sample mean and compare to the OOS median;
4. `pbo = fraction of splits where the selected config ranks below the OOS median`;
5. compare your `selected_by_split` list with the artifact's, and your scalar with its `pbo`.

Measured: the rebuild reproduced `selected_by_split` **identically** (38/23/6/3 across four configs) and pbo 0/70,
so the artifact was sound. A matching rebuild is what licenses the two caveats below; a non-matching one is the
finding.

### Caveat A — one unit system per matrix

Check the benchmark rows' support before believing the selection. Measured: nine `BH-*` rows carried **annual**
returns parked in a single January cell (0.0 in 131 of 143 blocks) while strategies carried monthly means (0.0 in
45%). With a zero-fill convention for idle months, any in-sample window containing that January block selects the
benchmark outright — 61 of 70 splits. The pbo then measures unit mismatch, not strategy quality. Benchmarks belong
in the pool only on the same frequency as the strategies.

### Caveat B — say what "above the median" means

PBO ≈ 0 does not mean the candidates are good; it means the in-sample winner stayed above the OOS median. Report
that median. Measured: median OOS mean +0.07..+0.19 with 68% of configs positive, selected config 0.96-22.29
(~40x the median) — a real persistence result at block level, and still compatible with "1 of 21 claims passes".
Always pair the pbo with the gate's own pass count and the reason a passer was rejected: measured net result was
pbo 0.000, claims 21, passing 1, and that one quarantined at 92.5% price reproduction against a 95% rule — zero
promotable. Neither number alone tells that story.

Also state the exclusion rule that built the pool (e.g. rows with <12 dated trades dropped: 77 of 296). It silently
removes short-history strategies from the comparison.

## 4. Mixture and survival: a headline mean is not a book

Partition the same rows by the strategy's **current status** and report each cohort's n and mean. Measured: 61% of
a headline's trades came from strategies the hub had itself ELIMINATED (+0.30pp/trade, PF 1.21) while OBSERVE and
CANDIDATE held 24% (+2.8/+3.1pp) — so no live subset earned the published +1.01pp.

Then add two concentrate checks:

- **recency inversion** — recompute over exit-date windows (30/90d) for the live cohort only. Measured: live rows
  were materially negative (t -2.57 at 90d, -3.25 at 30d) while all-rows was positive, i.e. the dead cohort was
  carrying the recent aggregate;
- **profit concentration** — top-strategy and top-8 share of total profit, and the mean with the largest
  contributor removed. Measured: one ELIMINATED strategy supplied 13.5% of all profit; removing it moved the
  headline 1.0088% -> 0.9100%.

Publish three means (all rows / live cohort / live last-90d) instead of one. They can differ by more than 2pp per
trade **and by sign**.

## 5. Extreme-value census (cheap, catches the impossible rows)

Report min, median, p99.9, max and the count of rows beyond |100%|, |500%|, |1,000%|. Then inspect every row past
the plausible bound by hand: each one is either a real event, a formula artifact, or an unverifiable row, and the
three need different treatment (see `control-battery.md` step 9 for the zero-crossing formula case). Measured
shape: 100 rows beyond |100%|, 3 beyond |500%|, 1 beyond |1,000%|, and the two most extreme negatives were both
formula artifacts on negative prices.

## 6. Publishing rules that follow from the above

- Quote the construction beside every mean you publish (V/N/aggregation/row filter), the same rule already enforced
  for DSR and PBO. An unreproducible number with no construction is unfalsifiable.
- When your own earlier verdict was wrong, supersede it in place in the artifact (mark the old claim SUPERSEDED and
  why) rather than deleting the record.
- Never hand-edit a stale stamp or a stale count on a generated page: regenerate from the generator, or the next
  regen reintroduces the defect.
