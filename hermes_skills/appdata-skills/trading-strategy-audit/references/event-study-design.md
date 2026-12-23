# Event study design and the statistical checks that catch a fake edge

Use when a backtest claims "asset X after event Y" or when reviewing an event study a peer/agent produced.

## 1. Define the event from information available at t

- The event label must use only data known at the bar close that triggers entry: past return, volatility,
  volume ratio, range. **Never label on the outcome.** Selecting the top decile of *next*-bar return and then
  comparing next-bar return is circular - the positive difference is guaranteed by construction and says
  nothing about predictability.
- If the study is meant to be predictive, split it: event = f(features at t), target = return over (t, t+h].
- Matched controls come from the SAME timestamp so market-wide moves cancel: match on the features you would
  actually know at t (volatility percentile, volume ratio, liquidity bucket), 3-5 controls per event.
- Net of round-trip cost before looking at any p-value. Crypto/equity taker round trip: 10 bps minimum;
  also report 2x and 5x cost sensitivity.

## 2. Bootstrap p-value and CI must agree

The wrong formula (seen in generated reports):

    p = mean(|boot_diffs| >= |diff|)

`boot_diffs` is centred on the observed `diff`, so this returns ~0.5 for any real effect and can report
"not significant" while the CI excludes zero. Correct two-sided bootstrap p:

    p = 2 * min(mean(boot_diffs <= 0), mean(boot_diffs >= 0))
    ci = percentile(boot_diffs, [2.5, 97.5])

Consistency gate: if the CI excludes 0, p must be < 0.05; if they disagree, one of them is computed wrong.
Quote diff, CI, p together - never one alone.

## 3. Multiple testing is predeclared, not discovered

- Count every variant actually run (features x thresholds x universes x horizons) BEFORE looking at results,
  write the count in the report, and correct with Bonferroni or Benjamini-Hochberg at that count.
- A report that says "15 combos" in one table and divides by 25 in another has not counted - reconcile.
- Keep null results in the artifact. A study that only publishes survivors has an unknown denominator.

## 4. Panel construction pitfalls (they masquerade as hangs)

- Inner-joining symbols leaves a panel only as deep as the shallowest symbol: print `len(df)` and the
  common window before trusting a bar count.
- Per-timestamp boolean filters inside a loop over timestamps are O(n^2): on ~300k rows x ~30k timestamps
  this runs for many minutes with no output and looks dead. Vectorise first:

      panel['next_close'] = panel.groupby('symbol')['close'].shift(-1)
      panel['ret_1h']     = panel.groupby('symbol')['close'].pct_change()
      thr = panel.groupby('timestamp')['ret_1h'].transform(lambda x: np.percentile(x, 90))
      groups = {t: g for t, g in controls.groupby('timestamp')}

- Match in a dict of precomputed groups, not with `df[df.timestamp == t]` per winner.

## 5. Point-in-time features

- For entry-time attributes use the LAST COMPLETED bar strictly before the entry timestamp; never the current
  market cap or today's volume.
- Bucket cutoffs come from a predeclared training period (e.g. first 60% of picks by time), applied unchanged
  to the rest - full-sample quantiles leak the future into the labels.
- Report dropped rows and why (missing bars, unknown listing date); a silent drop is a selection effect.
- Show the old (leaky) labels beside the new (PIT) labels so the size of the look-ahead is measurable.

## 6. Honest reporting at small n

- n < 30 forward picks: descriptive only. Give a binomial CI for win rate and a pick-level bootstrap for
  mean/PF; do not call it an edge.
- State whether prices are upstream entry prices (possibly refreshed) or independent marks.
- A strategy-selection statistic (DSR/PBO) needs the true trial count; see pbo-and-variant-screening.md and
  the trial-ledger pitfalls in SKILL.md.
