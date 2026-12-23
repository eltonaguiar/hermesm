# Position-day evaluation: the unit of observation, and the date-column trap

Four ways an audit overstates an edge without changing a single row of data — counting
re-emitted rows as sample size, clustering on the outcome date, treating a row-identity column as
a position key, and applying a flat significance bar — plus the two write-time rules and the
pre-registration check that follow from them. Every one was found by re-running a "surviving"
strategy through an independent harness and getting a different answer.

Applies whenever a picks table re-emits a position across repeated scans (i.e. almost
always in a scanner-driven repo). A working harness lives at
`scratch/ev/pd_harness.py` in the audit workspace; it is portable — point it at a
`(timestamp, symbol, direction, pnl)` query and it emits every statistic below.

---

## 1. n is position-days, not rows

Rows are re-emissions. `COUNT(*)` is not a sample size. Measured rows-to-position-day
ratios in one production table: CRYPTO 5.4x, FOREX 13.7x, EQUITY **17.7x**, FUTURES 7.8x.

The canonical collapse:

| strategy | t on rows | t on position-days | rows | position-days |
|---|---|---|---|---|
| `stocks_rsi2_pullback` | 14.3 | **1.79** | 1,981 | 88 |
| `smart_money_consensus` | 26.7 | **1.89** | 1,467 | **5** |

A t-statistic on rows measures how many times the scanner re-ran, not how many bets
were placed. Report both numbers side by side so the inflation is visible.

---

## 2. Cluster on the DECISION date, never the EXIT date

The exit date is **determined by the outcome**. A position that keeps winning stays open
longer, so grouping by exit date correlates group membership with the payoff. It is
look-ahead dressed as clustering.

Measured on one strategy — identical rows, identical predicate, only the grouping column
differed:

| grouping | n | days | mean | naive t | **clustered t** | decay |
|---|---|---|---|---|---|---|
| `closed_at` (exit) | 248 | 134 | 0.8953 | 6.35 | **6.17** | 1.2646 → 0.5260 (−58%) |
| `recorded_at` (entry) | 321 | 151 | 0.7335 | 5.98 | **4.46** | 1.3108 → 0.1598 (**−88%**) |

With a 4.60 bar at n≥30, the exit-date basis **passes** and the entry-date basis **fails**.
The date choice decided the verdict, and it also halved the apparent decay.

The mechanism is visible directly in the data — mean `pnl_pct` by holding time:

| holding time | n | mean pnl |
|---|---|---|
| fast close (≤3d) | 1,744 | +0.3615 |
| mid (4–10d) | 243 | +0.9276 |
| slow (>10d) | 81 | **+1.9435** |

A 5.4× spread. Winners sit in the slow bucket, so their exit dates cluster later purely
because they won. **Run the table above before trusting any day-clustered result**: if
holding time predicts P&L, exit-date clustering is biased by construction.

---

## 3. A row-identity column is not a position identity

Before using any column as a dedupe or position key, run three counts — `COUNT(*)`,
`COUNT(col)`, `COUNT(DISTINCT col)` — and check *where* the nulls fall.

Two real columns that looked like natural keys and were both useless:

| column | nulls | distinct | verdict |
|---|---|---|---|
| `dedup_group_id` | **94,055 / 114,366 (82%)** — and NULL on *every* clean resolved row | 4,179 | marks rows already flagged `DUPLICATE`, not positions |
| `dedup_hash` | 0 | **114,366** | unique per row — a row identity, dedupes nothing |

A key that is null exactly where the usable sample lives is worse than no key, because
it looks authoritative. When no true position id exists, collapse to
`(DATE, symbol, direction)` and **declare the residual over-count as a schema gap** —
successive-day re-emissions of one open position still inflate n, and without a
position-id column the true position count is not recoverable from the table.

---

## 4. The kill gate: the bar scales with n AND with search size K

Cluster on the decision date, then compare the clustered t against a max-t bar from a null
calibration. **Do not use a flat bar and do not use a bar that varies only with n.** Both are
wrong, in opposite directions, and the error is large enough to flip verdicts.

