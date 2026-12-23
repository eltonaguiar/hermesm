# DSR, PBO, clustering and gate constructions

Every number in this file is a recipe, not a result. A survivor count is only meaningful when its
construction travels with it.

## Deflated Sharpe (DSR)

```
DSR z = (SR - SR0) * sqrt(n - 1) / sqrt(1 - skew*SR + ((kurt - 1)/4) * SR^2)
SR0   = E[max(N)] * sd_null
```

With `E[max(N)] = (1-g)*PhiInv(1-1/N) + g*PhiInv(1-1/(N*e))`, `g = 0.5772...`.

**The load-bearing choice is `sd_null`, and it is where audits go wrong.**

| `sd_null` | What it means | Effect on the count |
|---|---|---|
| `1/sqrt(n)` | sampling sd of a per-trade Sharpe estimate under the null | correct; ~31 passers at N=110 down to ~22 at N=658 on a 200-row hub |
| `SD_cross-sectional` of the submitted Sharpes | treats the observed spread of *submitted* strategies as a null | inflates the hurdle (SR0 ~0.48 per-trade Sharpe at N=296) so almost nothing passes; a "0 survivors" headline is then an artifact of the hurdle, not a property of the strategies |
| `SD_cross-sectional / sqrt(n)` | dimension error in the other direction | overstates, ~73-76 passers |

If a repo publishes "0 of N survive DSR", read the tool that computed it and find `SR0`. A hurdle
above ~0.3 per-trade Sharpe at n in the hundreds is unclimbable by construction and proves nothing.

### The count is construction-bound — say so

One hub can yield 1, 33, 73 and 76 passers under four defensible-looking constructions. Before calling
another seat wrong, re-derive under *their* construction. If the repo publishes its own per-row `dsr`
field (per-row `sr0` at a fixed trial count), that field is usually the faithful reading; a fresh
recomputation with a single global dispersion is the one that differs.

### Denominators are the smaller lever

Moving N from 110 to 658 changes the count by roughly 9 rows; changing the null sd changes it by ~75.
Reconcile denominators (registry entry count vs rows-with-trades vs rows-with-dsr) by naming which
artifact backs each, then publish the pass count at each N so the reader sees why it moves.

### Disclosure rule

Any published survivor count must print, beside it: `V` (dispersion), `SD` (= sqrt(V)), `N` (trial
count) and `construction`. Enforce it with a checker that parses pages and refuses counts without them.
A regex over prose needs a character window (~1400) and takes the FIRST `V=` and `SD=` it finds, so a
hypothetical second value in the same window reads as a contradiction — describe hypotheticals in
words rather than as a second token.

## Entry-month clustered t

Trades are not independent draws: a strategy firing many trades in one month is one bet repeated.

```
group trades by calendar month of entry -> mean per month -> t on cluster means, df = k - 1
n_eff = number of clusters
design effect via one-way ANOVA: rho = (MSB - MSW) / (MSB + (n/k - 1)*MSW);  n_eff = n / (1 + (n/k - 1)*rho)
```

Expect ~18% of raw-t passers to lose their pass and ~20% of promoted rows to fail. The median row
barely moves (design effect ~0.9, t retained ~0.98); the damage is in the tail — high-intramonth-
correlation rows collapse (raw t 14 -> 0.5, raw 6.6 -> -1.25). Report raw and clustered side by side
and label rows near the 2.0 boundary INDETERMINATE rather than passed.

Regenerate independently before trusting a seat's artifact: two implementations should agree to ~0.01
on every row. A re-read of the same JSON is not corroboration.

## PBO (probability of backtest overfitting)

Define it in the output: bottom-half rule = split each strategy in two, take the in-sample leader, count
how often its out-of-sample result lands below the OOS median. Under no edge this is ~50% by
construction, so comparing an observed value against a 5% cutoff is meaningless.

Two permutation nulls, and they do not agree:

| Null | Construction | Typical spread |
|---|---|---|
| per-split shuffle | independent relabeling inside each split | very tight (sd ~0.03); p ~0.0005 |
| **global relabel** | one relabeling applied across all splits | wide (sd ~0.21); p ~0.02 |

Quote the **global** null: per-split relabeling destroys cross-split rank persistence and manufactures
significance. Check `rows_min` sensitivity — widening the universe can *lower* the point estimate while
*raising* the p-value, which flips the verdict.

## Price identity gate (run before any significance test)

```
implied = (exit_px / entry_px - 1) * 100 * direction
tolerance = max(0.10 pp, 10% of |recorded_pct|)
PASS at >=95% of trades matching; PRICE_INCONSISTENT below; UNEVALUABLE when no trade carries both a price pair and a pct
```

A t-stat on a series whose prices do not reproduce its own returns measures the bug, not the market.
Ship the gate as a generator with a `--check` staleness mode.

**Gate-design rule:** distinguish *not applicable* (a declared design gate with zero trades) from
*unevaluable* (real rows, no price panel). Conflating them blocks legitimate rows and teaches reviewers
to ignore the gate. Only the second is a failure.

## Provenance fields that make the rest auditable

- `variants_tried` + `variants_tried_source` (`declared` / `inferred` / `unknown`) plus a free-text note.
  Never default a missing value to 1 — hold `null` with `unknown`. Print the attested share beside N;
  single-digit percentages are normal and are the point.
- `tier` on every ledger row (`BACKTEST` / `PAPER_FORWARD` / `LIVE_PAPER`). Expect ~99.9% backtest; a
  pooled statistic on the flat ledger is a backtest statistic.
- Leverage: check coverage before promising an envelope test. If all leverage-bearing rows trace to one
  strategy, ~295 of 296 rows cannot be tested levered-vs-unlevered while their returns are compared to
  unlevered benchmarks.

## Page/report plumbing

When a page has a generator, page content belongs **inside the generator** (a constant or a render
branch). Hand-edited sections are erased by the next regen — that has hit audit sections, tables and
banner notices. Ship a `--check` that re-renders and compares, so a hand edit is caught in seconds
instead of after a deploy.

Banners and notices are the same class: emit them from live artifacts via one shared helper
(idempotent, keyed on a stable element id, replace-never-append) instead of pasting them. If a notice
quotes a trade count, derive it from the ledger on every render or it will silently age.
