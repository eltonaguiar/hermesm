# Rolling up the trading ledger: what the numbers actually mean

Measured against `ejaguiar1_stocks.bt_backtest_trades` on 2026-12-22. This is the methodology
record for `rb_*` tables in `ejaguiar1_backups`, and the list of traps that make a naive
strategy leaderboard wrong.

## The table is not what the catalog says

- `information_schema.TABLE_ROWS` claimed 27.2M rows. A real count of the id buckets gives
  **39.2M** — 30% low. Never size a scan from the estimate.
- Only **11.6%** of rows are resolved (`pnl_pct IS NOT NULL`): 4.53M of 39.2M.
- **572 strategies have zero resolved rows**, holding **19.2M rows** — roughly half the table.
  In a 2M-row slice, only **18%** of rows had both `entry_price>0` and `exit_price>0`, so most
  rows cannot be price-verified at all.

## The bug that invalidates the obvious metric

`pnl_pct` is **inconsistently scaled**. Two real rows:

| symbol | direction | entry | exit | true move | stored `pnl_pct` |
|---|---|---|---|---|---|
| BNBUSDT | LONG | 438.7000 | 441.77857143 | +0.7017% | 70.1749 |
| XRPUSDT | LONG | 0.7503 | 0.7419 | −1.1167% | −1.1167 |

Over 40 recent rows of one strategy the ratio stored/true had **median 1.000 and mean 35.65**,
with **35% at exactly 100×**; across a 2M-row slice it was 1.0%. So the column mixes percent and
percent×100, sometimes within the same strategy and week.

Consequences:

- **Averages and sums are wrong by up to 100×** and are not comparable across strategies.
- **Profit factor is also wrong**, because gains and losses can be in different units — a
  strategy whose winners are stored ×100 and losers ×1 gets a fantasy PF.
- Any leaderboard built on `pnl_pct` alone is unusable. This is why the v1 rollup's headline
  numbers (e.g. "avg +16.9%/trade") were retracted.

### The fix

Recompute from prices, never trust the column:

```sql
((exit_price/entry_price) - 1) * 100 * CASE WHEN direction IN ('LONG','BUY') THEN 1 ELSE -1 END
```

`rb_v2_*` uses that expression, reports `n_priced` (how many rows it could verify) and
`n_scale_anomaly` (rows where the stored value is ~100× the price-implied one, 95–105 band), and
keeps `sum_pnl_raw` only so the two can be compared.

### Validation that settles it: r = 0.990 after excluding the anomaly

Pearson correlation between stored `pnl_pct` and price-implied pnl, window id 20.0M-22.0M:

| subset | n | r |
|---|---|---|
| all recomputable rows | 256,567 | 0.211 |
| \|stored\| < 20 | 193,432 | 0.900 |
| \|stored\| < 5 | 118,708 | 0.990 |
| \|stored\| < 2 | 21,361 | 0.992 |

So the ledger is *not* noisy: once the discrete 100× subset is excluded, the stored column
agrees with the prices almost perfectly. The naive r of 0.211 is itself a trap — Pearson is
dominated by outliers, and 1,614 rows at 100× (0.63% of the window) drag it to the floor.

What that means for the affected strategies specifically: the anomaly is *concentrated*, not
spread. `VolumeDivergence_ReversalStrategy` has 15,525 anomalous rows out of 48,340 priced
(32%), which is why its headline moved from PF 5.90 to 0.98. Most strategies are untouched.

The practical rule: recompute always, cheap and harmless; then check the anomaly share *per
strategy*, because a strategy-level average is what gets quoted, and one strategy can be a third
garbage while the table as a whole is fine.

## Rules for publishing a strategy number

1. **Never publish `avg_pnl` or `sum_pnl` from `pnl_pct`.** Use the price-implied value, and say
   which one it is.
2. **Never publish a win rate over all rows.** The denominator is `n_resolved` (or better
   `n_priced`), never `COUNT(*)`. A NULL pnl is "unknown", not a loss.
3. **Show the sample beside the number.** With 253 strategies over 500 resolved trades and 572
   with zero, a PF without `n` invites the small-sample mistake: 106 strategies showed 90–100%
   win rates on **13,471 resolved trades between them** — noise, not edge.
