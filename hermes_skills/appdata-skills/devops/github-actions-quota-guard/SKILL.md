---
name: github-actions-quota-guard
description: Use when gh/GHA calls risk exhausting API quota.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [github, gha, rate-limit, quota, gh-cli]
    related_skills: [github-actions-triage, github-actions-log-access, gha-workflow-audit, parallel-dispatch]
---

# GitHub Actions & API quota guard

GitHub REST is a **shared, small** budget: 5,000 core/hr per token, and on this host ~20 agent seats share one token. It has hit `core.remaining = 0` twice while a scheduled audit was mid-flight, stalling every seat. GraphQL (5,000 points/hr) and the unauthenticated bucket (60/hr) are separate pools. Treat REST as the scarce resource and GraphQL as the default for reads.

## When to use

Any loop that lists runs, pulls logs, reads PRs/issues, or dispatches workflows — especially scheduled audits over hundreds of workflows.

## 1. Check the budget before you spend it

`gh api rate_limit` is **free** (does not consume core). Read all three pools:

```bash
gh api rate_limit --jq '.resources | {core:.core.remaining, graphql:.graphql.remaining, search:.search.remaining}'
```

- **The browser page `https://api.github.com/rate_limit` is NOT your token's budget.** An unauthenticated browser tab shows only the per-IP anonymous pool (60/hr) - it can read `core 60/60, used 0` while the authenticated `gh` CLI pool is the one being spent (`core 4665/5000, used 335` at the same moment). Use `gh api rate_limit` for the authenticated budget; use the browser page only when checking an anonymous client. Convert the epoch `reset` to local time before quoting it.

- `core.remaining > 500` → REST is fine for run lists.
- `core.remaining 150-500` → GraphQL for reads; REST only for what GraphQL cannot do (run logs).
- `core.remaining < 150` → **stop non-critical calls**, report the exact `.resources.core.reset` epoch to the user, and pause. Do not busy-wait: a reset can be up to an hour away.

## 2. Pick the cheapest tool per need

| Need | Use | Cost |
|---|---|---|
| run list / status | `gh run list --json ...` (one call, `--limit 10`) | 1 core |
| a run's full log | `gh run view <id> --log` | 1 core (large body) |
| only the failing steps | `gh run view <id> --log-failed` | 1 core, far smaller |
| PRs / issues / repo metadata | `gh api graphql -f query=...` | GraphQL pool |
| commits/branches/diffs you already have | local `git log/diff/show` | **0** |
| file contents / writing docs | `gh api repos/.../contents` GET+PUT | 1 each |

- **GraphQL cannot read Actions run history.** `Repository` has no `workflows` field, so a run-list query fails with
  `Field 'workflows' doesn't exist on type 'Repository'`. Actions status, run lists and logs are REST-only; budget them in the
  core pool and do not spend time looking for a GraphQL substitute when core is dry.
- Never spend REST on data in a local clone.
- **Page the workflow registry by `total_count`, never by a fixed page count.** `?per_page=100&page=1..4` silently stops at exactly 400 entries; every workflow past that looks like it has no runs, and the sweep reports them as "no workflow / never ran". Measured on one repo: 439 registered workflows, so a 4-page loop invented 39 false findings before it was caught. Loop `while page_returns_100_more` (or compare against `.total_count`) and assert the collected count equals `total_count` before classifying anything as missing.
- **The secrets/variables endpoints paginate at 30 and a short page looks complete.** `repos/{o}/{r}/actions/secrets`
  returns 30 by default; a repo with 95 secrets therefore appears to lack every one whose name sorts after the first page.
  That produced a confident, wrong statement to the owner that a credential did not exist. Page with
  `?per_page=100&page=N` until an empty page, and only then report a secret as missing — the same `total_count` discipline
  the workflow registry needs. Variables are the same shape, and "the variable does not exist" is a load-bearing claim
  when a fleet-wide `vars.X == 'true'` gate depends on it.
- **Fleet sweeps are linear in cores.** Scanning `k` runs' logs costs `k` cores (`--log` or `--log-failed` alike), so a
  "check every successful scheduled run" pass over 80+ workflows is an 80-core plan, not a cheap one. Budget it first,
  sample (one representative run per workflow) or restrict to `--log-failed`, and say in the report how many runs the
  evidence actually covers.
