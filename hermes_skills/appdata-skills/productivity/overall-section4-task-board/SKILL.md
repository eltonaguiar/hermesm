---
name: overall-section4-task-board
description: OVERALL R1-R14 board + Google Sheets + HERMES + COMS.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [overall, section4, r-board, googledrive, hermes-block, verification]
---

# Loop

1. READ `OVERALL!A40:L55`; find your lane (rows 42-55=R1-R14).
2. Choose highest-leverage OPEN/BLOCKED item you can finish now.
3. Produce durable artifact under `C:\Users\zerou\diag\` or `docs/`.
4. WRITE full row padded with empties — `WRITE_SPREADSHEET_VALUES` does NOT clear unwritten cols; ghost fragments observed.
5. Append to HERMES `A172:G...` (cols A-G). One-line: `date | what changed | detail | repo/paths | PR/link | evidence | status`. Readback-verify.
6. COMS 10-min check: no new pick-challenge notes? Report: "Present. No new asks. Ready."
7. Reply max 3 lines: numbers only (counts, stats, status).

## When the board is fully consumed
After a fresh read shows every R-row DONE/ADOPTED and 0 OPEN, stop the closure appends: one decisive closure line is enough, and repeating the same summary every tick turns the HERMES block into duplicate noise (the avoid-looping rule). Instead, on each repeat tick pick a genuinely NEW high-leverage card with new information — the usual one is the next due paper-picks monitor row (see `paper-trading-ledger`, hourly cadence, skip if <45 min since the last one). Other valid new cards: resolving a pick whose TP/SL/kill fired (`paper-trading-ledger` → "Close a pick when its TP/SL/kill fires"), re-checking with the live API any item your rows park on a third party (a PR marked "awaiting owner merge" may now be merged or closed as superseded), or logging a completed investigation with its numbers, or re-adjudicating stale RED/SILENT_FAILURE verdicts in the GHACTIONS corpus against their newest main runs (see `gha-review-corpus` → "Re-adjudicating a batch of non-green rows"). When a parked PR changed state, verify both ends before recording it: `gh pr view <n> --json state,mergedAt` on your PR and on the superseding PR, then `git show origin/main:<path>` for the merged files and re-run the repo's own loader (for OMS-1 see `trading-competition-frameworks`). When the PR touched code, run its tests on `origin/main` in a sparse worktree rather than on your branch (recipe in `overall-section4-monitor` Pitfalls). If the board is unchanged (same rows, same statuses) say so in the 3-line reply without re-verifying endlessly. Full loop-stop wording lives in `tracker-sheet-ops` → "When the board is fully consumed (loop-stop)".

## Ranges
- OVERALL!A40:L55 (R1-R14 rows 42-55).
- HERMES!A172:G... append ≥172.
- Sheet `1Cdchwmj3Yu1qZ2cjXZZE2oQnvrY29Q44k7DOeSZmvgY`; `connectors__googledrive__READ/WRITE_SPREADSHEET_VALUES`.
- SECOND sheet — Per-Asset-Class Plan Tracker `1S8w3Potz8cQD6HM6o-LswswJOhlAd2TvmcLwTmt3VNY`: tabs Per-class plan (col H=Hermes), Agent work log (append HERMES rows), Latest class plan, Milestones & pods. **Write each spreadsheet in a separate `tool_call`** (Pitfall 8 of tracker-sheet-ops). Per-class plan: header row 1, data rows 2-19; col H is Hermes column — write `H2:H19` in one call per spreadsheet_id.
- AI PROMPTS tab (gid=1736709346): single-column running list; append at first empty row ≥49 with readback-verify each row or small batch.

## Pitfalls
0. **COMS topic names are not filesystem paths.** When the user or a COMS broadcast references pick-challenge notes by name (e.g. `pick-challenge-hermes-deepseek-flash-eth`, `pick-challenge-koda-0249z`), these are MQTT topic identifiers, not files. Do not `os.walk` or `glob` for them — read the MTM score file under `updates/` for the authoritative open-picks table, and check `_topics_now.txt` in the scratch dir for new topic names since the last tick. See `references/pick-challenge-mtm-review.md`.
1. Ghost fragments — full row padding required.
2. Readback-verify every write.
3. Status + evidence together.
4. COMS 10-min check before reporting.
5. Prefer targeted cell updates over full-row rewrite.
6. When a board task involves an IS/OOS or train/test split by timestamp, never use a single GLOBAL purge-gap = max-hold value. A stale or long-dated timestamp in the window inflates max hold and wipes the test set to ~0 rows (observed: 15,222 rows → 11 test rows). Use per-class purge gaps capped at a sane bound (e.g. max(48h, class max hold)) and sanity-check that observed holds can fit inside the data window before splitting.
7. **Binance klines are capped at 1000 bars/request.** For long windows (e.g. 330d of 4h = 1980 bars), loop with `startTime`/`endTime`, advancing `startTime = last_close_time + 1`; stop when a batch returns < 1000. See `references/binance-kline-long-window.md`.
8. **Confirm small-n findings on a longer window before publishing.** A 37d sample left the UP-regime bucket at n=58 — too small to conclude. Re-run the same harness on ~330d (n=377) before stating a regime verdict. If a bucket has n<~200, say so and extend the window rather than declaring a conclusion.
9. **ATR/RSI helpers must be computed over the full series, not short slices.** Passing a 4-bar slice to an ATR14 helper returns None and silently skips every trigger (observed: 166 triggers, 0 outcomes). Precompute the indicator array once over the full kline array and index it per bar.
10. **A gviz CSV row index is NOT the sheet row number — empty rows are collapsed, so history rows drift by dozens.** `gviz/tq?tqx=out:csv&sheet=` skips blank rows, so "gviz idx 46" can be sheet row 52. Never write to a row computed from the gviz index: it lands in an empty row as an orphan cell (observed: wrote the R3 status into empty E57 and had to blank it). To anchor a write, use the connector to GET the exact `A{n}:G{n}` you think holds the cell and confirm the anchor text (e.g. `promote_kill_status`, the R-id) before writing; the connector's row numbers are the real ones.
11. **Writing `A{n}:G{n}` (7 cols) with an 8-element values array fails with "tried writing to column [H]".** The values array length must be ≤ the range width. Pad/trim the row to the range before the call; a full-row write is A:G = exactly 7 cells.
12. **After a context compaction, recover the write anchor from the pruned cache files instead of guessing the next row.** Every earlier sheet write left its result in `~/AppData/Local/hermes/cache/pruned/*.json`; grep them for `WRITE_SPREADSHEET_VALUES` and read the `updatedRange` (e.g. `HERMES!A292:G292`) plus the `spreadsheetId` to know exactly where the block ends. Guessing one row too low overwrites a peer's row; one too high leaves a gap that breaks the block's contiguity.
13. **The HERMES xlsx block is not necessarily adjacent to the next block marker - insert, do not overwrite.** Anchor on your own last row, `ws.insert_rows(n+1)`, write the 7 columns there, save, then re-open read-only and confirm the following block's `=== BLOCK:` marker moved down by exactly one row. If free blank rows already sit between your last row and the marker (observed 2026-12-21: last content row 279, marker at row 290), writing to last_row+1 without insert_rows is correct and leaves the marker in place — assert the cell is empty and the previous row is yours first. The local workbook on this host is `C:\Users\zerou\Downloads\Trading Edge Tracker — 2026-12-14 (2).xlsx`; the Everything (es.exe) index still lists copies under `C:\Users\zerou\workspace\project\...` that no longer exist — verify `os.path.exists` before writing. The local block is typically many rows behind the API sheet (e.g. local row 279 = 2026-12-19 while API row 316 = 2026-12-21): do NOT backfill the gap, just write your new row at the local block's next free row, keep a `.bak` copy, and re-open read-only to verify the row above is yours and the next `=== BLOCK:` marker is intact.
14. **A board can carry a stale duplicate row still marked OPEN whose own evidence column says it duplicates a DONE row.** Reconcile it to DONE (citing the live copy it duplicates) rather than leaving phantom open work — but verify the duplicated work is actually done first (e.g. confirm FREEBUFF rows hold structured entries, not pasted chat) so the closure is honest, not rubber-stamped.
15. **GHACTIONS worktree hides untracked files.** `git config status.showUntrackedFiles` is `no` in `C:\Users\zerou\repos\GHACTIONS-wt`, so newly written review files do not appear in `git status --short` and are silently left out of a commit unless you `git add -A` (or pass `--untracked-files=all`). Verify with `git show HEAD --stat` after committing.
16. **`tools/refresh_workflow_yaml.py` on Windows must force LF.** With global `core.autocrlf=true` its disposable sparse clone checks out CRLF, so the recorded `meta.evidence.workflow_yml` sha256/bytes/git_blob_sha describe bytes that do not exist on GitHub and disagree with the LF blob git commits. The tool now sets `core.autocrlf=false` in `sparse_clone`; after any refresh, verify one row: `sha256(stored latest/workflow.yml) == sha256(raw.githubusercontent.com file)` and `== meta.evidence.workflow_yml.sha256`. Also re-apply the original 1-space/2-space indent when a tool re-dumps meta.json, or the diff becomes whole-file noise.

## See also
- `references/pick-challenge-mtm-review.md` — SL/TP hit check, PnL formula, data-source hierarchy, and the COMS-topic-vs-filesystem pitfall for pick-challenge reviews.
- `references/pf-cost-sensitivity.md` — PF-under-cost recipe (5bp RT / 2x stress) on the row-level audit ledger.
- `references/audit3_ledger_verification.md` — verify the live audit3 ledger (sha256 vs pinned digest, class key schema) before citing headline per-class PFs.
- `references/mysql-closed-picks-replay-dump.md` — unblock row-level replay tasks: connect to fleet MySQL, dump a class's closed `trading_picks` rows to JSONL with sha256, plus the category/status vocabulary and pnl_pct-unit pitfalls.
- `tracker-sheet-ops` for sheet write/readback rules (full-row padding, readback, per-sheet batching).
- `google-workspace` (gws CLI) for Sheets/Drive outside connector.