4. **Profit factor needs both sides in the same unit** (see above) and needs costs modelled
   before it means anything; a gross PF of 1.28 on 1.7M trades is not a tradable edge.
5. **Deduplicate before counting.** Duplicate rows exist: same symbol, direction, entry_time,
   exit_price and pnl repeated dozens of times. Counts and win rates inflate accordingly.
6. **Treat anything unverifiable as unverified**, and carry that label into the table rather
   than dropping the rows silently (82% of one slice had no usable prices).

## What is worth keeping from 57 GB

- Per (strategy, asset_class) and per (strategy, month): n_resolved, n_priced, wins over priced,
  price-implied sum/avg, gain and loss sums, PF, first/last trade. That is a few hundred KB.
- An inventory of the 477 tables with row estimates.
- A record of the anomalies themselves: how many rows were 100×, how many unpriceable.

## Second-opinion review, and what it changed

An independent reviewer was asked to attack the schema. Six points landed:

1. **Win rate without costs is not a metric.** Report net-of-cost expectancy instead. A 44.7%
   win rate at +0.52%/trade gross is a different object once 0.10% round-trip (taker both
   sides) plus slippage comes off — roughly +0.42%/trade, and negative for anything thinner.
2. **Profit factor must be computed only from price-implied pnl**, with scale anomalies flagged
   *before* the calculation, not after. (v2 already recomputes; anomalies are counted in
   `n_scale_anomaly` and reported rather than dropped.)
3. **Sum/avg pnl ignores position sizing.** Add per-trade dispersion: Sharpe from the standard
   deviation of per-trade pnl, not from the aggregate.
4. **`n_resolved` as the only denominator hides survivorship.** Publish `n_rows` beside it so
   the loss of information is visible. (v2 carries `n_rows`, `n_resolved`, `n_priced`.)
5. **Deduplicate before aggregating** on (strategy, asset_class, symbol, direction, entry_time,
   exit_time). Duplicate rows inflate every count.
6. **Flag-and-exclude beats drop or rescale** for anomaly handling: dropping biases the sample,
   rescaling assumes you know the intended unit. Report the excluded share.

Adopted: 2, 4 (already shipped) and 6 (already shipped). Still to build: cost-adjusted
expectancy (1), per-trade dispersion/Sharpe (3), dedupe pass (5). Until those exist, every
figure in `rb_v2_*` is *gross, undeduplicated, and mean-only* — that sentence belongs next to
the numbers, not in a footnote.

One check the reviewer proposed is worth running as a standing validation: the correlation
between stored `pnl_pct` and price-implied pnl. If it is low, the stored column is telling a
different story than the prices, which is the failure mode this whole document exists for.

## Effective sample size: the row count is a lie by 100-1,000x

`rb_v3_trade_quality` deduplicates on (symbol, direction, entry_time, exit_price) before computing
any statistic. The result is the most important number in this document:

| strategy | priced rows | distinct trades | duplication | net mean/trade | t (dedup) |
|---|---:|---:|---:|---:|---:|
| meta_strategy (CRYPTO) | 1,726,719 | **1,624** | 1,063x | +0.261% | +3.7 |
| quan_engine (CRYPTO) | 1,148,692 | **7,700** | 149x | -0.020% | +5.7 |
| VolumePriceConfirmationReversal | 53,744 | 502 | 107x | +0.427% | +4.2 |
| VolumeDivergence_Reversal | 48,696 | 362 | 135x | -0.125% | -0.4 |
| VolumeWeightedMedianZScore | 37,818 | 315 | 120x | -0.161% | -0.4 |
| BettingAgainstBeta | 37,783 | 280 | 135x | +0.073% | +1.6 |
| CorrHmaTrend | 28,694 | 154 | 186x | +1.822% | +4.0 |
| CorrVwapReversion | 24,830 | 156 | 159x | +0.849% | +3.0 |
| KIMI_signal_tracker | 25,613 | 47 | 545x | -2.372% | -1.7 |

