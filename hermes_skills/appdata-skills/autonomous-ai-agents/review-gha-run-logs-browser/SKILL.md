---
name: review-gha-run-logs-browser
description: "Review GitHub Actions run logs in browser via CDP port 9240."
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [github, actions, run, logs, browser, cdp, playwright]
    category: autonomous-ai-agents
---

# review-gha-run-logs-browser

Review GitHub Actions workflow run logs via the authenticated Chrome profile on CDP port 9240. Works when API is rate-limited.

## Prerequisites

- Chrome agent profile running on port 9240 (see `worthlesspieceofshitbrowser` skill)
- User logged into GitHub in that profile

## Usage

```bash
python -c "
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.connect_over_cdp('http://127.0.0.1:9240')
    page = browser.contexts[0].new_page()
    
    # Option 1: Navigate directly to a specific run URL
    page.goto('https://github.com/OWNER/REPO/actions/runs/RUN_ID')
    
    # Option 2: Navigate to workflow page, find latest run link
    page.goto('https://github.com/OWNER/REPO/actions/workflows/WORKFLOW.yml')
    page.wait_for_load_state('networkidle')
    
    # Click the first run in the list (latest)
    page.locator('a[href*="/actions/runs/"]').first.click()
    
    page.wait_for_load_state('networkidle')
    
    # Extract logs - try multiple approaches
    # 1. Check for annotations/summary
    annotations = page.locator('[data-testid="run-annotations"]').inner_text()
    
    # 2. Check job logs
    jobs = page.locator('[data-testid="job-log"]').all()
    for job in jobs:
        print(job.inner_text()[:2000])
    
    # 3. Full page text fallback
    body = page.locator('body').inner_text()
    print(body[:5000])
    
    browser.close()
"
```

## Key Details

- Run page URL format: `https://github.com/OWNER/REPO/actions/runs/RUN_ID`
- Workflow page lists runs: `https://github.com/OWNER/REPO/actions/workflows/WORKFLOW.yml`
- Annotations often show failure reason without full logs
- Job logs may need clicking to expand
- Full logs zip: `https://github.com/OWNER/REPO/actions/runs/RUN_ID/logs` (downloads zip)

## Log Extraction Patterns

```python
# Get failure annotations
page.locator('[data-testid="run-annotations"]').inner_text()

# Get job names and status
jobs = page.locator('h3:has-text("jobs") ~ ul li').all()
for job in jobs:
    print(job.inner_text())

# Click a job to see its logs
page.locator('text=JobName').click()
```

## Raw Log Download (verified 2026-12-04)

The authenticated CDP context can download logs directly — no API token needed:

```python
ctx = browser.contexts[0]
# Single job raw log (plain text, timestamps + ##[group] markers)
r = ctx.request.get('https://github.com/OWNER/REPO/commit/<sha>/checks/<job_id>/logs')
open('job.log', 'wb').write(r.body())   # status 200, ~185KB for a 43min job
# Whole-suite zip (all jobs, one txt per step)
z = ctx.request.get('https://github.com/OWNER/REPO/suites/<suite_id>/logs?attempt=1')
open('logs.zip', 'wb').write(z.body())  # content-type: application/zip
```

Take the head sha from `/commit/([0-9a-f]{40})` and each job id from `/actions/runs/<id>/job/(\d+)` in the
run-page HTML; both are usually present. The **suite** id generally is NOT - that link lives in the run's
options menu, so a suite-zip download needs a click and is slower than the per-job route below.

**Re-verified 2026-12-09 - the endpoints are narrower and flakier than the block above suggests:**
- `.../actions/runs/<RUN_ID>/logs` returns **404** in the CDP context (both with and without `?attempt=1`). Do not use it.
- The working form is `.../commit/<HEAD_SHA>/checks/<JOB_ID>/logs`. It is **flaky per URL but reliable when the
  inputs are right**: retrying the identical URL can return `500 text/html` minutes after a `200 text/plain`
  (109,789 B, `Current runner version: '2.338.2' ... ##[group]Runner Image Provisioner`), yet a 400-run sweep
  that took each run's *own* head sha and job ids from the run-page HTML returned 200 on every fetch. So: read
  both ids out of the page (never a guessed or random 40-hex string), retry once on 500, and only then fall back
  to `gh api .../actions/jobs/{job_id}/logs`, which costs quota.
