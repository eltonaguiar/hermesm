---
name: findtorontoevents-audit-dashboard
description: Use when changing findtorontoevents.ca/audit UI or payload.
---

# findtorontoevents /audit dashboard

Repo: `C:/Users/zerou/findtorontoevents_repo` (remote `eltonaguiar/findtorontoevents_antigravity.ca`). The live page is `https://findtorontoevents.ca/audit/`, data at `.../audit/data/dashboard_data.json`. Hosting is 50webs FTP — there is no push-to-deploy for this page.

## Build path (critical)

- `audit_dashboard/template.html` is the source. `audit_trail/dashboard_generator.py::build_html()` reads it, injects/writes payload, and writes `audit_dashboard/index.html` — the file FTP publishes.
- Edit BOTH `template.html` and `index.html` with the identical change. `python audit_dashboard/check_template_sync.py` (exit 1 = drift) guards only a fixed element list, so a feature in `index.html` alone gets wiped by the next generator run.
- **There are TWO publishers, and the Pages site is served from the gh-pages BRANCH, not the artifact deploy.** Pages API reports `build_type: legacy` (source = branch `gh-pages`), so whatever the branch holds at deploy time is what is served, and a branch build wins over a concurrently-landing artifact build. The branch publisher is `.github/workflows/live_tracker.yml` (peaceiris action, `keep_files=false`), which runs on a schedule and **wipes every gh-pages path it does not explicitly copy** — so if it publishes only `dashboard/`, it deletes `/audit` (and anything else) every run. The artifact publisher is `.github/workflows/audit-dashboard.yml` (cron `10 */3 * * *`, `workflow_dispatch`, concurrency group `dashboard-publish`, `cancel-in-progress: false`); dispatch with `gh workflow run audit-dashboard.yml --ref main` and expect 30-115 min. A run queued behind another sits `pending`; GitHub keeps only the newest pending run per group, so re-dispatch if yours is cancelled before starting.
- The workflow commits the regenerated `index.html` back to main, so a hand-edited `index.html` must survive `build_html` (it does, because template carries the same edit).

## Validation clock: only a run that STARTS after your commit can prove your fix

`audit-dashboard.yml` has exactly two triggers — `schedule: 10 */3 * * *` and `workflow_dispatch`. There is **no
`push:` trigger**, so a template/payload edit cannot be validated by editing and watching: it waits for the next
three-hourly tick. Measured cost per attempt: tick → run start **12–20 min** in the normal case and **89 min** under
queue pressure, then a job of **63–125 min** (a 4 h 21 m run was observed). Budget most of a day for a fix that needs
two builds.

- **A fresh `generated_at` is not proof your commit was built.** The payload timestamp is written *during* the run, so
a run that checked out main before your commit produces a payload newer than your commit that cannot contain it. Check
`created_at`/`head_sha` of the run against your commit sha, not the payload's clock.
- **The queue is part of the clock.** `concurrency` is `dashboard-publish` with `cancel-in-progress: false`, so a run
queued behind a 2-hour job stays `pending`; GitHub keeps only the newest pending run per group. If a dispatch
vanishes, it was replaced as pending, not rejected — re-dispatch.
- Say `PENDING_VALIDATION` until a run whose `head_sha` is a descendant of your commit has completed **and** the live
page shows the new visible string. A green deploy proves the file shipped, not that the line rendered.

## Payload age oscillates between the deploy and the cron — one reading is not a freshness verdict

With `cron: 10 */3 * * *` there is **one producer per three hours**, the payload is written roughly 40 minutes into
the run, and the FTP deploy follows ~15 minutes later. So the live payload's age is not a fixed number:

| moment | age of `generated_at` |
|---|---|
| just after a deploy | **~15 min** (measured 15.2 min / 16.9 min on the two sidecars) |
| just before the next deploy | **3–4 h** — the interval plus the run |
| a reading that EXCEEDS the interval | the anomaly worth reporting |

Consequences for the answer you give:

- **Quote the payload's own provenance**: `generated_at`, `repo_sha`, and the run that produced that sha. "Stale"
  without them is not a measurement — the same file reads 15 min and 3 h 45 m within one cycle, both correctly.
- **A run still `in_progress` does not mean a stale page.** The parallel FTP deploy publishes per host as each push
  finishes, so the live JSON can carry this run's `generated_at` while the run sits at 55/62 steps. Fetch the
  payload before diagnosing a deploy.
- **The anomaly that matters is a late start, not a slow job.** An age past the interval traced to a slot that
  started **128 minutes** after its cron, inside a 63–125 min envelope — that is the finding; ordinary lag is not.
- **Verify the page discloses age, don't assume it.** The template computes its own line client-side
  (`'Data from ' + ageText + staleWarn + sourceBadge`); grep the live HTML for that expression. A payload field no
  one renders is the disclosure defect this page exists to avoid.

## Any step meant to veto the deploy must carry `if: always()`

The FTP deploy runs on `if: always() && steps.recording_stamps.outcome != 'failure'` — deliberately, so a failed
commit cannot leave `/audit` stale. The hole is one layer up: a step with **no** `if:` is auto-skipped the moment any
earlier step fails, and **`skipped` is not `failure`**, so `outcome != 'failure'` passes. Live evidence: `Commit
updated data` failed, both content guards (`Enforce strict JSON on audit data sidecars`, `Reject future
recording-time stamps`) were skipped, and the deploy started a minute later publishing data no guard had checked.

- Every step whose failure is supposed to stop the publish needs `if: always()` itself, so its `outcome` is
  `success`/`failure` and never `skipped`. Keep the deploy's `always()` — removing it re-creates the stale-page
  problem the 2026-04-27 comment documents.
- When reading the step list, treat `if=always()` on a *guard* as load-bearing, not noise; a guard without it is a
  comment describing a control rather than a control.
- Reading a run's steps: a step showing `conclusion: failure` while later steps report `in_progress` means the
  workflow is mid-deploy after a failed stage — read the step list in order before concluding what was published.

## A failing producer is usually a REFUSAL, not a timeout — read `##[error]`

`audit-dashboard` fails roughly a third of its runs (measured 9 of 30). That is not flaky infrastructure: the payload
builds, then a guard declines to publish it, and a refused run **does not push**, so `/audit` keeps serving the
previous payload while every step looks healthy. Diagnose in this order:

```
gh api "/repos/O/R/actions/workflows/audit-dashboard.yml/runs?status=failure&per_page=5"
gh api "/repos/O/R/actions/runs/<id>/jobs"        # the step whose conclusion == failure
gh run view <id> --repo O/R --log | grep -o '##\[error\].*'
```

- **The failing step is `Commit updated data`, not a generation step**, and `gh run view` renders every step as
  `UNKNOWN STEP`, so step names in that output are no signal — grep for `##[error]` instead. The real line was
  `REFUSING: '<strategy>' appears twice with different metrics -- not a duplicate` followed by
  `##[error]post-merge gate failed on attempt 2; refusing to push an unverified payload`.
- **The gate is right; the payload is wrong.** `tools/apply_dsr_probation_labels.py::dedupe_exact` collapses
  byte-identical rows and raises on a repeated `strategy` whose rows **disagree**, because that is two contradictory
  claims and dropping one would rewrite what the payload says. Treat "publish refused" as an upstream data defect,
  never as a gate to relax.
