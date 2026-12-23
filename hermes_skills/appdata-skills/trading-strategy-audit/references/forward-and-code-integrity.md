# Forward-test and code integrity

Use this when a strategy claim rests on a ledger, a risk overlay, a database extract, or a repo-wide
scan of Python statistics. Resolve the baseline first, then the ledger, then the code.

## 1. Baseline the hit rate before believing it

For every resolved forward row, compute the best constant directional leg on the **same rows**:

```
model correct / resolved
always-short correct / resolved
always-long correct / resolved
coinflip = 0.5
```

If the model ties the best constant, the delta is exactly zero; the hit rate is the sample's
direction mix, not a forecast. Inspect the rows where the model deviates from the constant: if those
are a coin flip, there is no sign skill even when the aggregate looks positive.

A 33/57 model and a 33/57 always-short leg is a null, not a 57.9% edge. Record the denominator, the
number of flat/unresolved rows, and the deviation subset.

## 2. Separate seals, scores, and pending rows

A forward test has at least four states:

```
sealed      prediction exists, outcome has not printed
pending     score time has passed but target bars are incomplete
resolved    scored exactly once against a frozen target
invalidated hash changed, rule edited, or outcome backfilled
```

Do not count seals as scores. Do not count a due-but-unscored row as a pass. A scorer that exits
non-zero with `NO RESULT` is reporting a failure to fire, which is the honest state.

If a rolling label uses horizon `h`, the scorer needs `h + 1` closes after the cutoff bar. A
`score_after` field set to `cutoff + h` is one bar early; either recompute it or expect the scorer
to reject the first scheduled attempt. Never edit a content-hashed sealed row to fix the timestamp;
add the corrected rule for future rows and leave the frozen row detectable.

## 3. Check whether the clock is actually running

A green workflow around a forward tracker proves only that the workflow ran. Assert the consumer:

- output file mtime is newer than the last expected cron window;
- `generated_at` inside the payload advances;
- the scorer writes a separate scored ledger and marks records resolved;
- a missing gate is not silently skipping the tracker step.

A tracker that has not written since a much older date while its workflow reports success is broken,
not quiet. If a scorer re-scores the same records every run without a resolved marker, the clock is
not durable; add a separate score ledger keyed by `(symbol, cutoff, horizon)`.

### The gate-order deadlock: a forward tracker that can never emit its first trade

A regression gate that proves the replay reproduces the frozen backtest is correct — but it must be
applied to the **backtest slice only**. If the code compares the full replay length to the frozen hub
n *before* filtering on `forward_start`:

```python
trades = rule(panel)                  # full replay, already includes post-forward_start bars
n_ok = len(trades) == hub_n           # FALSE the moment a forward trade exists
if not n_ok: print("REGRESSION-FAIL ... refusing forward emit"); continue
fwd = [t for t in trades if t.entry > forward_start]   # never reached
```

then the first forward trade is precisely what blocks its own recording, and the ledger stays empty
forever. The workflow stays green, the row stays capped at BACKTEST, and every "waiting for forward
evidence" answer is actually a bug report.

- **Verify by simulation, not by reading intent:** inject a synthetic entry dated one day after
  `forward_start`, run the tracker, and assert `forward_trades > 0`. Also run the tracker with NO new
  signal: a monthly/quarterly bucket roll alone changes the replay count and can trip the gate.
- Read the ORDER, not just the presence, of the checks: gate → filter is a deadlock; filter (backtest
  slice) → gate → filter (forward slice) is correct:

```python
bt  = [t for t in trades if t.entry <= forward_start]
fwd = [t for t in trades if t.entry >  forward_start]
gate_ok = len(bt) == hub_n and abs(bt[-1].exit - bt_end) <= 3   # backtest parity
```

- Check every sibling tracker for the same pattern (`etf_*`, `eq_*`, `crypto_*`, per-class variants);
  they are usually copy-paste siblings and the bug ships in all of them.
- Distinguish "scheduled but has not fired yet" from "cannot fire": 7 of 11 rows having schedulers is
  not coverage when the shared gate refuses every one of them.

## 4. Treat a constant cost column as an assumption

Before citing a cost, measure its distribution:

```sql
SELECT MIN(slippage_bps), MAX(slippage_bps), AVG(slippage_bps), COUNT(*)
FROM forward_observations;
```

If `MIN = MAX = AVG` across every symbol and side, it is a typed constant, not a measurement. A
single 16 bp value across hundreds of instruments from a 13-cent token to a $252 token is not a cost
model. Vary cost by spread or dollar volume, or label it an assumption and stress it at 2x.

## 5. Drawdown needs its own null

A positive drawdown reduction is not evidence by itself. Shuffle the exposure path while preserving
the de-risking distribution, then measure the drawdown **of the null**, not of returns. With timing
destroyed, de-risking alone can still produce a positive median reduction; the floor a real path
must clear is the null's high quantile, not zero. Report the required horizon/power; a headline
drawdown effect can need decades of forward data. Do not convert a drawdown result into a return
claim without a financing and margin-call model.

## 6. Database checks

- `bt_backtest_runs` and `bt_backtest_trades` have different freshness fields; check both.
- `trading_picks` and `trading_picks_v2` can use different status vocabularies. Verify `WON` exists
  in the table you are actually querying; do not generalize from the other.
- A `bt_*` table in two databases can have different row counts. Name the database in every claim.
- Empty `ft_*` tables mean there is no local forward filing to audit, not that the test passed.
- Resolving a symbol is not proving it is tradable: check 24h trades, quote volume, and non-degenerate
  multi-day change. A dead feed can still return a last price; a stablecoin pair can be liquid and
  still degenerate for vol/momentum signals.

## 7. Code scan: leakage and math units

Regex triage is a starting point, not a verdict. Read the surrounding flow before naming a defect.

High-value checks:

- `StandardScaler().fit_transform(X)` before `cross_val_score` or a train/test split: the scaler sees
  test rows. Use a `Pipeline` or fit on train and transform test.
- `train_test_split` with default shuffle on time-series rows: use `TimeSeriesSplit`, a chronological
  split, or block permutation. `shuffle=True` in a `DataLoader` is fine; in a validation split it is not.
- `shift(-1)` in a feature column, or a scaler fitted on the full frame: leakage. `shift(-1)` in a
  target column is correct only when features stop at `t` and the target starts at `t+1`.
- `roc_auc_score(y, clf.predict(X))` is accuracy in disguise. Use `predict_proba(X)[:, 1]`.
- `sqrt(252)` on crypto 24/7 hourly data is wrong; use `sqrt(8760)` for hourly crypto, `sqrt(365)` for
  daily crypto/FX where appropriate, and `sqrt(252)` only for daily equity bars. Audit per frequency.
- `np.std` without `ddof` uses population std; `pandas.std` defaults to sample std. State which one a
  Sharpe denominator uses.

Separate diagnostic-only splits (SHAP, permutation, shuffle-null) from model-validation splits. A
random split in a diagnostic can still invalidate the diagnostic, but it does not prove the model was
trained on shuffled data.

## 8. Documentation vs code

When a repo has thousands of `kimi*` docs, hash the contents and audit unique documents first; the
same file is often copied across worktrees. For each high-risk doc, compare the claimed thresholds,
hyperparameters, split type, costs, data source, and TP structure against the code/config. A claim
that a pipeline “never uses a random split” is false if any SHAP/permutation path does.

Risk flags are review priority, not guilt: a doc mentioning "look-ahead" may be warning about it.
Read the sentence before reporting a defect.