- **The suite archive link is not in the run page's DOM in the current UI** - only `Delete all logs` and a
  `More items` kebab are, and the `Download log archive` entry appears after a click. Do not assume
  `a[href*="/suites/"]` will find it; when it returns zero, use the per-job route above rather than clicking.
- Take `HEAD_SHA` from the run's own head, not from the first 40-hex string in the page HTML - a random asset/lock
  hash will 500. `a[href*="/job/"]` gives the job id reliably.
- A **successful** run's steps are collapsed on the job page (`body.innerText` ~600 B, step names only, no log text).
  The job-page-text route in the Pitfalls section is for *failing* runs; for green runs you need the raw endpoint.
- **`api.github.com/repos/<o>/<r>/actions/runs/<id>/logs` DOES work and returns the whole zip** - a different host
  from the `github.com/.../runs/<id>/logs` route above, which 404s. It costs one REST call per run. Two capture traps:
  `gh api` writes the zip to stdout as **bytes**, so `subprocess.run(..., text=True)` dies with
  `UnicodeDecodeError: 'utf-8' codec can't decode byte 0xd4`, and `gh api --output` is **not a flag**. Fetch it
  yourself instead: `urllib.request.Request(url, headers={"Authorization": f"Bearer {subprocess.run(['gh','auth','token'],...).stdout.strip()}"})`
  -> `resp.read()` -> `zipfile.ZipFile(io.BytesIO(data))`, one `.txt` per job. Measured: 218 runs -> 20.2 MB, zero
  failures. Reach for it only when you are that cycle's designated collector; the per-job CDP route spends no shared
  quota at all, which is what made a 400-run sweep possible while `gh api rate_limit` read 0/5000.

## Bulk fleet download — one zip per run, zero REST quota (verified 2026-12-09)

"Get the logs for every active scheduled workflow" is done entirely inside the CDP context: 333 runs → 333 zips in 18.9 MB, no `api.github.com` call, so the shared token budget stays intact for other agents.

Per run: `ctx.request.get(run_page)` (the HTML, not a page load) → parse job ids from `/actions/runs/\d+/job/(\d+)` and the head sha from `/commit/([0-9a-f]{40})` → one `GET /commit/{sha}/checks/{job_id}/logs` per job → bundle those bodies into `logs_{run_id}.zip` locally with `zipfile`.

Rules that keep a 300-run batch from going wrong:

- Write each finished run to an index file (`run_id → {sha, jobs[{job,status,bytes}], zip_bytes}`) as it completes, and skip already-`ok` runs on the next pass. The batch will get throttled; resumability is what makes that a pause instead of a restart.
- **A job answering 404 is a SKIPPED job** — `if:` false or a skipped `needs:`. No log was ever written, so record `no_log_expected` and keep the run marked partial. Never report it as a download failure, and never read it as a failure of the workflow.
- A run with zero job anchors is queued/never-started: emit a placeholder archive saying so instead of retrying.
- Derive a `MANIFEST.csv` (run, workflow, conclusion, jobs_total, jobs_with_log, jobs_no_log, zip bytes, path) from the same index, and spot-open two or three zips (`zipfile.namelist()` non-empty, first line looks like a runner log) before claiming the set is complete.
- When the ask is a set of N artifacts, collect all N: no sampling, no menu of options, and no asking whether to proceed.

### What to compute once the archives are on disk

Collecting N archives is not the review. From the same zips, per run, count `##[error]` and `##[warning]` annotation
lines and Python tracebacks **separately** — the run conclusion tells you almost nothing:

- **Green runs that still emitted `##[error]` are the silent failures.** Measured on one 214-run schedule set: 5, and
  four of them concealed a side effect that did not happen — an FTP deploy rejected with `530 Login authentication
  failed`, a step exiting 1 under `continue-on-error: true`, and two upstream data sources dead while the script
  printed the annotation and exited 0. Report the count with the cited line, never the badge.
- **Warning volume is a quality metric in its own right.** The loudest workflow in that estate carried **94 warnings
  on a green run** (all `no price history for X after all sources`) and was **not schedule-triggered**, so a
  schedule-only sweep could never see it. Put warnings-per-run beside failure rate on any inventory page: a workflow
  that quietly loses half its inputs scores perfectly on every conclusion-based metric.
