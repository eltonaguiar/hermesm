# Reading a run: dates, logs that lie, and green-over-failure

## Date a run by when it started

- Use `run_started_at`, else `created_at`, and only then `updated_at`.
- Why: `updated_at` moves when GitHub touches a run's metadata. A run that executed months ago can carry an `updated_at`
  from this week, so a retired workflow reads as "ran last week" and sits in a provisional/green state it cannot earn.
- Sanity check before trusting a stored date: run ids grow monotonically, so an id far below the current band with a recent
  date is a contradiction, not a data point.
- **Never compute duration as `run_started_at` → `updated_at`.** The run record's `updated_at` lags well past the job's
  completion, so this overstates a long workflow by up to ~2.5x (measured: 260.8 min that way, 105.2 min for the job). Cost
  and timeout headroom must come from `jobs[].started_at`/`completed_at`, or per step from `jobs[].steps[]`. A timeout that
  looks nearly exhausted against a padded duration is usually comfortable against the real one.
- Pin it with a source-order test (the key order in the collector fails in the right direction), not just a corrected value —
  the value is recollected, the order is what prevents recurrence.

## Queued is not started

`run_started_at == created_at` says nothing about when execution began. A run that waits in a concurrency queue carries
both stamps at **enqueue** time, and the delay appears only in the job record:

| field | a queued run |
|---|---|
| `created_at`, `run_started_at` | identical, at enqueue |
| `jobs[].started_at` | after the queue clears — the real start |
| `jobs[].steps[0].started_at` | the same moment, or seconds later |