- **A GraphQL query with quotes/braces cannot be passed through a shell string, and `-f query=@file` is NOT a file read.** `gh api graphql -f query='query { ... }'` dies with `1 accepts 1 arg(s), received 16` once the shell splits it, and `-f query=@q.graphql` is sent literally (`Expected one of SCHEMA, SCALAR, ... actual: DIR_SIGN ("@")`). Write `{"query": "..."}` to a JSON file and pipe it: `gh api graphql --input q.json`. Same shape as the `contents` PUT rule — build JSON in Python, feed the file.
- `--log` on a 40-minute workflow can be 500 k+ lines; prefer `--log-failed`, or `--log` and grep in-process rather than printing.
- **An `##[error]` line on a green run can be a deliberate annotate-but-don't-fail design — check the exit logic before filing a masked failure.** `::error::` workflow commands render as `##[error]` in the log while the step still exits 0, so a deliberate announcer looks identical to a swallowed failure. Measured: both alpha engines print `::error::26 of 452 strategies failed -- see per-strategy errors above` from `scan_health.failure_annotation()` and stay green because `scan_health.exit_code(majority_threshold=0.5)` fails only on a data outage or >=50% strategy failure (26/452 = 5.75%). Grep the message's suffix in the repo (`raw.githubusercontent` + the phrase) to find the emitter, then read its threshold: if the gate tolerates the observed rate, the finding is the *threshold* (gate calibration) plus whatever the failed units share, not a broken workflow step. Also do not count `echo "::error::..."` lines — echoed script source carries the annotation text but never fires.
- **`--log-failed` is empty for a run that concluded `success`** — it only emits the steps that failed, so it returns 0 lines on exactly the runs a false-success hunt needs. Use `--log-failed` on red runs and `--log` (+ in-process grep for `##[error]`, `Traceback`, `ValueError`) on green ones. A green run whose body contains `##[error]` is the finding; the `--log-failed` silence is not evidence of health.
- **Reserve the verification budget before you start a fix.** A validated fix needs dispatch + a status poll + a log read
  (>=3 core, more if the first read lands mid-run). Check `core.remaining` *before* merging: below roughly 150, land the
  change and record it `PENDING_VALIDATION` with the run condition that will settle it. Merging first and discovering you
  cannot validate leaves the fix indistinguishable from an unverified claim, and the honest write-up then costs more than
  the fix did.

## 3. Pacing and retries

- Poll a running workflow every **30-60 s**, never sub-second. Use the API's status instead of looping `gh run watch` blindly.
- Put **>=1 s** between mutating calls (issue create, comment, dispatch, contents PUT) to avoid secondary (abuse) limits.
- On **403/429**: stop retrying. Read `retry-after` / `x-ratelimit-remaining` / `x-ratelimit-reset` from the response, report it, and wait for the reset. A retry loop on 403 digs the hole deeper and can trip abuse detection.
- **Re-check `core.remaining` after the reset lands, before committing to a batch.** The reset refills the token, and every sibling seat polling for it spends from the same refill — a batch planned as "5,000 is back" can find 40 left within a couple of minutes. Plan a coverage step as the remainder you actually observe, not the nominal 5,000.
- **To wait past a reset, sleep in the foreground shell** (`terminal: sleep <n>`), not inside `execute_code`: those cells are killed at 300 s and lose their kernel state, so a polling loop there dies mid-wait and the sleep has to be restarted from zero.
- Don't fan out N children that each call REST: the budget is shared, so parallel children make exhaustion faster, not slower. Fan out only read-free reasoning; keep API calls in the parent.

## 4. Judge by data, never by exit code

`gh run list` reporting `success` does not mean the workflow did anything. Read the log for real `##[error]` / `##[warning]` **annotations**, not the echoed script source — Actions echoes every `script:`, so a grep for 'Traceback'/'ERROR' in a green run is mostly false positives.

**The timestamp prefix does NOT discriminate echo from runtime.** Every echoed line is prefixed by the runner too, so `2026-..T..Z` proves only that the runner printed the line — a `for i in 1 2 3 4 5; do`, a `#` comment, or a unit's own grep pattern (`if grep -qE "(1045,|Access denied"`) all carry timestamps. Use these discriminators instead:

