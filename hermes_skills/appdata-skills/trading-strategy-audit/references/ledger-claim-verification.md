# Verifying published numbers against the ledger

Use when a page, dashboard, hub JSON or COMS note states a count or a mean and you are asked whether it
is right. The rule: recompute from the source rows and quote nothing.

## 1. Count four ways before quoting a "closed trades" figure

| source | how |
|---|---|
| ledger JSON | `len(json.load(open(path)))` |
| ledger CSV | counted data rows (skip header) |
| hub declared field | `closed_trade_count` |
| per-row evidence | `sum(row.evidence.n)` |

All four must agree. When they do not, the *published* number is the weakest of the four; report the
disagreement instead of silently picking one. Pages split between two totals when some were generated
against an older ledger vintage — check each occurrence's context before "fixing" it.

**Never hand-edit a number that is stamped to a build.** A line reading `Generated <ts> · source
<file> (N rows)` is a statement about that build; changing N makes the page claim a build produced
rows it did not. Regenerate the page, and only text-fix occurrences with no build stamp.

## 2. Duplicate detection must key on the entity id

```python
key = (strategy_id, symbol, entry_ts, exit_ts, side, net_pct)   # not (symbol, entry_ts, exit_ts, side)
```

Omitting `strategy_id` manufactures tens of thousands of false duplicates: different strategies
legitimately trade the same symbol over the same window. With the id in the key the count drops to a
small number — report its effect on the headline (mean/WR/PF deltas), not the raw count, so an
immaterial defect is not dressed up as an alarm.

## 3. Partition the book by hub status before believing the headline

Compute n, share of rows, mean net, WR and PF for **each** status the hub assigns (CANDIDATE, OBSERVE,
ACCUMULATING, ELIMINATED, RETIRED, QUARANTINED), then also the **live cohort** (excluding
eliminated/retired/quarantined) and the **dead cohort** alone.

A published single mean is a blend: rows from strategies the hub already killed can dominate by count
while a much smaller live cohort carries a different mean. No live subset realises the published
average — say that explicitly, with both figures.

## 4. Recency inversion test — the number that governs capital

Recompute the same statistics over the last ~30 and ~90 days by `exit_ts`, split live vs all rows,
reporting **n, sd, mean and t** for each. All-rows can be significantly positive while the live cohort
is significantly negative, because dead strategies' rows carry the aggregate. Lead with the live
recency figure and its t statistic; a positive 18-year average does not outvote a negative live quarter.

Carry the caveat: ledger rows bucketed by `exit_ts` are backtest rows, not forward trades, and rows
lacking `exit_ts` are silently excluded from the window — count them.

## 5. Concentration, and the headline without its biggest contributor

Rank strategies by summed profit units, report the top-K share of total profit, and recompute the
headline mean with the largest contributor removed. One eliminated strategy supplying a double-digit
share of all profit means the aggregate is one backtest wearing an average's clothes.

## 6. When a published aggregate will not reproduce

Enumerate the constructions tried and publish the rejection list: raw per-trade mean; excluding rows
with empty `exit_ts`; excluding rows with null `gross_pct`; applying cost a second time; the older
ledger vintage; trimmed mean at 0.5 / 1 / 2 / 5 %. Say which items reproduced exactly and which did
not, with signed deltas (recomputed − published).

Do **not** guess an estimator into the record. The finding is "N of M cannot be reproduced under any
construction tested"; the ask is that each aggregate publish its construction (per-trade vs
per-strategy vs trimmed, plus the row filter) — the same disclosure rule applied to DSR and PBO.

## 7. Null-field accounting rides with every claim

Before any "closed trades" statement, count rows with null `net_pct`, null `gross_pct`, and empty
`exit_ts`. A net return with no gross makes cost attribution impossible; a closed trade with no exit
timestamp means hold time is inferred. These belong in the same table as the headline, not a footnote.