- Measured: a scheduled run queued **39.6 min** behind a dispatch run, and read from `run_started_at` it looked like it had
  been inside one step for 51 minutes against a 29-33 min baseline. Two wrong explanations were already written down (the
  concurrency group is broken; the step's cost doubled) before the job record settled it — the step had run 10 minutes.
- Rule: every "how long has this been running" or "did it start immediately" question reads `jobs[].started_at`. Keep the
  `run_started_at == created_at` equality as evidence only where it is paired with `jobs: []` (a run that never executed);
  with a job present it is unremarkable.
- It is offered as corroboration in failure-rate work too, and corroborates nothing there either — the load-bearing fact in
  that class is the **empty `jobs` array**, not the timestamp equality.

## The run's `head_sha` dates the code, not the run

A run takes its `head_sha` when it is **queued**, so a long queue delay hides every merge that landed in between. Before
calling a run a validation of a fix, compare the commit time of its `head_sha` with the fix's **merge** time — never with the
run's `started_at`.

- Measured: a scheduled run queued at 14:31 and began executing at 15:11, so two PRs merged at 14:42 and 15:23 were absent
  from the code it ran. Read at its `head_sha`, the file carried neither change — and a cycle had already been spent
  describing it as "the first run that can validate them".
- Cheap check, one call each: `GET /commits/{head_sha}` for the commit time, `GET /pulls/{n}` for `merged_at`.
- **State the prediction the sha implies, then read the log for it.** If the fix is absent, the old error must still appear;
  when it does, the sha analysis is confirmed rather than assumed. A prediction that lands is worth more than a second
  enumeration of the same facts, and one that fails localises the mistake in a single step.

## A two-sample baseline is not a baseline

A cost claim needs its spread, not its centre. Two runs that took 12.2 and 16.9 minutes do not establish "this step costs
12-17 minutes" — on the same code, no batching, the step later ran in **1.0** minute, and the PR justified by those two
samples was chasing an intermittent cost the change may not touch at all.

- Collect at least four observations, record which runs were heavy (`Dupes skipped`, `Rate limited`, rows processed) and
  report the range with the volume beside it. A volume-driven step is cheap on quiet runs and expensive on busy ones, so a
  mean quoted without the volume is meaningless.
- When a fix has already been justified by a baseline you have since discredited, say so in the same record and mark the
  fix's value **unproven in both directions**: it has never executed, and the cost it targets is intermittent.

## A running job has no log to read

`GET /actions/jobs/{id}/logs` returns an error body (`BlobNotFound`) instead of the zip until the job finishes, and the
run-level `/logs` archive is unavailable for the same reason. Poll `/jobs` for step numbers and statuses while it runs; read
log text only after `status: completed`.

- Plan the cycle around the workflow's own duration rather than waiting on a log that cannot arrive, and never quote a
  step's output from a partial fetch. A step that has *concluded* while later steps still run is readable once the job's log
  is published; a step still `in_progress` is not.
- **Dispatching a validation run into a serialised workflow is not free.** With `cancel-in-progress: false` + `queue: max`,
  the dispatch holds the group for its full runtime, so the next cron queues behind it and loses that much of its slot.
  Dispatch just **after** a scheduled run completes, not just before one — and when a cron later than expected looks late,
  compare the job's `started_at` with the previous run's `completed_at` before suspecting the cron, the concurrency config,
  or the step's cost.

## Adjudicating a batch: three traps that produce a confident wrong verdict

Each of these was measured against a delegated batch where the verdicts were wrong on six of eight workflows. They are
mechanisms, not carelessness — a reviewer following the obvious procedure lands in all three.

**1. An inherited run id grades the wrong workflow.** When several workflows are reviewed together, an id from a neighbouring
row silently becomes the cited run, and its deciding line belongs to the other job. Resolve every id from
`GET /actions/workflows/{id}/runs?branch=main&event=schedule` **for that workflow**, and print the run's own `path` beside the
verdict so a mismatch is visible. A run id whose date contradicts the workflow's declared cron is the tell.

**2. A retry message is not a terminal state.** `Push failed on attempt 1, backing off 4s...` followed seconds later by
`Pushed successfully on attempt 2` is a success with a noisy first attempt. Grade on the **last** matching line of the step,
not the first error-shaped one; a partial-publish verdict needs the ladder to be exhausted (see the next failure line, or a
non-zero exit), not merely begun.

**3. "skipped N unchanged" is the deploy working.** A manifest-driven upload that reports `skipped 26 unchanged file(s)` on
every host and zero `Uploaded` lines did its job: nothing changed, so nothing was sent. Grade it green and name the manifest as
the mechanism. Only call it a silent failure when a file **known to have changed** in that run's `head_sha` is among the skipped
set — check that before writing the verdict, because the honest version of this defect is rare and the false one is common.

## Delegated review: enumeration is delegated, adjudication is not

A subagent asked to grade runs returns fluent verdicts with plausible log lines. Measured across two batches on the same route:
**2 of 8** and **2 of 3** usable, with the misses systematic (inherited ids, echoed source, retries-as-failures,
commit-lines-read-as-no-evidence, and counts off by more than 2x in both directions).

- Delegate: listing workflows, classifying files into buckets, extracting candidate lines, counting occurrences — work whose
  answer is checkable in one command.
- Do not delegate: any verdict, any timing number, any "dominant step" claim. Re-derive every figure yourself from
  `jobs[].steps[]` before it reaches a record, an issue, or a sheet.
- When a delegated report does land, treat each number as a hypothesis: re-pull the cited run, quote the runtime line, and
  compare. Two spot checks cost less than one retraction, and in practice the first two spot checks usually find a mismatch.

## Only timestamped lines are runtime output

- Actions echoes the whole `run:` block under `##[group]Run ...` **before executing it**. A `::warning::` / `::error::` /
  `WARNING:` string inside the script is not an emitted annotation.
- Reversing trap: a deploy log showed `::warning::FTP credentials not set - skipping <host> deploy` as source text while the
  same run printed `Deployed 67 files to <host>`. Read as runtime, the echo inverts the verdict.
- Rule: cite only lines carrying the job/step timestamp prefix. If a judgement rests on an echoed line, say so explicitly.
- **Counting is where the timestamp test fails.** Echoed source carries the prefix too, so it protects a citation and not a
  tally. A step built from a long embedded program (a heredoc of several hundred lines) echoes every one of its own `print`
  statements, including ones that name the files it will upload — grepping the artefact name to count uploads then counts
  source and inflates an order of magnitude. Count only a shape runtime alone can produce (the emitted line with real values
  substituted into the f-string, e.g. `[<host>] 21358878B -> <path>`), and cross-check the tally against a structural
  total the step prints itself. Say which shape you counted.
- Corollary: that same echo is one of the ways a literal secret in a `run:` block reaches a public log.

## Annotation titles are not in the log text

`::notice title=onchain summary::written=0 skipped=1` is rendered as **`##[notice]written=0 skipped=1`** — Actions strips the
`title=` portion from the log line; it exists only in the UI. Grepping for the title words returns nothing while the annotation
fired, which reads as "the summary never printed". Search the message text, or `##[notice]` / `##[warning]` / `##[error]`, and
do not conclude a step is silent from a miss on its title.

## Step-level, not job-level

- `GET /actions/runs/{id}/jobs` → `jobs[].steps[].conclusion`. A green job whose step concluded `failure` is masked; a green
  step whose body printed `Status: FAILED` is the same defect with the mask inside the script instead of around it.
- Read the last run **on the branch you are describing**. A push run on a feature branch (sometimes with zero jobs) says
  nothing about `main`; query with `?branch=main` before judging the workflow.

## A diagnostic step needs `if: always()`

GitHub implicitly ANDs every step with `success()`, so a step whose `if:` names no status function is **skipped** once any
earlier step fails — exactly when its output is worth having. A run where the status/probe step reports `skipped` while the
step before it failed is a missing `if: always()`, not a flaky step. Same mechanism makes a retry ladder unreachable:
`if: steps.x.outcome == 'failure'` needs `failure() &&` in front of it to survive a failed predecessor.

## Localise a 5xx before blaming the repo

Probe the endpoint **unauthenticated** before editing anything:

| probe result | reading |
|---|---|
| 401/403 with no credential | the auth layer works — the failure happens *after* the key/DB call |
| 5xx with no credential | the endpoint crashes regardless of input → server-side fault |
| 200 on a sibling host, 5xx on the other | the code is fine; that host's config or DB is not |

That table decides whether a repo fix can help at all: a 5xx without credentials cannot be repaired from the repository, and
saying so with the status codes is the honest verdict. The one repo-side exception worth guarding is a **generated config**:
when an in-run generator falls back to `PLACEHOLDER_USER` / `admin` / empty password, grep the generated file before upload
and `exit 1` on the placeholder, because such a config can only fatal at runtime. Verify the guard against three shapes —
placeholder (blocks), admin + empty password (blocks), real credentials (allows).

## A commit proves a write, not a correct verdict

For any workflow whose product **is a verdict** (a gate, a circuit breaker, an audit, a threshold check), a `[main <sha>]`
commit line only proves the job wrote something. Read the verdict line itself.

- The failure mode to hunt: a comparison whose two sides use different field names/scales — `data.get('win_rate', 0) < 0.45`
  against rows that expose `win_rate_pct` on a 0-100 scale. The loop then reads the envelope's own key, every row reports
  `WR 0.0%`, the breaker "triggers", and the job still concludes success.
- Also confirm the code **iterates the right container**: a JSON envelope `{test_date, results: {<strategy>: {...}}}`
  iterated at the top level yields one pseudo-row, not the strategies.
- A verdict published to a page/table without an assert is decoration. The fix is `sys.exit(1)` when the reference arm of
  the self-test fails; a threshold check that only prints cannot fail the run.

## Artifact-only products have no commit

A commit-presence heuristic reports `no product` for every workflow that uploads instead of committing. Check for
`Artifact <name> has been successfully uploaded` / `successfully finalized` before concluding a run did nothing, and treat
"uploaded 6 KB artifact" as the product when the job's own purpose is measurement.

## Comments inside the run block describe old bugs

A `#` line inside `##[group]Run ...` that quotes an old traceback (`# "[external] fetch failed: No module named 'x'" and
then # exited 1 with "trained 0 models"`) is documentation of a fixed defect, not this run's failure. Grep-level searches
for `No module named` hit it every time — read the surrounding lines before grading a run red.

## A verdict is only reproducible if its cited run's log is archived

"A verdict cites a run id and a log line" is satisfiable by a quote that exists nowhere but the review document. Check the
other half: for every defect verdict, does the archive hold the log of the run the note names? Measured on one corpus —
**427 of 460 rows held some stored log, and 0 of 6 defect rows held a log for any run id their note cited**, across 27 retained
logs between them. Every one of those verdicts therefore needs fresh API quota to re-check, which is the exact cost the archive
exists to avoid, and it is why several of them could not be progressed while the token was dry.

- The mechanism is ordinary: a review quotes the live log at review time, and the collector's retained log is from a different
  (usually older) run. Nothing ever asserts the two match.
- Write the check as a gate: extract `\b(4\d{10})\b` from each defect row's note, require
  `runs/<slug>/logs/<runid>_*.log.gz`, and name every row that fails. Keep it **report-only by default** with a `--fail`
  switch so an existing backlog cannot block publishing.
- Give it a self-test with a negative case — an unbacked defect must be reported, a backed one must not, and a green row must
  be ignored — or the gate is indistinguishable from a no-op.
- A defect row that cites **no** run id at all is worse than an unbacked one: nothing can ever reproduce it. Warn on those
  separately rather than folding them into the same count.

## Before calling a log "not archived", check the cited run ever started

An unbacked verdict has two causes and they need different fixes:

| the cited run | reading | fix |
|---|---|---|
| has jobs, log expired / never collected | archive gap | collect the log, or re-grade from a run you can hold |
| `jobs: []`, `run_started_at == created_at`, `--log` → `log not found` | **the run never executed** | the citation is invalid, not merely unbacked |

- A run that never started cannot evidence a workflow failure. Re-ground the verdict on an earlier run that did execute, or on
  independent proof of the cause, and say which of the two you are standing on.
- Prefer independent proof when the cause is structural: a gate whose required input does not exist in the repository fails on
  every run forever, and the file's absence is provable with one contents/tree read that never expires. That proof outranks any
  run id.
- Expect the **newest** citation of several rows to be a zero-job run after any push: a push re-triggers every workflow whose
  paths match, and the burst leaves each of them with a fresh no-job `failure` on top. Re-grade the newest citation first, before
  spending calls re-checking older ones.
- A verdict whose only executed citation is a `workflow_dispatch` run tells you what the operator saw when they triggered it,
  not what the schedule does — say so when the workflow is otherwise scheduled.

## A red gate: findings, missing input, or an inherited failure

Three different things wear the same red, and none of them is "the workflow is broken". Two are here; the third — a check
that fails on a file the PR never touched — is in `measuring-runs-and-outputs.md` under "A red check on a PR may belong to
the base, not the PR" (diff the file at `base.sha` and `head.sha`, then update the branch).

| cause | tell | verdict |
|---|---|---|
| the gate found what it looks for | the scan prints its counts, and fail-on-findings was true for that event | `BY_DESIGN` — and the findings are the product |
| its input no longer exists | the read raises, and the path 404s at that ref or is absent from the tree | fix the tolerance, not the verdict |

- For a findings-gate, read the list out of the log and count it (duplicate blobs, oversized artefacts, stale rows): that list is
  often worth more than the verdict. One dispatch's findings accounted for ~4.5 GB of duplicated blobs across branches, two
  SQLite databases making up most of it — a repository problem no workflow edit fixes, best reported as "stop committing `.db`
  files and GC the branches that carry them".
- For a missing-input gate the asymmetry is the bug: if the base-side read tolerates absence (`except: return None`) while the
  head-side read treats it as fatal, a generated/gitignored file reds every run forever. Catch `FileNotFoundError` specifically
  and pass, keep a corrupt file failing, and confirm the embedded program still compiles after the edit.
- A gate red is a work item only when it is the second kind. Check which kind before opening a PR: a findings-gate has nothing
  to fix (report the list), and an inherited failure needs a branch update, not a patch.

## A truncating print can manufacture a defect

Printing a line for readability (`l[:120]`, `%%-120s`, a table cell) can cut the *evidence* and leave a shape that reads as a
hard error. Measured: a `${{ github.event_name == 'pull_request' && fromJSON('["3.12"]') || … }}` matrix expression printed
through a 120-char slice lost its closing braces and became an apparent "unterminated expression" — a CI-breaking syntax error
that did not exist. Publishing that costs a retraction and a wasted cycle.

- Before calling a syntax error, quote the **raw** line (`repr()` it) and count delimiters: one `${{` against one `}}`, or the
  file's own parser accepting it, settles it in one call.
- The same trap applies to a truncated JSON body, a truncated log tail, and a wrapped table cell: a missing closing token is
  usually the cut, not the source.
- Two corroborating signals are cheaper than a retraction: the workflow's own `state` in the API (`active` means GitHub parsed
  it), and whether runs started after the commit that supposedly broke it.