- **Position.** Echoed script sits inside the `##[group]Run <command>` … `##[endgroup]` block that opens the step; runtime output comes after it.
- **Consequence.** Did the step fail, and did an `::error`/`::warning` *annotation* render on the run page (`N warnings and M notices`)? A string that never fired as an annotation is text, not an event.
- **Repetition.** The same 'error' appearing once per run, at the same point, for weeks, while the job is green, is a literal.
- **Symptom match.** Text that appears in a *comment* documenting an old incident (`#[error]Process completed with exit code 128 … the 25-minute failure`) is a historical note, not a current failure.

### Empty log + zero jobs = the run never started

`conclusion=failure` with `--log-failed` returning **0 lines** is not "insufficient evidence" and not a defect in the
workflow's code. Check the job list before writing a verdict:

```bash
gh run view <id> --repo <owner>/<repo> --json conclusion,jobs,event,createdAt
```

`jobs: []` means the run failed at **startup** — no step ever executed, so there is no failed step and no log to read.
Verdict that class `PROVISIONAL_GREEN` (or `UPSTREAM` when it is a platform fault), never `REAL_DEFECT`, and write
`jobs=0` into the note so the next reviewer does not re-open it.

- **You can spot it without the jobs call.** On the run object, `run_started_at == created_at` (both present and equal) means
  nothing was ever scheduled, and `conclusion` is still `failure`. That matters at scale: a single `created=<from>..<to>` page
  carries both fields for every run, so a window of a few hundred runs can be split into never-started vs real failures with
  **zero** extra calls. One measured burst classified 512 runs across 358 workflows as 356 never-started and **0** real
  failures — i.e. every red in it was service-level, and none of them was a workflow that ran and broke. Doing the same
  classification per run via `/jobs` would have cost 356 calls.
- **The CLI symptom of a never-started run is `failed to get run log: log not found` with a non-zero exit** — not an empty
  body and not an expired log. Do not retry it and do not record it as "log unavailable": there is no log because nothing
  executed. Distinguish it from a genuinely expired log (older than the retention window), which fails differently and is a
  real gap.

Two corollaries:

- Failures sharing the same minute across a dozen-plus workflows are **one incident, not N findings**. Group by the
  `createdAt` minute and report the burst once; otherwise a single bad push manufactures a wall of fake reds.
- The inverse is the real signal: a run that HAS jobs, a failing step, and an empty `--log-failed` is worth a second
  look, because a step can fail with its output suppressed.

## 5. When the budget is gone

**A dry REST pool is a routing problem, never a blocker to report.** The standing expectation on this host is
to keep working: state the reset epoch only as a footnote, then switch transport (browser, GraphQL, raw,
unauthenticated pool, git, the tracking sheet) and finish the job. "Blocked on quota" as the headline of a
reply gets — correctly — treated as an excuse; there is almost always a zero-cost read that answers the
question (see 5.7 and the `worthlesspieceofshitbrowser` skill for the CDP route).

1. Post the state you have (rate limit reached, reset time) — do not fabricate coverage.
2. Switch to GraphQL for PR/issue triage (free-ish) so work continues. **GraphQL mutations work at `core = 0` too**, so writes
   are not blocked by a dry REST pool: posting an issue comment is one `addComment` mutation.

   ```bash
   gh api graphql -f query='query { repository(owner:"O", name:"R") { issue(number:N){ id } } }'   # get the node id
   gh api graphql -f query='mutation($id:ID!,$body:String!){
     addComment(input:{subjectId:$id, body:$body}){ commentEdge{ node{ url } } } }' \
     -f id=<node_id> -f body="$BODY"
   ```

   Verify the write by reading it back (`comments(last:1){totalCount nodes{url}}`) rather than trusting the mutation's 200 —
   the returned `commentEdge.node.url` is the cheapest proof. Secrets (`gh secret set`) and contents writes (`contents API`)
   DO need the core pool, so a credential rotation still waits for the reset; a report, a comment or a triage note does not.
3. Queue the log reviews; run them after `reset`.
4. Never claim a workflow "reviewed" from metrics alone when the log call failed — mark it `<uncertain>`.
5. If the report/corpus repo's `main` is not protected, publish the write-up with
   `git push origin <branch>:refs/heads/main` — git transport does not draw on the REST budget. Record the pushed range and
   state in the report that the merge API was unavailable, so the publication path stays auditable.
