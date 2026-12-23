---
name: github-actions-log-access
description: "Fetch GitHub Actions logs cheaply: routes, costs, pitfalls."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [windows, macos, linux]
metadata:
  hermes:
    tags: [github, actions, logs, rate-limits, browser]
    category: software-development
    related_skills: [github-actions-triage, chrome-devtools-mcp]
---

# GitHub Actions log access

## When to Use

Any request to read, grep, bulk-collect or audit GitHub Actions logs — a single failing
run, "check the logs for weird issues", or "latest + previous logs for every workflow".
Also use it the moment the REST budget is exhausted, because one of the routes below costs
zero API calls.

## Pick a route by cost, not by habit

Measured with `rate_limit` deltas on a real repo:

| route | API calls | works when quota = 0 | granularity |
|---|---|---|---|
| `GET /repos/{o}/{r}/actions/runs/{id}/logs` (zip) | **1 per run** | no | whole run, every job |
| `gh run view <id> --log` | **3 per run** | no | whole run |
| browser: `/{o}/{r}/suites/{suite}/logs?attempt=1` | **0** | **yes** | whole run, every job |
| browser: per-job "View raw logs" blob | 0 | yes | one job per URL |
| run IDs from `/{o}/{r}/actions/workflows/{file}` | **0** | yes | discovery only |
| browser/HTML actions search (Route D) | **0** | yes, no token at all | per-workflow run list: run id, number, conclusion, duration, createdAt |
| `gh run list --workflow X` per workflow | 1 per workflow | no | discovery only |
| stored logs on a collector host (ssh, `logs/<run>/<job>.log.gz`) | **0** | **yes** | whatever a previous pass saved |
| `raw.githubusercontent.com/<o>/<r>/<ref>/<path>` | **0** | **yes** | any committed file at any ref — including a fix branch's generated output |

**Default to the run-zip endpoint.** `gh run view --log` is fine for one run you are
debugging; it is the wrong tool multiplied across hundreds — a 388-workflow x 2-run sweep
costs 2,716 calls that way versus 780 via run-zips. For anything recurring, do not re-fetch at all:
archive once into the repo and read files thereafter — design and measured pitfalls in
`references/log-archive-collector.md`.

Confirmed equivalence: `GET /repos/{o}/{r}/actions/runs/{id}/logs` returns the same
`logs_<n>.zip` (Content-Disposition filename identical) the browser gets signed from
`results-receiver.actions.githubusercontent.com/rest/runs/<run-uuid>/logs`, and
`GET /repos/{o}/{r}/actions/jobs/{job_id}/logs` returns the same per-job text as the
`productionresultssa*.blob.core.windows.net/actions-results/<run-uuid>/workflow-job-run-<job-uuid>/logs/job/job-logs.txt`
blob. The internal run/job UUIDs are opaque and the SAS signature cannot be forged, so never
try to construct those URLs — the API endpoints are the stable authenticated equivalent
(1 core call each, no expiry).

**REST and GraphQL are separate 5,000/hour buckets; only REST runs out.** `gh pr list`/`gh pr view`, issue
queries and check-run annotation reads bill GraphQL. **Do not plan a GraphQL fallback for run or job lists:**
the `Repository` type exposes neither `workflow` nor `workflows`, so per-workflow runs have no GraphQL path at
all — a schema error (`Field 'workflow' doesn't exist on type 'Repository'`), not a quota problem. GraphQL still
answers check-runs per commit and blob reads from the corpus repo; everything under `/actions/...` is REST or
an anonymous/browser route, so budget core calls (or schedule the pass after `resources.core.reset`) rather than
searching for a query shape that does not exist. `/actions/runs*`, `/jobs`, log zips and `gh run view --log`
bill REST core. When core reads 0 the triage half still works, so check both before telling anyone the API is
dead:

```bash
gh api rate_limit --jq '.resources.core | "rest=\(.remaining) reset_in=\((.reset-now)/60|floor)m"'
gh api graphql -f query='{rateLimit{remaining}}' --jq '.data.rateLimit.remaining'
```

A **separate anonymous pool of 60 requests/hour** costs nothing to use: send the same `/actions/...` URLs with
no `Authorization` header at all. It answers most "why didn't it run" questions — `/actions/workflows/{file}`
(registration time, `state`), `.../runs?per_page=5` (`total_count`, per-event split, newest conclusion) and
`/actions/runs/{id}/jobs` (per-step conclusions and timestamps). Verified against a repo whose PAT sat at 0/5000
core: all three answered anonymously, which is cheaper than HTML scraping (Route D) when the question is
metadata rather than log text.

A full-fleet pass (every workflow plus its log) costs 500-800 core calls, so it cannot share an hour with a
second one — and a PAT is a per-USER bucket, so parallel agents drain the same window. When you fan out a review
to subagents, hand each child already-collected local files (a per-workflow JSONL of latest runs, the YAML tree)
and state in its brief that any `gh` call is a task failure; a child that "just checks the run" spends the same
budget you are sweeping with. Record which run ids you
already pulled (a JSONL keyed by run id) and read it before re-fetching; the commonest waste is a second pass
re-reading archives the first pass had already parsed and reported on.

**Writes bill the same core bucket, and a per-workflow review record is expensive: 2 calls per file**
(`GET /contents/<path>` for the sha, then `PUT`). A large `PUT` whose body carries a file's full base64 (`-f content=…`) also exceeds the Windows argv limit once the file grows — WinError 206 "filename or extension is too long", which reads like a tool bug but is your command line. Pass the JSON body from a file instead: build `{message, content(base64), sha, branch}` and run `gh api -X PUT repos/O/R/contents/<path> --input body.json` (argv stays tiny regardless of file size). A pass that writes `WORKFLOWS/<slug>/REVIEW.md` plus
`CLAIMS/<slug>.json` for 10 workflows spends ~40 core calls — more than its 10 log pulls — so a
review-and-record sweep is REST-bound by its WRITES, not its logs. When core runs low, degrade in this order:
(1) keep the tracker-sheet write, because the Sheets/connector quota is separate from GitHub REST and still works
at core 0; (2) drop the repo `PUT`s and record them as deferred; (3) replace live `gh run view` pulls with Route E2
artifact conclusions. **Label each verdict with the evidence class it rests on** — `log-verified` versus
`conclusion-only` — instead of reporting a metric sweep as "reviewed with logs". Writing "GREEN" off a recorded
activity conclusion is defensible; describing that as log review is not. `metrics-only` = per-workflow durations (`updated_at − run_started_at`) plus fail/skip counts and latest conclusion from the **anonymous** `…/workflows/{file}.yml/runs?branch=main&per_page=10` list — the right stopgap when authenticated core is 0, but run LOGS (cache hits, real error text, per-step cause) still require auth, so mark that detail OWED and backfill on reset rather than reporting those workflows as fully reviewed. **Advance a reviewed-progress ledger only for slugs whose fetch returned HTTP 200.** A 403/rate-limited row is NOT reviewed — counting it silently moves the cursor past work never done (a whole batch of rate-limited rows written as reviewed had to be reverted). Parse the status and treat non-200 as pending; when core is 0 mid-sweep, stash the pending doc-append fragments in a local file and flush them (via `gh api … --input body.json`) once core returns. Consequence for detail: a bare
`conclusion: cancelled`, especially with zero log lines, is not a pass and not a red — it is a run with no verdict,
so record it as needing follow-up (likely a `concurrency` cancel or `timeout-minutes`), not as green.

**Waiting for a run costs one call per poll — poll the RUN, never the list.** A verification loop that re-reads
`/actions/workflows/{id}/runs?per_page=100&page={1,2,3}` every 30 s spends 3 calls per poll and answers exactly what
`GET /repos/{o}/{r}/actions/runs/{id}` answers with 1 (`status`, `conclusion`). Measured: a few such loops plus
repeated per-sha lookups drained a 5,000/hour core budget to 0 and left several consecutive work cycles unable to
read a single endpoint — the verification loop cost more than the work it was verifying. Budget the ANSWER, not the
effort: checking N commits is **N calls** (`commits/{sha}/check-runs`, one per commit, full 40-hex sha), and one
run's state is **one call**; if a plan to settle a yes/no needs more than ~50 calls, the plan is wrong. Stop at
~200 remaining rather than at 0 — at 0 every endpoint returns empty, and an empty list reads as a real finding.