## Two reviews disagree: compare run ids, not file mtimes

When a review file says SILENT_FAILURE and another says GREEN, the tiebreaker is which **run id** each cites. An older
review cannot outrank a newer run; file mtimes and commit order say nothing about which run was read. A `REVIEW-EVIDENCE`
file that cites run `48xxx` while your own review cites `48yyy` with `yyy > xxx` is stale evidence, and quoting it
propagates a regression that has already been fixed.

## A local clone's file history is not evidence unless it is a full clone

Before quoting any "last changed" date, commit size or files-touched count from local git, check
`git rev-parse --is-shallow-repository` and `.git/shallow`. A shallow clone is anchored by **boundary commits**, and each of
these queries silently returns the boundary instead of the answer:

| query | what a boundary commit does |
|---|---|
| `git log -1 --format=%P <sha>` | empty — so `ls-tree <sha>^` has no tree and reports 0 files |
| `git show --name-only <boundary>` | lists the **whole tree** as added (repo size reads as commit size) |
| `git log -1 --format=%cI -- <path>` | returns the **boundary's** date for every file whose real change is below the horizon |

Consequences to expect and refuse: hundreds of unrelated files sharing one identical timestamp and one identical commit;
"0 fresh" beside a large "stale" count; a diff stat showing the entire repository as insertions.