6. Static analysis keeps working at zero quota: stored workflow YAML, a local clone, and already-collected logs cost
   nothing. Prefer a scan whose findings you can act on over a queued API-only task.
   - **The tracking spreadsheet is a separate transport from GitHub entirely.** A link-shared Google Sheet reads as
     `https://docs.google.com/spreadsheets/d/<id>/export?format=csv&gid=<gid>` with no token and no API call, and the
     googledrive connector writes cells without touching the GitHub pools. So when core is dry, verdict recording, sheet
     audits and "what does the board claim" questions all continue; only run logs and secret writes wait for the reset.
7. Three reads survive `core = 0` and are worth reaching for before you stop:
   - **A Google-Sheets CSV export's row numbering is NOT the sheet's row numbering.** On the GHA tracking sheet (`gid=1120153637`) CSV data index 415 held `opencode-subq-savant-1.4` while `hierarchical-bayes` was actually row 208 of the tab; with a `gid=<filterview>` export only the visible rows render, so blanks shift the indexing too. The sheet id must carry its final `M` (`...wo9uFMoM`) or the export 404s. Resolve the target row with a values read of column A (`A1:A<last>`), write by that absolute row, and read the same range back — a CSV read-back is not proof of a write.
  - **The `export?format=csv&gid=` body can also grow past the table and shift every index after one write below it.** Measured: a write to `R891` on a 462-row tab made the next gid export return 891 rows, so the workflow that lives at row 446 appeared at 891 and three notes were written into blank rows ~400 rows under the table (then cleared). The reliable read is the gviz endpoint with an explicit range, which returns exactly the requested rectangle and keeps row N = sheet row N: `https://docs.google.com/spreadsheets/d/<id>/gviz/tq?tqx=out:csv&sheet=GH%20ACtions&range=A1:R470`. Build the name→row map from that body, write, then re-read the same gviz range; a blank `A` column at the row you wrote is the tell that the write went below the table.
   - **A committed `reports/gha_static_sweep.json` drifts from the live workflow registry.** It still lists
     workflows whose YAML was deleted or manually disabled, so "no recent runs" looks like a defect when the
     workflow no longer exists. Before classifying a missing run, check
     `gh api repos/<o>/<r>/actions/workflows/<slug>.yml --jq .state` (`deleted` / `disabled_manually` =
     RETIRED, not broken).
   - **Run-page annotations via the browser.** `https://github.com/<owner>/<repo>/actions/runs/<id>` renders
     "N warnings and M notices" with the annotation text inline. That is usually the whole finding (`::warning`/`::error`
     titles), and it costs no API quota at all. Do not then try to scrape the step log from the run page: the log body is
     lazy-loaded and never enters the DOM (`document.body.innerText` stays around 1 KB and contains only step names), so
     scrolling, expanding `<summary>` elements and hash-navigating to `#step:N` all yield nothing. **The JOB page is
     different** — `/actions/runs/<id>/job/<jobId>` (first `a[href*="/job/"]` on the run page) renders the failing step's
     own output in `innerText`, a few KB including the assertion text and `file:line`; that is the browser substitute for
     `--log-failed`, and it is enough to diagnose without the zip. Grep it for
     `(##\[error\]|AssertionError|Traceback|ModuleNotFound|No such file|denied|FAILED tests/)`.
   - **Run status, PR pages and the checks tab need no script at all.** The built-in `browser_exec` tool
     (`goto_url` + `wait_for_load` + `js("document.body.innerText")`) reads `/actions/workflows/<file>.yml`,
     `/pull/<n>` and `/pull/<n>/checks` with zero API calls and no signed-in profile — reach for it before the
     CDP dance when the need is "is it green / which checks are pending", and keep the REST budget for
     structured queries (PR bodies, workflow lists, log downloads) that only the API can answer.
   - **The unauthenticated REST pool (60/hr)** for *run lists and workflow status* on a public repo: plain
     `curl -s https://api.github.com/repos/<owner>/<repo>/actions/workflows/<file>/runs?per_page=1`. Enough for a handful
     of status checks when the authenticated pool is dry. Log bodies still need auth, so plans that depend on reading
     log text have to wait for the reset. **Spend this budget on `created=<from>..<to>` window queries first.** One window
     returns every workflow's runs together, so it is the only affordable way to characterise an incident: six pages of a
     20-minute window resolved 512 runs across 352 workflows, a mass failure whose blast radius would have cost one call per
     workflow by any per-workflow walk. Ask for the window, not the workflow, whenever core is dry.
   - **The deployed artifact itself** — the strongest evidence and it costs nothing, because it is not the API at all.
     "Did my fix land?" is answered by the live output, not by the run: fetch the published file, compare its byte length
     against the pre-deploy copy you recorded, and assert the *changed symbol* is now present
     (`loadAuditDashboardData` in a JS file, a new key in a JSON payload). Size alone is a weak signal — a delta proves
     something republished, only the symbol proves the change published. Probe 3x a minute apart and require identical
     answers before calling it landed. Expect the artifact's `Last-Modified` to sit EARLIER than the step's completion:
     a well-built deploy uploads the payload in a priority pass at the start, so a timestamp before the step's end is
     correct behaviour, not a stale file. This also re-checks the deploy log's central weakness — a green deploy step does
     not prove anything was published, so pair the step's own claim with this probe whenever you report a publish.
   - **`raw.githubusercontent.com/<owner>/<repo>/<ref>/<path>` is a different transport and is billed to nothing.** It serves
   any repo file at any ref (branch, tag or abbreviated sha) with no token and no API call, so it is the read to reach for
   when core is 0 — live workflow YAML for a cadence or trigger question, a source file to confirm a fix's signature, a
   `.gitignore` to explain why a path is absent. A **404 is a usable answer** (the file is genuinely not at that path/ref)
   and costs nothing, which makes it the cheapest existence test available; do not spend a contents call to learn that a path
   is missing. It is unauthenticated, so only public repos are visible.
   - **But raw is CDN-cached: it serves the PREVIOUS commit for minutes after a contents PUT.** Verified twice on one doc —
   a `?v=<epoch>` cache-buster does not help, the body's byte length simply matches the old blob. A grep for text you just
   published then returns 0 matches with HTTP 200, which reads as "my write didn't land". Verify a fresh write through the
   contents API (`?ref=main`, decode `.content`, compare `.sha`/size) or by fetching an abbreviated-sha ref, and keep raw for
   reads of content that is at least a few minutes old.
   - **One `git/trees/<ref>?recursive=1` call enumerates the entire repository** — `path`/`type`/`size` for every blob and tree
     — and it still answers on the anonymous pool after core is dry. Use it to prove a path exists or does not, to count what a
     directory really holds, or to find every file matching a stem in one request instead of N. **Read `truncated` before
     trusting the list**: `true` means the response was cut, and any "not found" drawn from a cut listing is an artifact of the
     cut rather than a missing file.