- **Do not accept a peer or corpus attribution for this failure without the step name.** The same estate describes
  these runs as "532 timeout lines, 139 installs"; timeouts and install failures produce `cancelled`/`failure` at a
  *different* step and a different error shape. The step + `##[error]` pair is the only attribution that holds.
- **A refusal that names only the subject is undiagnosable — fix the message before the cause.** The payload is never
  written, so the two rows cannot be inspected afterwards, and that is why a one-third failure rate can survive
  unnoticed. Dump the differing fields to stderr *before* raising, keeping the raise intact:

  ```python
  prev = first[name]
  differing = {k: (prev.get(k), row.get(k)) for k in set(prev) | set(row) if prev.get(k) != row.get(k)}
  print("CONFLICT %r: %d differing field(s):\n%s" % (name, len(differing),
        json.dumps(differing, indent=2, default=str)), file=sys.stderr)
  raise ValueError("%r appears twice with different metrics -- not a duplicate" % (name,))
  ```

  Test it by importing the module and calling the helper with two synthetic rows that share a name (must print the
  diff and still raise) and one exact duplicate (must still collapse). Behaviour unchanged, defect observable.
- **Two components disagree about whether a duplicate name is an error.** `dashboard_generator.py::_load_dsr_audit()`
  builds `{s["strategy"]: ... for s in strategies}` — a dict comprehension that silently keeps the **last** row —
  while the gate refuses. When a loader and a gate disagree, the refusal is the honest one; grep for the
  comprehension before concluding "downstream already handles duplicates".
- **Eliminate producers by reading, not by guessing.** Before naming a writer, check each candidate: a row loop keyed
  by a dict (`by_strat[strategy].append(...)`) cannot emit duplicates; `read_previous_audit` may carry only counts,
  not rows; a generator that only reads the payload cannot append to it. Landing a blind rename to "fix" a duplicate
  is how a page-critical path breaks — the corrected message is what makes the real writer identifiable next run.

## The deploy and the sync are where the minutes go — measure counts, then shorten them by shape

Two steps dominate this workflow's 54–120 min runtime, and neither is fixed by trimming cadence.

**`Deploy to all 3 FTP sites` (36.4 min).** Parse the step's log for `STOR` records rather than trusting the byte total:
**9,167 STORs / 485.4 MB / 9,166 distinct paths** per run, of which **7,961 files sat inside 460 `run_<timestamp>` research
dirs** re-sent every run — **87 % of the transfer count** for content nothing can have changed. Per-file latency, not
bandwidth, is what makes the deploy long.

- Skip the `STOR` when the remote already holds the same bytes — but only where the path is **immutable**
  (`run_<ts>` dirs, frozen snapshots). `ftp.size()` before the upload, return early on a size match, fall through to the old
  behaviour when the server exposes no `SIZE`/`MLST`.
- **Never apply a size-equality skip to a mutable surface.** `dashboard_data.json`, `dashboard_payload.json` and the templates
  are rewritten; two versions can share a byte length, and the page then serves a stale file. Speed bought with silent
  wrongness is the trade this page exists to prevent.
- Give it an env kill switch (`SKIP_IMMUTABLE_RESEND=0`) and print the skipped count in the deploy summary, so the next run
  measures the saving instead of asserting it.

**`Full MySQL sync (all sources)` (12–17 of the ~54 min).** `sync_to_mysql()` issued one `cursor.execute(INSERT …)` per row —
up to 500 snapshots + 2,000 trades + 100 metrics = **~2,600 round trips to a remote host per run**, each wrapped in
`except Exception: continue`.

- Send `executemany` in ~250-row chunks, and on a chunk-level failure retry that chunk **row by row** so the old per-row
  tolerance survives — one malformed pick must not discard 249 good ones.
- Count and print rejected rows; a bare `continue` makes every row fail invisibly while the counter stays at its default.
- Leave local SQLite writers alone: no network, so batching buys nothing and adds risk.
- **A reserved word makes the whole sync a permanent zero** — see the DDL note in `gha-review-corpus`
  (`references/logs-and-run-dating.md`): MySQL 8 reserves `SYSTEM`, unquoted it is a parse error, and the table is never
  created. Fix that before measuring the sync, or the batching PR looks like a no-op.

## Adding a new page (audit4-style): own URL, own deploy workflow, self-contained file

The audit family is a set of sibling pages, each with its own path and its own publisher. Adding one is a
four-part change, and the parts are independent of the main dashboard generator:

1. **Page** at `audit_dashboard/<name>.html`. Keep it **self-contained** — embed its data in
   `<script type="application/json">` rather than fetching a sidecar. A new page has no generator to keep a
   sidecar in sync, so a fetch path is a permanent drift source and one more file to forget in the upload list.
2. **Workflow** `.github/workflows/<name>-page.yml`, triggered by `workflow_dispatch` + `push` on the page and
   its own workflow file. Upload with the FTP secrets the estate already uses (`FTP_SERVER_50WEBS`,
   `FTP_USERNAME_50WEBS`, `FTP_PASSWORD_50WEBS`), `cwd("findtorontoevents.ca")`, `mkd(<name>)` in a
   `try/except ftplib.error_perm`, then `STOR index.html`. That is the shape `audit3-evidence.yml` uses to serve
   `/audit3/`.
3. **Pre-publish guard step** in that workflow: fail on an empty file, on any of a handful of content markers,
   and on a raw `inf`/`NaN` in the HTML. Those guards are not ceremony — an unformatted `float('inf')` from a
   tiny-n cell renders as the literal string `inf` in a headline number and reads as a real statistic. When a
   value is an artifact, exclude it from the comparison and say so in prose; never print it and never silently
   drop the row.
4. **Post-deploy verification step** in the workflow (curl until 200, grep the title marker) **and** an
   independent check of your own — the workflow's own green step only proves the upload returned 2xx.

- **Pin every action at or above the fleet floor.** `actions/checkout@v4` is below it; the failure does not
  appear in your workflow's run but in the `actionlint` job as `tests/test_action_pin_baseline.py::
  test_no_workflow_pins_a_tracked_action_below_its_floor`, and reads as "workflow action pins below the fleet
  floor: <your file> pins actions/checkout@v4 (floor v7)". Use `actions/checkout@v7` and re-check that job.
- **Do not put an hourly artifact and a frozen record on one page.** A page whose top half regenerates on a
  cron and whose bottom half must not is a page nobody can cite. Give the frozen record (a backtest round, a
  post-mortem) its own page, and keep the live numbers on the dashboard that owns them.
- **Fetch the live page with a browser User-Agent when verifying programmatically** (see the 412 pitfall in
  *Auditing the live surfaces* below): a bare Python/urllib request to a fresh path can answer
  `412` with a ~20-byte body while the page is perfectly deployed. Assert the byte size and a content marker,
  not the status code alone.
- **Reproduce the whole file from a builder script, not by hand.** A page carrying dozens of computed numbers
  is regenerated from the same JSON the backtests produced, so the numbers cannot be transcribed wrong. Keep the
  builder next to the harness that made the data.
- **Build the page from a plain template with `%%TOKEN%%` placeholders, not an f-string.** A page of this size
  carries inline CSS and JS full of `{}`; in an f-string every brace has to be doubled, and one missed brace in
  an injected `<script>` turns into a `SyntaxError` in the *builder* rather than a visible error. Keep the head
  + style as a template file, generate only the body fragments, and `.replace("%%TOKEN%%", value)` them in;
  assert afterwards that no `%%` is left in the output.
- **Adding dark mode is a tokenisation job first, a media query second.** The light palette lives in `:root`
  CSS variables, but layouts always carry hardcoded light hex values (card fill, table rules, code chips, track
  and bar colours). Grep the page for `#` hex values and move every one into a variable before writing any dark
  rules, or half the page stays white in dark mode. Default to `@media (prefers-color-scheme: dark)` scoped to
  `html:not([data-theme="light"])` and let an explicit `html[data-theme="dark"|"light"]` override the media
  query; a masthead toggle that sets `data-theme` and stores it in `localStorage` gives a persisted choice with
  no flash of the wrong theme. Set `color-scheme: light|dark` beside the tokens so form controls follow.
  Verify both schemes headlessly: Playwright `browser.new_context(color_scheme="dark")`, then assert
  `getComputedStyle(document.body).backgroundColor` and click the toggle to confirm `data-theme` flips and the
  computed background changes.
