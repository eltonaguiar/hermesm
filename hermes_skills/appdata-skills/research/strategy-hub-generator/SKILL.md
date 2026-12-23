---
name: strategy-hub-generator
description: Use when editing/regenerating the strategy hub generator.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [strategy-hub, generator, findtorontoevents, antigravity, hold, falsifier, benchmark, deploy]
    category: research
    related_skills: [github-pages-link-audit, trading-strategy-audit, parallel-dispatch]
---

# Strategy hub generator maintenance

The strategy hub is produced by a single generator (`tools/strategy_hub.py` in the
findtorontoevents repo) that ingests submission JSONs and renders
`docs/strategy_hub/strategies_hub.json` + `strategies.html`; those outputs are then
copied into the GitHub Pages deploy repo (antigravity). Any edit to hub data or
rules is a generator edit, never a hand-edit of the rendered JSON (the next regen
silently overwrites hand edits).

## Workflow

1. **Edit the generator** in `findtorontoevents_repo/tools/strategy_hub.py`. Data
   fixes (e.g. filling a missing field) belong in a backfill map loaded by the
   generator, not in the rendered JSON.
2. **Regenerate** with `python tools/strategy_hub.py` (from the repo root). The
   run prints: `hold backfill: applied N mapping(s)`, the status-count dict, and
   `wrote docs/strategy_hub/strategies.html and strategies_hub.json`. Exit 0 is
   the success signal.
3. **Verify the JSON, not the HTML** — load `strategies_hub.json` and assert the
   exact field/count change you intended (e.g. `0` rows missing `hold`, or the
   falsifier-state distribution). Asserting against rendered HTML or a local file
   path can false-negative.
4. **Run the generator's own integrity check** `python tools/strategy_hub.py --check`
   and compare its result to a BASELINE run (git stash your edits, run, unstash).
   It exits 2 on pre-existing data conditions (unfalsifiable prose rows) that are
   NOT your regression — judge by the diff between baseline and your run, never by
   the absolute exit code.
5. **Copy outputs into the Pages deploy repo** (`antigravity_review_Nov192026`):
   `strategies.html` → `docs/`, `strategies_hub.json` → `docs/`. Also copy any
   analysis artifacts into `docs/analysis/`.
6. **Lint + commit + push + verify deploy** in the deploy repo: run
   `python PLAN/tools/js_lint.py docs/strategies.html` (must print JS LINT
   PASSED), then commit, push, poll `https://api.github.com/repos/<owner>/<repo>/actions/runs?per_page=1`
   until the head-sha run shows `completed success`, then fetch the live URL and
   assert content (e.g. zero missing hold in live `strategies_hub.json`). Never
   claim a page is updated until the Actions run succeeds AND the live artifact
   matches.

## Merged multi-view page (`docs/strategies_merged.html`)

The deploy repo ships a single page that embeds the financial views as tabs
(hub, enhanced, mutual funds, r9 audit, drilldown, pick audit, picks, tracker,
forward progress, state, rankings, index-vs-funds, speculative, budget,
simulation, ledger, harvest). Build it from a generator script, never by hand -
it is regenerated whenever a view is added.