- **The tell is speed.** Lookups returning in well under a second on a repository advertised as hundreds of thousands of
  commits mean the history is a handful of commits deep. Speed that is too good is a measurement, not a convenience.
- A "did this file change after the run that graded it" gate must **refuse a shallow source and exit non-zero naming the
  reason**. A gate fed by a known-bad input that still prints "N stale" is worse than absent: it manufactures findings.
- When proceeding on a shallow clone anyway (forced), store boundary hits as `null`/unknown, never as a date, and keep
  `unknown` distinct from `fresh` so absence cannot read as health.
- If a claim about repo history already rests on such a query, **withdraw it explicitly.** A plausible causal story built on
  a boundary commit attributes a fleet-wide event to a mechanism never observed, and readers cite it onward. "Unexplained"
  costs one open question; a false cause costs the next investigation.

## A RED verdict dates a run; it does not describe main

Before opening a fix PR from a red run, fetch the file and check whether the guard already landed — a fix committed after
the failing run makes the PR a duplicate. Cheapest proof that a fix holds is the next scheduled run, not a new patch. Quote
both ids (failing run, proving run) in the verdict so the distinction survives into the record.
- **Re-test against the trigger that runs now, not just the newest conclusion.** Compare the `event` of the cited failing run
  against the `event` of recent runs: a red taken from a `push` run says nothing about a workflow whose recent runs are all
  `pull_request`, and one whose later runs are green three times over is stale rather than fixed-and-verified. Fetch 3 runs
  per row cheaply and record the events alongside the conclusions, otherwise a trigger change is misread as a recovery.

