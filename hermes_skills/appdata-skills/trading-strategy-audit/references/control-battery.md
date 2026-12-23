# The control battery — run in this order

A claimed edge is only as good as the weakest control it has not yet faced. Apply these in sequence and report
the survivor count after each step; the funnel is the deliverable, not any single t-statistic. Every measured
delta below is a calibration figure from real ledgers, not a hypothetical.

## 0. Is the evidence testable at all? (classify before you rank)

Score every strategy into three buckets from the trade ledger:

| bucket | rule |
|---|---|
| VERIFIABLE | prices AND hold_days present on >=99% of trades AND a single `cost_bps_rt` value |
| PARTIAL | prices on >=50% of trades |
| UNVERIFIABLE | prices absent or mostly absent |

Typical shape in a mature repo: a quarter of trades fully verifiable, most partial, a tail with no prices at
all. **The honest denominator is the VERIFIABLE remainder, not the advertised strategy count.** Publishing the
bucket counts is itself a finding — it tells the reader three quarters of the book cannot be tested.

## 1. Price identity (side-aware)

```
implied = side_sign * (exit_px / entry_px - 1) * 100      # side_sign = +1 long, -1 short
pass    = |implied - gross_pct| <= max(0.05pp, 2% of gross_pct)
```

A strategy that fails on most rows is void regardless of its t-stat. **Passing is necessary, not sufficient** —
a strategy has passed identity at 100% and still collapsed to t=1.37 once overlap was removed.

### Before you act on any identity verdict, test the test

The gate's verdict is only as good as its comparison. Four defects decide PASS/FAIL far more often than the
prices do, and each one misclassified a real row:

1. **Never let the tolerance equal the applied cost.** If `net = implied_gross - cost` and the tolerance is also
   that cost, every row paying it lands exactly on the boundary and the fourth decimal decides. Measured: two
   rows missed by **0.00003 pp** against a 0.10 pp tolerance, and the same 40 rows scored 37/40 (92.5%, fail)
   on a 4-decimal-rounded mirror versus **38/40 (95.0%, pass)** on full precision — a verdict that flipped on
   rounding, on the single most consequential row in the book. Compare against `gross_pct` at full precision with
   a tight tolerance (~0.01 pp) and carry cost as a separate, declared deduction.
2. **A missing `side` must not be defaulted.** Rows with `side: None` were scored only under the gate's silent
   LONG assumption: as LONG those strategies read 95-100%, as SHORT 0-0.73%. Seven PASSes were therefore valid
   only under an undeclared convention, and 14 of 43 failures had no side anywhere. Refuse to score a row that
   does not declare direction.
3. **One recorded-return field, named.** A single gate resolved its comparison field per row and used four of
   them — `gross_pct` (173 rows), `net_pct` (35, carrying an undisclosed cost), an undefined `gross_return` (4),
   and none at all (84). The `gross_return` rows failed at 2.16% while the same rows reproduced **100% (139/139)**
   against their own `net_pct` with gaps ~0.001 pp. A wrong-field comparison is not a price defect; print the
   basis and direction beside every verdict so a reader can see which comparison produced it.
4. **State the test's resolution.** At n=40 each row moves the share 2.5 pp, while the difference that flipped a
   verdict was 0.00003 pp — a "95% of 40" rule cannot resolve the defect it claims to screen for. Small-n
   strategies should be reported as unresolved, not pass/fail.

Reconcile before publishing: recompute the gate's own rule for every strategy from the full-precision ledger and
count agreements. Measured 206 of 208 verdicts agreed — which is why the two that did not were worth reporting as
defects rather than dismissing the gate. Expect the misclassifications to cluster on the rows that matter: in a
chain of PBO -> quarantine -> "nothing promotable", the single misclassified row was the only passer.

## 2. Dedupe the series

Hash `(entry_ts, exit_ts, round(net_pct,6), symbol)` per strategy. Identical hashes are the same strategy
under two ids. This must happen BEFORE multiple testing, because duplicate ids inflate the count of
"independent" strategies and make every correction too lenient.

## 3. Non-overlapping t

Greedy filter: accept a trade only when `entry_ts >= max(exit_ts seen so far)`. Report `n_overlap`,
`n_nonoverlap`, the overlap ratio, and `t_nonoverlap`.

