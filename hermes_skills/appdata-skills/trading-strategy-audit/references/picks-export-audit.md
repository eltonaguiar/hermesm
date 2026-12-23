# Auditing an exported picks file

## When to use

Someone hands you the dashboard's own CSV exports (`active_picks`, `closed_picks`, `all_picks`) and asks whether the book is profitable, which class is winning, or why a strategy looks good on the site. This is the fastest path from "the dashboard says +X%" to a defensible verdict — and the most common place a struggling system looks better than it is.

The governing idea: **an export is evidence about the resolver and the labelling code, not about the strategy.** Every number below is downstream of how exits were recorded. Audit the resolver's output before you audit the edge.

Do this before quoting any win rate, PF or PnL, and before accepting a "best asset class" claim.

## Step 0 — shape and provenance

```python
import pandas as pd
a = pd.read_csv(all_csv); c = pd.read_csv(closed_csv); v = pd.read_csv(active_csv)
print(len(a), len(c), len(v))
print(a['Type'].value_counts(), a['Status'].value_counts())
```

Confirm `closed + active == all`, and that the class/strategy columns are populated. A closed file that is 95% one asset class and 80% one strategy is not a portfolio result — it is one bet, and every class-level table below is noise for the other rows.

## Step 1 — composition

Group closed picks by asset class: n, share, win rate, mean, **median**, PF, total. Do the same for strategy and timeframe.

- Classes with `n < 30` cannot support a conclusion. Say so instead of ranking them.
- A single strategy at >70% of a class means the class result *is* that strategy.

## Step 2 — distribution shape (mean lies first)

**Mean positive with a negative median is the signature of an outlier-carried book.** Report both. If the median trade loses, most trades lose and a handful of winners carry the total — which the concentration step then quantifies.

## Step 3 — cost grid and breakeven (the decisive test)

Recompute the whole book at several round-trip costs and print avg, PF, total:

| cost | interpretation |
|---|---|
| 0.05% | near-frictionless / maker-only |
| 0.10% | liquid large-cap equity, or one side of a crypto taker fee |
| 0.15–0.20% | realistic retail crypto round trip |
| 0.30% | illiquid / high-spread |

**Breakeven ≈ the gross average PnL per trade.** If breakeven sits below the realistic round-trip cost for that instrument, the book is not tradeable regardless of how the equity curve looks. State the breakeven number explicitly; it is more persuasive than any Sharpe.

Crypto taker fees alone are 0.05–0.10% *per side*, so a gross average under ~0.20% is on the cliff. If the export has **no fee/cost/slippage column**, every PnL is gross and proof steps covering friction cannot be evaluated at all — that is itself a finding.

## Step 4 — concentration

Sort winners descending and report the top 5/10/25/50 sum as a share of net total.

- top-50 summing to **>100% of net** means everything past the 50 best trades loses money collectively.
- Also report net and average *excluding* the top 10 — that is the strategy without its luckiest tail.

## Step 5 — exit mix, and the label trap

Count `Exit Reason`. Typical buckets: `TP_HIT`, `SL_HIT`, `TIME_EXIT`, `FORCE_CLOSED`, `UNKNOWN`. Compare win rate and average per bucket, then recompute PF **excluding the non-bracket bucket**: if that raises PF materially, the excluded bucket is diluting a real edge.

**`FORCE_CLOSED` is a classification, not an action.** It usually means "exit price was farther than the tolerance band from *both* take-profit and stop-loss" — grep the classifier before interpreting it:

```bash
grep -rn "FORCE_CLOSED" --include="*.py" audit_trail/ alpha_engine/ | head
```

The diagnostic that separates its two causes:

| Evidence | Meaning |
|---|---|
| bucket's abs(PnL) median ≈ 0, most values < 0.5% | mark-to-market noise; cosmetic |
| bucket's abs(PnL) median **wider than the bracket-resolved trades'** | the bracket never fired — price ran past TP/SL and something else closed the position |

For the second case, quote both medians (e.g. 3.5% vs 2.0%) — that single comparison shows the stop/target was not enforced, which makes every outcome in the bucket untradeable rather than merely unlucky.

Then check whether the bucket is **recent**: group by entry month and report the force-closed share. A bucket that is absent in early months and 25–40% in the newest month is a live regression, not a legacy artefact. Note that timestamp coverage limits this — see Step 7.

## Step 6 — score monotonicity (cheap, high value)

If the export carries a grade/score/confidence column, group by it and order by PF. A monotone ladder (A > B > C > D) means the scoring layer carries real information and should drive filtering; a flat or inverted ladder means the column is decorative.

Report n per bucket. A top grade at n≈25 is not sizeable on its own, but monotonicity across the full book is not noise.

## Step 7 — integrity checks

Run all of these; each is a one-liner and each changes how much of the book you can analyse:

| Check | Why it matters |
|---|---|
| benchmark column present? | absent ⇒ excess-vs-buy-and-hold cannot be computed |
| fee/slippage/cost column present? | absent ⇒ PnL is gross |
| Entry/Exit timestamp completeness | 85%+ missing kills holding-period, regime and month analysis |
| `Status` vs PnL sign | `WON` with negative PnL, or `LOST` with positive, means labels disagree with outcomes |
| closed rows with PnL == 0 and `Exit Reason=UNKNOWN` | unresolved exits inflate the denominator and dilute every average — exclude them |
| duplicate flag column | cross-system dupes double-count a pick |
| per-pick vs strategy-level metadata | a `Forward Trades` column holding both `3` and `4494` is conflating per-pick counts with strategy totals |
| active age | any open position older than the stated max hold is a resolver gap |

## Step 8 — verdict shape

Lead with the decision, then the arithmetic that forces it:

1. one-line verdict (deployable / not deployable, and the binding constraint)
2. the cost grid and breakeven
3. concentration
4. exit mix + the excluded-bucket recomputation
5. the one column that *does* carry signal
6. integrity gaps, each mapped to the proof step it blocks

Close with an ordered work list, not a list of observations: fix the measurement defect that dominates the outcomes first, then the filters the data supports, then the strategies to quarantine.

## Build it as a script, not chat-side pandas

Write one parameterized analyzer (paths in, text + `--json` out) and commit it with the audit package. Ad-hoc dataframe calls in a transcript cannot be re-run next month against a fresh export, and the numbers cannot be diffed. The script should be the deliverable; the prose is its output.

## Pitfalls

- **Do not quote the dashboard's headline number.** Recompute from the rows; the site's aggregate may include unresolved exits, gross-of-cost PnL, or a different denominator.
- **Do not treat a negative-median, positive-mean book as "working".** That shape is a lottery ticket, and the concentration check usually shows the losers outnumber the edge.
- **Do not call an exit bucket "administrative" without reading the classifier.** The label's tolerance band and where it is applied determine whether the bucket is noise or a broken bracket.
- **Do not compare classes by win rate alone** when n differs by two orders of magnitude; lead with n and PF, and mark small-n classes as unproven.
- **Exclude unresolved-zero rows before averaging**, but report how many you excluded — silent filtering is how denominators drift.
