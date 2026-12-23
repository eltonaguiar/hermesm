# Ledger cross-checks: recompute the book, never quote the page

Use when auditing published performance of a trading/prediction repo. Fetch the canonical ledger and
recompute; quoting a page, note or dashboard number re-propagates whatever error it carries.

## 1. Establish the count before analysing anything

Four-way agreement is the test, not one witness:

- `len(all_trades.json)`
- data rows in `trade_log.csv`
- the hub's declared `closed_trade_count`
- Σ per-row `evidence.n`

All four equal ⇒ canonical, and any page disagreeing is stale. A delta of a few rows means you are
comparing **vintages**, not estimators: canonical data often lives in a subdirectory (`docs/strategy_hub/`)
while a local checkout still has an older copy at the old path. Resolve the real path with the
contents/tree API before reporting a discrepancy.

**Never hand-edit build-stamped numbers on a page.** `Generated <ts> · source trade_log.csv (N rows)` is a
snapshot; substituting the current N makes the page claim a build produced rows it did not. Those need
*regeneration* by their generator. Only unstamped occurrences are safe to text-fix, and the audit report
should say which is which rather than leaving a mass edit pending.

## 2. Partition by current status before believing any mean

The whole-book mean is a **mixture**. Rows belonging to strategies the hub has since eliminated usually
dominate volume (measured: 61% of trades at +0.30%/trade, PF 1.21) while the surviving cohort carries the
good numbers. Publish three means, never one:

| cohort | question it answers |
|---|---|
| all rows | what the artifact says today |
| live (status ∉ ELIMINATED/RETIRED/QUARANTINED) | what the current book would have earned |
| live, last 90 d by exit date | what it is earning now |

## 3. Recency inversion is the number that matters

Bucket by `exit_ts`, compute `t = mean / (sd/√n)`. It is common for the live cohort to be significantly
**negative** (t ≈ −3 over 30–90 days) while the all-rows aggregate is significantly **positive**, because
eliminated strategies' recent rows carry it. State n and state the caveat: ledger rows bucketed by exit
date are backtest rows, not forward trades. Rows with an empty `exit_ts` fall out of every window — count
them and say so.

## 4. Concentration belongs beside the mean

Rank strategies by Σ `net_pct`. One strategy (often one already eliminated) can supply >10% of total profit;
removing it moves the headline by ~0.1 pp, and the top 8 can be ~50%. A mean published without its
concentration is one backtest wearing an average's clothes.

## 5. Dedupe keys must include the strategy

`(symbol, entry, exit, side)` yields tens of thousands of "duplicates" because different strategies
legitimately trade the same instrument over the same window. Include `strategy_id` (and the return) to get
true duplicates. Then report sensitivity: if removing them moves the mean by <0.01 pp, say the headline is
robust — do not leave a duplicate count as an unexplained alarm, and do not report a duplicate count you
have not re-derived with the corrected key.

## 6. Data-quality counts that change how a table reads

Cheap and high-signal, always report: rows with `net_pct` but **null `gross_pct`** (cost attribution
impossible for them) and rows that count as closed with an **empty `exit_ts`** (hold time inferred, not
measured). Both are silent in a headline mean and both are common.

## 7. When a published table does not reproduce, publish the gap — never a guess

Test constructions in order and record every result: raw per-trade mean; filtered subsets (non-empty exit,
non-null gross); cost applied twice; the older ledger vintage; trimmed/winsorised at several levels;
equal-weight-per-strategy vs per-trade. If none reproduces a subset of the published figures, report which
rows diverge, the direction and size of the delta, and the constructions already excluded — then ask that
the construction be published beside the number, the same rule already enforced for DSR/PBO. Inventing an
estimator to close the gap is how a false explanation enters an audit trail.

## Deliverable shape

One JSON artifact per pass under `docs/review_<date>/`, with `canonical` (the four-way counts), `by_status`,
`live_vs_dead`, `recency` (n, mean, sd, t, PF, WR per window), `concentration`, `duplicates` with its
sensitivity, and `constructions_tested_and_rejected`. Verify it parses before citing it.
