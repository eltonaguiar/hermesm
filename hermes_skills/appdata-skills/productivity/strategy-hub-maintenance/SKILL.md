---
name: strategy-hub-maintenance
description: Use when maintaining the strategy hub (regen, verify).
version: 1.0.0
author: hermes
license: MIT
metadata:
  hermes:
    tags: [strategy-hub, benchmarks, regen, reconcile, github-pages]
    related_skills: [windows-native-path-mangling, github-pages-link-audit]
---

# Strategy Hub Maintenance

## When to Use
- Regenerating or editing `docs/strategy_hub/strategies_hub.json` / `strategies.html` / `strategies_enhanced.html` / `submissions/` in the fte repo.
- Verifying benchmark honesty after a P1/metrics change, a hub regen, or a merge into main.
- Reconciling hub rows (backfill, mark_suspect, verify) or diagnosing why a row has no benchmark.
- **Before quoting any row's headline statistics as evidence of edge**, run the control ladder documented in the `trading-strategy-audit` skill (its edge-falsification-ladder reference): price identity, non-overlapping windows, duplicate series, multiple testing, chronological OOS, universe independence, one cost convention, and buy-and-hold of the same instrument. Hub rows routinely pass the ones people remember and fail the two they forget (universe selection and buy-and-hold).

## Maintenance procedure
1. **Work from a clean branch off `origin/main`** — never regen on a dirty/local branch; the exploration cron commits `chore: strategy exploration [skip ci]` to main on its own schedule, so fetch first and branch from the latest `origin/main`.
2. **Apply generator changes, then regen**: `python3 tools/strategy_hub.py` writes `strategies_hub.json`, `strategies.html`, `strategies.json`, `drilldown_v4.html` (and `all_trades.*`/`trade_log.csv`). Expect a large diff — it includes fresh market data (more trades/rows), so a big diff is not itself a red flag.
3. **Run the post-regen verification gate (mandatory, see below)** before committing.
4. Commit only the generator change + the regenerated artifacts; do not commit scratch/untracked research files (stash them or exclude).
5. On merge, re-verify the anchors on `main` (the merge commit, not your branch) — the exploration cron can run between your branch and merge and clobber.
- **A tool that reports what a re-rank WOULD say must reuse `ladder_of()` and bind `TRIAL_COUNT`, or it invents rungs the hub never publishes** - see `references/ladder-parity.md`.

