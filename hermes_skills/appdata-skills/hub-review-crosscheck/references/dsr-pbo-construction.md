# DSR / PBO construction, cluster, and pre-gates

Depth behind the always-on rules in SKILL.md: how a survivor count is built, why the same hub
yields several answers, and the two pre-gates that must run before any significance test.

## 1. The deflated-Sharpe hurdle is a convention, not a measurement

```
DSR = Phi( (SR_hat - SR0) * sqrt(n-1) / sqrt(1 - skew*SR + ((kurt-1)/4)*SR^2) )
SR0 = bracket(N) * null_sd            bracket(N) = (1-g)*PhiInv(1-1/N) + g*PhiInv(1-1/(N*e))
g = 0.5772156649                      bracket(237)=2.832  bracket(296)=2.891  bracket(561)=3.087
```

Four defensible choices for `null_sd` produce four different counts on ONE hub (296 rows,
201 with >=30 trades, measured cross-sectional SD of per-trade Sharpe = 0.173):

| construction | null_sd | passers at N=237/296 |
|---|---|---|
| A hub's own published per-row `evidence.dsr`, per-row `dsr_sr0` at N=237 | per row | **33** |
| B cross-sectional SD divided by sqrt(n) | SD/sqrt(n) | 73 |
| C as B, with each row's empirical skew/kurtosis in the denominator | SD/sqrt(n) | 76 |
| D cross-sectional SD, no normalisation | SD | **1** |

- **A (per-row published field) is the one to reproduce first** — it is what the hub already says,
  and a peer quoting it is reading its own source faithfully.
- **D is the trap.** SD*E[max] = 0.173*2.891 = 0.478 as a *per-trade* Sharpe hurdle; nothing clears
  it, so every count collapses to 1 or 0. It treats the spread of submitted strategies as if it
  were the null distribution of a Sharpe estimate. Expect it inside any artifact that multiplies a
  cross-sectional SD directly by the bracket.
- **B/C overstate** by shrinking the null too far (dividing a population spread by sqrt(n) is not a
  standard error either). Bracket over sqrt(n) — `SR0 = bracket(N)/sqrt(n)` — is the theoretically
  correct form and lands within ~4 rows of the hub's own field.
- Whichever is used, the *number* must travel with `V`, `SD`, `N`, `construction`, e.g.
  `V=0.004292; SD=0.065512; N=237; construction=row-variance`. V and SD must satisfy V = SD^2.

**Denominator selection.** Circulating denominators (110 / 177 / 237 / 536 / 561 / 658) are a
red herring next to the null-sd choice: across N=110..658 the count moves 31 -> 22 (9 rows), while
switching construction moves it 1 -> 76. Pick the only artifact-backed N (rows with trades), print
it, and spend the argument on the null instead.

## 2. Clustering before significance

Group each strategy's trades by **calendar month of entry**, take the per-month mean, and run the
t on those cluster means with `n_eff - 1` df (`n_eff` = number of distinct months). Estimate the
design effect from a one-way ANOVA: `n_eff = n / (1 + (n_months_avg - 1) * rho)`.

Observed on a real hub (195-201 rows): median row barely moves (n_eff/n = 0.89, |t| retained
0.98) but the tail collapses — a raw t of 6.59 fell to **-1.25**, two sibling crypto rows went
14.49 -> 0.56 and 14.14 -> 1.04. High rho (0.45-0.65) means the returns arrive in a handful of
months; the trade count is measuring repetition, not evidence.

Full survivor rule (each part removes a different failure mode):
1. `t_clustered >= 2` (overlap)
2. 95% interval on the cluster means excludes zero (sign stability)
3. DSR recomputed on `n_eff >= 0.95` (multiplicity)

A t-only pass is not a survivor claim: 6 rows passed the clustered t alone, **3 of 32** passed all
three. State which rule each row passed, and label rows that flip at the cluster-count boundary
INDETERMINATE rather than passed.

## 3. Price identity pre-gate

```
implied = (exit_px/entry_px - 1) * 100 * direction      # direction: SHORT/SELL => -1
match   = |implied - recorded_pct| <= max(0.10 pp, 10% of |recorded_pct|)
row     = PASS at >=95% of trades | PRICE_INCONSISTENT below | UNEVALUABLE if untestable
```

- Use `gross_pct` when present, else `net_pct` — and record which basis was used, because a row
  that passes only on net is passing with the cost embedded.
- **UNEVALUABLE is not a pass.** Fail closed: a row with no price/return pairs is excluded from
  DSR, PBO and survivor counts. Wire the gate so a *missing* artifact is itself a blocker once any
  row is advertised, but is not a blocker for a fixture/repo that advertises nothing (otherwise
  "clean input exits 0" tests fail).
- Observed split on a real hub: 170 PASS / 42 PRICE_INCONSISTENT / 84 UNEVALUABLE, and the
  immediate effect was blocking four advertised rows whose prices never reproduced.

## 4. PBO permutation null

PBO under no edge is ~0.50 (synthetic: 47.0% at 30 strategies, 46.5% at 80; 34.7%/33.0% with half
the set edged). An observed 9.1% is therefore *below the null*, not a 5% threshold comparison.
Significance depends entirely on the relabeling scheme:

| null | mean | sd | observed 0.0913 sits | p |
|---|---|---|---|---|
| per-split shuffle (independent inside each of the 252 splits) | 0.500 | 0.031 | -13.0 sd | 0.0005 |
| one global relabeling across all splits | 0.495 | 0.212 | -1.9 sd | **0.019** |

The per-split null manufacturers significance by destroying the cross-split rank persistence the
design relies on. Quote the global figure. Then re-run at a wider row filter: at rows_min=10 the
observed PBO fell to 0.008 while p *rose* to 0.086 — not significant, because the null spread grew
faster than the effect shrank.

## 5. Disclosure enforcement that actually bites

A checker that fails a page quoting a survivor count without its basis needs three mechanics:

- **Controlled vocabulary** for `construction`, e.g. `row-variance | cross-sectional |
  cross-sectional-denom1 | bracket-over-sqrt-n`. A free-text label is rejected; that rejection is
  the feature (the author is forced to pick a defensible formula).
- **Windowed parsing**: take the FIRST `V=` and FIRST `SD=` within ~1400 chars of the count. Any
  second V token in that window (a hypothetical "ten times smaller" aside) reads as a contradiction
  even when both numbers are individually right — express the counterfactual in words, not as a
  second token.
- **Baseline ratchet**: a JSON of per-file allowances so the gate can land before the debt is paid,
  with `total: 0` as the finished state. Regenerate the baseline only when intentionally recording
  debt.
