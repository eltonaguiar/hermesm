---
name: github-actions-triage
description: Audit, classify, purge, and repair GitHub Actions failures.
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [windows, macos, linux]
metadata:
  hermes:
    tags: [github, actions, ci, workflows, purge, rate-limits]
    category: software-development
    related_skills: [github, chrome-devtools-mcp]
---

# GitHub Actions triage

> Refs: `references/{push-race-fixes,estate-audit-dimensions,standing-refresh,failing-gate-reproduction}.md`.

## When to Use

Any request to check whether failed workflows recovered, decide whether a red run still matters,
clean up a noisy Actions run list, or work out why a repo's CI keeps going red. Also use it for any
request to classify the whole workflow registry as healthy or produce a full workflow status table,
and for any bulk "delete the failures" request, where the destructive scope has to be proven before
action, and for repos with hundreds of workflows where a plain `is:failure` view mixes real breakage
with residue that already healed.

## Metrics exports are not the current queue

A downloaded Actions performance/usage CSV is a trailing-window view. `Has job failures` can be
100% for a workflow whose latest `main` run is green. Reconcile every row against the latest run
for that exact workflow before calling it open, and do **not** rank raw failure rate as the primary
queue. Build the open set first (failure/timed-out/action-required/cancelled-by-timeout with no
later success), then rank by blast radius, days open/recurrence, and total minutes. Keep failure
rate as supporting context only. Before deleting old failures after a repair, require **two
consecutive green `main` runs**; one lucky recovery is not a fix.

## Long-running jobs: separate intended runtime from waste

When the ask is "review the longest-running / most time-consuming workflows" (usually
from Actions usage CSV exports) and judge whether they provide value:

- **The CSV columns have different units per export.** The totals export reports
  `Total minutes` in minutes; the failure-rate export reports `Avg run time` and
  `Avg queue time` in **milliseconds**. Divide by 60,000 before comparing to
  minutes — reading 20,525,944 as a minute count overstates a 5.7h bot job by
  ~5,000×.
- **Multiple exports may cover the same window.** Job-level and workflow-level
  dumps of one period share run counts; dedupe by sha256 or by identical
  (jobs, runs) totals before treating rows as independent evidence. A pair of
  files with identical job counts is one window exported twice, not two periods.
- **Judge value by what the run does, not its duration.** A long runtime is only
  a problem if the length is unintended. Two patterns in practice: a keep-alive
  job (a Discord/Telegram/chat bot or heartbeat) that burns ~5.5h of hosted-runner
  time per run just to stay alive — that is hosting, not compute, and is a
  candidate for moving off Actions (or at least single-trigger, no-overlap
  restart); a scheduled challenge/lab job whose runtime equals its designed
  length (e.g. a 120-minute paper-trading loop) is correct, not wasteful. Read
  the workflow's `timeout-minutes` comment and the actual step
  (`timeout <N> ... || true`) to tell intended from degenerate.
- **A high-minute job failing at the push is retrying contention, not computing.**
  Push-budget exhaustion fights write races; the fix is writer-side (rebase-before-push
  with retry) — verified knob recipe in `references/scheduled-run-qa-and-push-budget.md`.
  Do not classify a job as "long but doing work" when its long tail is failed push attempts.
- **Deliverable shape for this review:** a table of the longest jobs (avg runtime,
  failure rate, run count, what it does, value verdict) plus the total runner-minutes
  per workflow — the percentage of all runner time a single idle keep-alive
  consumes is the number that justifies moving it off Actions.

**A run-feed sample is not a census.** A 500-run feed over a very large repo may contain only a
subset of the workflows (for example 194 of 401), and an old 100%-failed workflow can be absent
even though it is still open. For every workflow named by the CSV at 100% or high failure, query
its own latest run directly —
`gh api repos/$R/actions/workflows/<file>/runs?per_page=1&branch=main` — before reporting a
recovery. An absent workflow is `UNKNOWN`, not green. Also compare the current error mechanism: a
workflow that is still red may have changed from MySQL `1044` to FTP `530`; that is a different
defect, not the same one persisting.

**JSON round-trips stringify dict keys — cast back to int before comparing against API ids.** When a
census is built with `json.dump` then reloaded, every workflow id key becomes a string, so an int
comparison like `w["id"] not in latest` matches nothing and reports the whole fleet as absent/ghost
(measured: 413/413 misclassified until the keys were `int()`-ed). Coerce keys on load
(`{int(k): v for k, v in latest.items()}`) before any membership test.

P0 must be exclusive: a new regression, security exposure, stale deploy, or run past its cap. A
known owned data gate that is correctly RED moves to P1/DELIBERATELY_RED, or it re-pages forever.

## "Latest success" is a conclusion, not workflow health

When the request is "which workflows are healthy", do not collapse the registry to a green count.
A workflow can be conclusion-green and still be failing its actual job, and a branch/PR success is
not proof for `main`. Keep the axes separate and report all of them:

| Latest evidence | Label | Meaning |
|---|---|---|
| latest run on `main`, conclusion success, log reviewed, no hard error or required skip | `HEALTHY_MAIN` | the only label that can be called healthy |
| latest run on a feature branch, success | `HEALTHY_BRANCH` | branch-only; does not prove `main` |
| success, but log contains `##[error]`, traceback, failed `continue-on-error` step, or skipped required step | `FALSE_GREEN` | needs triage, not retirement |
| success, log not reviewed | `UNCHECKED` | not healthy; state the denominator |
| latest completed run failed/timed-out/startup-failure | `FAILED_MAIN` / `FAILED_BRANCH` | quote branch and run id |
| workflow state disabled | `DISABLED_*` | cannot be called healthy; last run proves nothing about a schedule |
| no run | `NEVER_RUN` | distinguish reusable/manual from a coverage hole |

Build the registry from workflow objects and the latest run per workflow; an active-run feed is a
subset, not a census. If the user asks for "the full list", produce every row with path, state,
latest run id, branch, conclusion, age, log-review status, and verdict. Do not publish a single
"healthy" number until log coverage is complete. A typical large repo can have hundreds of latest
successes while only a handful are log-clean; report the buckets (clean / warn-only / false-green /
required-skip / unchecked / failed / disabled / never-run) rather than the optimistic total.
`references/validating-runs-by-log.md` has the log filters and the retire decision table.

**When the question is "is each workflow healthy", compute streaks, not conclusions.** One pass over the repo
runs feed (15 pages x 100 = 1,500 runs, ~15 calls) grouped by workflow name yields, per workflow: runs in the
window, consecutive successes counting back from the newest, failure/cancel counts, and the timestamp of the
last non-success. That separates three states a latest-run check cannot distinguish: **stable** (a 25-run
streak), **green now but flapping** (latest success, yet 7 failures and a cancel earlier in the same window),
and **in flight**. Two disciplines make the numbers honest: state the window and the coverage (a 3.5-hour window
held 260 of 413 workflows — the rest did not run, which is not "healthy"), and read WHEN the failures happened
before calling them open. A burst of 11 failures inside eight minutes on `fix/*` branches is residue from a push
storm; a single failure 40 minutes ago is current state.

## Peer cross-checks need shared definitions, not just agreement

For a fleet-scale health claim, ask another agent/operator to independently re-derive the counts
before presenting consensus. Publish the timestamp, registry source, run window, branch policy, and
the exact definitions used; otherwise "411 workflows" (registry) and "213 workflows" (last-N active
feed) look like a contradiction when they are different populations.

- Ask for per-item `AGREE` / `DISAGREE` / `UNVERIFIED` with a run id or log line, not a prose opinion.
- Reconcile active counts only at the same timestamp; runs complete between reads.
- Record disagreements in the consensus note. If a peer shows a stronger log-based definition,
  demote the conclusion-only count instead of defending it.
- Call the result `CONDITIONAL CONSENSUS` when exact counts differ or a key claim is still unverified;
  do not manufacture unanimity.
- Post the full table and the consensus note to the team channel (COMS when available), and keep the
  local artifact path in the report.

## Fleet protocol

Fleet-scale work: run feed first, jobs only for flagged runs, run-zip logs only for open failures; verify
fixes on `main` (`head_branch=main`, `head_sha=origin/main`, `run_attempt=1`); a branch/rerun is not proof.
For **multi-repo sweeps** ("which repos still run scheduled Actions / disable redundant actions") follow
`references/fleet-scheduled-inventory-and-disable.md`: raw-fetch workflow YAML for crons (spares core quota),
fingerprint the canonical repo by blob sha, classify each non-canonical workflow IDENTICAL/VARIANT/UNIQUE
by live effect, disable via `gh api -X PUT .../actions/workflows/{id}/disable`, verify `disabled_manually`.
Pitfall: a failed run with `steps: []` and an empty log zip is a workflow-load failure (stale workflow copy on
a non-default branch), not a step failure.

## Expected silence is not a defect — classify before you alarm

A registry-first pass (every active workflow, not the last N runs) finds far more "problems" than exist.
Four populations produce an identical badge and only one is a defect, so decide per workflow from its OWN
YAML before writing a finding:

| Signal | Prove it from | Verdict |
|---|---|---|
| latest run `cancelled` | a success within ±2h in the same workflow | `SUPERSEDED_CANCEL` — contention, not failure |
| job skipped in a green run | an `if:` on that job in the YAML | `SKIPPED_CONDITIONAL` — designed |
| zero runs, `pull_request` + `paths:` | the `on:` block | `PR_ONLY_NEVER_RUN` — no matching PR yet |
| zero runs, `workflow_dispatch` only | a confirm gate in the inputs | `MANUAL_NEVER_RUN` — the safety feature |
| zero runs, `workflow_call` or `_`-prefixed | the `on:` block | `NO_RUNS_REUSABLE` — runs inside a caller |
| API record, no YAML on the branch | `git ls-tree -r --name-only origin/main .github/workflows` | `GHOST_RECORD` — permanent red badge, unfixable |
| last success older than declared cadence | the cron, parsed correctly | `STALE` — HIGH only once the parse is right |

Cron parsing is where this goes wrong. Three shapes, each producing a false HIGH: a **commented-out** cron
(`# - cron: '*/15 * * * *'` above the real `0 */6 * * *`) sets a 15-minute expectation for a 6-hour workflow;
a **pinned date** (`18 21 18 7 *`) can never be late, yet its age is compared to a daily interval forever; and
a **weekday range or month day** (`0 15 * * 1-5` = 24*7/5h, `34 6 15 * *` ≈ 30.4d) falls through to a 24-hour
default and marks every monthly workflow permanently stale. Strip `#` lines before the regex, treat all-numeric
minute/hour/day/month as one-shot, and size weekday/month patterns before defaulting.

Then read the logs of **green** runs, or the audit is a conclusion check with extra steps: strip the ISO
timestamp prefix (an anchored `^::error` never matches a runner line), then scan for `::error`, `##[error]`,
`Process completed with exit code N` and runner error markers. A hit on a run that concluded success is
The usual cause is a `continue-on-error: true` step nobody reports on — green there means
the optional stage did not run. State the limitation too: a log scan only finds what someone chose to log, so
no hits is not evidence of health. Table, cost model and the re-runnable auditor: `references/registry-audit-classes.md`.