Monte Carlo (5,000 trials/cell, Gaussian, 95th percentile of max-t across K strategies):

| n | K=17 | K=138 | K=635 |
|---|---|---|---|
| 5 | 5.30 | 9.09 | **12.63** |
| 10 | 3.53 | 5.00 | 6.08 |
| 20 | 3.08 | 3.99 | 4.65 |
| 30 | 2.97 | 3.73 | 4.27 |
| 100 | 2.83 | 3.45 | 3.89 |
| 250 | 2.78 | 3.40 | **3.80** |

99th percentile at K=635 runs ~0.5 higher (4.85 at n=30, 4.31 at n=250). Interpolate between
the n buckets; default to K=635 when the true search is unknown, since that is the conservative
end and the full strategy × class cell count.

Why a flat bar fails: at K=17 a flat 4.6 is **too strict** at large n, and at K=635 a flat 4.6
is **too lax** for n≤15 where the real bar is 6.1–12.6. Measured consequence — a flat 4.60 at
n=321 rejected a strategy whose true bar was 3.80, and the same flat bar would have accepted a
false positive at n=8. Also reject flat |t|>1.96 outright: at K=138 the chance of at least one
strategy clearing it under the null is ~99.9%.

## 5. Two gates a t-statistic cannot replace

Clearing the bar is necessary, never sufficient. Add both of these, and apply them **after** the
bar so the reason a strategy died is reported accurately.

**Decay gate — second half < half of first half ⇒ FAIL.** Split position-days in date order and
compare the two halves' means. A strategy whose edge has gone does not resurrect because its
historical average is still positive. Measured: a strategy clearing its bar at clustered t=4.46
collapsed from **+1.3108 in the first half to +0.1598 in the second (−88%)** and was killed by
this gate alone. The honest one-line characterisation of such a case is **"statistically
significant and economically dead"** — report both halves rather than a single mean.

**Direction gate — one side < 5% of position-days ⇒ FAIL (exposure, not a strategy).** A
"strategy" that only ever goes one way is a directional bet wearing a strategy label. Measured:
the same survivor was LONG 304 / SHORT 17. Report the split always; a large one-sided imbalance
means the result is about the asset's drift, not the signal.

## 6. Before writing anything: check the target table survives

Pick the write target by evidence, not by name. A table that is rebuilt on a schedule will
destroy every row you write into it.

```sql
SELECT TABLE_NAME, CREATE_TIME FROM information_schema.TABLES
 WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME IN ('<candidate>', '<other>');
SELECT NOW();
```

If `CREATE_TIME` is hours before `NOW()` while the table holds a long history, it is being
`DROP TABLE`d and rebuilt by an upstream job — **READ ONLY**. Measured: one ledger's
`create_time` was 06:34:46 against a clock of 09:28:55, i.e. a 6-hourly full rebuild; anything
written there is gone within the interval. Prefer the append-only upstream table the rebuild
reads from, and confirm it survives (`create_time` matching its first row, not today).

Two more write rules, both from a measured production bug:

- **Never write NULL into a column of a UNIQUE key.** MySQL treats NULLs as distinct, so a
  composite unique index containing a NULL column never collides and `INSERT IGNORE` re-appends
  forever. Measured: a 151M-row table reached that size because its
  `UNIQUE (symbol, direction, source_system, signal_timestamp)` was defeated by
  `signal_timestamp` being NULL on ~100% of recent rows (19,995 of 20,000), while the same feed
  was only ~3% unique. Check with `COUNT(*)` vs `COUNT(col)` before trusting any dedupe index.
- **Never hand-roll the INSERT.** Route new rows through the repo's existing sync script so the
  downstream derive/flag jobs see them, and make them removable wholesale with a single
  `DELETE ... WHERE source_system = '<tag>'`.

## 7. Pre-register only signals whose columns exist

Before promising a candidate is "testable", open the data store and confirm each column the
signal needs. A candidate that requires a field the database does not have is not testable, and
the honest verdict is **KILLED on data**, not a failed backtest.