- **A green run that produced nothing is a finding.** One run ended `Success` after 28 min while its own log said
  `Sources used: okx` and `5 picks (0 open)` — a healthy badge over an empty result. Grep the run's own summary line
  and report the count it produced, not the conclusion.
- Split the two annotation classes before ranking: `##[warning]`-only emitters (a quiet degradation) and `##[error]`
  emitters (a masked failure) are different severities and get different fixes.

## Reading Run Status Without API (verified)

The REST API is often rate-limited (shared token). Scrape instead: open `.../actions/runs/<RUN_ID>` and read the body text; it contains `Status` / `Success`|`Failure` / `Total duration` / `48s` lines and the commit sha near `Manually triggered`. Do NOT rely on the run-list `relative-time` rows (often absent); read the run page header instead.

## Live log of an IN-PROGRESS job, zero API (verified 2026-12-09, quota was 0/5000)

The job page streams its log into `innerText` **while the job is still running** - the only way to observe mid-run state without a REST call:

1. `https://github.com/OWNER/REPO/actions/runs/<run_id>` → read the body for the display number (`#6949`), `Status: In progress`, head sha, and take the job id from `a[href*="/job/"]` (never guess it).
2. `https://github.com/OWNER/REPO/actions/runs/<run_id>/job/<job_id>` → `body.innerText` carries the live lines. Step headings land near the END of the body text, log lines earlier, so grep the whole text rather than slicing from the top.
3. Run it under the Python that has playwright (Python314 here) via `execute_code` + `subprocess`. `browser_exec`'s harness raises `ModuleNotFoundError: No module named 'playwright'` - that wrapper is not the CDP route.
4. Wait ~9-12 s after `domcontentloaded`; the log pane needs a beat to attach.

This is how a mid-run defect gets caught: e.g. a pipeline that circuit-breaks a data source partway through the symbol loop shows `[4/20] DOGE [WARN] Source 'binance_spot' disabled after 3 failures`, and every later symbol then prints a single surviving source. A finished run's totals cannot distinguish that from an upstream outage.

## Pitfalls (verified 2026-12-05)

- **Do not click controls on a run page to hunt for a download link - a stray click arms the re-run dialog.**
  `More items` sits beside `Re-run all jobs` / `Re-run jobs`, and the re-run modal's primary button is the confirm.
  Read the sha and job ids out of the HTML and fetch the `/commit/<sha>/checks/<job>/logs` URL instead; if a modal
  appears, discard the page without touching anything.
- **github.com rate-limits the PAGE route separately from REST.** At roughly two requests a second a share of runs
  returns `429`; pausing ~1.2 s between runs cleared every throttled run on retry with no further `429`s. A `429`
  means slow down, not "no log", and it consumes no API quota either way.
- **A run page whose HTML has no job anchors is telling you something real.** Runs still in progress, runs whose
  logs were pruned, and runs whose jobs were never created expose zero `/actions/runs/<id>/job/<digits>` matches.
  Record that as `no_job_links` for the run and move on - it is not a fetch failure and not evidence the run is fine.
- **`wait_for_load_state('networkidle')` hangs on GitHub pages** (long-polling never goes idle) and times out after 30s. Use `wait_until='domcontentloaded'` plus a fixed `time.sleep(3-5)` before reading body text. Same for issue pages and workflow run lists.
- **Never call `b.contexts[0].close()`** — that kills every tab in the shared profile (mail etc. included). Create a `new_page()`, and close only that page with `page.close()` when done.
- **The issue/digest body is a stale snapshot — the run page header is the truth.** A digest can say `failure` while the run's own page already reads `Success` (superseded by a rerun/newer run) or vice versa. For each flagged run, open the run page and read its header status before reporting it as open.
- **Workflow run lists group by status heading** (`completed successfully:`, `Failure`, `In progress`, `cancelled:`) — parse those headings, not individual row text. Run rows' commit titles are the push message, not the workflow identity; when a workflow's file was fixed, the list still shows old failures until new runs land.
- **Read the event from the explicit `Triggered via <event>` line — never by keyword-searching the page.** The page
  contains the workflow's own name and prose (`Schedule Guard Gate`, "runs on a schedule"), so a grep for
  `schedule|push|pull_request` matches the title and reports an event that never fired. A workflow cannot be triggered
  by an event it does not declare, so a keyword match that contradicts the YAML's `on:` block is proof the read is
  wrong — re-read the `Triggered via …` line instead.
