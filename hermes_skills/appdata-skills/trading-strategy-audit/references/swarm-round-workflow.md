# Multi-asset round runner (continuous strategy swarm)

One round = discover strategy families across asset classes, backtest them in the harness, judge against the pre-registered gate, record, publish.

Harness: `C:/Users/zerou/diag/edge`. Key files: `PREREGISTERED.md` (gate, splits, costs - read-only), `engine.py` / `run_new.py` / `stats.py` (load/run/summarize API), `explorer_ledger.json` (already-tried families), `rounds/results.jsonl` (per-round record), `docs/strategy_hub/submissions/W3-*.json` (submission format), `data/` (CSV bars).

## Round procedure

1. **Rotate asset classes.** Keep `rounds/asset_rotation.json` as a JSON array cycling `etf_equities, fx, crypto, commodities, rates_bonds, indices`. Each round covers the 2 least-recently covered classes and moves them to the end, so every class is reached across rounds.
2. **Generate ideas with subagents.** Spawn 4-6 subagents in ONE `delegate_task` call, one per class. Ask each for 1-3 NEW mechanism families - not parameter variations of tried ones - specified as daily-OHLCV-only rules: universe, entry, exit, sizing, parameters (max 20 variants), rationale. Pass the tried-family list to each so they dedupe. Ideas only: no code execution, no performance claims, JSON out.
3. **Cap the round:** at most 6 families and 60 variants. Implement following `run_new.py`'s pattern.
4. **Trial accounting:** every variant is a separate trial and ALL variants count toward the trial count the DSR uses. A parameter sweep is one family but N trials - never treat a sweep as one hypothesis.
5. **Missing data is NOT_RUN** with the reason. Never zero-fill or silently drop bars.
6. **Judge on OOS only, net of per-side costs** from `PREREGISTERED.md` (2x cost sensitivity for survivors):
   - failing criteria 1-4 (OOS mean daily net > 0, Sharpe > 0.3, t >= 2, beats benchmark) => KILL
   - failing only 5-7 (permutation p < 0.05, DSR >= 0.95 on the FULL trial count, PBO < 0.05) => UNPROVEN
   - all 7 => PASS (PROVEN)
   Report the worst variant as well as the best per family; no cherry-picking.
7. **Record:** append one JSON line per family to `rounds/results.jsonl` (round_id, asset_class, family, variants, trials_total, best Sharpe/t/DSR/PBO/perm p/OOS mean net, verdict, notes) and update `explorer_ledger.json` for the next round's dedupe.
8. **Publish:** PASS only gets a W3 submission JSON, via PR rather than a push to main. Post ONE COMS note summarising the round (client and verbs per the `coms` skill).
9. **Report:** <= 20 lines, only numbers produced by this round's runs; anything not run is NOT_RUN.

## Automation

Create the recurring job with `cronjob_manage`: schedule `every 2h`, `continuity=true` (each run sees the previous round's output and dedupes), `workdir` the harness dir, `skills: ["coms", "trading-strategy-audit"]`, `deliver: origin`. Then fire one round immediately with `action=run` - it runs in the background and delivers its report; do not poll.

The job prompt must be self-contained (cron runs in a fresh session with no chat context), and it must state the gate and the NOT_RUN rule inline - the job cannot rely on files it has not been told to read.

## Pitfalls

- Never edit `PREREGISTERED.md` mid-programme: changing the gate after seeing results invalidates DSR/PBO.
- Do not let idea subagents report performance numbers; they have run nothing. Numbers come only from the harness.
- A round with zero families evaluated is acceptable only when every candidate was NOT_RUN for missing data.