Measured: a pre-registered crypto signal needed `open_interest` for a z-score and a 7-day change.
The funding database had `funding_rate` and four long/short ratio columns but **no open-interest
column at all**, so two of three entry conditions were unevaluable. Two further checks would have
caught it in five minutes: the data covered 60 days and the hypothesis concerned a regime stretch
that was not in the window; and the surviving funding condition fired on 30 symbol-days out of
1,031 evaluable — **all 30 in a single symbol**, which the concentration guard rejects before any
t-statistic is computed.

**Never loosen entry conditions after seeing the data** to keep a candidate alive. That is the
one move the whole harness exists to prevent; record it as a data kill and move on.

## 8. Result worth carrying forward

Run across nine asset classes on the full cleaned corpus with calibrated bars, **not one cleared
its bar** on the entry-date basis:

| class | position-days | clustered t | bar (K=635) |
|---|---|---|---|
| FUTURES | 1,481 | **2.51** (closest) | 3.80 |
| CRYPTO | 7,884 | 0.81 | 3.80 |
| EQUITY | 742 | 0.71 | 3.80 |
| BOND | 108 | 0.40 | 3.89 |
| FOREX | 1,211 | 0.32 | 3.80 |
| MEMECOIN | 28 | 0.29 | 4.35 |
| ETF | 371 | **−2.06** | 3.80 |
| PENNY_STOCK | 13 | **−4.84** | 5.46 |

The honest state for every class was **INSUFFICIENT HISTORY** (0.78 years against a 5-year
minimum) and **NO EDGE DETECTED**.

Two things that stay true regardless of which bar is used. **(a) A positive mean with a low
clustered t is a concentration artefact, not a weak edge** — measured EQUITY mean **+2.12%** with
clustered t **0.71**, carried by a handful of extreme days and one ticker at 28.5% of P&L. Always
report mean ex-top-symbol alongside the mean. **(b) A significantly negative class is a
finding in its own right** — ETF (−2.06) and PENNY_STOCK (−4.84) are the only results in the whole
corpus with statistical content, and saying so is more useful than silently dropping them.

## 9. Searching variations: the baseline is the test, variations are diagnostics

"Build variations to see if any edge" is the request that most easily lowers your standards instead of
raising the evidence. Two rules keep it honest.

- **The baseline is the test.** A strategy's honest result is its unfiltered clustered t. Variations
  (direction split, holding bucket, confidence tercile, time half, symbol subset) are *diagnostics* that
  explain why the baseline looks the way it does.
- **Never promote on a subset.** Baseline fails and `hold>10d` passes is a post-hoc slice of the same
  rows — report it as **SLICING**, not as a discovery. A variation search that promotes slices reproduces
  exactly the overfit the original audit was trying to remove, one level down.

Keep the grid **fixed and one-factor** — baseline + LONG/SHORT + three holding buckets + two confidence
terciles + two time halves + top/ex-top symbol ≈ 12 cells per strategy. A factorial explosion is
uninterpretable and makes K unattributable, and K is the only thing that sets the bar.

Recompute the bar for the scan's real K. For 72 strategies × 12 cells (K≈864) the max-t p95 is:

| n | bar |
|---|---|
| 25 | 4.61 |
| 50 | 4.18 |
| 100 | 4.01 |
| 250 | 3.89 |

Note this is *stricter* than the single-strategy bar (3.80) and much stricter than the fast path of
testing two strategies (K=19 → 3.01). Under the null, a K≈864 scan is expected to produce **~43 results
above 1.96** and **~2.3 above 3.0** — so "we found something above 3" is not a finding, it is the
expected count.

