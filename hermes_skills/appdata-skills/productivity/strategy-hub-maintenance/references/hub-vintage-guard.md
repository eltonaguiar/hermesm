# Never publish an older hub than the remote tip's

Measured 2026-12-09: the board moved backwards while every workflow reported success.
`94b243f4` published `generated_at 16:30:58Z / 106,791 fills`; commit `e61c7985` (github-actions,
17:09:30Z) put back `14:16:30Z / 106,790` and dropped `instrument_coverage`, eleven seconds after
the exploration run pushed its own fresh board. The same merges (PR #1784 / `3408b42a`) also
reverted `tools/strategy_hub.py` to a copy without `da43b9bb`'s `unknown_row_declared` split and
`tests/test_instrument_coverage.py` back to 4 cases — so a later regen published a FRESH
`generated_at` carrying the OLD block. Blob size is the tell: `git show <fix>:tools/strategy_hub.py`
572,579 B vs `origin/main:` 569,821 B, `_declared_tickers` present/absent.

## Diagnosis order
1. Diff the hub blob at the last good commit against `origin/main`; compare `generated_at` and
   `closed_trade_count`, not row counts (rows can stay flat while ledgers blank).
2. If a field is still missing after a successful regen, grep `origin/main:tools/strategy_hub.py`
   for the function/marker that writes it. A reverted generator looks exactly like a stale deploy.
3. `git log --full-history -- <path>` names the merge that took the older side; a merge whose
   message is `Merge branch 'main'` and whose author is github-actions is a push-helper integration.

## The guard
`tools/hub_vintage_guard.py`:
- reads the hub vintage that WOULD be published (staged index copy when present, else HEAD) and
  compares it with `origin/<branch>`;
- if local is older, restores the generated family (`strategies_hub.json`, `strategies.html`,
  `strategies.json`, `drilldown_v4.html`, `all_trades.csv`, `all_trades.json`, `trade_log.csv`) and
  amends the pending commit; `--no-amend` for index-only flows (they build a tree from the index);
- `--stale-paths` prints family members whose on-disk copy is older, so an index-only flow keeps
  origin's copy instead of overlaying a stale hub;
- an unparseable hub exits 2 (fail closed) — a corrupt board must never be pushed.
Wired into `.github/scripts/safe_push.sh` and `safe_commit_push.sh` (both the normal and index-only
push paths) immediately before every push. Tests: `tests/test_hub_vintage_guard.py` (8 cases) and
`tests/test_safe_commit_push_hub_guard.py` (2 end-to-end).

## Two traps
- Deletion guards do not cover this: the file was MODIFIED, not deleted.
- Interpreter resolution: on Windows `python3` can be an app-execution alias that cannot be spawned.
  Probe `"$cand" -c "import sys"` across `${PYTHON_BIN}`/python3/python; prefer an explicit
  `PYTHON_BIN` in tests. With no working interpreter the guard warns and pushes pass unguarded.
- Known residual gap: the guard covers only the generated family. A stale-branch merge can still
  revert a SOURCE file (measured twice on 2026-12-09); a source-level check is still owed.