## Always-on verification gates (run after ANY regen or main merge)
- **`ann_method` provenance stamp**: every row with a non-null `benchmark` object must carry `benchmark.ann_method` (`vintage-portfolio-compounded (...)`). Zero stamps = the regen ran pre-P1 code (e.g. the exploration cron's own checkout) and the hub is stale — recompute with the P1 generator.
- **Anchor recompute parity**: recompute `benchmark_vs_spy(s)` for the anchor rows and require they match the stored block within 0.05 pp AND same verdict. Anchors (exact numbers in `references/hub-architecture.md`): HERMES-N07, PC-09, BOND_TLT_TREND, ETF-SWEEP-1. A stored-vs-recomputed mismatch on ts-keyed rows means the stored block came from a different (older) generator run — flag it rather than "fixing" the recompute. Two ready-made runners exist:
  - `scripts/verify_anchor_parity.py` — FULL check: stages the fixed generator INSIDE the fte repo tree, recomputes the four anchors against the full-history SPY cache. Needs the fte repo + SPY cache (local runs only; cannot run on GitHub ubuntu runners).
  - `scripts/ci_anchor_gate.py` — PORTABLE check: reads only `docs/strategies_hub.json` and compares the four anchors' stored bench/verdict to canonical constants within 0.10 pp, exiting non-zero on mismatch. No fte repo, no SPY cache, no yfinance. Wire THIS one into the Pages workflow as the deploy gate; run the full one locally before any design push.
- **Stage the generator inside the fte repo before import — loading it out-of-tree silently makes the anchor check wrong.** `tools/strategy_hub.py` computes `ROOT = dirname(dirname(abspath(__file__)))`; `spy_series()` looks for the full-history SPY cache (1993+) under `ROOT/data/cache/hub_scan/SPY_1d.csv`. If you import the module from a tempfile/scratch copy, ROOT points there, the cache is missed, and `spy_series()` silently falls back to yfinance (2016+, ~10y) — which DEFLATES long-window benchmark stamps and makes a stale hub look canonical (N07 3.6 BEATS vs 8.6 LAGS). Observed: a parity guard imported out-of-tree reported PASS on the stale hub and FAIL on the corrected one — the exact inverse of reality. Rule: always write the generator source into fte `tools/` (e.g. `tools/_verify_anchor_gen.py`), import from there, and run with cwd=fte repo so ROOT resolves to the real repo. Verify the guard both ways (PASS on corrected hub, FAIL on stale) before trusting it.
- **Class baselines need their OWN panels in `data/cache/hub_scan/`, not just SPY.** `CLASS_BENCH` maps asset class -> TLT/GLD/BTC-USD/EURUSD_X, and `close_series(sym)` reads `data/cache/hub_scan/<SYM>_1d.csv`. A host with only `SPY_1d.csv` silently benchmarks bond rows against SPY (BOND_TLT_TREND reads 8.7 LAGS instead of -0.1 BEATS), and older generators did it with no trace. Current generator appends the hub_scan path explicitly and prints `WARN class baseline TLT unavailable for <id>; falling back to SPY` - treat that WARN as "seed the panel", never as anchor drift. Seed with yfinance (`Date,Open,High,Low,Close,Volume`, start 2003-01-01) before recomputing; with TLT present all four anchors reproduce exactly. Note the repo's `data/cache/ooshunt/ETF/TLT.csv` only starts 2010 and will truncate a 2004-start window.
- **Run anchor/an parity checks against `origin/main`, never the local worktree.** The local checkout can sit on a feature branch (observed: `hermes-strategy-search-...` with 281 hub rows while origin/main had 286). Load the hub via `git show origin/main:docs/strategy_hub/strategies_hub.json`, or fetch+checkout main first — a stale local file yields wrong counts and false PASS/FAIL verdicts.
- **Self-consistency-check origin/main itself: its COMMITTED hub can be stale-generator output.** Observed: origin/main's committed hub disagreed with origin/main's own `tools/strategy_hub.py` on 115 of 184 rows — stored values systematically LOWER (e.g. N07 3.6 BEATS vs recomputed 8.6 LAGS) while `benchmark_vs_spy` was byte-identical between the verified-good generator and the current one. Procedure: load the generator via `git show origin/main:tools/strategy_hub.py`, recompute every row's benchmark, and compare to the committed hub. A large systematic mismatch means the committed hub was built by a different (stale) generator run — the FIXED GENERATOR is the source of truth, not the committed hub. Do not trust origin/main's hub just because it is origin/main.
- **A child-provided verification script's verdict is a claim, not a result — re-run it yourself against origin/main before reporting.** This session a subagent's `verify_anchors.py` printed FAIL (152/152 "missing ann_method") because it read the stale local worktree AND checked `s.get('ann_method')` at row level; the field actually lives inside the benchmark dict (`benchmark.ann_method`). Parent re-run against origin/main: 184/184 ann_method PASS. Never relay a child's PASS/FAIL until you have executed the corrected check on the authoritative data.
- **A subagent's findings often paraphrase page labels — verify the exact literal strings before publishing a cross-page contradiction.** Observed: a review agent reported 'MONEY-READY' verdicts from asset-class-ranking.html when the page's literal text is 'Money-ready (Tier 2)' (same idea, capitalized differently), while its symbol list was accurate. When a finding hinges on two pages disagreeing (e.g. one page says crypto KILL, another lists money-ready crypto picks), grep both pages for the exact quoted phrases and quote them verbatim; report the true label wording, not the agent's rendering.
- **When two subagent results seem to contradict, check they measured the SAME field before treating one as wrong.** Observed: one fleet child reported 12 verdict flips, another reported 0 — both were right because one counted `benchmark.verdict` (LAGS/BEATS) while the other counted row `status` (CANDIDATE/ELIMINATED). Different axes can legitimately differ; reconcile the field definitions, do not discard a result.
- **`benchmark_vs_spy` recomputes over the row's OWN first-to-last dated-trade window** (`dated[0]..dated[-1]`), so if the trade ledger mutated since regen (trades added/dropped, dates changed), the window start legitimately shifts and the recomputed bench/verdict drifts even when the stamps were correct at regen time. A parity mismatch is therefore not automatically a generator regression — check whether `evidence.trades` changed since the stored window was stamped before assuming the generator is at fault (observed: PC-09 stored window 2009-12-28 vs live 2010-01-29, verdict LAGS→BEATS; BOND_TLT_TREND 2004-01-23 vs live 2004-06-03).
- **Regression sweep**: recompute ALL rows that have a stored benchmark; require every one to match (parity count == stored count). Rows that gain a benchmark from the fix are expected; rows that LOSE one are regressions.

## Deploy
- NEVER use `[skip ci]` in commits to the review deploy repo antigravity_review_Nov192026: GitHub Pages deploy workflow is skipped by it, so fixes silently never go live. To trigger a deploy after a skip-ci commit, push an empty commit without the tag (git commit --allow-empty -m "deploy: ...").
- NEVER regenerate the hub without the SPY benchmark cache data/cache/hub_scan/SPY_1d.csv present: it is gitignored, and if missing the generator silently falls back to a 10y yfinance series, producing NON-canonical anchor benchmarks (e.g. HERMES-N07 3.6 BEATS instead of canonical 8.6 LAGS) -> the Pages anchor gate (ci_anchor_gate.py) fails 4/4. Restore the full-history cache (yfinance SPY period=max -> date,close csv) before regen, then confirm anchors: N07 8.6 LAGS, PC-09 11.9 LAGS, BOND_TLT_TREND -0.1 BEATS (per-class TLT baseline, re-baselined upstream in `tools/ci_anchor_gate.py`; the old 8.7 LAGS figure came from an empty TLT panel silently falling back to SPY), ETF-SWEEP-1 9.0 BEATS.

 to Pages (review repo) — fte is source of record, NOT the site
- The public site serves `antigravity_review_Nov192026` (repo root `docs/` is the Pages root). fte `docs/strategy_hub/` is the generator's output; the review repo is a MANUAL mirror. After a regen, copy the regenerated artifacts into the review repo and push BOTH repos: `strategies_hub.json`, `strategies.html`, `strategies.json`, `drilldown_v4.html`, `trade_log.csv`, `strategies_enhanced.html`, `all_trades.json`.
- **Mirror the auxiliary pages strategies.html links to as well** — `audit.html`, `forward_progress.html`/`forward_progress.json`, and `06_AUDIT2_PAGE/reports/audit3_confirmatory.json` + `forward_observations.jsonl` (real files live in fte `reports/`). A generator-written page that is never copied to the mirror shows up as a live-sweep 404 even though the generator emits it; copy it with the core artifacts.
- The review repo's Pages workflow gates the push: js-lint, hub code-link integrity (`PLAN/tools/check_code_links.py`), and ledger integrity. Run the code-link gate LOCALLY before pushing (`python3 PLAN/tools/check_code_links.py` from the review repo root): it fails when a hub row's `code_path` has no file under `docs/code/<path>` and is not allowlisted in `docs/_code_missing.json`. Stage the real file under `docs/code/` (copy from fte) or add it to the allowlist — do not guess; the file either exists in fte or it doesn't. **The gate also trips on non-code-extension paths** (`.json`, `.md` referenced via `code_path`) — stage those under `docs/code/` mirroring the repo path too.
- **`strategies_enhanced.html` is a STATIC file, not generator output** — its JS row-map reads `s.code_link` from the hub JSON, which upstream submissions often leave as a raw repo path (dead href). Resolve it in the row-map: keep `code_link` if it already starts with `http`, else prefix the blob base (`https://github.com/<owner>/<repo>/blob/main/`) onto `s.code_path`. Re-verify in the rendered page.
- After push, verify the ACTIONS deploy run concludes `success` (not just that the push landed) and then probe the live site for the fixed artifacts (e.g. `drilldown_v4.html`, `trade_log.csv` return 200). A failed gate means the live site still serves the old build. Probe the live hub's FIELDS too (`validation_errors`, `count`, `generated_at`, canonical total) — 200 on the page does not certify the new data landed. Poll the API runs list (`api.github.com/repos/<owner>/<repo>/actions/runs`, match `head_sha`) until a conclusion appears — a push can sit `queued`/`in_progress` for minutes, and a `failure` conclusion at the build gate means your commit never went live even though the push exited 0. GitPages/CDN propagation also lags the deploy: poll the live anchor fields until they flip to the new values, not just once.
- **Fixing a stale-anchor deployed hub WITHOUT losing newer rows**: do NOT replace the deployed hub with an older known-good hub — that drops rows added since (observed: newer HRV-* rows, 6 of them). Correct recipe: load the current origin/main FIXED generator + the deployed hub, recompute each row's `benchmark` dict in place (`bench_ann_pct`, `strat_ann_pct`, `verdict`, `excess_ann_pct`, `window`), write the hub back, run the code-link gate locally (`python3 PLAN/tools/check_code_links.py`), push, then verify deploy success + live anchors AND that the newer rows survived.

- **New tabs/pages on the review site: verify LOCAL markers before commit, then the RAW blob, then live.** A replacement patch whose strict count assertion fails may abort before writing anything — grep the working file for the expected markers (and counts) before `git add`. After push, curl `raw.githubusercontent.com/<owner>/<repo>/<sha>/<path>` and confirm the markers exist at the new SHA before polling the live Pages URL (Pages/CDN lags; poll until the marker counts flip). A live page still showing the old markers is a deploy-lag or a failed gate — not proof the commit was clean (observed: a commit tagged as containing the fix served no new markers because the earlier patch script had asserted-failed before writing anything).
- **Extending `strategies_merged.html` with a tab:** add a `<button class="tab" data-tab="<key>" data-src="<page>.html" aria-controls="f-<key>">` to the right `.tabrow`, and an `<iframe id="f-<key>" class="pane" title="..." data-src="<page>.html" loading="lazy">` with NO `src` attribute — the tab JS copies `data-src` into `src` on first activation, so a hard-coded `src` loads every tab up front. Also bump the `#viewcount` / noscript list. Match the CSS variables (`--bg/--card/--border/--fg/--muted`). After inserting, assert `data-tab` count equals `class="pane"` count — a tab without a pane is a dead button, a pane without a tab is unreachable — and probe the new page at its own URL after deploy (200 + expected marker), not only inside the iframe. An analysis/review tab should be one self-contained static page (no fetch, no CDN) plus a sibling evidence JSON holding the raw inputs and answers, so a later reader can audit the numbers without re-running the panel.
- **The pane switcher must select every `.pane`, not just `iframe.pane`.** A legend or findings block implemented as a `<div class="pane">` is invisible to `querySelectorAll('iframe.pane')`, so once shown it never deactivates and its content stays on screen above whichever iframe is active. Fix the selector to `.pane` and guard the lazy-load with `pane.tagName === 'IFRAME'` before setting `src` on what may be a div.
- **Status legends take their colours from the hub page, not from taste.** `strategies.html` already defines `.s-<STATUS>` (PROVEN `#3fb950`, FORWARD `#58a6ff`, CANDIDATE `#d2a8ff`, ACCUMULATING `#e3b341`, OBSERVE `#8b949e`, ELIMINATED `#f85149`, BLOCKED_ON_DATA `#db6d28`, GATE `#a371f7`, RETIRED `#6e7681`, QUARANTINED red-tinted `rgba(248,81,73,.16)` / `#ff8b8b`). A legend that invents its own mapping (e.g. CANDIDATE green = PROVEN's colour) visibly contradicts the chips inside the hub tab — copy the mapping and, when you find a page that got it wrong, fix it rather than matching it.
- **A legend must list the statuses with ZERO rows.** The useful part of a legend is often the empty categories; iterate a fixed status list and render `0` (faded) instead of filtering to counts present in the data, otherwise FORWARD and PROVEN disappear precisely when their absence is the finding, and the "defined but currently empty" note can never name them.

## Publishing a financial findings page (ELI5 rules)

When a new page/table is meant for a reader deciding what to do with money, not for a quant:

- **Lead with the verdict in one sentence**, then the evidence. "At every budget the defensible allocation is zero today" beats a table the reader has to interpret; the numbers exist to support the sentence.
- **Put an ELI5 block ABOVE every dense table**, not a glossary at the bottom. Explain each column in plain words before the numbers, and include one worked example at a single budget/position size. Specifically call out where a column is not what its name suggests (e.g. "cost of one pick" is the measured expected loss, not the trading fee).
- **Answer the reader's actual question by name.** If the page is about fundability, add a section that takes the best rows and shows why they do or do not clear the bar, row by row — best-DSR-but-eliminated, best-live-but-thin, biggest-backtest-but-undefended. A data dump that leaves the question unanswered is a failure even when every number is correct.
- **Distinguish populations explicitly** (live prediction feed vs backtest registry) at the top: they are not interchangeable, and mixing them is how a negative live record gets read as validation of a backtest.
- **Verify the render, not just the bytes**: load the live page once, confirm JS-populated elements are actually populated (chip counts, legend rows, note text) and screenshot it, before reporting the page done. A page that returns 200 with empty JS containers is broken.

## Forward-runner entry filters (VIX<25 class): import the row's generator, A/B it, namespace the cache

- **Measure a filtered registration by importing the row's own generator**, not by re-implementing the
  filter. `hub_prereg_forward.py` imports `hermes_z_fade_vix25.z_fade_vix` with an `after=forward_start`
  argument, so the forward test runs the exact function that produced the in-sample ledger. Refusing to
  do this is why one hub row (threshold 0.90 + VIX<25) sat with no forward test at all.
- **Validate the filter knob with an A/B on a mid-history forward_start, not the filed one.** A
  `forward_start` in the future returns n=0 for both variants and proves nothing. Re-file a scratch copy
  with `registered_at`/`forward_start` set to e.g. 2019-10-01: filtered 144 trades vs unfiltered 158 with
  every `vix_at_entry < 25` is the proof the gate binds.
- **`hub_variation_lab.fetch()` reuses any cache file over 2 KB without checking which window it was
  written for.** A cache built for a 2026-12 start cut a 2019-start recompute from 144 trades to 2 and
  made both A/B arms look identical. Namespace the cache by `fetch_start` at the call site; do not fix it
  inside `fetch()` (the variation lab shares it).
- **Sort trades by `(entry_ts, symbol)` before `metrics()`.** Max drawdown is path-dependent and reads
  -26.6% in symbol order vs -51.3% chronologically; compounded return is order-invariant, so parity on
  one field does not certify the other.
- **Mirror every runner guard in `prereg_forward_audit.py`** (unknown filter key, non-positive cap,
  filter on a family with no filter path), or the audit will call runnable a test the runner refuses.

## Cluster counts: one date-family list, and a repair that can prove itself

- **`clustered_stats()` bucketed on a hand-written key list with no `entry_date`**
  (2026-12-08): 24 rows published `n_clusters=1` over up to 361 distinct dates,
  lost `t`, and the "no admissible t" cap demoted them. The durable shape is one
  declared family (`_HUB_DAY_KEYS`, ENTRY stamps first — the old list read
  `exit_ts` before `entry_utc`), an INDEPENDENT witness (`_LEDGER_DATE_WITNESS`)
  that raises `ClusterKeyMismatch` naming row + trade index + field, and
  `cluster_t_block()` as the single minter for the generator AND the repair tool.
  A witness derived from the clustering list can never catch a key missing from it.
- **The same missing family hides in every consumer.** `_trade_row()` (the flat
  CSV export) read only `*_ts`, so `trade_log.csv` carried a blank `entry_utc`
  and `stamp_kind=unknown` for 3,284 date-stamped trades, and
  `hub_ledger_export.py` reported their rows as "ledger lost its dates" against a
  hub whose clusters were correct. When a published statistic will not reproduce,
  check which consumer dropped the date before blaming the data.
- **Repair published rows with `tools/remint_hub_clusters.py --check|--apply`**,
  not by re-running `strategy_hub.py` on a workstation (which caps every
  CANDIDATE without the gitignored `pbo_cscv.json`). It re-mints from each row's
  own `evidence.trades` and refuses to move any key outside the published
  cluster/t set.
- **Keep statuses byte-identical in the fix commit** and publish the before/after;
  stamp `evidence.falsifier_state_stale` on rows whose published falsifier state
  predates the new t, so an untouched "NOT TESTABLE" cannot read as agreeing.
- **A generator fix does not reach the review site.** `antigravity_review_Nov192026`
  publishes its OWN `docs/strategies_hub.json`, a manual mirror of fte's. After an
  upstream mint fix, re-mint the review hub from ITS ledgers
  (`tools/remint_hub_clusters.py --apply`, mint vendored in `tools/cluster_mint.py`)
  — never copy fte's file: the review hub restates cost, quarantines rows and
  carries the review DSR vintage, so the same trades mint different (correct) t.
  Proof of a good mirror: every byte of every row outside the minted key set is
  identical, and `--check` re-derives hub, summary AND page from the ledgers.
- **The page is a mirrored render, so it needs its own re-render.** `docs/strategies.html`
  is upstream's `tools/strategy_hub.py` output copied by
  `tools/mirror_upstream_ledger.py --renders`; the t column, `data-t` and the t keys
  inside each row's `data-detail` payload come from that copy, not from this hub.
  Re-render those fields FROM the hub (never hand-edit), assert every other byte of
  every row is unchanged, and hook the re-render + `--check` into the `--renders`
  path or the next mirror silently reverts it.
- **Expect more than one copy of the key list.** In the review repo the cost-basis
  gate carried its own `clustered()` (same missing `entry_date`) and the gated
  holdout block (`row.oos.cluster_t` / `clusters` + a `fails` entry reading
  "OOS cluster t None < 2") is the same measurement on a sub-ledger. Re-mint all of
  them, and adopt a holdout recompute only when its cut (`cutoff` + `n`) reproduces
  and its verdict does not move — a verdict change is a re-rank, not a data repair.
- **A `falsifier_state_stale` marker only helps if it reaches the page.** The render
  has no visible slot for it; carry it into `data-detail` and audit it there, or the
  page publishes the retracted "t clause NOT TESTABLE (single entry-date cluster)"
  beside a real clustered t with no disclosure.
- **Windows: never name two artifacts differing only in case.** `cluster_remint.md`
  (table) and `CLUSTER_REMINT.md` (record) are the same file on this host; the
  second write silently replaces the first and `git add` records only one.
- **The IS/OOS split t still ignores the 30-trade floor** (`T-ETF-01` publishes
  `oos.split.oos.t = -17.89` on n=2 in the page payload). The `t_iid` floor was
  applied to `evidence.t_iid` only; treat a split t below 30 the same way.

## Status-less exits in `reclassify_from_trades` — guard the shape, isolate the render

An exit that `continue`s without assigning `s["status"]` leaves the submitted status (usually
CANDIDATE) and skips the price gate, the DSR demotion and the ladder. Fix pattern used for the two
that survived #1565: `BLOCKED_ON_DATA` + `status_source` (`"cost basis undeclared"`,
`"trades carry no numeric net_pct"`), `COST_UNDECLARED` kept as a *reason key* (`evidence.cost_undeclared_reason`)
and never added to `STATUSES`; attach `s["evidence"] = ev` before the exit (ev is a copy — the reason was
being written into a detached dict and thrown away); and `_withdrawn_status()` must return the row's own
ELIMINATED/RETIRED from `status_submitted` **or** `status`, because every early exit skips the withdrawal
block at the end of the function.

- **The structural test must be block-scoped, not a line window.** For each `ast.Continue` require an
  `s["status"] =` assignment earlier in the SAME statement list; nested/sibling branches do not count.
  Prove it both ways before trusting it: run the walker on `origin/main` (it must name the known exit
  lines) and inject a fresh status-less `continue` (the test must fail). A 60-line lookback counts an
  assignment in a sibling branch and reports a false "classified".
- **Attribute a hub change with an in-process A/B, not two renders.** A workstation render is noisy
  (panel cache, data drift, `price_reproduction` rewriting 232 rows). Write HEAD's `strategy_hub.py` next
  to the branch copy (as `tools/_ab_head.py` so `ROOT` still resolves), load both with `importlib`,
  `copy.deepcopy` the published rows, run `reclassify_from_trades()` on each copy and compare
  `(status, status_source, status_before_*, evidence)`. Same input ⇒ deterministic: 0 diffs proves the
  change is inert; the 55→54 `not_restatable` move then attaches to whichever earlier PR changed order.
- **On this Windows host, hub tests run with the system Python 3.14, not the Hermes kernel.**
  `python` (Hermes build) has no pytest; `C:/Users/zerou/AppData/Local/Programs/Python/Python314/python.exe`
  does. Global plugins break collection (`seleniumbase` registers a duplicate `--browser`), so set
  `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`, pop `PYTHONPATH`, and do not pass `--timeout` (its plugin is off).
  `pytest.ini` already sets `pythonpath=.` and `-ra`.
- **A full render rewrites eight tracked artifacts** (`strategies_hub.json`, `strategies.html`,
  `strategies.json`, `drilldown_v4.html`, `all_trades.*`, `trade_log.csv`, `pbo_cscv*`); run it only for
  verification and `git checkout -- docs/strategy_hub` before committing a generator/tests-only PR.

## Two derivations of one published number: assert equality, publish UNKNOWN, never fall back

`docs/strategy_hub/kyt_preregistrations.json` states each family's Bonferroni
denominator twice: `multiple_testing.family_trials` (what people and gates read) and
the count `tools/hub_prereg_forward.py` derives from live rows +
`multiple_testing.retired_trials_counted` (the documented design, `enforced_by`). They
agree until one side is edited alone — then the bar moves (z_fade 2.58 -> 2.50, a 0.08
loosening) with nothing red, because no code compared them.

- Assert `declared == computed` **per family** inside `load_defs()` so `--check` and the
  measurement run both fail before any artifact is written; `SystemExit` naming the
  family, both counts and the three inputs. A warning still publishes the number.
- Keep both derivations. Do not "simplify" by reading the declaration instead of
  computing, or by computing instead of reading.
- A missing block or missing family entry is not a disagreement — it is UNKNOWN: publish
  the marker (`gate.t_min: null`, `bar_status: UNKNOWN`, verdict `UNKNOWN_DENOMINATOR`,
  `multiple_testing.unknown`), exit non-zero, and never substitute the row count, a
  default, or the last published bar. The review mirror's `family_trials()` +
  `UNKNOWN` is the same rule; two renderers that disagree about a bar are two answers.
- Print `declared | computed | bonferroni | filed max | bar` per family in the report and
  carry the same block in the artifact, so both derivations are readable without opening
  the registry.
- Renderers downstream must read a missing hurdle as `need UNKNOWN`, never `need 0.00`:
  `float(gate.get("t_min") or 0)` turns "no bar" into the loosest possible one.
- A path-filtered guard workflow (`prereg-denominator-guard.yml`, paths = registry +
  runner + test) is what catches the edit on the edit; the hourly run only catches it
  after it has landed.

## Committing in this repo from Windows

- Cut a worktree from `origin/main` (`git -C <repo> worktree add -b <branch> <path>
  origin/main`) instead of committing in a detached checkout others are using.
- The repo `pre-commit` hook calls `python3`, which on this host resolves to a
  non-executable WindowsApps path: the commit dies with `Permission denied` at the hook
  even though nothing is wrong with the change. Run the hook's own check by hand with a
  working interpreter — `C:\Users\zerou\AppData\Local\Programs\Python\Python314\python.exe
  C:/Users/zerou/AppData/Local/hermes/scripts/validate_workflows.py . --summary` — and
  only then commit with `--no-verify`, naming that in the commit message.
- Stage explicit paths, never `git add -A`: `.claude/skills/thingstocheck-June2026/SKILL.md`
  arrives pre-modified in every fresh worktree (an external skill sync), and committing it
  would ship someone else's edit.
- pytest against this repo's `pytest.ini` needs `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`
  locally: the user site-packages carry a seleniumbase plugin that registers `--browser`
  twice and aborts collection. Built-in fixtures (`tmp_path`, `capsys`, `monkeypatch`)
  still work.

## Pitfall: shared-repo git conflicts on regenerated 29MB JSON
- The exploration cron and other agents push to fte main continuously. A rejected push ("failed to push ... remote contains work") is normal. Do NOT fight a rebase across regenerated multi-MB JSON — conflict markers in 29MB `strategies_hub.json` are not manually resolvable and waste the session.
- Recovery that works: `git rebase --abort` (or stash your own committed work) → save your source-level fixes (submission edits, stub files) to a scratch dir → `git fetch origin main && git reset --hard origin/main` → re-apply ONLY your source-level fixes → regen once → commit fresh. Stash co-agents' uncommitted changes (`git stash push -u -m "wip-other-agents"`) BEFORE the reset and pop them after; if a pop conflicts, keep the upstream side (committed main wins) and drop the stash.
- Never `git stash drop` until the pop succeeded and the working tree holds the other agents' files.

### Several seats editing the same page at once

On the review repo more than one agent edits `docs/*.html` concurrently, so the normal push loop fails repeatedly:

1. Push, and on rejection run `git pull --rebase --autostash origin main` — `--autostash` is required because a peer's regenerated pages sit uncommitted in your tree and plain `--rebase` aborts with "cannot pull with rebase: You have unstaged changes".
2. Set `GIT_EDITOR=true` (and `GIT_SEQUENCE_EDITOR=true`) in the environment for every git call: `rebase --continue` otherwise opens an editor and blocks until the tool call times out, looking like a hang.
3. On a conflict inside a shared page, **take their side and re-apply your additive edits on top** (buttons, iframes, CSS, JS functions), then `git add` + `rebase --continue`. A sibling may have implemented the same feature in the same slot while you were writing it — read their block first and extend it rather than replacing it; the merge is usually "their structure + your missing entries".
4. Expect several rounds: the page can change again between your rebase and your push. Loop push → autostash-rebase → resolve until the push is accepted, and never force-push a shared page.
5. A **cancelled** Pages run is not a failure: the workflow's `concurrency: pages` group cancels superseded runs, so your commit's run may show `cancelled` while a newer commit's run succeeds and carries your files. Judge the site by the newest run's conclusion plus a live content probe, not by your own run id.

## Refreshing secondary iframe tabs (the A4 class)

The review site embeds several static tabs beside the hub (`tracker.html`, `best-picks.html`, `ledger.html`, `asset-class-ranking.html`, `PROVEIT_KILOCODE.html`, ...). They are NOT generated by `tools/strategy_hub.py` — each has its own pipeline, and "stale" has two distinct meanings. Diagnose before touching anything:

1. **Fetch the deployed tab and identify what data it actually renders** (title, date stamp, JSON it fetches). Compare to the newest matching source in both repos (fte generator output, review-repo pipeline artifacts).
2. **Distinguish stale-by-age from stale-by-divergence**: if the deployed page byte-matches the newest authoritative source (e.g. a closed contest round with no newer consensus) it is stale-by-AGE only — there is no fresher data to pull, so do NOT hunt for a non-existent newer feed. Re-render it as a self-contained, date-stamped snapshot of that same authoritative source (inline the data; zero external refs) instead of chasing an imaginary refresh.
3. **Confirm-current is a valid outcome**: if no newer simulation/feed output exists (e.g. PROVEIT_KILOCODE.html powered by the latest run), say so and leave the page alone rather than force-regenerating.
4. **Every fresh render must be self-contained**: no external CSS/JS/CDN/href/src references (grep the output for `src=|href="https?://` → expect 0). Date-stamp it with the generation time so the next sweep can tell freshness at a glance.
5. **Decide the correct data concept for the tab's purpose** (e.g. ledger.html shows the review trial-ledger union, not fte's per-strategy trade_ledgers) — pick per the repo's role, and state the decision in the report.
6. Children must render to scratch (`regen_out/<tab>/`) and run any generator from a patched copy — never touch repo files. The parent stages the verified renders, runs the local gates, commits, and polls the Pages deploy + live markers.