## Merged, in-the-running-commit, and deployed are three different states

A merge proves a PR landed. It does not prove the fix is in the commit a run is executing, and neither proves the artefact
being served changed. Check all three when it matters, and say which one you have:

| state | check |
|---|---|
| merged | `gh pr view <n> --json state,mergeCommit` |
| present in the running commit | `GET /repos/{o}/{r}/contents/<path>?ref=<run head_sha>` and read the changed lines |
| deployed | fetch the live artefact over HTTP and look for the same change |

- A long job makes the middle state the only one available for an hour or more: while it runs, the honest sentence is "run
  `<id>` on sha `<sha>` contains the fix; the deployed file still does not; deploy lands inside the job's measured runtime" —
  not "the fix is verified".
- Read the file **at the run's `head_sha`**, not at the branch tip: the tip has moved on, and the run is what will deploy.
- The deployed-side check is a plain unauthenticated GET of the asset plus a substring search for the new lines. It is also how
  a "deployed" claim gets falsified cheaply — a file at the expected byte size whose content predates the fix is the usual
  finding before the deploy step has run.

## Resolve a workflow by list, never by URL substitution

- `GET /actions/workflows?per_page=100&page=N` is paginated (hundreds of entries). Stopping after one or two pages makes
every slug not yet reached look like "no runs" or "does not exist". Read `total_count` first and page until you have it.
- Filenames are case-sensitive on the path but slugs are usually lowercased, so a direct substitution 404s
  (`.../workflows/rapid-validation-claudecode_feb152026.yml/runs` when the file is `..._CLAudecode_Feb152026.yml`).
  Build `{basename.lower(): workflow}` from the list once and resolve against it; keep the real filename for any write.