Every "n" quoted before this pass was a count of copies, not of trades. A strategy with 1.7M rows
has 1,624 trades. Consequences:

- **Statistical significance claimed on row counts is meaningless.** The t-statistics above use the
  deduplicated n; on the raw rows they would be inflated by up to 32x in the standard error.
- **What survives net of 0.10% round-turn, with n and t stated:** `meta_strategy` +0.26%/trade
  (n=1,624, t=3.7), `VolumePriceConfirmationReversal` +0.43% (n=502, t=4.2), `CorrHmaTrend` +1.82%
  (n=154, t=4.0), `CorrVwapReversion` +0.85% (n=156, t=3.0). `quan_engine`, despite a healthy-looking
  +0.08% gross over 7,700 trades, is **negative after costs** (-0.02%).
- **`quan_engine`'s t of +5.7 is the strongest statistic here** — but its mean is smaller than the cost
  assumption, so a lower fee tier flips its sign. The statistic is real; the edge is not.
- Small n is not automatically dismissible, but n=154 with a t of 4.0 is one lucky regime away from zero.
  Report it as a candidate, never as an edge.

Dedupe is now mandatory, not optional: run it before quoting any frequency, any win rate, or any
significance claim from this ledger.

## Day-clustered significance (rb_v4_day_clustered)

A per-trade t-stat assumes independent trades. These are not. The best pair by per-trade t is
`VolumePriceConfirmationReversalStrategy`/MEMECOIN: 73 distinct trades, **all DOGEUSDT**, over **22 distinct
days**. Treating those as 73 independent draws inflates t by roughly sqrt(73/22) = 1.8x.

Method: collapse to one observation per `(symbol, day)` - that day's mean price-implied pnl inside the
|pnl| <= 100% guard - then compute t over days. Days, not rows, are the sample.

| strategy | uniq trades | t per trade | days | symbols | **t per day** | mean per day |
|---|---:|---:|---:|---:|---:|---:|
| VolumePriceConfirmationReversal (MEMECOIN) | 73 | 13.1 | 22 | 1 | **+5.26** | +2.305% |
| VWAPDeviationRSI | 77 | 4.4 | 67 | 9 | **+4.55** | +2.520% |
| prediction_market_consensus | 180 | 7.1 | 70 | 5 | **+4.36** | +1.034% |
| CorrHmaTrend | 154 | 4.0 | 143 | 16 | **+3.96** | +1.942% |
| VolumeProfileDeviation | 157 | 3.4 | 116 | 9 | **+3.60** | +0.613% |
| BTCSPXCorrBreakdown | 73 | 2.9 | 64 | 9 | **+3.53** | +1.068% |
| CorrZscoreExtreme | 89 | 3.4 | 88 | 14 | **+3.45** | +1.652% |
| CorrRsiMomentum | 62 | 3.4 | 61 | 14 | **+3.39** | +2.589% |
| StochasticMeanReversion | 73 | 3.5 | 69 | 9 | **+3.35** | +0.907% |
| WilliamsRVolume | 40 | 3.2 | 39 | 9 | **+3.30** | +0.988% |
| meta_strategy | 1,624 | 3.7 | **787** | **133** | **+3.26** | +0.434% |
| CorrVwapReversion | 156 | 3.0 | 144 | 14 | **+3.14** | +1.030% |

18 of the 25 net-positive pairs keep t > 2 after clustering. So the leaders are not an artefact of counting
correlated entries as independent - but read the shape, not just the t:

- `meta_strategy` is the only result with a genuinely broad base: **787 days and 133 symbols**. Its edge is
  small (+0.434%/day) but it is the one number here that is not a handful of weeks on a handful of symbols.
- `VolumePriceConfirmationReversal`/MEMECOIN has the highest t and the narrowest base: **one symbol, 22 days**.
  That is a statement about DOGE in a particular quarter, not about the strategy.
- Everything else sits between 39 and 174 days on 9-16 majors. Real-looking, still one market regime
  (2026-08-18 to 2026-12-22, roughly four months).

Rule added: report `t per day` beside `t per trade`, plus `days` and `symbols`. A high t on one symbol is
a regime observation; a high t on 133 symbols over two years is an edge candidate.