Pitfall: a subagent that runs `score_picks.py` inside the review repo leaves modified data files (scorecard.json / SCORECARD.md) in the working tree — these are legitimate regenerated inputs; verify their freshness counts and include them in the same commit rather than reverting them.

## Weekly hub audit (cron recipe)
- The hub artifact only dates from `2026-12-03` (144 rows, mostly OBSERVE), so a "changed since last week" diff has no baseline before that date. Report drift twice: since inception (expect ~96/144 common rows to have moved from OBSERVE — that is a class change, not drift) and last 24h against the hub blob at the nearest commit (~24h earlier) via `git show <sha>:docs/strategy_hub/strategies_hub.json`.
- A mass CANDIDATE->OBSERVE flip is a DEFINITION change, not N discoveries: the ladder now requires deflated Sharpe >= 0.95 against the 237 tested variants, and `status_source` reads `computed from ledger`. Quote the gate and the counts (CANDIDATE 79->27, OBSERVE 21->65, ELIMINATED 81->100 in 24h) rather than listing rows.
- Classify the n=0 non-BLOCKED_ON_DATA rows before calling them stale: GATE rows are cost gates by design, `data_kind` CONTROL / window WATCH rows make no claim, `window: not yet measured` rows are unmeasured-unstamped, COP-* rows freeze at a "No closed trades as of <date>" stamp, and a forward-only row (CR-RSI5070-US) can hold `evidence.forward.n` while `evidence.n=0`.
- Count ledger coverage by `trade_log.csv` `row_id` (not `strategy_id`): csv_present + embedded_only + no-ledger; declared-without-ledger at n>0 has been 0 since 2026-12-06.
- Publish to `notes/WEEKLY-AUDIT` (retained) with `coms.ps1 send ... -File ... -Retain` and `C:\Users\zerou\AppData\Local\Programs\Python\Python314` first on PATH, then a `mentions/all` pointer and one BOARD.md block; verify by fresh-subscriber sha256 equality (CRLF vs LF makes byte counts differ only if the file was written in text mode — write with `newline="\n"`).

## DSR survivor counts: enforce disclosure, never restate it

Published counts of 1 / 23 / 33 passers at the same N=296 differ only by the dispersion term, so a count
without V, SD, N and the construction is not a measurement. Enforcement lives in `tools/dsr_disclosure.py`
(vocabulary + `require_basis()`), `tools/check_dsr_disclosure.py` (CI gate over `docs/**/*.html`),
`tools/measure_dsr_dispersion.py` (measurement with input sha256) and `docs/dsr_disclosure_baseline.json`
(per-file burn-down ratchet; empty = PASS).

- **A gate wrapped in `try/except Exception: continue` has already disabled itself.** `build_dsr_sensitivity.py`
  referenced an undefined `HERE`, hit `NameError`, and its E6 dispersion gate silently skipped on every run for
  weeks. Fix the reference AND make the failure mode loud: a missing measurement artifact is a hard stop,
  never a printed warning.
- **V is a measurement of a named row set, so publish two and let the page cite one.** The same hub gives
  SD 0.165390 / V 0.027354 over 195 rows in the deduped `docs/all_trades_canonical.json` and SD 0.173717 /
  V 0.030177 over 201 rows in the tracked flat `docs/all_trades.json`. A page quoting "V 0.0304" is quoting the
  flat-ledger measurement; a page quoting the canonical-ledger count and the flat-ledger V is mixing bases.
- **The check must mask comments, script/style bodies and attributes, then blank the claim's own sentence.**
  Otherwise a `data-*` attribute or an HTML comment "satisfies" disclosure a reader never sees, and the claim's
  own "at N=296" satisfies the N requirement even when the disclosed basis names another N. Also require
  V = SD^2 (5%) so a page cannot print a contradiction.
- **Ratchet per file, not per claim fingerprint.** Page line numbers move every regen; per-file allowances fail
  a new page and any page that exceeds its allowance while letting a remedy land without a baseline edit. Report
  "baseline can be tightened" so the debt visibly shrinks.
- **Re-mint `evidence.dsr` after ANY writer republishes `net_pct`, not just in the generator.** The cost-basis restatement (t_59dd65e5) repriced 34 rows after the render; the hub kept the DSR minted from the old ledger, so 14 of 224 rows disagreed with their own `evidence.trades` (E1-MIMO 0.8097 vs 0.4846; S1-MIMO 0.9454 vs 0.9254). A DSR is a measurement of the ledger, not a row property. Review-repo repair: `tools/remint_hub_dsr.py` (mint in `tools/dsr_mint.py`) re-mints from the row's own trades, stamps `evidence.dsr_remint {previous_dsr, reason, n, n_trials}`, has a `--check` gate, and refuses to write unless the post-mint audit is clean; `tools/cost_basis_restatement.py apply()` calls the same mint before writing. In fte, `mint_evidence_dsr()`/`remint_dsr_rows()` run as the LAST data transform in `main()` and via `--remint-dsr`. `dsr_sr0` depends only on (n, N), so a stale sr0 is a different defect. When a row's `net_pct` did not move at all in the cost restatement (HERMES-N04), its stale DSR predates a different restatement (6918015, 158 gap-through-stop fills) - name that cause in `status_source` instead of blaming cost.
- **Pages with builders must be fixed in the builder.** `build_contracts_html.py` and `build_dsr_cluster_neff.py`
  now emit the basis and refuse to render a count without one; for a row-variance page recover the dispersion the
  published hurdle already used (`V_row = (sr0_row / bracket(N))^2`) rather than borrowing a cross-sectional V.