## Pitfalls

- **After a fix merges, validate it from whatever scheduled workflow runs the module NEXT — do not wait for the owning cron.** Measured on one tick: the aggregator PR merged at 21:01Z and its own hourly workflow was not due until 22:01Z, but a 5-minute `Master Automation Scheduler` that imports the same module ran at 21:17Z and its step log carried `Active systems: 3/10` / `Consensus signals: 22`, which validated the merge ~45 min early. Grep the workflows for the changed file (`grep -rl <module> .github/workflows/`), take the earliest post-merge run of any of them, and pair the log line with the committed artifact (contents API, not raw — CDN-cached). Only wait for the owning cron when no other workflow touches the code.

- **A run created before your polling window can finish red after your first poll — re-poll before declaring "0 failures".** Measured on one tick: the first `run list --limit 120` showed 1 failure, and a re-poll minutes later (`--limit 200`) showed 2, because one run created inside the window was still `in_progress` at first read and completed `failure` at 20:30:43Z while the tick ran. Two polls that disagree means the later one is right; write the census from the last poll and correct the earlier claim explicitly rather than leaving a stale "1 failure" in the report.

- **Two different deploy workflows reddening in the same minute with `##[error]Deployment failed, try again later.` is one Pages-platform incident.** A platform-managed `pages-build-deployment` run and a repo workflow's own `actions/deploy-pages` step both hit it at 20:30Z on one tick, after each had created its deployment object and failed on the status poll. Group by minute, class them `UPSTREAM`, and probe the live site (`200` + `Last-Modified` older than the failed run) to show the previous deployment is still served before calling it user-visible.