Overlap inflates t by roughly `sqrt(overlap_ratio)`. Measured: a 21-day-hold crypto rule went from
`t=14.49 (n=1859)` to `t=2.71 (n=127, 14.6x overlap)`. Any t-stat from overlapping windows is unusable as-is.

## 4. Multiple testing

Bonferroni over the **distinct series count**: for ~220 tests the threshold is `t ~ 3.7`. Measured: 59 nominal
survivors at t>=2 shrank to 9. Report both numbers so the reader sees the correction, not just the survivors.

## Book-level significance (run before any class ranking)

A mean is not a finding until it is tested against zero. This takes three lines of arithmetic and settles
arguments that a table of class means cannot.

State **V, N and construction in the same sentence as the number**, or the claim is unfalsifiable:

- **V** — the value tested (e.g. percent per closed pick), named from the ledger field;
- **N** — closed rows, and how many emitting sources have `n >= 30`;
- **construction** — equal weight per pick, no compounding, no sizing, and whether costs are applied;
- **test** — `t = mean / (sd / sqrt(n))`, two-sided, against zero;
- **multiplicity** — the threshold scales with the number of sources tested: `|t| > ~2.58` for 5 tests at
  alpha 0.05, ~3.7 for 220 (section 4). Quote the count with the threshold.
- **overlap sensitivity** — picks share symbols and time, so effective N is below the row count and unknown from
  the payload. Report `t / sqrt(2)` as the half-sample value; if the sign survives that, the conclusion is robust
  to the unknown.

Measured shape of a mature book: 3,500 closed rows, mean ~-0.33pp per pick, `t = -4.36` (half-sample ~-3.1) —
**significantly negative**, not "no proven edge". Two sources carried it and each was significant on its own;
the rest were flat. Costs were absent rather than zero (below), so the figure is gross and costs can only deepen
it.

Two traps this catches:

- **A win rate above 50% is not evidence.** A source with 51-52% WR over n=103 gave `t = +0.75` — a coin flip that
  landed well. Do not promote a source, and do not tell the owner it is "the good one", on WR alone; require |t|
  past the multiplicity threshold.
- **A cost field that exists and is empty.** A schema key like `after_cost_net_per_trade` populated on **0 of N**
  rows means every published figure is gross of fees, spread and slippage. Check the popcount before quoting any
  net number, and say "costs absent", never "costs zero".

## Join the display to the evidence, row by row

For every item a dashboard shows as a live recommendation, print the emitting source's closed-sample `n` and `t`
beside it. This is the cheapest finding in the whole audit because the two halves are already in the payload.

- **A pick from a source with no resolved rows is a hypothesis, not a position.** Measured on a 9-item display:
  six came from sources with **zero** closed rows in the window — ungradable, which is not the same as bad, and
  was two-thirds of what the page showed.
- **A pick from a source whose `t` is below the negative threshold is a warning printed as a recommendation.**
  One displayed item came from the single source the ledger positively argued against.
- The remainder typically rests on samples of 2-5 rows, where a mean can look spectacular (e.g. +10pp from five
  clustered rows at `t = 1.99`) and means nothing.
- **Check whether the display rotates between builds.** If consecutive payloads show different items drawn from
  mostly-unscored emitters, that is the mechanism by which "what is displayed" and "what the book says" never
  meet — worth stating explicitly, because it explains why a good headline and a bad ledger can coexist.

## 5. Out-of-sample split

Chronological 70/30 on the non-overlapping trades; require OOS `t>=2` with a positive mean. Add two guards
that catch what a single split misses:

- **block stability** — mean and t by 3-year bucket; a family that is positive overall but negative in the newest
  bucket is decelerating, not stable.
- **no decay claim without both halves** — quote in-sample and OOS side by side, always.

Measured: the best of 24 momentum configurations kept `+2.9pp` in-sample and `+0.9pp` OOS. Choosing the best of
N and then reporting its in-sample edge is the bias you are supposed to be measuring.

**One split is a sample of one — never publish a verdict from it.** Re-run the same rule over non-overlapping
multi-year blocks (5-year windows work) and report CAGR/Sharpe per window. Measured: a 70/30 split landed its tail
on the one window where momentum lagged, producing "nothing beats buy-and-hold"; the same rule on non-overlapping
5-year windows beat SPY on Sharpe in 3 of 4, including `+13.0%` against `+0.9%` CAGR in the crisis window. Both
statements came from the same data. A conclusion that reverses when the split moves is a statement about the split.