**Recompute the null bar yourself before using it as a gate.** A threshold you did not compute is a
hypothesis. A vectorised numpy Monte Carlo (1–2k trials, max of K studentized t's per trial) reproduces
the whole table in seconds. Measured: 15 of 15 published cells matched within 0.30 when re-derived
independently — a good outcome, but one only knowable after running it.

If the bar came from work you delegated, verify it before it gates anything. Corrupted prose in a
deliverable (`pprox` for `≈`, `$lpha$` for `α`) is a hint the numbers came from a small model, and a
kill gate is the worst thing to inherit unexamined — a bar that is subtly too low silently promotes
everything downstream of it.

## 10. Payoff shape: the gate a t-statistic cannot see

A high win rate with an enormous clustered t is the signature of a **capped-win / unbounded-loss**
book, not of an edge. Take-profit is close, stop-loss is wide or absent, so most positions hit the cap
and almost none hit the stop. Every statistical gate above passes it, and it still cannot be traded.

Measured on three books in one class — every win landed in a narrow positive band, every loss was
unbounded:

| strategy | WON | win range | LOST | loss range | P&L/trade | −100% events that erase it |
|---|---|---|---|---|---|---|
| A | 1,153 | +0.068% → +3.843% (0 negative) | 6 | −100% → −0.081% | +0.774% | **≈ 9** |
| B | 1,827 | +0.050% → +3.644% (0 negative) | 46 | −0.640% → −0.011% | +0.683% | ≈ 12.8 |
| C | 1,078 | +0.000% → +3.644% (0 negative) | 124 | −0.917% → −0.001% | +0.630% | ≈ 7.6 |

Clustered t on strategy A was **13.50**. That number is real arithmetic and it is measuring the
*distance to take-profit*, not an edge. With only 6 recorded losses — one of them −100% — the sample
cannot price the tail; ten further −100% events take the book from +0.774% to −0.088% per trade.

**So the gate to add is: is the loss tail bounded?** Concretely, compute how many worst-case events
erase the cumulative P&L (`total_pnl / worst_loss_magnitude`) and report it next to the win rate. A
book that dies to single-digit tail events is a **short-volatility exposure**: magnificent until it
isn't, and unsizeable, because position size is set by worst case and the worst case is unbounded.
State it that way rather than quoting the win rate.

## 11. Profiling pnl by status before claiming a data defect

When a win rate looks impossible (99%+), the instinct is "the losses are missing." Usually they are
not, and publishing that costs a retraction. The cheap disproof is one query:

```sql
SELECT status, COUNT(*) n, SUM(pnl_pct IS NULL) null_pnl,
       MIN(pnl_pct) mn, MAX(pnl_pct) mx, AVG(pnl_pct) av,
       SUM(pnl_pct = 0) zeros, SUM(pnl_pct < 0) negs
  FROM <picks_table>
 WHERE strategy = '<name>'
 GROUP BY status;
```

Read it in this order:

1. **Are the wins genuinely positive?** `negs = 0` on WON rows means the status is honest and there is
   no corruption to explain — go to the payoff-shape check in §10 instead of hypothesising missing rows.
2. **How large is the excluded status?** A `status IN ('WON','LOST')` filter silently drops `EXPIRED`
   and `CLOSED`. Measured: 148 EXPIRED rows of which 142 had NULL pnl. Check that bucket explicitly; if
   it mostly holds NULLs the exclusion is correct, and if it holds real negative pnl the filter is the bug.
3. **Do the losses that exist look catastrophic?** A handful of losses averaging −33% with one at −100%
   is a truncated *tail*, not a truncated population.

Also test the competing explanation before blaming the quality filter: a `clean_status`-style guard that
is suspected of stripping losses is disproved by cross-tabbing it against status. Measured — WON 80.5%
retained vs LOST 82.3% retained, win rate *falling* 49.5% → 48.9% after the guard. The guard removed
slightly more wins than losses; it was not the mechanism.

## 12. Correcting a published audit claim

When a delivered artefact turns out to be wrong, correct it in place and **record the retraction where
the claim appeared**, rather than deleting the sentence. A silent edit leaves the report internally
consistent and historically false; a visible withdrawal line lets a reader see that the item was
checked twice. Keep the withdrawn text in a `Withdrawn`/`Retracted` list at the weight of the results,
with one clause of what replaced it — and propagate the correction to every downstream section that
rested on it (the per-item verdict, the recommendation, and the "what would change this" list), not
just the paragraph where the number first appeared.