**Per-commit check state is ONE GraphQL point, not N REST calls.** "Is PR #1549's guard green yet" and "what
conclusion did each workflow reach on this sha" are check-run questions, so ask them of GraphQL: one query per
commit returns every app's suites and runs (measured `rateLimit.cost = 1`, GraphQL still at 4,952/5,000 while core
was down to 1,937). `gh pr checks` and `/commits/{sha}/check-runs` are the REST-shaped way to answer the same
question and cost more per commit — but they are the ONLY route when GraphQL itself is failing (HTTP 502 from
`api.github.com/graphql`), which happens often enough on a busy repo to plan for. Two consequences of that outage:
`gh pr list --json statusCheckRollup` returns an empty list rather than an error (an empty answer reads as "zero
open PRs" — verify with `gh api repos/{o}/{r}/pulls?state=open&per_page=100` before reporting any PR count), and
per-PR red checks need `gh api repos/{o}/{r}/commits/{sha}/check-runs?per_page=100` plus the `details_url`
(`.../runs/<id>/job/<jid>`) to recover the run id. When two checks share a name (e.g. two `guard` jobs),
`gh pr checks <n> --repo {o}/{r}` lists both with their own job URLs — take the failing one's URL instead of
guessing. Full verdict workflow (whose fault is a red check, base-YAML/PR-head-skew, blind-gate shapes): the
`github-actions-triage` skill's pr-check-forensics reference.

```bash
gh api graphql -f query='query($o:String!,$n:String!,$sha:String!){rateLimit{cost remaining} repository(owner:$o,name:$n){object(expression:$sha){... on Commit{checkSuites(first:20){nodes{app{name} status conclusion checkRuns(first:50){nodes{name conclusion}}}}}}}}' \
  -f o=OWNER -f n=REPO -f sha=SHA
```

Ready-made wrapper: `%LOCALAPPDATA%\hermes\scripts\gha_cache.py` (a copy ships with this skill as
`scripts/gha_cache.py`, so it can be re-installed on another host) — `rate` (both pools), `checks <repo> <sha…>`
(GraphQL, 1 pt each), `runs <repo> [--ttl 300]` (REST behind a disk TTL cache under
`%LOCALAPPDATA%\hermes\cache\gha`). Verified: running `runs` twice inside the TTL prints `cache_hit=True` and
costs zero calls. Wrap every recurring sweep in that cache before optimising anything else — a repeated audit
should be free, not merely cheaper.

Before publishing a review that quotes log lines, run `scripts/verify_log_quotes.py <sections_dir> <logs_dir>`:
it asserts every ```log fenced block against that run's own log (ANSI stripped), rejects elided quotes, and reports
prose/artifact sections as unasserted instead of pretending they were checked.

Zero-API levers worth pairing with it: **actionlint** validates workflow YAML and expressions locally (catches
the class of mistake that otherwise burns a run to discover), and **act** executes workflows locally in Docker
— useful as a smoke test, useless as a substitute for a hosted runner, since services, secrets and runner images
do not reproduce.

## Self-hosted runners: measure utilisation before crediting them with savings

A local runner pool does **not** reduce API calls. It moves compute off the hosted bill; run history, job metadata and log
text still come from GitHub. The one pattern that genuinely saves quota is a **collector job scheduled onto the self-hosted
runner** that fetches each failure once on its own `GITHUB_TOKEN` and commits the result to the repo — afterwards any number
of agents read the archive for zero calls.

To answer "are our runners actually being used", three measurements, cheapest first:

```bash
gh api repos/O/R/actions/runners            # registered runners + status + busy + labels
grep -c 'Running job' ~/runner*/_diag/Runner_*.log      # per-runner job counts, all-time and today
```

and an inventory pass over the workflow files for `runs-on:` (`self-hosted` vs `ubuntu-latest`). The gap that matters is
**inventory, not capacity**: a pool can be idle while most of the estate is pinned to hosted runners. Quote the three numbers
together (registered / jobs executed / workflows that can reach them) or the utilisation claim is unanchored.

- **A runner directory is not a registered runner.** A stale install whose last job predates the current pool is still on
  disk and still greppable; match directories to the `/actions/runners` names before counting it.
- **Two units can own one runner directory — that, not the runner script, is the usual cause of duplicate listeners.**
  The journal tells you: `A session for this runner already exists.` plus `Runner connect error: Error: Conflict.`
  Read each listener's `/proc/<pid>/cgroup`: if one sits in `gx10-runner-b.service` and another in `runner-b.service`,
  two user units point at the same `WorkingDirectory`. Enumerate with
  `for f in ~/.config/systemd/user/*.service; do grep -m1 '^WorkingDirectory=' $f; done | sort | uniq -d`, disable the
  duplicate (`systemctl --user disable --now`), move its file aside, then kill the stray listener by cgroup. Keep exactly
  one unit per runner directory.
- **Use `KillMode=control-group` (the default), never `KillMode=process`.** With `process`, a restart kills only `run.sh`
  and leaves `run-helper.sh` + `Runner.Listener` alive, so every restart adds a listener competing for the same runner
  identity. Verify the unit after any restart: `systemctl --user show -p KillMode --value <unit>`.
- **Count listeners with `ps`, not `pgrep -f`.** `pgrep -fc '<dir>/bin/Runner.Listener run'` matches the shell running
  your own probe, so a single healthy listener reports 2 and a real duplicate reads as 3. Use
  `ps -eo pid,ppid,cgroup,args` filtered with `index($0,pat)`, or read `/proc/<pid>/cgroup`.
- **Confirm a no-arg `run.sh` is not in its interactive loop** before blaming it: the `while :` branch only runs when
  `RUNNER_MANUALLY_TRAP_SIG` is set (that is `svc.sh`'s mode). `tr '\0' '\n' < /proc/<mainpid>/environ | grep RUNNER_`
  settles it, and a single-shot `run.sh` rules that hypothesis out in one command.
- **The job log is still on GitHub, never on the runner.** `_diag` holds runner diagnostics only and `_work` holds job
  workspaces — measured `find _work -name '*.log'` returned 0 files, so "read the log off the runner" is not a shortcut
  and moving a job to the pool does not reduce log-fetch calls.
- **Label mismatch is the silent killer.** An architecture-specific label (`ARM64`) silently fails any job that installs a
  prebuilt x86-64 binary — check the runner logs for `exec format error` / `cannot execute binary` before moving or blaming
  workflows, and migrate pure-Python jobs first.
- **`cache: pip` on the pool is unrelated to quota.** Actions cache is a separate service; see the caching rule in
  `gha-review-corpus/references/pr-review-decisions.md`.

## Route A - run-zip (default)

```bash
TOK=$(gh auth token)
curl -sL -H "Authorization: token $TOK" \
  -o run.zip "https://api.github.com/repos/eltonaguiar/findtorontoevents_antigravity.ca/actions/runs/RUN_ID/logs"
unzip -o run.zip -d run_logs/
```

One call yields every job. Entry layout: `{job}/{n}_{step}.txt` per step plus
`0_{job}.txt` (the continuous log) and `{job}/system.txt`. Grep the step files to locate a
failure; read `0_{job}.txt` for the continuous stream.

Run IDs are free: `/{o}/{r}/actions/workflows/{file}` lists 25 newest-first, and the first
one matches the API's latest run. Anonymous pagination of `/{o}/{r}/actions` stops at 50
workflows, so use `gh api /actions/workflows` (4 calls for ~390) for full coverage.

## Route B - browser suite link (quota exhausted)

The URL shape is:

```text
/{o}/{r}/suites/{suite_id}/logs?attempt=1
```

**It is not reliably in the page's HTML, and it is not token-free.** Measured from the repo-owner view:
`document.querySelectorAll('a[href*="/suites/"]')` returned **0**, no `check_suite_id` appeared anywhere in the
148 KB page source, and the visible buttons were `Cancel`, `Create status badge`, `More items`, `Re-run all jobs`,
`Delete all logs` — the archive entry lives inside the `More items` menu and renders only on click. Fetched with a
plain HTTP client (no session cookies) the same `/suites/.../logs` URL returns **404**: it authorises against the
logged-in browser profile, so "works with no token" is true only inside the CDP session.

Consequence: Route B is a browser-session convenience, not a cheaper Route A. For bulk work spend the one call per
run on Route A rather than ~4 s of page render per run — and never script clicks across many run pages, because a
stray click on that page can open a re-run dialog.

## Route D - actions search payload (no token, works on deleted workflows)

`/{o}/{r}/actions?query=workflow%3A"<name>"` is server-rendered with the whole run list embedded as
`{"payload":{"allWorkflowRunsRoute":{"workflowRuns":[...],"totalCount":N}}}`. Parse it with
`json.JSONDecoder().raw_decode(html[html.find('{"payload":'):])` and read
`state.status` / `state.conclusion` (`WORKFLOW_RUN_CONCLUSION_SUCCESS`), `id`, `runNumber`,
`createdAt.timestamp`, `timing.text`, `workflowFilePath`. Also works for `query=is:queued` and
`is:in_progress`, which is the cheap way to prove nothing is stuck.

Why it matters: it needs no token, survives a dead/rate-limited PAT, and still lists runs for a workflow
file that was **deleted** (search by `name:`, not path) - the run history outlives the YAML. Conclusions
from here are GitHub's recorded state, not a re-run, so say so when the claim is "this workflow is green".

**Run ids with no token at all:** `/actions?query=is%3Afailure` (also `is:success`, `is:queued`) is plain
HTML — regex `/actions/runs/(\d+)` for ~25 newest failing ids and dedupe. Group them by reading each run
page's `<title>` (`<title> · owner/repo`), but note that for PR-triggered runs that title is the **PR/branch
title, not the workflow name** — label it as such instead of reporting "the workflow X failed 8 times".

**What does not work**: the run page (`/actions/runs/{id}`) is React and the text scan finds no
`conclusion` at all; run logs behind it say `Sign in to view logs` even on a public repo. And a token in
the git credential store can still be valid while `gh auth status` reports the keyring token invalid -
`printf 'protocol=https\nhost=github.com\n\n' | git credential fill` returns a usable PAT, but the same
user id may already be at 0/5000 core calls, in which case drop to Route D rather than retrying.

## Route C - raw blob URL (one job, right now)

`View raw logs` yields a signed Azure blob:

```text
https://productionresultssa16.blob.core.windows.net/actions-results/<container-guid>/workflow-job-run-<job-guid>/logs/job/job-logs.txt?<SAS>
```

- Fetchable with plain `curl`, no auth — the SAS is the credential.
- The **path is stable per job**; only the SAS rotates, on a ~10 minute window (`st`/`se`).
- It **cannot be derived**: `sig=` is an HMAC over the resource and expiry using a key you do
  not hold, and both GUIDs are opaque. It must be issued by an endpoint or the UI.
- Being per-job, caching the path buys nothing — a fresh SAS is required anyway.

Use it for a single job you are inspecting immediately. Never build a bulk pipeline on it.

## Route E - logs a collector already saved (zero calls, fastest)

When a tracker/collector on another host holds `logs/<run_id>/<job_id>.log.gz`, read those before spending a
single API call. The whole census can be a `zcat | grep` over ssh.

- **Bulk-pull hundreds of logs in ONE transfer with `tar --files-from`.** A tar command with 800+ literal
  paths exceeds the Windows command-line limit (WinError 206, "filename or extension is too long"); an ssh
  argv of 873 paths dies the same way. Build a local list of absolute log paths, scp it to the host, then
  run `cd / && tar -czf /tmp/out.tgz --ignore-failed-read --files-from /tmp/paths.txt` and scp the tarball
  back. Write the paths file with `newline="\n"` — a Windows-written CRLF list makes every remote path end
  in `\r` and fail with `Cannot stat: No such file or directory`. `--ignore-failed-read` is required: some
  listed logs will already be pruned, and tar exit 2 on one missing member would otherwise sink the whole
  pull. A `--depth 1`-style shallow list is fine; the remote does not need the repo's history.

- **Stream a manifest in, never bake names into the script.** Job names contain parentheses, quotes and
  `|`, so a generated bash loop dies with `unexpected EOF while looking for matching` at a line nobody can
  see. Send a TSV on stdin to a Python one-liner instead:

```bash
# local: build payload  run_id \t job_name \t log_path  (one line per job)
ssh host python3 -c '<script>' <<'PY'
import sys, gzip, re
for line in sys.stdin:
    run, name, path = line.replace("\r", "").rstrip("\n").split("\t")[:3]
    txt = gzip.open(path, "rt", errors="replace").read()
    errs = [l for l in txt.splitlines() if "##[error]" in l]
    print(run, name, len(txt), len(errs))
PY
```

- **`python3 -` reads stdin as SOURCE**, so the payload becomes a syntax error — use `python3 -c '<script>'`
  and pipe the data in, or a heredoc that ends before the data.
- **Strip `\r` on the remote side.** A payload built on Windows carries CRLF; the last field then ends in
  `\r`, and every path fails with `No such file or directory: '...log.gz\r'` — which reads like missing logs
  rather than a transport artifact.
- **A missing file is not a missing run.** Rows whose `log_path` no longer exists (expired upstream, pruned
  collector) must be reported as `log_expired` and re-fetched via Route A, not counted as "no errors".
- **Grep the failing step's block, not the whole file, when you need a cause.** `##[group]Run …` headers mark
  step boundaries; take the last header before the `##[error]` offset (Route A's offset rule works identically
  on a stored log).

## Route E2 - tracker corpus repo's committed artifacts (REST-free, no ssh)

When core REST is 0 AND you cannot ssh a collector host, the corpus/tracker repo (`GHACTIONS`) already
holds the collector's output committed to `main`. Read it through the **GraphQL blob object** — GraphQL is a
separate 5,000/h bucket and stays up when core is drained:

```bash
gh api graphql -f query='query{repository(owner:"O",name:"GHACTIONS"){object(expression:"main:<BASE>/runs/<slug>/run_<id>.json"){... on Blob{text}}}}'
# list a dir: ...object(expression:"main:<BASE>/runs/<slug>"){ __typename ... on Tree{entries{name}} }
```

Per slug: `runs/<slug>/run_<id>.json` carries `{"conclusion": "..."}`, `WORKFLOWS/<slug>/meta.json`
carries `cost.failure_pct` / `cost.runs`, `runs/<slug>/logs/*.log.gz` holds the log excerpts. This keeps a
review moving (conclusion + historical fail %) at zero REST cost. And the tracker **Google Sheet** updates go
through the googledrive connector — a quota separate from GitHub REST — so they also succeed while core is 0.

  **Enumerate and write the tracker Sheet in bounded batches.** Pull the target rows as `row:slug` pairs with one `TEXTJOIN`/`FILTER` formula in a scratch cell (`ARRAY_CONSTRAIN(…,N,1)` to cap the count), paste the returned string into `execute_code` as a literal to review programmatically, then write status back in **≤10 cells per connector call** (the connector hard-caps a batch — ~21 calls errors `too many calls`). In a multi-agent sheet the CLAIMED/status column is rewritten by peers, so a row you set DONE can reappear UNCLAIMED next pass; re-assert it, and treat the sheet as advisory with the repo artifacts as the authoritative record. Resolve a slug's row with a MATCH formula in a scratch cell (`=IFERROR(MATCH("<slug>",<Tab>!A$2:A$458,0)+1,"NA")`), read it back, then write that row — never assume the row index. When the status/assignee and the reviewed-date/note columns are non-contiguous (e.g. `G:H` and `Q:R`), that is TWO writes per row. **Verify every write by READING BACK the range** — `updatedCells`/`updatedRows` report success even when the content is wrong (a misaligned write still matched the cell count), so read-back, not the write response, is the only proof it landed.
  **A bulk paste into the sheet's canvas grid does not land, so do not build a write on the clipboard.** Writing 460
  rows to the clipboard from the page context succeeds (`Browser.grantPermissions` + `navigator.clipboard.writeText`),
  but Ctrl+V into the grid raises Google's *Enable copy, cut, and paste?* dialog and inserts nothing. Read with
  `https://docs.google.com/spreadsheets/d/<id>/export?format=csv&gid=<gid>` — one navigation, the live tab arrives in
  Downloads with the session's cookies — and write through the connector in ≤10-cell batches (or File → Import).
  Re-export immediately before building the write; a CSV downloaded earlier the same day already lagged peers' edits.
  Two arithmetic traps: take the column letter from the **0-based header index** (`FailPct2` at 12 is `M`, so the three
  run columns are N/O/P — an off-by-one files every value under its neighbour's header), and address rows by their key
  column value, never by row number, because a peer's insert shifts everything below it.

- **A committed artifact is a snapshot and can be STALE — a green conclusion there is not green today.**
  The `run_<id>.json` may be an older success than a failure you observed live (measured: `daily-miracle-scan`
  and `daily-picks-snapshot` artifacts showed `success` while their newer live runs had failed). Compare the
  artifact's run id/date against your newest direct evidence; if the artifact predates a known failure, do NOT
  mark the workflow green — carry the newer failure forward (or set NEEDS_ACTION).
- **Directory presence ≠ run data.** `runs/<slug>/` can exist with only a `README.md` and no `run_*.json`
  (the collector never pulled a run); that is `NO_ARTIFACT` (fetch live when quota allows), not a green.

## Route F - job page innerText in the signed-in agent profile (quota = 0, one job)

When you need the *text* of one failing step and the REST budget is 0, the job page streams the log
into the DOM; no zip, no download, no API call. **This works only while the job is running.** A COMPLETED run
collapses its steps and the page body then carries no log lines at all — measured 6.4 KB of chrome and zero log
text. For a finished job use Route G; for an in-progress job this is the only view that exists.

```text
/actions/runs/{run_id}/job/{job_id}
```

Drive the authenticated agent profile on CDP 9240 (`worthlesspieceofshitbrowser` skill), navigate to that
URL, wait for `readyState == "complete"`, then read `document.body.innerText`. It contains the step list with
durations followed by every executed step's log lines. Locate the failing step by name and read forward: the
useful lines (`ERROR: …`, `Error: Process completed with exit code N`) sit just above the annotation block.
Quote two things from it — the step's own duration (`0s` proves nothing was attempted) and the exact stderr
line, which is stronger evidence than `Process completed with exit code`.

Use this for one step's words; use Route B/A when you need every job of the run.

Driving CDP 9240 from Python (three things decide whether Route F works at all):

- **Open a fresh target per page: `PUT http://127.0.0.1:9240/json/new?<percent-encoded-url>`.** Reusing a tab
  another client already attached to returns no replies — every command blocks until timeout while a
  different tab's `evaluate` answers fine, which reads as "the log page has no text". Take `webSocketDebuggerUrl`
  from the `/json/new` response and drive only that target.
- **Connect with `websocket.create_connection(url, suppress_origin=True)`.** A normal client sends
  `Origin: http://127.0.0.1:9240` and Chrome rejects the handshake with
  `403 ... Rejected an incoming WebSocket connection`, so no runtime exists at all.
- **Do not gate on `Runtime.enable` / `Page.*` acks — poll instead.** Those calls can time out while
  `Runtime.evaluate` on the same socket still returns values. After navigating, sleep ~6 s and poll
  `document.readyState + '|' + location.href` until `complete` and the expected path, then read
  `document.body.innerText`. One evaluate per poll, short timeouts, reconnect per step if needed.

## Route G - per-job text via the commit-checks route (completed runs, no API)

```text
/{o}/{r}/commit/{head_sha}/checks/{job_id}/logs
```

Returns `200 text/plain` with the full job log — no API call, no zip, no session needed. Verified repeatedly.

- **The job page you land on is a TRUNCATED view, and its own menu names this route — take the href, never build it.**
  A completed job page renders only the expanded/failed step and says verbatim
  `This step has been truncated due to its large size. View the raw logs from the menu once the workflow run has completed.`
  Counting lines there understates the log by an order of magnitude (measured 38 of 409 lines), so a "no error in the
  log" verdict read off that page is a read defect, not a finding. Read the anchor instead:
  `document.querySelector('.js-steps-dropdown-raw-logs').getAttribute('href')` — it carries the sha and the correct id.
  The sibling `.js-steps-dropdown-log-archive` href is the whole-run zip (`/suites/{suite_id}/logs?attempt=N`).
- **`fetch()` on that href throws `TypeError: Failed to fetch` — it 302s cross-origin to
  `productionresultssa*.blob.core.windows.net`, so CORS blocks it even inside the logged-in tab. Navigate a tab to it
  instead:** the redirect is followed, the body is a `text/plain` document, and the entire log is in
  `document.body.innerText` (verified: 410 lines / 36 KB for a job whose page view showed 38). A failed `fetch` here
  means "wrong transport", never "logs unavailable".
- **Strip the runner prefix `2026-12-22T05:25:51.8382211Z ` from every line** before grepping or quoting, or a
  `^Traceback` / `^##[error]` anchor matches nothing.
- Ready-made tool (drive it instead of rewriting the selectors): `tools/gha_logs_via_browser.py` —
  `--run <id> [--grep a,b] [--outdir dir] [--json]`; enumerates jobs from the run page, resolves each raw-logs href,
  follows it in a tab, strips the timestamps and writes one `.log` per job. Measured ~7 s for a multi-job run.

- **Completed jobs only.** While a job runs, this route returns 404 or a zero-byte body; use Route F (the live job
  page) for in-progress work. A zero-byte answer is "wrong route for this state", not "no logs".
- **Take both ids off the run page, never from memory.** `a[href*="/commit/"]` yields the forty-hex `head_sha`;
  `a[href*="/job/"]` (or a regex for `/actions/runs/<id>/job/(\d+)` in the page source) yields the numeric job id.
  A guessed job id returns 404 and reads exactly like a run with no logs.
- Useful when the zip is unavailable (quota exhausted, expired attempt) or when you want one job's text without
  downloading the whole archive: loop the job ids and concatenate.

## Route H - per-workflow scheduled-run list from the Actions UI (quota 0, per-row durations)

`/{o}/{r}/actions/workflows/{file}.yml?query=event%3Aschedule` renders 25 runs with the UI's own duration
text. Unlike the REST `?conclusion=`/`?status=` filters (silently ignored), this `query=` form is applied
server-side — the list really does change when the event term changes — so it isolates scheduled runs at
zero API cost.

The current React UI uses hashed class names, so class-based selectors match nothing (`.Box-row` and
`[data-testid="workflow-run"]` both returned 0 elements). Walk the list items and keep those holding
exactly one run link:

```js
document.querySelectorAll('li')                      // keep li where
  .filter(li => li.querySelectorAll('a[href*="/actions/runs/"]').length === 1)
// → {id: href.split('/actions/runs/')[1].split('/')[0], text: li.innerText}
```

`innerText` then yields `conclusion | #number | event | branch | duration` (`18m 13s`, `1m 4s`, `34s`), so
parse the duration with `(?:\d+h ?)?(?:\d+m ?)?\d+s` and take the LAST match in the row, not the first.

- **Climbing from the run anchor to `parentElement` until the text is "long enough" overshoots to the whole
  list**, so every row reports the first run's status and duration. Anchor the walk at the one-link `<li>`.
- **Write the collected JSON after EACH slug.** Browser-harness locals do not persist between calls, so one
  exception at the end of a ten-slug loop throws away the entire sweep (measured: ten navigations already
  spent, zero data saved).
- **Cross-check with `gh run view <id> --json jobs` once quota returns** before quoting a duration in a
  review: the UI text and the API's step timestamps agree, but the UI gives no per-step split.
- **Never build a run's minutes by zipping statuses with a duration list by index.** Two differently ordered
  lists pair a run's conclusion with another run's time (measured: five of ten cached durations were wrong,
  and one "159-minute" run was 10.6). Compute duration per run object, or take the row's own text.

## Bulk scan without touching disk

For "which of N green runs hid a failure", do not unzip to files — the archives are small and `zipfile` reads them
straight from memory. 218 runs finished in ~150 s with no disk writes and no parse failures:

```python
import io, subprocess, urllib.request, zipfile
TOK = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True).stdout.strip()
for run in runs:                       # dicts with id + workflow name
    req = urllib.request.Request(
        f"https://api.github.com/repos/{O}/{R}/actions/runs/{run['id']}/logs",
        headers={"Authorization": f"Bearer {TOK}", "User-Agent": "audit",
                 "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=90) as resp:
        data = resp.read()             # zip bytes
    if len(data) > 20_000_000:         # guard: skip outsized archives
        continue
    zf = zipfile.ZipFile(io.BytesIO(data))
    for name in zf.namelist():
        if name.endswith(".txt"):
            text = zf.read(name).decode("utf-8", "replace")
```

- **Never hand a zip to `gh api` in text mode.** `subprocess.run(..., text=True)` on the archive dies with
  `UnicodeDecodeError: 'utf-8' codec can't decode byte 0xd4`, and `gh api` has no `--output` flag to redirect it —
  `urllib`/`requests` with the token is the working bulk path.
- **Flush one JSONL row per run** (`run`, `workflow`, `conclusion`, `bytes`, `sha256[:16]`, counts) so a 200+ run
  pass resumes instead of restarting, and so the manifest doubles as evidence.
- `data[:2] == b"PK"` is the cheap check that the bytes really are an archive; some error paths return status 200
  with a JSON body.

## Route I - BrowserOS neo (MCP on :9010), the zero-API route with no CDP session

When the user forbids the REST API (quota politics, not quota) and CDP 9240 is not the
browser you have, drive **BrowserOS neo** over its MCP endpoint. It speaks plain JSON-RPC
over `POST http://127.0.0.1:9010/mcp`, so `execute_code` can sweep hundreds of pages with no
browser tool and no API call. A working sweep ships as `scripts/neo_gha_sweep.py`.

```python
h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
# initialize once; KEEP the mcp-session-id response header for every later call
msgs = post({"jsonrpc":"2.0","id":1,"method":"initialize",
             "params":{"protocolVersion":"2025-06-18","capabilities":{},
                       "clientInfo":{"name":"hermes","version":"1"}}})
sid = resp.headers["mcp-session-id"]           # header, not the body
# then tools/call, parsing SSE: keep lines starting with 'data:' and json.loads(line[5:])
```

Tools that matter: `tabs` (`action: list|new|close`, returns `opened page <id>` — parse the
id), `navigate` (`page`, `url`), `read` (`page`, `format: markdown`). For DOM-level reads use
`evaluate_in_page`, whose argument shape is easy to get wrong: **`page` is REQUIRED** (omitting it returns
`missing field 'page'`), the body goes in **`code`** (not `expression`), **`settle` is a BOOLEAN** — passing
`2.0` fails with `invalid type: floating point 2.0, expected a boolean` — and `maxChars` caps the returned text
(default ~60 K), so raise it for a full log. The `code` string is a function BODY: end it with `return` and
wrap object literals as `JSON.stringify({...})`, because a bare `() => ({...})` returns an uncalled function. Reads are wrapped in
`[UNTRUSTED_PAGE_CONTENT nonce=…]`; strip those markers, and strip the per-line step anchors
GitHub renders (`[24](https://github.com/…/runs/…/job/…#step:5:24)`) before parsing — with
them in place a strict regex over log text matches nothing and reads as "no error".

- **Reads truncate at ~15 KB and spill the full text to disk.** The tail of the message says
  `Full content (N chars) saved to: <path>`; open that path and use it. Without this a long
  job log is cut exactly where the traceback is, and you conclude "no error lines" from a
  page that does have them.
- **Annotations come before logs.** A run page's `## Annotations` block already carries the
  failing step plus messages like `HARD_STOP sources detected` or `Path '…' not uptodate`.
  Read that first: it classifies most reds in one navigation. Only when the annotation is the
  bare `Process completed with exit code N` do you need the job page.
- **Per-workflow latest status, one navigation each:**
  `/actions?query=workflow%3A%22<exact display name>%22` returns that workflow's runs newest
  first, so `rows[0]` is its latest — this is how you answer "did it self-heal" without the
  API. The unfiltered list's conclusion text is a phrase (`completed successfully`,
  `currently running`), not the REST enum, so parse `\n([a-z][a-z ]+?):\*\*(.+?)\*\*#(\d+):`.
- **`?page=N` works on the runs list and NOT on the workflow sidebar.** `/actions?page=2..N`
  on a runs list returns new runs; the same parameter on the landing page's workflow sidebar
  returns the same 50 links forever, so a "443 workflows" denominator cannot be counted from
  it — take the denominator from the tracker or accept the 50 and say so.
- **Fan the sweep out as script runners, not researchers.** The page loop is deterministic, so
  write one script that takes `--names/--offset/--limit/--out` and give each child the exact
  command plus "paste the last 12 lines, do not improvise". Three children covered 99
  workflows in ~2 minutes versus ~5 serially, each writing its own disjoint output file.
- **Close the tabs you opened** (`tabs action=close page=<id>`); neo reuses session groups and
  leaves them behind otherwise.

## What does not work

- **`PUT /repos/{o}/{r}/pulls/{n}/update-branch` requires the FULL 40-character `expected_head_sha`.** An abbreviated sha answers `expected head sha didn't match current head ref` even when the head is exactly that commit, which reads like a PR that moved under you; pass `head.sha` verbatim from `GET /pulls/{n}`. When the base has advanced far enough that the API refuses, rebase locally and push instead — it is the same result with no extra calls.
- **`gh pr create` / `gh pr merge` shell out to the `git` binary; when git is blocked they fail with `fork/exec …git.exe: Access is denied`, which reads like an auth error.** Open/close/merge via REST instead: `POST /repos/{o}/{r}/pulls` with `title`,`head`,`base`,`body` to open, `PATCH /repos/{o}/{r}/pulls/{n}` `state=closed` to close, `PUT /repos/{o}/{r}/pulls/{n}/merge` to merge. `gh pr checks/list/view` (GraphQL) still work — only the porcelain create/merge needs a working git executable.
- `/actions/runs/{run}/logs` and `/actions/runs/{run}/job/{job}/logs` return **404**, both
  anonymously and inside a logged-in session. They appear in the page's own failed requests,
  which makes them look live.
- **`gh api` has no `-o` output flag** — `gh api ... -o file.zip` fails with
  `unknown shorthand flag: 'o'`. Download log zips with curl and the token (Route A), not `gh api`.
- **`gh api` returns snake_case; `gh run list --json` takes camelCase — a filter written for one yields nulls on the
  other, silently.** `GET /actions/runs` objects carry `created_at`, `head_branch`, `workflow_id`, `id`; the `--json`
  flags want `createdAt`, `headBranch`, `databaseId`. `gh api … --jq '… .createdAt'` does not error: every field comes
  back `None`, so a date sort collapses and the obvious next move is to re-page the endpoint (measured: a 30-page,
  ~3000-run walk re-fetched because every `created` was null). Print one raw object before writing the projection, and
  name the field differently per route in code (`created` vs `createdAt`) so the mistake fails instead of nulling.
- **Replaying that archive request with cookies lifted over CDP does not work either.** The endpoint is a
  CSRF-protected POST owned by the run page's own form: with the page's `csrf-token` meta you get **422
  Unprocessable Entity**; with the form's masked `authenticity_token` you get **200 and an HTML body**, not a
  zip. The browser succeeds because the page submits its own form — a replayed request cannot. Stop at the
  first 422 and go to Route A (token) or Route B (page subresource), which both work.
- Playwright selectors `.workflow-run-item` and `[data-testid="workflow-run"]` match **0**
  elements on the current React UI.
- **A run page's job list is not in its HTML.** The jobs panel is a `react-partial` with
  `data-ssr="false"` and an `embeddedData` blob carrying only `{summaryHref, summaryS…}` — regexing
  `/actions/runs/<id>/job/<jid>` returns zero matches, which looks like "this run has no jobs". Job names,
  step names and per-step conclusions exist only behind `gh run view <id> --json jobs` (or
  `/actions/runs/{id}/jobs`). Use the HTML page for the title/timestamp and stop there.
- **The contents API returns an EMPTY `content` field for files above ~1 MB** while still returning 200 with
  `size` populated. Hashing that empty body against a local file "proves" the remote file is empty and sends
  you chasing a phantom. Check `size` and `encoding` first (`encoding: none` = body omitted); to compare bytes,
  download the blob (`download_url`/raw) instead of trusting `content`.

## Pitfalls

- **`timeout-minutes` is ILLEGAL on a job that calls a reusable workflow (`jobs.<id>.uses`); a checker flagging such a caller job as "without timeout-minutes" is a FALSE POSITIVE — do not "fix" it by adding the key.** actionlint rejects the addition (`timeout-minutes` is not an allowed key on a `uses:` job), turning a clean workflow check red — that red is the tell you guessed wrong. The real job and its `timeout-minutes` live in  the *called* workflow (e.g. `_schedule-fields.yml` already carried `timeout-minutes: 5`), so verify there before editing the caller. Fix the gate to exempt `uses:` jobs; never loosen the workflow to satisfy a bad gate.
  **The same gate flags a second expression class worth recognising on sight:** `github.event.schedule` is the cron
  **string**, so `github.event.schedule.dow` / `.hour` fail as `property "dow" is not defined in object type {}`. Split
  the cron string in the shell (`set -- ${{ github.event.schedule }}; day=$5; hour=$2`) instead of asking the event
  context for fields it never had — otherwise the step silently evaluates to empty every fire.
- **The browser is rate-limited too, just on a different budget.** Fetching ~400 run pages over CDP produced 92
  `429` responses mid-sweep while the REST budget sat untouched. A ~1.2 s pause between page fetches cleared every
  one on retry. Pace the browser (~1 request/1.2 s sustained) and read `429` as "slow down", never as "this run is
  unavailable".
- **`##[error]` at line start is the runner's annotation; `::error::` inside a `##[group]Run` body is your own
  script text.** Both land in the same log. The runner form for a real step failure ends with
  `Process completed with exit code N`; a domain message such as `##[error]All X endpoints failed` means the script
  chose to annotate and still exited 0 — a **masked** failure, not a red step. A third shape exists: a digest or
  reporter workflow quoting other runs' errors prints their `##[error]` lines into its own log with no failure of
  its own, so classify before counting.

- **Join a corpus/sweep row to the API by FILE PATH, never by workflow display name.** Sweep inventories key rows by
  filename slug (`ai-tournament-pipeline`), while `/actions/workflows` returns `name` = the YAML `name:` string
  (`AI Tournament Pipeline — Daily Picks + DB Ingest`). Matching slug-to-name reported six workflows as "not in
  Actions" when one of them existed and was merely `disabled_manually`, which turns real coverage into a phantom gap
  (and would equally hide a phantom row as covered). Join on `path == ".github/workflows/<slug>.yml"`. Corollary for
  verdicts: a sweep that labels a `disabled_manually` or file-less row `PROVISIONAL_GREEN` is not wrong under the
  "cites a run id" rule but is wrong as a health signal - `NEVER_RAN` / `DISABLED` is the honest label, and
  file-less slugs should leave the inventory rather than sit in it.

- **`?conclusion=` / `?status=` on `/actions/runs` are SILENTLY IGNORED — verify before trusting any filtered count.**
  `GET /repos/{o}/{r}/actions/runs?conclusion=startup_failure&per_page=100` returns the ordinary newest-first list;
  the parameter is accepted and not applied. Measured: `conclusion=startup_failure`, `conclusion=success`,
  `conclusion=nonsense_value_xyz` and **no filter** all returned the **same 100 run ids**, and the "filtered" set
  contained 0 `startup_failure` (its conclusions were null 47 / success 49 / cancelled 3 / failure 1). Reading that as
  "100 failed starts" produced a fabricated epidemic (3.6/min, later 14.1/min) that had to be retracted twice.
  **Test:** send the request once with an impossible value; if the result set is unchanged, filter client-side by paging
  `/actions/runs?per_page=100&page=N` and counting `.conclusion` in the objects. A run id appearing under two mutually
  exclusive conclusions is never a duplicate run — it is one request you ran twice against the same unfiltered set.
  **`?head_sha=` fails in the other direction: it returns an EMPTY list for commits that do have runs.** Measured:
  `?head_sha=<sha>` answered `[]` for two commits whose runs were in the same endpoint's unfiltered list seconds
  earlier, so "no run for this sha" cannot be read from that filter at all. Ask `GET /repos/{o}/{r}/commits/{sha}/check-runs`
  (full 40-hex sha; an abbreviated one answers `422 No commit found for SHA`) — it is scoped to the commit and
  unaffected by run volume, and `cancelled` there is a verdict of its own, not an absence.
- **`gh run list` omits runs that never started**, so a "0 failures" census is still blind to them even though the
  conclusion filter is useless. Count `startup_failure` client-side; these are usually the guard, lint and test
  workflows, i.e. precisely the ones whose absence makes a repo look healthy.
- **Never run `git merge-base --is-ancestor` in a shallow clone to decide whether a commit is on main.** A
  `--depth=50` clone of a busy repo covers minutes, so a 10-hour-old commit reads as "not an ancestor" and looks like
  a force-push that never happened. Use the compare API instead and read `behind_by`:
  `gh api repos/{o}/{r}/compare/{sha}...main --jq '[.status,.ahead_by,.behind_by]'` — `ahead` with `behind_by: 0`
  means the commit IS an ancestor.

- **Name the failed STEP before reading logs — a red run can have zero failing tests.** `gh run view <id> --log-failed`
emits the failing step's own stdout, so when the gate is a script rather than pytest the output carries no `FAILED`
lines and a test-name regex comes back empty (that empty result is not "no failure"). Ask the API which step died:

```bash
gh api repos/{o}/{r}/actions/runs/{id}/jobs \
  --jq '.jobs[].steps[] | select(.conclusion=="failure") | "\(.number). \(.name)"'
```

One call names the step (e.g. `8. PBO promotion gate (hard) acceptance`), and the same payload shows every later step as
`skipped`, which is how you distinguish "stopped here" from "failed late". Then read that step's block in the log.
**Never attribute a failure from the log's TAIL.** `gh run view --log` concatenates steps in their own order, so the
last lines of a failed run are normally the checkout step's post-cleanup (`Removing credentials config '…'`,
`Cleaning up orphan processes`), not the failing step — a tail read names the wrong step twice over. Note also that
`--log` and `--log-failed` render step names as `UNKNOWN STEP` on some runs, so the step column is unusable and only
`/runs/{id}/jobs` gives reliable step attribution.
- **`/runs/{id}/logs` returns the LATEST attempt only, and a re-run is a different log.** Read `.run_attempt` first; when
  it is >1 the zip is that attempt's, whose step list can be a fraction of the original's because a re-run executes only
  what it re-runs (measured: 52 `##[group]Run` blocks on attempt 1 versus 13 on attempt 2 of the same run). If the
  failing step name from `/jobs` appears nowhere in the zip, you are reading the wrong attempt — fetch
  `GET /repos/{o}/{r}/actions/runs/{id}/attempts/{n}/logs` for attempt *n* instead of re-grepping the same archive.
- **When per-step files are absent, locate the failing command by offset, not by name.** Older or partly-expired
  archives ship only `0_{job}.txt` plus `{job}/system.txt`, so there is no `{n}_{step}.txt` to open. Find the byte
  offset of `##[error]`, take the last `##[group]Run ` header before it — that command is the one that failed — and read
  forward from there. The marker itself usually only says `Process completed with exit code 1`; the actual cause is in
  the group's own output a few lines above, and the *first* such group is often a downstream guard failing because
  earlier steps were skipped, not the primary failure.
- **A run query caps at 1,000 results — a sample is not a census.** `gh run list --limit N` and
  `/actions/runs?per_page=100&page=N` both stop at 1,000 per query. On a repo firing thousands of runs a day one
  sample covers a few hours, so subtracting the workflow names you saw from the registry produces a large "no
  recent runs" set that is pure artifact (measured: 1,000 runs = 21% of a single day, and a "189 silent
  workflows" result was zero once every workflow was queried directly). Query the workflow itself
  (`/repos/{o}/{r}/actions/workflows/{id}/runs?per_page=20`) before calling it stale or silent. **Do not try to
  recover volume from `total_count` — on `/actions/runs` it is a CONSTANT, not a count.** `?per_page=1`,
  `?event=schedule`, and `?event=schedule&created=>=…` all answered the identical **2,500** on a repo producing
  thousands of runs a day: `event=` is silently ignored exactly like `conclusion=` (see the filter bullet below) and
  the number saturates. Count per workflow instead — page
  `/actions/workflows/{id}/runs?created=>={iso}&per_page=100` and stop on a short page — and say "page cap" out
  loud whenever a figure came from a truncated list rather than a per-workflow sum. Full whole-registry audit
  method: `github-actions-triage/references/workflow-registry-audit.md`.
- **A frequency claim needs the cron parsed with comments stripped, then reconciled against delivered runs.**
  A commented-out `# - cron: '*/15 * * * *'` still matches a regex over `cron:`, so a workflow that fires 4/day
  gets published as 96/day. Derive expected runs/day from the live crons (expand minute×hour; a 346-cron estate
  asks for a few thousand runs/day), count delivered runs over a stated window, and only then answer "can the
  frequency be reduced". **Measure the delivered rate as `unique runs / span`, never as "runs in the last 24h from
  one page"** — `per_page=100` caps at 100, so a workflow running 151/day reports 98-100 and the page size gets
  published as a shortfall. Measured that way: 3,619 runs/day asked across 346 crons, the top 20 delivered 97% of
  their combined ask, the busiest workflow delivered 156/day against 176 (89%). Delivery is near-complete, which
  means cutting a cron DOES cut runs proportionally — the opposite of what the capped read implied.
  **Read "live" literally: fetch each `workflow.yml` from
  `raw.githubusercontent.com/<owner>/<repo>/main/.github/workflows/<file>`, never from the corpus's stored
  `WORKFLOWS/<slug>/workflow.yml`.** The stored copy is a snapshot taken at capture time, so a cron that was halved
  afterwards is still counted at its old rate — and the error is invisible because the arithmetic is right on the stale
  input. Measured: three of sixteen workflows in one published `48/day` tier actually ran `12/12/24`, overstating that
  tier by 96 runs/day and turning a 100% delivery rate into a published 88%. Minute fields drift the same way (`40,10`
  stored against `31,1` live), so re-read the whole cron line, not just the hour field. When a slot
  looks missing, check for an in-flight run first — a two-hour delay is DELAYED, not DROPPED.
  **Filter the population by live `state` before publishing any frequency table.** A `.retired` file and a
  `disabled_manually` workflow both still carry a `schedule:` block, so a cron census over stored YAML counts
  asks that can never fire (measured: of 346 scheduled rows, 332 were live-active, 6 `disabled_manually`, 8 not in
  Actions at all; two of them sat at the top of a published tier at 96/day while delivering 0). Quote the
  live-active denominator, and call the number an ASK — never delivery — until you have per-workflow counts.
  **Bucket by hour when the window spans a cadence change or a deploy.** A 24 h total that straddles the edit is
  two regimes averaged: the same workflow read 7,7,7,7,8,7,7 runs/hour in the evening (old `6-59/10` = 144/day) and
  2-3/hour the next morning (new hourly crons ≈ 55/day), so the day total described neither. Histogram the fire hours
  before quoting a rate, and never compare a page-capped sample against the full-day ask — that is how "8% delivery"
  was published from a 1,000-item cap when the real answer was 98-106%.
  **Before proposing a cadence cut, find the threshold the job itself enforces.** A gate that flags a snapshot older
  than 90 minutes cannot run 2x/day: at that cadence it is blind for up to 12 hours, and a stalled input looks exactly
  like a healthy one. The cron IS the sampling rate the limit requires, so a cut is only safe when
  `check_interval << threshold`; quote the threshold beside the proposed cadence or the saving is a blind-gate defect
  dressed as an optimisation. **Never infer a producer or consumer from a path appearing in the workflow YAML** — a
  `data/*.json` named in an "adopt the freshest copy from origin/main" step is a READ, and counting it as a write
  turned a freshness monitor into an "unread output" whose removal would have disabled an alarm. Read the step's
  shell body, not the filename, before pricing any impact. Depth:
  `gha-review-corpus/references/measuring-runs-and-outputs.md` and
  `ci-throughput-and-blind-gates/references/api-measurement-traps.md`.
- **Measure the window in TIME, not in runs, before calling anything stale.** A busy repo's 400 newest runs can
  cover roughly one day, so "no run in the last 400" means "did not run today" — which a weekly or monthly cron
  is supposed to do. Measured: 263 workflows had no run in a 400-run sample; per-workflow confirmation showed
  **71 of the first 72 had run**, 59 within a day, and only 1 had genuinely never run. Derive staleness as
  age-vs-cron-period (suspect at 2-3x the period: monthly +60 d, weekly +21 d, daily +3 d), never as membership
  in a run listing.
- **`gh run list --workflow <file>.yml` can return an empty list for a workflow that exists and has runs.** Pass the
  numeric workflow id (`gh run list --workflow 281986383`) taken from an `actions/workflows` inventory; the same
  filename works in `--log-failed` position, so the `[]` reads as "never ran" and hides a live workflow.
- **`core 0/5000` yields empty results, not errors — check `gh api rate_limit` before believing a null answer.**
  A rate-limited sweep wrote zero-row artifacts for every workflow it touched, indistinguishable from "no data".
  One `rate_limit` call separates them, and `resources.core.reset` gives the epoch to sleep until (a scheduled
  job can wait for `reset + 90 s` and finish the pass unattended).
- **A non-zero `gh api` return is NOT "no workflow" — a per-workflow existence check that fails on a 403 rate-limit masquerades as a missing/`NO_WF` file.** A helper that does `if rc != 0: verdict = "NO_WF"` will write rate-limited workflows into the inventory as residue/discards. Measured: ten `/actions/workflows/<slug>.yml/runs` calls all failed while core sat at 0/5000 and every one was written up as `NO_WF` — the workflows existed. Before assigning "missing"/"404"/"residue", read the HTTP status and body: **403 = your quota** (retry after `resources.core.reset`), **404 = genuinely no file at that path**, **200 with `workflow_runs: []` = exists but no runs on that branch/event** (a real state, not absence). Never let an error branch fold into a data verdict. And resolve a slug to a workflow by **id** from the `/actions/workflows` inventory (match `path` == `.github/workflows/<slug>.yml`, else `name`), then fetch `/actions/workflows/{id}/runs` — the value you have is often the YAML `name:` or a display name, and a filename guess 404s on real workflows.
- **Classify a sub-1.2 KB log result before counting it — three different meanings hide there.** `gh run view
  --log` returns a *status message*, not a log, when it cannot produce one, and each one reads like "the run has
  no logs":
  | size | text | meaning |
  |---|---|---|
  | ~37 B | `failed to get run log: log not found` | the run has **zero jobs** (workflow-level failure, invalid YAML at that sha, or every job `if:`-skipped) — ask `/runs/{id}/jobs` |
  | ~81 B | `run <id> is still in progress; logs will be available when it is complete` | `IN_FLIGHT`, not missing |
  | ~500–530 B | `failed to get run: HTTP 403: API rate limit exceeded …` | **your quota**, not the run |
  Only the 403 case is retryable after reset; the other two need a different route or a later read. A sweep that
  silently lumps these into "no log content" publishes a fake finding list — measure the size distribution first
  (a bimodal `502 B / 34 KB` histogram is the tell) and re-read the small set once quota is back.
  **A RE-RUN in progress makes the whole-run fetch return 0 bytes with no status message at all**, even though the
  earlier attempt completed and its log exists: `gh run view --log` on a run whose `run_attempt` is 2 while it is
  still running wrote 0 bytes, and a cached copy of that path then read as "no evidence". Check
  `.status`/`.run_attempt` from `/actions/runs/{id}` first, keep whatever log you already captured (never overwrite a
  good file with a 0-byte fetch), and fall back to the stored copy or the completed job ids rather than concluding
  the run has no logs.
- **Strip ANSI/colour escapes before substring-matching a quoted log line.** pytest colourises its output, so a
  plain-text quote of a `FAILED ... AssertionError: assert {...}` line never matches the fetched log byte-for-byte;
  the first verification pass then reports a correct quote as unverified. Normalise with
  `re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", text)` and collapse whitespace on BOTH sides before comparing.
  Related: never elide a quote with `...` — an elided quote is unverifiable by construction, so quote the exact
  prefix/suffix that the log contains (see `scripts/verify_log_quotes.py`).
- **Pin `branch=` and `event=` whenever you derive "the last run" of a workflow.**
  `/actions/workflows/{id}/runs?per_page=1` returns the newest run on **any branch and any event**, so a pushed
  branch with a broken YAML makes a hundred workflows look failed on main the same minute. Ask
  `.../runs?event=schedule&branch=main&per_page=1` (or whichever trigger you mean) and prefer the global
  `/actions/runs?branch=main` window, joined by `workflow_id`, for the bulk pass; keep the per-workflow call only
  as a fallback for workflows with no run in that window. Report the branch of every run you call a failure.
- **A `conclusion: failure` with ZERO jobs is a startup failure — attribute it to the YAML, never to the workflow.**
  `/runs/{id}/jobs` answering `total_count: 0` means GitHub never parsed the file (conflict markers, invalid YAML at
  that sha). **The other shape is a PUSH WAVE: dozens of unrelated workflows fail with `jobs: []` inside the same
  2-4 minute window, all on one `headSha`.** Tell them apart before writing verdicts — a wave is ONE upstream event,
  not N defects. Check that the failures cluster by minute and share a head SHA, and that
  `gh run view <id> --log-failed` returns **0 lines** (no step ever ran); then record PROVISIONAL_GREEN with the push
  SHA cited. Counting them as REDs inflates a per-workflow defect list by an order of magnitude and sends the next
  reviewer chasing twenty bugs that do not exist. One such branch can make a hundred unrelated workflows look broken the same minute, so print the jobs
  count before writing the workflow's name next to a failure. **A DUPLICATED KEY inside one mapping is the quieter
  second cause**: `env:` carrying `PYTHONPATH` twice is invalid YAML, GitHub parses nothing, and the run appears with
  0 jobs, no error text and `--log-failed` returning 0 lines — indistinguishable from a conflict-marker parse failure
  unless you run a parser over the file. A commit that fixes such a key usually leaves a comment recording that "the
  duplicate made the whole workflow invalid, so GitHub refused to start any job"; that comment is the fingerprint of
  this class. **The third cause is a key left holding only comments:** YAML resolves `env:`/`secrets:`/`with:` to
  **null** when every child line was commented out, and the Actions schema rejects a null where it requires a mapping
  (`workflow_call.secrets` is the one that bites reusable-workflow templates). Commenting out the children is not the
  same as deleting the key — remove the parent line too, or leave one real child. Detect it before pushing by parsing
  the file and asserting the key is either absent or a dict of the right shape; the run-side tell is identical to the
  other two (path-named run, `total_count: 0`, empty `--log-failed`). Full technique: `references/verdict-relabelling.md`.
- **Check `.state` before assigning any non-green verdict, for the whole class at once.**
  `gh api /repos/{o}/{r}/actions/workflows/{file} --jq .state` returns `active`, `disabled_manually` or `deleted`,
  and a switched-off workflow cannot be `SILENT_FAILURE`, `RED` or `NEVER_RAN` — it is `BY_DESIGN`, with the defect
  kept as the reason not to re-enable it. Batch the check over every row you already labelled non-green (one call
  each, ~20 rows) instead of reviewing rows you have not confirmed are live; measured yield was 1 contradiction in
  19 rows, cheap enough to run every cycle. `state=deleted` rows keep `NEVER_RAN` (accurate), 404 rows are
  file-less residue.
- **Print the FULL ISO date from `created_at` — a truncated `HH:MM` silently relocates a run by weeks.**
  Slicing `created_at[11:16]` to show `08:24` and reading it as "this morning" mis-dated two runs by 13 days and
  changed both verdicts. Always print `YYYY-MM-DDTHH:MMZ`, and sanity-check against run-id magnitude: ids increase
  monotonically, so an id in the `45x` millions beside a `48x` million sibling is days older and cannot be today's.
  When the date contradicts a note, the note is wrong — restate the age before repeating its claim.
- **`total_count` on `/actions/runs` is NOT filtered even when the returned list is.** `?status=in_progress&per_page=1`
  answered `total_count: 67` while the same filter at `per_page=100` returned **17** runs. Count the array (or filter
  `created_at` yourself); quoting `total_count` as a backlog inflates it by exactly what the filter excluded. Same shape
  applies to any filtered runs query — trust the items, not the total.
- **A `queued` run with ZERO jobs is an orphan record, not a queue entry.** `/runs/{id}/jobs` returns `[]`,
  `POST /runs/{id}/cancel` answers `409 Cannot cancel a workflow run that has not been queued yet`, and the same
  workflow has run successfully many times since. These never start, never clear and cannot be cancelled. Before
  reporting queue depth, drop any queued run with no jobs and an implausible age, and say you dropped it.
- **A push can create NO RUN AT ALL — confirm a run exists for the SHA before quoting CI.** Observed once in
efteen consecutive commits: the push landed (`origin/main` == SHA), the commit touched paths the workflow filters
  on, the workflow reported `state=active`, and a sibling workflow (Pages) DID run for the same SHA — yet the
  validator produced no run. Absence is neither a pass nor a failure; it is **unknown**. Check
  `/repos/{o}/{r}/actions/runs?per_page=N` for the SHA, and when there is none, prove the tree with
  `gh workflow run <file.yml> --ref <branch>` on the same head and state that the verdict came from a dispatch,
  not from the push. Never let "I saw no red badge" become "CI passed" — the missing run is itself a finding worth
  writing down.
- **Follow the newest run for a SHA, not the one you triggered.** After a merge or dispatch, a peer's push landing in
  the same `concurrency` group cancels your verification run (`conclusion: cancelled`). Re-list the workflow's runs and
  read the newest whose `head_sha` descends from your commit; while it is still running, report "merged, verification
  in flight" rather than green — the cancelled run is not a verdict. **This applies to the gate workflows themselves:**
  on a storm repo the validator's own runs are cancelled in the same way (measured 21-53 of 300, i.e. ~7-26%), so a
  per-commit "validated" claim is unreliable — say "main's tree was validated at `<head sha>`" and read
  `commits/{sha}/check-runs` for the per-commit fact. That endpoint can also return an EMPTY list for a run that did
  exist and was cancelled, so empty there is "no completed check", not "never ran": confirm against the workflow's
  own run list before writing either. **On a pull request, 0 check-runs on the head sha is its own finding:** an old
  run recorded somewhere on that branch (a red from hours earlier, against files the head has since changed) describes
  a commit the merge button will not use, so report "head never checked" instead of quoting the stale red — and say
  so on the PR when the branch also edits the gate's own config (`actionlint.yaml`), because that merge would bypass
  the gate that governs it.
- **Derive "is this workflow scheduled" from a YAML parse of `on:`, never from a regex over the file.**
  A comment (`# On main-branch pushes / cron: …`), a `workflow_call` input named `schedule`, and a
  `paths:`/prose mention all match `cron:`/`schedule:` text and inflate the population (measured: 10 false
  members out of 345). PyYAML gotcha: an unquoted `on:` key parses as the **boolean** `True`, so read
  `d.get(True) if True in d else d.get("on")` and then `on["schedule"][*]["cron"]`.
- **Post-merge verdicts and per-sha run sets are a `gh run view/list --json` job, and `--repo` is mandatory when the cwd is a different repo.** `gh run view <id> --json status,conclusion,headSha,jobs,...` fails with "failed to determine base repo" outside a git repo and HTTP 404 "failed to get run" when the run belongs to another repository — pass `--repo owner/name` and it resolves. The `--json` field list is strict: requesting a non-existent field errors ("Unknown JSON field: completedAt" — use `updatedAt`), so verify field names first. To see every workflow's verdict on one merge commit, `gh run list --repo o/r --commit <sha> --json databaseId,workflowName,status,conclusion` — one call shows the whole set (e.g. 6/6 success post-merge) instead of fetching each run separately.
- **Per-job log fetch: Python `urllib` gets 401 from the redirect, `curl -sSL` does not.**
  `GET /repos/{o}/{r}/actions/jobs/{job_id}/logs` 302s to a signed Azure blob; urllib re-sends your
  `Authorization: Bearer …` header to that URL and the blob rejects it (`401 Server failed to authenticate`).
  Use `curl -sSL -H "Authorization: Bearer $TOK" -o job.zip <url>` — or fetch the whole-run zip — and read the
  returned bytes as a zip (`PK`) or as text. A 200 KB to 2 MB text blob with a UTF-8 BOM is a plain job log.
- **The per-job endpoint can return ZERO BYTES for a job that definitely ran — one call up a level gets it.**
  `GET /actions/jobs/{job_id}/logs` returned 0 bytes for a step whose conclusion was `failure`, while
  `GET /actions/runs/{run_id}/logs` on the same run returned a 664 KB zip holding `0_<job>.txt` and
  `<job>/system.txt` for every matrix leg. A zero-byte job log is not "no log" and not an expired log — it is
  the wrong endpoint, so re-ask at run level before reporting the job as undiagnosable.
- **In a pytest log the cause is in the `=== FAILURES ===` section, not beside the `FAILED` progress line.**
  The progress line (`… ::test_x FAILED [ 65%]`) is followed immediately by the *next* tests' `PASSED` lines, so
  printing its neighbourhood yields context and no assertion. Jump to the `=========== FAILURES ===========`
  header and read the `____ test_name ____` block under it (file:line, `assert`, `E   Left contains…` / `E   assert {…} == {…}`),
  or take the node ids from `short test summary info`; one block per failing test, in the order they ran.
  For a matrix run, read one leg only — identical failures on 3.11 and 3.12 mean an interpreter-independent
  defect, and diffing the legs adds nothing.
- **Read the failing file at the RUN's head sha, not at `main`.** A red run is a statement about one commit; a
  peer can rewrite that test minutes after the run starts, so diagnosing from the default branch yields either a
  fix for a failure already gone or a "still open" verdict for one already closed. Fetch the file at
  `head_sha` (`raw.githubusercontent.com/{o}/{r}/{head_sha}/{path}` — abbreviated sha works — or
  `gh api repos/{o}/{r}/contents/{path}?ref={head_sha}`), diff it against `main`, and when they differ report
  "fixed by `<commit>` at `<time>`" as a correction rather than re-reporting it as open. Same rule for the
  workflow YAML you are reasoning about: read it at `?ref=<head_sha>`, never the default branch. Depth:
  `github-actions-triage/references/head-sha-forensics.md`.
- **A "file not found" in a job is usually a STALE WORKSPACE, not a dead path — prove it at the run's sha.**
  `python: can't open file '<workdir>/x.py'`, `FileNotFoundError: … 'x.php'` and `cd: dir: No such file or
  directory` all read as a broken reference. Run `git cat-file -e <run-head-sha>:<path>`: rc 0 means the file
  WAS in that commit, so the checkout is stale/partial (the log's workdir being a self-hosted
  `/…/<runner>/_work/<org>/<repo>/<repo>/…` confirms it) and the fix is the runner/checkout, not the workflow.
  Checking `origin/main` instead of the run's own sha gives the wrong answer in both directions. Before writing
  any root-cause list, classify each red — stale workspace / exit-by-design alert / geo-blocked source (HTTP
  451) / DB throttling / real defect — because one measured pass over 14 reds found only 3 to be defects of
  their own workflow. Ladder, discriminators and fix directions:
  `references/red-run-classification.md`.
- **On a storm-commit repo, your commit's push-triggered CI will be `cancelled` — verify with `workflow_dispatch`.**
  A repo whose bots push every ~15s cancels the in-flight test run for your sha before it finishes (observed:
  `CI Tests` cancelled on 3 of 4 workflows for one commit), so "no verdict" is not "red". Dispatch the same
  workflow on `main` (`POST /actions/workflows/<file>/dispatches {"ref":"main"}`) when its own concurrency is
  keyed per sha for `workflow_dispatch` — that run cannot be cancelled by later pushes. Then prove YOUR tests
  ran by grepping the fetched log for the test node ids and the gating summary (`9781 passed, 67 skipped, 87
  deselected`), instead of quoting only `conclusion: success`.

  **Quantify the storm before editing triggers.** Sample ~20 completed runs and tally conclusions: a large
  `cancelled` share means that fraction of commits got no verdict — a gate shape, not flakiness. Compare the job's
  `max(legs)` wall clock against the median gap between code commits (both cheap, from `/jobs` and `/commits`); if
  the suite is longer than the merge interval, cancellations are structural. Measurement routine and fix ladder
  (including `-n auto --dist loadfile` on the non-authoritative leg):
  `ci-throughput-and-blind-gates/references/cancellation-and-run-storms.md`.
- **Empty archives are not fetch failures, and mid-run bytes are not an archive.** A run whose logs expired, or
  which has not finished, returns a few bytes. On the ZIP endpoint those bytes are not a zip at all, so
  `zipfile.ZipFile(io.BytesIO(resp))` raises `BadZipFile: File is not a zip file` — measured: 138 bytes while the
  run was `in_progress`, the full 235 KB archive minutes after it completed. Gate the pull on
  `GET /actions/runs/{id}` reporting `status: completed` before opening the bytes; a small body mid-run is
  `IN_FLIGHT`, never an expired archive. Treat "small zip" as "no logs yet", skip it, and never
  report it as a broken download.
- **A step that logged NOTHING may be buffering, not silent — check the interpreter invocation before concluding the job did no work.** `timeout 840 python script.py >log` runs Python against a pipe, so its stdout is block-buffered (~4-8 KB); the SIGTERM at the cap discards the buffer and a 15-minute run that fetched and processed data leaves a log with zero application lines. The tell is that the log has runner boilerplate, the install steps, and then nothing from the script. Then grep the workflow step for `python ` without `-u`: if there is none, the missing output is a measurement defect, not evidence of an empty run. Fix with `python -u` *and* `PYTHONUNBUFFERED: "1"` at step or job scope so partial output survives every kill, then re-dispatch — the same job that "produced no prices" starts printing its per-scan counters, which is what lets you tell a data outage from a predictor finding nothing.
- **Logs echo the whole script — and the echo is indistinguishable from output by substring.** Grepping for
  an error string matches the `run:` block whether or not it executed; a green run's log contains the literal
  text `::warning::FTP credentials not configured. Skipping deploy.` because the script body is printed before
  it runs. Two discriminators, use both: (1) count the form GitHub itself emits — `##[warning]` / `##[error]`
  at line start, not the `::warning::` you wrote — measured zero on a run whose substring hits read as three
  warnings; (2) read a probe line the job prints for its own benefit (`host: set; user: set; pass: set` states
  which branch ran); (3) **filter on the literal caret prefix `^[[` — `gh run view --log` renders ANSI as the TEXT
  `^[[36;1m`, not as an escape byte.** Every echoed script line in such a log begins with it and real output never
  does, so `"^[[" in body` is the discriminator. Testing for a real `\x1b` (or stripping escapes first and then
  testing) matches nothing and passes all the script text through as "real output" — measured: a green deploy run
  counted as `3 ::error / 13 ERROR / 34 FAIL` where the true counts were `0 / 1 / 9`, which nearly
  produces a fabricated "masked failure" verdict. Quote the emitted line before calling a green run
  "swallowed a failure".
  **For per-file or per-host accounting, match the emitted RECORD SHAPE, never a bare filename.** A deploy step written
  as a long inline heredoc (a 900-line Python block is common) prints its own `print(f"  [{site}] {n}B -> {path}")`
  source into the log, so a grep for the payload filename counts the script's text and inflates the total by roughly an
  order of magnitude. Anchor on the shape with real values substituted — `\[(host1|host2|host3)\]\s+(\d+)B -> (\S+)` —
  and sum only those matches; that turns the same log into a defensible per-host file count and byte total, which is
  what you need before proposing any deploy optimisation. A count read from an unanchored grep cannot support a claim.
  **Strip the ISO timestamp, then test the MESSAGE for a leading `#`:** an echoed shell *comment*
  (`# Try multiple exchanges …`, `# installed it …`) inside a `run:` block is not an error, but an
  anchored `^#` test fails once the runner prefixes every line with `2026-…T…Z`. Test the part after the
  last tab — `msg=l.split('\t')[-1]`; treat it as benign when `msg.lstrip().startswith('#')` or it
  matches `echo "` / `::warning::` / `[SKIP]` / `Skipped ` — a bare substring scan over the whole line
  (timestamp included) overcounts these and inflates "errors" on green runs.
  **Never decide caching from a log grep — read the workflow YAML.** Two opposite errors this causes:
  `setup-python` with `cache: 'pip'` caches pip while emitting no log line containing the word "cache"
  (a false `NO_CACHE`/perf flag), and a script comment like `# 'Cache save failed … pyarrow'` matches a
  "cache fail" grep while nothing failed (a false cache-defect). Confirm `actions/cache` or `cache:` in
  the workflow step, and read the isolated line, before flagging either; treat grep hits as leads only.
- **Measure an HTTP body with `-w '%{size_download}'`, never by splitting `curl -D -` output.** Dumping headers with
  `-D -` uses bare `\n` on some servers, so `body = out.split("\r\n\r\n", 1)[1]` yields an empty string and every
  endpoint reads as "200 with 0 bytes" — a fabricated outage that survives review because the status really is 200
  (nearly published as a live defect, then retracted). Size: `curl -s -o /dev/null -w '%{http_code} %{size_download}'`;
  content: plain `curl -s`, no `-D`.
- **A 200 with an empty body is usually a silent auth gate — probe three ways before calling it broken.** No key /
  wrong key / correct key classifies it: all three empty = a code path that emits nothing (an include-only
  `db_connect.php` is empty by design); empty without a key and data with one = a working gate; **data with a
  deliberately wrong key = the gate is decorative**, which is a security finding, not a pass. Reading the same path on
  a sibling host (`hostA` vs `hostB`) is the fastest way to see a validator that differs per deployment, and a
  `key=` gate whose comparison only tests `isset()` produces exactly this.
- **A green deploy step does not prove anything was published.** FTP/lftp deploys emit no `Transferring file`,
  `bytes transferred` or `creating directory` lines at all (measured: zero across three separate deploy
  workflows that did upload), so the log cannot evidence what was sent. Verify from outside: `curl -sL <live url>`
  and compare **byte size** to the repo copy — a live file smaller by a constant delta is a stale publication
  even though the step went green. Take the remote path from the workflow's own `cd`/`put` heredoc, never from
  the workflow `name:`: a 404 on the name-derived URL (`/competition/` for a step that writes
  `/STOCKS/competition/`) is a wrong-URL artifact, not a failed deploy.
- **A harness's own `gates_failed: []` / "no failures" field can be a partial reimplementation — empty is not proof.**
  When a parity or gate test exits 1 while reporting zero failing gates, the diagnostic categoriser is usually
  a hand-copied subset that omits the gate that actually fired (measured: `hc_parity_test.js::classifyFailure`
  covered 6 of ~12 JS gates, so a COMMODITY confidence-floor rejection printed `gates_failed: []`). Trust the
  exit code and the pass/fail delta, then bisect the evaluator by varying the one field the pick is near
  (here `confidence` 0.549→0.55 flipped it) instead of believing the empty list.
- **A job killed by `timeout-minutes` shows as `cancelled`.** A duration just under a round
  number (30m17s) means the cap, not a crash. Compute runtime as `updated_at - run_started_at` in minutes and
  compare it to the workflow file's own `timeout-minutes` (ratio > 1 = over cap, 0.8–1 = at the limit). Two traps:
  a page of runs spans months, so an old run whose timestamps straddle a month boundary yields absurd durations
  (thousands of minutes) — clamp to a recent window before quoting a max, or you will report a "187-day run"
  that never existed; and a scheduled job at 0.9x its cap is a skip waiting to happen, which no conclusion field
  will tell you.

  **The bigger cause of absurd durations is QUEUE WAIT, not a month boundary: `startedAt → updatedAt` includes time
  parked behind an environment approval, a concurrency group or a missing runner.** Observed spans of 264,293 min
  (~183 days), 228,727 and 203,567 min on runs whose real work took 1-3 minutes — any one of them poisons an
  "average runtime" column. Rules: prefer job-level `started_at → completed_at`; otherwise drop spans above a ceiling
  (180 min is a safe cut) and state how many you dropped;  publish the **median**, never the mean, for "typical
  runtime"; and when no sane sample exists (0 runs, or a single run that is all queue wait) write `n/a` plus the
  reason. **The overstatement can also come from the other end: a run-level span can outlive its own job.** Measured on
  one workflow, `run_started_at → run.updated_at` gave 260.8 min while the job inside it ran 105.2 — a 2.5x
  overstatement with zero queue wait, because the run record stayed open after the job completed. So a run-level number
  is not a slow-but-real duration, it is an upper bound that can be wrong in either direction; always quote the JOB's
  `started_at → completed_at` (or a step's), and never compare a run-level duration against a job-level timeout as if
  the two were the same quantity — doing that once made a 120-min job look like it was brushing a 145-min cap. A stated blank is honest; an average computed from that data is fabrication. This is also the answer to
  "why is the duration column empty" — the collector skipped implausible spans rather than storing a wrong number.

  **A cancelled-at-cap run is not evidence the work was slow — read the per-step timings before believing
  either story.** `gh run view <id> --json jobs` returns every step's own `startedAt`/`completedAt`/`conclusion`,
  and the useful shape is: compute step `success` in seconds, then the commit/push step `cancelled` after minutes,
  then the post-steps `skipped`. That is a hung push, not a heavy job — the annotation
  (`The job has exceeded the maximum execution time of 10m0s` followed by `The operation was canceled.`) is
  identical either way. Check whether the commit already landed: the log line `[main <sha>] <subject>` before the
  hang proves the work was done and then discarded, which upgrades the finding from "too slow" to "data loss".
  Then read the push script at the RUN's head sha — a hang confined to older runs plus green runs afterwards is a
  fixed defect (`RED->REMEDIATED`, not `RED`), and the same class post-fix usually surfaces honestly as
  `commit/push budget exhausted before backoff`. Name the guard/version boundary in the verdict instead of either
  re-reporting a fixed hang or excusing a live one.
- **Read a run's event from its `Triggered via …` line, never from a keyword search of the page.** The run page
  also carries the workflow's own name and prose, so `re.search(r"schedule|push|pull_request", page_text)` reports
  the wrong event — measured: it labelled a run `schedule` on a workflow whose YAML declares no schedule trigger at
  all (`pull_request`, `push`, `workflow_dispatch` only). A workflow cannot be triggered by an event it does not
  declare, so a keyword hit that contradicts the YAML is proof the read was wrong; re-read the explicit
  `Triggered via` line before saying what fired.
- **Browser downloads pile up** as `file.zip`, `file (1).zip`, `file (2).zip` — rename on the
  way in or a sweep silently re-analyses the same archive.
- **Extract per run id, never into a shared workflow directory.** Two runs of one workflow unpack to the
  same `{job}/{step}.txt` paths, so the second silently overwrites the first and every finding loses its
  run attribution. A latest+previous sweep hits this every time. Either unpack into
  `{workflow}/{run_id}/`, or analyse the zips directly — the run id exists only in the zip filename, so
  reading zips is the safer default when the finding must name a run.
- **Extraction dominates disk.** 249 run-zips extracted to ~1 GB; keep the zips if you need to
  re-extract, and check free space before a 388-workflow sweep. A single verbose pipeline can dwarf
  that: one ML/DNA run expanded to a **147 MB** text log, and `gh run view --log` on the same run wrote
  the same 147 MB. Grep inside the zip (`unzip -p run.zip '*0_job.txt' | grep -m …`) instead of
  extracting everything, and size one job before assuming a full sweep is cheap.
- **Only lines GitHub or a logger marked are errors.** Restrict counting to `##[error]`, logger `ERROR`,
  and tracebacks. A plain substring scan for `error`/`401`/`403` matches inside prices, IDs and echoed
  script bodies, and produces detector counts that look alarming and are meaningless — quote the matched
  line before reporting a class of failure.
- **A traceback HEADER is content-free — a citation needs the exception, the path, or the status.**
  `Traceback (most recent call last):` alone proves an exception was printed, nothing more: code commonly
  catches and logs it, and the run is legitimately green (measured: 13 of 13 traceback blocks across a
  review corpus were bare headers with no `Error`/`Exception` line). Read forward ~6 lines and require one
  of: `Name: message`, a `File "…/x.py", line N`, or an HTTP status. A bare header at the end of the block is
  a caught exception — do not list it as a green-with-errors defect. Likewise `except Exception:` / `pass`
  lines are the script's own text echoed by the runner, and the same held for one `##[error]` set whose whole
  content was other runs' errors quoted inside a failure-digest workflow's own report.
- **"Latest run per workflow" is the highest run id, not the newest file.** A resumed sweep re-fetches
  only new runs, so mtime order mixes a cached older archive in with fresh ones and the analysis silently
  reports on the wrong run. Within a workflow's directory take `max(int(zip_name))`; run ids increase
  monotonically, mtimes do not.
- **GHA corpus derived files (`INDEX.json`, `WORKFLOWS/*/meta.json`) are generated, not hand-edited — regenerate from the tracker/source after any conflict, and never resolve their git conflicts by hand-merging JSON.** Multi-agent edits to the same generated files produce add/add conflicts; a script that stitches the two text halves writes malformed files that still look plausible (measured 2026-12-09: all 442 meta.json came back with a literal `}
=======` fragment at the top, so every JSON parse failed). Recovery that worked: `git checkout <last-good-commit> -- <workflows-dir>` to restore the metas, then re-apply only the fields you own (evidence pointers), then re-run `tools/build_index.py`. Validate with a total parse — count metas that `json.load` — before committing, and rebuild INDEX so the page's verdict counts come from the restored metas.

## Semantic validation of what you fetched

Once the archives are on disk, the useful question is not "did it fail" but "what did it actually
resolve, compute and write". The full checklist — endpoint-vs-symbol classification, the status codes
that are routinely misread as "symbol not found", the metric thresholds that cannot be real, the
produced-nothing markers, and the parsing traps that turn prose and price rows into fake tickers — is
in `references/semantic-log-checks.md`. Read it before reporting any "symbols are failing" or
"N workflows have errors" number — and before calling a producer idle or empty, which is usually a
threshold above the attainable range rather than a quiet market: quote one sample line per class first,
and drop any class whose sample does not survive reading.

## Auditing a green run

Scheduled-workflow reviews have their own required shape — performance vs queue time, caching, skipped-run
attribution, evidence class, `RED->REMEDIATED`, and the sheet hand-off block:
`references/scheduled-workflow-review.md`.

A green run still has to be checked before it can be reported as coverage. Four numbers decide it:
`deselected`/`skipped` in the pytest summary, the **executed** count of any non-blocking companion
job, the gate module's own coverage row, and whether an absent `PASSED` line means dropped or merely
run outside pytest. Full recipe: `references/green-run-audit.md`. Two rules from it are load-bearing:

- **A lint step that prints nothing on success is not evidence of anything.** "checked 420 files, clean"
  and "glob matched nothing, linted empty stdin" produce byte-identical logs, so a green actionlint/
  yamllint/eslint step cannot be distinguished from a vacuous one. Make the step self-report — echo the
  binary version, the matched file count, and a sentinel line after the run — and fail below a floor
  (e.g. `< 300` files). Verify the floor can fail by dispatching the workflow on a throwaway branch whose
  glob points at a missing directory: expect red with the count, then delete the branch.
- **Before calling a workflow gate flaky, diff its CONFIG, not just the workflows.** actionlint reads
  `.github/actionlint.yaml` (or `.yaml`/`.yml` at the project root) and a `paths: <glob>: ignore: [...]`
  entry is **file-scoped**, whereas a `-ignore <regex>` flag on the command line is **global** and will
  suppress the same message in every file. Two runs of one gate over what looks like one tree can differ
  purely because the config changed between them — check `gh api repos/O/R/commits?path=.github/actionlint.yaml`
  and compare the commit timestamps against the run start times before spending a run on a "flake".
  A global `-ignore` duplicating per-file config entries is a masking bug: it hides the same message in
  files the config deliberately left un-exempted.
- **Never quote "N passed" without the deselected count.** Deselected tests cannot fail because they
  never run, and the exclusion list usually lives inline in the workflow, so reconcile its entry count
  against pytest's number rather than trusting either alone.
- **One successful side effect does not make a run green — check the others in the same run.** A run that logged a
  successful macro write also logged `[utils] ERROR: POST ingest_regime: Error — Missing market data` and still
  concluded success, because that step carried `continue-on-error: N`; promoting it on the strength of the success
  alone was wrong. Before promoting a green run, scan the whole log for `ERROR`, `Exception`, `Traceback` and
  `failed` — not only `##[error]`/`::error::` — and treat each producer that can fail independently as its own
  claim. A disclosed `WARN` (a 500 from an endpoint the step just published) is a caveat on a green run, not a red
  step; an undisclosed failure behind `continue-on-error` is a silent failure.
- **A notice is not a verdict.** A visibility job that emits `::notice::... skipped at collection` and
  exits 0 has executed nothing; report the executed count, not the job's existence.
- **A companion step that swallows its own diagnostics can silently run zero tests.** A "non-blocking"
  or "visibility" step that pipes the collection command's stderr into `/dev/null` and exits 0 when
  nothing was collected is a no-op wearing green: pytest exits 0 with "no collectors" and the guard
  never sees why. When auditing such a step, check for (a) `2>/dev/null` on the collection command,
  (b) an `exit 0` path when the collected/runnable set is empty, and (c) a `--deselect` list whose
  node ids match no collected test — a stale id is silently ignored, so N listed ids can match 0 tests.
  The fix direction: capture the stderr to a file and echo it when the collected count is 0, exit 1
  when the runnable set is empty and the list is non-empty (keep `continue-on-error` if the step is
  truly non-blocking), and prune stale deselect ids.

## Verifying a fix — and the traps that waste the cycle

- **Count the defect string across runs; a green conclusion is not movement.** A dispatched run on the fix branch proves the workflow still starts — nothing more. Grep the fix run for the exact defect token you are removing and compare the count against the pre-fix run (`211 -> 70 -> 0` over three attempts here). The first patch of a multi-call-site defect commonly leaves the counter UNCHANGED, and that flat count is the finding: it proves the call site you patched is not the one producing the noise. Re-locate by symbol — the remaining occurrences name their own symbols (`symbol: SPY|IVV|VOO` for funds, `-USD` for crypto) — then patch that site and re-dispatch. Never promote the PR or the sheet row on "the run is green"; promote on the counter.
- **Read the fix branch's generated artifact at zero API cost** (`raw.githubusercontent.com/<o>/<r>/<branch>/<path>`) to confirm the fix did not trade the defect for missing output: compare pick/row counts and the fields the change touched against the main-branch file. A clean log with an empty payload is a regression disguised as a fix.

- **A retry loop whose body ends in `sleep` cannot fail.** `for i in 1 2 3; do cmd && break; echo retry; sleep 2; done`
  leaves the loop's exit status at the last `sleep` — 0 — so every attempt can fail and the step still reports success
  with the output silently discarded. Track a flag and fail explicitly:

  ```bash
  pushed=0
  for i in 1 2 3 4 5; do if cmd; then pushed=1; break; fi; echo "attempt $i failed"; sleep $((i*3)); done
  [ "${pushed:-0}" -eq 1 ] || { echo "::error::push failed on all attempts - output NOT committed"; exit 1; }
  ```

  Prove it with a negative test rather than a CI run: extract the loop, point it at a stub that always exits 1, and
  assert the old form returns **0** and the fixed form returns **1**. The old form *cannot* fail, which is exactly why
  no green run ever revealed it.
- **`workflow_dispatch` requires the workflow to exist on the DEFAULT branch.** `gh workflow run <file> --ref
  <feature-branch>` answers `HTTP 404: workflow <file> not found on the default branch` when the workflow was added on
  that branch — merge first, then dispatch. For a workflow already on `main`, `--ref <branch>` validates the branch, but
  a "verified post-merge" claim needs a second run on `main` after the merge: cite the run you actually have.
- **Before calling `continue-on-error: true` masking, look for the aggregator that un-masks it.** A workflow can put
  `continue-on-error: true` on every scan step *and* end with a step that reads `steps.<id>.outcome` — the pre-mask
  result — and `exit 1` naming what failed. That is the correct pattern (run the pipeline to the end, then fail the
  job), not a mask: prove which it is with `/runs/{id}/jobs`, where such a failure lists the aggregator step as the
  only failure. A verdict built from the YAML alone gets this wrong in the direction that hides a genuinely failing
  workflow behind a "masked" token.
- **A newly shipped guard must be dispatched once on `main`, or it is unverified code.** Self-tests cover the logic;
  only a real run proves the CLI/subprocess path (auth, runner image, binary availability) works where it will execute.

## Verification

- [ ] Count of runs requested equals count of zips on disk (minus empty/no-run)
- [ ] One archive opens and contains per-step files
- [ ] Any claimed failure names a step and a message taken from the log, not from the script text
- [ ] Every error citation carries the detail — exception name, file+line, or HTTP status — not just a class token
- [ ] Bulk cost stated as calls spent, with `rate_limit` before/after
- [ ] Write-up sections pass `scripts/verify_log_quotes.py` (log-tagged quotes are literal substrings of that run's
      own log after ANSI stripping; prose/artifact quotes are tagged differently so they are not asserted against it)
