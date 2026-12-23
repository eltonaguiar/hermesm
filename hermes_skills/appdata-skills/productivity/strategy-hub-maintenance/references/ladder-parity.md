# A "what would the ladder say" tool must call `ladder_of()`, not `ladder()`

Symptom (2026-12-08): a repair tool reported 86 "ladder rung changes"; 73 of them
had an identical `t_before`/`t_after`, 60 "moved up" and 11 reached PROVEN. The
published board itself reproduced 296/296 under current main - the tool was wrong.

Three causes, all in the tool:

1. `ladder()` is the UNCAPPED rung. The hub publishes `ladder_of()`, which caps
   FORWARD/PROVEN at CANDIDATE on non-paper evidence (54 of 233 ledger rows) and
   caps a `family-proxy` measurement at OBSERVE.
2. `ladder()` takes the PROVEN hurdle from the module-global `TRIAL_COUNT`, which is
   0 in a fresh process, so `max(3.0, trial_hurdle(0))` silently restores the
   retired fixed 3.0 floor instead of the board's ~3.30 (TRIAL_COUNT = rows with a
   ledger). 3 of 11 phantom PROVEN rows only cleared 3.0. Bind it from the hub
   (`evidence.dsr_trials` / ledgers) before any ladder read.
3. A rung is not a verdict. Comparing the rung to the published STATUS reports
   every DSR/PBO/OOS/staleness/quarantine demotion as drift. Compare rung-to-rung
   (`ladder_of` before vs after) and name the gate that holds the label.

Fix shape: one `ladder_rung(row, t)` that delegates to `SH.ladder_of()` on a
falsifier-neutralised probe; report `rung_moves_t_only` separately from
`status_held_by`; keep a parity test that re-derives the rung INDEPENDENTLY
(see `tests/test_remint_ladder_parity.py`) - it must fail against the old tool.

Host quirk when running this repo's tests here: Hermes's python has no pytest, and
bare `pytest` loads seleniumbase's plugin and dies on `--browser: conflicting
option string`. Use:

    PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH= \
      /c/Users/<user>/AppData/Local/Programs/Python/Python314/python.exe \
      -m pytest tests/<file> -q
