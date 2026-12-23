# Statistic plausibility checks

Cheap invariants that catch a published statistic which cannot be true. Run these before accepting any
table of `n`, `t`, clusters or significance — they need no oracle, only the data already in the artifact.

## 1. A derived count cannot exceed something observable

For every count you are about to publish, name a quantity in the data it cannot exceed, and assert it.

- **Clusters ≤ distinct dates.** Measured case: 25 rows published `n_clusters = 1` while their trades
  spanned 2 to 361 distinct `entry_date` values (207 dates / 144 months on one 414-trade row; 335 dates
  on another). Because `t` was derived from clusters, every one of those rows carried `t = None`, was
  barred from ranking, and **3,147 trades (~3 % of the board) had no significance statistic**. Fourteen
  of the rows had been ELIMINATED without ever having a `t`.
- The same shape applies to buckets ≤ observations, groups ≤ members, folds ≤ samples.

If a row's `t` is null, dump `n | distinct dates | distinct months | n_clusters | t | t_source` side by
side. The contradiction is visible in that one table, and the `t_source` string usually names it.

## 2. Read the diagnostic string, not just the null

`t_source = "undefined (single entry-date cluster)"` on 32 rows: correct for 7 (n = 1–5, genuinely one
cluster) and factually wrong for 25. A message repeated verbatim across every affected row is a
fingerprint of the branch that produced it — quote it in the finding.

## 3. Quote canonical, not raw — and check which one the artifact publishes

A repo with a canonicalisation pass (dedupe agent copies, drop unpriceable fills) usually records
per-strategy `n_raw`, `n_matched`, `canonical` plus a sentence telling readers which to quote. The
hub table often publishes the **raw** number anyway.

Reconciliation procedure: take the id list from the canonical table, look each up in the published
artifact, and list the ids where the published `n` differs from `canonical`. Measured: differences of
+6 to +33 trades on several bond rows, with an explicit "quote canonical=263" instruction sitting in the
repo and the artifact publishing 293.

When both counts are legitimate, publish both with the reason: `n_raw` (what the ledger holds) and
`n_canonical` (what survives dedupe/pricing), plus which one the verdict used. One number with no
definition is what produces two surfaces that disagree.

## 4. A statistic needs the sample it presumes

`t_iid = -17.89` at `n = 2`, in the same column as real 300-trade statistics. Guard derived statistics
on minimum n (hide, or mark `undefined (n<30)`); otherwise an absurd value is read as a strong result by
anyone scanning the column.

## 5. Two surfaces describing the same row differently is a definition gap, not necessarily a lie

One surface said a row was unpriced (`canonical = 0`, "0 means UNPRICEABLE"); the published row said
100 % priced (`n_priced = 72/72`) with a positive mean. Both were internally correct: the first counted
*matched* trades, the second counted trades carrying a price. The real defect was the clustering above.

Before filing a contradiction, line the definitions up and file the *definition* problem — "two surfaces
use one word for two failures" — rather than accusing either copy of wrong data.

## 6. Status inflation is a symptom, not a verdict

A row that cannot rank because a statistic is missing defaults to the cautious status (`OBSERVE`); a row
that is eliminated may be eliminated on mean/PF alone. Count both directions before concluding the gate
is too strict or too lax: measured mix across the affected set was 14 ELIMINATED, 7 OBSERVE, 3 RETIRED,
1 BLOCKED_ON_DATA. Report the split — "rows cannot rank" and "rows were killed unfairly" are different
claims, and only the first was demonstrated.

## Recompute, don't re-rank silently

After fixing a statistical invariant, publish a before/after table (id, old status, new status, old/new
statistic) and keep the re-ranking out of the same commit as the fix. The point of the fix is to make the
change visible, not to slip a new leaderboard past the reader.
