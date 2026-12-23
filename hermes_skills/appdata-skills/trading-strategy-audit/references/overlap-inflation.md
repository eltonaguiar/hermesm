# Overlap inflation: t-stats on non-overlapping trades

A strategy that opens a new position every day while holding 21 days runs ~20 positions at once. Each
trade is a near-copy of its neighbours, so the pooled t-stat measures one bet repeated, not twenty
independent ones. Always publish the non-overlapping t beside the pooled one.

## Procedure

1. Load the canonical trade list once (schema: `strategy_id, symbol, side, entry_ts, exit_ts, net_pct,
gross_pct, cost_bps_rt, exit_reason, hold_days, entry_px, exit_px, lev`).
2. Per strategy, sort trades by `entry_ts` ASC and apply the greedy filter: accept a trade only when
   `entry_ts >= <exit_ts of the last accepted trade>`. That is the standard non-overlap selection and it is
deterministic — no fitting, no seed.
3. Report per strategy: `n_overlap`, `n_nonoverlap`, `overlap_ratio = n_overlap / n_nonoverlap`,
   `mean_net_pct` on both sets, `t_all`, `t_nonoverlap` where `t = mean / (sd / sqrt(n))` over the
   respective subset.
4. Publish both the per-strategy table and the top-10 by `t_nonoverlap` (with n beside every t — a t
   without its n is unauditable).
5. State the collapse count as the headline: "N strategies carry t_all > 2, only M keep t_nonoverlap > 2"
is the finding; the ranked list is supporting detail.

## Anchors for sanity-checking your implementation

Fixed-hold crypto trend rules on a daily entry clock show the shape clearly and make a good regression
test for the filter: a 21-day-hold rule with ~1,859 pooled trades collapses to ~127 non-overlapping ones
(ratio ~14.6) and its t falls from ~14.5 to ~2.7; the 100-day variant goes from ~14.1 to ~3.3 at ratio
~14.1. If your run reproduces those magnitudes, the filter is right. If your `n_nonoverlap` equals
`n_overlap` on a rule that trades daily while holding weeks, the sort key or the comparison is wrong.

## Pitfalls

- **Do not treat the non-overlapping t as the final word.** It removes overlap inflation only; it does not
  cluster by entry date, correct for costs, or account for selection across the family. Pair it with a
  clustered / block-bootstrap SE before calling an edge real.
- **Means move too, not just t.** The surviving subset is not a random sample of the trades — the
  non-overlapping mean can be materially higher or lower (observed 6.70% -> 4.83% on the 21-day rule), so
  quote both means rather than reusing the pooled mean under the smaller n.
- **Greedy selection depends on tie-breaking.** Two trades sharing an `entry_ts` order arbitrarily under a
  plain sort; sort by `(entry_ts, exit_ts)` so the run is reproducible.
- **Rows with unparseable `net_pct` or missing timestamps must be dropped and counted**, not silently
  coerced to 0 — a zero enters both the mean and the sd and moves the t in the flattering direction when
  the rule's losers are the malformed rows.