- **Check horizontal overflow after adding tables, and fix it at the grid.** The usual cause is a
  `display:grid` card holding a `white-space:nowrap` table — the grid item refuses to shrink. Measure
  `document.documentElement.scrollWidth > clientWidth`, find the offender with
  `getBoundingClientRect().right > clientWidth`, then set `min-width:0` on the grid children and
  `white-space:normal` (plus `word-break:break-word`) on the wrapping table's cells. Wide multi-column tables
  that must not wrap go inside an `overflow-x:auto` wrapper instead.
- **Cross-check the class list against the sibling surfaces, from their JSON not their HTML.** `/audit`,
  `/audit2` and `/audit3` each carry their own class buckets and they do not agree: the money-prepared verdict
  declares all 10 canonical classes (some at n=0), while the audit3 ledger scores only 7. A per-class coverage
  matrix built from `money_ready_verdict.json` + `audit3_ledger.json` + the surface truth JSON is the honest way
  to show "which classes each surface actually covers"; a class the sibling has no bucket for must be called
  out, not silently blanked. Treat a n=0 class as a placeholder, never as a passing class.
- **Check the workflow's pre-publish markers before changing the page's structure.** The guard greps literal
  strings (`'The Challenger Ledger'`, `'0 proven'`, and an embedded-data marker). A rewrite that drops the
  embedded JSON block or renames a heading makes the deploy fail with `::error::missing marker: <X>` while the
  page itself is fine — the run that fails is the one on the merge commit. Edit the guard in the same PR
  (replace the obsolete marker with a structural assertion such as `grep -q '<table'`) and run the guard's grep
  lines against the built file locally before pushing.
- **Keep the builder and its inputs out of the Hermes cache scratch dir.** Scratch entries idle for ~24 h are
  pruned (inputs gone, builder raises `FileNotFoundError`), so a page regenerated from scratch JSON cannot be
  rebuilt the next day. Put the builder and its source JSON under a durable path (`C:/Users/zerou/diag/` or
  the repo) from the start; if the inputs are already gone, read the current page from main and patch the
  generated HTML directly rather than hand-reconstructing the data.
- **Refresh an already-shipped static page with marker blocks, not a full rewrite.** When the page is hand-written
  around generated numbers, wrap each generated region in `<!-- NAME:START -->…<!-- NAME:END -->` comments and have
  the builder replace only what sits between them — a builder that re-emits the whole file loses peer edits and every
  hand-written section. Insert the markers once at an anchor line (after the stamp div, before `<footer>`), make the
  builder idempotent (two consecutive runs must give the same sha256), and run the deploy workflow's own guard greps
  on the built file before pushing. Keep any external input (tracker-sheet rows, task-board items) as a committed JSON
  snapshot under `audit_dashboard/data/` carrying its `as_of` and source URL — the builder then runs on a CI runner
  with no Sheets access, and snapshot age is visible as drift. Run `tools/<builder>.py --check` from a test file so
  CI re-verifies the committed page and JSON still match the inputs. **A push to main that touches the page path
  triggers its deploy workflow, so "PR only, no deploy" means open the PR and do not merge it.**
- **Bake the anti-slop checklist into the builder's QA, not into prose.** The 15-rule public-page checklist
  (canonical taxonomy only, claims table, honest-denominator masthead, exploratory vs preregistered labels plus
  burned-window note, dated corrections log, falsifiers, replication column naming agents, reproduce commands +
  raw JSON links, "what this page is not" + per-source freshness, units+n per metric table, data dictionary in
  the shipped JSON) and the build-side enforcement recipe live in
  `trading-strategy-audit/references/public-audit-page-anti-slop.md`. The builder exits non-zero when QA finds a
  banned adjective, a raw verdict word in a generated block, a metric table whose `<th>` lacks `n` or a unit, a
  claim with an unknown `source_file`, or a non-finite float; a pytest calls `tools/<builder>.py --check` so CI
  re-verifies the committed page and data. Raw ledger verdicts stay only in a `raw_verdict` field; quoted gate
  text gets the same display transform (raw `KILL` becomes `KILLED`) because QA scans quotes too. Falsifiers are
  parsed from the page's own section rather than retyped, and the page must stay byte-identical on a second run.
- **Patch the page on top of raw main, never on top of a stale scratch copy.** Other seats merge edits to the
  same file while you work (peer wording fixes, guard changes), and your scratch copy predates them. Compare
  byte sizes (raw main vs scratch vs live) and re-apply your change to a fresh
  `https://raw.githubusercontent.com/<org>/<repo>/main/<path>` download before opening the PR; confirm a
  distinctive string from the peer's merged fix is still present in your output. Landing the scratch copy
  wholesale silently reverts their work and the diff looks clean.
- **Pushing files through the API: pass large content with `--input`, never `-f content=…`.** A page-sized
  HTML body on the command line dies with `WinError 206: The filename or extension is too long`. Write
  `{"content": ..., "encoding": "utf-8"}` to a JSON file and call
  `gh api repos/O/R/git/blobs --input file.json`, and likewise `trees` / `commits` / `refs --input`; the PR
  body goes through `--body-file` for the same reason.
- **A pre-registered ranking test is the honest way to upgrade a "no prediction yet" class.** Write the
  prereg doc (universe, rule, cost, IS/OOS split, gates) before computing any return, keep the harness
  stdlib-only with a cached bar directory, and put the verdict ribbon beside the existing screening table.
  Mutual-fund NAVs come from the same keyless Yahoo chart endpoint as equities
  (`range=11y&interval=1d`, use `indicators.adjclose[0].adjclose` when present, else `quote[0].close`); a
  monthly test with ~23 OOS months is under-powered by construction — report NOT PROVEN with the bootstrap
  CI and the hit rate, never suppress it.
- **State honest denominators and name the bar the page tests.** `0 proven · 0 money-ready` beside a 10-class
  table reads as "0/10 challenged" when only 6 were: write `0 of 6 challenged classes have a surviving
  challenger · 4 never challenged`. Print the page's own admission tests (`PF > 1.2`, bootstrap 95 % CI on
  the OOS mean excluding zero, `n ≥ 100`) separately from the repo gate thresholds (`DSR ≥ 0.95`, `PBO ≤ 0.20`,
  `PF ≥ 1.30`, `n ≥ 100`, `MDD ≤ 0.35`) and say no candidate passes either — peers audit the served bytes and
  will flag one bar quoted as the other. Stamp each table with its source file and `generated_at`, and when a
  COMS note quotes a number, cite the same file + timestamp the page renders (a newer sidecar is a snapshot
  difference, not a page error).

