---
name: nightly-regression-cron
description: "Use when running the hermes-nightly-regression cron."
version: 1.0.0
metadata:
  hermes:
    tags: [cron, regression, backtest, drift, hub]
    category: research
---

# Nightly regression cron (d42ed36ec0cf)

Job prompt: "Run nightly regression suite; compare backtest stats; report drift."

## Repo & inputs
- Canonical hub: `C:/Users/zerou/fte_repo` (remote eltonaguiar/findtorontoevents_antigravity.ca).
- Baseline: `docs/strategy_hub/strategies_hub.json` (252 rows; `generated_at` + commit `8baa2ba` on 2026-12-05).
- Suite tool: `tools/nightly_regression.py` (untracked, left by first run; origin does NOT track it, and origin does NOT track `reports/regression/`).
- Artifacts: `reports/regression/regression_<Z timestamp>.json`.

## Known state (2026-12-05)
- The stock suite is a no-op on this repo: it only parses JSON from stdout, but repo scripts print tables. Result reproducible: 200/200 rows fail (115 code_path missing, 75 no-JSON output, 10 crash), 0 matched, 0 drifted.
- Missing data panels on local checkout: `NG_F_1d.csv`, `DOGE-USD`, `SPY_daily.csv` (SPY/TLT exist only under `data/cache/ooshunt/`). Fresh n is 4-8x smaller than hub for rows measured by `tools/registry_measure.py`.
- Hub regen commit `8baa2ba` vs origin/main `d78f7591`: `strategies_hub.json` byte-identical (no hub diff). Do not merge just for regression; working tree has other agents'/run edits.

## Procedure (drift must be compared manually)
1. `git fetch origin`; check hub json diff HEAD..origin/main (none expected).
2. Run `python tools/nightly_regression.py` (~3 min) to produce tonight's artifact; verify counts match prior artifact except timestamp.
3. Run fresh stat scripts and diff against hub `evidence` (n, mean_net_pct, t_stat, pf):
   - `python tools/registry_measure.py` -> table of 44 measurable rules (65 blocked missing feed). Rows: EQ/CR/FX/MC etc. Writes `research/theory_lab/registry_daily_ledger.json` + `docs/strategy_hub/submissions/buffy_registry_daily.json`.
   - `python tools/hub_observe_scan.py` -> OBSERVE rows (COP-*), measured/unmapped counts.
   - `python tools/hub_unblock_daily.py` -> table with n_all/n_oos/mean_all/t_all/oos_mean/oos_t/IS/OOS.
4. Headline drifted rows (hub -> fresh, 2026-12-05): EQ-01 211->26, FX-10 1644->302, FX-02 502->51 (sign flip -0.06 -> +0.25), MC-08 162->51 (sign flip +0.86 -> -0.69), CR-02 13->4 (sign flip +3.88 -> -3.67), EQ-04 218->18, CR-06 85->41, CR-04 74->26, FX-09 1104->240.
5. Report artifact path + hub_generated_at + commit; note that a clean all-fail suite result is the real finding, not a failure to report.

## Pitfalls
- The suite reports 0 drifted because it never matches; do NOT report "no drift" from it — the manual comparison is the actual regression.
- `read_file` on `/tmp/x` on Windows resolves to `C:\tmp\x`; bash `/tmp` maps to `$TMPDIR` (C:/Users/zerou/AppData/Local/Temp).
- Scripts modify tracked ledgers during the run (theory_lab/*, buffy_registry_daily.json) — expected; do not commit run artifacts.
- Windows: run scripts via bash `cd /c/Users/zerou/fte_repo && python ...`; git binary path note: `/mingw64/bin/git` blocked, `C:/Program Files/Git/cmd/git.exe` works, plain `git` works from Python subprocess.