## at_local_picks: 223M rows, 98.3% of them unpriceable

`rb_picks_strategy_stats` (2,453 strategy/asset/status groups) settles what this table is:

- **223,313,869 rows**, not the 76.2M `information_schema` reported - it undercounts by 3x here, worse
  than the 30% miss on `bt_backtest_trades`. Never size a scan from the estimate.
- **219,568,205 rows (98.3%) have no exit price** and sit in status `ACTIVE`. Of those, **219,446,712 come
  from `coinglass`** alone: one source's signal firehose, never resolved.
- Only **3,745,637 rows (1.7%)** are priced, and those are split `WON` 1,419,272 / `LOST` 2,323,106.

**A mean taken inside a status group is not a return.** `WON` rows are the winners by construction, so
`momentum_breakout` showing +8.70% inside `WON` says nothing; the same strategy's `LOST` rows average -6.61%.
Only the pooled figure, weighted by row count, is quotable:

| source | strategy | priced | win rate | **pooled mean/trade** | mean WON | mean LOST |
|---|---|---:|---:|---:|---:|---:|
| alpha_engine | volume_spike_breakout | 774,008 | 15.6% | **-1.530%** | +3.71 | -2.50 |
| battleground | mega_mutation_tournament | 738,361 | 63.5% | **+2.684%** | +6.28 | -3.58 |
| ml_battleground | extreme_fear | 569,737 | 39.8% | **-0.715%** | +6.61 | -5.57 |
| alpha_engine | macd_rsi_confluence | 504,552 | 29.5% | **-0.528%** | +2.99 | -2.00 |
| alpha_engine | stochrsi_macd_combo | 145,472 | 19.5% | **-1.025%** | +3.00 | -2.00 |
| kimi_riseoftheclaw | unknown | 132,863 | 27.5% | **-0.047%** | +0.21 | -0.14 |
| ml_battleground | momentum_breakout | 109,442 | 48.6% | **+0.834%** | +8.70 | -6.61 |

Six of the eight strategies with >100k priced rows lose money before costs. The one clear positive,
`battleground/mega_mutation_tournament`, wins 63.5% of the time and nets +2.68%/trade gross - the only
result in either ledger that looks like a real edge and is not a single-symbol artefact, though it is
still undeduped and unclustered.

**Caveats carried by these figures, not hidden:** no dedupe pass yet on this table, no day clustering, no
cost subtraction. Gross means; treat +2.68% as an upper bound, and -1.53% as a floor that only gets worse.

**Operational consequence:** `at_local_picks` does not need a rollup so much as a retention policy. 219M
unpriced `ACTIVE` rows from one source are storage and I/O cost with zero analytical value. Dropping or
archiving `coinglass` rows older than the hold window would shrink the table by ~98% without losing a
single resolvable trade - worth doing before any further scan.

## Label integrity: the labels are sound, one of my queries was not

`rb_pick_label_integrity` swept all 3.75M priceable `WON`/`LOST` rows and compared each row's label with the
sign of the pnl recomputed from its own `entry_price`/`exit_price`:

- **99.9714% agreement** - 1,071 disagreements in 3,750,254 rows; 91 rows with `|pnl| > 100%`.
- Pooled: `LOST` mean **-3.109%**, `WON` mean **+5.072%**.

That is a healthy ledger. **A claim I published before running this sweep was wrong:** I reported that
"37.9% of LOST rows have a positive pnl". The query that produced it selected `status` without a `GROUP BY`,
so MySQL returned an arbitrary status label for the entire filtered set, and 37.9% was simply the overall
share of positive rows (i.e. the win rate). The real figure is ~0% by construction. The lesson is narrow and
worth keeping: an aggregate query with an un-grouped dimension column is a fabrication with a plausible
number attached, and it will pass every downstream sanity check that only looks at the value.

## Extending the submitted set

