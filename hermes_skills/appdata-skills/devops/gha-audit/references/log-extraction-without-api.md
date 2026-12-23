# Pulling job logs for every workflow's latest run, without spending REST quota

Goal: one log archive per workflow (latest run of a given event), evidence-grade, while other agents
keep the 5,000/h REST quota for themselves.

## The endpoint that works

`https://github.com/<owner>/<repo>/commit/<head_sha>/checks/<job_id>/logs`

- It 302s to a signed Azure blob (`productionresultssa*.blob.core.windows.net/.../job-logs.txt`) whose body
  is the raw job log in `text/plain`.
- It **returns 404 to an unauthenticated client** (not 401) - so a 404 means "no session or wrong job", never
  "no log". Verify the profile is signed in before concluding a log is missing.
- `https://github.com/<owner>/<repo>/actions/runs/<run_id>/logs` is 404 and is not a substitute.
- The shareable archive link the UI hands out (`/<repo>/suites/<suite_id>/logs?attempt=1`, or
  `results-receiver.actions.githubusercontent.com/rest/runs/<uuid>/logs?filename=logs_<suite>.zip&signature=...`)
  is single-use and expires in roughly two hours; replaying a pasted one returns 403 AuthenticationFailed,
  and the blob links behind it expire too. Never treat a stale pasted URL as evidence that downloads are blocked.

## Run page is the index

The run page HTML (`/actions/runs/<run_id>`) carries everything needed, with no API call:

- head SHA: first `/commit/([0-9a-f]{40})` match.
- job ids: every `/actions/runs/<id>/job/(\d+)` match (dedupe - multi-job workflows list several).

The `Download log archive` / `Show options` control is often absent from the DOM (React popover, and it
only exists when signed in), so do not depend on finding that anchor.

## Two working transports

1. **CDP against a signed-in Chrome** (`playwright.connect_over_cdp("http://127.0.0.1:<port>")`, then
   `ctx.request.get(url)`). Request-context fetches follow the redirect outside CORS and drop the body in
   hand as bytes. Fastest; bundle per-run jobs into one zip with `zipfile`.
2. **Browser MCP / top-level navigation.** Navigate a tab straight to the `.../logs` URL - Chrome renders the
   blob as a `text/plain` document - then read `document.body.innerText` (or the MCP equivalent) and POST it to
   a localhost sink (`http://127.0.0.1:<port>/save?name=...`, `Content-Type` text/plain so no preflight).
   This is the only path when the browser owns the session and the client cannot issue raw requests.

## Loop shape that survives 300-430 runs

- Keep an `index.json`: `{run_id: {sha, jobs:[{job, status, bytes, ok}], file, bytes, ok}}`, written after
  **every** run, and skip entries already `ok` on the next pass. Long sweeps get killed; resumability is the
  difference between 30 minutes and starting over.
- Pace ~1 run per 1.2 s. GitHub starts returning **429 on page loads** after roughly 200 rapid fetches from
  one profile; on 429 sleep 30 s x attempt and retry rather than aborting the sweep.
- Bundle each run into `logs_<run_id>.zip` with one `job_<job_id>.txt` per job, so a partial run is still
  obvious (write `job_<id>.ERROR.txt` containing the HTTP status instead of silently omitting it).
- Runs with no job ids yet (queued) get an explicit placeholder entry - never a missing file.
- Emit a CSV/MD manifest (run, workflow, run number, conclusion, jobs_with_log, jobs_no_log, bytes, path).
  That manifest is the deliverable; the zips are the evidence behind it.

## Classifying gaps honestly

- A job whose log 404s while its siblings return 200 was **skipped by its `if:`** - there is no log to fetch.
  Record it as "no log (skipped)", not as a fetch failure and not as a red flag on the workflow.
- Separate the counts in the report: complete runs, runs with skipped-job gaps, queued runs. Quoting a single
  "N downloaded" hides which of the three you actually have.

## Cross-checking two transports

When the same set is extracted twice (e.g. CDP and a browser MCP), diff the text after stripping the UTF-8 BOM
and collapsing whitespace. Expect exact equality for normal logs; a mismatch almost always means one side
truncated - in-page `innerText` caps out well below a multi-megabyte log, so giant logs must come from the
request-context transport.
