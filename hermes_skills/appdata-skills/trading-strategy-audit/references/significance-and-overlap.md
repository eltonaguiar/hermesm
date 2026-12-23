# Significance, overlap, and the order of proof

Apply these in order. Each one can void a "winning" strategy before the next stage, and skipping the early
stages is how an inflated t-stat survives into a deck.

## 1. Price identity (cheapest, kills the most claims)

Before any statistics, check that the recorded return is derivable from the recorded prices:

```
implied = side_sign * (exit_px / entry_px - 1) * 100        # side_sign = +1 long, -1 short
pass    = abs(implied - gross_pct) <= max(0.05pp, 0.02 * abs(gross_pct))
```

Report the pass fraction PER STRATEGY, not per book. A strategy at 100% is internally consistent; anything
under ~90% is copying a different series into the return column (price of one leg, spread P&L of another, a
damped benchmark return with no declared transform) and its mean is meaningless until fixed.

Do not generalise a failure across a family. A whole family being "suspect" after one member failed the
identity check is a wrong conclusion: re-test each member. Measured once in a family of three
single-instrument momentum rules, one failed at 6.6% pass while the other two passed 100%.

## 2. Overlap-adjusted significance (the number that actually decides)

Trades with fixed holding windows overlap heavily, so `n` is not the independent sample size and t is inflated
by roughly the square root of the overlap ratio. Always recompute with a greedy non-overlap filter:

```
trades sorted by entry_ts; keep a trade only if entry_ts >= previous kept exit_ts
n_nonoverlap, mean_net, t_nonoverlap  ->  the quotable numbers
overlap_ratio = n_overlapping / n_nonoverlap
```

Report `n_overlap`, `n_nonoverlap`, `overlap_ratio`, `mean_net_pct`, `t_nonoverlap`, and state the minimum
independent sample you will accept (e.g. `n_nonoverlap >= 50`) before calling anything significant.

Measured shape of the trap: a 21-day-hold rule showed t = 14.5 on n = 1,859 trades; non-overlapping it was
n = 127, t = 2.7, overlap ratio 14.6x. The raw t was an artifact of 14x duplicated information. Apply the same
filter to every strategy in the ledger, not just the suspicious one — wherever windows overlap the inflation is
there, so a ranking built on raw t is not a ranking of edges.

## 3. Breadth (why a big t on one symbol is not an edge)

Count distinct instruments and the concurrent-position load: `n_trades * hold_days / calendar_days`. One symbol
with a fixed hold is a single time-series rule, so its "n" is really the number of non-overlapping windows and
the strategy has no cross-sectional breadth. A book built from such rules cannot be diversified by adding more
of them.

## 4. Economic plausibility

Compound the per-trade mean at the observed frequency: `(1 + mean_pct/100)^(365/hold_days) - 1`. Anything in
the high double or triple digits per year on one instrument, unlevered, is a data/timing artifact until proven
otherwise — the usual cause is the signal and the fill sharing a bar. Check for a one-bar lag, then for
look-ahead in the signal window.

## 5. Beta and duplication before you call a book "alpha"

- Exclude the broad-index legs and recompute mean return and excess versus the cash hurdle. Report before /
after side by side with the share of the book that was beta. A book that is majority beta has a headline that
is a disguised market return: exclusion usually does not rescue it, it exposes how little is left.
- **Deduplicate by averaging a symbol's legs, not by keeping the best one.** Keeping the best leg is
optimistically biased and can flatter a symbol by ~2pp; say which rule you used.
- Check the same instrument appearing under multiple strategies, and whether the survivors all belong to one
strategy — concentration that "moved" has not disappeared.

## 6. Evidence exists at trade level, or the strategy is unverifiable

Before ranking a strategy, confirm it has rows in the canonical trade ledger. A strategy that appears in a
picks/tracker file but has zero rows in the trade ledger cannot be audited; "unverifiable" is the finding, and
it is not the same as "thin". Report it plainly rather than carrying its numbers forward.

## Reporting shape

One artifact per stage with the exact numbers and the tolerance used; state pass/fail per strategy; never quote
a t-statistic that has not been overlap-adjusted, and never quote a mean return that has not passed the price
identity check. Gate stays closed (no capital) until identity, overlap, breadth, plausibility and beta have all
been answered in the same artifact set.