## 6. Universe independence (the one that kills most "cross-sectional" claims)

Census the symbols per strategy. A "cross-sectional" rule measured on 2-5 hand-picked names is universe
selection, not a cross-section. Quantify it: run the same rule family on a broad fixed panel and compare
medians.

Measured: broad 10-15 name panels gave median `t=2.68` against `t=4.04` for hand-picked universes — a
**survivorship premium of ~+1.4 t-points**. Also check for the giveaway: a rule whose universe is the biggest
winners of the sample period (mega-cap tech, a single crypto) cannot be distinguished from hindsight.

## 7. Cost normalisation

One convention per asset class (equity/ETF ~10bps, crypto ~40, commodity/futures ~8, bond ~6, FX ~4). The
ledger's own declared costs can span 0-60bps — a 6000x spread with thousands of rows at null or zero — so
`net_pct` is **not comparable across rows** until normalised. Re-pricing to one convention has moved a
family's OOS t from usable to dead (crypto MTF fell to 0.86).

## 8. Buy-and-hold of the same instrument

The control that ends most debates. Compound the non-overlapping returns and compare with simply holding the
same symbol over the same first-entry..last-exit window. If no panel exists, stitch the path from the ledger's
own `entry_px`/`exit_px`.

Measured: across 77 single-instrument strategies, 63 lost to buy-and-hold with a median shortfall of ~4pp of
CAGR per year. Of the 14 that "won", most were beating a structurally decaying volatility ETN (VXX/UVXY lose
38-73%/yr by construction) — beating a decaying benchmark is not alpha.

## 9. Price basis: raw vs adjusted — classify PER SYMBOL, not per ledger

Compare the ledger's `entry_px` to the adjusted and unadjusted panels on the same date, as a ratio rather than a
return: `median(entry_px / panel_close)` per symbol. The panel whose ratio sits at **1.000** is the basis that
symbol was priced on (raw vs adjusted differ by the cumulative split/dividend factor, so the wrong panel lands
nowhere near 1.0 while the right one lands within a few bps).

**Do this per symbol, then count.** Measured on one ledger of 42 measurable symbols: **21 matched raw and 21
matched adjusted** — equities/ETFs raw (ratios 0.996-0.999 against adjusted ratios of 1.03-1.23), bond ETFs
adjusted (LQD/IEF/SHY raw 0.77-0.86 against adjusted 1.0002-1.0012). A ledger can therefore be a **mixture**, and
the single-basis conclusion is the dangerous one: a global panel swap fixes half the symbols and breaks the other
half, so an aggregate within-tolerance rate barely moves (measured 17.6% -> 17.5%) while the artifact still claims
the basis gap is closed. Report the per-symbol table before any aggregate statement.

**Proving the return series excludes dividends.** Do not ask "which panel is this trade closer to" — per-trade
noise (0.4-1.5pp) dwarfs the dividend component (0.1-0.3pp) and that test returns a coin flip. Bucket trades by
holding period and report the signed aggregate of `gross_pct - raw_return` and `gross_pct - adjusted_return`.
A raw-priced ledger shows `gross_pct - raw ~ 0` (0.05-0.24pp) and `gross_pct - adjusted` **negative, widening with
hold** (-0.25 -> -0.59 -> -1.48pp across 1-7d, 91-365d, >1y). That signature is decisive; the per-trade winner
count is not.

Consequences to state explicitly:

- raw prices exclude dividends, so every multi-year hold is a **price-only** return, not total return — and the
  understatement is class-specific. Measured: BOND +0.26pp/trade (its measured mean was +0.10, so the correction
  is +259%), ETF +0.11pp (+13%), EQUITY +0.06pp (+4%), CRYPTO ~0. A mixed-basis ledger therefore **re-ranks the
  classes** that decide where capital goes, in favour of the class currently dismissed;
- a large share of trades will sit on dates where the two bases differ by >10% (splits/dividends), so their
  measured return is basis-dependent;
- a reconciliation gate that compares one basis against the other will fail for a reason that has nothing to do
  with strategy quality. Reconcile on the same basis, or rebuild — never lower the gate. And check the tolerance
  against the noise floor first: if per-trade deviation from any clean convention is 40-150bps, a 25bps
  within-tolerance gate is arithmetically unreachable and no basis change will fix it;
