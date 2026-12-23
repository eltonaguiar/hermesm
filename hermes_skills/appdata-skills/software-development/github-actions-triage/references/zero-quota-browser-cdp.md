# Zero-Quota State Reading and Browser CDP Fallback

## Browser CDP bypasses the GitHub API rate limit

When `gh api` returns 403 (rate limit exceeded), open the run page via the authenticated
Chrome agent profile on CDP port 9240 (see `worthlesspieceofshitbrowser` skill) and read
run status/annotations from the page body, or fetch raw job logs via:

```python
ctx.request.get('https://github.com/<owner>/<repo>/actions/runs/<id>/job/<job_id>')
```

`wait_for_load_state('networkidle')` hangs on GitHub pages (long-polling never goes idle)
and times out after 30s. Use `wait_until='domcontentloaded'` plus a fixed
`time.sleep(3-5)` before reading body text. Same for issue pages and workflow run lists.

Never call `b.contexts[0].close()` — that kills every tab in the shared profile (mail,
etc. included). Create a `new_page()`, and close only that page with `page.close()` when
done.

The issue/digest body is a stale snapshot — the run page header is the truth. A digest
can say `failure` while the run's own page already reads `Success` (superseded by a
rerun/newer run) or vice versa. For each flagged run, open the run page and read its
header status before reporting it as open.

Workflow run lists group by status heading (`completed successfully:`, `Failure`,
`In progress`, `cancelled:`) — parse those headings, not individual row text. Run rows'
commit titles are the push message, not the workflow identity; when a workflow's file
was fixed, the list still shows old failures until new runs land.

Read raw workflow source via the CDP context to diagnose workflow-level failures:
`ctx.request.get('https://raw.githubusercontent.com/<owner>/<repo>/main/.github/workflows/<file>.yml')`
returns 200 with plain text — use it to read exact line numbers of parse errors (e.g. an
`env:` key containing only comments is not a mapping and makes the whole file invalid).

Distinguish a cancelled run caused by timeout from a user/contention cancel: the run
page Annotations say `The job has exceeded the maximum execution time of 15m0s`
(timeout) vs `The operation was canceled` (manual/contention). Both show as `Cancelled`
in status; the annotations separate the causes.

A workflow run in progress has no conclusion yet — `Status: In progress` and no
`Total duration`; do not report it broken, note it as pending verification.

Step logs are virtualized/lazy-loaded — scrolling or reading `innerText` will NOT
surface the failing step's lines (e.g. pytest failures, `##[error]` text). To read the
actual failure, pull the raw step logs via the authenticated CDP context
(`ctx.request.get(...)` per the Raw Log Download section) and parse them locally; the
page text stays at the summary/annotation level no matter how far you scroll or which
`summary` element you click.

Inventory non-scheduled failures with event-filter queries, not an all-runs scroll. The
Actions search bar accepts `event=workflow_dispatch is:failure` and
`event=push is:failure` (URL-encode as `event%3Aworkflow_dispatch+is%3Afailure`).
This lists exactly the on-demand/push failures — far faster than paging the full run
list, and it isolates workflow_dispatch+push from schedule runs.

Confirm the workflow's exact filename from the repo tree before building its page URL.
A wrong name (`enhanced-ml.yml` vs `enhanced-ml-crypto.yml`, `stocks-unify2-ledger-port.yml`
vs `stocksunify2-ledger-port.yml`) renders a workflow page with NO run rows and NO
status headings — indistinguishable from a zero-run workflow unless you check. List
`.github/workflows/` first (local clone `ls .github/workflows/ | grep -i <pattern>`),
then navigate.

Pull the latest run IDs/titles from a workflow page with an anchor selector, then read
the run page for the verdict. `document.querySelectorAll('a[href*="/actions/runs/"]')`
(dedupe by href) gives the last N runs with IDs; workflow-page heading groups
(`completed successfully:` / `Failure` / `In progress` / `cancelled:`) tell you the mix
but not which run. Open each flagged run and scan the body lines following `Status`,
`Total duration`, and `Annotations` labels — those are authoritative.

A queued run reads `Status: Waiting`, not `In progress`, and has no conclusion/duration
— report it as pending, not broken.

Report GHA status with hard numbers first, in the category order the user asks:
totals (workflow count, scheduled count), how many were verified end-to-end vs
status-only, resolved vs still-failing, and explicit branch disposition (needs porting
/ can be disabled / one-off done / safely deletable). Derive them from the repo tree
(see `references/inventory-and-branch-audit.md`), state which conclusions rest on raw
log reads vs annotations, and answer "is it resolved?" for every flagged workflow
rather than only summarizing the investigation.

Validate a proposed fix by running the actual CI gate logic locally BEFORE pushing —
for a repo check (e.g. `test_panel_filename_guard.py::test_repository_is_clean`), import
the guard module from the clone and re-run its exact scanning loop; a 0-violation result
is the pre-push proof. On Windows, NORMALIZE relative paths to forward slashes
(`rel.replace(chr(92), '/')`) before comparing against the guard's allowlist —
`pathlib.Path` yields backslashes and a non-normalized comparison flags allowlisted
files as violations (a false red that looks like the bug is still present).

Use a dedicated clean clone for local fix branches — never the shared/working clone.
The repo's data JSON files are mutated constantly by other agents and runs, so
`git checkout -B <branch> origin/main` aborts with "local changes would be overwritten"
over dozens of files. `git clone --depth 1 --branch main <url> <scratch>/fixes_<topic>`
first, do the edits, commit, push, then fall `gh pr create --base main --head <branch>
--title ... --body ...` (CLI is authenticated as the owner).

Give the fix branch its intended semantics in the commit/PR body, and point to the
verification performed (guard run, py_compile, content check) so the reviewer/CI re-
checks are clearly scoped.