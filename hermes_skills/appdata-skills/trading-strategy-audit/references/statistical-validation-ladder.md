# The five-gate validation ladder for a backtest ledger

Run every gate, in this order, on any trade ledger before quoting a t-stat or calling something a
candidate. Each gate catches a failure the previous one cannot see. A strategy that fails a gate is
not "weak" — it is unmeasured, and its number must not appear in a summary.

## Gate 1 — price identity (is the row internally consistent?)

Side-aware implied return from prices must equal the recorded return:

```
implied = side_sign * (exit_px / entry_px - 1) * 100      # side_sign: LONG +1, SHORT -1
pass if |implied - recorded_gross_pct| <= max(0.05 pp, 2% of recorded)
```

- A row with `side=BOTH` has no single sign, so it cannot be tested this way — report it as inconclusive
  rather than passing or failing it.
- Report the pass fraction per strategy, not a boolean. Mixed results (e.g. 6.6% pass) mean the strategy's
  gross P&L is not derivable from its own prices and every downstream statistic is void.
- **Passing is necessary, not sufficient.** A strategy can reconcile perfectly and still be worthless
  (see gates 3–5). Never stop here.

## Gate 2 — dedupe by series fingerprint (are these actually different strategies?)

Ids lie. Two ids can carry the identical trade series.

```python
fingerprint = sha1("|".join(f"{t.entry_ts}:{t.exit_ts}:{round(t.net_pct,6)}:{t.symbol}"
                            for t in sorted(trades)).encode()).hexdigest()
```

- Group by fingerprint; keep one representative per group, ranked by its best test statistic.
- Report `ids` vs `distinct series` separately. Every multiple-testing correction must use the DISTINCT
  count, or it is too lenient. Duplicate ids inflate any "N independent strategies" claim.

## Gate 3 — non-overlapping trades (is n real?)

Overlapping windows multiply the sample without adding information, and t is inflated by roughly
sqrt(overlap). Greedy filter, then recompute:

```python
picked, last_exit = [], ""
for t in sorted(trades, key=lambda x: x.entry_ts):
    if t.entry_ts >= last_exit:
        picked.append(t); last_exit = max(last_exit, t.exit_ts)
t = mean([x.net_pct for x in picked]) / (stdev(...) / sqrt(n))
```

- Always report `n_overlap`, `n_nonoverlap`, and `overlap_ratio` together. Measured in the wild: a
t=14.5 on 1,859 rows became t=2.71 on 127 non-overlapping trades, a 14.6x overlap. Quoting the naive t
is a factual error, not a rounding difference.
- A strategy that needs an overlap ratio above ~3 to look significant has already failed.

## Gate 4 — multiple testing (how many chances did you take?)

With N distinct series tested, the family-wise error rate is what matters:

```
per_test_alpha = 0.05 / N            # Bonferroni
t_threshold    = NormalDist().inv_cdf(1 - per_test_alpha / 2)   # ~3.69 at N=219
```

- Report both counts: how many pass a naive `t >= 2` screen, and how many clear the corrected
  threshold. The gap is the size of the selection effect and is the single most honest number about a
  strategy zoo.
- Screening on `n >= 50` and `t >= 2` is a pre-filter, not a result.

## Gate 5 — chronological out-of-sample split (does it still work later?)

Take the non-overlapping trades, split by time (70/30 is enough), and test each half separately:

```
in-sample  = trades[:int(0.7*n)]     oos = trades[int(0.7*n):]
verdict    = OOS-OK    if oos_t >= 2 and oos_mean > 0
             OOS-WEAK  if oos_t >= 1
             OOS-DEAD  otherwise
```

- A strategy whose OOS mean is materially below its in-sample mean has decayed; one that flips sign or
drops to t<1 is a backtest artifact.
- Report the held-out `n`. An OOS-OK on 8 held-out trades is noise with a good label, not evidence —
exclude it from any candidate list and say why.

## Smell tests that outrank a t-stat

These flag a mechanical error before any statistics are worth computing:

- **One symbol, one fixed hold, huge annualised return.** Compounding a fixed 21-day hold implies
  ~17 periods a year; a +7%/trade mean implies +130-160% a year on a single asset. That is the signature
  of the signal and the fill sharing the same bar (look-ahead), not of edge.
- **A bench of strategies whose entire universe is one asset class.** Different names over the same
  underlying are one bet; the effective number of ideas is the number of distinct underlyings.
- **A rule described as a proxy** (`QQQ vs SPY` standing in for SPDR sectors) — evidence does not transfer
  to a different instrument set, and the registration must say so.
- **`required_n` far below the evidence already collected**, or a falsifier that cannot trigger inside a
  reasonable forward window. Both make the acceptance test decorative.

## What a survivor is worth

Passing all five gates produces a CANDIDATE, never a recommendation. The output that matters is a forward
registration fixed before the first live bar: rule, side, horizon, cost assumption, `required_n`, and a
falsifier that can actually fire. Until forward evidence reaches `required_n`, the position is zero.

## Reporting shape

Write a machine-readable artifact per gate (`price_identity.json`, `dedupe_multiple_testing.json`,
`nonoverlap_t_all_strategies.json`, `oos_split_survivors.json`) with the method string inside each file —
a later reader must be able to reproduce the statistic without reading your session. Then state the
survivor count in one line: `223 strategies -> 9 clear the corrected threshold -> 5 survive OOS`.
