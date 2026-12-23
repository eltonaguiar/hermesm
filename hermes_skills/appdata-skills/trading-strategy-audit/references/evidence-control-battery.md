# The evidence control battery

Run these controls **in this order** on any strategy ledger before quoting a single t-statistic. Each one has
killed edges the previous one let through; the order matters because a later control cannot rescue a ledger that
fails an earlier one.

Report every control's numbers even when they are unflattering. The deliverable is a defensible ceiling, not a
winner.

## 0. Ledger hygiene before statistics

Classify every strategy by whether its trades can be tested at all:

```
VERIFIABLE   = prices AND hold_days present on >=99% of trades AND exactly ONE cost_bps_rt value
PARTIAL      = prices on >=50%
UNVERIFIABLE = otherwise
```

Report the trade-weighted share immediately. A ledger where a quarter of trades are verifiable makes every
cross-strategy ranking a comparison of different data qualities, not of strategies. Check specifically for:

- `entry_px` / `exit_px` null on **every** row of a strategy — the price-identity test then cannot run at all,
  and "passed every other control" is not a result, it is an absence of evidence.
- a single strategy holding mixed `cost_bps_rt` values (e.g. 0 on most rows, 10 on the rest) — its headline is
  a gross number wearing a net label.
- cost values spanning a wide range across strategies in one ledger (seen: 0 to 60 bps, a 6,000x spread). Any
  net-based ranking across those rows is not like-for-like.

## 1. Dedupe identical series

Fingerprint each strategy by its trade sequence and group:

```python
h = sha1("|".join(f"{entry_ts}:{exit_ts}:{round(net_pct,6)}:{symbol}" for t in trades))
```

Duplicate ids under different names inflate both the count of "independent strategies" and the leniency of any
multiple-testing correction. Report ids -> distinct series, and list the duplicate groups by name so the
pipeline owner can retire them.

## 2. Non-overlapping t (the single most valuable control)

Greedy filter: accept a trade only when `entry_ts >= max(exit_ts seen so far)`. Then report **both**:

```
n_overlap, mean_net_pct, t_naive
n_nonoverlap, mean_net_pct, t_nonoverlap, overlap_ratio = n_overlap / n_nonoverlap
```

An overlap ratio of ~14 turns a naive t=14.5 into t=2.7. Overlapping windows are the most common way a ledger
manufactures significance, and a single-instrument rule with a fixed hold period is almost always overlapping.

## 3. Multiple testing over DISTINCT series

Count distinct series (step 1), not ids. Bonferroni threshold `alpha/N` two-sided; for N~220 that is t≈3.7, which
typically cuts a 59-name "survivor" list down to single digits. State the threshold you used.

## 4. Universe control (survivorship)

For each strategy list its symbol count and top symbols. A rule *named* cross-sectional that trades 3 symbols is
not cross-sectional — it is a bet on names chosen with hindsight. Quantify the premium by comparing the median
corrected t of broad-universe versions of the same rule family against the narrow ones; the gap is the price of
universe selection, not a better rule. Also watch for one instrument appearing several times under different
strategy names inside a single book — that is duplicated exposure, not diversification.

## 5. Cost basis normalisation

