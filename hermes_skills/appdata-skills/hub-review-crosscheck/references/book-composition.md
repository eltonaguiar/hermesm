# What a published book statistic actually is: mixture, recency, concentration, basis

Use when auditing a headline number a picks/strategy page rests on (`+X%/trade`, win rate, profit
factor, survivor count). Every recipe here recomputes from the shipped ledger, never from the page.

## 1. Reconcile the count across every carrier before auditing anything else

A book exposes the same count in four places. They must agree, and checking all four is cheap:

```python
rows_json = len(json.load(open('docs/strategy_hub/all_trades.json')))   # per-trade ledger
rows_csv  = csv_data_rows('docs/strategy_hub/trade_log.csv')            # flat export
hub_count = hub['closed_trade_count']                                   # declared total
sum_n     = sum((r.get('evidence') or {}).get('n') or 0 for r in hub['strategies'])
```

Four-way agreement (e.g. 106,781 on all four) makes the count canonical. Disagreement is the finding.

**Then check the page's own hub before calling the page stale.** A review site may deliberately keep
its own hub of record at an older count because it carries quarantines and gate demotions the upstream
generator does not apply — re-mirroring would un-mask excluded rows. Two counts, both ledger-backed,
both internally consistent, is a *basis* problem, not a staleness problem: the defect is publishing
both without labelling which artifact each belongs to. The real bug in that shape is usually the
snapshot banner reading its "current" number from the flat export instead of the hub.

## 2. Partition the book by current status before quoting the mean

The headline mean of a full ledger is a **mixture**, not a book: rows belonging to strategies that the
hub itself has since ELIMINATED still sit in the ledger and still carry returns.

```python
status = {r['id']: r.get('status') for r in hub['strategies']}
for s, trades in group_by(lambda t: status.get(t['strategy_id']), ledger):
    print(s, len(trades), mean(trades), win_rate(trades), profit_factor(trades))
```

A typical shape: 61% of rows from ELIMINATED strategies at ~+0.30%/trade (PF 1.2), ~24% from
OBSERVE/CANDIDATE at ~+3%/trade (PF 2.2). The published aggregate then matches **no live subset** —
not the dead cohort, not the surviving one. Publish three means instead of one: all rows, live cohort
(excluding ELIMINATED/RETIRED/QUARANTINED), and live cohort restricted to the recent window.

## 3. Recency inversion: the live cohort can be negative while the aggregate is positive

Bucket by `exit_ts` and recompute per cohort with a t-stat:

```python
t = mean(v) / (pstdev(v) / sqrt(len(v)))
```

Observed shape worth looking for: over the last 90 days the live cohort ran −0.63%/trade (t −2.57) and
over 30 days −1.95% (t −3.25), while the all-rows 30-day figure was **+1.35% (t +3.34)** — positive
only because eliminated strategies' rows carried it. That is the number that matters for capital, and
it contradicts what the aggregate implies. Always state the caveats with it: these are backtest ledger
rows bucketed by exit date, not forward trades; rows without an `exit_ts` drop out of the cut (say how
many); and quote `n` beside `t`.

## 4. Concentration: how much of the mean is one strategy

```python
profit = sum(t['net_pct'] for t in ledger)
by_strat = sort_desc(sum_by('strategy_id'))
mean_without_top1 = (profit - top1_sum) / (len(ledger) - top1_n)
```

If a single strategy supplies ~13% of total profit and it is **ELIMINATED**, the headline is one
backtest wearing an average's clothes: removing it moved the mean from 1.0088% to 0.9100%, and the top
eight strategies held 50.2% of all profit. Report the share and the mean-without-it beside every mean.

## 5. When a published per-class table will not reproduce, publish the rejected constructions

Class-level means sometimes match **exactly for some classes and not others** (5 of 10 exact in one
pass; the other five low by 0.007–0.111 pp, always in the same direction). Before reporting, test and
name each construction you ruled out, so the next reader does not redo them:

1. raw per-trade mean
2. excluding rows with an empty `exit_ts`
3. excluding rows with a null `gross_pct`
4. `net_pct` minus `cost_bps_rt` a second time
5. the older ledger vintage / previous hub generation
6. trimmed mean at 0.5 / 1 / 2 / 5 %

Then write the gap as a gap: "five of ten class means cannot be reproduced from the ledger the hub
ships; every delta is positive and small, which points to a different estimator or an earlier row set,
but I could not identify it and will not guess one into the record." The ask that follows is a
construction label beside each published class mean — the same rule already enforced for DSR and PBO.

## 6. Data-quality counts worth printing with any headline

- rows with `net_pct` present (the denominator you actually averaged)
- rows with **null `gross_pct`** — net exists, cost attribution impossible
- rows with **empty `exit_ts`** — counted as closed with no exit timestamp
- exact duplicates under the `strategy_id`-inclusive key, and the delta to mean/WR/PF if removed

An exact-duplicate removal that moves mean by <0.01 pp is a disclosure item, not a defect — say so
plainly rather than letting the count imply a flaw.