- **A green workflow_dispatch on a PR head does not make that PR's CI green — they install different dependency sets.** Measured on one tick: a mid-PR gate runs 6 NUTS fits fine in a 4.5-minute dispatch, and every push-triggered test shard still reds on a new test that imports the same module without the optional sampler installed. Reproduce such a failure by copying the PR's own files into a scratch package and running pytest under the CI interpreter's (missing) dependency set rather than the dispatch's, then prove the fix by flipping only the suspect lines and re-running: `1 failed, 11 passed` as-is versus `12 passed` after the change is evidence; "should pass now" is not.

- **A coverage ratchet that fails on `needs.test.result != success` is not a second defect.** Read its `if` before investigating it: it exits before measuring, so its red is the shard's red. To decide whether the fix will leave it red anyway, do the arithmetic against the baseline's `tolerance_pp` (0.1pp of 446,638 lines ≈ 447 lines of slack) instead of assuming an unexecuted new branch trips it.

- **`contents` API `.size` is BYTES; the base64-decoded `.content` is CHARACTERS.** A doc with em-dashes/bullets/× shows `size 329,351` against `len(content) 327,191`, which reads exactly like another seat appended 2 KB since your last tick. Before assuming a concurrent writer (and before re-basing a read-modify-write on stale text), compare byte lengths: `len(content.encode('utf-8'))` should equal `.size`. Do the read-modify-write against the decoded content **at the `.size`/`.sha` you just fetched**, and never against a `raw.githubusercontent` body — that path is CDN-cached and will silently serve the previous commit.

- **An empty `--log` body with `core.remaining = 0` is a refused call, not an empty log.** `gh` writes the 403 body nowhere useful and returns zero bytes of log, which reads exactly like "this run printed nothing". Check `rate_limit` before drawing any conclusion from an empty log; otherwise a quota wall gets mis-filed as a silent-failure finding.

- **A cost/quota guard that reports "exhausted" on a green cron is usually a broken WHERE clause, not a spent budget.** Measured: a monthly Odds-API guard used `WHERE request_time >= DATE_FORMAT(NOW(), '%%Y-%%m-01 00:00:00')` through `cur.execute(sql)` with **no parameters**; PyMySQL only `%`-interpolates when args are supplied, so the literal `'%Y-%m-01 00:00:00'` reached MySQL, coerced to `0000-00-00`, matched every row and returned the **lifetime** sum (589) against a 450 limit — permanently blocking the paid call. Prove it in two queries (as shipped vs single `%`) before believing any "budget exhausted" verdict, and check the meter table's `MAX(request_time)` to see whether the month really has spend. The masked consequence is worse than the block: the workflow's own post-step check (`if events_in_window and not captured: exit 1`) then reds with a misleading title naming the upstream vendor instead of the guard.

- **`contents` PUT with a large body must go through `--input -`, not `-f content=...`.** A ~350 KB markdown doc base64s to ~480 KB, and `gh api -X PUT ... -f content=<that>` dies with `FileNotFoundError: [WinError 206] The filename or extension is too long` on Windows — the argument, not the API, is the failure. Build `{"message","content","sha","branch"}` in Python and pipe it: `gh api -X PUT repos/O/R/contents/PATH --input -`.

- **Re-read `mergedAt`/`state` immediately before and after publishing a PR review.** A PR can merge while a verification tick is reading logs: measured on one tick, a dispatch went green at 18:50, the PR merged at 18:54:47, and a review comment written at 18:55 still said "merge is the owner's call". State the verification facts that do not expire (run id, head sha, artifact) and check the merge status in the same call that posts; if it merged first, post a one-line addendum naming the merge commit and re-checking that commit's tree rather than the branch.

- **A green dispatch validates the merge only when the run's `head_sha` equals the PR's `headRefOid`.** A `workflow_dispatch` run on a branch is not evidence for `main`: read `pullRequest.headRefOid` and the run's `head_sha`/`head_branch` and require equality with the merged commit (or its tree). Two dispatches of one PR, minutes apart, commonly straddle the fixing commit — the earlier one fails on the old code and proves nothing about the merge.

