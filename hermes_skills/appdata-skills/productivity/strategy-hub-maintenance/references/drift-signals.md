# Drift signals: host regen vs origin/main

Use with the SKILL.md section "Drift check: host regen vs origin/main (cron recipe)".

## Benchmark-label flip = missing class panels (fallback generation)

- When the regenerating environment lacks the class baseline panels, the generator relabels EVERY
  benchmarked row `<class> buy-and-hold unavailable - SPY used` while leaving `ann_method` and the
  window strings unchanged. Observed 2026-12-08T04:10Z on origin/main: all 223 benchmarked rows
  relabelled (previous generation: 0), including the 108 rows that had been plain `SPY buy-and-hold`.
- The substituted series is not the previous SPY series either: on identical windows the benchmark
  annual moved sharply (PC-09 11.9 -> 7.2, FX-07 EUR/USD -0.6 -> 11.7, HERMES-CRYPTO-MTF20-100 BTC
  65.5 -> 11.1, BOND_TLT_TREND -0.1 -> 5.4) while `evidence.n` and `strat_ann_pct` were unchanged.
- Effect: 46 of 296 verdicts flipped (26 BEATS->LAGS, 20 LAGS->BEATS), net BEATS 85 -> 79.
- Diagnosis: check the generator diff over the range. If it does not touch benchmark code (that run
  was DSR-only, 79 insertions / 12 deletions) and no cache file is committed, the cause is input
  provisioning, not a re-measure.
- Reporting rule: a label flip affecting all rows, including equity rows already on SPY, makes that
  generation's BEATS/LAGS counts fallback artifacts. Quote the previous generation's benchmark
  numbers, state that the new ones are artifacts, and do not cite them as evidence.

## Cheap per-run checks (in order)

1. `generated_at`, rows, agents, `closed_trade_count`, `validation_errors` on both sides.
2. Status counts and `ann_method` coverage (0/N on the host = pre-P1 generator).
3. Benchmark verdict counts AND the `benchmark` label strings (catches fallback generations).
4. Row-id set difference: `host_only > 0` is the alarm; `host_only == 0` means a missing-input subset.
5. Per-id `evidence.n` / status / verdict vs the PREVIOUS main generation sha, not just the current
   one — a flat row count can hide blanked ledgers.
