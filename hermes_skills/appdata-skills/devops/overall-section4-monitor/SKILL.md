---
name: overall-section4-monitor
description: Monitor Section 4 board and paper picks.
version: 1.0.0
tags: [monitoring, verification, task-board]
related_skills: []
---
# Overall Section 4 Task Board Monitor

Use when monitoring the OVERALL Section 4 task board (R1-R14), tracking paper picks, verifying evidence files, and updating board states.

## Procedure

### 1. Evidence File Verification
- Check `notes/2026-12-15/` for etf-slot4-rejection-*.md, current-market-active-picks-20261215T2157Z.md
- Check `alpha_engine/data/closed_picks.json` for ledger verification
- Files NOT in `notes/2026-12-16/` (common path mistake)

### 2. Paper Picks Monitoring
- Use original entry prices: BTC:45300, ADA:0.1202, LINK:6.963, INJ:4.699
- Fetch live OKX prices via API; send a browser User-Agent header (OKX returns 403 to bare urllib). For daily closes use OKX `bar=1Dutc`: the default `bar=1D` is UTC+8-aligned and its closes differ from UTC daily closes by 0.5-1.7% (verified 2026-12-21: BTC +0.0002%, ADA 0.0%, INJ −0.0204% with `1Dutc`). If a feed fails, fall back to Coinbase spot: `https://api.coinbase.com/v2/prices/<SYM>-USD/spot`.
- Compute avg return as mean of individual pair returns
- **Check earlier rows for TP/SL hits before logging a pick as OPEN.** TP is entry x 1.07 for this set (LINK 6.963 -> 7.45). A later monitor row that lists a pick as OPEN can be wrong if an earlier row already logged its TP - once TP/SL hits, the pick is CLOSED and its return is locked at the exit, not its live PnL. If you find the inconsistency, append a CORRECTION row instead of another OPEN row.
- **Never assert branch/worktree state from memory — re-derive it live every turn you rely on it.** An unpushed local branch + its worktree can be deleted between sessions (then `git worktree list` shows the main checkout at `00000000000 (error)` and the branch ref is gone), and the main checkout's `.git/HEAD` can corrupt to `refs/heads/.invalid` so `worktree add` fails with 'failed to resolve HEAD as a valid ref' even though `fetch` still works. `git rev-list --left-right --count origin/main...HEAD` returning EMPTY output (not `0\t2`) is the smell — empty MEANS wrong-cwd/broken repo, not 'in sync'. Recovery path that worked: check the worktree path exists → check `refs/heads/.invalid` in `.git/HEAD` and `symbolic-ref HEAD refs/heads/main` to fix → `git worktree add -B <branch> <new path> origin/main` → re-apply patches → verify `rev-list` is non-empty on this turn. Unpushed local commits are NOT durable: say so, and treat 'preserved' claims as unverified until re-checked on the spot.
- **The googledrive spreadsheet writer takes `values`, not `data`, and chokes on very long inline strings.** WRITE_SPREADSHEET_VALUES requires range + values (+ optional value_input_option); passing `data` returns INVALID_ARGUMENTS. Very long cell text can also make the whole tool_call arguments blob fail to parse ("calls is not valid JSON") before the request is sent - write one call at a time and keep each HERMES cell concise (numbers, verdict, source), splitting a long entry across columns instead of one giant string.
- Log to: (a) Google Sheets HERMES block (api rows 112+), (b) local xlsx (rows 172+)
- Always readback-verify after writing

### 3. Sharpe Calculation Standards
- **Per-pick Sharpe**: mean/StdDev of n picks
- **t-statistic**: mean / SE (where SE = StdDev/sqrt(n))
- **Annualized**: per-pick Sharpe * sqrt(trades/year)
- DSR = per-pick Sharpe (same scale)

### 4. Board State Updates
- R1-R14 are DONE when evidence files exist and match
- ETF slot-4 FROZEN when hedged Sharpe < 0.5 OR alpha t < 1
- NEVER mark as DONE without on-disk artifact verification

## Pitfalls

- **Path confusion**: Evidence files for 2026-12-15 tasks are in `notes/2026-12-15/` not `notes/2026-12-16/`. Always verify with `ls -la` before declaring files missing.

- **Don't assume the next log row number**: the HERMES block is not a contiguous counter, and remembered row numbers go stale fast. Rows you appended earlier can sit above rows written by other agents, and the block can run far past the last number you remember (it ended at row 252 when memory said 193). The tab also holds OTHER agents' blocks (cron/discovery sections) starting further down, so appending at a guessed row either overwrites someone or lands inside a foreign block. Scan in windows (`HERMES!A180:G215`, `A300:G390`, ...) until you find the last populated row of YOUR block and the next block header, append before the header, then read back the exact cells you wrote.

