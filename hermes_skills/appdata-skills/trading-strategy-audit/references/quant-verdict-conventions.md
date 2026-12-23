# Verdict conventions that decide survivor counts

Numbers here are illustrative of the *shape* of the disagreement, not values to reuse. The rule is what matters.

## 1. A DSR/"survivor" count is a property of a construction, not of the hub

The same ledger produced four different survivor counts when only the hurdle changed:

| Construction | What it does | Effect |
|---|---|---|
| Hub's own published `dsr` field | per-row `sr0`, evaluated at the stored trial count | usually the smallest, most quotable |
| Cross-sectional dispersion + Gaussian denominator | one SD across rows, SR0 = SD·E[max]/√n | matches the hub field within a few rows |
| Same, with each row's empirical skew/kurtosis in the denominator | fat tails widen the denominator | close to the previous one |
| Cross-sectional SD **without** the 1/√n normalisation | SR0 becomes SD·E[max] | hurdle ~0.5 per-trade Sharpe at n=300 — unclimbable, so ~1 passer |

Rules:
- **Print V, SD, N and the construction beside every count.** A count without them is not comparable across seats, and two honest seats will disagree by 10×.
- **Sanity-check the hurdle in Sharpe units.** If SR0 implies a per-trade Sharpe no strategy could plausibly hold (e.g. ≥0.5), the construction is miscalibrated, not strict. This is the fastest way to catch your own error.
- **A dispersion estimated from submitted strategies is not a null distribution.** If V comes from the cross-section of the very strategies being tested, the hurdle inflates by the amount of real heterogeneity.
- Do not accuse another seat of arithmetic before you can reproduce their number from the artifact they cite. Reproduce first: if their count falls out exactly, the disagreement is convention, and yours may be the wrong one.

## 2. Independence of the t-statistic is the first thing to test

Trades that overlap in time are one bet repeated. Two corrections exist and they disagree:
- **overlap adjustment**: n_eff ≈ n / (expected overlap), used when holds are k bars and entries are 1 bar apart;
- **entry-month clustering**: group trades by calendar month of entry, run t on the cluster means with k−1 df, and estimate ρ by one-way ANOVA.

Measured on the same rows: the hub's overlap-adjusted t was 2.71 and 3.28, month clustering on the same trades gave 0.56 and 1.04 — similar n_eff (127 vs 169), 3–5× different t. **Neither is wrong; neither is quotable without saying which.** Under a stricter convention that also demands a cluster-mean CI excluding zero, rows that look like headline survivors (raw t ≈ 14) collapse completely.

Report the median cost of clustering too: typically n_eff/n ≈ 0.89 and t retained ≈ 0.98, i.e. the *median* row barely moves and the damage is entirely in the tail, where the impressive numbers live.

## 3. Price identity before any significance test

```
implied = (exit_px / entry_px - 1) * 100 * direction      # direction: LONG +1, SHORT -1
match   = |implied - recorded_gross_pct| <= max(0.10 pp, 10% of |recorded|)
PASS at >=95% of trades; PRICE_INCONSISTENT below; UNEVALUABLE when the trade has no price pair
```

- **UNEVALUABLE is not a pass.** Fail closed and exclude the row; otherwise "no panel" is silently treated as "verified".
- Distinguish "no external panel to cross-check" from "the ledger has no prices". A row can carry entry/exit prices on 100% of trades and still be unverifiable against the market — say which is missing.
- When a verification subsample is a fixed share (e.g. 20.85%), test whether it is a *random* subset. One symbol trading ~44 times a year with 44 verified trades means the panel covers roughly one year, so the price-identity statistics describe that year, not the strategy.
- Internal consistency and external reproducibility are two different gates. A row can pass the first and be unevaluable on the second.

## 4. Two artifacts describing one book will drift — find the field, not the staleness

Sibling exports commonly disagree because they derive status differently: a hub applies a quarantine gate, an export recomputes status from its own ledger and has no concept of it. Symptom: same row count, same trade count, a handful of status disagreements — and the disagreement set is *exactly* the withheld rows, so a withheld row looks merely low-ranked.

Recipe: `git show origin/main:<path>` for both artifacts, diff statuses row-by-row, and if the diff equals the quarantine set, write a reconciler with a `--check` mode (fail when a withheld row is unmasked) rather than hand-editing the export. Then run the repo's own render gates — the reconciliation usually exposes a stale page pill ("OBSERVE: 92" vs data 91), which the render gate catches for you.

## 5. "Beats benchmark" is not "has edge"

The hub's `benchmark.verdict = BEATS_BENCHMARK` is usually a comparison against SPY (or BTC), not against the universe the strategy actually trades. Rows later shown to be beta or artefacts still carry it.

- Quote `strat_ann_pct` vs `bench_ann_pct` and name the benchmark, never the verdict field alone.
- A margin smaller than the spread across plausible benchmark choices is not evidence (a 0.6 pp margin against a 5.5 pp spread is noise; a strategy holding three mega-caps "beats SPY" by construction).
- Re-benchmark against an equal-weight buy-and-hold of the traded universe before calling anything an edge.

## 6. Evidence hunting: UNVERIFIABLE is a verdict

When a promoted strategy has no ledger rows anywhere, the deliverable is the search, not a guess:
- **Count, do not grep, mentions** in each candidate ledger (`text.count(name)` on the parsed file), and report bytes scanned per file so the reader can judge coverage.
- Separate the artifacts: a pick-book row with `entry_px` and a mark, no `exit_px`, no `entry_ts`, is a same-day screen, not a track record. Then say which statistics are *not computable* (clustered t, price identity) rather than reporting them as failed.
- Label it **UNVERIFIABLE** — neither PROVEN nor KILLED. Killing it would claim a measured negative that was never measured.
