# Cache provenance: is a published row reproducible by the pipeline that publishes it?

Measured 2026-12-09 (cycle 97 of the continuous strategy review).

## Symptom

A scheduled exploration run failed its publication gate with

```
REGRESSION row=FU-06-V1 symbol=(row) kind=row_emptied latest_exit 2026-12-04 -> None (n 151 -> 0)
FAIL: 1 latest-exit regression(s) across 1 row(s) [FU-06-V1]
```

The fail-closed panel-freshness gate then restored the previous hub, so the whole board froze.

## Root cause

`tools/futures_param_sweep.py` reads `data/cache/futures_roll/<SYM>_CONT_1d.csv`.

- `git ls-tree -r --name-only origin/main -- data/cache/futures_roll` -> **empty**: the directory is
  untracked and exists only on developer machines.
- `tools/cron_explore_strategies.py` (the workflow's entry point) fetches
  `data/cache/hub_scan/<SYM>_F_1d.csv` only. It never builds `futures_roll`.
- So in CI `frames` is empty, every parameter variant trades zero bars, and the script still wrote the
  submission with `evidence.n = 0 / trades = []` over a published 151-trade row.

On `main` the same script died one line earlier at `min(t['entry_ts'] for t in best['trades'])`
(`ValueError`) and `cron_explore_strategies.run()` tolerates a failing step — which is why the zeroed
sweep artifact got committed while the submission survived. A branch that had added an ad-hoc
`if best['trades'] else "n/a (no trades)"` guard completed the write and exposed the blast radius.

## How long it had been broken

`git show <sha>:research/theory_lab/futures_param_sweep.json` over the last **40** commits touching the
file: every version reads `symbols: []` / `best.stats.n: 0`. The submission last changed 2026-12-08
22:30. So the row's `source_doc` had never certified a real sweep — the ledger was never produced by
CI, and the row survived on the unguarded crash alone.

## The rule

An absent input is a DATA BLOCK, never a zero-trade signal:

1. If no series loads (or every series is below `MIN_BARS`), print a named `SKIP:` and `SystemExit(0)`
   **without writing** the artifact or the submission.
2. Repeat the guard after the sweep: a "best" variant with no trades is not a result.
3. Guard the window/statistic expressions that assume a non-empty list.
4. Give the script env overrides for cache dir and output root
   (`FUTURES_PARAM_SWEEP_CACHE`, `FUTURES_PARAM_SWEEP_ROOT`) so the guard is testable by
   subprocess without touching the repo tree.
5. Log the resolved cache path and whether it exists on every run.

## Proof that satisfies "a knob is not tested until two values give two results"

| input | expected and measured |
|---|---|
| empty cache dir | rc 0, `SKIP: no futures series`, 0 files written |
| 50 bars (< `MIN_BARS`) | rc 0, same SKIP, submission untouched |
| 600 synthetic bars | rc 0, submission `n=27`, window present, sweep `symbols ['CL=F']` |
| main's own artifacts + empty cache | submission **byte-identical** (sha256 unchanged), row keeps n=151 |

## Auditing the whole pipeline, not one script

Enumerate the scripts the workflow actually runs (`re.findall(r'"tools/([A-Za-z0-9_]+\.py)"', cron_source)`),
then for each, extract the `data/cache/<dir>` paths it names and test each against
`git ls-tree origin/main -- data/cache`. Measured on 9 scripts: only `futures_param_sweep.py` had its
ENTIRE input in an untracked cache; `strategy_hub.py` named `buyhold`, `etf_fwd`, `futures_roll`,
`live_daily` but each is a WARN fallback, not a row's only source. Report the distinction — "every
script" would have been wrong.