- **the percentage formula breaks across a zero/negative price.** `(exit-entry)/entry` inverts sign when `entry < 0`
  and produces sub -100% "losses" for longs (measured: a long entered at 20.15 with a -37.63 settlement recorded
  -286.87%; a row with a negative ENTRY recorded -134.06%). Refuse to compute a return when `entry_px <= 0` — mark
  the row uncomputable and keep the settlement price for audit. Sub -100% rows on the SHORT side are legitimate
  (a short loss is unbounded); null-price rows are unverifiable and must not enter an average.

Then **record the basis in-band** (a declaration file), per symbol where it is mixed. Its absence is why two
competent agents produced two different reconciliations and neither could be adjudicated.

## 10. Independent replication

Have a second worker re-run the decisive test with its own data fetch, different split points, a different
universe and a different rebalance frequency. Either it confirms the conclusion or it breaks it — both are
useful, and it is the only check that catches a bug in your own harness.

Expect absolute levels to move with data vintage (measured: ~0.4pp on the same rule and window). That drift is
larger than most claimed edges, which is the argument for declaring basis and vintage in-band.

## Reading the funnel

When three different families — momentum, timing and allocation — all show an in-sample edge that dies
out-of-sample in the same window, stop attributing it to the strategies and suspect the period. State that
plainly: the finding is about the sample, and no amount of further parameter search repairs it.

## 13. Published aggregate claims: reproduce, then bound the defect

Every published mean, class table, gate verdict or dashboard headline is a claim about the ledger. Recompute it
from the rows before arguing about it — and before "correcting" it, because a correction built on a bad
measurement is worse than the original claim.

- **Headline first.** Recompute `n`, mean, WR, PF and the publisher's own exclusion arithmetic. Measured: WR 50.76%
  and PF 1.589 reproduced to the published figures (say so — a verified headline is what makes the rest credible);
  a separate `valid` count did NOT match the WR denominator (9,152 vs 9,667, 515 rows explained by no field).
- **Summary blocks against their own rows.** Measured: a "big movers" panel advertised +1,389,503% while no shipped
  pick row exceeded +42.7% and the ledger maximum was +1,318%. A value above the ledger maximum cannot come from the
  ledger — that is a proof, not a suspicion.
- **Class means need a construction grid.** Try {net, gross} x {per-trade, equal-weight per strategy} x {all, valid,
  n>=30, status filters} x {raw, trimmed, winsorised} and report how many classes each construction matches.
  Measured: 5 of 10 matched to four decimals (proof of same source and field); the other 5 survived all 16
  constructions. Stop there and publish the bounded defect plus a request for the construction — do not invent a
  mechanism. Ruling mechanisms out belongs in the report: a non-constant shortfall/marginal-cost ratio rules out a
  second cost application; dividend exposure is ruled out when non-dividend classes are short too.
- **A headline mean is not a book.** Partition the same rows by the strategy's *current* status. Measured: 61% of a
  headline's trades came from strategies the hub itself ELIMINATED (+0.30pp/trade) while live cohorts held 24%
  (+2.8/+3.1pp), so no live subset earned the published +1.01pp. Add a recency cut on the live cohort only (measured
  t -2.57 at 90d, -3.25 at 30d while all-rows was positive) and a concentration check (top strategy 13.5% of all
  profit; removing it moved the headline 1.0088% -> 0.9100%). Publish all-rows / live / live-90d — they differ by
  more than 2pp per trade and by sign.
- **Extreme-value census.** Report min, median, p99.9, max and counts beyond |100/500/1000%|, then hand-inspect every
  row past the plausible bound: each is a real event, a formula artifact, or unverifiable, and the three need
  different treatment.

## 14. PBO / CSCV: rebuild it from the matrix, do not read the JSON

The artifact ships a matrix; the `pbo` scalar is a claim about it.

1. hash the matrix and compare with the declared `matrix.sha256`;
2. split the block dimension into S contiguous blocks, enumerate all `C(S, S/2)` in/out splits (S=8 -> 70);
3. per split take the in-sample argmax, then its out-of-sample mean against the OOS median;
4. `pbo = fraction of splits where the selected config ranks below the OOS median`;
5. compare your `selected_by_split` and scalar with the artifact's.