1. **One pane per view, lazy.** Each iframe carries `data-src` and no `src`; the
tab handler sets `src` on first activation. Eager iframes pull the 3 MB hub +
ledger + audit at once and the page crawls.
2. **Hash routing.** Activate `location.hash` on load and `replaceState('#'+id)`
on click, so `<page>#budget` deep-links to a view.
3. **Keep a `<noscript>` fallback** listing every view as a direct link - the
noscript CSS block that hides the tab strip must also un-hide the panes.
4. **Group the tabs** (strategy hub / picks & results / money decisions /
signals) with a short uppercase label per row; 17 flat tabs are unreadable.
5. **Verify before and after deploy**: assert every `data-src` target exists in
`docs/`, run `python PLAN/tools/js_lint.py`, then after the Pages run succeeds
fetch the live page and check (a) tab and pane counts match, (b) zero conflict
markers, (c) each referenced page returns HTTP 200, and (d) click one
non-default tab in the real browser and assert the iframe actually rendered
(`f.contentDocument.title` + body length). Static HTML checks alone pass on a
page whose JS never wires up.
- **Cache-bust the live check.** Chrome serves the previous iframe document after
a deploy: open `<page>.html?v=<epoch>` and set the pending iframe to
`<view>.html?v=<epoch>` before asserting. Without it a correct deploy looks
broken (the old frame's content is what you inspect) and you waste a cycle
redeploying something that already shipped.
- **Cross-origin panes cannot be introspected.** A pane embedding another
GitHub Pages site returns a null `contentDocument`; verify with
`Page.captureScreenshot` + vision (look for the remote page's own headings), not
DOM assertions.

Tab labels stay short (<= 18 chars); the long explanatory text belongs in the
per-view pages, not the strip.

### Page-level legend and generated summary pages

- **Put the status legend on the merged page itself, not only inside a tab.**
  Users ask for tooltips on CANDIDATE/ACCUMULATING/etc. on the page they are
  looking at; a legend buried in the Overview iframe does not satisfy that. Render
  a chip strip from `strategies.json` (`counts` map, fall back to counting `rows`)
  with `title` attributes carrying `STATUS — N rows. <definition>`, plus a
  `<details>` legend whose table is Status / Rows / Share / Meaning.
- **Answer "are any categories unfilled?" from the data, in the page text.**
  Compare the defined status vocabulary against the counts and print either the
  empty statuses or "every defined status currently has rows". Surface the
  dimension that IS under-filled instead of stopping at the ladder: execution tier
  (LIVE_PAPER / BACKTEST / none) and kill-condition state are the sparse ones —
  most rows carry no tier at all.
- **Never hardcode a view/tab count in prose.** Bind it to the DOM
  (`document.getElementById('viewcount').textContent = tabs.length`); concurrent
  agents add tabs mid-session and a frozen "18 views" is wrong within the hour.
- **A tab pane is not always an iframe.** A dated inline block can be a `div`
  with class `pane`; style `.pane{display:none}` / `.pane.active{display:block}`
  next to the iframe rules and guard `pane.tagName === 'IFRAME'` before setting
  `src`, or the tab silently shows nothing while the button still highlights.
- **Ship the generator with the page.** Every generated view (`overview.html`,
  `reports.html`) is committed together with its `tools/build_<page>.py` and
  carries a generated-at stamp plus the source artifact names in its header, so
  any number on it can be re-derived.
- **Curated one-liners beat first-paragraph extraction, but only after review.**
  When a delegated model writes the per-report summaries, trim each to a clause
  boundary with an ellipsis, assert every entry ends with `. ! ? …`, and spot-check
  the quoted figures against the source files before publishing; mark them in the
  meta line (`curated summary`) so the page distinguishes curated from extracted.

## Remediation Workflow (P0/P1/P2 Triage)

When a hub integrity audit surfaces systemic issues, classify and remediate in
three priority bands:

### P0 — Data integrity (blocks all downstream analysis)
- **Ledger conflicts**: rows with trades in evidence but status mismatched →
  downgrade to OBSERVE with `n=0`, `evidence.trades=[]`, note explaining the
  conflict. Do NOT backfill; the ledger is the ground truth. Example: 27 rows
  → OBSERVE in one batch.
- **Trade dedupe**: identical `(strategy_id, symbol, side, entry_date, exit_date)`
  groups across `trade_log.csv` + `all_trades.json` → keep first occurrence,
  remove duplicates. Correct `evidence.n` for affected strategies. Example:
  2,337 dup rows removed, 9 strategies' evidence corrected.
- **Code_path repair**: for each row with missing/broken `code_path`:
  1. If engine file exists → verify it resolves; if not, create minimal stub
     (`class Engine`, `run_backtest()` returning empty list + metadata).
  2. If engine cannot be created (missing panel data, no per-trade output) →
     leave `code_path` empty, add note: "No per-trade output; engine absent."
  3. Track: X resolve, Y new stubs, Z empty with notes.

### P1 — Registry & provenance
- **Preregistrations.json**: build a frozen snapshot of all hub rows (CANDIDATE,
  ACCUMULATING, etc.) + nextgen candidates. Schema: `id`, `name`,
  `asset_class`, `status`, `gate_key`, `gate_value`, `oos_window`, `preregs`.
  Merge conflicts by keeping the most recent `prereg_at`. Example: 142 entries
  (135 hub + 7 nextgen), 7 conflicts merged.
- **Source_doc fix**: 120 broken paths → 5 corrected, 115 created as placeholder
  files (README, sweep JSONs, theory scripts), 0 cleared. New reference files
  become generator inputs.

  **Locate them first** (the `validation_errors` list in `strategies_hub.json`
  only names the missing path; it does not say which rows or submissions caused
  it):
  1. Load `strategies_hub.json` and parse the `strategies` array (the rows live
     under the key `strategies`, NOT `rows`). For each missing path, scan that
     array for rows whose `source_doc` equals it (a row can carry several docs
     separated by `;`), and record each row's `source_file` — that field names
     the submission JSON that feeds the hub row (dedup keeps the highest-n copy,
     so that is the file to fix).
  2. Check whether the missing file ever existed in the source repo:
     `git log --all --oneline -1 -- <path>` — empty means it was never committed
     (a dangling reference); a commit means it existed and was renamed/moved/removed.
  3. Search for near-renamed variants before creating a placeholder — e.g.
     `investments/live-monitor/research/live-vs-research.html` actually existed as
     `live-monitor/research/live-vs-research.html` at repo root. When the file
     exists at a slightly different path, fixing the `source_doc` reference is
     the right move, not fabricating a stub.
  4. Beware the validator checks only the first `;`-split path:
     `os.path.join(ROOT, sd.split(";")[0].strip())` — for a multi-doc
     `source_doc`, confirm EACH component exists, not just the first.

### P2 — Validation & gates
- **Hub validation**: run `python tools/strategy_hub.py --check` and assert 0
  new failures vs baseline. Document pass/fail per gate.
- **B&H excess mandate**: **long-only claims MUST show buy-and-hold excess**
  (strategy pct − B&H pct > 0 net of cost). Any long-only strategy failing this
  → downgrade to OBSERVE with note. This is now a binding constraint (H-201
  lesson). Crypto MTF/vol-trend: −0.46 to −0.98%/trade OOS → OBSERVE.
  Equity RSI/breakout: ≈0 excess → flagged, kept CANDIDATE.
- **Champion overlays**: create placeholder rows for head-to-head comparison
  against class champions:
  - `R18_overlay_sma200` (CRYPTO, OBSERVE)
  - `R2_overlay_vol_target` (EQUITY, OBSERVE)
  - `R13_sweep_tp0.08_sl0.08` (MEMECOIN, OBSERVE)
  Each gets a minimal engine stub. Status = OBSERVE (not CANDIDATE) until real
  evidence exists. Pre-registration cites verified OOS window (mean-return frame),
  not headline leaderboard full-sample n/t.

### Bot activity recovery
- Concurrent bots push auto-commits every 2–4 min. Local checkouts get clobbered.
- **Pattern**: `git checkout -b <fresh-branch> <stable-base>` (e.g.
  `hermes-fixes-20261205`), commit all remediation artifacts there, push, verify
  via `git ls-remote`. Never fight the bot's branch; cut a clean line.

### Theory registry & strategy research
- **Theory registry** (`theory_registry_YYYY_MM_DD.py`): catalog all strategies
  (116 in session) across asset classes with metadata. Serves as the single
  source for champion comparison and new-direction research.
- **Strategy directions doc**: 5-class research (CRYPTO funding-rate carry +
  market-neutral, EQUITY seasonal/momentum expansion, MEMECOIN fixed sweep
  variant, PENNY seasonality gap, ETF market-neutral long/short SPDRs).
  Outputs: prereg JSON + submission JSONs per candidate.
- **Parallel build**: dispatch strategy builds via `parallel-dispatch` with
  `fr-largectx` (large context, no RPM) for data-heavy backtests; each writes
  a submission JSON to `research/hermes_edge_lab/submissions/`.

## Falsifier rewrite workflow (prose → machine-readable)

When `--check` flags n>=100 rows whose falsifier text is `unparsed` (or an
excess clause with no baseline and1. **Enumerate**: run `python tools/strategy_hub.py --check` and capture the
   ERROR lines; baseline-count them first (these are pre-existing conditions —
   a run exits 2 regardless).
2. **Find the feeding submission**: the hub row's `source_file` field in
   `strategies_hub.json` names the submission JSON that won dedup (dedup keeps
   the highest-n copy). Edit THAT file — the same id can exist in several
   submissions (e.g. FU-04 in buffy.json n=0 and hermes-unblock-free.json
   n=464; only the latter reaches the hub).
3. **Only apply semantics-preserving rewrites**: prose wrapper around an
   existing pattern (`"If OOS t does not stay above 3.0 at n>=100..."` →
   `"t <= 3 at n>=100"`) and direct translations that keep the same kill
   condition. Do NOT auto-edit rows where the rewrite changes kill behavior:
   OR-clauses (the parser supports one clause), unrecognized metrics (hit-rate
   ≠ t-stat), or qualitative caveats (R18_crypto_monthly_rp_mom) — those
   need an author decision.
4. **Preserve file serialization**: for small files that round-trip exactly at
   a known indent, dump with the same indent (`json.dumps(d, indent=N,
   ensure_ascii=False)`). For large multi-MB files, do targeted
   `.replace('"%s"' % old, '"%s"' % new)` on unique strings — assert the old
   string occurs exactly once before replacing (a count > 1 means ambiguity;
   resolve by reading the context near each occurrence).
5. **Regenerate, then re-run `--check`**: the ERROR count is the verification
   metric. Compare to baseline, not the absolute exit code.
6. Deploy via the normal lint/commit/push/verify path.

## Adding a derived per-row field when the regen cannot be trusted

`python tools/strategy_hub.py` on this host is NOT a faithful reproduction of
origin/main's hub: without the gitignored `docs/strategy_hub/pbo_cscv.json` every
CANDIDATE is capped to OBSERVE (26 rows on 2026-12-07), and without the canonical
ledger/panel inputs rows flip to BLOCKED_ON_DATA with `entry price does not
reproduce` (12 rows). Regenerating to add one field therefore ships a different
board. Measure it: diff `id -> status` between `git show origin/main:...` and the
fresh output; if any CANDIDATE is lost, the regen is unusable as a vehicle for the
change.

Correct pattern for an additive field:
1. Implement the derivation ONCE in the generator (e.g. `apply_variants_provenance`,
   `variants_summary`, a `variants_attested_clause` used by `render()`'s existing
   paragraph so the next faithful regen reproduces the page text).
2. Ship `tools/add_<field>.py` that IMPORTS the generator and applies the same
   functions to an already-published hub JSON + HTML (the deploy/mirror repo has
   no generator, so pass `--submissions/--prereg/--variations` pointing at the fte
   checkout).
3. Make it prove itself additive before writing: deep-copy the parsed hub, then
   flatten-diff every pre-existing key and fail on any change outside the new
   fields plus the new top-level summary. This is what catches a re-serialisation
   that silently reformats 50 MB.
4. Round-trip the JSON exactly: the committed hub is `json.dumps(indent=2,
   ensure_ascii=False)` line-for-line once you match its line ending (these files
   are CRLF in the working tree). Verify `dumps(loads(raw), indent=2)` + CRLF
   equals `raw` BEFORE adding keys, or the diff drowns the change.
5. NEVER read back your own stamp: `variants_tried` is also a declaration key, so a
   second run of the tool would treat an INFERRED count as a submission
   declaration and upgrade it to DECLARED. Skip the stamped key when scanning the
   row, and prove idempotence by running the tool twice and comparing the
   distribution.
6. Default to null/`unknown`, never 1: a `1` default silently asserts every row is
   one pre-registered test, which is exactly the assumption a provenance field
   exists to expose. Print the distribution and the attested share of the board
   trial count N beside N on the page.
7. Only attribute counts you can join. The hash-chained `docs/trial_registry.jsonl`
   (680 enumerated variants, 34 families) and `docs/prereg_registry.json` (14-trial
   denominator) do NOT join to hub row ids - no exact id, name-slug or symbol match
   - so they belong in a caveat, not in `variants_tried`. A name/token match to a
   variation-lab family (id/name/rule) is the weakest tier: label it `inferred` and
   name the matched field in the note.

## Verdict changes a submitter asks for: adjudicate, never transcribe

A submission that ships `ELIMINATED`/`RETIRED` is a **withdrawal** - a verdict published
under the agent's name. It is not a field to copy.

1. **Adjudicate in the generator** (`apply_withdrawal_reasons()`): accept on a submitted
   reason (`submission_note`) or a fired falsifier (`_falsifier_eval()`, shared with
   `apply_falsifiers()` so the two cannot disagree); otherwise REVERT the row to
   `status_before_withdraw` and record `withdrawal.derivation` naming `falsifier_state`,
   `proof_status`, `oos_contradicts`.
2. **Run it after `apply_falsifier_defaults()` and before `apply_falsifiers()`.** A
   reverted row must then be graded like any other; a withdrawal accepted after the
   ladder would escape it.
3. **A later evidence pass outranks the retraction.** If `status_source` is not
   `submission (withdrawn)` (OOS split, hygiene, PBO), skip the row - overwriting an
   evidence kill with a revert reinstates a row the data already killed.
4. **Quarantine is the last status writer and does not rewrite `status_source`.** A row
   it holds out keeps `submission (withdrawn)` beside `QUARANTINED`; the gate must read
   that pair as coherent (`quarantined` / status == QUARANTINED), or every regen fails.
5. **Never publish a placeholder reason.** Ban the literal phrase in CI
   (`tools/check_withdrawal_reasons.py` scans `strategies_hub.json`, `strategies.json`,
   `strategies.html`, `drilldown_v4.html`, `audit*.{html,json}`) and fail any published
   withdrawal with no adjudication record.
6. **Backfill the published artifact, do not regen it.** `tools/backfill_withdrawal_reasons.py`
   imports the generator and applies the same pass to the committed JSON, recomputes
   `status_counts`, then `python tools/hub_pick_audit.py` regenerates `audit.html` +
   `audit_summary.json` deterministically from hub + `trade_log.csv`. `strategies.html`,
   `strategies.json` and `drilldown_v4.html` are written only inside `render()` and stay
   stale until the hourly exploration cron regen - say so instead of hand-editing them.
7. **A declared-only row that is reverted keeps its caveat.** Name
   `proof_status=declared_only_no_ledger` and that `n` is a declared count, not a ledger,
   or the revert overstates the evidence.

## Generated HTML pages: content lives in the generator

A page with a generator is a build artifact even when it also carries hand-written prose. Audit sections,
tables, callouts and banners added by editing the HTML are erased by the next rebuild — and on a repo with
several seats that rebuild arrives from someone else, without a warning.

1. **Put page content inside the generator** (a module-level constant or a render branch). A paragraph in
the HTML is a paragraph with a half-life of one regen.
2. **Ship a `--check` that re-renders in memory and compares to the file**, so a hand edit or a stale page
  is caught in about a second instead of after a deploy. Make it exit non-zero and say which file drifted.
3. **After any other seat's rebuild, re-assert your sections exist** before assuming they survived. A
  `search_files` for one distinctive heading is enough; the failure is total and silent.
4. **Object to a cell, never to a table.** When a number inside a section is wrong or misattributed, patch
  that number in the generator. Deleting the enclosing table to remove one bad figure also destroys the
  page's only treatment of the topic, and the deletion looks like a considered decision.
5. **A generator that dropped figures because nothing generated them is fixed by generating them.** Add the
  simulation/derivation to the generator and emit it into the JSON; do not re-paste the numbers with a note.
6. **Watch timestamp/content drift.** A page and its JSON can carry a `generated_at` that predates commits
  which patched their content. If the stamp no longer describes the file, say "content revised after the
  stamped time" in the review and add a `content_revised_at`-style field rather than letting readers age the
  page by a stamp that is wrong.

## Cost basis: the declared cost must be the basis of every statistic

A row declares `cost_bps_rt`; every published statistic (mean, t, PF, win rate,
IS/OOS, gated holdout, annualised) is recomputed from per-trade `net_pct` values
that the row's own engine emitted at its own cost. Nothing ties the two together,
so a declaration is routinely not the cost the evidence was measured at (27 rows
on 2026-12-07; E1-MIMO had charged a cost on 45 of 169 trades).

1. **Measure the applied cost as `gross_pct - net_pct`, never from the trade's
   `cost_bps_rt` stamp.** On seven rows the stamp said 0 while the net values
   already carried the declared cost — restating those would charge it twice.
2. **`basis = max(declared, measured)`, and `net = gross - basis/100` on EVERY
   trade.** A declaration is corrected UP to a measurement (repricing the evidence
down would flatter the row); a declared figure is never lowered to an applied
one. Consequence: no published mean improves, rows either get worse or keep
their numbers with a corrected declaration.
3. **Restate the trades in the hub, not only the statistics.** Every downstream
   reader (reconciler, `all_trades.json`, canonical ledger, the Pages copy)
   re-derives from those values, so a fix applied only beside them is undone by
   the next reader.
4. **A row with no `gross_pct` cannot be measured**: stamp
   `cost_basis.status = not_restatable_from_ledger` with the reason and the
   applied cost's source. Report it as unverifiable; never as verified, never
   silently skipped.
5. **Implementations:** `findtorontoevents_repo/tools/cost_basis.py` (emitter,
   wired into `strategy_hub.reclassify_from_trades`), `tools/check_cost_basis.py`
   (generator-side gate), and in the Pages repo
   `tools/cost_basis_restatement.py` (restates published rows + `--check` that is
   ledger-free: it re-derives from the trades the hub embeds).
6. **Keep an integral cost an int.** `restate()` that writes `cost_bps_rt = 6.0`
   where the ledger had `6` rewrites every line of a 106k-trade ledger; compare
   first, and stamp `int()` when the figure is whole.
7. **Place the restatement AFTER the data-integrity gates, not before them.**
   Wiring `cost_basis_restate_row` into `reclassify_from_trades` put its
   `except MissingCostError: continue` above the E0.3 degenerate-ledger gate, so a
   row with no declared cost skipped the gate entirely and kept `CANDIDATE` — the
   tests that pin the gate then fail on every leg while the cost work looks
   correct. A new precondition must never sit between a row and the verdict: run
   the integrity gates first, then restate, or convert the missing declaration
   into an explicit status (`BLOCKED_ON_DATA`, `status_source: cost undeclared`)
   instead of `continue`.

## Class benchmarks: one declared map, a fail-closed render gate, published panels

A regen on a host without `data/cache/hub_scan/` silently benchmarks every class against SPY. On
2026-12-08T03:39Z that retagged 223 rows `"<CLASS> buy-and-hold unavailable - SPY used"` and flipped 46
verdicts (BOND 19 BEATS -> 0 of 29; CRYPTO gained a +14.1pp median "excess"). The fallback is visible in
a text field but unqualified in the ranking, so it never reports itself.

- **One declaration**: class -> series lives in `tools/class_benchmarks.json`, read by BOTH
  `tools/strategy_hub.py` and `tools/check_class_benchmarks.py`. Do not hardcode a second copy; a missing
  map file raises at import instead of defaulting to SPY. FUTURES -> ES=F, PENNY -> IWC (SPY was a
  large-cap substitution); OPTIONS declares `no_class_benchmark` because a position that expires has
  nothing to hold - its verdict is suppressed, never defaulted to LAGS.
- **Two gates, both fail-closed**: `class_benchmark_gate()` runs inside `render()` before any artifact is
  written (a mapped class carrying a fallback string, a suppressed verdict or another series ->
  `SystemExit`), and `python tools/check_class_benchmarks.py` reads only the published hub so it runs in
  CI where the panels do not exist. `benchmark_vs_spy()` never substitutes SPY: a missing panel returns
  `no class benchmark available ... verdict suppressed`.
- **Publish the panel, not just the number**: `publish_class_panels()` copies each mapped series to
  `docs/strategy_hub/class_benchmarks/<declared name>.csv` plus a README with the recompute formula,
  because `data/cache/` is gitignored and a verdict nobody can re-derive is not evidence. The hub's
  `class_benchmarks` block names series, panel file, coverage window and the windows the rows used.
  Hand-check one row from that directory before claiming restoration.
- **Declare the published filename in the map; never build it from the symbol.**
  `"%s_1d.csv" % sym.replace("=", "_")` is exactly what `panel-filename-guard` bans (EURUSD_X is the
  2021-only spelling).
- **Annualise the baseline over the span it covers.** Rows whose window starts before their panel (1981
  equity rows vs SPY 1993) used to divide the covered return by the longer row span, deflating the
  benchmark; annualise over the price span and stamp `bench_window` when it differs from the row window.
- **Anchor constants move with the class baseline.** PC-09 became 10.7 BEATS on IWC (was 11.9 LAGS on
  SPY). Update `tools/ci_anchor_gate.py` and, only when the mirror actually carries the new hub, the
  review repo's `PLAN/tools/ci_anchor_gate.py` + `verify_anchor_parity.py`.
- **Windows checkout quirk that blocks every local regen**: `pbo_cscv.json` stamps the sha256 of LF
  bytes, `core.autocrlf=true` checks the matrix out as CRLF, so `pbo_gate` rejects it ("pbo_matrix:
  sha256 mismatch") and the regen exits 2. Run `python tools/pbo_cscv_artifact.py --write` first - it
  rewrites LF and git shows no diff. Linux CI is unaffected. `tests/test_panel_filename_guard.py::
  test_repository_is_clean` also fails only on Windows (backslash vs forward-slash allowlist keys).

## A benchmark figure must print its window in the same sentence/cell

The annualised benchmark is computed per ROW over that row's own first-entry-to-last-exit span, so one
series yields many values on one page (2026-12-08: SPY 33, BTC 36, IWC 8). Printing `Annualised over its
own window: +X vs SPY +Y` without the dates made 223 rows read as one class benchmark and turned a
correct pair (IWC 10.7 over 2009-12-28..2026-01-30 and 11.9 over 2009-04-06..2026-11-24) into an
unresolvable "contradiction". Both numbers were right; only the span was missing.

- **Render the span, never choose a value.** `bench_sentence_html()` puts the window *and* `ann_method`
  inside the headline sentence (a `vintage-portfolio-compounded` number is not a buy-and-hold claim), and
  returns `""` for a window-less block rather than printing an unattributed figure.
- **Three table columns, not prose**: `bench` (series), `bench %/yr` labelled *row-window*, `bench window`,
  each row also carrying `data-bser`/`data-bann`/`data-bwin` for sorting (add `'bann'` to the JS `num()`
  list). Insert the cells where the header has them; `exptoggle` hides columns by header index, so a
  header/cell count mismatch renders the table misaligned (the page-level gate catches it).
- **One class figure per class card**, over the class window, from `class_benchmark_descriptors(rows)`,
  with a line saying the per-row column is that row's own window. Without it a reader cannot tell
  "the class benchmark is +9.1" from "this row measured +10.7 against it".
- **Fail closed in `render()`**: `benchmark_window_gate(rows)` raises `SystemExit` before any artifact is
  written if a `benchmark` block lacks `window` or `ann_method`; `tools/check_benchmark_windows.py`
  re-checks the published hub AND page in CI (header keys present, one `<td class='bwin'>` per benchmarked
  row, a `row-window` chip beside every verdict, no `Annualised over its own` without a date);
  `tests/test_benchmark_windows.py` pins the helpers and the failing render.
- **The review mirror inherits the fix, it does not get hand-patched.**
  `tools/mirror_upstream_ledger.py --upstream <fte> --builder <fte>/tools/strategy_hub.py --renders` is
  the only correct page refresh, and it REFUSES when a row's ledger diverges
  (`mirror refused: <ID> carries ledger rows that differ outside the delta; merge it by hand`). That is a
  real stop sign - the mirror restates cost and applies its own quarantine/PBO vintage, so a blind copy
  publishes a render of upstream's ledger over the mirror's hub of record. Adjudicate the ledger diff in
  the mirror, then `tools/regen_class_benchmarks.py --builder <fte>/tools` (without it PENNY still quotes
  SPY and no IWC value appears on the mirror page at all).

## Pitfalls

- **There is exactly ONE ledger classifier: `reclassify_from_trades()`.** `main()`
  runs it after `apply_measured_ledgers()` over the whole board; that pass
  subsumes every per-row re-ladder (dedupe, cost restatement, E0.3/E0.4, DSR,
  ladder, `status_source`). Do not add a second per-row ladder on a
  `status_source is None` guard: ingest and `apply_measured_ledgers()` stamp
  every row, so the guard has 0 candidates, and the board-wide pass would
  overwrite its verdict anyway. New ledger sources must attach trades BEFORE the
  final pass. `tests/test_hub_status_exits.py` locks this in.
- **Run hub tests with plugin autoload disabled on this host.**
  `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` avoids a duplicate `--browser` option crash
  from two seleniumbase installs; invoke
  `C:\Users\zerou\AppData\Local\Programs\Python\Python314\python.exe` with
  `PYTHONPATH` unset.
- **The hub row list lives under `strategies`, not `rows`.** Parsing
  `strategies_hub.json` with `data["rows"]` silently yields an empty list and a
  false "0 rows" conclusion. The top-level objects are `strategies` (the rows),
  `validation_errors`, `agents`, `status_counts`, `dedupe_notes`, `open_picks`,
  `recent_closed`, `class_performance`, `class_baseline_leaderboard`.
- **The hub row's `source_file` is authoritative for which submission feeds it**
  — dedup keeps the highest-n copy; editing another file carrying the same id
  changes nothing in the rendered hub.
- **Assume the generator's backfill map is in the workspace scratch dir.** The map
  is loaded via a relative path from the generator file, so write/merge the map in
  `C:/Users/zerou/AppData/Local/hermes/cache/scratch/` — the exact path the
  generator resolves. If the map is written elsewhere the generator silently
  applies nothing.
- **Merge ground-truth additions INTO the existing map**, don't replace it: keep
  prior `mappings` (they are still needed), add the new keys, and update
  `backfilled`/`stayed_null` counters. Then regenerate and assert the missing-hold
  count goes to 0.
- **The `--check` unfalsifiable gate is vocabulary-sensitive.** It treats
  `falsifier_state` not starting with `evaluated`/`TRIGGERED` as unfalsifiable at
  n≥100. If you normalize eliminated rows' falsifier state, use the prefix
  `evaluated - eliminated via <source>`, NOT `eliminated - <source>` — the bare
  form trips the gate.
- **`render()` re-runs `apply_falsifiers()` after the main pipeline.** Any
  falsifier-state normalization you add in the main flow gets overwritten. Put the
  normalization INSIDE `apply_falsifiers()` (the `elif note:` branch) or inside
  render, not in a main() pass.
- **Audit flags are not all real mismatches.** `status=ELIMINATED` with
  `falsifier_state=TRIGGERED` is CONSISTENT (the trigger is exactly what
  eliminated it) — only rows where falsifier_state is `evaluated - not
  triggered`/`unparsed` under ELIMINATED are genuine inconsistencies. Separate the
  real subset before writing a fix.
- **`benchmark_vs_spy` returns `None` on no-data; callers guard on falsiness and
  `isinstance(..., (int, float))`.** If you convert the no-data paths to an
  explicit `{verdict: NO_DATA, reason: ...}` dict, you MUST collapse it back to
  `None` at the render entry point (page rendering indexes
  `_bench["strat_ann_pct"]` unguarded) while keeping the dict in the JSON payload.
- **Before patching, read surrounding context** (line numbers drift as you edit):
  use a targeted context-aware patch and re-read after each edit — a loose match
  can silently delete an adjacent line (observed: a payload field vanished).
- **Deploy repos carry other agents' dirty files** (e.g. `strategies_enhanced.html`,
  `docs/reports/`). Stash the unrelated file before pull --rebase/push and pop
  after; never commit it.
- **Deploy can fail on a gate even when js-lint passes** (e.g. a dead `code_path`
  not in the `_code_missing.json` allowlist). If the Actions run fails, check the
  other gates in `github-pages-link-audit` before assuming it's the HTML.
- **B&H excess gate is absent from the generator** — the hub's ladder lacks a
  buy-and-hold comparator for long-only claims. Add a B&H excess check in
  `apply_falsifiers()` or as a new falsifier before promoting any long-only
  row to CANDIDATE/FORWARD. Current workaround: manual downgrade to OBSERVE
  with note when excess ≤ 0.
- **Champion overlay rows lack B&H benchmark in hub** — excess gate unevaluable
  until comparators backfilled. Pre-register with B&H comparator attached or
  the excess bar cannot be applied.
- **Concurrent bot auto-commits clobber working trees** — never assume a local
  checkout matches origin. Always `git ls-remote` to verify the remote SHA before
  claiming artifacts landed. Fresh branch from stable base is the only reliable
  recovery.
- **A local clone of this repo can have an UNRELATED history, so `git rebase origin/main`
  replays dozens of upstream commits and conflicts on files you never touched.** Recover with
  `git rebase --abort`, then `git checkout -B <branch> origin/main` + `git cherry-pick <your-sha>`
  and push `HEAD:main` (retry the fetch→cherry-pick→push cycle a few times; bots commit every
  few minutes). If a hook keeps rewriting a tracked file under `.claude/skills/` and rebase refuses
  with "unstaged changes", `git update-index --skip-worktree <path>` instead of fighting it.
- **Generator backfill map path is workspace-relative** — write maps to
  `$TMPDIR/` (scratch), not the repo root, or the generator silently applies
  nothing. The exact scratch path is `C:/Users/zerou/AppData/Local/hermes/cache/scratch/`.
- **Never hand-edit rendered JSON** (`strategies_hub.json`) — the next regen
  overwrites it. All data fixes go through the generator (backfill map,
  falsifier normalization, submission files).
- **The same rule covers rendered HTML.** Hand-added sections in a generated page
  (audit prose, tables, banner notices) vanish on the next rebuild, including a
  rebuild run by another seat. Emit them from the generator, and emit banner or
  notice text from live artifacts through one shared helper so the numbers inside
  it cannot age.
- **SPY benchmark cache horizon determines benchmark correctness.** `spy_series()`
  prefers `data/cache/hub_scan/SPY_1d.csv` (full history); without it the
  yfinance fallback returns ~10y (2016+), silently deflating long-window rows
  (HERMES-N07: bench 3.6% → 8.6% on full-history regen, verdict BEATS→LAGS).
  Before trusting a long-window row, confirm the cached series spans the row's
  window. The cache is gitignored (`data/cache/`), so CI cannot produce it — run
  the regen locally with the full-history cache present, then commit the hub as
  the deployable artifact (CI does not regen it).
- **The generator's `ROOT` comes from `__file__` — importing it out-of-tree makes
  the SPY cache vanish and silently deflates everything.** `ROOT = dirname(dirname(abspath(__file__)))`, and `spy_series()` resolves the cache under ROOT. If you import the module from a tempfile/scratch copy (e.g. for a parity check), ROOT points there, the cache is missed, and the yfinance fallback (2016+) is used instead — a stale hub can then LOOK canonical. Always stage the generator source into the fte `tools/` directory and import from there (with cwd = fte repo), never from a tempfile.
- **Vintage-cohort compounding for overlapping-hold ledgers.** Sequential product
  double-counts capital when multiple legs share a period (ETF-SWEEP-1: 6 legs
  open at once — 71% naive → 21.2% corrected). Group trades by entry-date vintage,
  equal-weight mean per cohort, then compound cohorts; use first-entry→last-exit
  as the window (not first-exit).
- **When scripting edits to committed JSON, preserve the file's own indent width
  and CRLF line endings** — detect indent from the first key line of the original
  bytes, dump with the same indent and newline style, or the diff balloons to
  hundreds of thousands of lines and drowns the real change.
- **Rebuild polluted branches with `git checkout -B <name> origin/main && git
  cherry-pick <shas>`** instead of fighting rebases on a branch that accumulated
  unrelated commits (remediation waves, reconcile batches). Verify ancestry with
  `git merge-base` and skip already-applied shas; force-push the clean history and
  confirm the PR head via `gh api` (its summary can lag the push).
- **`git add` on a conflicted path stages the conflict markers.** After
  `pull --rebase --autostash` reports `UU <path>`, the working file still holds
  `<<<<<<<`/`=======`/`>>>>>>>`; `git add` marks it resolved as-is and the markers
  ship to Pages (the JS gate only sees a syntax error if they land inside
  `<script>`). Resolve by regenerating or merging the content first, assert the
  markers are gone, and only then `git add`. After committing, re-check the
  committed blob (`git show HEAD:<path>`) - the working tree can look clean while
  the commit is broken, and a push cannot be un-shipped.
- **Concurrent agents edit the same merged-viewer page.** An upstream commit can
  add a tab to `docs/strategies_merged.html` while you are rewriting it. Treat
  upstream as authoritative for the tab inventory: pull, diff the tab list (
  `grep -o 'data-src="[^"]*"' upstream-version`), fold any new view into your
  regenerated page, and re-verify. Hand-merging the two HTML bodies leaves
  duplicated `<header>`/`<nav>` blocks and loses one side's tabs.

- **A regen can move a row's history BACKWARDS and still exit 0.** On
  2026-12-08T01:23Z the exploration regen re-dated six ETF rows to an older close
  (SPY/TLT/GLD panels ended 2026-12-04 while FX advanced to 2026-12-08), lost two
  closed trades and silently re-closed four more; the run looked green. Always run
  `python tools/panel_freshness_gate.py --previous git:HEAD` after a regen: it
  enforces `max(exit_ts)` monoticity per row AND per (row, symbol), writes
  `docs/strategy_hub/panel_freshness.json` (per-symbol panel max-date table +
  verdict + lost-vs-re-dated trades) and exits 1 on a violation. Do not treat a
  shorter series as an off-by-one: diff the two hubs' trades, because a truncated
  feed re-dates the same trade (same entry, earlier exit) instead of dropping it.
  Also: `cron_explore_strategies.run()` logs only the last 20 lines by default —
  that tail hid the nine ETF/bond yfinance lines (SPY..SHY) at the head of the
  refresh; pass `tail=0` for freshness-critical steps.

## References

- `references/hub-data-contract.md` — field shapes for the hold map and falsifier
  state that the generator's gates read.
- `references/verdict-file-provenance.md` — building a single-source status/verdict
  JSON: refuse on any missing input, stamp source hashes, keep the output
  byte-stable, and prove it with the four-scenario test (missing sources, double
  build, mutated source, unknown id).
