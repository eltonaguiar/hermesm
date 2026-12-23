# Multi-asset swarm rounds (C:/Users/zerou/diag/edge)

Recurring cron job `strategy-swarm-rounds` (job 7a0decf9c351) runs `python round_auto.py` in that workdir.

## What the runner does

- `round_auto.py`: reads rounds/asset_rotation.json (6 classes: etf_equities, fx, crypto, commodities, rates_bonds, indices), picks the 2 least-recently-covered, rotates them to the end, builds rounds/queue_<round_id>.json from per-class template pools (cursors in rounds/seen.json), then executes `round_runner.py`.
- `round_runner.py`: 8 daily-OHLCV mechanisms (ma_cross, donchian, rsi_rev, tsmom, zrev, vol_regime, bollinger_break, xsec_mom), every parameter variant counted as a trial (max 20/family), OOS gate from PREREGISTERED.md (mean>0, Sharpe>0.3, t>=2, benchmark excess, 1000-shuffle block permutation, DSR over cumulative trials, CSCV PBO), verdict PASS/KILL/UNPROVEN/NOT_RUN, one JSON line per family in rounds/results.jsonl.

## Rules learned the hard way

- Never trust an LLM-reported round. Verify rounds/results.jsonl gained one line per family for that round id. Rounds that "reported" sharpes with no new lines had recycled old REPORT.md numbers.
- DSR trials live in rounds/sr_trials.jsonl (append-only, authoritative). Never rewrite a shared archive from an in-memory copy loaded earlier: two concurrent rounds silently lost 19 trials that way. sr_archive.json is a mirror only; RR_NO_RESULTS=1 suppresses results writes when backfilling.
- Missing symbol data is NOT_RUN, never zero-filled. Check the actual filename in data/ (e.g. GBPJPY_X.csv may not exist even if a template references it).
- Single-instrument timing usually dies on the benchmark-excess criterion (timing is beta management); cross-sectional rotation is the more promising direction.