Measured: the rebuild reproduced `selected_by_split` identically (38/23/6/3) and pbo 0/70, so the artifact was
sound — a matching rebuild is what licenses the two caveats below, and a non-matching one is the finding.

**Caveat A — one unit system per matrix.** Check the support of the benchmark rows. Measured: nine benchmark rows
carried ANNUAL returns parked in a single January cell (0.0 in 131 of 143 blocks) while strategies carried monthly
means (0.0 in 45%). With idle months zero-filled, any in-sample window containing that January block selects the
benchmark outright — 61 of 70 splits — so the pbo measures unit mismatch, not strategy quality.

**Caveat B — say what "above the median" means.** Report the OOS median. Measured: median +0.07..+0.19 with 68% of
configs positive, selected config 0.96-22.29 (~40x) — a genuine block-level persistence result, and still fully
compatible with "1 of 21 claims passes". Pair pbo with the gate's pass count and the reject reason (measured net:
pbo 0.000, claims 21, passing 1, that one quarantined at 92.5% price reproduction against a 95% rule -> zero
promotable). State the pool exclusion rule too (rows with <12 dated trades dropped: 77 of 296) — it silently
removes short-history strategies from the comparison.

## If you turn any of this into a gate

Two rules that decide whether the gate survives contact with a team:

1. **Prove both directions with fixtures.** A synthetic offender must FAIL and an honest document must PASS.
   A gate proven only in the failing direction silently passes everything; one proven only in the passing
   direction blocks everything. Twice in one session a gate looked correct until the negative fixture returned 0.
2. **Suppress the near-miss shapes, or the gate gets disabled.** Reality includes third-party attributed data
   ("annualised total returns from <vendor>"), UI labels ("Min net CAGR"), fee context ("expense ratio") and
   pages that explicitly disclaim an edge. Score a hit as NEGATED when a disclaimer sits within ~160 chars, and
   suppress label/attribution contexts — otherwise the first honest page the gate flags is the end of the gate.
3. **Legacy debt goes in a baseline, not a block.** An accurate rule on a mature repo flags dozens of existing
   files. Ship a checked-in baseline (path -> recorded offender count), fail only on NEW offenders or on a
   baselined file getting worse, and report files that are now clean so they can be retired.
4. **A step after a fail-closed step never runs.** In CI, anything placed after a step that is currently red is
   skipped unless it carries `if: always()`. Verify step order, not just step presence — a gate that is skipped
   exactly when the pipeline is failing is decorative.
5. **A comparison between two negative numbers is the classic inverted gate.** "This drawdown is worse than the
   benchmark's" over two negative percentages is `rule_dd < spy_dd`, not `>`. Measured: a monitor built with `>`
   flagged the safer curve (`-21.7%` against `-50.8%`) as an alert and passed a genuinely bad one. Any threshold
   over signed values needs a fixture on BOTH sides of zero.

## 11. Judge a defensive rule on drawdown, not on CAGR

A rule that holds cash or rotates into defensives will usually lose the CAGR race and still be worth running. Score
it on the risk side before you kill it:

- **max drawdown** of the rule's own equity curve against the benchmark's;
- **longest time underwater**, in months;
- **named crisis windows** (a credit crash, a pandemic half-year, a rate shock) — the rule's return in each against
  the benchmark's.

Measured for an ETF momentum rule against SPY: max drawdown `-21.7%` against `-50.8%`, 31 months underwater against
52, and positive in all three crisis windows (`+5.3% / +3.5% / +6.6%` against `-20.1% / -3.2% / -18.2%`). That is a
"drawdown defence at market-like return" claim — defensible and useful — where the same rule judged only on CAGR
would have been thrown away.

So state the claim in risk terms, and make the falsifier a risk condition too: "withdrawn if, in any window where
the benchmark draws down 10% or more, the rule's own drawdown is worse than the benchmark's" is measurable from the
curve alone, unlike "withdrawn if it underperforms".

## 12. Registration integrity: checksum the code AND the rule

A pre-registered rule whose implementation can drift is not registered. Two hashes, both enforced at startup:

