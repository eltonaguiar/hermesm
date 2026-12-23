# Pathspec triage, blind-run detection, printed-negative verdicts

Depth for the SKILL.md rules on false-success. Read this when a green run logged a `fatal: pathspec`, a pile of
provider errors, or a verdict the job printed but did not act on.

## 1. `git add <file> || true` pathspec — three calls decide it

Never rule on this from the YAML alone. Run, in order:

1. `gh api repos/<r>/contents/<path>` — does the file exist on main right now?
2. `gh api 'repos/<r>/commits?path=<path>'` — has it **ever** been committed? An empty list means no consumer
   has ever read it, so this run lost nothing.
3. `gh api search/code?q=<basename>` + read the producer the search names — is the write behind a condition, or
   does no writer exist at all?

| existence | history | writer | verdict |
|---|---|---|---|
| absent | never committed | conditional (only on a closed pick, only on a detected signal) and unmet | BENIGN — cite the condition and the counter-value |
| absent | never committed | no writer in the repo | DEAD LINE — cleanup, not a defect |
| absent | never committed | path names something that is not a file | DEAD LINE — a module name pasted into a `.json` path |

Worked examples:

- A tracker staged `master_picks_history.json`; its producer writes it only inside
  `if status in ["hit_tp","hit_sl","expired","manual_close"]`. The tracker held 5 picks, all `active`, 0 closed,
  so the file had never existed and nothing was lost. BENIGN.
- A pilot workflow staged `reports/pilot_forward_summary.json` — while `pilot_forward_summary` is a **Python
  module** the pilots import for `forward_block` / `closed_rows_from_log`. DEAD LINE; delete the add.
- A trading bot staged `trading_bot.log` (gitignored, so git prints "paths are ignored" first) and
  `performance_history.json` (no writer anywhere). DEAD LINE x2.

A cluster of identical pathspec hits across many workflows usually means one shared commit helper; fix the helper
(assert the file exists before add, fail-loud on pathspec) instead of patching each workflow.

## 2. Blind run: count successes, not only errors

"A large error count means degraded" has a mirror rule: **zero successful fetches means the run was blind.**

Grep the same log for the success line (`price`, `retrieved`, `rows`, `ok`, `fetched`) and require a non-zero
count before calling a noisy-but-green run benign. Signature seen on a live trader:

- `Binance https://fapi.binance.com returned HTTP 451 (geo-blocked)` 57 times across 14 minutes,
- **zero** price lines,
- `live_spike_trader stopped (rc=124; 124 = expected timeout cap)`,
- `Exported 0 spike trader picks`,
- commit step still pushes a `[skip ci]` update and the job concludes success.

That is 15 runner-minutes per run buying nothing, fully masked by a designed timeout plus a green commit step.
Fix direction: a feed that is not geo-blocked, or `exit 1` when zero fetches succeeded in the window.

## 3. A negative verdict the job prints itself

If a run prints its own failing verdict and exits 0, the gate carries no information:

```
Strategy WITH edge:    Sharpe 0.516   MC pct 50.6   Bootstrap CI [-0.875, 1.917]   Validated: False
Strategy WITHOUT edge: Sharpe 0.517                  Bootstrap CI [-0.875, 1.917]   Validated: False
```

Two findings, both reportable: the with-edge arm is statistically indistinguishable from the random control (same
CI, 0.516 vs 0.517) so the claimed edge is not there; and `Validated: False` is printed while the step exits 0,
writes no artifact, and says `Nothing to push`. Rule: a check whose verdict can be False without failing the job
is a smoke test — `exit 1` on the negative verdict, or label it a smoke test in the report.

## 4. Zero output with consumed input

`0 results after processing N inputs` is a valid outcome; `0 without an input` is the defect. Honest zeros:
`Scanner: scanned=66 signals=0 saved=0` inside `ok:true`, `Scan complete: 0 picks from 40 symbols`. Defects:
`Synced 0 active picks` after `Got 341 coins`, `0 rows` where the module never opened its DB,
`No data retrieved. Exiting.` after every endpoint failed, a `Traceback` printed inside a green step.

A multi-module runner that wraps each module in `try/except: traceback.print_exc()` and ends with
`CYCLE COMPLETE: N/M modules OK` exits 0 while computing a PARTIAL artifact — read that ratio on every green run,
treat `N < M` as a defect, and fix the module that raised without claiming the swallow is fixed.

A newly added zero-output check that turns a long-green workflow red is usually evidence the workflow was always
broken: read the run history before suspecting the gate.

## 5. A green run whose core step was SKIPPED proves nothing

A run can conclude success, even pass a fail-loud outcome guard, while its main functional step never executed —
because that step carries an `if:` gated on the schedule/event type/input. This is a third mask that survives
** log grep: there is simply no error line to find.

Check job-step-level outcomes, never just the run conclusion: `gh api repos/O/R/actions/runs/<id>/jobs --jq
'.jobs[].steps[] | {name, conclusion}'`. A `skipped` core step (scan, ingest, resolve) in a green run means that
green carries no evidence — and the only run where the step *actually ran* may be the red one. Reverse the
inference: a fleet of green runs plus one red run that did the real work means the greens were never exercising it.

Worked example: a meme-scanner had a `Scan meme coins` step gated on schedule/input. Runs at 15:32 and 16:33
showed `success` with that step `skipped` (the job only deployed + health-checked); the one run that actually
performed the scan, 16:18, failed with `Invalid key`. The workflow's default green hid that scanning was broken.
The finding is the skip (green != success), independent of the root cause of the one real failure.