## Per-class stats for the "never challenged" classes — read the sidecars, name the file

When asked to "pull stats" for a class the page lists as never challenged (BOND, MEME/MEMECOIN, PENNY_STOCK) or
any row of the all-classes table, the numbers live in several sidecars that **disagree with each other** because
they count different populations and windows (BOND read n=37 in `audit3_ledger`, n=43 in `intrabar_truth_by_class`,
n=16 in `strategy_perf_by_class`, n_closed=32 in `top_edges_per_class`). Quote the source file + `generated_at` +
n with every number and never average them or print one as "the" n.

- Files and their fields (all `audit_dashboard/data/`, read from raw main): `intrabar_truth_by_class.json` (per-class
  n/wr/pf/verdict/day_concentration — has BOND and MEMECOIN, no PENNY_STOCK), `money_ready_verdict.json`
  (verdict + intrabar_truth + legacy daily divergence), `strategy_perf_by_class.json` (`by_class[CLASS]` cells:
  strategy, n, wins, losses, win_rate_pct, profit_factor, avg_pnl_pct, total_pnl_pct — raw `at_pick_outcomes`, not
  edge-proven), `top_edges_per_class.json` (n_closed, n_cells_evaluated, proven lists — **a class with no entry is
  absent, not zero**), `audit_surface_truth.json` (per-class verdict/n_resolved), `audit3_ledger.json`
  (`classes[]` = only 7 buckets; no MEME / PENNY_STOCK / MUTUAL_FUND; `selection_alpha.by_class` = alpha vs hold),
  `reports/forward_observations.jsonl` + `alpha_engine/data/active_picks.json` (live rows carry `asset_class`; often
  empty for these classes).
- Dedicated legacy backtests sit beside the sidecars (`bond_connors_rsi2_backtest.json`, `bond_hyg_lqd_v1.json`,
  `bond_tlt_ief*.json`, `bond_duration_rotation_backtest.json`, `cheap_stock_momentum_backtest.json` for
  CHEAP_STOCKS band $2-$12). Mark them unvalidated (no OOS split, pre-intrabar) and check their `generated_at`.
- Discover files rather than guess: list the directory with the contents API
  (`api.github.com/repos/<org>/<repo>/contents/audit_dashboard/data?ref=main`) and grep names for the class keyword.
  `dashboard_data.json` is NOT committed; the only repo copy is the stale `dashboard_data.snapshot-*.json`.
- Reading recipe and the measured per-class values: `references/class-stats-sources.md`.

## Verify on the live page

1. Fetch `data/dashboard_data.json` and recompute the number you display — never trust a remembered value (headline coverage moved 60.33% -> 60.61% within 24h).
2. Load the page in a real browser and read the DOM; `curl` alone cannot prove rendering.
3. Fast local loop: copy `index.html` + `data/dashboard_data.json` (plus the sibling `*.js`) into a scratch dir, `python -m http.server`, and check the DOM there. Missing sidecar JSON 404s do not block `renderSummary()`.
4. **Read payload provenance with a Range request, not a 29 MB download.** When you only need to know *which* build the live page serves, ask for the first ~500 bytes — `generated_at` and `repo_sha` sit at the top of the object:

   ```
   curl -s -H 'Range: bytes=0-500' -H 'Cache-Control: no-cache' \
     "https://findtorontoevents.ca/audit/data/dashboard_data.json?cb=$(date +%s)"
   ```

   Returns `206` with `{"generated_at": "…", "metadata": {"repo_sha": "…", …}}` in under a second and a few hundred bytes; the same call against `money_ready_verdict.json` dates the second sidecar. Keep the cache-buster — without it a CDN copy answers with an older payload and the freshness number is fiction. Compare `repo_sha` to `main` before saying anything about staleness.

5. **Count DOM nodes, then screenshot — a 200 and a rendered layout are different claims.** On a static page this
   is three assertions in one headless pass: the element counts you expect (`document.querySelectorAll('.card')`,
   rows, dumbbells), `scrollWidth <= clientWidth` (horizontal overflow is the usual casualty of a wide table), and
   `document.title`. Python 3.14 on this host has Playwright, so no server is needed for a local file:
   `pg.goto("file:///…/page.html")` works and keeps the page offline-checkable before it is ever deployed.
6. **A clipped screenshot needs `full_page=True`.** `page.screenshot(path=…, clip={…})` fails with
   `Clipped area is either empty or outside the resulting image` whenever the clip starts below the viewport, so
   measure the element's `bounding_box()` and pass `full_page=True` with it. Read the resulting PNG with a vision
   check rather than assuming the layout is fine: the classes that break (a ribbon not rendering, an `inf` in a
   large numeral) are invisible to node counts.

## A class renders empty: check the source registry, not "supply"

The dashboard does NOT glob a directory. `dashboard_generator.py` holds an explicit registry of
`(label, path, class_override)` tuples (search for `bond_scanner`); a picks file that is not in that
registry is never ingested, however fresh it is. So "class X is empty because nothing emits it" is
the *second* hypothesis, not the first.

Trace it in two cheap steps, no API needed (`scripts/trace_pick_sources.py` does both and exits 1 on
any orphaned writer):

1. What does the producer commit? `grep -n 'git add' .github/workflows/<file>.yml` for each workflow
   that touches the class, collecting every `.json` path it writes.
2. Is each path registered? `grep -c '<basename>.json' audit_trail/dashboard_generator.py` — `0` means
   orphaned.

Measured on the financial estate: of 151 pick/scanner workflows, **47 write a registered path, 70 write
JSON the dashboard never reads**, 34 have no explicit output path in the YAML. The 70 are the
"modify the approach" list; a subset are outright broken:

- `alpha-engine-etf.yml` commits three files. `etf_sector_picks.json` and `etf_decay_picks.json` are
  registered; `active_picks_etf.json` was **not** — it held 11 fresh rows and zero readers, so ETF
  rendered empty while the README attributed the emptiness to a supply gap. The supply existed with no
  reader. Fix is one tuple mirroring BOND's, no class override when picks already carry `asset_class` —
  but **first prove the rows are absent, not merely unregistered.** Count the `(symbol, strategy)` pairs
  the new path would add *inside the live payload*: a file can be missing from the registry while its rows
  still arrive through a separate aggregator. Measured: an ETF file's 11 pairs were **9 of 11 already
  present** as `<class>_all_strategies` rows, so the tuple would have double-counted the board instead of
  filling it, and the class was not empty at all (2 active, 44 raw). Land a registry tuple only with a
  before/after row-count delta per class as proof; "the class looked empty" is not a measurement.
