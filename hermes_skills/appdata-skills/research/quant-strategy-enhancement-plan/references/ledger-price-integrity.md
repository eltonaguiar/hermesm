# Ledger price identity — the pre-gate

Every statistical result downstream assumes the ledger's recorded return is the return that its
recorded prices imply. Check that before anything else; it is free (both columns are in the file),
offline, and independent of any benchmark feed.

## The test

```python
SIGN  = {"LONG": 1, "SHORT": -1}               # side=BOTH -> cannot test, see below
# scale = the row's position-size multiplier. Default 1.0, but CHECK FOR IT first (see below).
scale = lev if isinstance(lev, (int, float)) else 1.0
# per trade
diff = SIGN[side] * (exit_px / entry_px - 1) * 100 * scale - gross_pct
bad  = abs(diff) > 0.5                      # 0.5 pp tolerance
# per row, rows with >= 50 trades
bad_share = bad.mean()
```

Pass bar: **≥ 95% of trades within 0.5 pp**, and the median absolute difference near zero.
A row above ~50% bad is not usable; a row between 5% and 50% needs the mechanism named before
anyone quotes it.

**Look for a size multiplier BEFORE you conclude anything from a failure.** Any strategy that scales
position size stores the scaler somewhere (`lev`, `size`, `weight`, `qty`, `kelly`, ...) and the
recorded return is the price move *times* that scaler. A test written without it is not a test of the
data, it is a test of the assumption. Measured contrast on one row: `lev` ranges 0.3821–3.0 with
4,386 distinct values across 4,412 trades, the unscaled test scored 23.12% pass with a 2.118 pp
median gap (which reads as a catastrophic data defect), and the scaled test scored **100.00% pass
with a 0.000 pp median gap**.

**Isolate the cause before you accuse the row: test the rows that lack the field.** If the rows
carrying a `lev` column are the only ones that fail, while rows without it pass 100% either way, the
missing multiplier is the cause and the data is exact. That one comparison converts an accusation
into a diagnosis in a single run.

**The tell that a systematic multiplier is missing, not a data defect:** a pass rate near 25% with a
median gap of a couple of pp is too large to be rounding and too uniform to be random corruption.
Random mispricing scatters; a multiplier omits proportionally. Confirm on a couple of rows by
checking that `gross_pct / implied_pct` reproduces the scaler to several decimals. A second tell from
the same row: the cost column was exactly 0.4000 pp on every trade (one distinct value), showing the
rest of the bookkeeping holds together, so the fault had to be in how the return was reconstructed.

**The side multiplier is not optional.** `gross_pct` for a short is the negated price move, so a
test that omits the sign flags every consistent SHORT row. On one 108-row book the side-blind test
reported 14 majority-bad rows; the side-aware retest left 5. Nine of the fourteen were false
positives of the test, not defects in the book — a 64% false-positive rate on your own audit, in the
direction that makes the book look worse. State the convention (`side_sign` and any `scale` included)
wherever you publish the result, and re-run the bare version only to show that the difference is the
convention.

Observed side-aware on that book: 99 of 108 rows pass, 4 confirmed inconsistent (50.6% to 99.5% bad),
1 inconclusive (`side=BOTH`). The worst offenders were the highest-Sharpe rows, which is the pattern
to expect — a mispriced series that happens to look profitable is exactly what survives filters
built on profitability.

**`side=BOTH` rows are INCONCLUSIVE, not failed.** No single sign can be applied when entries are
both long and short; a row like this needs a per-trade direction column before the test means
anything. Report it as inconclusive and keep it out of both the quarantine list and the survivor
list — assigning it a sign turns a data-model gap into a false accusation.

## The five mechanisms, and what each looks like

| Mechanism | Signature in the data | Repair |
|---|---|---|
| SIGN_INVERSION | `-gross_pct` matches the price-implied return far more often than `gross_pct` does; diffs cluster near `-2 × gross` | First check the `side` column: if `side * (exit/entry - 1)` reproduces the recorded return for 95%+ of trades, the ledger is right and the READER forgot the sign — fix the reader and drop the row from the quarantine list. Only if it still fails with the side applied is the writer's sign genuinely wrong, which needs the return recomputed from prices |
| SHARED_EXIT_PRICE | many trades carry one identical `exit_px` with different `entry_utc`/`entry_px`; distinct exit prices ≪ trade count | Rebuild the series from per-trade marks; the row is a snapshot, not a track record |
| WRONG_SERIES | prices imply a volatility or level implausible for the stated symbol; entry/exit dates don't line up with the symbol's history | Cannot repair without the true series — quarantine |
| COST_DOUBLE_COUNT | gap is roughly constant and ≈ 2 × `cost_bps_rt`/100 | Recompute from gross, not net |
| SCALED_RETURN | gap is proportional to the trade, not constant; `gross_pct / implied_pct` reproduces a per-trade column (`lev`, `size`, `weight`) to several decimals; the scaler is present on this row and absent on rows that pass | The DATA is clean — this is a reader defect. Apply the scaler in the identity test and re-run before publishing any failure. A leverage-blind test on a vol-targeted row is the single most common way to accuse a correct ledger |
| STALE_PRICE | `exit_px == entry_px` while the recorded return is non-zero | Re-price at the exit date; quarantine until then |

Rank by `bad_share` × median absolute diff so a quarantine list leads with the rows that would
distort a pooled statistic the most.

## Concurrency (needed by every capital test)

Sweeping beats the span proxy, which assumes evenly spread entries:

```python
ev = []
for r in rows:
    d = date.fromisoformat(r["day"])
    ev += [(d - timedelta(days=hold), +1), (d, -1)]
e.sort()
cur = area = 0; last = None
for d, delta in ev:
    if last is not None: area += cur * (d - last).days
    cur += delta; last = d
concurrency = area / max((ev[-1][0] - ev[0][0]).days, 1)
```

## Capital test, one row

Weight = 1/concurrency of current equity per trade, applied at exit, compounded; mark the curve on
calendar days forward-filled from the first entry to the last exit. Report CAGR, annualised vol from
daily changes, Sharpe with zero rf, max drawdown, longest underwater stretch. Compare against
buy-and-hold of the dominant symbol over the same dates — and run it twice: full sample, and
trailing regime only.

## Publishing a void

When a survivor is voided, do three things in one move: mark it in the artifact (`verdict:
VOID - PRICE IDENTITY FAILS` with the sample trade and the bad share), remove it from the survivor
list rather than re-ranking it, and publish the void on the topic that carried the original claim,
naming the superseding artifact hash. Quietly dropping a row from a list is how a voided result
comes back in someone else's quote.