- Each entry carries `state`. `disabled_manually` or a slug absent from the list altogether means the row cannot run — it
  is not pending work, and marking it green (or unclaimed) misrepresents the estate. Count those separately.

## The green-over-failure triple

Any one alone can be legitimate; all three means the badge is decoration:

1. `continue-on-error: true`;
2. a trailing `|| echo "$RESP"` / `|| true` on the meaningful command;
3. an unconditional success echo (`echo "Files deployed"`) after `|| true` uploads.

Fix rule: the step must exit 1 when its own contract is violated (validation returned `ok:false`, or a non-JSON body
arrived), and must distinguish **absent input** (`::warning::`, skip) from **broken action** (`::error::` + exit 1). Turning
a permanent condition (an asset that has never existed in the repo) into an `::error` on every run is noise, not signal.

- **`curl … || echo '<fallback json>'` only fires on a non-zero exit.** A `200` with an empty body returns rc 0, leaves the
  variable empty, and reaches the parser as `""` — which then reports "unparseable" with **no status code**, deleting the one
  diagnostic that identifies the fault. Capture code and size separately
  (`HTTP=$(curl -s -o /tmp/r.json -w '%{http_code}' …)`, `RESP=$(cat /tmp/r.json)`), print `HTTP $HTTP, ${#RESP} bytes`, and
  make an empty body its own `::error` naming the code.
- Diagnosing a failure that cannot name its cause is the same defect one layer down: a red badge with no status code is only
  marginally better than a green one with no failure. Fix the observability before waiting for a green run.

## A literal secret in `run:` cannot be masked after the fact

`::add-mask::` executes inside the script, i.e. after the block was already echoed. Move the value into `secrets.` context:

```
gh secret set NAME --repo OWNER/REPO --body '<value>'   # set it without printing it
```

then `env: KEY: ${{ secrets.NAME }}` on the step and reference `$KEY` in the shell. GitHub redacts `secrets.*` expansions,
so the echo shows `***`. Also delete the value from any `echo` in a summary step, and treat an already-public literal as
compromised — rotation is an owner action, not something a patch accomplishes.

**`secrets.X || '<literal>'` is not a fallback — it is the default shipped in the file.** The expression evaluates to the
literal whenever the secret is unset, so the published value is what the job authenticates with in exactly the situation a
fallback implies safety, and the literal stays in the tree after the secret exists. Replace it with the bare
`${{ secrets.X }}`.

**Grep the literal across every workflow *and* the config module, not the one file that surfaced it.** The same credential
sits one layer down as a code default — `os.environ.get('KEY', '<literal>')` — which survives any workflow fix and silently
authenticates anyone running the module without the env var. Count occurrences per file before editing so the change is
sized, and make the code default empty with a loud warning rather than a working password.