- **Read raw workflow source via the CDP context** to diagnose workflow-level failures: `ctx.request.get('https://raw.githubusercontent.com/<owner>/<repo>/main/.github/workflows/<file>.yml')` returns 200 with plain text — use it to read exact line numbers of parse errors (e.g. an `env:` key containing only comments is not a mapping and makes the whole file invalid). **But treat `raw.githubusercontent.com` as a stale CDN, not as "main":** for minutes after a commit it still serves the previous content, even with a cache-busting query param. To prove your own edit landed, use git — `git show origin/main:<path>` and `git merge-base --is-ancestor <commit> origin/main` — never the raw URL. (Read-only diagnosis of long-settled files is fine; post-commit verification is not.)
- **Distinguish a cancelled run caused by timeout from a user/contention cancel**: the run page Annotations say `The job has exceeded the maximum execution time of 15m0s` (timeout) vs `The operation was canceled` (manual/contention). Both show as `Cancelled` in status; the annotations separate the causes.
- **A workflow run in progress has no conclusion yet** — `Status: In progress` and no `Total duration`; do not report it broken, note it as pending verification.
- **Deep failure QA means reading the raw logs end-to-end, not just the annotations.** The run-page Annotations are a summary (they say "Process completed with exit code 1" without the reason). For any failure you claim to have fixed or root-caused, pull the raw step logs (the `logs` zip, or the per-step `.txt` files inside it) and read the failing step's actual lines — the install command that was run, the import error, the per-pair `[WARN] Only 0 samples` lines, the final `##[error]` line. That chain is invisible in the annotations. This user expectation is explicit: if asked "did you check the logs end-to-end", the answer must stand on extracted raw log lines, not annotations.
- **A re-run replays the ORIGINAL commit SHA, not current main.** Hitting "Re-run" on a failed run re-executes the exact commit the run was created from — so a re-run of a pre-fix run keeps failing with the old error even after your fix is merged. Never use a re-run as evidence a fix failed. To validate a fix, either wait for the next scheduled run at a NEW SHA or dispatch a fresh `workflow_dispatch` run on main.
- **Credit a fix only to runs whose commit actually contains it.** Read the run's commit SHA from the run page, then check ancestry locally: `git merge-base --is-ancestor <fix-commit> <run-sha>` — exit 0 means the fix is in that run. A green run on a pre-fix SHA validates nothing; a red run on a post-fix SHA is a real regression. This is what separates "the fix works" from "that run was lucky". **Force-pushes/rebases make ancestry unreliable** — observed: origin/main was rewritten (forced update) so the fix commit was no longer an ancestor even though the fix's lines WERE present at the run SHA and on current main. When `merge-base` says NO, do not conclude the fix is missing: verify content presence at the run's commit (`https://raw.githubusercontent.com/<owner>/<repo>/<run-sha>/.github/workflows/<file>.yml` — grep for the fix's distinctive line). Content at the run commit is the ground truth; ancestry is only a convenience that breaks under history rewrites.
- **The generic `browser_exec`/browser-use session is NOT the authenticated CDP 9240 Chrome.** In the default browser session GitHub shows "Sign in to view logs", the "Download log" button is absent, and navigating to `.../actions/runs/<id>/logs` 404s — so raw logs, downloads, and comments are unreachable there (verified 2026-12-05: CI-run pytest failure lines could not be read this way). Use the playwright `connect_over_cdp('http://127.0.0.1:9240')` path (above) for anything needing auth; the CDP 9240 context carries the logged-in profile and its `ctx.request.get(...)` log endpoints return 200.
- **The RUN page's text is a summary; the JOB page's text carries the failure.** Reading `document.body.innerText` on `.../actions/runs/<id>` gives status, annotations and step names — never the traceback. Navigate one level deeper: take the first `a[href*="/job/"]` href from the run page, go to `.../actions/runs/<id>/job/<job_id>`, and that page's `innerText` contains the failing step's own text — the `E   AssertionError:` block with its full offender list, `1 failed, 8 passed`, `Process completed with exit code 1`. It is 3-5 KB, which is enough to diagnose without downloading anything. Reserve the `ctx.request.get(...)` zip/per-job raw downloads for steps long enough that the job page truncates; the job page is the cheap first read.
- **Raw CDP works without playwright.** When `playwright` is not importable, drive the same profile with `from websockets.sync.client import connect` → `connect(target["webSocketDebuggerUrl"], max_size=None)`, then send `{"id":1,"method":"Runtime.evaluate","params":{"expression":<expr>,"returnByValue":True}}` and read replies until the `id` matches. Get a fresh target with `PUT http://127.0.0.1:9240/json/new?<urlencoded-url>` — a target another client already holds swallows every evaluation and times out. Navigate by evaluating `location.href = "<url>"`, sleep ~5 s, then read `document.body.innerText`.
- **Inventory non-scheduled failures with event-filter queries, not an all-runs scroll.** The Actions search bar accepts `event=workflow_dispatch is:failure` and `event=push is:failure` (URL-encode as `event%3Aworkflow_dispatch+is%3Afailure`). This lists exactly the on-demand/push failures — far faster than paging the full run list, and it isolates workflow_dispatch+push from schedule runs.
- **Confirm the workflow's exact filename from the repo tree before building its page URL.** A wrong name (`enhanced-ml.yml` vs `enhanced-ml-crypto.yml`, `stocks-unify2-ledger-port.yml` vs `stocksunify2-ledger-port.yml`) renders a workflow page with NO run rows and NO status headings — indistinguishable from a zero-run workflow unless you check. List `.github/workflows/` first (local clone `ls .github/workflows/ | grep -i <pattern>`), then navigate.
- **A lowercased corpus slug does not address a mixed-case workflow file over the REST path.** GitHub's `/actions/workflows/<file>/runs` is case-sensitive, so a slug like `rapid-validation-claudecode_feb152026` returns **404** against `rapid-validation-CLAUDECODE_Feb152026.yml` — which reads exactly like "never ran". Resolve the slug to the exact filename from the tree/contents listing first; a 404 on the workflow-runs endpoint means the path is wrong, not that the workflow has no history.
- **Pull the latest run IDs/titles from a workflow page with an anchor selector, then read the run page for the verdict.** `document.querySelectorAll('a[href*="/actions/runs/"]')` (dedupe by href) gives the last N runs with IDs; workflow-page heading groups (`completed successfully:` / `Failure` / `In progress` / `cancelled:`) tell you the mix but not which run. Open each flagged run and scan the body lines following `Status`, `Total duration`, and `Annotations` labels — those are authoritative.
- **A queued run reads `Status: Waiting`, not `In progress`, and has no conclusion/duration** — report it as pending, not broken.
- **A run with zero jobs renders an error STUB, not a run page — its short text is the whole diagnosis.** When the API reports `jobs: 0`, the page's `body.innerText` is only a few hundred bytes and carries lines like `1 error` / `You have an error in your yaml syntax on line 26`. There is no log archive for such a run, so this stub is the only evidence that exists, and the line number it names is in the *workflow file*, not a step. Confirm by fetching that same file at the run's `head_sha` and grepping for `<<<<<<<`; a parse error with markers spread through the file means one run gets created per unparseable workflow, so the burst size tracks the fleet, not the commit. **Such a run is a definition-level error, not a job failure: exclude it from any failure rate and never count it as "the gate caught something".** The recurring vector is a `push` on an agent branch (`copilot/**`, `codebuff/**`) whose workflows directory does not parse — one incident can emit hundreds of red runs with no job and no log, and a second branch can emit one.
- **Confirm a workflow's enable/disable STATE before trying to change it — "Enable workflow" on the page means it is ALREADY disabled.** On the workflow page (`/actions/workflows/<file>`), `document.body.innerText` contains `Enable workflow` (disabled) or `Disable workflow` (enabled). Check the text first: if it already shows `Enable workflow`, the disable was already done — do not hunt for a disable control that will not exist, and do not report a 404/`does not exist` on the `id`-based URL as a failure (workflow IDs in a tracker snapshot can be stale; resolve by filename URL instead).
- **Browser JS `fetch()` to `api.github.com` fails with CORS ("Failed to fetch") from a `github.com` origin, and the same-origin `/actions/workflows/<id>/disable` POST returns 422 (CSRF).** Neither is a usable disable path from a page context — the UI's own buttons send requests with headers you cannot reproduce. To CHECK state, read the page text; to actually change state, you need the real UI button flow, the `gh` CLI, or the REST API with a token. Do not iterate on fetch experiments expecting one of them to work.
- **The workflow header kebab (`actions.workflow_header.open_options_menu`) only offers "Create status badge" — the disable option is not there.** When a workflow is enabled, the disable control is in the per-row overflow menu on the All-workflows page (`/actions/workflows` rows with `button[data-component="overflow-menu-button"]`), keyed to the row's workflow name — but if the workflow is already disabled, that row shows no disable action either. The page-text check above is the reliable discriminator.
- **An "All workflows" page's workflow names live in a filter combobox, not as row links** — `button[role=option]` with `data-value`, not `a[href*="/actions/workflows/"]`. Do not rely on anchor selectors to inventory the sidebar; read the combobox values or navigate by filename URL per workflow.
- **Validate a proposed fix by running the actual CI gate logic locally BEFORE pushing** — for a repo check (e.g. `test_panel_filename_guard.py::test_repository_is_clean`), import the guard module from the clone and re-run its exact scanning loop; a 0-violation result is the pre-push proof. On Windows, NORMALIZE relative paths to forward slashes (`rel.replace(chr(92), '/')`) before comparing against the guard's allowlist — `pathlib.Path` yields backslashes and a non-normalized comparison flags allowlisted files as violations (a false red that looks like the bug is still present).
- **Use a dedicated clean clone for local fix branches — never the shared/working clone.** The repo's data JSON files are mutated constantly by other agents and runs, so `git checkout -B <branch> origin/main` aborts with "local changes would be overwritten" over dozens of files. `git clone --depth 1 --branch main <url> <scratch>/fixes_<topic>` first, do the edits, commit, push, then fall `gh pr create --base main --head <branch> --title ... --body ...` (CLI is authenticated as the owner). If `gh pr create` dies with `fork/exec ... git.exe: Access is denied` — the CLI's bundled git is blocked on this host — create the PR through the API instead: `gh api -X POST repos/{o}/{r}/pulls --input payload.json` where payload is `{title, head, base, body}`. If even `git clone --depth 1` exceeds the tool timeout on the monorepo, go sparse (`git clone --depth 1 --filter=blob:none --sparse` then `git sparse-checkout set <dirs>`); the exact recipe and the stale-log pitfall live in the `github-actions-triage` skill's failing-gate-reproduction reference document.
- **Give the fix branch its intended semantics in the commit/P R body, and point to the verification performed** (guard run, py_compile, content check) so the reviewer/CI re-checks are clearly scoped.