**Green runs can lie by not writing — verify artifact staleness.** A workflow that "succeeds" daily
can have been producing nothing for months. For every data-producing workflow, list the JSON artifacts it
should refresh and read their last commit date: `gh api repos/$R/commits?path=<file>&per_page=1`.
A source file untouched for weeks while the workflow ran green is a dead source whose run success is
masking it. Two gotchas: (a) the file you assume it writes may not be its real output — read the code's
write target (`with open(DATA_DIR / ...)`) before assuming a path, because a scraper can stop updating a
per-source file while the consolidated output still moves; (b) `continue-on-error: true` plus
`git add <f> || true` means a dying scraper commits the stale file unchanged, so a committed-but-identical
file is indistinguishable from a healthy no-change day unless you also assert freshness (mtime/hash
change per run, or a `source_freshness.json` manifest that hard-fails on >7-day-old sources).

**A failed `commits?path=` lookup is not evidence of staleness — the endpoint returns 500/502
under load, and reading that as "the file has not changed" fabricates a frozen-since date.**
Verify any "dead/stale source" claim with git on a real checkout (`git log -1 origin/main -- <file>`)
or by reading the artifact's committed content there — never treat an error response as a
timestamp. If the API is flaky, re-query, or fall back to the git truth.

**The jobs API cannot see those steps — the log is the only witness.** GitHub reports a step carrying
`continue-on-error: true` as `conclusion: success` in `/runs/{id}/jobs`, even when that step's own log ends in
`##[error]Process completed with exit code N`. Measured on a step that exited 2: every step in the job listed
`success`, so building masked-failure detection on step conclusions produces zero findings forever. Select log
targets by *can this workflow hide a failure*, not by position in a list:

```bash
grep -lE 'continue-on-error: true|\|\| true|\|\| echo' .github/workflows/*.yml | wc -l
```

In a 413-workflow repo that set was 75 (18%), and force-scanning it turned an otherwise identical audit from
HIGH=2 into HIGH=9 — the seven extras were green runs whose real work had failed. Sampling greens and then
reporting the total is how an audit lies by omission; state the log-coverage denominator with every count.

