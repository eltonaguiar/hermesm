# Measurement traps when auditing hub statistics

Purpose: a hub's statistics can be arithmetically correct and still be evidence for nothing. These are the traps that produce confident, wrong conclusions, each with the check that catches it. Every check reads the shipped data; none trusts a tool's own summary.

## 1. Two implementations of the same statistic

Symptom: a status-setting gate and a reporting/sensitivity script disagree on the same row at the same trial count.

Cause is usually two disagreements at once:
- different return sources (a canonical trades file vs the hub rows' embedded ledgers)
- different variance estimators for the expected-maximum-Sharpe term: per-row theoretical (from that row's own skew/kurt/sr) vs cross-sectional sd across strategies. These are not interchangeable, and a hub must declare which one it uses.

Adjudicate from the ledger, not from either tool:

```python
# recompute the input statistic the tools actually need
import json, statistics
can = json.load(open("docs/all_trades_canonical.json", encoding="utf-8"))
nets = [t["net_pct"] for t in can["trades"] if t.get("strategy_id") == ROW_ID]
sr = statistics.mean(nets) / statistics.stdev(nets)
```

Whichever tool's reported per-trade Sharpe reproduces that number is computing from shipped data. The other tool may still be the one that assigns row status — that is a defect to report, not a number to quote. Print both and the ledger value side by side.

Rule: never publish a survivor count from a tool that does not reproduce the canonical ledger, however authoritative its name sounds.

## 2. Collapsed benchmarks manufacture positive excess

Read per row: benchmark annualised %, strategy annualised %, excess pp.

Two flags, both fatal to the excess claim:
- excess > 0 while the strategy's own return is negative — the benchmark fell faster. A strategy at -7 %/yr against a -23.9 %/yr benchmark is not profitable.
- benchmark below the cash rate — a near-free pass.

Compare class medians before comparing verdicts across classes. If one class's benchmark median sits near zero and another's near +55 %/yr, "beats benchmark" is a different test in each and the two verdicts are not comparable.

Gate: hurdle = max(benchmark, cash), and a strategy with a negative return can never be credited with positive excess.

## 3. Compounded vs additive returns

Never compare a compounded trade sequence against a single holding period — the two sides then measure different capital models and compounding dominates.

- additive: `sum(net_pct) / years`
- compounded: `prod(1 + net_pct/100) ** (365/days)` — grows explosively with trade count

A high-turnover row under compounding can report six figures of annual return and "beat" any benchmark by construction. State the basis on every published number, and flag any row whose sign flips between bases as METHOD-DEPENDENT rather than choosing the flattering basis.

## 4. Duplicates hide behind schema drift

Key on economics, not on the dict:

```python
keys = (symbol_stripped_upper, entry_ts[:10], exit_ts[:10],
        round(entry_px, 6), round(exit_px, 6), round(net_pct, 4))
```

Sort the tuples, hash the joined string. Fields that legitimately differ between copies carry no economic information: exit-reason casing, `side` vs `direction`, and extra stop/tie-break columns.

Add a second key that omits `net_pct`. Pairs matching on prices but not on net are the same trades re-priced under a different cost model — a distinct finding, and the way one trade sequence appears twice under different asset classes at different cost settings.

Whole-dict hashing returns "no duplicates" and is confidently wrong.

## 5. Census what you skip

Any loader filtered on required fields silently drops rows. Print the counts and the ids:

- loaded
- skipped, old schema (date fields instead of timestamps, e.g. `entry_date`/`exit_date` with no `entry_ts`)
- skipped, no usable prices
- skipped, too short / too few trades
- parse errors

A coverage percentage without that census is meaningless, and a silent exclusion converts a coverage gap into an apparent finding.

## 6. Degenerate rows are not underpowered rows

Checklist before calling any row "blocked on sample size":

- distinct `net_pct` values vs n — all-identical means placeholder
- symbol identity — `n/a` or empty on every trade means an unidentifiable instrument
- trades per year — 1.7/yr across two decades is 40 data points, not a strategy
- tail asymmetry and concentration — worst loss vs best win, and the top few trades' share of total P&L
- profit factor on tiny n — a PF near 10 on 40 trades is a red flag, not a discovery

Any two of these together put the row in quarantine/retire, not on a promotion shortlist. "Needs more trades" assumes the existing trades are real and homogeneous.

## 7. Cost-consistency check

For every trade, `gross_pct - net_pct` must equal `cost_bps_rt/100` percentage points.

Classify by the modal ratio per ledger:
- 1.0 — round-trip rate charged once; correct
- 2.0 — per-side rate charged on entry and exit; internally consistent, but the round-trip field name then misdescribes it
- anything else — a defect: the ledger charges a cost unrelated to what it declares

Do not treat large |net_pct| as a units bug: buy-and-hold rows legitimately compound to four figures over years. Separate the magnitude check from the cost-gap check, or the sanity bound produces false violations.