Re-price every trade to one convention per asset class before ranking: equity/ETF ~10 bps round trip, crypto
~40, futures ~8, bond ~6, FX ~4 (adjust to the repo's declared costs where they exist). Recompute net from gross
rather than trusting the stored `net_pct`. Families that look strong at 0 bps frequently fall below the
significance bar at 40.

## 6. Identify the price basis before any reconciliation

When a gate says prices do not reconcile, first ask *which basis the ledger is on*. Compare ledger `entry_px`
against both an adjusted and an unadjusted panel on the same dates and look at the median relative difference:

```
raw panel        median diff 0.116%   (within 25bps on 57%)
adjusted panel   median diff 8.857%   (within 25bps on 31%)
=> the ledger is on RAW / unadjusted prices
```

Consequences to state plainly: raw prices exclude dividends, so multi-period holds understate total return; and
a gate reconciling against the adjusted panel will fail a ledger that is internally consistent. Declare the basis
in-band (a sidecar declaration file is enough) so two agents cannot produce two different reconciliations and
both be right.

## 7. Buy-and-hold control (the benchmark people skip)

For a single-instrument strategy, compound its non-overlapping `net_pct` and compare with simply holding the same
instrument over the same window — the price path can be reconstructed from the ledger's own `entry_px`/`exit_px`.

```
strat CAGR = prod(1 + net_pct/100) ** (1/years) - 1
b&h  CAGR  = (last_exit_px / first_entry_px) ** (1/years) - 1
excess_pp  = strat - b&h
```

Expect the majority to lose. Two traps when reporting it:

- **Decaying instruments.** Beating buy-and-hold of VXX/UVXY (which bleed 38-73% a year by construction) is not
alpha; check whether the benchmark itself decays before crediting the strategy.
- **Direction.** Verify `side` before calling something short-volatility; a LONG row on a decaying instrument
  "beats" its benchmark only by losing less.

## 8. Out-of-sample split

Chronological 70/30 on the non-overlapping trades; require OOS t >= 2 **and** positive OOS mean. Add an
in-sample/OOS pair per candidate. A correction that only holds in the first 70% is a backtest artifact.

Also print 3-year (or per-regime) block means: a single split hides decay that blocks reveal (a strategy can be
+3.9% in one 3-year block and +0.7% with t=0.7 in the most recent one).

## 9. Clean-data replication

Rebuild the rule on an adjusted total-return panel with a fixed, liquid, non-hindsight universe and monthly
rebalance — no ledger, no overlaps, no survivorship. Grid the parameters (lookback x top-N x filter on/off).
Then treat the **best of N as its own bias**: OOS-split the winner.

Typical result and how to report it: 6 of 24 parameterisations beat the index in-sample, the best one loses most
of its excess out-of-sample (-2.9pp in-sample, +0.9pp OOS). Quote the OOS number as the ceiling and say the
in-sample best is a selection artifact.

## 10. Sizing sanity for whatever survives

If a family survives everything, convert it to a survivable position size before calling it tradable:

```
size = target_book_loss_pct / abs(worst_observed_trade_pct)
annual_contribution = size * mean_pct * trades_per_year
```

A short-volatility premium with a -82% worst trade sized to risk 2% of the book is a 2.4% position contributing
~0.5% a year — a carry trade, not a business. Say that instead of quoting the per-trade mean.

## Reporting shape

One funnel table, controls as rows, counts as cells (advertised -> dedupe -> non-overlap -> multiple testing ->
OOS -> universe -> benchmark -> clean-data). Then name the survivors and their remaining caveats. Never present a
nominal edge without the OOS number beside it, and never let a family that fails buy-and-hold appear as a
candidate.

## Turning a control into a gate (when the repo wants it enforced)

A control is worth gating only after it behaves in **both directions**. Every gate in this class should ship with
a fixture pair and the CI step must prove both:

- a bad input makes it exit non-zero (the gate can go red),
- a good input makes it exit zero (the gate is not just always red).

A gate that only has the pass case is decorative, and it will be discovered as decorative later, after people
trust it.

### Pitfalls that cost real time

- **A failing step earlier in the job silently skips yours.** GitHub Actions skips subsequent steps once one
  fails. If an unrelated gate ahead of yours is red, your new check never executes — mark it `if: always()` so it
  runs and reports regardless of upstream status. (The same trap hides the output of any "reports, does not
  block" step.)
- **A regex that scores a disclaimer as a claim.** A page saying "this is not a reliable edge", "annualisation is
  undefined", or "it does not claim an edge" is *refuting* the claim. Test a window (~160 chars) around each hit
  for negation words before flagging, or every honest page fails.
- **UI labels and attributed data read as claims.** "Min net CAGR" is a filter label; "annualised total returns
  from <vendor>" is third-party data. Suppress hits inside `min|max|filter|slider|source:|expense ratio` context.
- **Nested JSON defeats sibling-key checks.** Benchmark evidence usually sits in a sibling or ANCESTOR object
  (`results.<family>.SPY_buy_hold`), not next to the return key. Walk up the ancestor chain before declaring an
  offence, otherwise honest artifacts are flagged en masse (seen: 48 files, most false).
- **Never enable a noisy gate raw.** If a correct rule flags legacy debt (e.g. dozens of artifacts that genuinely
  report returns with no benchmark), check in a baseline file listing the current offenders with a reason and an
  owner, and fail only on NEW offenders or on baselined files that got worse. A gate that blocks every deploy gets
  ripped out within a day.
- **Verify the wiring, not just the tool.** A CLI flag can be added and never reached because the dispatch branch
  was patched at the wrong call site; the tell is that the negative fixture returns 0. Run the fixture after every
  wiring change.
- **Precision is part of correctness.** Before enabling, hand-inspect the largest remaining flags. If they are
  genuine (return keys, zero benchmark keys anywhere), say so and baseline them. If they are false, fix the rule
  first and report the before/after flag count per directory.