**Land a push helper that pushes, not one that only verifies.** A retry loop that, after a rejected push,
finds no staged diff (the commit already sits in local HEAD), re-reads the remote and exits 1 turns every push
race into a red run — and the message ("a prior push was rejected and local HEAD is not present on
origin/main") reads like a lost commit. The correct branch is: prior rejection plus no staged diff means push
the existing commit, then verify the remote SHA. When your own classifier supplies most of the findings, fix
the classifier before fixing anything it points at — a tool at 22% precision gets ignored within a week.

## Two agents, one cron: reconcile before landing a scheduled audit

When several agents work the same repo, two can land near-identical scheduled workflows — different
file names, same `cron`, same purpose (a daily fleet audit at `17 6 * * *` is the common collision).
Two audits firing together produce two reports that disagree about the same fleet, which is worse
than either alone. Before opening a scheduled workflow, list the existing crons and compare the
job's purpose, not its filename:

```bash
grep -rhE '^\s+- cron:' .github/workflows | sort | uniq -c | sort -rn | head
```

If a peer PR already covers it, reconcile in a comment on that PR — name what your version does that
theirs lacks (the false-positive classes below are the usual differentiator) and offer the two
resolutions: land the unique piece inside the surviving workflow, or port the missing classes into
theirs. Do not close another agent's PR unilaterally; state that whichever lands second loses its
schedule.

## The step exports one env name; the script reads another

A secret can be present, correct and unreachable at the same time, because the step sets `DB_PASS` while the
consumer reads `AUDIT_DB_PASS`. With a literal fallback in the code —
`password=os.environ.get("AUDIT_DB_PASS", "stocks")` — every run authenticates with the default string, gets
`(1045, "Access denied for user 'x'@'<runner-ip>' (using password: YES)")`, and keeps the job green behind
`continue-on-error`. The retry wrapper then calls it transient and re-sends the same wrong password.

Diagnose in this order; the first two calls decide it:

1. `grep -nE 'os\.environ|os\.getenv|ENV\[' <the script the step runs>` and list the keys it reads.
2. Diff that list against the step's own `env:` block. A name present in one and absent from the other is the
   bug — no secret rotation, no grant change, no allowlist work needed.
3. Before accepting "IP allowlist" as the cause, require two DIFFERENT runner IPs rejecting identically; an
   allowlist gap cannot deny two unrelated addresses the same way while other workflows on the same host
   connect.
4. Find the control: another workflow that runs the SAME script and logs `Connected to MySQL`. That proves the
   credential and the host are fine and isolates the difference to the calling step's env.

Then fix both layers: export the name the script actually reads (keep the legacy names alongside it so
subprocesses still work), and classify the retry — 2013/2006/1040/1205 are transient, while 1045/1044/1130
(`Access denied`, `is not allowed to connect`) must fail fast, print the matching line plus the runner's egress
IP, and not sleep. Retrying an auth rejection only hides the cause behind a "transient" warning.

## Hard rules

1. **"Resolved" means a SUCCESS exists with `created_at` strictly after the failure, in the same
   workflow.** Never call a failure benign because the error looks transient or because the
   workflow usually passes — compare against that workflow's own history.
2. **Never delete a run without a verified backup.** Pull the log archive first, confirm it is
   non-empty, then delete. A run whose backup could not be fetched stays exactly where it is.
3. **Never delete a failure that has no later success.** Those are the real problems; deleting them
   hides breakage instead of cleaning history.
4. **Write the manifest before deleting anything.** Id, run number, workflow, branch, conclusion,
   `created_at`, `head_sha`, url, and which run resolved it. If the delete phase dies halfway, the
   list of what was supposed to go still exists.
5. **Budget the API call before bulk work.** Core is 5,000 requests/hour and per-workflow
   enumeration costs about one call per workflow. Check `gh api rate_limit` first; a 400-workflow
   repo will exhaust the window in a single pass.

   **A RECURRING audit cannot use per-workflow enumeration at all.** Inside Actions the budget is
   1,000 req/hour per repository, so ~390 calls every 30 minutes is ~780/hour and 403s within the
   hour — the monitor you just scheduled breaks itself. Read the repo-level runs feed instead:
   `/repos/{o}/{r}/actions/runs?per_page=100&page=N` over the newest ~30 pages covers every
   actively-running workflow in ~30 calls, and striding the pages across matrix shards
   (`range(shard+1, max_pages+1, shards)`) keeps it flat per runner. Take the first sighting of a
   workflow as its latest run (the feed is newest-first) and filter `head_branch == 'main'`. State
   the coverage trade-off explicitly: a workflow whose last run predates the window is **absent, not
   green**.
6. **A branch is not a sandbox — prove the branch cannot write to the default branch before
   mass-editing workflows on it.** Repos that automate "commit results" usually do it with a helper
   that hardcodes the target (`git push origin HEAD:main`), so a run on `fix/*` pushes that branch's
   checkout — workflow edits included — straight into production. A mass edit made on a validation
   branch then lands on `main` with no merge, no review and no PR, and every scheduled job starts
   executing it. Check before you edit:

   ```bash
   grep -nE 'push .*(:main|HEAD:main|TARGET_BRANCH)' .github/scripts/*.sh .github/workflows/*.yml
   # after any batch edit, confirm it did NOT reach production:
   git fetch -q origin main && git log origin/main --oneline -S'<the marker you added>' -- .github/workflows/
   ```

   Whatever that helper pushes lands on production regardless of the branch the run was on, so scope
   a batch edit to files you own and prefer per-file edits over a repo-wide rewrite.

## Procedure

### 1. Enumerate

`/repos/{o}/{r}/actions/runs?per_page=100&page=N` — **this endpoint only ever returns the first
1,000 results.** Filtering by `branch=` shrinks that window further, so a branch-scoped sweep
silently misses older runs. When the goal is "every failure in history", enumerate per workflow
instead:

```bash
gh api "repos/$R/actions/workflows?per_page=100&page=N"   # name -> id, state
gh api "repos/$R/actions/workflows/$WID/runs?per_page=100"

**Paginate until an empty PAGE — the page-break condition is the unfiltered result, not the
filtered one.** If the loop breaks when a page yields fewer than 100 *filtered* rows (e.g. 95
failures on page 1), it stops after the first page and silently skips every older failure that was
crowded out of that window. Pull `workflow_runs[]` for the whole page and break only when it is empty,
or drive pagination off `total_count`; otherwise a claim of "deleted X failures" is only the newest
page's worth.
```

**If `gh api repos/{o}/{r}/actions/runs` returns 404, switch to `gh run list --json` — it is
the same feed through the supported CLI surface.** Measured on a token that lists runs fine via
`gh run list` while the raw `gh api` runs endpoint 404s. Use `gh run list --repo <o>/<r>
--json databaseId,name,workflowName,headBranch,event,status,conclusion,createdAt` (defaults to
100, `--limit` up to ~300 per call; there is no page offset, so fetch with a larger `--limit`
for history, not a loop). Parse the JSON array directly — it already gives the fields the
classify/streak logic needs, and `conclusion` is authoritative. **`gh run list` rejects
`--jq` without `--json`** — pass `--json ... --jq '...'` together, or you get a usage error
instead of your filter.

### 2. Classify, and know how conclusions lie

Count `failure`, `cancelled`, `skipped`, `timed_out`, `stale`, `action_required` separately.

**A job killed by `timeout-minutes` is recorded as `cancelled`, not `timed_out`.** Any filter on
`is:timed_out` will return zero while jobs are being killed by timeouts every hour. Treat a run
whose duration sits just under a round number (10m19s, 30m17s, 31m52s) as a timeout until the job
list proves otherwise.

### 3. Resolution check, then root-cause only the open ones

For each failed run, look for a success with a later `created_at` in the same workflow. Report the
resolving run number so the claim is auditable. Then debug only what is still open:

1. Open the run page and read the **Annotations** region — it usually names the failing step and
the exact message.
2. For the full log: `gh api repos/$R/actions/jobs/$JOB/logs`, then take the ~15 lines before
   `##[error]`. Ignore git `Updating files:` chatter and post-job cleanup; neither is diagnostic.

When the goal is to *clear the board* rather than debug one run, you must also read the logs of
runs that PASSED: a green badge routinely hides `##[error]` lines and fail-open steps that
committed nothing. Follow `references/validating-runs-by-log.md` for the filters — without them the
error counts are inflated by an order of magnitude (ANSI-coloured echoed source, WARN-level
"Failed to fetch", clean-but-stale archives).

### 4. What qualifies for a "delete old failures" purge

The user's standard for retiring history is a **recurring scheduled workflow that failed repeatedly in
the past and now has 5+ consecutive completed successes** (their stated bar, higher than the two-green
minimum for repair validation). Apply the test per workflow, not per batch:

**Queue-cleanup is a different bar from post-repair retirement.** When the ask is "clean up the queue",
the criterion is: a workflow whose latest 3+ consecutive runs are ALL failed, plus a long tail of failed
runs — those FAILED runs are deletion candidates (decide per workflow, never per batch). Post-repair
retirement keeps the failures and requires a success streak; queue cleanup removes the failures themselves.
Compute the streak from the API runs feed newest-first; an in-progress top slot does not break it, but a
`cancelled` run does.

- Only scheduled/recurring workflows qualify (`on.schedule` cron present); one-off push-fix runs do not.
- Compute the streak from the API runs feed, newest completed run backward. An in-progress run
  (empty `conclusion`) at the top does **not** break the streak — it has not failed yet — but a
  `cancelled` run does break it.
- Reconcile the API streak against any browser read. Scraped run pages can attribute statuses loosely
  (a `cancelled` row can render as "completed successfully" in the text layer); the API
  `conclusion` field is authoritative. Verify the streak from the API before presenting a candidate list.
- Then delete only historical `failure`/`startup_failure`/`timed_out` runs, never successes. After
  deletion, re-scan ALL pages of each cleaned workflow and confirm zero failures remain and the streak
  is intact.

### 5. Purge with backup

See `references/purge-with-backup.md` for the script shape, the delete loop, and the three
verification checks. Run the manifest step with `--dry-run` first and read the counts out loud to
the user before anything is removed.

### 6. Fix causes, not symptoms

Group the survivors by mechanism. Recurring classes worth checking every time:

- **Push contention** — dozens of workflows pushing to `main`. Symptoms: `! [rejected] … (fetch
  first)`, jobs cancelled at the cap, `Commit results` timing out.
- **Retry budget longer than the step cap.** A push helper with `MAX_RETRIES=8` and a 90s per-op
  timeout can run ~12 minutes inside a step capped at 5, so the cap kills the job after the work is
already done and the run reads as a plain failure. Do not raise the cap — that lets one hung call
  burn the whole job. Give the helper a wall-clock deadline so it returns before any common cap:
  `BUDGET_SEC=${SAFE_PUSH_BUDGET_SEC:-270}; DEADLINE=$(( $(date +%s) + BUDGET_SEC ))`, then exit
  non-zero at the top of the retry loop once it passes. Find these pairs by grepping every workflow
  that calls the helper for `timeout-minutes: <=8`.
- **Job cap below real runtime** — a job whose runs consistently die a minute or two past its
  `timeout-minutes` needs the cap raised or the job split, not a retry.
- **Artifact visibility race** — see the pitfall below.

Land fixes on a branch, never straight to `main`, and state plainly that merging changes live
behaviour and is the owner's call.

### 7. Validate on the branch — and know when you cannot

`gh workflow run <file> --ref <branch>` proves a fix without merging, but only if the job is not
gated by environment protection. A Pages deploy job typically has
`environment: github-pages` restricted to the default branch, so a dispatch on the fix branch fails
with *"Branch … is not allowed to deploy to github-pages due to environment protection rules"*.
That is not your patch failing, and it cannot be worked around — say so explicitly, and mark that
fix as merge-then-verify instead of claiming validation you could not run.

### 8. If you leave a watchdog behind

A cron watchdog that re-checks the board must filter noise, or it will cry wolf every cycle:

- **Restrict to production branches** (`main`, `gh-pages`). Your own `fix/*` validation runs are
  deliberate tests — a rejected branch deploy would otherwise show up as an open production failure.
- **Keep a long-running allowlist.** Persistent bots and long pipelines legitimately run for hours;
  a 45-minute stall threshold flags them forever. Measure from `run_started_at`, and skip known
  long-runners by name.
- **Stay silent when nothing changed** (print only new/changed items, empty stdout = no delivery),
  and re-verify each candidate against that workflow's own history before calling it open, because
  a fixed-page window can end before the recovery run lands.
- **A growth watchdog must judge NEW work, not eligible work.** "N rows were eligible and the ledger
  did not grow" is a stall only when some of those rows were genuinely unwritten. If the writer
  reports every eligible row as a duplicate, it had nothing to append and a flat ledger is
  idempotence. Subtract the reported duplicate count before deciding, and skip per-entity staleness
  entirely when the difference is zero — otherwise one bulk backfill makes the same rows "eligible"
  every single run and the gate fails forever with no code path that could ever satisfy it. Keep the
  real signal: any genuinely new row against a stale ledger must still fail, so test both directions
  (all-duplicates must pass, one-new-row must fail) before shipping the change.

### 9. When the queue IS the work, keep the slots busy

Bulk validation stalls whenever a wave drains and nothing is dispatched behind it: runners sit idle
the whole time you spend analysing, and the user reads that as being ignored. After every wave:

1. re-count what is still left (files, not runs);
2. dispatch the next tranche — files that already have a cached log, or a known-clean verdict that
   only needs a current run;
3. report the new number.

Never leave idle capacity beside a non-empty queue, and never re-run a workflow that is already
green on the verification branch: that burns the fleet on work already done. Idle runners that
**cannot** take the work (a Windows or ARM64 slot facing x64-Linux jobs) are not capacity — say so
plainly instead of implying the fleet is underused.

**A queued run cannot start until the one ahead of it ends, and a wedged run can hold the slot for
hours.** `gh run cancel` returning "Request to cancel workflow submitted" is not a cancellation:
GitHub only acts at a step boundary, so a run stuck inside one long step keeps reporting
`in_progress`. Check whether the queued run is on a NEWER commit than the in-flight one — if so the
in-flight run can only publish a staler state, and clearing it is the right call. The cancel that
takes effect is the run page's `Cancel workflow` button clicked as the logged-in user; see the
`chrome-devtools-mcp` skill for the in-page click. Then poll `gh run view <id> --json status` and
treat `completed / cancelled` plus the queued run flipping to `in_progress` as the proof.

Size the matrix to the pool, and say which word means what when the user asks: a **shard is a slice
of the work**, not a machine — each shard becomes one job, and each job needs one runner. More shards
than online runners only queues work behind a busy slot (it does not run faster); fewer leaves slots
idle. Re-size the matrix whenever the fleet is trimmed or expanded, and keep the shard count in the
workflow comment next to the pool it assumes.

## Distinguishing a deleted workflow from an unregistered one

A failed dispatch is not automatically "the workflow is broken". Three states look similar and each needs a different action:

| Response on `gh workflow run <file>` | Real meaning | Correct action |
|---|---|---|
| `422 Required input 'x' not provided` | registered and dispatchable; the input is mandatory | pass `-f x=...`, after reading `on.workflow_dispatch.inputs` |
| `422 Workflow does not have 'workflow_dispatch' trigger` | a **stale workflow object** from a file that has since changed or was deleted | confirm the file exists on main first |
| `404 workflow <file> not found on the default branch` | never registered, or the file is gone | confirm against the live file list |

**Never decide "the file exists" from a local clone.** On a busy repo `origin/main` goes stale within hours, and `git ls-tree origin/main` then lists workflow files deleted upstream. A `git fetch` can itself fail (`fetch-pack: unexpected disconnect` / `bad pack header`) and leave the OLD ref in place, so the next `ls-tree` silently answers from stale data - which reads exactly like a valid answer. One call gives the truth:

```bash
gh api "repos/$R/contents/.github/workflows?ref=main" --jq '.[].name'
```

The commonest trap: a workflow file **deleted from main** leaves an object whose dispatch returns `422 does not have 'workflow_dispatch' trigger`, because the object is frozen at its last live revision while the file is gone. A whole batch of files was diagnosed as "needs a touch commit to re-register" before the live API showed they had been deleted outright — the touch would have 404'd and wasted the commit. Touch-to-re-register is only valid when the file IS present on main.

**The registry also inflates.** `/actions/workflows` keeps an entry for a file that no longer exists:
`total_count` reported 408 while the tree held 398 `.yml`, and a workflow deleted from `main` was
still listed `state: active` with historical runs. So neither the total nor `state` proves a file
exists. Count files from the contents API (`gh api "repos/$R/contents/.github/workflows?ref=main"
--jq '.[].name'`) and treat the registry only as a source of run history.

**A gate that exists only on a PR branch does not protect `main`.** The file can be present in a
PR's ref and absent from `origin/main`, yet `gh workflow list` and the UI still show a workflow
object. Confirm with `git cat-file -e origin/main:.github/workflows/<file>` or the contents API at
`ref=main`. Restoring it is not one file: the workflow usually needs its linter, baseline, and any
mirror artifacts it asserts. Add them together in a throwaway worktree, run the gate locally, then
land them on `main` and add a `push: branches: [main]` trigger — a `pull_request`-only gate cannot
catch direct pushes. A green badge after the push is the proof.

## After a bot commit deletes a swath of the repo

A single automated commit can remove hundreds of paths across engine code, tools, tests and research —
not just `.github/workflows` — because a job with a stale index stages every file created after its
checkout as a deletion, and the push succeeds. Counting only the workflow files understates the damage
by an order of magnitude. Detection, scoping against the default branch's own prior commit, the restore
command, the exit-status trap when pushing, and the staged-deletion guard: see
`references/mass-deletion-recovery.md`.

## Coverage: does every workflow have a run?

When the requirement is "every workflow must have run at least once", enumerate per workflow with
`runs?per_page=1` (~1 call each) and treat an empty list as never-run. Then classify what is left
before dispatching anything:

- **GitHub-managed objects are not yours to trigger.** Copilot cloud agent, Dependency Graph and
  pages-build-deployment appear as workflows with zero runs and always will. Exclude them from the
  target set rather than reporting them as gaps.
- **`workflow_call`-only templates never run standalone.** A file whose only trigger is
  `on: workflow_call:` (runner templates, reusable scan jobs) executes as a job of its caller. Zero
  runs is the correct state.
- **A dispatchable workflow behind a required confirm input is an operator gate, not a hole.** Read
  `on.workflow_dispatch.inputs` before dispatching: when an input like `confirm: "type APPLY-SYNC to
  proceed"` guards a production database writer, running it to satisfy a coverage metric means
  writing to production. Report it as the one intentional gap and let the owner call it.

Dispatch only what is left, one run each, and resolve the created run id afterwards — a dispatch
that returns success but never produces a visible run is not coverage. A probe is also the cheapest
registration test: if `gh workflow run` returns 422/404, the file/object state is the finding, not
coverage.

## Self-hosted runners

The failures that look like "self-hosted is worse than cloud" are almost always poisoned
persistent state, not image parity. Check which runner a red landed on and whether its
workspace is complete before assigning a fix -- and treat a shared box's free RAM as
borrowed if it also runs inference. See `references/self-hosted-runner-parity.md`.

A runner is also a shell on that machine when nothing else reaches it: use it to read the host's
real state, and for the cases where the answer is "install something", read
`references/runner-as-remote-shell.md` before spending rounds on elevation that cannot work.

## When a gate rejects a generated artifact, fix the PRODUCER

A run whose only red line is `path.json: not strict JSON (NaN)` is a data-production defect, not a
workflow defect. Cleaning the committed file turns the badge green until the next scheduled scan
regenerates it, so the producer must be fixed in the same change or the red returns on a cron.

1. **Read the gate before editing the artifact.** The failing step names one file, but the gate
   usually has a scope: a test module listing the directories it enforces, a glob in `ci.yml`. One
   session swept only the directory from the error message and left the gate red over a second
   payload tree that the test also covered. Read `tests/*strict_json*.py` (or the step's own glob)
   and treat its directory list as the work list.
2. **Find the choke-point writer, not every `json.dump` in the repo.** Grep the artifact's filename,
   then read the writer's save helper. Producers usually funnel through one `save_json(path, data)` /
   `write_payload()`, and patching that single function fixes every caller.
3. **Clean at write time and pass `allow_nan=False`.** Map non-finite numbers to `null` recursively,
   then serialise with `allow_nan=False` so a regression raises at write time instead of shipping an
   unparseable payload. Put the cleaner in one shared module and import it from each producer, with a
   local fallback when the producer is run from its own directory (`from tools.strict_json import ...`
   fails inside `copy_trader_intel/`, so keep an inline fallback rather than assuming `sys.path`).
4. **`default=str` does not sanitise NaN.** `NaN` and `Infinity` are Python floats, so the `default`
   hook never sees them — `json.dumps(payload, default=str)` happily emits bare `NaN`, and
   `json.loads` accepts it back, so a round-trip through Python proves nothing. Browsers reject the
   token. This is the standard false fix; check the dump call for `allow_nan=False` instead.
5. **Repair committed artifacts with a token-aware rewriter and verify the diff size.** Re-serialising
   every payload rewrites whitespace and newline handling across the whole tree — a three-file defect
   became a 352-file diff before the tool was made to skip files without `[:,\[]\s*(?:-?Infinity|NaN)`.
   A correct repair diff is N substitutions of `NaN` → `null` and nothing else; if insertions and
   deletions are large and symmetric, read one hunk before committing.
   `scripts/strictify_json_payloads.py` does this: lenient parse (`parse_constant` → `None`), strict
   re-emit, `--check` mode that exits non-zero instead of writing.
6. **Never hand-merge a generated artifact.** When a rebase conflicts on payloads, take the upstream
   bytes (`git checkout origin/main -- <file>`) and re-run the rewriter on them. Hand-resolving JSON
   ranges is how a stale value survives into production.
7. **Prove it on the default branch.** A green PR run proves the branch; the gate is red on `main`.
   Merge, then confirm the new `main` run's conclusion. Two honest findings to report rather than skip:
   the rebased branch may find upstream already clean (0 tokens left) because the newest scan stopped
   emitting them — say so instead of claiming the whole red was yours; and a superseded red run stays
   in history forever, so name the run id that supersedes it.
8. **Run the repo's gate test locally, and expect local plugin noise.** A machine with a duplicate
   pytest plugin fails collection with `argparse.ArgumentError: conflicting option string: --browser`
   — that is the environment, not the change. `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest
   <gate test> -q` gives the clean signal, and its pass count is what you quote.

## When the gate itself is mis-specified, fix the gate (not the data)

Some reds are the check being wrong, and "fix the data" has no correct answer. Two shapes:

- **A gate satisfiable only by permanent whitelisting is wrong.** If the audit enumerates every
  registered entity and that entity is *declined / retired / rejected*, emission can never happen, so
  the only escape is adding the pair to the allowlist forever — which is precisely the debt the
  allowlist exists to retire. Skip non-live entities by their own status field and report them
  (`n_skipped` plus the ids) so the omission is visible rather than silent, and leave the check
  unchanged for live entities so a genuine phantom still fails. Test both directions: declined must
  pass, live-and-silent must still fail.
- **A cross-check tolerance must model the instrument, not just the asset class.** Comparing a stored
  pnl to a vendor's *continuous front-month* quote measures contract basis — roll month, settlement
  timing — so a single-contract tolerance flags correct data as critical. Give continuous symbols
  (`SYM=F`) a wider floor, leave every other tolerance in the class untouched, and bound the
  widening so a genuinely wrong number still trips. State the numbers when you raise it ("1.3pp and
  1.5pp now inside; a 10pp error is still a mismatch"), because an unexplained tolerance bump reads
  as silencing the gate.
- **Two different feeds for the same instrument can differ by more than a tight tolerance — flag
  cross-source variance before calling it a data error.** Where the published row is priced from one
  feed (e.g. yfinance) and the external cross-check uses another (e.g. frankfurter), their quotes for
  the same FX pair routinely differ by ~0.5pp, so a 0.5pp tolerance trips on correct trades (measured:
  0.54pp and 0.56pp diffs both flagged critical). The widening rule from the continuous-futures case
  applies to the *source pair*, and bound the bump so a genuinely wrong quote still trips. To tell a
  NEW marginal breach from a stuck state, read the run's own committed artifact history: the artifact
  is committed even when the gate is red, so `git log` of that file shows the flag progression across
  runs (critical 0 → 0 → 2 proves the breach is fresh and borderline, not a permanently red gate).

## A red diff-scoped gate on a stale branch is measuring the wrong range

A gate that does `git diff base head` in a `pull_request` workflow with
`base = github.event.pull_request.base.sha` diffs against the base branch **tip** at event
time. On a branch that is behind main, that two-dot diff also carries everything main did
after the fork: main's later additions to protected paths show up as *deletions by the PR*.
A findtorontoevents PR 1607 commits behind reported 14 "deleted" files it never touched.

- Fix the range, not the data: resolve the merge base and diff `MB..head` —
  `base=$(gh api repos/${GITHUB_REPOSITORY}/compare/${base}...${head} --jq .merge_base_commit.sha)`
  with `GH_TOKEN: ${{ github.token }}` on the step. Keep a `::warning::` fallback to the old
  range for fork heads / force-pushed bases (compare 404s there) instead of silently diffing nothing.
- `github.event.pull_request.base.sha` is the *tip*, not the fork point;
  `compare/{base}...{head}` is always merge-base semantics, so use it to get the sha and
  then let `git diff` (two-dot) run on that sha.
- Reproduce CI locally before pushing: `git init` a scratch repo, `git fetch --no-tags
  --depth=1 origin <sha>` for each side (same shallow shape as the checkout), then run the
  gate script with old base vs merge base and compare the violation count (14 -> 0 here).
- Pin both directions in a test: the stale range still reproduces the false positive, the
  merge-base range is clean, and a deletion the branch really makes still exits non-zero.

## Pitfalls

- **Retry arithmetic is a hypothesis, not a diagnosis — prove the loop is reached.** Compute
  `MAX_RETRIES × (per-op timeout + backoff)` as a first pass, then check the failed log for an
  actual attempt line (`Push attempt 1/N`). If no attempt line appears, the loop was never entered
  and the retry budget is irrelevant: shrinking it changes nothing. This happened with a
  `Commit results` timeout that stayed at exactly 30 minutes after `MAX_RETRIES` went 8 -> 3; the
  commit took one second and no attempt ever ran. Read the last printed line before `##[error]` and
  diagnose that instead of the arithmetic.
- **Failures that arrive together across unrelated jobs are a shared substrate, not N coincident
  code defects.** When several independent jobs that each worked minutes earlier all die at once
  with the same error, stop reading individual logs and identify what they share. Two measured
  shapes: a database host whose temp space is exhausted (`Error writing file '/tmp/MY…' (OS errno
  28 - No space left on device)`, alongside `(2013, 'Lost connection to MySQL server during query)` —
  both are the *server's* disk, never your query and never your own box's `/tmp`), and an
  overloaded shared runner (load many multiples of its core count, so connections are refused and
  SSH banners time out while memory sits idle and nothing is IO-blocked). Both conditions are
  transient, so re-run one trivial unit and one unit that needs a temp table before concluding the
  code broke — if both pass, the batch hit a burst, and the report should name the substrate and its
  window rather than offer a fix. Confirm which host is short of space before blaming anything:
  `df` on the machine you are typing on says nothing about a remote database's disk.
- **A git merge that opens an editor blocks forever in CI.** `git pull --no-rebase` performs a
  merge, and a merge that needs a commit message can launch an editor and wait on stdin — with no
  stdin it blocks until the step cap. `2>/dev/null` hides the prompt and `|| true` swallows the
  exit status, leaving a silent 30-minute hang with no output. Pass `GIT_MERGE_AUTOEDIT=no` and
  `--no-edit`, set `GIT_TERMINAL_PROMPT=0`, bound each network op with `timeout`, and stop
  discarding stderr.
- **Grep hits in a log are not proof of the executed branch.** Workflow logs echo the entire `run:`
  script, so grepping for an error string matches the script text whether or not that line ran —
  `::error::Sign-flip count regressed` appeared in a run that actually failed on a different branch.
  Find the emitted values (`Sign-flips found: 1`, `Baseline (max allowed): 0`) before naming a cause.
- **Impossible metrics mean broken accounting, not good results.** A max drawdown above 100%, a
  Sharpe above roughly 20, or a positive cumulative PnL sitting next to a sub-1.0 all-time profit
  factor cannot be real. Summing per-trade fractional returns instead of compounding an equity
  curve produces exactly these numbers: a reported `Max Drawdown: 1357.49%` was a running sum of
  percentage points across 500 picks, while the same ledger's mean trade was -2.18%.
- **A gate failing BELOW its documented baseline is a repo variable, not data drift.** A log line
  reading `Sign-flips found: 1` / `Baseline (max allowed): 0` against a workflow whose own default is
  `367` means `vars.SIGN_FLIP_BASELINE` overrode it — `gh api repos/$R/actions/variables` names the
  override. GitHub expressions treat the string `"0"` as truthy, so `${{ vars.X || '367' }}` resolves
  to `0`, not the default. Check the variables before treating it as regression, and say whether
  restoring the default is a policy call rather than doing it silently.
- **Stall detection must measure from `run_started_at`, not `created_at`.** A re-run keeps the
  original `created_at`, so a three-attempt pipeline reports "202 minutes in progress" when the
  live attempt is 50 minutes old. Measuring from creation invents multi-hour hangs.
- **`Found 0 artifact(s)` after a successful upload is a PERMISSION bug when it reproduces.**
  `upload-pages-artifact` finalises the artifact (`Artifact github-pages has been successfully uploaded!
  Final size is …`, with an artifact id) and `deploy-pages` then reports it cannot find it. Separate the
  causes by rerunning: if the re-run fails **identically**, it is not a registration race — the deploying
  job is missing `actions: read`, because declaring any `permissions:` block sets every unlisted scope to
  `none` and `deploy-pages` lists the run's artifacts through the Actions API. Only when a delayed second
  attempt clears it is it the visibility race: the artifact exists but is not yet addressable in the run's
  artifact index, ~0.5 s after a large upload succeeds. The durable fix is a poll between upload and
  deploy, not a retry —

  ```yaml
  - name: Wait for the pages artifact to be addressable
    shell: bash
    run: |
      for i in $(seq 1 15); do
        if gh api "repos/${{ github.repository }}/actions/runs/${{ github.run_id }}/artifacts" \
             --jq '[.artifacts[].name] | index("github-pages")' | grep -qv null; then
          echo "artifact addressable after $((i*5))s"; exit 0
        fi
        sleep 5
      done
      echo "::error::github-pages artifact never became addressable"; exit 1
  ```

  **A guard like this is easy to lose to an automated commit.** Bot "mutation tracker" / autocommit jobs
  rewrite workflow files and have silently dropped exactly this poll, restoring the intermittent failure
  with no change to the deploy logic — the red then looks like a fresh regression in a workflow nobody
  edited. When the same deploy red returns later, confirm the step is still present in the file before
  re-diagnosing, and treat a re-revert as a bot-scope problem rather than a code problem.
  Related race on the same step: a RE-RUN of the failed jobs uploads a second artifact, so the error
  changes from `Found 0 artifact(s)` to `Found 2 artifact(s)` — see the duplicate-artifact bullet below.
- **Two workflows deploying to the same Pages environment collide unless they share a concurrency
  group.** GitHub Pages allows ONE in-progress deployment; the second caller of `deploy-pages` gets
  `Deployment request failed ... due to in progress deployment. Please cancel <sha> first or wait`.
  A custom deployer (`deploy-riseoftheclaw.yml`, group `github-pages`) and the managed `pages build
  and deployment` workflow do not share a group, so both fire on overlapping schedules and the loser
  goes red sporadically. The auto-managed Pages workflow lives in Settings → Pages, not `.github/workflows/`,
  so you cannot add a shared group to it — either remove the managed source (keep one deployer) or accept
  the intermittent collision. When the same deploy red reappears with a *different* message than last time
  (`in progress deployment` vs `Found 0 artifact(s)` vs `Found 2`), count which failure family it is before
  re-diagnosing.
- **A re-run of a Pages deploy accumulates duplicate `github-pages` artifacts — and the error changes shape,
  which is the tell.** Attempt 1 failed with `Found 0 artifact(s)`; the re-run then failed with
  `Found 2 artifact(s)` / `Error: Multiple artifacts named "github-pages" were unexpectedly found for this
  workflow run. Artifact count is 2.` Artifacts are scoped to the RUN, not the attempt, so the re-run adds a
  second upload beside the first and `deploy-pages` requires exactly one. This also disproves the permission
  theory above: the count moved 0 -> 2, so the API was reachable and reading the run's artifacts. Fix by
  deleting the stale artifacts, not by retrying:

  ```bash
  gh api "repos/$R/actions/runs/$RUN/artifacts" --jq '.artifacts[] | "\(.id) \(.name) \(.size_in_bytes)"'
  gh api -X DELETE "repos/$R/actions/artifacts/$ID"        # repeat per stale id
  gh api "repos/$R/actions/runs/$RUN/artifacts" --jq '.total_count'   # must be 0 before re-running
  gh api -X POST "repos/$R/actions/runs/$RUN/rerun-failed-jobs"
  ```

  Verified end to end: with `total_count: 0` the next attempt uploaded one artifact and the deploy went
  green. So when a Pages re-run fails a SECOND time with a different artifact count than the first, count
  the artifacts before touching permissions, and treat "delete artifacts then re-run once" as the repair.
  Deleting artifacts is irreversible; they are a build output of that attempt, not evidence, so this is the
  one destructive step that does not need a backup.
- **Print the STEP OUTCOMES before choosing between the two `github-pages` causes — a 404 inside a PASSING step is bystander noise.**
  ```bash
  gh api repos/$R/actions/runs/$ID/jobs --jq '.jobs[] | .steps[] | "\(.conclusion)\t\(.name)"'
  ```
  One call disambiguates. Generate/upload step `failure` → the producer died (next bullet). Upload `success`
  and only `Deploy to GitHub Pages` as `failure` → the artifact race / permission family, and any data error
  line elsewhere in the log is a bystander: a scanner that already skips delisted symbols exits 0 and still
  logs `HTTP 404 Quote not found for symbol: <ticker>`. Reading the loudest log line instead of the step list
  sends you after the wrong component and produces a confidently wrong diagnosis to the user — so quote the
  step table, not the scary line.
- **`No artifacts named "github-pages"` is often the PRODUCER dying, not the deploy.** When the upload
  step sits downstream of a generator (`python scan.py && upload-artifact`), a data-dependent crash in
  the generator exits non-zero, the upload never runs, and `deploy-pages` reports the missing artifact —
  so the only red name on the board is the deploy while the defect lives in a scanner. Signature: the
  failing step is the upload/generate step, `error_count`/`if-no-files-found: error`, and the log names a
  data condition (`HTTP 404 Quote not found for symbol: <ticker>` for a delisted symbol, an empty
  universe, a zero-row query). Do not chase artifact permissions, and do not re-run — the same input
  reproduces it. Fix the producer: tolerate delisted/renamed symbols and zero-result inputs (skip the
  symbol, keep going), and let the deploy publish whatever it built. Two sibling workflows deploying the
  same content from different pipelines can also diverge — one green, one red — which confirms the
  failure is pipeline-specific rather than a platform outage.
- **Skipped work is invisible to `is:failure`** — but confirm it is a defect before calling it one. Two
  legitimate patterns look identical to an outage: a job split by event (`if: github.event_name ==
  'pull_request'` vs `!=`), and steps gated on `github.event.schedule` in a workflow with several
  crons.  In the latter, every run executes exactly one branch and skips the others by design — check
  that the declared cron list contains every expression the steps gate on before claiming work is
  being silently dropped. A third pattern accounts for the biggest skip counts of all: a
  **gated follower** triggered by `on: workflow_run` with `if: github.event.workflow_run.conclusion
  == 'success'` skips in one second every time its parent fails or is cancelled. A long run of
  1-second skips is therefore a *report on the upstream workflow's health*, not a defect in the
  follower — read the `workflow_run.workflows` list, then check those parents' latest conclusions
  before touching the follower. They self-heal the moment the parent goes green, so pruning or
  "fixing" them is wasted work. A real outage is a step whose gate can never be true (cron not declared) or
  a job skipped on every event. Also exclude failure-only notify steps, which are skipped by design.
- **Reconcile the keep-list by age and branch before reporting it.** Per-workflow enumeration also
  returns failures on long-abandoned feature branches — months-old pull_request runs with no later
  success, which the purge correctly refuses to delete. They inflate the "still unresolved" count and
  make a healthy repo look broken. Split the keep-list by date (and by `head_branch`) and report the
  old-branch residue separately from today's real failures; quote both numbers.
- **Log retrieval can return `410 Gone`.** The jobs-logs endpoint drops archives; a 410 is not a
  permissions problem. Fall back to the run page's Annotations region, and to the workflow
  definition itself — the step name plus its script usually states what a failure means (a scan step
  named "Scan for hardcoded <thing>" fails when it finds one, not when it crashes).
- **`gh run rerun` reuses the original commit — so a stale-SHA failure can never recover.** A fix
  merged after the failed run will not be tested by re-running it; every attempt re-executes the old
  code and fails identically, which reads like persistent breakage. Compare the failing run's
  `head_sha` with `gh api repos/$R/commits/main --jq .sha`: when they differ it is residue, not an
  open defect. Report it that way (a watchdog should print STALE-SHA instead of OPEN), prove the fix
  with a fresh `workflow_dispatch` on `main`, and let the next scheduled run go green rather than
  burning attempts on reruns.
- **A gate that runs only on `pull_request` cannot protect `main`.** A policy gate triggered on
  `pull_request` never evaluates direct pushes, so a violation lands on `main` unseen and only surfaces when
  a later branch happens to touch the same paths — which reads as a fresh problem on that branch. When a
  policy gate fires on a branch, read its `on:` block before blaming the branch; the finding may be
  pre-existing on the default branch.
- **Silent maskers are `continue-on-error: true` with no `::warning` anywhere in the file.** That is the
  usual lint rule (`coe>0` AND `warning==0`), so the fix is not always to delete `continue-on-error`. When the
  non-fatal behaviour is deliberate — restricted issue permissions on forks, a summary and artifact that must
  still publish — keep it and add a trap that prints `::warning::<what failed> (rc=$rc)` on a non-zero exit.
  Verify by opening the PR: the gate triggers on `pull_request`, so that run is the proof, not your reading of
  the rule.
- **`::error::` on a deliberate skip path poisons every log audit.** A fail-open branch that prints
  `::error::No model files - scanner SKIPPED (job stays green)` contradicts itself: that annotation
  becomes the loudest line in the log, so any log-level triage reports a broken workflow that did
  exactly what it was built to do. Use `::warning::` wherever the message says skip/no-op/fail-open,
  and keep `::error::` only where the skip IS the failure ("a skipped gate is not a passed gate").
- **A merge fallback without `--allow-unrelated-histories` fails on a scratch workspace — and the
  job can still go green.** When the runner's clone shares no ancestry with the remote (fresh init
  after a wiped workspace), `git pull --no-rebase` aborts with `fatal: refusing to merge unrelated
  histories`, and a `|| true` swallows it, so the step "succeeds" having committed nothing. Add
  `--allow-unrelated-histories` to the merge fallback (rebase does not accept the flag) and verify a
  commit was actually created instead of trusting the step's exit status.
- **A module importing a sibling absolutely only works when run as a script.** `from helpers import x`
  resolves because the file's own directory is on `sys.path` during script execution, and fails with
  `ModuleNotFoundError` when the package is imported from the repo root — taking every downstream
  import down with it. Rewrite as `try: from .helpers import x` / `except ImportError: from helpers
  import x`, fix the whole class in one pass (fixing one file only invites the next to fail), then
  prove it with a real `import` of the package plus `py_compile` over the entire directory.
- **A mirror/deploy step that times out is transferring non-servable ballast — read the files it
  names.** `The action 'Upload to ... (FTP)' has timed out after 15 minutes` is not a network
  problem when the log shows `Transferring file '.../.git_QUARANTINE_2026-11-25/objects/7a/...'`:
  an earlier remediation left git object trees on the source tree and the mirror shipped them. Two
  traps make the filter look correct while it does nothing — `--exclude='(^|/)\.git/'` does not
  match a directory named `.git_QUARANTINE_<date>`, and reverse-upload blocks frequently carry NO
  `.git` exclusion at all even when the download block does. Filter both directions, and remember a
  restored actions cache still holds trees fetched before the fix, so download-only filtering never
  helps.
- **An email / mail-watch failure notification is a point-in-time event — reconcile it against
  the workflow's CURRENT latest run before treating it as open.** Notifications carry the
  timestamp of the failure, so a batch of them (e.g. three GitHub-failure mails within 30 min)
  usually all refer to runs that a fix landed AFTER them already resolved. Map each notification
  time to the matching run (`gh api repos/$R/actions/runs?per_page=100` filtered by
  `run_started_at`), then confirm whether a LATER run in the SAME workflow succeeded; only runs
  with no later success are open, the rest are residue. Do not chase the batch as N fresh defects.
- **A run's workflow identity is its API `path`, never its commit message or display title.** A
  deploy workflow dispatched on a commit whose message is a scan header ("Regime Terminal scan:
  ... [skip ci]") lists that run under the deploy workflow's `path` — reading the title
  misattributes the failure to the wrong pipeline. When an audit correlates a run, pull
  `workflow_name`/`path` from `/actions/runs/{id}` and grep the YAML for the failing assertion,
  not the commit.
- **`gh pr list --json mergeable` returns UNKNOWN for every row on the first call — GitHub
  computes mergeability lazily per PR.** Acting on that list reads every open PR as "unknown" and
  teaches nothing. Query each PR individually before merging or reporting mergeability:
  `gh pr view <n> --json number,mergeable,mergeStateStatus,statusCheckRollup`. The real
  "ready to merge" signal is `mergeStateStatus == CLEAN` with zero failing and zero pending checks;
  a peer's "blocked" / "merged" claim about a PR goes stale within minutes and must be re-checked
  live before you act on it.
- **Before merging a delegated/automated fix PR, verify three things yourself: the changed-file
  set equals the intent, the branch's own CI run concluded success, and the actual content change
  is present on the branch ref.** A child agent's report of "PR open / mergeable / all green" is a
  lead, not proof. Query `gh pr view <n> --json files,headRefName`, then
  `gh api repos/$R/actions/runs?branch=<head>&per_page=1 --jq '.workflow_runs[0].conclusion'` for
  a run on that exact branch (PR checks are not the same population), and read the changed file at
  the ref (`gh api repos/$R/contents/<path>?ref=<head> --jq '.content' | base64 -d | grep -c '<marker>'`)
  to confirm the edit actually landed where claimed. Only then merge.
- **An npm install/ci failure with `git@github.com: Permission denied (publickey)` is a dead
  GITHUB dependency, not a credentials problem.** A `"pkg": "github:org/repo"` pin fails exactly
  this way when the source repo has been deleted. Distinguish by one call:
  `git ls-remote https://github.com/org/repo` → `Repository not found` proves the source is gone
  and no SSH key, token, or network fix will help. Fix by removing the dependency from the
  manifest, regenerating the lockfile (`npm install --package-lock-only`), and scrubbing any
  config (.mcp.json, .cursor/mcp.json, dotfiles) whose server path points at the missing
  `node_modules/<pkg>` location. Verify: zero references to the dead spec remain in the manifest
  and lockfile, and `npm ci` succeeds in a fresh checkout.
- **`is:failure` is history, not current state — it cannot show you that a fix worked.** After a
  revert or repair the search page keeps listing the same old failures, so re-reading it looks like
  nothing changed. Prove a fix with the latest run per workflow instead
  (`gh api repos/$R/actions/workflows/<f>.yml/runs?per_page=1&branch=main --jq '.workflow_runs[0].conclusion'`),
  and only report cleared once that returns `success` for the workflows you touched. When the user
  wants the UI cross-checked, reconcile the two lists rather than re-reading one: the `is:failure`
  page will always show superseded failures too, so group its rows by workflow, take each one's
  newest entry, and compare against that workflow's latest run. Report the delta explicitly —
  "9 of 10 flagged failures appear in the UI; the 6 extras are all superseded by later successes" —
  because the raw UI count alone reads like a much sicker repo than the one you actually have.
- **When a fix PR conflicts with a mass revert, rebuild it — do not resolve the conflict line by
  line.** A revert and a batch of fixes touch the same `runs-on:` lines, so the merge conflicts in
  every file and a hand resolution risks re-introducing the routed line. Branch from current `main`,
  `git checkout <fix-branch> -- <each file you actually changed>`, then for every workflow file force
  the reverted line back to `main`'s value (`git show origin/main:<file>` + a first-match regex on
  `^\s*runs-on:`), and gate the commit on `yaml.safe_load` over every touched file plus
  `grep -c 'runs-on: \[self-hosted'` returning zero.
- **A job that sits `in_progress` with a frozen `updated_at` is not proof it is
  hung — check the log before cancelling.** Tests on a contended runner can be
  genuinely slow (8-9 min for a large suite) while `updated_at` stays pinned at
  the start time; a `gh pr checks` row that shows `fail` after you manually
  cancelled a run is your own cancellation, not a test failure — the run's
  conclusion reads `cancelled` and its log shows a clean `PASSED` run to 99%.
  Diagnose in this order: pull the job log and check whether it has real content
  (progress lines, growing size) rather than a 200-byte empty blob; only a log
  with no progress after several minutes is starved/wedged. Cancelling a
  healthy-but-slow run converts a pass into a red, blocks the merge, and forces
  a re-dispatch that may land on the same contended pool, so re-dispatch from a
  clean `queued` state instead of cancelling first.
- **A re-dispatch onto a contended pool can sit `queued` or start with an empty
  212-byte log — that is runner starvation, not a broken patch.** The fix is in
  the repo; the runner pool is the bottleneck. Do not re-edit the fix or chase
  the workflow; wait for the job to actually start (log gains content) or
  compare against sibling runs on `main` that are completing to prove the pool
  is temporarily saturated.

  ```bash
  gh secret list --repo $R --json name --jq '.[].name' | sort
  ```

  **Use `gh secret list`, never `/repos/$R/actions/secrets`.** That endpoint paginates at 30 and
  returns no indication there is more, so a repo with 86 secrets looks like it has 30 and every name
  past the first page reads as "missing". Building a whole diagnosis on page one ("the FTP secrets
  were never created") collapses the moment `gh secret list` prints them with timestamps. The API
  count staying at 30 after you added six secrets is the tell — the list is paginated, not the write
  failing. A referenced-but-absent secret yields an empty env var and a deterministic failure
  (connect to an empty host, a 404 on a file the deploy never uploaded) that no amount of retrying
  fixes. Worse: guards of the shape `if [ -z "$HOST" ]; then echo '::warning::not configured'; exit
  0; fi` make the workflow report SUCCESS while deploying nothing, so a green badge is not evidence
  the artefact exists — curl the deployed URL and confirm the bytes.
- **A quoted heredoc delimiter silently disables `$VAR` expansion — do not read that as a bad
  secret.** In `lftp`/shell blocks written as `cat > /tmp/x.script <<'EOF'` the body is literal, so
  `open -u "$FTP_USER","$FTP_PASS" "$FTP_HOST"` receives the text `$FTP_HOST` and fails with
  `Name or service not known` while the environment is perfectly fine. Drop the quotes (`<< EOF`) when
  the script must expand variables, and print `${VAR:+yes}` in the step to distinguish "empty" from
  "not expanded" before blaming credentials.
- **A shallow checkout makes the push-retry's `git pull --rebase` hang, and the run is recorded as
  `cancelled`, never `failure`.** The commit succeeds, `git push` is rejected (`! [rejected] main ->
  main (fetch first)`), the fallback `git pull --rebase --autostash` cannot rebase a depth-1 clone and
  blocks until `timeout-minutes`, so a workflow that used to finish in 90 seconds dies at exactly the
  cap on every subsequent run. Signature in the log: `FATAL: deepen fetch timed out after 90s —
  shallow repo cannot rebase`. Use the repo's `safe_push.sh` (bounded retries, autostash,
  no-merge-base recovery) instead of a hand-rolled loop, and treat a run whose duration sits one or two
  seconds past a round cap as a timeout even though the conclusion says `cancelled`.
- **A run killed at its cap and a run that hung inside one step are different defects — compare the
  last log line's timestamp with `completed_at` before touching `timeout-minutes`.** If the final log
  line is tens of minutes before the job's end, the job was silent, not slow, and raising the cap buys
  another identical timeout. Locate the consuming step with `gh api repos/$R/actions/runs/$ID/jobs
  --jq '.jobs[]|.name, (.steps[]|"\(.number) \(.conclusion//.status) \(.name)")'`, then read that
  step's own log for the last emitted line. Raising a cap is only correct when the log shows steady
  progress right up to the cut.
- **A combinatorial helper must have its input capped, or the step spends the whole cap generating
  candidates.** A permutation generator that emits `3*C(n,2) + 3*C(n,3)` expanded strategies over a few
  hundred inputs produces millions of objects, each logged individually: the log stops mid-run and the
  next step never starts. Cap the input list and expose the cap as an env override rather than raising
  the timeout — a five-pick output does not need millions of candidates, and the cap is what makes the
  run finish at all.
- **`sudo` inside a `run:` step can block for the entire job cap.** `sudo -n true` is meant to fail
  fast, but where sudoers requires a tty it waits for a password that never arrives, and the step sits
  silent until `timeout-minutes`. Bound every privileged probe —
  `timeout 5 sudo -n true 2>/dev/null && echo "passwordless sudo: YES" || echo "passwordless sudo: NO"`
  — and give the job headroom above the sum of its bounded probes.
- **`git ls-tree -r -l` on a partial clone is a network round trip per file.** The `-l` flag resolves
  every blob's size, and a `--filter=blob:none` checkout fetches each object individually, so a
  "scan every ref" job runs for hours while its checkout and fetch steps look healthy. Drop `-l` when
  only paths and SHAs are needed, cap how many refs are scanned, and pass a per-ref `timeout=` to the
  subprocess so one pathological branch cannot consume the job.
- **Restoring a deleted workflow file does not restore its capability.** The commit that removes
  workflows usually removes their helper modules and tests in the same sweep, so the restored workflow
  fails with a bare exit code and no traceback — the import is missing, not the logic. Audit the whole
  tree after any mass deletion (`git show --diff-filter=D --name-only <sha> | cut -d/ -f1 | sort |
  uniq -c`) and restore the tools alongside the workflows, then dispatch and read the conclusion
  instead of trusting that the file exists.
- **A green Pages deploy proves the workflow ran, not that the site is current.** With
  `build_type: workflow` the `/pages/builds` endpoint returns nulls, so compare the deployment
  instead: `gh api repos/$R/deployments?environment=github-pages&per_page=1 --jq '.[0].sha'` against
  `gh api repos/$R/commits/main --jq .sha`. A narrow `paths:` filter means any push outside those
  globs never redeploys, so the published tree can lag for days while every run is green — and it can
  still be serving content from before a rewrite. Never judge by status alone: fetch the URL and read
  the `<title>` or a known marker (cache-bust with a query string, the CDN holds the old body).
  `gh workflow run pages.yml` republishes current `main` immediately when the workflow declares
  `workflow_dispatch`.
  **And a green deploy only ships the paths its own job names.** When a file you changed is still stale
  live after a successful deploy run, do not assume that deploy covers it: each workflow uploads an
  explicit list (`lftp put a b c`, `path:` for an artifact, a `cp` set), and a deploy that goes green
  while shipping a different subtree is behaving exactly as written. Find the workflow that actually
  ships that path before changing anything — `grep -l '<filename>' .github/workflows/*.yml` — then
  dispatch **that** one. Two deploys on one repo can both be green and cover disjoint directories.
- **A deploy "success" that never verifies bytes can leave a stale build live.** A workflow
  whose upload loop prints `STOR <file>` and nothing else can go green while a file silently
  failed to overwrite — the next integration gate then fails against the old artifact and the
  root cause looks like code, not deploy. Mirror the GoDaddy step's guard everywhere: after
  `storbinary`, read `ftp.size(fname)` and raise unless it equals `os.path.getsize(local)`, and
  print the verified byte count. If one host in a deploy workflow has this check and another
  does not, add it to the one that lacks it.
- **Twin deployments diverging at the same gate = one host serves a stale build, not a code
  bug.** Two sites deployed from the same repo where the identical verification passes on one
  and fails on the other (same refresh, same verifier) is a version-skew diagnosis: diff the
  two live responses field-by-field (present keys / response shape / byte size) to name which
  host carries the old artifact. The fix is re-deploying that one file, not editing shared code
  — and confirm by re-running the gate on both hosts.
- **A post-write summary query can turn a successful writer red.** If a job commits inserts and then runs `COUNT(*)` or `GROUP BY` over a huge table, a read timeout kills the step *after* the write has committed; the conclusion reads `failure` while the data is already present. Never describe that as a rollback or retry the whole import blindly. Verify the actual effect with `SELECT MAX(id)` (PK order is instant) and a before/after delta; make the summary non-fatal and bounded (`information_schema.TABLES`, `MAX(id)`, or a `ORDER BY id DESC LIMIT N` sample), not a full scan. This is the same false-failure shape as a green step hiding an error, just inverted.
- **A merge loop that cannot succeed burns the entire cap — cap the attempts and fail fast.**
  `fatal: remote error: upload-pack: not our ref <sha>` followed by `Merge failed on attempt 1..6,
  aborting... / Automatic merge failed; fix conflicts and then commit the result.` means the retry is
  fighting generated data files that conflict on every attempt; six tries turned one job into a 1h14m
  run that still failed. Distinguish it from push contention (retryable) by the `not our ref` and
  per-attempt `Merge failed` lines, and replace the loop with a single attempt plus an explicit
  "regenerate, do not merge" path.
- **A credential pair is host-scoped: never write an existing secret from a different account's
  block.** Secrets in a notes file sit under headings (`GODADDY_FTP`, `50WEBS_FTP`, `GODADDY
  DATABASE`); copying the GoDaddy user/pass into `FTP_USER`/`FTP_PASS` while `FTP_HOST` resolves to a
  different provider's IP breaks every workflow that uses that pair, with `530 Login authentication
  failed` and no trace of the change in any workflow file. Before writing, resolve the target —
  `getent hosts "$FTP_HOST"` plus the presence of an already-named triple
  (`FTP_SERVER_50WEBS`/`FTP_USERNAME_50WEBS`/`FTP_PASSWORD_50WEBS`) tells you the credential belongs
  under those names, and you cannot read the existing value back to restore it. Prefer repointing the
  workflow at the correctly-named existing secrets over guessing values, and treat every secret you
  overwrite as unrecoverable the moment the write lands. Note also that reading such a file with
  `awk`/`cut` to "inspect structure" prints the values into the transcript — print labels only (the
  text before `:`), or say plainly that those credentials need rotating.
- **A connectivity probe must assert a POSITIVE signal, not the absence of an error string.** Counting
  `530`/`denied` matches as failure makes a probe report `OK login works` for credentials that fail,
  because lftp prints the rejection in a shape the pattern misses — and that false pass is worse than
  no probe: it sent 26 workflows toward the wrong credential set. Require an artefact (a `pwd` or `ls`
  listing) and treat empty output as failure, print the verdict per combination into one matrix run
  rather than one run per guess, and re-verify with a second, independent probe before acting on a
  green result.
- **On a repo that commits every few minutes, land dispatch-only ops files with the contents API.**
  PR squash merges fail repeatedly (`GraphQL: Base branch was modified`, intermittent `502`) because
  `main` moves between opening and merging, and re-trying never converges. For workflow files you own
  that touch no production `runs-on` (audits, probes, scaffolding), `gh api -X PUT
  repos/$R/contents/<path>` is the reliable route: GET the current file first for its `sha`, include
  `sha` in the payload when the file exists, and omit it when creating — a `422 "sha" wasn't supplied`
  means the file is already there, so re-read and retry with it. Never do this for a behaviour change
  to production workflows; that still goes through review.
- **Deleting runs is irreversible on GitHub.** Logs and artifacts go with them. The local archive
  is the only copy, so treat the backup directory as the system of record for anything purged.
- **HTTP 451 is an egress-IP block, not a bad symbol.** `451 Client Error: ... ?symbol=BTCUSDT` cannot
  mean "symbol not found" — BTCUSDT is listed everywhere. Read the status class before naming a
  symbol defect: 451/unavailable-for-legal-reasons = the runner's IP is geo-blocked and retrying or
  changing the ticker fixes nothing; 404 `Quote not found for symbol: X` = genuinely delisted/renamed;
  `-1121 Invalid symbol` (Binance) = that venue does not list it. Miscounting these inflates a
  "symbols not found" tally with a network-policy problem, and the two need opposite fixes.
- **A scan step that exits 1 after printing its findings is a working gate, not a broken workflow.**
  A `--fail-on-alert` / `--fail-on-new` step is designed to go red when it finds something; the run's
  value is the finding table it printed, not its conclusion. Confirm the flag in the step's own
  command line before debugging the job, then route the decision (triage the alerts, or demote to a
  warning plus an issue) — a permanently red gate that everyone learns to ignore is the failure mode.
- **A repo variable can reroute hundreds of workflows to a different architecture.** `runs-on: ${{ vars.ACTIONS_RUNNER_LABEL || 'ubuntu-latest' }}` plus a variable flipped to `self-hosted` moves
  every workflow that uses the pattern onto one (often ARM64) box. Two consequences to check before
  trusting any result: the reroute frequently lands only partially, so identical workflows run on two
  different environments and "works on one runner, fails on the other" appears; and if that runner is
  offline the jobs sit `queued` forever instead of falling back — silent starvation, not a red build.
  Verify what actually executed with `gh api repos/$R/actions/runs/$ID/jobs --jq '.jobs[] | [.labels,
  .runner_name]'`, and `gh api repos/$R/actions/runners` for liveness, before blaming code.
  - **A bulk YAML edit must copy the original line from history, never re-render it.** Rewriting
  hundreds of `runs-on:` lines with one regex that assumes a 4-space indent produced
  `mapping values are not allowed here` in 95 of 119 files, because those files did not share an
  indent style. Restore by taking the exact prior line (`git show <rev>:<file>`) and keeping each
  file's own leading whitespace (`^([ \t]*)runs-on:`), then gate the commit on a parse of every
  touched file — `python -c "import yaml,sys;[yaml.safe_load(open(f,encoding='utf-8')) for f in sys.argv[1:]]"`
  with the file list — and abort on any invalid instead of committing and letting CI find it.
  - **A CRLF workflow containing `\`-continued lines (lftp/heredoc scripts) must be edited by line
  index from a script FILE, never by multiline string replacement.** Three separate corruptions in
  one edit: the patch tool drops the trailing ` \` and the heredoc silently becomes many broken
  commands; a replacement string built in a bash heredoc lets the shell eat the backslashes so
  literal `\r\n` text lands mid-file; and the regex `\.git/` does not match `.git_QUARANTINE_x`,
  so a "restore the original line" fix can silently drop the line it was supposed to keep. Write the
  editor with `write_file`, address lines as `split('\r\n')` by index, build backslashes as
  `chr(92)` so no quoting layer can touch them, assert the anchor line was found, and after writing
  re-print the whole block to prove every line still ends in ` \`.
  - **A dispatch loop must strip `\r` from workflow names, and a rejected dispatch must stop the
  batch.** Reading names from a CRLF file sends `name\r` to `gh workflow run`, which fails with
  `could not find any workflows named <name>` while the loop keeps printing progress — so the run
  report claims tranches that were never queued. Strip with `tr -d '\r'`, check each exit status,
  and count dispatched-versus-attempted before reporting.

  - **A YAML SYNTAX error also produces zero jobs — and unlike the duplicate-key case, `yaml.safe_load`
  catches it, so run that FIRST.** Signature is identical from the API: `conclusion: failure`, `0 jobs
  started`, no job log to quote, run name = the raw file path. The two families need opposite gates:
  duplicate key → `safe_load` passes, count keys with `grep -c '^concurrency:'`; syntax error →
  `safe_load` raises with the exact line/col, which is the whole diagnosis. Never spend a run working
  out which one it is. The recurring syntax case is an escape sequence that a shell or editor expanded
  into a real newline inside a `run: |` block scalar: a line ends `... | tr '` and the continuation
  starts at column 0, so the scalar terminates mid-command and the parser then reports `could not find
  expected ':'` several lines further down. Detect it by looking for lines that end in an unterminated
  single quote or a lone backslash, repair by rejoining with a literal `\n` (build it as
  `chr(92)+'n'` from a script FILE, never through a heredoc), and prove the repair two ways —
  `yaml.safe_load` over the file AND `bash -n` over each extracted `run:` block. `scripts/validate_workflows.py
  [repo]` does exactly that across every workflow in under a second and exits non-zero on any problem —
  run it before every push that touches `.github/workflows/`, and wire it as a pre-commit hook that
  fires only when a staged path is under `.github/workflows/` (a hook on every commit gets disabled
  within a day). Pin the shell its `bash -n` half uses to Git's own bash —
  `C:\Program Files\Git\usr\bin\bash.exe` — because a bare `bash` from a native Windows Python
  `subprocess` resolves to WSL's bash when WSL is installed, and the validator then spends minutes on
  path translation and reads as a hang (the same full scan is ~14 s pinned, ~600 s unpinned).
  - **A duplicated TOP-LEVEL YAML key makes GitHub reject a workflow that every parser accepts.** This
  applies to any top-level key, not only `on:` — inserting a second `concurrency:`, `permissions:` or
  `env:` block is the same defect: `gh workflow run` returns **HTTP 422 `failed to parse workflow:
  'concurrency' is already defined`**, and any run already triggered by the push appears with **zero jobs**,
  `conclusion: failure`, and a run `name` that is the raw file path instead of the workflow's `name:`.
  `yaml.safe_load` passes — duplicate keys are legal YAML, last one wins — so a local parse gate proves
  nothing and validates the broken file happily. So: before adding a top-level block, count the key
  (`grep -c '^concurrency:' <file>` must be **1**; same for `^permissions:` and `workflow_dispatch` inside
  `on:`), and re-count after the write. When a run appears with no jobs, suspect the file, not the job logs.
- **A `paths:` filter that omits a directory the tests import makes that directory invisible to CI.**
  A suite importing `tools/*` whose workflow lists only `alpha_engine/**` and `tests/**` never runs
  when a `tools/` module changes, so modules can be gutted with CI green and only surface later as
  collection errors. Read the filter against every top-level package the tests touch, add the missing
  globs (`'tools/*.py'`, `'tools/**/*.py'`), and prove it by pushing a change in that directory — a
  run appearing on that SHA is the proof, the YAML diff is not.
- **A restored test that fails is usually version skew, not a broken test.** Repairing a mass
  deletion from an older commit restores tests from that commit while the code they exercise kept
  whatever landed since, so the suite fails at collection (`ImportError` on a constant) or on API
  shape (`unexpected keyword argument`). Decide by date, never by guess — `git log -1 --format=%ci --`
  <test>` against the damaging commit. A test dated before the damage is the contract and the CODE
  gets fixed; a test newer than the implementation is drift. Never quarantine the class in bulk —
  that is how a real regression ships.
- **A red meta-gate run (e.g. the repo's own workflow-quality framework) is scanner output, not
  a defect list — verify each flagged step before editing the target workflow.** Such gates flag
  e.g. Q7 "silent-failure" when a gate-named step contains `|| true` — but a step that
  initializes `failed=0`, sets `failed=1` on error branches, and ends with `exit $failed` fails
  closed and is NOT silent. If every flagged step propagates failure, the finding is a detector
  false positive and the fix belongs in the gate's scanner (make it recognize accumulator-exit
  propagation), not in the workflows it flagged. Validate a scanner change apples-to-apples: run
  the original and the patched scanner over the SAME checkout, diff the flagged-step sets, and
  require the removed set to equal exactly the false positives while every still-flagged step
  genuinely lacks failure propagation.
- **Grep of a local checkout cannot find workflows that exist only on `main`.** On a feature
  branch, files merged upstream are absent from the working tree, so `grep -l` across
  `.github/workflows/` returns nothing for a live workflow — the same invisible-file trap as a
  deleted workflow, in the opposite direction. Query `git show origin/main:<path>` or
  `git grep <pattern> origin/main -- .github/workflows/` when a workflow named in a run or a
  finding does not appear locally; do not conclude it does not exist.

## Zero-API first: validate before you ever call the API

Auditing and repairing burned the hourly budget because every check went through REST. Do the cheap checks
locally first; they catch most workflow defects for free.

```bash
# actionlint: schema, invalid ${{ }}, needs/matrix errors, event names, AND shell bugs in run:
# On a shared Windows box `choco install` can fail on a locked lib dir - grab the release zip instead.
VER=$(curl -sI https://github.com/rhysd/actionlint/releases/latest | grep -i '^location:' | sed 's#.*/tag/v##' | tr -d '\r\n')
curl -sL -o al.zip "https://github.com/rhysd/actionlint/releases/download/v${VER}/actionlint_${VER}_windows_amd64.zip"
python -c "import zipfile; zipfile.ZipFile('al.zip').extractall('al')"

./al/actionlint.exe -shellcheck="$(command -v shellcheck)" .github/workflows/<file>.yml   # empty output = clean
shellcheck -S error .github/scripts/<helper>.sh
docker --version && act -l          # act runs jobs locally when docker is present
```

`act` caveats that bite: `runs-on: macos-latest` / `windows-latest` silently run Linux, OIDC (`id-token:
write`) does not work, `services:` is partial, and preinstalled tooling differs. Keep the real work in a
script (`make ci`) so one code path is testable locally and in CI.

Run `scripts/scan_workflow_antipatterns.py .github/workflows [secret_names.txt]` before opening the UI:
it reports, for every workflow at once, the classes that cause red builds without needing a log —
unsafe pushes, `--rebase --autostash` hang loops, 5+-attempt merge loops, unguarded `git commit`, and
`secrets.X` names not in the real list. Fix hang/loop classes first (they consume the job cap), and
sample-verify the unguarded-commit class before bulk-editing it.

### A green writer proves nothing until you read the consumer

"Producer has no rows" is often reported as "the producer never landed" when the producer runs fine
and writes to a table nobody reads. Trace the reader before touching the writer:

1. Read the literal condition the failing guard counts on (e.g. rows whose `hypothesis_id` equals
   the pod's), then find where those rows are SELECTed from - it is frequently a different table
   than the one the emitter INSERTs into.
2. Grep the failing job's log for the producer's own identifying token (strategy name, pod id). Zero
   occurrences means the rows were never even candidates, not that they were rejected.
3. Check the guard's ADMISSION predicate, not just its table. A gate can be unsatisfiable by the
   producer's own registered design, and then no amount of wiring turns it green. One cohort admitted
   only `intrabar_status IN ('TP_HIT','SL_HIT')` while the strategy it was measuring specified "no
   fixed take-profit" - so the only admissible rows would have been stop-outs, and satisfying the gate
   would have built a forward clock composed entirely of losing trades. A predicate that admits one
   outcome class biases the sample; that is a spec conflict, and writing the subset to make it green
   is worse than leaving it red. State the conflict and let the owner change the spec.
4. Only then decide wire-vs-retire. Retiring a pod whose implementation exists and is dry-run
   verified destroys the only path to a verdict; scheduling it costs one workflow file.

When the predicate IS satisfiable, read the live column contract before writing to a production
table - a schema copied from an old design doc is routinely wrong (real columns were
`strategy`/`opened_at`/`outcome`/`intrabar_*` where the doc said
`strategy_name`/`entry_time`/`result`). See `references/reading-state-without-quota.md` for the
dispatch-probe recipe, and prefer an existing UNIQUE index (e.g. on
`symbol, direction, source_system, opened_at`) for idempotency instead of inventing one.

Related traps, both seen live:

- A scheduled writer can be green forever while writing nothing, because it exits 0 on empty input.
  Assert explicitly (`test "$n" -gt 0 || exit 1`) and let the job rebuild its own input - a cache
  directory that 404s on main makes a dry run quietly produce zero rows.
- Wrapping a dict literal in a new helper call easily leaves the paren count off by one, and moving
  a helper "after the last import line" can land it inside a multi-line `from x import (`. Compile
  the committed content, not a local checkout that never fetched.

## Reading state without spending the budget

Depth — quota table, secondary limits, the blob and suite routes that cost nothing, the
failure-sweep recipe for the logged-in browser, DOM traps and the reusable sweep script — lives in
`references/reading-state-without-quota.md`.

- **GraphQL can batch some things, but it cannot list workflows and, on the public schema, exposes no
  per-workflow run field at all.** `Repository.workflows` does not exist (`undefinedField`), and the
  `workflow` Query node plus `Repository.workflowRuns` are also absent in many schemas — verify the
  field exists before planning any GraphQL sweep. Workflow enumeration is REST-only
  (`/actions/workflows`, ~4 calls for 390); per-workflow latest-run is `runs?per_page=1`. Do not
  build a census around GraphQL discovery — it fails at the first query.
- **Fetch a log once, grep forever:** `gh run view <id> --log-failed > f.txt` costs 3 calls but every later
  search is free — re-downloading the same archive in a loop is the waste. Cache to one directory
  (`logs_cache/<run_id>.log`) so re-analysis after a new hypothesis costs nothing. For a single run you are
  actively debugging, 3 calls is nothing; the run-zip endpoint only wins when the operation is multiplied
  across many runs.
- **The blob URL cannot be derived, only issued.** `sig=` is an HMAC over the resource and expiry using a
  key you do not hold, and the two GUIDs in the path are opaque — there is no run/job number arithmetic
  that produces them. Ask an endpoint to redirect to one.
- **The web `/logs` paths were retired; only the suite route survives.** See
  `references/reading-state-without-quota.md` for the working zero-quota procedure.
- **Do not trust published DOM selectors for run rows.** `.workflow-run-item` and
  `[data-testid="workflow-run"]` match **zero** elements on the rendered run page, so browsing automation
  copied from elsewhere silently returns empty lists. Read run IDs with a regex over the fetched HTML
  (`/actions/runs/(\d+)`) instead of querying the live DOM.
- **One call per RUN, not per job: use the run-zip endpoint.** Measured with `rate_limit` deltas:
  `GET /repos/{o}/{r}/actions/runs/{id}/logs` costs **1** call and returns every job's log;
  `gh run view <id> --log` costs **3**. For bulk sweeps the run-zip is 3x cheaper. Run IDs themselves are
  free — `/{o}/{r}/actions?page=N` lists workflow files and `/{o}/{r}/actions/workflows/{file}` returns run
  ids newest-first — but anonymous pagination stops at 50 workflows, so full coverage needs
  `/actions/workflows` (4 calls for ~390).
- **Correct quota table** (the numbers people get wrong): `GITHUB_TOKEN` inside Actions is **1,000 req/hr per
  repository**, not 5,000. PAT/OAuth = 5,000/hr per user. GitHub App installation = 5,000/hr per installation.
  Unauthenticated = 60/hr. `GET /rate_limit` is free.
- **Inside a workflow step, make repo-scoped API calls with `${{ github.token }}`, not the shared account
  PAT.** The PAT's 5,000/hr bucket is shared by every workflow that authenticates with it, so one fleet of
  scheduled runs drains it and all other workflows' API calls 403 at the hour boundary — a repo-scoped poll
  (artifact listing) then fails even though the work succeeded. Per-repo `github.token` has its own 1,000/hr
  bucket and cannot be starved by unrelated jobs. And never feed raw `gh api` stdout into
  `[ "$n" -ge 1 ]`: on 403/5xx the JSON error body lands on stdout and the shell prints `[: { : integer
  expected` while looping every attempt — validate the value is a bare integer (case-match) before comparing.
- **Parallel reviewers can exhaust the 5,000/hr user quota in minutes.** Several subagents each
dispatching `gh api`/`gh run view` against the same account share one core bucket; a repo with hundreds
of workflows can burn it before any one reviewer finishes. Check `gh api rate_limit` before fan-out,
cap each child's call budget, and stop children when `remaining` reaches zero instead of letting them
retry into 403s. Read `reset` as an epoch and schedule the retry after it; do not treat the failed
review as a finding.
- **Use the Actions badge as a zero-quota liveness check.** When the core API is exhausted, the public
badge endpoint still reports a workflow's current branch status:
`https://github.com/<owner>/<repo>/actions/workflows/<file>/badge.svg?branch=main`. It returns
`artifact-lint - passing` (or `failing`/`no status`) without a REST call. It proves current status, not
the run log; use it to verify a newly added gate while quota recovers.
- **Secondary limits** are what usually bite: about 100 concurrent requests, 900 REST points/min per endpoint,
  2,000 GraphQL points/min, and 90s CPU per 60s wall clock.
- **Honour the headers**, not the endpoint: on 403/429 use `retry-after`; if `x-ratelimit-remaining: 0` sleep
  until `x-ratelimit-reset`; otherwise back off at least 60s then exponentially. `x-ratelimit-*` is
  authoritative and can disagree with `GET /rate_limit`.
- **Cut demand at the source:** `concurrency` with `cancel-in-progress`, `paths:`/`branches-ignore:` scoping,
  and `workflow_dispatch` for debugging instead of dummy commits. Every avoided run is calls you never spend.

## Reporting: answer "how long will this take" with measured numbers

When the user asks how long the queue or the cleanup will take, a prose estimate is not an answer
they can act on. Build a table from measurements and price each remaining item:

1. **Queue** — completion mix over the last 100 runs on the branch, plus in-flight count and fleet
   capacity (`gh api repos/$R/actions/runs?per_page=100&branch=main --jq '[.workflow_runs[].status]'`,
   `gh api repos/$R/actions/runners --jq '[.runners[]|select(.status=="online")]'`). Idle slots
   against in-flight runs is the drain time; say so in minutes.
2. **Each remaining defect** — one row: what it is, whose decision it is, my work in minutes, and
   when THEY see green ("next cron", "≤90 min job cap", "instant once you decide").
3. **Two horizons** — everything except the one hard item, then everything including it. A single
   number hides which item dominates.
4. **The trust horizon separately** — daily and weekly workflows only prove themselves on their next
   scheduled run, so "all known defects closed in ~2h" and "trustworthy clean cycle in ~24h" are
   different claims and both belong in the answer.

State the standing churn too: on a repo with hundreds of hourly workflows, "done" means zero known
defects, never zero failures. And name the one item that no workflow edit can fix (a broken upstream
route, a missing credential) instead of folding it into the total.

## How to talk while the board is red

Firefighting has a different register from an audit report. The user asking for a fix wants the
artifact, in this order: **the command or the result first, one line of why, then the caveat.**
Do not open with what you are about to do, do not re-explain a diagnosis already delivered, and do
not narrate tool calls. When a step needs a human (a UAC prompt, a missing credential), hand over
one paste-ready block that carries its own guard, not a paragraph about the blocker.

When the blocker is a decision rather than a fact — an alerting threshold, a policy baseline, what to
re-enable — state the default you would take and keep working, and raise it **once**. Re-asking each
turn reads as stalling, and the owner has usually already answered by not objecting.

Never soften a finding to sound finished. A claim of "fixed" is the latest run per workflow returning
success, plus the measurement you took yourself; a partner's report, a merged PR, or a green badge on
a different commit are all leads, not proof.

## Verification checklist before reporting success

- [ ] Pre- and post-purge failure counts, with the window each number covers — each count from a
      FULL scan of every page, not just the first
- [ ] Every deleted run has a backup file of non-empty size
- [ ] A spot-checked deleted run returns `404` from the API
- [ ] One backup archive passes an integrity test and contains real log entries
- [ ] The keep-list is exactly the runs with no later success
- [ ] Every remaining failure is either fixed, blocked on a named input, or documented as
      intentional (a gate that exits 1 by design, a workflow deliberately disabled)
- [ ] Every count was measured on the branch and ref you name — a total read from the current
      checkout while claiming `main` differs from `main`'s own number
- [ ] Any batch edit meant to stay on a branch is confirmed absent from the default branch
      (`git log origin/main -S'<marker>'` returns nothing)
- [ ] Every edited YAML parses (`yaml.safe_load`), and the diff introduces no runner label you did
      not intend (`grep -c 'runs-on: \[self-hosted'`)
