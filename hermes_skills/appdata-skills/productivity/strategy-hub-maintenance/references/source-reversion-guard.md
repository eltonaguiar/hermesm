# Source reversion: a stale-branch merge reverts code, not just artifacts

A generated-artifact guard (`hub_vintage_guard.py`, comparing the hub's `generated_at`) does NOT cover
the code that generates it.

Measured 2026-12-09: the same merges that moved main's hub backwards (commit `e61c7985`) also put back a
`tools/strategy_hub.py` that predated the instrument-coverage split, so two regenerated hubs published
without `unknown_row_declared` / `unknown_row_undeclared` while every workflow reported success. The only
signal was a missing key inside a 29 MB JSON.

## The guard: `tools/source_reversion_guard.py`

Rule that cannot revert a genuine edit:

- path unchanged by this commit since the merge base AND advanced on the remote tip -> **stale by
descent**: restore the remote copy into index+worktree and amend the pending commit;
- both sides edited it -> **CONFLICT**, exit 3 (fail closed, never pick a side silently);
- path absent on the remote -> skip;
- no merge base (shallow / partial clone) -> the caller's `--intent` list decides, which
  `safe_commit_push.sh` fills from `files_to_add`;
- unreadable ref -> exit 2 (fail closed).

Modes: default (restore+amend), `--check` (report, exit 3 when stale), `--stale-paths` (list), `--no-amend`
(index-only flows).

Wire it beside the hub vintage guard in `.github/scripts/safe_push.sh` (pre-push) and
`safe_commit_push.sh` (after commit, before push, passing `--intent` per path). The index-only path needs
nothing: it builds origin's tree and overlays only caller-named paths, so a protected source file keeps
origin's copy by construction.

Add newly identified source files to `.github/protected_source_paths.txt` (or
`PROTECTED_SOURCE_PATHS`) instead of editing the tool. Current default set: `tools/strategy_hub.py`,
`tools/hub_vintage_guard.py`, `tools/source_reversion_guard.py`, `tools/cost_basis.py`, and the three
guard tests.

## Diagnostic rule

When a generated artifact loses a field its generator demonstrably emits, diff the SOURCE blob
(`git rev-parse main:tools/x.py`, and its size) against the commit that added the field before
re-regenerating. A reverted source file regenerates the same defect forever, and the loss looks like a
data problem in every artifact you can see.

## Verification

Run the unit tests (`tests/test_source_reversion_guard.py`, 10 cases: restore+amend, genuine edit
untouched, both-sides conflict, `--check`, `--stale-paths`, `--no-amend`, absent path, committed
deletion, no-merge-base with/without intent). Then prove the bash wiring by extracting the inserted block
into a harness against a real bare remote: STALE -> restored + amended, exit 0; CONFLICT -> `::error::`
and exit 1. A guard tested only as a Python module is not a verified CI guard.