- **Sharpe ambiguity**: -0.447 vs -3.69 is a scale/label mismatch, not data contradiction. -3.69 is typically the t-statistic (mean/SE); -0.447 is presumably annualized or differently-scaled. Always label which metric you report.

- **A test failure in a sparse-checkout worktree may be a missing directory, not a defect.** Before reporting "pre-existing failures on main", add the module's top-level directory to the sparse set (`git sparse-checkout add audit_trail`) and re-run: a suite that showed 2 failures came back 65 passed once audit_trail was present. Only report failures from a checkout that contains everything the test imports.

- **MSYS `/tmp` is invisible to native Windows Python.** A file written as `/tmp/x` from bash lives under the MSYS install, so `open('/tmp/x')` in a native interpreter raises FileNotFoundError. When a native tool must read a temp file, write it inside the worktree (or `$TMPDIR`) instead - the same rule applies to `--out`/`--json` flags handed to native programs.

- **Price-cache anomaly**: a live quote that lands on an exact round number (e.g. BTC exactly 45000) is suspect. Re-fetch before logging; a real tape showed 45069.1 right after a 45000.0 reading. Log the verified value, never the cached one.

- **openpyxl `ws.max_row` lies**: a sheet with formatting far below the data reports max_row at the last formatted cell, not the last populated one, so appending at `max_row+1` buries rows hundreds of lines under the real block end. Always scan upward for the last row where any of A:G is non-empty, append there, and read back the exact cells. Keep the local xlsx contiguous with the api sheet: if earlier api rows were never mirrored locally, append the missing rows too instead of jumping to the newest number, or the two blocks silently diverge.

- **A DONE board does not need another monitor tick**: when R1-R14 are all DONE with verified evidence and the user says "continue", the highest-leverage action is a FRESH evidence check (re-verify one artifact or re-fetch one price), not repeating the same paper-picks monitor indefinitely. A productive variant: take ONE pre-registered idea from the trading docs and run it with its own stated kill metric (costs, IS/OOS split, placebo), logging numbers + verdict. If nothing changed and nothing is left to test, reply in one line that the board is complete - do not re-log the same status.

- **Verify a merged PR's code by running its tests on `origin/main` in a sparse worktree, not by trusting the merge notice.** `git worktree add --no-checkout --detach <dir> origin/main` → `sparse-checkout init --no-cone` → `sparse-checkout set /file.py /tests/test_x.py` → `git checkout origin/main` → run pytest with the interpreter that has the deps (`C:/Users/zerou/AppData/Local/Programs/Python/Python314/python.exe` on this host) → `git worktree remove --force <dir>`. It runs on the merged tree (and its imports) without checking out tens of thousands of files.

- **After a CI silent-green fix merges, reproduce the runner's constrained environment on merged main to predict the next scheduled run.** Read the last pre-merge run log (`gh run view <id> --log`) to see which source actually returned data and which check rejected it, then simulate on `origin/main` (e.g. set `EnhancedDataFetcher.CRYPTO_SOURCES` to the only reachable exchange, call `validate_data_freshness(interval_minutes=60)` vs `max_age_minutes=15`, call `fetch_crypto`) and quote the next cron time from the workflow file (`cron: '6 */6 * * *'` → next 06:06 UTC). A workflow can conclude SUCCESS while printing `FAIL <sym>: 0 rows` — the log lines are the evidence, not the conclusion. Observed on GitHub-hosted runners (2026-12-22): Binance 451 geo-block, Bybit 403 CloudFront country block, OKX and KuCoin reachable — the first post-merge run 50989456194 was GREEN via OKX (300 rows each BTC/ETH, EUR/USD 41 rows) and committed the health report.

- **Local xlsx vs API sheet rows are separate blocks and drift apart.** On this host the local workbook is `C:\Users\zerou\Downloads\Trading Edge Tracker — 2026-12-14 (2).xlsx`, sheet `HERMES`: back it up (`.bak` + a scratch copy), assert the target row is empty and the row above is your own last entry, write cols A-G, save, re-open read-only and confirm the row and the next `=== BLOCK:` marker are intact. The local row number is NOT the API row number (observed: API row 315 ↔ local row 280) — never compute one from the other; details in `overall-section4-task-board` pitfall 13.