**A skip guard beats an empty credential.** For a call that passes the key in a URL or query string, an unset secret sends
`key=` and returns a 401 that reads like a permissions bug. Guard it so the log names the missing secret:
`[ -z "$KEY" ] && { echo "::warning::<call> skipped: KEY not set"; exit 0; }`.

**A secret ratchet with the hit in its baseline has not protected anything.** A literal-secret checker that records a live
credential in a baseline file converts the finding into an accepted state: the scan stays green, the credential stays public.
Treat a baselined secret as open work, not as a passing row, and when you remove one say plainly that **removal stops further
exposure but is not remediation — the value is in public history and must be rotated**: calling that fixed is the exact claim
a corpus exists to reject.

## Verify an edited inline program by running it

A workflow edit that changes embedded `python3 -c "..."` needs behavioural proof, not a YAML parse:

1. parse the file, take the step's `run` string, split on `python3 -c "` and keep the body up to the closing quote;
2. write it to a scratch `.py`;
3. feed at least three payloads on stdin — success, the documented failure, and garbage (non-JSON) — and assert exit
   0 / non-zero / non-zero, printing stdout.

Then dispatch the workflow and read step conclusions. When the engine is genuinely broken, green → red is the **success**
criterion for the fix; say so in the record rather than waiting for a green run that cannot come.

## Editing YAML block scalars

- PyYAML **dedents** a `run: |` block, so the parsed value shows every line at column 0. Do not "fix" indentation from that
  view — inspect the raw file lines.
- A block scalar's indent is set by its first line; a line that loses its indent silently ends the scalar. Preserve the
  existing indent width when splicing.
- A trailing `|| echo "$X"` after the program's closing quote is easy to leave behind when replacing a block: grep the tail
  after splicing, then re-parse.

## A producer that invents data

Signals: a config value that can never work (placeholder address, `TODO`, empty list) plus `except: return {'metric': 0}`.

Rule: "measured 0" and "not measured" must never share a value. Return `None`, warn with the reason and the exception type,
skip the row, and print a `written=N skipped=M` summary. A store failure is `::error`, never silent. Placeholder config is
not a code bug — say plainly that the producer correctly writes nothing until someone supplies real configuration.

## A summary that prints a sub-total only when it is non-zero

```
print(f"Complete: {snap} snapshots, {trade} trades" + (f", {n} MySQL rows" if n > 0 else ""))
```

- The local counts always print; the remote count vanishes exactly when it is 0. A total push failure then reads as a healthy
  sync, and the only tell is an **absence**. Treat a conditionally-omitted figure as a reporting defect equal to a wrong one.
- Rule: print every sub-total unconditionally and mark the zero case explicitly (`0 MySQL rows (PUSH FAILED - see above)`).
  Absence must never be the thing that encodes failure.
- Companion mask: a per-row `except Exception: continue` in the insert loop. Every row can fail while the counter stays at its
  default, the function returns "0 of nothing" as if measured, and the step concludes success. Log the first few failure
  reasons plus the count, and let a non-zero failure count reach the exit status.
- Read the whole summary line, not its prefix: `0 snapshots, 785 trades, 4 ML metrics` looked healthy and the 785 were
  **local SQLite** writes from an earlier function, not the remote rows the step is named for. Say which store each number
  came from.

## A fix reveals the error that was hiding behind it

An exception that aborts a function early hides every error after it, so "the fix worked" and "the next defect is now
visible" arrive in the same run. Measured on one sync: with the remote DDL parse error fixed, the next run printed
`MySQL sync failed: no such column: timestamp` — which is **SQLite's** wording, from a SELECT filtering on `timestamp`
against a local table that declares `timestamp_utc` / `timestamp_est`. The DDL error had masked it for as long as it
existed.