1. **Code hashes.** Record sha256 of the monitor script and its wrapper in the registration file; the wrapper
   verifies them before running and, on mismatch, prints the file plus both hashes and exits non-zero without
   emitting numbers. Why: a monitor file was found overwritten with unrelated JSON in the same shared tree, and a
   drifted implementation reporting "OK" is worse than no monitor.
2. **Rule-parameter hash.** Hash the canonicalised rule and falsifier blocks (`json.dumps(..., sort_keys=True)`) so a
   threshold edit is detectable while a whitespace-only reformat is not. Without it, the file can say top-3 while the
   code keeps running top-5.

Supporting rules:

- **Prove the guard both ways:** clean tree exits 0, a one-line tamper exits non-zero naming the file, byte-for-byte
  restore returns to 0. A checksum guard tested only on the clean path has never been shown to fire.
- **Keep metadata out of the checksum map.** Putting `algorithm` / `enforced_by` alongside the `path -> hash` pairs
  makes a CLEAN tree fail with `enforced_by: missing`. Separate `checksums` from `checksum_enforcement`, and verify
  only keys that look like paths.
- **Decide the exit-code contract per job.** A withdrawn registration should exit non-zero so the scheduler alerts;
  a discovery-only watcher should print and exit 0. Mixing the two makes real alerts and scheduler noise identical.

## 15. The same-asset random-window null (the test that separates skill from drift)

Buy-and-hold (section 8) asks "did the rule beat holding the asset". This asks the sharper question: **did the rule
pick better windows than chance on that same asset in that same era**. A pooled t across a class cannot answer it,
because many rules holding one symbol at one time are one observation wearing many hats.

Construction, per trade:

- `window` = the symbol's own return over that trade's exact window, signed by the trade's side (a SHORT earns the
  negation), taken from the panel — not from the ledger's `gross_pct`, which is what you are testing;
- `null` = K~25 random windows of the SAME BAR LENGTH on the SAME symbol, drawn within ±365 days of the trade's
  start; `delta = window - mean(null)`, `t` across trades, plus the share of trades with `z > 1.96`;
- `beta` = mean(window / recorded net return) — how many times the asset's own move exceeds what the ledger booked.

- **Era-match the null, and say which null you ran.** An all-history null compares a recent bull-era trade with
  crisis-era windows and manufactures skill. Measured on one ledger: CRYPTO +2.12pp at t=3.20 all-history fell to
  +1.19pp t=1.85 era-matched; EQUITY 3.05 -> 2.15. Both then failed the family bar, and the ranking of classes
  changed. If you compute both, report both — the gap between them IS the regime finding.
- **Length is a BAR count, never calendar days.** `(exit - entry).days` used as an index length silently measures a
  7-calendar-day equity trade over ~5 bars and inflates every window return. Use `index_of(exit) - index_of(entry)`.
  Measured effect: ETF went from t=-2.45 ("reliably worse than random") to t=-1.76 (not a finding) and CRYPTO from
  2.00 to 2.68 — the same data, one off-by-convention bug, and an overstated claim retracted.
- **A ratio needs a denominator floor.** `beta` divided by recorded returns near zero produced a FOREX beta of
  -36.8x and CRYPTO/EQUITY 2.78/5.77; requiring `|recorded| >= 0.05pp` gave 2.12/2.30. Quote the floor with the ratio.
- **Pooling is pseudo-replication, and per-strategy non-overlap does not fix it.** Measured: a class board with
  non-overlapping n of 5,290-9,095 still showed t=8.0 (CRYPTO), 10.95 (EQUITY), 10.57 (ETF) against a Bonferroni
  bar of 3.76 — all three false positives of the same underlying drift. Report the pooled board, then the null, and
  treat the null as the verdict.
- **Same-bar trades are unmeasurable at daily resolution, not zero.** Count and report them: measured 30% of EQUITY,
  24% of ETF, 9% of CRYPTO trades entered and exited on one daily bar. They are precisely the trades an intrabar
  ordering test would settle, so dropping them silently biases the sample toward multi-day holds.
- **0% coverage is a claim to verify before you call a class unmeasured.** Ticker conventions differ between the
  ledger and the panel store (hub `EURUSD=X`, panels `EURUSD_X`); a whole class read as 0% coverage until an alias
  was tried, and it was the book's second-largest class (19,483 fills). Try case, suffix, `=X` -> `_X`, and
  `A/B` -> `A_B` variants, and print the resolved filename beside the coverage figure.