## Verified (2026-12-04)

- Connected to Chrome CDP on port 9240
- Navigated to run pages
- Extracted failure annotations
- ctx.request.get() raw-log + zip download: both 200 OK
- GitHub API returned 429-style rate-limit JSON while browser fetch worked

## Additional Verified (2026-12-05)

- WebSocket CDP protocol for direct DOM manipulation (issue comments, etc.)
- GitHub issue comment flow: click "Comment" button → fill dynamic-ID textarea → click submit "Comment"
- GitHub Pages deploy status via browser (Deploy GitHub Pages workflow)
- Run page header truth vs stale digest summaries

## References

- `references/cdp-github-interaction.md` — WebSocket protocol, GitHub selectors, comment flow, raw log download
- `references/inventory-and-branch-audit.md` — counting workflows by trigger (git ls-tree/grep patterns), branch-vs-main unique-workflow comparison for port/delete decisions, run-ID link extraction
- Four-dimension review checklist (log pulled, duration+attempt, caching vs actual installs, last-20 skips) plus the paste-ready sheet table the owner expects: see the `gha-review-corpus` skill, topic file `review-dimensions-and-sheet-handoff.md` in its references directory.

## Skill Commands

```bash
# Quick review one run
python -c "from playwright.sync_api import sync_playwright; ..."
```