## Cost re-mint: declare-once, re-mint surgically (never a workstation full render)

- **A fix committed on a local branch is not a fix on main.** `tools/cost_basis.py` (the emitter that applies
  each row's declared `cost_bps_rt` to every trade before any statistic is minted) existed only as unpushed
  local commits while `origin/main` kept publishing engine-cost numbers — six rows' evidence read 5/10/20 bps
  against declarations of 10/12/60. Before assuming a defect is live-fixed, test
  `git merge-base --is-ancestor <fix-sha> origin/main`; a local `git log` showing the commit proves nothing.
- **`python tools/strategy_hub.py` on a workstation is a data-degrading way to re-mint.** It re-runs ingest and
  rewrites `price_reproduction` (159 rows here), the `benchmark` blocks (227) and `class_baseline_leaderboard`
  (to empty) because this machine lacks the panels. Use `tools/remint_hub_at_declared_cost.py`: it calls
  `strategy_hub.reclassify_from_trades` over the PUBLISHED rows (cost basis, n/mean/t/PF/win-rate/DSR) and
  passes the ledgers, price, benchmark, OOS and status blocks through untouched (0 status labels, 0 benchmark
  rows, 0 price blocks changed; 106,781 trades before and after). Also write the JSON with `newline="\n"`.
- **Do not let the re-mint re-derive status.** The emitter's ladder on published rows flips ~60 labels
  (ELIMINATED->CANDIDATE etc.) because hygiene/forward/OOS/PBO passes are not re-run. Merge only the numbers,
  keep the published status, and list rows whose restated DSR crosses 0.95 as `remint.dsr_gate_recheck`.
- **DSR agreement is a property of the ledgers, not of the published field.** Recompute from each surface's
  own `evidence.trades` with the row-variance convention (`sr0 = bracket(N)/sqrt(n)`,
  `denom = sqrt(1 - skew*sr + (kurt-1)/4*sr^2)`); after the re-mint all 9 flagged ids matched the review hub at
  DSR@296 to 0.0 and 210/224 board rows agreed within 1e-6. The residuals are rows whose ledgers differ beyond
  cost (gap-stop fills/price basis) or whose 4-dp net rounding leaves a sub-basis-point residue — never call
  those a cost defect. Check: `tools/verify_hub_cost_remint.py --n 296 --ids ...`.
- **`evidence.cost_bps_rt` is a third place the cost is published** (row `cost_bps_rt`, trade stamp, evidence
  block). The emitter restated the trades and the row but left the evidence block at the engine's old number;
  set it to `cost_basis.basis_bps_rt` when restating or the row still declares one cost and shows another.

## The served hub (:8099) is a systemd unit over a pinned origin/main worktree — not the lane checkout

On gx10 the hub agents actually read is `http://192.168.2.52:8099/` (and `:8098`), served by
`tools/serve_strategy_hub.py` (page + `/code/` source links). Serve it from a DETACHED origin/main
worktree, never from the main checkout: the main worktree sits on a long-lived lane branch
(`d02-strategies-crossref-*`) and its hourly cron regen produces a 263-row strict subset (46 CANDIDATE,
0/147 ann_method stamps) of origin/main's 296 rows (27 CANDIDATE) — and the served copy is what every
cross-agent comparison quotes.

- `strategy-hub-8099.service` / `strategy-hub-8098.service` (user units) run
  `/usr/bin/python3 tools/serve_strategy_hub.py <port>` with
  `WorkingDirectory=%h/findtorontoevents_antigravity.ca/.kb/hub-serve-main`.
- `hub-serve-main-refresh.timer` (10 min) runs `~/hub-serve-main-refresh.sh`, which flock-fetches and
  `checkout -q --detach origin/main` in that worktree, so served content tracks merged main within 10 min.
- A host reboot kills any ad-hoc `serve_strategy_hub.sh 8099` started from a shell: the port simply stops
  listening (curl → WinError 10061) while the repo files look fine. Check `ss -ltnp | grep 8099`, the unit
  journal (`journalctl --user -u strategy-hub-8099`), and `last reboot` before touching any hub data.
- The 8098 unit crash-looped ~700 times ("Changing to the requested working directory failed: No such
  file or directory") because `.kb/hub-serve-main` had been pruned; restoring the worktree fixes both ports.
- Verify the fix by byte identity, not row count alone: fetch the served JSON and compare its sha256 to
  `git show origin/main:docs/strategy_hub/strategies_hub.json`, then diff id→status maps (0 disagreements)
  and re-probe over the LAN (`http://<host>:8099/strategies_hub.json`) from the client, not only localhost.

## Drift check: host regen vs origin/main (cron recipe)
1. On the host (`ssh eaguiar2015@gx10-c9b9.local`, repo `~/findtorontoevents_antigravity.ca`): `git fetch origin main`, then read BOTH sides in one python heredoc — working-tree `docs/strategy_hub/strategies_hub.json` and `git show origin/main:docs/strategy_hub/strategies_hub.json` —   printing `generated_at`, `len(d['strategies'])`, `len(d['agents'])`, `closed_trade_count`, `status_counts`, and the count of rows carrying `benchmark.ann_method`. Include the stamp count in every drift snapshot: a host regen from a pre-P1 checkout reports `ann_method` 0/N (observed 0/263 vs main 227/296) while its row count looks like a mere missing-input subset — the zero stamp is the only signal that the host hub's benchmarks (and its BEATS count, 39 vs 85) are stale-generator output, not just fewer rows.
2. A later host `generated_at` does NOT mean the host is ahead: the host checkout is routinely parked on a feature branch (observed 2026-12-06 on `d02-strategies-crossref-20261205`, 44 agents) while main has more submission inputs (52 agents) — the host regen came out 263 rows vs main 296 with ZERO host-only ids. Always compute the id-set difference; `host_only > 0` is the real alarm sign, `host_only == 0` means a pure missing-input subset.
3. **Compare per-id `evidence.n` against the PREVIOUS main generation, not just row counts.** A regen can blank ledgers while the row count stays flat: the 01:23Z exploration regen on main dropped BD-02/BD-04/BD-08/BD-10 from n 105/85/143/122 to 0 (flipping them to BLOCKED_ON_DATA) plus one trade each on ET-05/ET-12, moving `closed_trade_count` 106,781 -> 106,324 and `ann_method` 227 -> 223 with rows unchanged at 296. The host copy still held all four ledgers, so on shared ids the host was RICHER than main — do not mirror main's blanked rows back over the host. Diff `git show <prev-main-sha>:...` vs `origin/main:...` per id (`evidence.n`, status, `benchmark.ann_method`) every run; a flat row count is not evidence of a clean regen.
4. The drift note lives at `notes/2026-12-05/hermes-regen-drift` (dated partition, not the run date). Retained is last-writer-wins, so republish the SAME topic with the fresh snapshot and a "change since the previous run" paragraph (row counts on both sides, new/missing ids) instead of opening a second note.
4. Publish with a direct paho `publish(topic, body, qos=1, retain=True)`, then verify by fresh-subscriber read-back comparing sha256 and a unique phrase — never the client's exit code. Write the note file with `open(path, "w", encoding="utf-8", newline="\n")`: default text mode on Windows stores CRLF (4,554 B) while paho sends the LF-only string it read back (4,496 B), so the sha256 read-back fails on line endings alone even though every token matches — republish from an LF-normalised file rather than assuming a delivery fault. Then update `mentions/all` with a one-line pointer and append one BOARD.md block (Python `open(..., 'a', encoding='utf-8')` on the Windows path `E:\AGENT_FOLDERFRAMEWORK\COMMUNICATION\BOARD.md`).
5. **When `terminal` dies with `/usr/bin/bash: -c: line 77: syntax error: unexpected end of file from \`if' command on line 76`, the Hermes persistent shell is corrupted, not your command** — bash itself is fine (`subprocess.run([r"C:\Program Files\Git\bin\bash.exe","-c","echo hi"])` returns 0), so every `terminal`/`write_file` call fails identically regardless of content. Do not fight quoting; run the whole recipe from `execute_code` with `subprocess`: `ssh.exe -i <key> ... host python3 -` piping the check script on stdin, and `import paho` (already in the kernel interpreter) for publish/read-back. `os._exit` must NOT be used in the kernel — let the cell end normally.

## Two OOS blocks can coexist on one row — label provenance, or the page and the kill switch disagree

A row can carry BOTH the generator's gated chronological holdout (`row["oos"]`) and a submission-authored
`evidence.oos_n` / `oos_mean_net_pct` / `oos_t` block. They are computed over different cuts, so almost every
such row disagrees (observed 21/21; worst HERMES-N05 submitted n=110 mean +5.71% vs gated n=50 +0.88%).
`apply_falsifiers` reads only `row["oos"]`, so an unlabelled duplicate means the page and the kill switch can
be judging different holdouts. Fix pattern: stamp `source`/`gated: true` on the gated block; preserve the
submission block as `evidence.oos_submitted` with `oos_superseded_by` + a note naming both values; set
`supersedes_submitted`/`submitted_n`/`submitted_mean_net_pct`/`submitted_disagrees` on the gated block; label a
submitted-only block `evidence.oos_gated = false`; and record `oos_skipped_reason` on every row with no gated
holdout (no dated ledger / impossible split / <40 dated trades) so a blank cell is explained. A declared
`oos_split` DATE with no numbers is a cutoff claim, not a competing measurement — don't count it as a duplicate.
Gate it (review `tools/publish_gate.py` section "holdout provenance") and verify both ways: FAIL on the
previous hub, PASS on the new one.

## Four denominators for one strategy id — publish the canonical n, never reconcile by hand

The same id can print four different trial counts across the site and every one of them is a legitimate
field: `n_raw` (summed across duplicate agent copies in `strategies_hub.json`, what the merged page shows),
in-sample `n` (quality page), `n_out_of_sample` (audit page), and `n_matched` / `n_trades` (post-dedup,
`docs/convention_recompute__paid.json`, what quality-picks shows). Measured spread on one id: 27,940 /
1,859 / 127 / 21. A 26-id sample produced zero agreements.

- **Name the field before calling a number wrong.** Trace page → fetch/embed → file → key for each page.
  Four definitions are not automatically a defect; four UNLABELLED definitions are.
- **`n_matched` in `convention_recompute__paid.json` is the canonical count** (also carries `n_trades`,
  `share_within_25bps`, `median_gap_bps`, and an `inputs{path,sha256,bytes,mtime}` stamp).
- **Remediate with a sidecar + badge, not a mass rewrite.** Regenerating every page to one field is a
  generator change that fights the mirror; instead emit `docs/data/strategy_n_canonical.json`
  (`{id: {n_matched, n_trades, share_within_25bps}}`) and have the shell page append a small `n=<canonical>`
  badge to each row whose first cell is a known id, with the definition in the tooltip. Both numbers then
  sit side by side and the reader can see which is which. Verify the fetch path is page-relative
  (`fetch('data/…')` from `docs/x.html`) and `node --check` the injected script.
- **A gate that asserts reconciliation is falsified by a divergent n.** `gate_stamp.json` carrying
  `trial_count_reconciled: true` while ids differ by up to 1,300x is a gate-integrity finding, not a
  display nit: report it against the gate, because a DSR verdict computed at one n cannot be reproduced
  from a page that publishes another.

## Falsifier accounting: one parser, and a gate that can reach its goal state

- **The page audit must call the evaluator, not carry its own regex.** `audit_issues_panel` shipped a text regex (`_fals_parsable`) beside `falsifier_check`; the two counted differently (31 rows vs 28), so the page could report a row as "unparsable" that the kill switch could evaluate, and vice versa. Have the audit call `falsifier_check` and count `falsifier_state.startswith("unparsed")` so audit and kill switch agree by construction.
- **"Unparsed" is usually a parser gap, not 28 rogue rows.** Read the actual strings before touching data: prose frames like `mean net reference return <= 0 at n >= 100 closed trades` fail only because of the words between `mean net` and the comparator. Broaden the clause (and add an explicit "not yet evaluable (n<X)" note) instead of rewriting submissions. Then re-measure transitions offline before the regen — the fix must produce zero new triggers.
- **Label exemptions and caveats instead of calling them parser failures.** Design statements (`never eliminated - it is a cost gate`, `control is not an alpha claim`, `cannot graduate ...`) and narrative caveats (`Weak: ...`, `Artifact: ...`) get their own states. A caveat-only row at n>=100 is the one case that needs a kill switch: keep the caveat verbatim in `falsifier_caveat` and stamp the board default `mean net <= 0 at n>=100` with `falsifier_source` recording the substitution — adding a control, never relaxing one, and never implying the author wrote it.
- **A guard whose allowlist must be non-empty can never pass at the goal state.** `publish_gate.py` failed on an EMPTY `docs/unparsed_falsifiers_allow.json` ("present but empty; refusing to certify"), so the gate could only pass while a hole existed. Empty (and a missing file, when the underlying set is empty) must be valid; the real check is "any n>=100 unparsed row not in `allow`". Verify both ways after the fix: inject an unparsed state and the gate must FAIL naming that row, clean hub must PASS.
- **Report the audit count as the deliverable number, not the state-name count.** Cycle 42: unparsed at n>=30 went 31 -> 2, unparsed at n>=100 went 1 -> 0, and `--check` went rc 2 -> 0 — quote all three, plus the residual rows and why they cannot be rescued by parsing (regime-comparison prose, an artifact-retired row).

## Clustered t and n_eff beside every DSR verdict

When correcting DSR/t for time clustering:

- **Build the per-row series from the hub's own `evidence.trades`, not the flat export.** `docs/all_trades.json` drops `entry_utc`-keyed dates (1,752 undated trades), so a flat-ledger clustering silently loses whole rows (2 rows had zero clusters, several <30 dated); the hub's embedded ledger is fully dated and its n matches `evidence.n` on 201/201 eligible rows.
- **n_eff = number of entry-month clusters, not the design-effect n.** `docs/clustered_t.json` already publishes `n_eff = n/(1+(n-1)rho)`; the cluster-count convention is different and both must be labelled. Cluster t = one-sample t on month means with `K-1` df.
- **A clustered DSR must stay in the same units as its hurdle.** The hub's published DSR uses a per-row sr0 (implied dispersion 0.03-0.12 per trade). Re-deriving sr0 from the pooled cross-section of monthly Sharpes gives ~0.32 and zeroes almost every row - that is a different deflation convention, not clustering. Hold the published `evidence.dsr_sr0` fixed and publish two variants: (i) same Sharpe/hurdle with `n_obs = K` (sample-size-only), (ii) Sharpe of the month-mean series rescaled to per-trade units (`sr_cluster/sqrt(n/K)`) with the same hurdle. Measured 2026-12-07: 32 advertised survivors -> 15 under (i) -> 3 under (ii) plus CI-LB>0.
- **A t-quantile is needed for the clustered CI.** stdlib has none; bisect the incomplete-beta CDF and validate `t_ppf(0.975,10)=2.2281`, `t_ppf(0.975,1)=12.706` before trusting it.
- **Cross-check both ways**: recomputed raw t must reproduce `evidence.t_iid` (max |diff| 0.005), and month counts must equal the sibling `clustered_t.json` `months` field (195/195).
- **Adding a page is deploy-safe**: a new static page needs no `freshness_config.json` entry (that file only stamps its own keys), and adding a merged-page tab (button + src-less iframe + noscript link) passes `check_merged_page.py`, `js_lint.py`, `publish_gate.py`, `gate_pbo_dsr.py`, `render_status_gate.py --check`, `check_code_links.py`, `ci_anchor_gate.py`.
- **`gate_pbo_dsr.py` run locally rewrites `docs/status_gate_report.json` with local absolute paths and a fresh timestamp** - `git checkout origin/main -- docs/status_gate_report.json` before committing.

## The flat ledger drops fields — check `field_coverage` before calling a field "absent"

`tools/strategy_hub.py::write_all_trades` writes `docs/strategy_hub/all_trades.json|csv` through an explicit
column list (`ALL_TRADES_COLS`). If a field is not in that list it is silently dropped even though every
submission carries it: measured 2026-12-07, `exit_reason` present on 94,818/106,779 (88.8%) of
`evidence.trades[]`, `entry_px`/`exit_px` 93.2%, `gross_pct` 93.1%, `cost_bps_rt` 82.5%, `lev` 4,412 — and ZERO
of them in the flat ledger. A previous cycle therefore concluded "the ledger has no exit_reason" and proposed
re-running 296 strategies; the fix was six lines in the exporter. Before any conclusion of the form "the data
does not exist", grep `ALL_TRADES_COLS` and read `price_reconciliation.field_coverage` in
`docs/ledger_reconciliation.json`. `canonicalize_ledger.py` copies whole trade dicts, so extending the exporter
is enough — no canonical migration.

## The achievability envelope: leverage-aware, and containment is the assumption-free test

The old `achievable.impossible_pct` (3.12%) was invalid three ways and is withdrawn: it was unlevered while a
vol-scaled engine stamps `lev` 0.1-3.0 per trade, it pinned entry to the entry bar's OPEN while stamped fills
sit anywhere inside the bar (633 of 637 remaining flags reproduced their own `net_pct` from their own prices),
and it sampled 600 trades. Keep the envelope only as a labelled lower bound
(`method: open_entry_lower_bound_leverage_aware`); quote `fill_containment` instead — a stamped fill must lie
inside the day's own high/low. **Absence of a `lev` field is not evidence of leverage — reproduce each row's gross return from its own fills before flagging it.** For a single-leg row, `gross_pct == sign*(exit_px/entry_px-1)*100` proves the PUBLISHED return is already 1x even when no `lev` stamp exists; a constant non-unit ratio is derivable leverage, and a varying ratio is a vol-scaled position. Measured 2026-12-07 on 296 hub rows: 295 lacked `lev`, but 162 reproduced 1x exactly (158 exact, 2 rows where `gross_return` was a fraction needing x100, 2 rows where the residual was 4-decimal rounding), 74 had a ledger but no verifiable 1x path (67 no price path, 7 multi-leg/price-basis mismatch), and 59 had no ledger. So the true invalid set was 74, not 295. Two rows (`HERMES-CRYPTO-MTF20-50`, `HERMES-CRYPTO-MTF20-100`) are exact UNLEVERED twins of `HERMES-CRYPTO-VOLTREND20`: their gross equals VOLTREND gross/lev to <6.3e-5 pp and the implied per-trade lev matches the stamped lev to <5.6e-5. Deleveraging VOLTREND moves the per-trade mean 3.302 -> 2.375 (overstatement +0.928pp / +39.1%) but the compounded annual headline -100% -> -3.84%, because 4 levered legs are below -100% and final equity is negative; the benchmark verdict stays LAGS. Never state the bias direction without saying which metric: arithmetic per-trade returns overstate, compounded annual returns can understate.

**Its denominator is only valid on a raw price series:** the delivered cache mixes
raw and dividend-adjusted panels (FX/futures/BTC = 1.00, SPY 1.121, TLT 1.244, QQQ 1.056), so report the
`raw_basis` subset (93.27% of 19,946) and never pool adjusted symbols into the number.

## Diagnosis: why a row has no benchmark
- **Key-family mismatch (common)**: the ledger's trade rows may be stamped `entry_date`/`exit_date` or `entry_utc`/`exit_utc` instead of `entry_ts`/`exit_ts`. `benchmark_vs_spy` and `last_closed_trade` previously read only `_ts`, silently skipping these rows (no window, no benchmark, `staleness_days` None). Fix = fall back across key families `_ts` → `_date` → `_utc` (see `references/hub-architecture.md`).
- Fewer than 5 dated trades → returns None by design (documented).
- Window under ~6 weeks (yrs <= 0.12) or missing SPY cache → None.
- Check `evidence.trades` exists at all (`[]` placeholders from reconcile = no trades, not a bug).

## A page with a builder must never be hand-edited, and the builder owns the wording

Several tabs (`overview.html`, `evidence.html`, `readiness.html`) are generated from the published artifacts by a
`tools/build_*.py`. When such a page disagrees with the JSON it reads, the cause is almost always hand-editing
after a build (or a build from an older template), not a stale artifact: one overview page printed 79,440 closed
trades against a hub carrying 106,779, 7 forward tests against 9, 79 CANDIDATE against 27 and 22 OBSERVE against
65 — four independent drifts on one page.

- **Regenerate, then diff the KPIs against the source JSON.** Do not patch numbers into the HTML: the next regen
discards them and the drift returns silently.
- **Fix wording in the builder, not the output.** Labels are the part that goes stale in meaning (a KPI reading
  "Forward tests running" while the book has zero closed trades). Patch the `kpi(...)` call in the generator,
  re-run, and the label survives every future regen.
- **Demand idempotence.** Run the builder twice on unchanged inputs and require byte-identical output; if it
  differs, the generator has nondeterminism (timestamps, dict ordering) that will produce review noise on every run.
- **A red gate that is red on the previous commit is not yours.** Check the same workflow against the parent SHA
  before investigating: `hardening gates` failed on every recent commit with "advertised but fails DSR
  eligibility" while Pages deployed green, i.e. the site advertises rows its own gate rejects. Report that as the
  repo's state; do not go hunting for a defect your commit introduced.
- **A gate failure you just saw can be self-inflicted by the run itself: a local publish_gate/regeneration writes evidence_stats.json/readiness.json/gate_stamp.json into the working tree, and those regenerated inputs shift the gate's own baselines** (observed: cost_classes_clearing dropped 3 -> 2 and the gate failed until the origin versions were restored). When a data-driven gate fails immediately after you ran it locally, run `git status` first: if the gate run modified the data files it scores, restore them from origin/main (`git checkout origin/main -- <files>`), re-run the gate, and only then decide whether a failure is a real regression.

## A fail-closed render gate must judge artifacts, not checkout state

- **An mtime freshness rule can never hold in CI — and neither can a declared-timestamp rule against the
  status's `generated_at`.** `verify_action_plan.py` rewrites `action_status.json` at CI step 1, so its clock
  advances every run and `thresholds` revision < status `generated_at` is structurally permanent: the reason
  fired on every run for weeks while saying nothing about the board. The durable form is LIKE-FOR-LIKE: the
  status stamps `thresholds_revision` + `thresholds_sha256` of the file it read, and the gate compares that
  stamp to the CURRENT thresholds file. That also catches a policy value changed at the SAME declared
  revision, which no timestamp comparison can see. Keep the comparison against the *committed* status
  (`git show HEAD:`), not the CI-rebuilt copy; for a status with no stamp, fall back to the timestamp branch
  with a message that asks for a regeneration, and give the tool a `--stamp-existing` path that REFUSES when
  the status predates the current thresholds revision (otherwise it can launder a real re-judgement).
- **Hash provenance content over LF-normalised bytes, never raw working bytes.** `core.autocrlf=true` makes
  the same thresholds file hash `2db0f98...` on a Windows checkout and `38387eb4...` from the committed blob /
  CI, so a correct stamp failed the runner with a sha mismatch. Normalise `\r\n` -> `\n` before hashing on
  BOTH sides and pin it with a CRLF acceptance case; verify the stamp against `git cat-file -p HEAD:<file>`
  bytes, not the working copy.
- **A design gate is not an unevaluable measurement.** GATE rows that declare `data_kind: CONTROL`,
  `required_n: 0`, n=0 and "gate, not a signal" make no return claim, so price identity has nothing
  to test. Stamp them `NOT_APPLICABLE` with the declaration read, and accept that in the gate only
  while the strategy row still claims no closed trades (`n_closed_trades`/`is_n`/`oos_n`/`holdout_n_trades`
  all 0/None). UNEVALUABLE, PRICE_INCONSISTENT, an unrated row and a missing artifact must still block.
- **A reporting step after a fail-closed gate never reports.** "reports, does not block" steps placed
  after the gate are skipped whenever the gate is red, which is precisely when the report matters.
  Give them `if: always()`; the gate still decides the job status.
- **Before calling a P0 a defect, re-measure its statistic with the same seed and code path.** T4's
  17.6%-within-25bp looked like it might be a gross-vs-net comparison bug; adding the recorded
  round-trip cost back moved median signed gap +18.8bp -> +1.2bp but within-25bp only 17.7% -> 21.8%
  (median absolute gap stays ~78bp), and the ledger's own same-bar convention reached 56.4% — so the
  verdict was correct and the fix belonged elsewhere.

## Cost readers: one resolver, and one module object per name

- **Never `row.get("cost_bps_rt") or 0` outside the gate.** `tools/cost_gate_validation.resolve_row_cost`
  is the only decision; the five out-of-gate readers (forward_tracker marks, hub_forward_progress's
  "cost N bps" line, hub_row_reconcile's CSV ledger, theory_lab_paper_mark's close, theory_lab_sync's
  appended leg) now go through `tools/cost_readers.py`: an undeclared cost becomes `COST_UNDECLARED` with
  a null number, and display paths print `Unavailable` (the docs/audit.js convention). `tools/verify_cost_readers.py
  --check` audits the real inputs (9 checks) and `--self-test` proves each check fails on a broken fixture.
- **A second module object named `cost_gate_validation` silently breaks `except MissingCostError`.**
  `tools/pick_rigor_gates.py` imported `from cost_gate_validation import ...` (top-level), and many tests
  insert `tools/` into `sys.path` at import time; a full-suite session then holds TWO copies with two
  `MissingCostError` classes, so `pytest.raises(tools.cost_gate_validation.MissingCostError)` misses the
  error the gate raised. It passed when that one test ran alone and failed in CI (both 3.11 and 3.12) on
  `test_gates_for_raises_on_a_null_cost_row`. Fix = prefer the `tools.` name when the package is importable
  and fall back to the top-level name only for script mode; do not add `tools/` to `sys.path` from a module
  that is also imported as `tools.*`. Reproduce with `pytest tests/test_age_gate.py tests/test_cost_gate_validation.py`
  — on Linux, collection order is not alphabetical, so any test that inserts `tools/` can be the trigger.

## The review-site hub applies gates the upstream generator never sees

- The review repo's `docs/strategies_hub.json` is the site's ledger of record. Two gates were historically
site-only: the PBO/DSR demotion (0 CANDIDATE there vs upstream 21-27) and the price-identity quarantine
(4 QUARANTINED with `counts_as_evidence=false`). **The quarantine now travels with the data**: since fte
`041ef44` the generator reads `docs/strategy_hub/price_identity_quarantine.json` and applies it as the LAST
status writer (after the falsifier kill switch and the PBO gate), stamping `status`, `quarantined`,
`counts_as_evidence=false`, `status_before_quarantine`, `quarantine_reason` and `quarantined_at` on the hub
row, the page, the drilldown and the `strategies.json` export. The registry pins each row's pre-quarantine
status, so a later ladder change cannot rewrite the history the review ledger records; an unknown or
malformed registry entry fails the build rather than publishing a silent un-quarantine. The exploration
workflow now commits `strategies.json` and `drilldown_v4.html` with the hub and page, so all four
status-carrying artifacts move in one commit instead of the export lagging by hours.
- The PBO/DSR demotion is still review-only: upstream mints statuses from its own PBO CSCV artifact (21
CANDIDATE on 2026-12-07) while review `docs/status_gate_report.json` demotes all of them. A mirror must
re-run the review gate; never "fix" the difference by moving the review hub toward the upstream export.
- Verify the quarantine travelled before mirroring: compare all six fields by id, not just `status`. If the
export says `QUARANTINED` but `quarantine_reason` / `status_before_quarantine` are null, it was built from a
pre-041ef44 generator — re-run the generator instead of hand-patching. A mirror missing the fields fails
review `tools/reconcile_strategies_status.py --check` and `render_status_gate.py --check` (gates.yml step
"Export cannot unmask a quarantined row"), so push it only after both are rc0.
- Settle a status disagreement by asking which artifact is derived. `render_status_gate.py` treats the export
as the render's data-of-record, but the hub is the ledger of record: move the export AND the renders to the
hub. Never move a pill toward a stale export — that makes the gate green in the wrong direction (it happened
once, and cost a revert).
- That gate only compares CANDIDATE/OBSERVE pills and gated statuses, so a page can print
"QUARANTINED: 4" above four rows labelled ELIMINATED/ACCUMULATING/OBSERVE and stay green. Any non-gated
status needs its own row-vs-export check — `tools/reconcile_strategies_status.py` covers export fields,
counts vs hub, every row's `data-status`, the status cell, the panel payload, all pills and the drilldown
cards, and is idempotent.
- Never replace a row's status `<td>` wholesale: it carries the row's evidence chips (HEADLINE OFF, SHARED
LEDGER, WINRATE OFF, benchmark/holdout lines) that `publish_gate.py` counts on the rendered page. Deleting
one drops "22 flagged rows -> 21 chips" and fails the deploy. Prepend the new label and keep the spans.
- Keep the export's shipped JSON indent. The fte generator writes `indent=2`; a reconciler that re-dumps with
`indent=1` rewrites ~27k lines of a 460 KB file for a 4-row change and turns every later mirror into a
whitespace conflict.

## A count claim belongs to the ledger of record the page names

- **Read the count from the hub, never from a mirrored export.** `tools/snapshot_banner.py`
  quoted its "Current published hub" number from the data-row count of `docs/all_trades.csv`,
  a mirror of the upstream export that had been refreshed later in the day: it said 106,781
  while the site's hub, `docs/trade_log.csv` and `docs/all_trades.json` carried 106,779, so
  eight pages told the reader a count no restated artifact carried. Derive the count from
  `strategies_hub.json` `closed_trade_count`, cross-check it against the sum of embedded
  `evidence.n`, and count live/paper rows from the hub's own trades. When a second artifact
  sits at another vintage, name it as a separate mirror (the note should disappear once the
  two agree) instead of quoting it.
- **Check four-way agreement ON THE SITE, not only upstream.** fte main agreed
  (JSON=CSV=hub=sum n=106,781) while the review repo's CSV had drifted ahead of its own
  JSON/hub by two closes and five exit advances. A partial mirror that refreshes one
  artifact is the usual cause; upstream agreement certifies nothing about the mirror.
- **Diff two exports on content, not row counts.** The 2-row gap also hid five trades whose
  exit date advanced (`BD-06`, `BD-07`, `EQ-08`, `ET-03`, an `ET-12` leg), so key the diff on
  `(strategy_id, symbol, entry, exit, side)` and report replaced keys separately from added ones.
- **Never import an upstream row block into the review hub to close a count gap.** The review
  hub's per-row blocks (`benchmark` vintage, `price_reproduction`, DSR dispersion) come from
  review-side paths with no committed tool; importing upstream's would import its
  price-reproduction verdict, which contradicts the quarantine reason on the very row the
  count came from. Refreshing the hub is a mirror job, not a page or a hand edit.
- **Grep builder pages for unsubstituted placeholders.** `build_overview.py` templated
  `{{CANON}}` inside `str.format` (escaped brace) and never passed `canon=`, so overview.html
  shipped the literal text `{CANON}` where the ledger banner should be. `snapshot_banner
  --check` now fails an unsubstituted placeholder and covers the builder pages (evidence /
  overview must carry the hub count; state / readiness carry no banner and are skipped).
- **On Windows, materialise the recorded inputs as LF blobs before a re-mint, or the artifact publishes a sha nobody can reproduce.** `core.autocrlf=true` rewrites `docs/all_trades.json` on checkout (37,868,092 bytes / sha `ddb8d18f…` with CRLF vs the 36,264,596-byte blob `febf2bc7…`), and `canonicalize_ledger`/`ledger_reconcile` record the WORKING-TREE sha. Write `git cat-file blob origin/main:docs/all_trades.json` (and `strategies.json`) back to disk, confirm `git status` is clean for them, then run. A published ledger_reconciliation whose `inputs.all_trades.sha256` matches no git blob is a provenance defect even when every number in it is right.
- **An artifact can predate its own generator — diff the fields the tool emits against the file it wrote.** Review main carried a `ledger_reconciliation.json` generated 8 minutes before `eaabe5f` landed: no `identity_stamped`/`identity_rederived`/`identity_expected_scored`, no `cache_quality` block, i.e. origin/main's data contradicted origin/main's code. Before trusting any published derived JSON, grep the builder for the fields it now emits and require them in the artifact; a missing new field means the file is stale output, not a fresh measurement.
- **A derived artifact that stamps its input sha is a reason NOT to hand-rewrite that input.**
  `docs/pbo_permutation_null.json` records `sha256` + rows of `docs/all_trades.csv`; rewriting
  the CSV invalidates it silently. Re-run the tool instead — the observed PBO moved 9.13% to
  10.71% on a 2-trade + cost-restatement change, so PBO must always be re-measured, never
  copied forward or hand-edited.

## A registration change must land in the SOURCE submission, and a forward gate needs an explicit scope

- **Patch the fte submission (`docs/strategy_hub/submissions/<agent>.json`), not the review hub, or the value is not durable.** A hand-patched review `docs/strategies_hub.json` is overwritten by the next mirror: the review hub is a manual mirror with review-side restatements, so the row's registration fields must come from the source row. Ship the submission edit + a regenerated source hub, then reconcile the review side and prove the mirror is a no-op (field-by-field compare per id), rather than re-copying the whole hub.
- **A falsifier written for a forward test cannot be evaluated on the in-sample ledger.** `falsifier_check()` read every clause against `evidence` (the backtest), so a row declaring `required_n: 72` forward bars got stamped `evaluated - excess +6.4%/yr > 0` - an in-sample PASS on a forward clock at n=0, which every regen would re-stamp over the honest "not yet evaluable". Convention: a row declares `falsifier_scope: "forward_only"` (or `falsifier_forward_only: true`); the clause is then read only on forward-tier evidence (tier `PAPER_FORWARD`/`LIVE_PAPER`, or `evidence.forward`), reporting `forward <clause> not yet evaluable (forward n=X < N)` below `required_n`. Rows without the scope keep the in-sample convention. Add `required_n_unit`, `required_n_note`, `falsifier_historical` to the submission so the page can say what `n>=72` counts.
- **The fte checkout on this host is not the upstream tree.** The main checkout can sit ~10k commits off origin with its own unpushed commits, and the `fte-wt` worktree is sparse + shallow. Work in a worktree off `origin/main` and materialize the inputs a regen needs: `git -C <wt> sparse-checkout add research paper_trading docs/strategy_hub data`, plus the gitignored class-benchmark panels `data/cache/hub_scan/{SPY,BTC-USD,GLD,TLT,EURUSD=X}_1d.csv` (copy from the main checkout) - without them every benchmark prints "<sym> buy-and-hold unavailable - SPY used" and 160 rows lose `price_reproduction` coverage.
- **`docs/strategy_hub/pbo_cscv_matrix.csv` must be read with LF bytes.** The artifact records the matrix sha256 at write time (LF); a Windows checkout converts it to CRLF, so the PBO gate fails `sha256 mismatch` and `render_status_gate --check` blocks a legitimate CANDIDATE. Fix locally by writing the LF blob back (`git cat-file -p HEAD:docs/strategy_hub/pbo_cscv_matrix.csv`) - `git diff` stays empty, so it is checkout state, not a change. Never "fix" it by re-recording the sha.
- **Do not commit a full local re-render when the data vintage is not CI's.** With the panels above the regen still moved ~160 rows' evidence and applied 4 quarantine statuses; ship only the registration delta (hub row + page row + the `docs/code/docs/strategy_hub/` staging copies), and cite the regen output as proof that the target row survives a regen.
- **Check which branch the review checkout is on before committing.** The shared `antigravity_review_Nov192026` checkout is frequently parked on a peer's kanban branch (`t_<id>-*`); committing there puts your change on their branch. Always `git worktree add -b <branch> <scratch>/rev origin/main` for review-side commits, push `HEAD:main`, then remove the worktree - and if you did commit onto a peer branch, `git reset --mixed <their-sha>` + `git checkout -- <your files>` to restore it.
- **A frozen page with no generator gets a snapshot stamp, not a "refresh".** `docs/audit.html` embeds a 2026-12-06 hub snapshot (286 rows, 98 already disagreeing on status, no `required_n`); neither repo carries its generator, so regenerating it means writing a new audit pipeline. Add a header stamp naming the snapshot time, the disagreement count and the live registration, and record the decision in `docs/review_YYYY-MM-DD/`.

## HC gate parity: the same gate lives in three places, and they drift one key at a time

The high-conviction gate is implemented twice (browser `audit_dashboard/hc_filter.js`, Python
`tools/hc_gates_python.py`, plus a second Python copy in `tools/dashboard_hc_rules.py`) and its parameters live in
three places: the JS **hardcodes** them in `getHcGateParams()`, the Python module carries
`HC_GATE_PARAMS_EMBEDDED`, and `config/hc_gate_params.json` is merged **over** the Python defaults (so the config
wins for Python and is ignored by JS). A key added to only one side is invisible until a pick lands in the gap.

- **Diagnose with the parity harness, not by reading both files.** `python tools/hc_parity_test.py` loads
  `audit_dashboard/data/dashboard_data.json::picks.recent_closed` (3,500 rows, fetched from the live site — it is
  gitignored and absent in CI), pipes it through `tools/hc_parity_test.js`, and diffs pass/fail per pick. Exit 1
  while `divergent>0`; its artifact `tools/data/hc_parity_baseline.json` lists the first divergences with index,
  pick id and both tiers.
- **Isolate with a single-key A/B before naming a cause.** Change exactly one param in the Python copy, re-run
  against the SAME payload, and compare the count (measured: `trustScoreMinOther` 5 → 6 took 67 → 0 with nothing
  else touched; the recently merged COMMODITY floor was innocent). Report the before/after pair and the one key.
- **A 0-divergence baseline is only true for the payload it ran on.** `recent_closed` rotates, so a committed
  baseline of 0 and a green CI artifact can both be honest while today's payload yields 67 divergences (EQUITY
  picks at `trust_score=5` pass in Python and fail in JS). Re-run against the current payload before quoting a
  parity verdict, and say which payload size/row count the number belongs to.
- **Known drift keys to check first**: `trustScoreMinOther` (JS 6 vs Python 5), `commodityConfidenceMin` (a JS
  Gate 7c floor of 0.55, absent from Python until added), and `confidenceMax` (JS 0.80 vs a Python default 0.90).
- **The durable guard is a param-equality assertion**, and the durable fix is to make `hc_filter.js` read
  `config/hc_gate_params.json` instead of hardcoding, so one file is the source of truth. Until then, treat any
  new gate as a two-file (or three-file) change and add the equality test in the same commit.
- **Gate placement matters as much as the threshold.** The JS applies Gate 7c after the extreme-confidence check;
  a Python port that places it before a `confidenceMax` rejection changes which picks survive. Mirror the order,
  and pin both sides of the floor in a test (below floor rejected, at/above passes, other asset classes
  unaffected, absent param disables).

  ## VERDICT status page pipeline: sources → build → render → verify

  The review site renders `docs/strategy_hub/momentum_drawdown_status.html` from `docs/strategy_hub/VERDICT.json`, and VERDICT.json is built from four committed sources by `tools/build_verdict.py`. The page must never hold its own opinion — every badge number comes from VERDICT.json, and VERDICT.json is generated, never hand-edited.

  ### Always-on rules

  1. **All four sources live under `docs/strategy_hub/`**: `convention_numbers.json`, `survivor_bootstrap.json`, `window_manifest.json`, `gate.json`. If `survivor_bootstrap.json` lives only in `docs/review_YYYY-MM-DD/`, copy it into `docs/strategy_hub/` before building; `build_verdict.py` reads from `STRAT / <name>` and exits 1 on any missing source.

  2. **`build_verdict.py` owns VERDICT.json; never hand-edit it.** Run `python tools/build_verdict.py` (rc=0, stamped with all 5 source hashes including gate). The `--check` flag exits 0 only if current hashes match and all required sections exist.

  3. **Re-render the page after every VERDICT change:** `python tools/render_momentum_status.py --from-json` (guards 6/6, rc=0). It reads VERDICT.json via `_verdict_facts()` and writes `momentum_drawdown_status.html`. The page prints `VERDICT {verdict}`, `GATE {status}`, in-sample/withdrawn counts, ledger insufficient count — all sourced from VERDICT.json, not from prose.

  4. **Verify with `tools/test_verdict_consistency.py`**: `verdict consistency: OK` (rc=0). It checks all 5 verdict sections exist, the page prints the verdict word and generated_utc, robust ids are in the verdict, and `validate_verdict.py` finds no strategy ids outside the canonical ledger.

  5. **Pipeline proof: change one source, confirm page text changes without prose edit.** Change any value in `gate.json` (e.g. `proven_claims` 0→1), re-run `build_verdict.py` (VERDICT.json hash changes), re-render the page (page now cites the new generated_utc / reflects the new count), re-run `test_verdict_consistency.py` (still OK). If the page text does not change, the renderer is not actually reading VERDICT.json — fix `_verdict_facts()` before declaring the pipeline done.

  ### Pipeline order (mandatory)

  ```
  cp docs/review_YYYY-MM-DD/survivor_bootstrap.json docs/strategy_hub/survivor_bootstrap.json   # if not already present
  # (create gate.json if absent)
  python tools/build_verdict.py             # writes VERDICT.json, rc=0, all 5 hashes stamped
  python tools/render_momentum_status.py --from-json   # rewrites page, guards N/N
  python tools/test_verdict_consistency.py             # verdict consistency: OK
  # pipeline proof:
  edit gate.json (one number) -> build_verdict.py -> render --from-json -> test_consistency -> confirm page text changed
  ```

  ### Pitfalls

  - **`build_verdict.py` reads `survivor_bootstrap.json` from `docs/review_2026-12-07/` by default** in older versions — patch `SOURCES` to point at `STRAT / "survivor_bootstrap.json"` and add `"gate": STRAT / "gate.json"` before running, or it will refuse to find the source.
  - **`render_momentum_status.py --from-json` refuses if the JSON twin is missing or stale** (twin age > 3 days, or missing `status_line`/`guard_rows`). The twin is `docs/strategy_hub/momentum_drawdown_status.json`.
  - **`test_verdict_consistency.py` calls `validate_verdict.py`** which reads `docs/all_trades_canonical.json` — if the verdict references strategy ids not in the ledger, validation fails.
  - **Hand-editing `momentum_drawdown_status.html` after a build is undone by the next regen** — fix wording in the builder, not the output.
  - **`test_verdict_consistency.py` fails if the page does not cite `generated_utc`** — the re-render must actually run so the new timestamp lands in the page.

  ## A measurement tool that skips a failed item publishes a partial ledger

- **`except Exception: print(...); continue` in a per-item loop is a silent row drop.** A tool declaring N rules must emit N rows; enforce `len(doc["rules"]) == len(RULES)` at runtime AND test it by monkeypatching one item to raise and asserting the row count and the `error` text (`status: BLOCKED_ON_DATA`, `n=0`). A missing feed is a data block the hub must see, not `n=0` "no signal" — raise on missing input (panel file, remote feed) instead of returning `[]`.
- **Resolve panel symbols with `panel_paths.panel_file(sym)`, never build `<SYM>_1d.csv`.** Reading columns via `{str(k).lower(): v for k, v in row.items()}` matters because the panel holds two shapes: yfinance `Date,Adj Close,close,high,low,open,volume` and a close-only `date,close` backfill (TLT/SPY/GLD/BTC-USD/EURUSD=X are close-only). Trade close-to-close when `open` is absent; do not drop the row.
- **Panel dates carry a midnight stamp (`2005-05-19 04:00:00`) while FRED series are keyed `2005-05-19`.** Normalise to `str(v)[:10]` or every macro lookup misses and the rule reports n=0 with real data on disk. Guard it: if a rule's panel days never intersect its macro series, raise (`date formats differ`) instead of returning no trades.
- **The archived `docs/strategy_hub/all_trades.csv` is the previous run's ground truth.** Compare trade DATES trade-for-trade to prove a repaired rule reproduces history; expect price levels to differ when the panel series is dividend-adjusted (TLT adjusted vs unadjusted ~0.4%), which leaves `n` and signal dates untouched.
- **Verify `closed_trade_count` by running `tools/strategy_hub.py` in a sparse worktree** that includes `/alpha_engine/`, `/paper_trading/`, `/docs/strategy_hub/`, `/tools/`, `/tests/` plus copied gitignored panels in `data/cache/hub_scan/` (SPY, TLT, GLD, BTC-USD, EURUSD=X; add `GC=F_1d.csv` from the Yahoo chart API when gold rules are in scope). Expect ~2 min; the count is `len(trade_records(rows))`, so it moves by exactly the ledger rows restored. Then `git checkout --` the writer-owned renders (`strategies_hub.json`, `all_trades.*`, `strategies.html`, `trade_log.csv`, `pbo_cscv*`) and commit only the submission + ledger.
- **`--no-fetch` style flags that are parsed but never read are invisible in CI logs.** If a cache-only mode is documented, thread the flag into every fetcher or drop it; otherwise a reviewer believes the run was offline when it fetched.

## Pitfalls:
- **A sibling may have already "fixed" the same row with a different value — re-derive from in-repo tables, then land from a clean worktree.** Observed: a one-line `cost_bps_rt` fix was pushed by another seat minutes earlier as 6, citing `tools/strategy_hub.py COST['FUTURES']=6` — a file that does not exist in the repo. The verifiable in-repo FUTURES round-trip floor is 8 (`docs/cost_stress_parent.json` floors `{'FUTURES': 8}`, `tools/build_evidence.py REAL_COST_BPS['FUTURES']=8`, `docs/evidence_stats.json`). Before overriding, grep for every class-cost constant and quote the ones a reader can inspect. Land the override with `git worktree add --detach <scratch>/wt origin/main`, edit there, run the gates there, and `git push origin HEAD:main` — never rebase the shared dirty checkout while peers are committing to it; the leftover local commit will conflict on their next rebase, so name it in a task comment (`git rebase --onto <its-parent> <sha> main` drops just that commit).
- **An audit artifact computed from a GITIGNORED derived ledger must stamp its input sha256 and cross-check the tracked export, or it publishes claims the repo contradicts.** `docs/all_trades_canonical.json` is gitignored (29.6 MB derived), so every committed audit JSON is reproducible only from a local file nobody can inspect: a stale copy kept publishing "VOLTREND20: 44.2% of trades contradict their LONG stamp (n=4,391, all LONG)" for hours after the tracked `docs/all_trades.json` already carried 2,439 LONG / 1,973 SHORT (true value 1.3%). Fix pattern: `inputs = {path, sha256, bytes, mtime}` on every artifact, `ledger_path()` preferring canonical and falling back to the tracked export, plus a per-strategy LONG/SHORT presence comparison against the tracked file that prints `WARN stale-input` and names the disagreeing ids. Verify the guard BOTH ways (real input 0 disagreements; synthetic all-LONG canonical -> named disagreement) before trusting it.
- **A stamp resolved by bisect without an exact-date/distance check silently values a trade at a bar years away.** `bisect_left(dates, d)` on a pre-cache stamp returns index 0 - a FUTURE bar (measured 168/1500 sampled trades, median 1,161 days, max 8,736) - and `at_or_before` reuses the last bar for a post-cache stamp. When both ends clamp to the same bar the trade reads as "flat" and drops out of the denominator, so the published rates look untouched while 11% of the ledger is gone and the survivors whose exit fell inside the cache were scored over a wrong window. Require an exact bar (sign tests) or a resolved bar within ~7 days (fill convention tests) and count every skip by reason; also report same-day entry/exit separately instead of folding it into "flat" (19.3% of this ledger).
- **Classify a bracket exit PER ROW before demanding a `tie_break`.** A design with one barrier (stop and no
target level anywhere in the row) has nothing to order, so a missing `tie_break` is not an ambiguity — a
boolean `reproducible` flag over a mixed population accuses those rows of a defect they cannot have
(observed: 3,583 of 3,601 flagged exits were pure STOP, zero rows carried both levels without a policy).
Measure five states instead — `reproducible` / `ambiguous_no_tie_break` / `stop_level_only` /
`stop_only_unlevelled` / `label_only` — decide `row_has_target` from the row (never from the trade), and
report unlevelled exits (no barrier price at all) as the separate, larger defect they usually are. Publish
`evidence.bracket_coverage` per bracket row and gate it by recomputing the states from the shipped ledger.
- **A duplicated fill is one observation, not two — audit per-row fill identity, not just cross-symbol duplication.** Exact repeats (equal symbol/side/entry/exit/entry_px/exit_px/net_pct) inflate a row's n, mean and PF while the entry-date-clustered t hides it, because every copy lands in the same cluster; observed 5 rows carrying 2,305 duplicates, one of which flipped a headline mean from -0.15% to +1.00%. Dedupe inside `reclassify_from_trades` before any statistic reads the list, record `evidence.duplicate_fills_removed`, and hard-gate `duplicate_fills` in `publish_gate.py` — the `duplicate_share` ratchet will happily baseline a 2% duplicate population instead of failing it. Exact identity only: repeated entry dates with different `net_pct` are basket legs, not duplicates.
- **Any newly attached ledger must carry fill prices, or the review deploy's evidence gate fails closed.** `tools/publish_gate.py` in the review repo rejects a push when `null_exit_price_share` regresses past baseline+tolerance (observed: 20.38% > 9.92% against a 9.45% baseline) — 10,907 fresh ledger rows with no `exit_px` nearly doubled the site-wide null share. Populate `entry_px`/`exit_px`/`side`/`exit_reason` in the producing engine before attaching `evidence.trades`, re-run the gate locally (`python tools/publish_gate.py` from the review repo root) before pushing, and never exempt the rows instead.
- **A re-measure whose declared n/t reproduce EXACTLY should be checked for a subset basis.** Thirteen declared-only rows repeated the engine's out-of-sample `n`/`t` to the decimal while the pooled sample was 1.3-11x larger: the submission had published the OOS subset as the row headline with no ledger. Compare declared values against `is`, `oos` AND pooled before concluding reproduction.
- **Do not put both an index and its own ETF in a measurement universe.** SPX+SPY produced byte-identical fills on the same dates; the review ledger gate calls that fabricated cross-symbol duplication and blocks deploy. Use one instrument per underlying (drop SPX, keep the tradable ETF).
- **`apply_oos_split` (not just `benchmark_vs_spy`) must resolve trade dates across key families.** It originally filtered/sorted on `entry_ts`/`exit_ts` only, so every ledger stamped `entry_date`/`entry_utc` was silently skipped and got `oos = None`, which the page renders as "no data" rather than "untested". Measured 2026-12-06: 30 date-keyed rows, 40 of 67 BOND/FOREX rows with no OOS. Fix = `_trade_entry_key()`/`_trade_exit_key()` with `_ts -> _date -> _utc` fallback; keep the split contract (>=40 trades, 60/40 cut, >=30/side, OOS_FAILS->ELIMINATED) untouched. After the fallback, 19 rows gained a holdout (10 FAILS / 9 WEAK), 0 drift on the 119 existing blocks, and 3 BOND ACCUMULATING rows honestly flipped to ELIMINATED.
- **The committed hub can contain rows whose submission file was never committed.** Observed: origin/main's hub carried BH-ES/BH-IEF/BH-TLT (generated from a newer 134-row `buffy.json`) while the committed submission had 131 rows — a clean regen would silently drop 3 rows. Before regen, diff the hub id set against a clean-tree ingest; restore the missing rows into their submission file from the published hub rows (evidence.trades intact) so the row count is preserved.
- **Rebase refuses while a case-colliding path (e.g. `.claude/skills/thingstocheck-{June2026,june2026}/SKILL.md`) shows permanently "modified".** Checking out either spelling rewrites the single Windows file and marks the other as dirty, so `git rebase` aborts with "You have unstaged changes" forever. Fix: `git update-index --assume-unchanged <path>` on both spellings, rebase, then `--no-assume-unchanged` afterwards.
- **The exploration cron is a clobber source**: `.github/workflows/strategy-exploration.yml` runs `tools/strategy_hub.py` from its own checkout and commits the result to main regardless of PRs. If its checkout is stale (pre-P1 code), it silently rewrites every benchmark block back to old values — no `ann_method` stamp, different windows. Always verify stamps+anchors on main AFTER the cron runs, not just after your own merge.
- **Deployed Pages site ≠ your main**: the public review repo (`antigravity_review_Nov192026`) is manually synced and can serve a stale hub (old benchmark values, e.g. HERMES-N07 3.6 BEATS instead of 8.6 LAGS) while fte main is correct. A link audit passing does not certify data freshness — compare `generated_at`, row count, and `ann_method` stamps against main.
- **Peer COMS/cycle notes claiming "anchor parity PASS 184/184" are claims, not facts — verify against the LIVE probe, never the note.** Observed: a cycle-completion note asserted anchor parity with N07 8.6 LAGS while the actually-deployed hub carried the stale 3.6 BEATS values the note claimed to have fixed. A completion note describes its author's intent/snapshot, not necessarily what was deployed. Before finalizing any "resolved" state, probe the deployed hub's `generated_at` + anchors directly — a note that passes your own live check is the only reliable confirmation.
- **The deployed review site can ALSO advance mid-session via human sync commits — re-probe before finalizing a defect finding.** This session the human sync commits `cc1d907` + `e4afb17` resolved F1 (stale hub), F2 (drilldown_v4.html), F4-trade_log, and most F3 (/code/ links) between the audit and the report. A finding verified at audit time can be stale by report time: before writing a defect up, re-PROBE the live site (HTTP status per missing artifact, hub `generated_at`/row-count/ann_method) so the report reflects current reality, not the snapshot you started with.
- **Same-repo race**: if the exploration cron commits between your fetch and your merge, a force-push/merge can conflict. Break the tie by re-fetching right before the PR and re-running the gate on the final head.
- **If a corrected hub keeps getting re-broken by a peer/human regen pipeline, do NOT keep re-pushing — ship a gate.** Observed: a canonical-hub correction was overwritten twice within minutes by cycle-regens that honestly discarded the fixed stamps (environment never had the full SPY cache). Re-pushing the same fixed hub is wasted work; the durable fix is a build gate that fails on stale anchors plus correcting the source, so the next bad regen cannot silently deploy. Wire `scripts/ci_anchor_gate.py` (portable, hub-only) into the Pages workflow as a build step; keep `scripts/verify_anchor_parity.py` (full, fte+SPY) for local pre-push verification. Verify the gate BOTH ways before trusting it — PASS on the corrected hub, FAIL on a stale one (a gate that passes a known-stale hub is a false sense of safety).
- **Never pipe a gate/verification command into `head`/`tail` when you care about its exit code** — the pipeline's exit status is the LAST command's (e.g. `python3 gate.py | tail -3` prints `exit=0` even when the gate exited 1). Check an exit code, re-run the command WITHOUT a pipe and capture `$?` directly.
- **Use native Windows paths** for git/python (`C:/...`, never `/c/...`) — see `windows-native-path-mangling`.
- **`source_doc` validation checks `ROOT + source_doc` as ONE path** — a compound string like `tools/poc/poc_a.py; tools/poc/poc_b.py` ALWAYS fails the existence test (the whole string is the path), even when both files exist. Either create the files at the exact referenced paths, or flatten the submission's `source_doc` to a single existing path. See `references/source-doc-remediation.md`.
- **The deployed hub's `validation_errors` array is the source of the "validation errors (N)" banner** — it is populated at regen time by the same existence check. A row with empty `source_doc` is NOT flagged; upstream agents sometimes clear `source_doc` to silence it, which loses provenance — prefer keeping the doc and making the path resolve.
- **A row's declared `evidence.n` is a claim, not proof — verify it against the ledger CSV** (trade_log.csv / all_trades.csv rows, keyed by row id). Rows can declare n>0 while having ZERO per-trade ledger rows and zero embedded `evidence.trades` (observed: 34 of 286 hub rows — trades exist nowhere). When auditing coverage, classify each row as csv_present / embedded_only / declared_without_ledger; treat declared-without-ledger rows as <uncertain> and exclude them from pooled stats. The canonical closed-trade total is the per-trade ledger row count (len(trade_records(rows))), not the sum of declared `closed_n` — declared sums overstate because they include unexpanded rows.
- **Pooled per-class stats from trade_log.csv can differ sharply from declared values — report BOTH and note outlier inflation** (a mean can be pulled by one trade, e.g. PENNY +2.56% mean vs -0.30 median). Coverage fraction (rows with CSV rows / hub rows) is the honest headline; missing rows contribute declared n but zero actual evidence.
- **Claim-vs-ledger chips (HEADLINE OFF / WINRATE OFF) are advisory, not verdict-changing.** Cycle 40/41 added `row.headline_mismatch` (submitted mean/PF vs the row's own deduped ledger; tolerance 0.25 pp/trade and 0.10 PF) and `row.winrate_mismatch` (unit-normalised claim vs ledger rate; 5.0 pp). In the first published window 22/296 rows carried HEADLINE OFF and 1 carried WINRATE OFF, yet 11 of the flagged rows still held BEATS_BENCHMARK because `benchmark_vs_spy` recomputes from ledger trades. Report the chips as a reader-facing warning about OLD submitted numbers (whole HRV-* family, ET-06), and check the sign: some rows are flagged because the headline UNDERSTATES (PC-02, E1-MIMO). Do not flip a row's verdict on a chip alone.
- **A percentage field can hold a 0-1 FRACTION — derive every rate from the ledger, never trust the shipped number.** `evidence.winrate_pct` had no derivation at all: 190 of 227 rows with a computable ledger published nothing, 28 of the 124 claims were a fraction in a percent field (0.37 meaning 37%), and 5 contradicted the ledger outright (one published its GROSS rate 55.42% on a net row). Fix pattern: derive `winrate_pct` from the deduped nets in `reclassify_from_trades`, keep the submitted value as `winrate_claim_pct`, and for >0.5 pp disagreement store `headline_winrate_pct` + a `winrate_note` that names the unit when `claim <= 1.0 and derived >= 5`. Any helper that evaluates a falsifier on a rate (`_ledger_win_rate`) must read trades FIRST and fall back to a claim only when no ledger exists, or a fraction-unit claim can satisfy a "hit rate < 50%" kill switch the ledger fails.
- **A row's detail payload must contain every key the page's panel JS reads — missing keys render the word "undefined", not an error.** The clusters line printed "N entry dates for undefined trades ... t undefined" on every row because `detail` omitted `n` and `t` while `panel(d)` referenced them. Audit by extracting all `d.<key>` tokens from the panel function and diffing them against the payload dict's keys; add the missing ones (plus any row/evidence note the page should show, e.g. `leverage_note`).
- **`PLAN/tools/js_lint.py` needs a real node on PATH.** The bundled `WindowsApps\...\node.EXE` raises `PermissionError: [WinError 5]` when spawned from Python; run it with `C:\Program Files\nodejs` first on PATH or the gate reports rc1 for a reason that has nothing to do with the page.
- **A statistic's truth is proven by recomputing it from the raw data, never by agreement with a stored field** — a subagent (or a formula) can faithfully reproduce a stored `evidence.t` that is itself buggy (observed: stored ET-06 `t=-1.23` was a wrong-sign bug; the correct one-sample t on the trades was +7.73, matching `t_iid`). Before accepting any disputed t-stat/mean, recompute in the parent from `evidence.trades` (one-sample t = mean / (std/sqrt(n))) and sanity-check sign against the mean. Treat a child result that merely echoes the stored value as NO verification at all.
- **Running a broken upstream generator: patch a COPY in scratch, never the repo file** — when a generator has a latent bug (observed: `money_ready_picks_generator.py` referenced bare `symbol` → NameError), copy it to a scratch `run_generator_patched.py`, apply the minimal fix there, redirect `DATA_DIR`/outputs into scratch, and run from scratch so no repo file is touched. Report the latent upstream bug separately rather than committing a fix to the shared repo.
- The child-provided patch may not apply after context drift (regen changed line numbers). Apply the fallback with the `patch` tool on fresh reads instead of `git apply` — always re-read the target region right before editing.
- `references/mutual-fund-eval.md` — cross-checked mutual-fund evaluation intel (audit placeholder semantics, n≥30 gate, index-baseline hurdle, domicile/access and minimum barriers) used to set the MF tab's gates and thresholds.
- **An ELIMINATED row's falsifier cell must name the cause.** The generator's `apply_falsifiers` used to write the plain evaluation (`evaluated - not triggered`, `evaluated - PF 2.69 >= 0.80`) beside an ELIMINATED chip when the out-of-sample split or a withdrawn submission did the killing — the cell claims the row survived the test that killed it. Implemented fix: rewrite ELIMINATED+`evaluated` states to `evaluated - eliminated via <status_source>; <detail>`, leave `unparsed` untouched (the n>=100 kill-switch gate watches that prefix), and hard-fail in review `tools/publish_gate.py` section 4 any ELIMINATED row not starting with `TRIGGERED` / `evaluated - eliminated via` / `unparsed` (metric `eliminated_without_cause`). After every regen, recompute status vs `falsifier_state` across all rows; PASS-reading cells beside ELIMINATED chips are the signature.
- **Verify HTML page edits with row-scoped checks, not whole-file substring matching.** After remediating a table (removing rows, changing verdicts), a whole-file search for the old symbol/text matches the removal banner that names the symbols, embedded JSON data blobs, and footer notes — producing false positives that look like the edit didn't land. Instead, extract the actual `<tr>` rows from the target `<table>` and check the `<td><strong>` cells for the expected symbols. For verdict text, check the specific row's text, not the whole page. Observed: after clearing Tier 2 of 9 crypto/FOREX symbols, a substring check reported 5 "still present" — all were in the removal banner or embedded JSON, not in rendered table rows.