- **Read the message's dialect before assigning the store.** `no such column: x` / `sqlite3.OperationalError` is the local
database; `1064 … near '…' at line N` is MySQL (`Unknown column 'x' in 'where clause'` is MySQL's shape for the same
mistake). Two writers, two vocabularies — the phrase tells you which layer to open.
- **Diff the query's identifiers against the CREATE TABLE block in the same file** before editing. The usual shape is a
filter on a column only a *sibling* table declares (`ml_performance.timestamp` sitting beside
`portfolio_snapshots.timestamp_utc`), so the query looks plausible and the schema disagrees.
- **A fix is validated when the next run shows the intended effect AND either no error or a different, named one.** "The
old error is gone" alone proves only that the abort moved. Say which of the two you have.
- **Do not let the step's conclusion stand in for the log.** A step can conclude `success` while printing the failure
above it; the masking wrapper is a separate defect from the error, and fixing the error does not fix what hides the next one.

## Name the producer before calling a pipeline broken

Two scripts writing one database make every "sync failed" line ambiguous, and usually one of them is fine. Measured in a
single run: the step named for a full MySQL sync **succeeded** (`Errors: 0`, `MySQL sync OK on attempt 1`, 3,326 new picks)
while a different script's smaller portfolio push inside another step failed.

- Attribute the line by its producer prefix (`[AUDIT SYNC]` for the small push, `SYNC COMPLETE` / `Total … inserted` for the
bulk tool), and quote that attribution — otherwise "the MySQL sync is failing" reads as the whole pipeline and sends the
next person to the wrong script.
- A bulk step succeeding is not evidence the small push works, and vice versa: they share a database, not a code path.
- Compare the failing step's duration against its own history. A step that previously failed fast and now runs long is
often the sign its work started happening, not that it regressed.

## A green run that never ran its subject

- Pattern: the tool the gate exists for is not on the runner, so the step writes a stub result
  (`verdict: INSUFFICIENT_DATA`, `claims: 0`) and the job exits 0 because only one verdict value is fatal.
- Consecutive successes of such a workflow are consecutive **skips**, not recoveries. Never cite them as evidence that the
  gate does its job — the green is about the harness, not the subject.
- Classify `BY_DESIGN` when the skip is announced (`::notice::` / `::warning::` naming the missing tool: honest and loud) and
  `SILENT_FAILURE` when nothing names it. Either way the row carries no evidence of the thing it claims to check, and the
  verdict note should say so in one sentence rather than leaving the badge to imply otherwise.

## Remote DDL: a reserved word is a permanent zero

- MySQL 8 reserves `SYSTEM` (also `RANK`, `GROUPS`, `WINDOW`, `RECURSIVE`, `LATERAL`). `CREATE TABLE … (system VARCHAR(64) …)`
  is a parse error, not a naming quirk: the table is never created, the sync aborts at its first statement, and 0 rows move —
  while the job concludes success.
- Quote every identifier in remote DDL (backticked `system`). SQLite accepts backticks as MySQL-compatibility quoting, so a
  column list shared by both writers stays valid; a shared SQLite path using bare identifiers is not a reason to leave the
  remote one unquoted.
- A schema/parse error is deterministic, so it needs no second run to confirm. Read the column name out of the driver's
  `near '…' at line N` fragment and count statement lines from the opening quote to find it.

## The workflow file's own header is prior art

- Many workflow files open with a `# CORRECTION` / `# NOTE` / `# DISABLED` block that already states the finding: that the
  workflow cannot fire because its `paths:` filter names a gitignored file, when it last actually ran, or why a step is a
  no-op.
- Read the first ~30 lines before writing a diagnosis. Two rows in a single pass carried a better diagnosis in their own
  header than the one being derived from run state.
- Then say "the file states …" and quote it. A rediscovered version costs a cycle and usually arrives at less.

## Failure rate and wasted minutes are different populations

- Job-less `failure` runs (`jobs: []`, `run_started_at == created_at`, `--log` 404) are counted as failures by any usage
  export, but consume ~0 minutes. Multiplied with minutes from the same totals they inflate the rate while contributing
  nothing to waste.
- Break the rate out by `event` before concluding anything: measured in one 20-minute window, `schedule` was 0/45 while
  `push` was 39/118 (~33%), and 36 of the 43 failures had zero jobs. A push phenomenon is not a workflow defect.
- Quote a failure rate with its `event` and its job-less share, and never derive wasted minutes from the same rate without
  saying which population the rate came from.