- The surrounding registry comments document the identical earlier fix for BOND ("this registry entry
  lets dashboard_generator ingest it ... wiring gap was blocking volume ramp"). **Read the neighbouring
  comments before theorising** — a fixed instance of the same class is often two lines away.
- Check the class overrides of the entries you copy. `non_crypto_agent/data/etf_picks.json` is
  registered with an explicit `EQUITY` class, so ETF picks land in EQUITY subtotals; a filename is not
  the class.

**Acceptance test: a registered source is not proof of ingested rows.** After landing, dispatch
`audit-dashboard.yml` and grep the produced `dashboard_data.json` for the class. Until an actual row
appears, the fix is unverified.

## A class can also be empty because its DB account cannot log in — `1045` names the grant target

The registry is the first hypothesis; **credentials and grants are the second**, and they produce the identical symptom: a
class with zero rows while its producer reports success and "degrades silently".

- **Run the estate's own probe instead of inferring** (`ops-db-egress-probe.yml`). It prints
  `user=… host=… schema=… password_present=True` then `LOGIN: OK` / `LOGIN: FAIL` — one dispatch settles it.
- **`1045 (28000): Access denied for user '<user>'@'<ip>'` names the exact host a `GRANT` must include.** Read it as a
  grant statement, not as networking or a wrong password: `using password: YES` *with* `password_present=True` rules the
  password out, and the IP is the value the server matched against.
- **Compare against a working account from the same minute.** A healthy one reports
  `CURRENT_USER() = <user>@%` (wildcard grant). Same server, same runner, adjacent runs, and only the account differs —
  that is what proves the difference is the grant rather than egress.
- **Give the fix as SQL and keep your hands off it:** `GRANT SELECT ON <db>.* TO '<user>'@'%'` matching how the working
  account is provisioned, or the runner's egress address if a wildcard is unacceptable. Nothing in the repository can
  grant it, so do not ship a "fix" you cannot validate.
- **Quantify the blast radius from the payload, not the module name.** Count rows by `asset_class` across
  `picks.active`, `picks.active_raw` and `picks.recent_closed`. Zero in all three (or a couple of pre-gate rows only) is an
  entire asset family contributing nothing to the page — a much stronger statement than "one module errors".
- **A dispatch-only probe is why this survives for weeks.** Propose a scheduled per-user sweep, but wiring it needs the
  per-user secrets plus a decision about which databases the runners are allowed to reach: an operator call, reported as
  such, not a maintenance edit.

## Two counts of the same quantity — check every pair before quoting either

The payload publishes one quantity on several surfaces and they disagree. Measured on a single 29 MB payload: `summary.total_active_picks` **16** against
`sum(performance.by_asset_class[*].active)` **218**; four different closed totals (15,808 / 8,917 / 3,500 / 5,511);
and per-class `by_asset_class.closed` from **197x below** the ledger row count (ETF 3 vs 593) to **0.3x above** it
(CRYPTO 5,440 vs 1,896). Full tables, the reasoning that rules out "filtered subset", and the retracted conclusion
they produced: `references/payload-population-invariants.md`.

- **A derived field is not ground truth.** A per-class block carries the class name, which makes it read as *the*
  figure for that class; the ledger rows are the evidence. A "FOREX is broken — 55 closed, 1 win, PF 0.05" conclusion
  drawn from `by_asset_class` was contradicted by the 165 FOREX rows in `recent_closed` (30.9 % WR, −0.05 % mean), so
  the "broken signal path" was an artefact of the population, not of the strategy.
- **CRYPTO running opposite is what makes it decidable.** If every class had the table below the ledger, the table
  would be a filtered subset. One class above rules that out: the two fields count different windows, so neither is a
  subset of the other and neither can be derived from the other. Say "two unlabelled counts", not "the summary is
  slightly off".
- **Never compare two classes across surfaces.** The page renders the summary card, the class table and the row ledger
  together; a class-to-class ranking drawn from one of them compares unstated subsets. Quote the surface with every
  number you take from it, and prefer the rows.
- **Run the invariant check before reporting any payload statistic:**
  `python3 scripts/check_payload_invariants.py --payload dashboard_data.json` (ships with this skill; `--self-test`
  proves it). It separates **HARD** (two counts of the same thing — fails, and is a defect) from **SOFT**
  (per-class population differences — reported, exit 0, because which population is canonical is the generator's
  call). Adding a check to the SOFT list without a reason in the report is how the disagreement becomes invisible.
- **Do not wire it into a per-push CI gate.** It needs the live 29 MB payload; a fetch failure there is
  indistinguishable from a clean payload, which is the "cannot fail" shape. Either run it on a schedule with a
  tri-state outcome (pass / fail / **unverified because the fetch failed**) or have the producer publish the
  `summary` + `performance` blocks into the repo so the check reads them cheaply.

## Measure the funnel from the payload, not from the workflow names

To answer "are these emitters producing anything the page shows", read the published
`dashboard_data.json` and count its own arrays — no workflow YAML, no API:

```
picks.active_raw   every candidate the emitters produced
picks.active       what the page renders
```

Split the raw pool by `_auto_expired` **before** talking about quality gates. Measured on one payload:
**4,829 raw -> 3,451 `_auto_expired` (71.5 %) -> 1,378 live -> 14 shown.** The 71.5 % are not gate
rejections; calling them that overstates the gate's strictness by an order of magnitude.

- **A flag can mean different things in the two arrays.** `_gate_passed` was present-but-false on every
  raw row and truthy on 10 of the 14 displayed ones — in `active_raw`, presence is schema, not verdict.
  Check both arrays before reading any boolean as a reason.
- **A mostly-below-gate display is a documented floor, not a leak.** When most *displayed* picks carry
  `_gate_passed=false` + `_below_gate=true` + `_visibility_floor="per_class"`, they were surfaced by
  `dashboard_generator._apply_per_class_visibility_floor` (grep that name). Its docstring gives the reason —
  the admission gates zeroed entire asset classes (CRYPTO/FOREX/COMMODITY/FUTURES each published 0) and
  operators need per-class coverage — and the policy is: top-scoring **pre-gate** candidates only, default
  `2` per class, kill switch `PER_CLASS_ACTIVE_FLOOR=0` (count via `PER_CLASS_ACTIVE_FLOOR_N`). It "does not
  relax any gate", so do not report it as a gate regression; the finding is whether the UI distinguishes them.
- **Count how many rows carry an explicit reason at all.** Measured: **170 of 4,829 (3.5 %)** carried any
  of `_below_gate` / `_visibility_floor` / `_hf_quality_gate_reason` / `_emitter_registry_gate` /
  `_smart_reject_reasons`. The rest are unexplained, so "why is this pick not on the board" cannot be
  answered from the artifact — that absence is the finding, and it is a one-line computation.
- **Per-source expiry separates a broken emitter from a strict gate.** A source at 99-100 % expired is
  emitting dead rows (or stamping expiry wrongly) and contributes nothing live; a source at 0 % expired
  and 0 % shown is a genuine gate rejection. Measured both in one payload: the largest emitter — 52 % of
  all candidate volume — was 99.4 % expired with 16 live rows, while two others were 0 % expired and
  100 % unshown.
- **Check `age_hours` max on the live set.** Measured max 6,349.6 h (264 days) on a row the payload calls
  live: a missing expiry path, not a formatting nit.
- **Quote the payload size beside the counts.** A 29.6 MB artifact (1.27 MB gzipped — the server compresses, so
  the uncompressed number is not the browser cost) is the argument for pruning expired candidates from
  `active_raw`; that pruning now ships as `_bound_active_raw()`, see "Bound the raw pool" below.

This is a measurement of the artifact, not a verdict on profitability. Whether the surviving rows earn
capital is a separate question the payload cannot answer.

## Bound the raw pool; audit consumers before touching a key

`picks.active_raw` is a **deliberate** pre-expiry, pre-gate snapshot (`collect_all_picks()` captures it before
the staleness pass so picks that pass will drop — ETF/BOND via `NON_CRYPTO_MAX_AGE` — still reach the Show All
Picks toggle). The trap is that a deliberate snapshot with **no bound** inherits every row the source files
still carry: one live payload held 4,897 raw rows, 3,561 of them `expired`, the oldest 283 days back, while
`picks.active` held 9. A field named "active" that is 73 % dead rows misleads every consumer that trusts it.

Two shipped helpers in `audit_trail/dashboard_generator.py` fix the two defects; extend them rather than
rewriting the snapshot:

- `_bound_active_raw(rows, max_age_days=None, now=None)` — non-terminal rows kept at **any** age (that is the
diagnostic value), terminal rows (`expired/closed/tp_hit/sl_hit/won/lost/cancelled/canceled`, case-insensitive)
  kept only inside the window, **undated rows kept** (silently hiding a pick is worse than carrying one stale
  row). Default 30 days, `ACTIVE_RAW_MAX_AGE_DAYS` overrides, invalid/≤0 falls back to the default.
- `_disambiguate_pick_ids(rows)` — `id` is a lifecycle key minted per system, so distinct rows can share one
  (`copy_pm_comtruise::ETHUSDT::…` under both `copy_trader_polymarket` and `polymarket_whale_tracker`). Colliding
  ids become `<id>::<source_system>` (ordinal `…#2` if the same system collides), the original is kept on
  `id_original`, and already-unique ids are untouched. Apply it to the raw pool — the dicts are shared with
  `picks.active`, so both are covered without a second pass.

**Before changing any key the UI looks rows up by, grep the template for how it resolves them.** Duplicate ids
were not cosmetic: the Analyze control renders `data-pick-id="${p.id || …}"` and resolves the click with
`_renderedPicks.find(p => (p.id || …) === pickId)` — `find()` returns the **first** match, so analyzing a
duplicated row inspected a different pick. Conversely the localStorage dedupe tracker tolerates a changed id
because it keys on the string it just wrote. Same class of check as the render-vs-publish test: read the
consumer, then decide.

Measure both changes against the **live** payload through the shipped functions (they are pure, so import and
call them on the fetched JSON) — bounding took 4,897 → 1,558 rows (1,321 open + 222 recent-expired), and
bounding+disambiguation left 1,558 rows / 1,558 distinct ids with 787 rewritten. Both take effect on the next
payload regeneration, not on the JSON currently served; say so.

## Count the fetches, not just the bytes

Payload size is only half the browser cost; the other half is how many times the page asks for it. Measured on the live
page: **five** resource entries for `dashboard_data.json`, each 1,237 KB transfer / 28,202 KB decoded, starting at
395 / 440 / 441 / 441 / 1,745 ms, heap 120 MB — roughly **141 MB of JSON parsed per visit**. The server already gzipped
(28,878,457 → 1,266,127 bytes), so transfer was never the problem.

Cause is always caching deliberately defeated. Two call sites in `template.html`:

```js
fetch('data/dashboard_data.json?' + Date.now())                               // unique URL every call
await fetch('data/dashboard_data.json?' + Date.now(), { cache: 'no-store' })  // forbids reuse outright
```

With those, `Cache-Control: public, max-age=300, must-revalidate` can never apply, so every consumer — and every reload —
pays for the whole document again. Fix with one single-flight loader both sites share:

```js
function loadAuditDashboardData() {
  if (!window.__auditDDPromise) {
    window.__auditDDPromise = fetch('data/dashboard_data.json')
      .then(function (r) { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); });
    window.__auditDDPromise.catch(function () { window.__auditDDPromise = null; });  // retry after a failure
  }
  return window.__auditDDPromise;
}
```

The reset-on-failure is load-bearing: without it one transient error pins the rejected promise and the page can never
recover. Keep `loadExternalDashboardDataIfFresher`'s embedded-payload fallback and its `setAuditDataSource` reporting
intact; staleness stays bounded by `max-age=300`, and the page already compares `generated_at`.

Measure it in the page, not from the code:

```js
performance.getEntriesByType('resource')
  .filter(e => e.name.indexOf('dashboard_data') >= 0)
  .map(e => ({start: Math.round(e.startTime), dur: Math.round(e.duration),
              transferKB: Math.round(e.transferSize/1024), decodedKB: Math.round(e.decodedBodySize/1024)}))
```

- **A harness `Runtime.evaluate` timeout is not proof the page is broken.** While the main thread parses tens of
  megabytes, CDP evaluation times out at its 5 s default. Wait in a loop and retry a trivial `document.title` before
  declaring the page hung — the page answered on the first retry every time.
- **Compare `transferSize` with `decodedBodySize` before blaming the network.** A 22:1 ratio means compression is fine
  and the cost is parse/memory; the fix then belongs in the page, not in the server config.
- Validation after a regen is one number: resource entries for `dashboard_data.json` on a fresh load must be **1**. A
  merged loader that still yields five means the template did not reach the page — check the run's `head_sha`, not the
  payload clock.

**A merged loader is not the last consumer — re-measure, then chase each remaining entry by its initiator.** After the
single-flight loader shipped, the live page reported **2** entries, not 1. The extra one was
`data/dashboard_data.json?_=<ms>`, 1,106 KB, 1,533 ms — while the page's own HTML contained exactly one literal fetch,
so it had to come from a sibling script. It did: `dashboard_freshness.js` keeps a **registry of tracked sources** and
fetches each through `fetch(url + '?_=' + Date.now(), { cache: 'no-store' })`, including `data/dashboard_data.json`,
which it reads only for `generated_at`. A freshness banner re-downloading the 28 MB payload to read one timestamp is the
same defect one layer out.

- Delegate that source to the shared promise rather than re-fetching it:
  `if (typeof window.loadAuditDashboardData === 'function' && /(?:^|\/)data\/dashboard_data\.json$/.test(url)) return
  window.loadAuditDashboardData();` — leave every other source on its own timeout + `no-store` fetch, which is right for
  small files that change independently.
- Find leftover consumers with `initiatorType` in the resource timing, then grep the deployed `<script src>` files: a
  search of the inline HTML alone misses them (there was exactly one inline fetch and two real ones).
- Quote the whole set per step, not just the count: 5 entries / ~141 MB parsed / 120 MB heap → 2 entries / 40.7 MB /
  48.9 MB heap, DOMContentLoaded 601 ms, load 676 ms. The target is 1 entry / ~29 MB.

## Auditing the live surfaces against the repo (top picks, verdicts, forward clock)

The three surfaces are `/audit/` (picks + summary), `/audit2/` (candidate/methodology library) and `/audit3/`
(kill tribunal). **/audit2 and /audit3 render almost everything client-side**: a web extract shows section
headings with `—` placeholders, so extract the JSON they fetch instead of the HTML:
`/audit/data/{dashboard_data,audit3_ledger,audit2_forward,audit2_pods}.json`.

- **Send a browser User-Agent when fetching programmatically.** Python `urllib` with its default UA gets
  `HTTP 412 Precondition Failed` on every one of those JSON endpoints; curl's default UA is accepted. Add
  `-A 'Mozilla/5.0 …'` (or a UA header in code) and **check the downloaded byte size**, not just the status
  code — a 200 with an empty body is the failure shape this server produces for a rejected client.
- **Never read main through the local checkout's `git show origin/main:<path>` when checking page parity.**
  The local ref lags: it can return an old 22 KB page while main actually holds the 29 KB one and the live bytes
  match main. Read `https://raw.githubusercontent.com/<org>/<repo>/main/<path>` (or the contents API) and compare
  against the fetched live body; `git show` is only useful for archaeology.
- **Measure how far the checkout is from the deployment before trusting any source-level claim.** The payload's
  `metadata.repo_sha` is the deployed commit; compare it to local `origin/main`:
  `git merge-base --is-ancestor origin/main <sha> && git rev-list --count origin/main..<sha>`. A checkout can be
  thousands of commits behind (measured 4,179), so code read locally may not be the code serving the page.
- **`dashboard_data.json` is not committed to the repo.** Picks can only be diffed against the live payload
  itself; the repo holds the code and the small sidecars, never the full pick set. Say that instead of
  implying a pick-level diff was possible.
- **The committed sidecars drift and their verdicts flip.** Compare `generated_at` and per-class verdicts
  between the live and repo copies of `audit3_ledger.json` (a 15-day gap flipped three class verdicts in one
  reading, e.g. KILL→WEAK). `audit2_forward.json` can be identical in both places yet weeks stale on the live
  site while `/audit2` advertises a "forward evidence clock" — cross-check its `n_rows` against the row count
  of `reports/forward_observations.jsonl` (a +1 row in 16 days means the clock is effectively frozen, which is
  itself the finding).
- **Sanity-check each displayed pick before citing it.** Measured inconsistencies on one payload: `score=0.0`
  with `grade=A`, `confidence=0.98` on a pick with n=1 forward evidence, `trust_tier=RELIABLE` on a strategy
  with forward PF 0.04 / WR 5.6% / `wf_verdict=FAILING`, and a prediction-market contract labelled EQUITY
  whose `entry_price` equals its `confidence`. Score, grade, confidence and trust tier are independent fields
  and can disagree outright; quote the forward record (`strat_fwd_*`, `sym_dir_fwd_*`) rather than the tier.
- **Count display vs raw.** `picks.active` (rendered) can be 12 while `picks.active_raw` holds ~1,700 rows
  (mostly OPEN or EXPIRED). State both counts and that the gap is gated out, with the per-pick reason often
  absent (only a few percent of raw rows carry any reason field).

## A PR whose branch conflicts with main: rebuild on origin/main, do not try to merge histories

A feature branch that was green when opened can flip to `mergeable: CONFLICTING` minutes later because other seats merge to the same file, and on a clone whose local `main` shares no merge base with `origin/main` a `git merge origin/main` fails with `refusing to merge unrelated histories`. `gh pr merge` then refuses and nothing else is wrong with the content.

1. `git fetch origin main`; `git checkout -b <new-branch> origin/main`.
2. `git checkout <old-branch> -- <your new/changed files>` for every file you added or own, then **re-run the builder against main's copy of the shared HTML** (the page is the file peers edited; never copy your stale page over theirs). For the audit4 builder that means: copy tools/tests/data, then `python tools/audit4_build.py` inserts the marker blocks into origin/main's `audit4.html`. Confirm the anchors still exist (`<div class="stamp">`, `02 &mdash; ALL 10 CLASSES`, `<footer>`) — main may have rewritten nearby markup.
3. Run the builder's own QA + pytest, push, open a new PR whose body says `supersedes #<old>`, wait for the required checks (test shards take several minutes; poll `gh pr checks` for `pending` to hit 0), then `gh pr merge --squash --delete-branch`. Close the old PR with a one-line superseded comment.

- **Do not read `state: OPEN` as "still fine".** `mergeable: UNKNOWN` means GitHub has not computed it yet; `CONFLICTING`/`DIRTY` means it will never merge. Check `--json mergeable,mergeStateStatus` before merging, and again right before `gh pr merge` — checks passing on a conflicted PR is normal.
- **Never `git merge origin/main` into a branch built on a local clone whose `main` is a different history.** The merge fails and leaves the tree half-set; cheaper to re-cut the branch from `origin/main` and replay files.

## Fleet trial registry (R6): one row per tested hypothesis, canonical verdict only

When asked for a fleet-wide hypothesis registry (`docs/TRIAL_REGISTRY.md` + `.json`), build it from committed snapshots so CI can regenerate it — never hand-type rows:

- Sources: `audit_dashboard/data/audit3_ledger.json` `cells[]`; hypothesis-result rows from the tracker agent tabs (gviz/connector — only OPENMAUSBOT, OPENCODE, KILOCODE carried result rows, FREEBUFF/HERMES were state/plan only); preregistered forward hypotheses (audit4_forward_slots slots + prereg docs/result JSON); and the hash-chained edge-harness registry (`antigravity_review_Nov192026 docs/trial_registry.jsonl`, 835 family+variant rows) copied under `docs/trial_registry_inputs/` with its summary and sha256[:16] per input.
- **"Tested" audit3 cells = verdict is not `INSUFFICIENT_N`** (matches `audit3_ledger.summary.n_cells_tested`). Do NOT define tested as `n >= required_n`: `required_n` is null on many cells, so `(c.get('required_n') or 0)` silently counts every cell with n>0 (measured 239 vs the true 65).
- Row schema: `agent, hypothesis, family, n, dsr, verdict, source, raw_verdict, date, source_group`. Map every source word into the canonical taxonomy (`KILL→KILLED`, `UNPROVEN/WEAK/CANDIDATE→NOT_PROVEN`, `NOT_RUN/INSUFFICIENT_N→INSUFFICIENT_DATA`, `FORWARD` stays); keep the source word in `raw_verdict`. Missing N or DSR is the string `n/a` — never estimate — because the edge-harness registry has no DSR column.
- Markdown: tables for preregistered / agent-tab / audit3-tested rows, one aggregate row per edge-harness family (variants, rounds, trials_total, verdict counts), full per-variant rows only in the JSON. State that audit3 cells and agent-tab rows overlap in the underlying picks and the registry does not de-duplicate across sources; add a pytest asserting taxonomy membership, required fields, `total_rows == len(rows)`, and the expected per-source counts.

## Pitfalls learned the hard way

- **A branch build with `keep_files=false` is a silent deletion engine — the branch must carry the WHOLE site.** The fix for `/audit` vanishing was option B: make `live_tracker.yml` copy `audit_dashboard/` → `dashboard/audit/` (and refresh `dashboard_data.json` from the FTP surface so `generated_at` matches the other two surfaces), plus a post-deploy guard step that HEADs `.../audit/data/dashboard_data.json` and fails the workflow loudly if it is not 200. Both publishers should verify the shared URL so neither can ship a deploy that drops `/audit`. When you see `/audit` 404 flicker between fresh payloads, check the branch publisher's `keep_files` flag first: if `false` and the step only publishes `dashboard/`, that is the root cause.

- **Temporal dead zone kills the whole summary grid.** Inside `renderSummary()` the `const cardTips = {...}` object is declared ~13KB AFTER several `cardTips.*` uses. Any use placed before it throws `Cannot access 'cardTips' before initialization`, and `#summary-cards` renders 0 cards with no visible error. Build tooltips that read `cardTips` only after its declaration, and test order: `index("const cardTips = {") < index("const _headlineWrTip") < index("const cards = [")`. Check `document.querySelectorAll('#summary-cards .stat-card').length` on every live check — 0 means this bug, not a slow load.
- `fmt()` prints integers as `15844.0`; use a `toLocaleString('en-US')` helper for counts.
- Card `tip` renders in `.card-tip` (shown on `.stat-card:hover`, `white-space: pre-wrap`); `sub` renders as `.sub-detail` HTML. Escape `"` to `&quot;` before putting a tooltip string in a `title=` attribute.

## A published payload field is not a rendered field — grep the template for the key

`dashboard_data.json` can publish a number that no code path ever shows. Before claiming the page displays (or
hides) a figure, grep the template for the exact key and separate visible text from tooltip text:

```python
t = open('audit_dashboard/template.html', encoding='utf-8').read()
for k in ('full_ledger', 'pnl_headline', 'primary_basis', 'rolling_100'):
    print(k, t.count(k))
```

Measured on a 19,328-line template: `full_ledger` **0**, `pnl_headline` **0**, `primary_basis` **0** — while the
payload carried all three. `summary.headline_basis` *does* render, but only inside a tooltip, and it describes the
WR/PF **denominator**, not the return window; `rolling-100` appeared 3× and only inside tooltip strings, so a reader
never saw the window either. A key count of 0 is the proof that a disclosure is absent — not an inference from
screenshots.

**Two snapshots prove a headline is a window; one snapshot cannot.** Pull the same field from two payloads an hour or
more apart and quote both side by side: the rolling-100 headline moved **+250.18 % → −11.25 % in 19 h** while
`full_ledger_compounded_ew` stayed **−99.0 %** in both. One reading looks like a result; the pair shows which number
is a window and which is the book, and it is the cheapest evidence that a headline is not a track record.

The same key-count test applied to the **admission** tags found all three absent — `_visibility_floor` 0,
`_below_gate` 0, `_gate_passed` 0 — while 7 of 9 displayed picks carried the full below-gate triad. So a coverage fill
rendered identically to a pick that passed `passes_active_gate`, with nothing on screen to tell a reader which was
which. The disclosure fix is one additive block in `renderActiveRow(p)`, placed in the existing `dupBadge` chain
rather than by editing a value: that chain already renders per-row markers (an `INV` badge keyed on
`p.source_system === 'inverse_mutations'`), so grep for the badge variable — not the field name — when looking for the
insertion point. Guard the condition as a strict comparison against a field that may be absent
(`p._below_gate === true || p._visibility_floor === 'per_class'`), never a truthiness test on a possibly-undefined key.

Because that badge keys on the **display-side** spelling, renaming a source label to match the producer's spelling
silently removes it — grep both spellings across `.py`, `.js` and `.html` before touching either.

**Editing the template without killing the grid.** Any insertion inside `renderSummary()` must be wrapped in
`try { ... } catch (e) {}` with every field access null-checked — an exception there renders **0** summary cards
(same failure shape as the temporal-dead-zone pitfall above). Prefer **additive** edits: append to an existing
sub-line array rather than changing a value, a branch or a tooltip, so the change cannot contradict whatever the
headline resolves to at runtime.

Syntax-check every script block before pushing — a broken block is invisible until the page renders, and `node`
reports it in under a second:

```bash
python - <<'PY'
import re
s = open('audit_dashboard/template.html', encoding='utf-8').read()
for i, b in enumerate(re.findall(r'<script\b[^>]*>(.*?)</script>', s, re.S)):
    open(f'/tmp/blk{i}.js', 'w', encoding='utf-8').write(b)
PY
for f in /tmp/blk*.js; do node --check "$f" >/dev/null 2>&1 || echo "BROKEN $f"; done   # expect no output
```

All blocks must pass, not just the one you touched. Then validate on the live page by counting the new **visible**
string (before-state: `full ledger:` 0) — a green deploy proves the file shipped, not that the line rendered.

## Backfill contamination lives in MySQL only - quarantine at the loader, not the view

`resolver_version` is a column of `at_pick_outcomes`. It never reaches the dashboard JSON path
(`git grep resolver_version -- audit_trail/dashboard_generator.py` = 0 hits) and `dashboard_generator`
HEALS a missing timestamp (its `resolved_at` fallback chain fills one from `closed_at`/`exit_time`),
so once a row is in the payload a NULL-`resolved_at` backfill row is indistinguishable from a dated one.

- **The only enforced quarantine is the SQL predicate in `tools/build_pf_registry.py` (2026-06-06).**
  Every other consumer of `at_pick_outcomes` that computes WR/PF/DSR must repeat it:
  `AND resolved_at IS NOT NULL AND (resolver_version IS NULL OR resolver_version NOT LIKE 'backfill%%')`.
  `alpha_engine/money_ready_verdict.py::_top_sleeves_from_outcomes` read the table with no backfill
  filter at all (its only mitigation was a hand-patched single-strategy exclusion) - that is the
  general defect shape: one known artifact named, the class unnamed.
- **Do not try to attribute backfill rows in `alpha_engine/resolved_closed_view.py::default_exclusion_reason`.**
  The view sees pick dicts, the label is not in them, and its design puts the keep/drop decision with
  the caller's predicate - so a cohort added there would be inert for the math.
- **Measure the share before quoting it** (read-only):
  `SELECT COUNT(*) FROM at_pick_outcomes WHERE status IN ('WON','LOST') AND (resolved_at IS NULL OR resolver_version LIKE 'backfill%%')`
  against the WON/LOST total. One reading: 7,669 of 36,388 (21.1%), CRYPTO 4,005 / FOREX 2,394 /
  COMMODITY 828 / EQUITY 119. Quote it with the date - it grows as the resolver writes.
- **pymysql: a literal `%` in a query that takes params must be `%%`** (pymysql applies Python
  %-formatting when args are passed). A test pinning the predicate must assert the doubled form.
- **Grep this repo with `-l` or a path filter.** `git grep <term> origin/main` can hit
  `audit_dashboard/data/*.json` and floods the output with a 29 MB payload; `git grep -l` first, then
  narrow to the path you care about.
- **Prove a test failure pre-exists before calling it a regression:** stash your change, re-run the
  same test file on origin/main, record its pass/fail counts, then compare (one session: 2 failed /
  62 passed on main vs 2 failed / 63 passed with the change - the +1 is the new test, the 2 are old).

## Shared-worktree commits

Other agents keep unrelated files dirty in this repo, and `origin/main` moves every few minutes. Do not rebase/stash the shared tree. Commit only your paths without touching the working tree:

```
git fetch origin main
git hash-object -w <file>                       # per file
GIT_INDEX_FILE=tmp git read-tree <origin/main>
GIT_INDEX_FILE=tmp git update-index --add --cacheinfo 100644,<blob>,<path>
GIT_INDEX_FILE=tmp git write-tree
git commit-tree <tree> -p <origin/main> -F msg.txt
git push origin <commit>:main
```

If upstream touched one of your files, `git show <base>:<path> > tmp/<path>` and `git apply` your `git diff HEAD -- <path>` onto it, then commit that. Retry the whole build when the push is rejected (`fetch first`).

## Tests

Run static + unit tests with the repo's Python that has pytest+pygments and plugin autoload off (repo plugins conflict on `--browser`):

```
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 C:/Users/zerou/AppData/Local/Programs/Python/Python314/python.exe -m pytest tests/test_headline_coverage_badge.py -q
```

Generator is never executed in tests (CLAUDE.md) — assert on source text and unit-test pure helpers in `audit_trail/headline_basis.py`.