`results.json` selects, per asset class, three strategies net of a measured class-cost model. Eleven CRYPTO
pairs pass both gates (t_day > 2.2, >= 45 days) and are **not** in it: VWAPDeviationRSI (net +2.183%, t_day 4.55),
CorrHmaTrend (+1.822%, 3.96), VolumeProfileDeviation (+0.379%, 3.60), BTCSPXCorrBreakdown (+0.764%, 3.53),
CorrZscoreExtreme (+1.552%, 3.45), CorrRsiMomentum (+2.481%, 3.39), StochasticMeanReversion (+0.803%, 3.35),
meta_strategy (+0.262%, 3.26), CorrVwapReversion (+0.849%, 3.14), CorrVwapZscoreReversion (+1.175%, 3.11),
WeekendDipBuy (+0.435%, 2.91).

**One retraction inside the existing submission:** `forex_zscore_200d_fade` is selected as FOREX top-3, but
after the `|pnl| <= 100%` guard removes two impossible rows it is **-0.591%/trade at t = -5.2**. Two rows in
4M changed a sign. That is the whole argument for the guard.

**Redundancy is real.** The `Corr*` family (CorrHmaTrend, CorrZscoreExtreme, CorrVwapReversion,
CorrVwapZscoreReversion, CorrRsiMomentum) are one correlation idea in five costumes; adding all of them
concentrates risk rather than diversifying it. Both external reviewers said this independently.

## Cross-check: 2 models answered out of 6 attempted

Six model surfaces were tried across two transports. BrowserOS neo (ChatPlayground panels 657/658/659) returned
"The model's provider ran into a problem" on all three, 0 tokens in/out, credits refunded, in 39-69 ms. The
FreeLLMAPI router 502'd `deepseek-v4.1-flash` (9 routed attempts: forbidden x3, rate_limited x3,
out_of_credits, empty_completion, bad_request), `qwen/qwen3.8-27b` (11 attempts) and `mimo-v2.6-pro`
(4 attempts), and returned 503 `no_providers_configured` for `inception/mercury-3`.

Two answered: `nvidia:poolside/laguna-xs-2.1` (8.4 s) and `auto:fast` -> nemotron-3-nano-omni (30.9 s).

- Both named the same top four: VWAPDeviationRSI, CorrHmaTrend, CorrZscoreExtreme, CorrRsiMomentum.
- Both flagged the `Corr*` redundancy without prompting.
- They split on `meta_strategy`: laguna ranked it inferior on net edge; auto:fast ranked it the more robust
  of the two because 787 days across 133 symbols beats 60 days across 9. I agree with auto:fast - breadth
  beats point estimate when the point estimate is one regime wide.

Kill metrics they offered, recorded because a candidate without a falsifier is a story: VWAPDeviationRSI dies
if its 30-day signal/market correlation falls below 0.4; CorrHmaTrend dies if its top-5 symbols' mean daily
return goes negative over 30 days; CorrRsiMomentum dies if net falls below +1.5% in any 30-day window;
CorrZscoreExtreme dies if net goes below zero.

## Third-party check: CLAWSOFDOOM's own ledger

The repo advertises 73%/68%/71% win rates. Its `docs/closed_picks.json` holds 729 closed trades: **40.9% win
rate, -0.530%/trade, 298 TP / 431 SL, median -5.09%**. Independently, `at_local_picks` records
`clawsofdoom/extreme_fear` at 39.8% WR and -0.715% across 569,737 priced rows. Two unrelated datasets agreeing
to within 1.2 points of win rate is what makes both credible - and the README wrong.

The design explains itself: TP is 1.5xATR against a 2xATR stop, so breakeven needs ~57% wins while the system
delivers 41%. That is not a tuning problem. Two code defects worth not copying: `if tp_hit: ... elif sl_hit:`
awards the win when a single 30-minute poll sees both levels, and `closed = closed[-1000:]` truncates the
system's own history on every write, which is why 729 rows is all that survives.

## Chunking, because the host kills long scans

A full-table `GROUP BY` over 27M+ rows dies at ~120 s (`2013 Lost connection`). Walk the primary
key in 2M-row windows and merge partials in the client; each window takes ~9 s and a lost
connection costs one window, not the run. Sum gains and losses across windows so PF stays exact
rather than averaging averages.