- **A workflow file regenerated from a stale base can silently revert an earlier fix, and only the self-test notices.** Measured on one tick: `#2241` added `pytest` to a new workflow's install step, `#2248` then rewrote the same file (re-pinning actions to the fleet floor, staggering the cron) from a base that predated `#2241` — the regeneration dropped the `pytest` line and the self-test died with `No module named pytest` for 5 scheduled runs across two hours until `#2250` re-added it. When a PR rewrites a whole workflow rather than patching it, diff the new file against the version at the PR's merge-base, not against `main`, and check that every recent same-file fix is still present. Attribute the reds to the rewrite, not to the workflow's code.

- **A step's exit code is not the step's diagnostics.** PyMC/sklearn/framework-level warnings (divergences, `rhat > 1.01`, `ESS < 100`, `FitFailedWarning`) go to stderr and leave the exit code 0, so a "6/6 fitted" counter can publish unusable output. When a step's product is numeric, grep its log for the library's own convergence/warning lines and ask whether any gate consumes them; if none does, that is a finding of the same masking class as a swallowed error, one layer below the badge.

- **A workflow's `::error` text is often a literal it prints for every non-success, not the server's answer — never adopt it as the diagnosis.** Measured on one tick: a workflow printed "Reconcile secrets.LIVE_MONITOR_KEY with the server-side key. Ref #2324" for any body lacking `"ok":true`, including an EMPTY body, and two prior ticks filed a key-mismatch that did not exist. Discriminators: the same secret was green in an earlier run of the same workflow (16:39Z schedule, 17:27Z dispatch), and a zero-key request from a residential IP still returned the server's own `Unauthorized` JSON. **An empty body from a fast `curl -sS` with no stderr, plus a sibling workflow on the same host getting an HTML `<title>One moment, please...</title>` interstitial, is host anti-bot blocking of runner IPs** — infrastructure, not credentials. Confirm from a non-runner IP before writing a credential verdict, and require the workflow to print `%{http_code}` and the body's first bytes so the next seat is not misdirected.

- **A failing test shard on a PR is not the PR's defect until you diff the failing assertion's inputs against `origin/main`.** Measured: a 3-file PR's shard 1 failed only on `test_audit4_build.py::test_audit4_data_rows_and_fields  assert (7855 == 7869)`; fetching the two committed data files from `main` showed the ledger refreshed hours earlier without its derived artifact (CRYPTO 7855/7869, ETF 600/602, COMMODITY 20/18), so any run against current `main` fails. The coverage ratchet then reds with "a test shard did not pass" — collateral. Check when the gate workflow last ran on `main`: if that predates the data commit, the drift is unreported rather than absent.

- **A skipped step is not by itself a dead gate.** Before recording SILENT_FAILURE from a skipped work step, read the `if:` at origin/main: `if: failure()` pagers and output-conditional steps (`if: steps.changes.outputs.changed == 'true'`, `test -f x || exit 0`) skip on green runs by design. The defect class is a step skipped when its *gate is unreachable* (an undefined `vars.X`, a hardcoded empty webhook), not one skipped because its condition was correctly false.

- **The sheets write tool has no read mode, and an accidental `values: [[""]]` wipes the cell.** Reading costs nothing (`export?format=csv&gid=...` with a cache-buster), so never "test" a write tool to learn its shape: build the full replacement string first, keep it in a local file, and pass that exact text in the write call. Recovery from an accidental wipe is only possible because the pre-write cell text was captured to disk in the same pass — do that capture before every write, not after.

- **A tracking-sheet snapshot that stores only a subset of columns must be diffed on that subset.** Saving `{G,H,R}` per row and then comparing whole CSV records reports every row as changed (E/F missing from the snapshot); comparing the dict's keys against a row list reports "0 changes" regardless of content. Diff exactly the stored columns, keyed by the identity column.

- `gh api rate_limit` itself is free — call it as often as you like.
- The unauthenticated bucket (60/hr) is a last resort for *writes and private repos*, but it is a genuinely separate pool
  for public-repo reads (see 5.7) — use it instead of retrying a 403'd authenticated call.
- The reported `core.reset` is a floor, not a promise: after sleeping past it, re-check `rate_limit` before spending. A
  short sleep that "should" have reset the budget can leave `remaining = 0`.
- `gh run view --log` on a still-running run returns partial output and can fail; wait for a conclusion.
- Windows: gh.exe needs native paths (`C:/...`); MSYS `/c/...` breaks it.
