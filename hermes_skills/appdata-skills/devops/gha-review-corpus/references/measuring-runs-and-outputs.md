# Measuring runs, rates and outputs before assigning a verdict

Every rule here exists because a plausible-looking number pointed at the wrong workflow. Quote the
population, the denominator and the window with every figure.

Refreshing the corpus's own live state and the page it renders (`meta.json` → `INDEX.json` →
`data/workflows.json`) is a separate job with its own tool order: `corpus-data-refresh.md` in this directory.

**Suspect the instrument before the system.** Every wrong figure this corpus published came from the measuring tool,
not from the repo: a capped page read as a 24 h count, a `head_sha` filter that returns empty for commits that do
have runs, a 403 rate-limit body parsed as an empty list, ANSI escapes rendered as the literal `^[[`. Name the read
you used alongside the figure, and re-derive anything surprising a second way before it becomes a verdict.

**An unrelated-history checkout is not a source of truth — rebuild a clone instead of pushing from it.**
`git rev-list --left-right --count HEAD...origin/main` returning `66  876` with an **empty** `merge-base` means the working
copy is a different history (e.g. a repo that was reset to a stripped main), and on a machine shared with other agents it
can switch under you mid-cycle. Symptoms: a tool that ran minutes earlier is suddenly absent, `git add -A` stages deletions
of files that were never in this HEAD, and a push from it proves nothing. Diagnose with `merge-base`, `git ls-tree HEAD
<path>` vs `git ls-tree origin/main <path>`, and rebuild rather than repair: a `--depth 1 --single-branch` clone of a
168 MB corpus took 60 s and every gate ran clean from it. Publish from the clean clone; never try to reconcile the raced
tree.

**A logged fallback means the component is not in the pipeline.** One green run's step log carried 16 lines of
`[ml_ranker] score_signal: ML path failed (symbol=…, strategy=…); falling back to heuristic scorer.
<err=ValueError('X has 37 features, but StandardScaler is expecting 8 features as input.')>` — a single error value across
14 symbols and 6 strategies, and **zero** successful scoring lines. The published picks were ranked by the heuristic and
nothing about the run said so. Count fallback shapes per run (`falling back to`, `using default`, `degraded`, `or 0`,
`heuristic`) and treat a non-zero count as a defect, not a warning. Then reconcile every count the artifact claims: here
the persisted scaler expected **8** features, the runtime built **37**, and the declared feature list had **39** — three
disagreeing counts are the reason it cannot be fixed by guessing which one is right.

**An in-progress run has no logs to download.** `…/actions/runs/<id>/logs` returns a few hundred bytes (not a zip) until
the run completes, so a step that finished an hour ago stays unreadable while later steps execute. Poll
`/actions/runs/<id>/jobs` for `steps[].conclusion` and download once at the end — and keep each polling cell under the
tool's ~300 s ceiling (a 200–215 s loop of 40–45 s sleeps survives; a 275 s budget was killed and lost the run id it was
tracking).

**The published page quoted in your own context is a snapshot, not the page.** An attached corpus page claimed 442 rows / 400
active while the live page said **460 / 384** and matched `INDEX.json` exactly — the defect was in the attachment, not the
page. Before reporting a published surface as stale, `GET` it and diff against `INDEX.json`; a cached copy of a page is the
same trap as a stored `workflow.yml`.

## Re-verify a verdict against the run it cites, not the newest failure

When re-checking published verdicts, the tempting instrument is "fetch each workflow's most recent failing run and
inspect it". That is a different population from the one the verdicts rest on, and it corrupts correct rows.

Measured on one pass: five sound defect verdicts cited runs that **have** jobs — one note even said the newest
zero-job failures belonged to a side branch and were "not this workflow's defect" — while nine other rows pointed at
a single commit whose seven workflow files carried 87 conflict-marker lines between them. Ranking rows by "latest
failure has 0 jobs" would have rewritten the five correct verdicts.

- Read the run id **the verdict names** and inspect that run's jobs and log, not the latest failure.
- A verdict names a specific run because that run shows the mechanism; the newest failure can be an unrelated startup
  failure layered on top of it.
- Check the metadata claim separately and cheaply: whether the *files* parse **now** (`git show <sha>:<file>` +
  `yaml.safe_load`) is independent of the cited run, and is what tells you a row is stale rather than wrong.
- A row that was right when written and is stale now is the normal case; say which of the two it is instead of filing
  it as an error.

## An "intermittent" failure is usually a differing input — diff the passing runs first

Same workflow, minutes apart, one failure and several successes: the instinct is a flake, a network blip or a rotating
IP. Read the **passing** runs and diff what they were handed before theorising. Measured: a DB probe failed with
`1045 Access denied for 'svc_sports'@'<ip>'` while three runs minutes earlier succeeded on the same runner, the same host
and the same IP — the only difference was the input the dispatch supplied: `DB_USER=svc_stocks`, whose grant is `@'%'`,
versus `DB_USER=svc_sports`, which is not granted for that host. The failure had been read as a rotating egress address
for weeks.

- Print the inputs each run echoes (user, host, target, ref, mode) from one **passing** and one **failing** run and
  compare them field by field. A difference there ends the investigation immediately; no amount of retrying will fix an
  input the caller supplied.
- Only an identical input set leaves you with a genuine flake, timeout or capacity problem — and only those are worth a
  retry wrapper.
- **Test a concurrency / connection-limit hypothesis with an overlap table, not with a story.** For "the host refuses us
  while another workflow is connected", tabulate each failing *and* passing run against the other workflow's busy windows.
  One success inside the window plus one failure outside it settles it: six `530 Login authentication failed` runs read as a
  per-IP cap until a success was found at 09:52Z *during* a sibling's 36-minute deploy, and a failure at 07:54Z with nothing
  overlapping. Both halves are needed — the success alone only shows the limit is not absolute, and the failure alone is
  the observation that invented the hypothesis.
- A credential/GRANT mismatch is not fixable in the repo. Publish the statement the error itself names
  (`GRANT … TO 'user'@'<host>'`), name the runner that produced it, and fix the *code* so the next occurrence says so
  instead of collapsing into a generic "no rows" / empty list.

## Read the date, never a clock slice

Print the full `created_at` (`2026-11-26T08:24:19Z`). Slicing `created_at[11:16]` renders `08:24` and makes
a run from two weeks ago look like this morning's. Run-id magnitude is a cheap second check (ids grow
monotonically): a five-digit-prefix gap between two ids means different days, not different minutes.

**`updated_at` is a metadata touch, not when the run happened — and it is what a collector stores.** Both
`refresh_meta.py` and `reconcile_latest_runs.py` wrote `last_completed_run.at = run["updated_at"] or run["created_at"]`.
A run that executed 2026-06-13 carried `updated_at` 2026-12-06, so a retired, six-month-dormant workflow read as having
run last week and sat in `PROVISIONAL_GREEN` with nothing in the API to contradict it. Select `run_started_at`, then
`created_at`, and reach for `updated_at` only when both are absent. A stored date later than the run's own era is the
symptom: cross-check any surprising date against the run-id magnitude before trusting it, and pin the field order with a
test that fails when the order reverses — otherwise the next collector quietly reintroduces the same inflation across
every row, and only the rows that get re-collected are corrected.

## A duration is not a date — measure it from the job, never from `updated_at`

Same field, worse error: `run_started_at → run.updated_at` used as a *duration*. One run reads **260.8 min** that way while its
single job ran **105.2 min** — a **2.5× overstatement**, because `updated_at` keeps moving after the job ends. Take durations
from the job's `started_at`/`completed_at`, or better from the step's, and say which of the three you used.

- **Recompute a cost average before quoting it.** An export-window average (`avg_minutes_per_run: 74.3`, n=76) sat **26 min
  below the median of the last 12 completed jobs (100.2, min 77.6, max 120.0)**. Publish the recent median with n, min and max
  beside any average, and keep the old figure labelled as the window it came from — an average over a wide historical window
  describes that window, not the workflow's current shape.
- **Publish the step breakdown, because one or two steps are the entire cost.** deploy step median 47.5 (31.8–63.5, n=11) was
  ~**47%** of a 100-min job and varied **2×** on identical hosts; resolve 20.0 (16.1–22.9); db health ~8.5; commit ~1. A total
  alone cannot be attacked — the breakdown names the step worth fixing, and the variance says whether it is load or luck.
- **Cross the duration against the cadence before calling it a cost defect.** A 100-min median on a 4-hourly cron occupies
  **42%** of its own schedule, and with `cancel-in-progress: false` a slow run makes the next one *wait* — so the symptom is
  publish lag, not a red run. Say which one the reader should expect to see.
- **An in-flight step's elapsed time is a lower bound, not a measurement.** Reading a step 18 min into its run and comparing it
  to the completed median reads as a 40% regression; it finished inside its own known range. Wait for `completed_at`, or label it
  "still running at N min, previous runs X–Y".
- **Check the workflow's own comment claims before filing them as defects.** A header comment described a ~19 GB `.git` grown
  by committing a 44 MB payload hourly; the repo measured **6.06 GB** and the commit step already skipped both large files.
  Comments record the past — verify each number against `GET /repos/{o}/{r}` or the file itself, and quote the date you measured.

Take every timestamp in a review from the API response, and never draft with a placeholder: `17:0xZ` survives
into the published file, and "fixing" it by substitution swaps an obvious hole for a confident wrong number (the
real value was `18:57:16Z`). In a review document a timestamp is evidence, so a guessed one is the same defect as
a quoted log line that was never fetched.

- **In a self-paced loop, take the stamp from the clock, never from the previous stamp plus an estimate.** Advancing the UTC
time by hand between cycles put a whole session's reports **~50 minutes ahead** of when they were written (two documents
labelled `T1505Z`/`T1520Z` were written around 14:05Z/14:20Z). The measured run ids and durations stayed true, but anyone
ordering corpus events by filename timestamp was misled. One `datetime.now(timezone.utc)` per report, and correct the drift
in place when you notice it rather than restamping silently.

## Measure cost as runner-hours per day, then remove per-run latency before touching cadence

- **Convert before advising.** `runs/day × job minutes` is the unit an owner can act on. Measured: `cron: '25 */2 * * *'`
  (12/day) against a 53.6–53.9 min job = **~10.8 runner-hours/day for a single workflow** (~330 h/month). Quoting "12 runs a
  day" or "54 minutes" separately hides that; the product is the multiple.
- **Then attack the longest *removable* step, not the cron.** In that job the product step was 29–33 min and a later sync step
  was **12–17 min of pure latency**: up to 500 + 2,000 + 100 rows inserted with one `cursor.execute(...)` per row — roughly
  **2,600 network round trips** to a remote MySQL per run, each hidden behind `except Exception: continue`.
- **The fix is mechanical: `executemany` in chunks (~250), with row-by-row retry of a failed chunk** so one malformed row
  cannot discard 249 good ones. Batching must not silently trade per-row error tolerance for speed, and rejected rows must be
  counted and printed rather than continued past.
- **Say what the fix buys and what it does not.** ~2,600 round trips → ~11 leaves cadence untouched and recovers ~3
  runner-hours/day. Whether to also cut the schedule is a product decision; deleting latency that buys nothing is not.
- **Deduplicate only where identity is provable: immutable, timestamped paths.** A deploy re-sent 7,961 of its 9,167 files on
  every run because they sit under `run_<timestamp>` dirs that nothing rewrites, and per-file latency — not bytes — is what made
  it 36 minutes. Asking the server for the remote size and skipping an equal-size file is safe *there*, because a file inside a
  run dir cannot be rewritten after creation. It is not safe on a mutable surface: two versions of a JSON payload can share a
  byte length, so a size-equality skip serves stale data — a correctness failure traded for speed. Gate the skip on the path
  shape, keep an env-var rollback, fall through to a normal upload when the server exposes no `SIZE`/`MLST`, and print the
  skipped count in the run summary so the next run measures the saving instead of asserting it.

## A ranking's window can predate the code it ranks

A priority quadrant or cost ranking computed from a usage export is a statement about **that window**, not about today. When
the workflow it ranks has since been fixed — path filters, concurrency, a trimmed matrix — the ranking keeps publishing a
defect that no longer exists. Measured on the row ranked "review first": the stored block read **849 runs / 60.7% failure**
while the same day's live measurement showed **0 failures in 95 completed runs**, median 11.9 min. The cost half was wrong in
the opposite direction — ~81 runner-minutes/hour (≈81.5 runner-hours/day) against an export implying ~470 min/day, because a
PR storm, not a defect, was driving volume.

- **Re-measure the top-ranked rows before acting on the ranking.** Conclusions over the last ~100 runs, plus median duration
  and runs/hour from the same page. Then say which half of the ranking moved and in which direction — a stale failure rate and
  an understated cost can arrive together.
- **Read the workflow before proposing the obvious optimisation.** The matrix/trigger change the ranking implies is often
  already in the file, documented in its own comment; the remaining lever may be runtime, which carries a different owner
  (test isolation, sharding) than a YAML edit.
- **Never add an override field the index builder does not read.** `quadrant_override: Q2` beside a derivation that still
  computes from the export is an inert field disguised as a correction: the published number keeps its old value, no gate
  fails, and a later reader believes it was fixed. Either wire the derivation to the override and let a gate judge it, or
  record the live measurement in a note **beside** the derived value and name the window it came from. A ranking derived from
  a stated window is honest; one silently overridden is not.

## Exclude cancelled runs from every failure rate

`rate = failures / (successes + failures)`, with `cancelled` reported separately, on a stated branch and
window: "23 failure / 77 completed on main, last 100 runs".

Why: usage-export `failure_pct` counts a run **cancelled by a newer push** as a failure. On a repo that
commits every few minutes, supersession is the largest single contributor. Feeding that number into a
priority score promotes the *busiest* workflows, not the broken ones, and inflates attributed waste
(`failure_pct × minutes`) by roughly 2×–2.4×. Recompute both from live API conclusions before quoting
either.

Some rows move the other way (published 2%, measured 6%) — the export window and today's window are not the
same window, so a correction is not uniformly downward. State the method caveat instead of publishing only
the flattering direction.

## Pass `branch=main` for main-branch claims — and drop it for PR-triggered workflows

`/actions/workflows/<wf>.yml/runs?per_page=N&branch=main`. Without it, "the latest run" can be a **0-job
startup failure** on a side branch whose workflow YAML carries merge-conflict markers — GitHub never parsed
the file, so it records a failure with no job to attribute.

The zero-job class deserves its own detector because **a run with no jobs has no logs**: log tails, `--log-failed`
and stored gzip logs all return nothing and read as clean. Read `/actions/runs/<id>/jobs` → `total_count: 0`, and
confirm the cause with `git show <sha>:<file>` + `yaml.safe_load` (nested conflict markers, or a duplicated key in
one mapping).

The class has a **second form that is neither a failure nor fixable**: a run parked at `status: queued` with zero jobs,
`updated_at == created_at`, and no transition for days. `POST /actions/runs/<id>/cancel` answers "Cannot cancel a
workflow run that has not been queued yet" — it never reached job instantiation, so there is nothing to cancel (two of
the four observed belonged to workflows whose files had been deleted from the default branch entirely).

- **Age is the only reliable distinguisher from a legitimate concurrency wait.** A dispatch waiting on a
  `cancel-in-progress: false` group also shows `pending` with zero jobs and is normal for tens of minutes. Minutes, with
  an `in_progress` run in the same group → waiting. Days with a frozen `updated_at` and no holder → orphan. Check for the
  holder before calling a pending run stuck.
- **Neither form costs runner minutes**; only a "queued" count is inflated. Report the orphans as permanent residue with
  the reason, not as backlog or as something to fix — no API action clears them. A brand-new workflow also cannot be dispatched on its branch to prove a fix — `workflow run --ref
<branch>` returns `HTTP 404 … not found on the default branch` — so merge first, dispatch on the default branch,
and cite that run rather than relabelling a branch run. Depth: `references/invisible-failure-signatures.md`. Read as `failure` in an unfiltered list, it
libels a workflow that is green on main.

The filter is not universal. A workflow triggered by `pull_request` or `workflow_run` runs on the **PR head
branch**, so `branch=main` returns only its older push runs: two active workflows looked dormant on
fortnight-old runs while both had passed on a PR branch minutes earlier. When the branch-filtered answer is
stale, re-query without the filter and read `event` and `head_branch` off the returned run before saying
anything about dormancy.

## A reusable workflow never produces a run of its own

`on: workflow_call` as the only trigger means the file's work executes as a job inside the
caller's run rather than as a run of its own — **but GitHub can still register phantom runs for the file itself**, and that is
why it must not be left in the loader's set.

Measured: a `workflow_call`-only file with **zero callers** produced **26 runs — 26 failures, 0 jobs, 0 minutes**, every one
`event=push`, named by its **path** instead of its `name:`, on the default branch and two side branches. That is the
zero-job class again: `failure` + `jobs: []` is `RUN_NOT_STARTED`, never RED, and it renders as a red X beside real failures
(~20/day of noise). Fix by moving the file out of the loader's set — GitHub only loads `*.yml`/`*.yaml` from
`.github/workflows/`, so `<file>.yml.template` stops the records and keeps the example discoverable. Validate by counting
pushes after the rename and confirming no new run, and note that old records are not cleared retroactively.

- Resolve it by callers: `git grep -rn "uses: ./.github/workflows/<file>" origin/main`. Callers present → `BY_DESIGN`, with the
  caller list in the note. No callers → dead code, which is a different finding and should say so.
- The convention marks them with a leading underscore (`_schedule-fields.yml`), and some tooling filters `_`-prefixed names —
  read the `on:` block, not the filename, before concluding a workflow is missing or never ran.
- Scope the correction: count how many rows are `workflow_call`-only (a handful at most) and publish it as "one misclassified
  row out of three of that shape", not as a class of defects.

## Ask the API for the workflow's state before judging it

`GET /actions/workflows/<file>` → `.state`. `disabled_manually` means it cannot run; `NEVER_RAN` against a
disabled workflow is not a finding, and a verdict about a switched-off workflow should be by-design. Same
for workflows reporting `state=deleted`.

**Filter a published frequency table by live state before publishing it.** A `schedule:` block survives in the file after a
workflow is disabled or renamed to `.yml.retired`, so a census summed over every stored YAML counts crons that cannot fire.
Measured: the two rows at the top of one published table were a `disabled_manually` workflow (**ask 96/day, delivered 0**) and
a **404 whose file is `.yml.retired`** (ask 96, delivered 0). Corrected to live-active rows only the census was **3,328/day
across 332 rows**, not the 4,017 across 355 the unfiltered sum published — a 17% overstatement resting entirely on residue.

**`disabled_manually` also blocks dispatch**, and the error names it plainly:
`HTTP 422: Cannot trigger a 'workflow_dispatch' on a disabled workflow`. So "I dispatched it" and "a revival run
showed N green no-op steps" are unfalsifiable claims unless the state says `active` — an inference about what a
revival *would* look like is not an observation, and publishing one as the other is the exact error the corpus
exists to catch. Two consequences:

- **A disabled workflow has no end-to-end validation path.** Verify at the step level (extract each block, stub its
  network calls, drive the cases) and say plainly that no run id exists or can exist until someone re-enables it.
- **Re-enabling is not a CI action when the job moves state.** A dispatch that places/settles trades, writes rows or
  posts live data changes the system it measures; deciding to do that belongs to the owner. Fix and document the
  workflow, report the missing evidence, and leave the switch alone.
- The list endpoint pages at 30 by default — with several hundred workflows, a scan of page 1 concludes
  "NOT REGISTERED" for a workflow that is registered and merely disabled. Page to `total_count` before saying a
  workflow does not exist.

## Separate echoed script from program output

`gh run view --log` renders ANSI escapes as the **literal caret sequence** `^[[36;1m`. A filter that strips
escape characters and then tests for an escape character matches nothing, so every line of echoed shell is
counted as real output — one pass counted three `::error` and thirteen `ERROR` lines that were all script
text. Filter on the literal prefix instead:

```python
bodies = [l.split("\t")[-1] for l in raw.splitlines()]
real   = [b.strip() for b in bodies if "^[[" not in b and b.strip()]
```

The runner rewrites annotation commands too: a `::warning` / `::error` the workflow emits arrives in the log as
`##[warning]` / `##[error]`. Searching a downloaded log for the literal `::warning` finds nothing even when the
warning fired — search both spellings, and treat a hit inside an `^[[`-prefixed echo line as script text.

**A titled annotation loses its title.** `::notice title=onchain summary::written=0 skipped=1` arrives as
`##[notice]written=0 skipped=1` — the `title=` part is stripped from the log line. Grepping for the title text therefore
reports zero hits while the notice fired, and a review that concluded "the summary line never printed" was wrong. Annotation
titles live in the UI, not in the log; match on the message body.

**The echo prints the whole `run:` block before anything executes, so a literal credential lands in a public log on every
run — and `::add-mask::` cannot undo it.** The mask takes effect when the command executes; the script containing the
secret was already printed above it. Masking a literal is therefore not a fix: move the value to `secrets.` (the echo
renders `***`) and treat the exposed value as compromised.

The same mechanism decides how to tell a fired annotation from a script string that merely looks like one: **runtime lines
carry a `<job>\t<step>\t<timestamp> ` prefix, echoed source does not.** `gh run view --log` preserves it, so locating the
`Z ` and slicing after it separates executed output from the script body — a `::warning::` in the source appears without a
prefix and is not a warning that fired, while the real one arrives later as `##[warning]` with one.

**When you are counting items rather than reading them, an echoed `print` is a second data set.** Counting uploads from a
deploy step written as a ~950-line Python heredoc with `grep <filename>` overstates by an order of magnitude, because every
`print(f"  [{label}] ...")` in the source matches as well. Match the *emitted* shape instead — a real record starts with a
resolved host/service name and a byte count (`[tdotevent.ca] 21358878B -> /audit/data/dashboard_data.json`) while the source
line carries `{...}` placeholders — then sanity-check the total against a quantity you know independently (file count ×
host count) before publishing it.

## Pick the excerpt by content, not by score

A scorer over "lines containing a keyword and a digit" selects checkout progress: `Updating files: 17%
(9325/53380)` outranked every real line across four logs. Exclude plumbing and progress before ranking —
`% (\d+/\d+)`, `Updating files`, `Receiving objects`, `Resolving deltas`, `remote:`, `[command]`, `includeif`,
`/home/runner` — then prefer a line that names a domain object with a count (`… guard: 642 invocation(s)
checked, 0 violation(s)`, `PROTECTED PATH GUARD: clean -- no unexplained deletions`). A step's substantive output sits at the **tail** of its log group, after the checkout wall; read the last surviving lines rather than trusting the top-scoring string — **but that is for choosing the excerpt, never for deciding the verdict.**

**A clean tail is not a clean run.** A scanner was certified `GREEN_VERIFIED` from its last seven substantive lines (a commit range pushed, both guards `OK`) while step 8, hundreds of lines earlier in the same run, had raised `TypeError: float() argument must be a string or a number, not 'NoneType'` and produced no variation portfolios at all. The deploy/push tail is precisely where a failed middle is invisible, so tail-reading is the worst possible sample for the one question a green verdict asks. Before any green verdict, scan the whole log for error shapes (`##[error]`, `::error`, `Traceback`, `TypeError`, `Exception`, `Error:`) and name the step you checked — the evidence has to cite the step that could have failed, not only the step that succeeded.

## A green run can hide a failed producer beside a successful one

`continue-on-error` plus a partially-successful pipeline means one side effect lands while another errors,
and the conclusion is still `success`. Before GREEN_VERIFIED, scan the real output for `ERROR`, `Traceback`,
`ModuleNotFound`, `::error` and *read the error line*. "It persists" is not enough — ask what else in the
same run failed. A single working side effect does not cover a failed one in the same job.

**`continue-on-error` masks at every level, so step conclusions do not settle it.** A two-host FTP deploy with the
mask on the second host ends its job with `##[error]FTPError: 530 Login authentication failed`, and `/jobs` still
reports the run, the job **and** the failing step as `success`. The reliable signals are textual, not structural:
read the mask out of the YAML, then grep the whole log for the literal `##[error]` / `::error`.

**A very large log is itself a finding, and it hides exactly this defect.** That run's log was **905,184 lines /
147 MB**, so the one `::error` sat ~900,000 lines deep — the reason a green conclusion looked plausible. Report
the byte/line size alongside the verdict: a pipeline whose deploy line is at the far end of a 147 MB log cannot be
reviewed by tailing it, and no human will ever see the masked failure there.

- **Profile the volume before assigning a cause.** Normalise digits and hex out of each line, count the prefixes, and the
offender names itself: 907,600 lines / 157,571,355 bytes resolved to **900,438 lines (99.2%) made of three messages
repeated 300,146 times each** — per-item `logger.info` inside a genetic loop. Naming the exact call sites is what turns
"noisy log" into a one-line fix.
- **Fix the source, not the workflow's stdout.** Filtering with `grep -v` hides the call from anyone running the module
locally with `-v` and leaves the volume wherever else that module is used; demote the per-item call to `debug` and leave
the summary lines at `info`.
- **Check for a `FileHandler` beside the `StreamHandler`.** The same chatter usually pads a log file on disk as well as the
job log, so the saving is larger than the Actions log alone suggests.

## Classify the workflow before judging its numbers

- **Probe** — curls an endpoint, parses the JSON, exits 1 on failure/empty/unparseable. Its printed counts
  are *the server's* data, not this workflow's output. A probe that faithfully relays bad upstream numbers is
  working; the defect is one layer below it, in the endpoint.
- **Producer** — computes something that must persist. Judge it by the chain below.

Attributing a probe's upstream numbers to its own verdict is the most common way to invent a defect.

**A workflow that names a live action is not evidence the code can take it.** Before treating a job as dangerous (or as
valuable), read what its entry point can actually call. One file wired `BINANCE_API_KEY` / `BINANCE_SECRET` and ran a
"trading bot" every four hours — the most alarming file in the repo by its YAML. Its imports were read-only public
market-data helpers, its "execute" branch called an in-process portfolio object, **no order-placement call existed
anywhere in the file**, and the `DRY_RUN` variable the workflow set appeared nowhere in the code. Two opposite wrong
conclusions were available from the YAML alone: "this places real trades" and "it is safely gated by dry-run". Grep the
entry point for the mutation call, and for the env var it claims to honour, before writing either.

## A monitor that alerts only `if: failure()` can never report its own alarm

Classify a probe, then ask whether its alert path can ever run. Two idioms together make the alarm
unreachable: an alert step conditional on `if: failure()`, plus every call wrapped `|| echo "… $RESULT"` so a
failed or unparseable response still exits 0. A response that *parses* while reporting a breached threshold
("CRITICAL", stale, below-floor) therefore never fails the job and never reaches the alert step — the
monitor is wired to the one condition its degraded inputs cannot produce.

Judge it by whether the probe **tests the condition it prints**. A run that prints `Data Freshness: CRITICAL`,
a 4.6% win rate and a negative average P&L over 152 signals and then exits 0 is a SILENT_FAILURE even though
nothing about the run looks wrong — and at ~96 runs/day it is the highest-frequency source in the repo, so
whatever consumes those signals sees a green workflow behind them. Both fixes are in the workflow, not the
server: fail (or alert) when the reported condition is not OK, and drop the blanket `|| echo` on the call that
carries it.

**Before deleting a `|| echo`, read what the script does on the legitimate-empty path.** The dangerous fallback is
not `|| true`; it is a fallback that prints the message **success** would print, e.g.
`python tracker.py || echo "No active picks to track"`. If the script already prints that line and exits 0 when
there is genuinely nothing to do, the `||` branch can only fire on a crash — and then it reports success with a
reassuring message, making a stalled pipeline identical to an idle one. Confirm the empty-case exit code (zero →
delete the mask and let a real failure go red; non-zero → replace with an explicit branch, never deletion). Leave
`cp … 2>/dev/null || true` (file may not exist yet) and notification `curl … || true` alone — those are optional
and alert paths, not data paths.

**A discarded status code turns every probe failure into one unnamed error.** `RESP=$(curl -s "$url" || echo '…')` fires only
on a non-zero exit, so a 401, a 500 and an HTML error page all arrive as a body, and an **empty 200** arrives as `''` that the
parser can only call "unparseable" — no cause, no code. Capture the code beside the body and print both:

```bash
HTTP=$(curl -s -o /tmp/resp -w '%{http_code}' -m 120 "$url" || echo 000)
BODY=$(cat /tmp/resp 2>/dev/null || true)
echo "$url returned HTTP $HTTP, ${#BODY} bytes"
[ -n "$BODY" ] || { echo "::error::empty response (HTTP $HTTP)"; exit 1; }
```

The code is the whole diagnosis. Probing the same endpoint **without** the credential showed 401 while the authenticated call
returned 500, which places the fault *after* the auth check rather than in it; the identical endpoint answered 200 on a sibling
host, which localises it to one deployment. Neither fact is visible behind an "unparseable" message, and a red step that cannot
name its cause is only marginally better than the green one before it.

## A monitor that reads one file cannot report the pipeline's health

A health check that recomputes nothing and republishes a stored report is a claim about that file. Three defects stacked in
one green run, and each is invisible from the verdict:

- **Stamp the input's age beside its verdict.** A monitor published `action: halt` from a report whose `generated_at` was
  months old and whose sample was **5 picks**, with nothing saying so; a reader cannot distinguish that from a pipeline
  measured eleven minutes ago, and neither can the workflow. Compute the age from the input's own timestamp, fail closed
  **with the age in the reason** (`… is 197 days old (> 7d): health_score=0.06 describes an old picks sample`), and add
  machine-readable `report_age_days` / `report_stale` fields rather than leaving the condition in prose.
- **A field name the consumer does not read is a permanent zero, not a measurement.** The report wrote `alive_features`;
  the monitor read `report.get("features_online", report.get("active_features", 0))`. Neither key exists, so the value was
  `0` for every possible input and `coverage_pct` was `0/N` by construction — published as "0.0% of features online" beside
  a source file that said 2 of 32. Before reporting a metric as zero, open the producer and confirm it writes the key you
  read: grep the attribute name on both sides.
- **A `try/except` that prints "non-fatal" converts a hard crash into a silent freeze.** The generator raised
  `UnboundLocalError: cannot access local variable '<x>' where it is not associated with a value` on the first
  short-direction pick — the variable was assigned inside the long branch only — and the caller caught it and logged
  `Report failed (non-fatal)` on every cycle. The stored artifact therefore never moved for months while the monitor kept
  republishing it as today's health. Grep each run for `non-fatal`, `skipped`, `continuing`, `degraded` on the path that
  **writes the evidence**: once that write stops, everything downstream is measuring the stale file instead of the system.

When you fix such a generator, hoist the variable and pin it with a test that also runs against the **unpatched** file and
fails there — a test that passes on both trees proves nothing about the defect.

## A green step is a claim about external state — measure the delta inside one run

A step that calls a remote writer (a scan endpoint, an ingest API, a DB upsert) reports success on the *reply*, not on
the write. Measured: six runs with `scan=success`, three of which left the server's `total_scans` unchanged, and two
leaving `last_scan` frozen for 48 minutes while the step's own log showed real work (`Tier 1 found: 8/7`, `Deep
analyzed: 12`).

Comparing counters across runs hours apart cannot settle it: "this run persisted nothing" and "another run did the work"
produce the same series. Bracket the call inside one run instead:

- A step **before** the producer reads the counter and writes it to `$GITHUB_ENV`. Append a cache-busting epoch query
  parameter to the URL — a cached response makes the pre-read describe an older state than the one being measured.
- A step **after**, `if: always()`, reads it again and prints `counter: before=X after=Y (step: <outcome>)`.
- **Warn, do not fail**, when the producer's outcome is `success` and the counter is identical. Producing nothing is
  legitimate; a *successful* producer that cannot show it persisted anything is not.

**Telemetry must never fail the job.** Assign the counter from a substitution that falls back to an empty string when the
HTTP call itself fails, and parse with a reader that only attempts JSON when the body starts with an opening brace — so
an unreachable endpoint or an HTML error page yields `unknown` and exit 0. The two wrong versions are symmetric: a
blanket always-succeed fallback hides a real crash, and an unguarded assignment aborts the step under `bash -e` the
moment the endpoint returns garbage, turning a monitor into the outage it was meant to report.

**Keep the embedded one-liner on one line.** A multi-line inline interpreter invocation inside a `run: |` block puts its
continuation lines at column 0, which terminates the block scalar and leaves the rest of the script parsed as YAML; the
error reads `could not find expected ':'` at a line number unrelated to the mistake.

The inverse mistake costs the same hour: `yaml.safe_load` **dedents** a block scalar, so the parsed `run` string shows every
line at column 0 even when the file is correctly indented. Never "repair" indentation from the parsed view — check the raw
file lines (`repr`) instead. When rewriting a block, splice between an explicit start marker and the closing quote and
prefix the block's own indent to **every** inserted line; a splice that drops it terminates the scalar, and the failure
surfaces as a YAML parse error far from the edit rather than as the missing indent you just introduced.

**Assert that the new text exists after a string-level edit — a file that still parses is not a file that changed.** Replacing
an anchor inside a workflow's embedded Python silently no-ops when the anchor omits the block scalar's indent: `str.replace`
finds nothing, returns the input unchanged, the YAML still parses, `jobs` is still 1 — and a "did the file change?" flag set on a
*different* fragment reads True because the call site landed while the definition did not. Grep the result for a distinctive
token from **each** inserted piece and assert the expected count; one occurrence where three were expected is exactly how this
is caught. Editing embedded Python by text replacement has no type checker, so the assertion is the only check there is.

## Verify the chain: workflow → file → reader

Three links, three distinct defects, three different fixes:

| link | how to test | defect | fix |
|---|---|---|---|
| writes | `git add` target vs `.gitignore` | staged path is gitignored, commit prints "No changes to commit" and exits 0 | `git add -f`, or `upload-artifact` |
| exists | `GET /contents/<path>` on the default branch | 404 — the file never leaves the runner | commit it or artifact it |
| read | `search/code?q="<filename>"` minus the writer | 0 non-writer references — written and dropped | wire a consumer, or stop writing |

Also check size and content: a file that exists but holds `picks: []` / `total_active: 0` is an *empty
producer* — the consumers can be numerous and waiting. "It ran successfully" says nothing about whether the
number reached the page, so a non-green verdict records the chain (writes / on_main / non-writer readers /
state) rather than a sentence.

**An empty book can be structurally impossible, not merely unlucky — compare the emit threshold with the observed
maximum.** A scanner reported success with `picks: []` on a fresh `updated_at` while its own log printed the best of
340 coins at **0.474**, its filter cut at **0.60**, and its "relative ranking fallback" floor sat at **0.50** — above
the model's ceiling, so no scan could emit. The floor had once been 0.15 and the file's own comment recorded an
earlier "0 picks for 12 days", i.e. the fix had re-broken what it fixed. Read the emitted maximum out of the log and
compare it with every floor on the code path; if the floor is above the ceiling, say so and **do not lower the
threshold to make a number appear** — that is the strategy owner's decision. The review's job is to make the
emptiness legible: persist `top_probability`, the floor, and an `empty_reason`, plus one warning naming both.

**A default chain does not protect against an explicit null.** `pick.get("confidence", pick.get("score", 0.5))`
returns `None` when the key exists with a null value, so the fallback never applies and the next comparison raises
`TypeError: '>' not supported between instances of 'NoneType' and 'int'`. The crash lands while building the **first**
item, so the run's entire output is missing. When a log shows `'NoneType' and 'int'`, suspect a present-but-null field
before a missing key, and check the sibling `float(pick.get(...))` reads — they raise the same way.

**Emitted volume and visible volume are different measurements, and the ratio is the finding.** Count the writers,
then compare what they emit with what the page shows. Measured on one dashboard: 24 of 445 workflows write the
admission file, the raw array holds 4,860 rows, and the page displays **16 — 0.33%**. Per producer the spread is
wider still: the single largest emitter contributes **2,487 rows (51.2%) and zero visible picks**, while all 16
visible rows come from a different set of sources entirely. So "workflow X feeds the dashboard" is a claim about
the write, and "X's picks are on the page" is a claim about the gate — say which. A producer that supplies most of
the raw pool and none of the visible output is either correctly withheld (name the gate and its threshold) or a
defect, and either answer is more useful than the row count alone.

## Report concentration before a mean

An average over a sample is a statement about whatever dominates it. On a 3,500-row closed-pick sample, **two
sources were 83.5% of the rows** (1,779 + 1,143) and every positive-mean source had n <= 105, so "the system's
expectancy is -0.312%" actually described one copy-trader path and one filter set. Publish the top sources with
their n and share *before* the headline mean, and treat any positive bucket smaller than a few hundred rows as a
lead, not a counter-example to a large negative population.

A mean also needs its zero rows counted. Of 165 FOREX rows, 40 carried `pnl_pct == 0` (`TIME_EXIT`), so the win
rate depends entirely on whether flat is in the denominator — state it, and check exit-reason composition
(`SL_HIT` / `TP_HIT` / `TIME_EXIT`) before calling a class broken.

## Publish the evidence grade beside the verdict count

"407 verified" and "38 documents meet the rubric" can both be true, and together they mislead. Measure the
overlap and put it where the verdict is read: on one corpus **31 of 407 GREEN_VERIFIED rows** carried a
rubric-grade review (one document holding verdict + run id + fenced/blockquoted excerpt) while **every** defect
row did (5/5 SILENT_FAILURE, 1/1 RED). The reassuring label rested on the weakest evidence and the alarming
ones on the strongest — the inverse of how a reader interprets a table. Bake both numbers into the verdict cell
(`<n> of <total> carry a rubric-grade review`) so the page cannot claim more evidential strength than the
corpus holds.

**Reproduce a tool's rule with the tool's own helpers, never by reimplementing it.** Hand-copying the rule gave
12, then 21, for a quantity the tool reports as 38 — because the scan covered three sub-directories, used a
hand-typed verdict vocabulary, and missed a slug-union detail. Import the module and call its
`tracked_files` / `VERDICTS` / `QUOTE` / `RUNID`; anything else is a second implementation to debug.

## Do not manufacture the evidence a metric asks for

An evidence counter is a proxy, and it is cheap to satisfy without being right. When a corpus reports
`quotes_log: 99 of 445` — documents that cite a run id versus documents that quote a line from it — the remaining
313 rows can be "fixed" in a loop: fetch each cited run's log, keep the lines containing a digit, append them as a
blockquote. That moves the number and destroys what it measures. A citation chosen to satisfy a regex rather than to
support a verdict is noise wearing a receipt, the same laundering as accepting a `_writer` field as provenance.

- **Convert rows by hand, a few per cycle, and read the run.** The excerpt must name the workflow's own effect
  (`Total: 41 picks`, `1 file changed`, `Pushed successfully on attempt 1`), and the document must state what a
  *failing* run would print instead — `Total: 0 picks`, a retry attempt > 1 with no `Pushed successfully` — or the next
  reader cannot falsify it.
- **Record the backlog as a number** in the report ("313 green rows cite a run without quoting a line") so it is a
  tracked quantity rather than an implied one.
- **Expect the counter and the human definition to disagree, and publish the disagreement.** Two documents that read
  complete to a human (verdict + run id + fenced excerpt) moved `quotes_log` 98 → 99 and left `meets_rubric` at 77.
  Do not tune documents until a regex is satisfied; say the two definitions disagree, because that gap is the next
  finding.
- **Rank each excerpt by strength and say which rank it is.** Four tiers, in order: an *artifact with a digest*
  (`SHA256 digest … f5b353e3…`, `Artifact ID 16287982003`, `Final size is 4234 bytes` — checkable after the fact by
  re-downloading it and matching the hash), a *measured side effect* (`61 uploaded,
  0 failed`, `1 file changed, 32 insertions(+)`, `Pushed successfully on attempt 1`, a URL that serves), a *completion line the
  script prints itself* (`command completed at <ts>` — proves it reached the end, not that it changed anything), and a
  *documented no-op* (`No changes to commit`, `No changes to benchmark report` — legitimately green for an idempotent
  generator). Naming the tier stops a weak citation from being dressed up as a strong one, and for the no-op tier it also
  states the thing to watch: if a deterministic generator starts committing every run, its input has gone non-deterministic.

## Tools that measure git-tracked files need staged input

A counter that enumerates `git ls-files` sees nothing until the file is staged — a new review document is
invisible across repeated `--write` runs and the number silently stays flat. Stage first, then measure, then
commit the regenerated counts in the same commit.

**`git ls-files` lists the INDEX, not the disk — so a tracked-but-missing file crashes the counter instead of being counted.**
In a working tree shared by several agents, a peer's *uncommitted* deletion (`git status` shows ` D`, not `D `) removes a file
that `ls-files` still reports; an `open()` over that list raised `FileNotFoundError` and took the whole gate down, one file out
of 3,459. Diagnose it with `git ls-files --deleted` and `git ls-tree HEAD -- <path>`: present in HEAD + absent on disk +
unstaged = a lost worktree file, not a corpus defect. `git checkout -- <path>` restores it (the deletion was never committed,
so nothing is lost), and the tool should name the missing paths in a `::warning` and measure the rest rather than dying — a
crash reports "the corpus is broken", a warning reports "these N documents were not measured".

**And the counter may be per-slug, not per-document.** Two batches of new review documents left `quotes_log` at
exactly 110 twice in a row, because the figure counts *slugs having at least one* qualifying document (a union over
`reviews/*.md`), so a second citation added to an already-counted slug moves nothing. Read the aggregation before
concluding a write failed: if the metric is per-slug, only slugs gaining their *first* qualifying document can move
it, and the honest report is "N more documents, M of them in slugs that were already counted".

**When a tool's own `basis`/note string disagrees with its code, trust the code and fix the string.** One counter
described itself as "newest … per slug" while unioning across all of them; anyone reading only the description would
mis-explain a flat number as a counting bug rather than as slug-level saturation. Correct the description in the same
change, and date the correction inside the string so the next reader knows it was checked.

**Then expect the evidence gate to fail on the decrease you just caused.** Adding a review lowers
`slugs_without_review`, and `count_reviews.py --check` treats any drop as possible loss:
`the corpus has FEWER items than the published figures: slugs_without_review recorded 19 now 18`. That failure is
correct — re-publish with `--write` and say in the commit why the figure moved. A local run of the other gates will
not catch it, because the published figure and the tree are each individually consistent.

## A step guarded by the cron string stops running when the cron changes

A schedule step is often gated on the cron expression itself:

```yaml
- name: Scan
  if: github.event.schedule == '6-59/10 * * * *'
```

The comparison is a copy of the schedule, stored in a second place. Re-stagger the minute (an anti-stampede change) and
the guard names a cron the file no longer has: the step **never matches**, the job stays green, and the only symptom is
the work not happening. Found live: a file whose `on.schedule` was `56 5,11,17,23 * * *` while its mode selector still
compared against `0 5,11,17,23 * * *`, so `mode` was always `validate` and **nine full-pipeline steps had never
run** — visible only as `permutation=skipped` on every run, and still broken at `origin/main~200`.

The same drift hides behind a variable, which a naive `github.event.schedule ==` grep misses:

```bash
CRON="${{ github.event.schedule }}"
if [ "$CRON" = "0 5,11,17,23 * * *" ]; then ...
```

- **When changing any cron, grep the whole file for the literal string** and update every copy in the same edit.
- **When reviewing, collect every quoted 5-field cron in the file and diff it against the live `on.schedule` set.**
  A reference that is not a live cron is a step that cannot fire — check both the `==` form and the
  `VAR=schedule` + `[ "$VAR" = 'cron' ]` form.
- Prefer matching a **field** over the whole string (`case "$CRON" in *"5,11,17,23"*)`) so a future minute stagger
  cannot disconnect it again.
- Absence of the step in `/jobs` reads as `skipped`, which is indistinguishable from an intentional `if:`. Do not
  assume a skipped step is by design: compare its guard against the live schedule.

## Schedule delivery is a different metric from failure

Report `delivered / expected slots` and `failures / delivered runs` **separately**, over a stated window.

Derive the expected slots from the actual cron string before calling anything dropped: a `10 */3 * * *`
schedule fires at 00:10, 03:10 … 21:10 only, so "19:10 was dropped" is a fabricated expectation. A workflow
that fires 14 of 15 slots with a median 12-minute delay is healthy; ordinary scheduling latency is not an
outage, and conflating the two invents one.

**Parse the cron with YAML comments stripped before quoting any frequency.** A live `2 */6 * * *` sat beside a
commented-out `# - cron: '*/15 * * * *'`; a regex matching `cron:` anywhere read the dead line as active and the
corpus published "96/day" for a workflow that fires 4/day plus a weekly run. Drop every line whose first
non-space character is `#`, then reconcile **three** numbers: expected runs/day from the live crons, delivered
runs from `/actions/workflows/<wf>.yml/runs` over a stated window, and whatever the page claims. Any two of the
three can agree while the third is wrong — that is how a stale frequency survives review. **Never derive a rate from one capped page.** `per_page=100` on a workflow running 151/day returns 100 runs
spanning 16 hours; reading that as "98 runs in 24h" produced a 56% delivery figure that was really the page
size. Compute the rate as `unique runs / span in days`, or paginate (up to 3 pages) until one comes back short:

```python
rate = len(set(timestamps)) / ((now - min(timestamps)).total_seconds() / 86400)
```

Measured properly, delivery is near-complete: `156.3/day` against a `176/day` ask (89%), `92.0` against `96`
(96%), and fifteen `48/day` crons at 99–104% — top-20 `897 asked / 874 delivered = 97%`. So a *large* shortfall
is a finding, ordinary jitter is not, and **frequency reduction is a proportional lever**: cutting a 48/day cron
to 12/day removes 36 runs/day at essentially full effect. Measure the ask across the whole repo before advising any cut — parse every live cron (comments stripped) and sum: one repo asked **3,619
runs/day** across 346 scheduled workflows, a quarter of it in 20 workflows. **Expand all four restricting fields, not just
minute×hour.** A `minute × hour` expansion silently treats every day-restricted cron as daily:

| cron | true | `minute×hour` only |
|---|---|---|
| `34 6 15 * *` (15th monthly) | 0.032/day | **1/day** |
| `6 9 1 * *` (1st monthly) | 0.032/day | **1/day** |
| `59 11 * * 1` (Mondays) | 0.143/day | **1/day** |

Multiply by the matching days: `dom != '*'` → × `n/31`, `dow != '*'` → × `n/7`. Measured cost of getting this wrong: an
"overdue by 2 cycles" screen flagged **214 workflows with the minute×hour expansion and 6 with the day-aware one — a 35×
overstatement**, every top hit a monthly or weekly cron being scored as daily. Assert the parser against known cases
(`34 6 15 * *` → 0.032, `59 11 * * 1` → 0.143, `7,37 * * * *` → 48) before trusting any screen built on it.

**Derive the cron from `main`, never from the corpus's own stored copy.** The stored per-slug `workflow.yml` is a snapshot, so
a cron reduction lands upstream and the snapshot keeps the old value: three workflows held at "48/day" in a published census
were live `41 */2 * * *` (12/day), `23 */2 * * *` (12/day) and `3 * * * *` (24/day) — **96 runs/day of overstatement in one
tier**, and the same snapshot also carried stale minute fields (`40,10` stored vs `31,1` live). Fetch
`raw.githubusercontent.com/<o>/<r>/main/.github/workflows/<file>` per workflow (zero quota) when the number matters, and
label anything computed from the snapshot as an **upper bound**.

- **Recompute delivery against the corrected ask.** The same census reported 677 delivered of "768 asked" = 88%; against the
  real 672 it is **100.7%**, i.e. the crons are honoured essentially perfectly (an occasional dispatch or re-run on top,
  never fewer than asked). A shortfall computed against an inflated denominator invents a capacity problem and points the
  frequency-reduction advice at the wrong workflows.

**A window that spans a deploy is two regimes — bucket by hour before quoting a rate.** A 24 h total for one workflow read
**102 schedule runs against a 56/day ask (179%)**, which looks like over-firing; the hour histogram showed yesterday evening at
**7, 7, 7, 7, 8, 7, 7** per hour under the old `6-59/10` cron and today's hours at **2–3** under the new hourly one. The 24 h
number averaged two configurations and described neither. Print runs per hour, locate the step change, and quote the
post-change rate with the hour range it covers.

## Names and crons do not tell you what a run does

"Most frequent" is not "most reducible", and the workflow's name is the weakest evidence available. Measured: a
workflow named `Deploy <dashboard>` at 48/day whose steps were `Run Live Trading Pipeline`, `Run Signal Tracker
(TP/SL validation)`, `Run Health Checks`, `Send FreshPicks`, `Push picks to Audit Trail` — 49 delivered runs in 23.7 h,
47 success. The half-hourly cadence is load-bearing there: a missed cycle is a late TP/SL fill, the same argument that
keeps a 15-minute paper book at 96/day.

- **Read the step list before proposing a cut**, then apply the test that actually decides it: does the run do
time-sensitive work (fills, marks, trackers, live state) or recompute something whose source moves slower?
- **Cross cadence with consumption, not with the name.** Repo-wide, keep only workflows where *every* written artifact
  has no reader **and** the cadence is high: measured 6 workflows totalling 52 runs/day out of 3,238 asked. There is no
  large frequency win hiding in the schedule; the waste is concentrated in a few **low-cadence** workflows whose output
  nobody reads (a weekday-daily run writing two files with no loader anywhere).
- **Say that plainly instead of trimming the busiest crons.** Cutting a 48/day tracker because 48 looks large is the same
  instrument error as quoting a page cap as a census: the number is true and the conclusion is wrong.
- **For a genuine deploy, the cadence is set by its data source**, not by its own cron — compare the two before advising
  either, and remember a deploy that runs 48×/day over unchanged files is a cost question, not an accuracy one.
- **The actionable finding for an unread producer is "wire it to a page or retire it"** — and that is the owner's call.
  Add the missing reader as a proposal, never delete a live workflow on your own judgement.

**A repo-wide run census is impossible through the API — say so instead of quoting a page cap as a census.**
`GET /repos/{o}/{r}/actions/runs?created=>=<iso>` stops at **1,000 results** no matter how you paginate, so a repo
producing more than that in a day cannot be enumerated repo-wide. The measurement that survives is per workflow
(`/actions/workflows/<file>/runs?per_page=100`, up to 3 pages, stop when a page comes back short). Combine it with
cron arithmetic for the ask, and state which of the two each figure came from.

**`total_count` is not a way around the cap — it returns a constant.** `?per_page=1`, `?event=schedule` and
`?event=schedule&created=>=<iso>` all returned the identical **2,500**, so the `event` filter is ignored and the number does
not describe the filtered set. Treat any repo-wide total above 1,000 as unavailable rather than as a measurement, and never
derive a share from it (`266 schedule runs / 2,500` is arithmetic on two unrelated numbers).

**But for detecting an incident, a bounded `created=<from>..<to>` window beats the per-workflow walk outright.** The window
query returns *every* workflow's runs together, so one narrow window characterises an event that a workflow-by-workflow
sweep would need one call per workflow to see:

```bash
# 512 runs across 352 workflows in six pages; the same event costs 352 calls by workflow
GET /repos/{o}/{r}/actions/runs?created=2026-12-09T10:40:00Z..2026-12-09T11:00:00Z&per_page=100&page=N
```

That window resolved in 6 calls: 356 `failure` / 147 `success` / 9 `cancelled`, **355 distinct workflows failing between
10:44:00 and 10:48:23**, 352 of them sharing one `head_sha` from a commit that touched **two files**. The per-workflow
walk the corpus actually ran predates the event, so **zero rows carried it** and 336 of those failing workflows still read
`GREEN_VERIFIED` with an older run underneath. Two rules follow:

- **A corpus whose collector walks workflow → latest runs is blind to anything that happens after the walk.** Add a window
  sweep over the last N hours per cycle — it is the cheapest possible burst detector — and treat "no stored run in the last
  N hours" as *not collected*, never as "did not run".
- **`failure` with `jobs: []` at scale is one service-side event, not N defects.** Everything here had an empty jobs array and
  `run_started_at == created_at` (nothing instantiated), while 147 runs in the same twenty minutes succeeded — and one of the
  "failed" workflows ran green hours later, so the burst was an instant, not a regression. Report the burst once with its
  window and sha, and never let it move a row's verdict.

**On a repo that commits every minute, the busiest jobs are push/PR micro-guards, not crons — and the lever is trigger
scope, not cadence.** A window sample (the repo-wide runs list, capped at 800 rows, which covered only **107 minutes**)
put `Conflict Marker Check` at 85 runs, `Protected Path Guard` at 52 and `CI Tests` at 40 inside those 107 minutes, while
none of the workflows the corpus called "busiest crons" appeared at all. ~361 guard runs / ~340 runner-minutes in that
window, and every guard is cheap alone (0.6–2.2 min) and expensive in aggregate.

- **Quote the window you actually read.** The page cap silently defines it; state "800 runs covering 107 minutes", never
  "800 runs in 24 h".
- **Check `concurrency` before proposing anything.** Every guard already declared `group: workflow-ref`, and most already
  carried `paths:` filters added for exactly this reason — the driver is commit volume, so cutting a cron would not touch
  a single one of these runs. Say that instead of trimming schedules.
- **The remaining lever is the trigger's `paths:` list, and it must cover every input the gate reads.** A gate running on
  **every** pull request while its verdict depends on one module and its import closure is pure waste — one such gate also
  downloaded a 26–34 MB payload per run. Scope `pull_request.paths` to the entry point, the package(s) in its import
  closure, and the workflow file itself, keep `workflow_dispatch` unfiltered, and check the repo's ruleset requires no
  status checks before making a gate skippable.

**Summarize a newest-first list with `runs[0]` or `max(created_at)`, never the loop variable.** Iterating page 1
(newest first) and assigning `last = run["created_at"]` on each pass leaves the **oldest** run of that page: one
workflow was reported as last running 32 h earlier while its newest run was 15 minutes old. The contradiction was only
visible because a 24 h count over the same window came back non-zero — if the count is non-zero, the latest must fall
inside it, so cross-check the two before publishing either.

**Then measure the contention you are about to blame.** "High frequency is harmless because the exposure is queue
contention" is an assertion until it is measured. Two cheap numbers settle it: cron-minute density (how many workflows
share the busiest literal minute) and queue delay (`run_started_at - created_at`) across the newest runs. Measured on one
repo: 364 workflows carried a literal single-minute cron, the densest minutes held 14 / 13 / 13, **zero** fired at `:00`,
and queue delay over the 25 newest runs was **median 0 s, mean 0 s, max 0 s**. Cadence cost nothing, so no frequency cut
was defensible. Three separate cost hypotheses died to measurement in this corpus (unbilled minutes on a public repo, an
empty `:00` stampede, zero queueing) — publish the zero, instead of leaving the argument standing as a plausible reason
to trim the busiest crons.

**Minutes are not money on a public repo.** The cost figures in this corpus are runner-minutes, and a public
repository's Actions minutes do not bill. Before calling a workflow expensive, convert to the harm that actually
occurs: for a public repo it is **queue contention and load on whatever the job talks to**, not spend. Measured, the
highest-volume non-scheduled workflow carried 27,837 lifetime runs but only **137 runs in 24 h at a 54 s mean
(≈124 runner-minutes/day)** across two FTP targets — high frequency, negligible cost. Reporting "27,837 runs" as a
cost finding would have been an alarm about a non-problem; the defensible recommendation is about the deploy target,
not the bill.

## Auditing the non-scheduled population ("is there harm in keeping this enabled?")

Three measurable parts, and only the third is a risk:

1. **Is it a one-off?** Classify every non-scheduled workflow by the newest run alone — active (≤ 7 d), stale (7–30 d),
   never ran (`total_count == 0`), one-off (≤ 3 runs ever). One `runs?per_page=1` call per workflow settles it: 85
   workflows cost 85 calls and 0 failures.
2. **Does it cost anything?** Applying the minutes-versus-money rule above usually answers no.
3. **Can it write, on every push, with no filter?** That is the only harm class. Read each push-triggered workflow's
   `on.push` block: with `paths:` it fires only on relevant commits; without one it fires on every commit a
   fast-pushing repo produces. Measured on one repo: **30 of 31 push-triggered workflows carried a filter, and the
   single unfiltered one was `CI` with `contents: read`** — the correct member of that set. Publish the ratio; "no
   unfiltered writer exists" is a checkable answer, not a shrug.

**Judge the transfer command inside the heredoc, not the tool that runs it.** A dispatch-only FTP probe reads as
destructive the moment `lftp` appears — measured, five of ten did, and four of those were `pwd` / `ls` / `cd` / `find -l 3`
inside a `cat > /tmp/x.script <<EOF` body, i.e. strictly read-only, while a fifth only `get`-ed a `.htaccess` to the runner.
The one that really uploaded used `curl -T ftp://…` and was gated on a `dry_run` input **defaulting to true**, with a lint
step and a credential-refusal step ahead of it. So a line-level grep of `lftp` decides nothing either way:

- Print the heredoc **bodies** beside the invocation; the capability lives there.
- **Grade the guard as well as the capability**: an upload behind `dry_run: true` + lint + credential refusal +
  `permissions: contents: read` on a self-hosted runner is a different finding from an unconditional `put … ; rm -f`.
  Say which shape you found; "can write" alone sends an owner to disable a diagnostic that cannot harm anything.

Two shapes that read as defects and are not:

- **A dispatch-only workflow with thousands of lifetime runs** is usually history from a `schedule:` that was later
  commented out, not a phantom dispatcher. Read the `on:` block **including comment lines** first, then grep the tree
  for the filename: if the only hits are a reporting tool listing the path, there is no caller and nothing is failing.
- **`event=push` on a workflow whose current `on:` has no `push`** means the trigger was removed after those runs.
  Compare the run's `head_sha`/branch against the current file before filing a trigger mismatch — and if those runs are
  `failure` with `jobs.total_count == 0`, it is the zero-job class (conflict markers on a side branch), not the
  workflow's test suite going red.

**A capped page is not a count, and neither is a page-size artifact.** This is the second instrument-produced
number in the same class as the literal `^[` escape filter above: the measuring tool, not the system, generated
the plausible figure. When a number is surprising, ask whether the tool could have produced it by construction.

**Look for an in-flight run before calling a slot DROPPED.** A slot two hours late was labelled missing at a
+90-minute cutoff, then appeared as `in_progress` — the same slot, still running. Classify DELAYED with the
measured minutes and only call DROPPED once the next slot's window has closed; a long delay is a materially
different fact from a missing run and changes what the reader should conclude about the scheduler.

**Read liveness from the job, not the run.** A run's `updated_at` can sit frozen a few seconds after
`run_started_at` while the job is executing normally, which reads as a hung run. Ask
`/actions/runs/<id>/jobs` and read `status`, `started_at`, and how many `steps` are `completed` (e.g.
`in_progress, started 20:18:56, steps_done=8/62`) before saying a run is stuck.

**Poll in short batches, not one long wait.** Sleep, then make a single status call, then return — repeat. A wait
that overruns the tool call's timeout is killed along with the session's state, so a long blocking poll loses the run
id it was tracking and the work has to be re-derived from scratch. Chunked polling survives either outcome: a
completed run, or a cell that merely ended.

## A red check on a PR may belong to the base, not the PR

A failing `actionlint` on a one-file PR flagged a workflow that PR never touched. Comparing the same file at both refs
settled it in one step:

```bash
gh api "repos/$R/contents/$PATH?ref=main"      --jq .content | base64 -d
gh api "repos/$R/contents/$PATH?ref=$HEAD_SHA" --jq .content | base64 -d
```

At `main` the keys parsed inside `env:`; at the PR head they were **step** keys, because a peer had corrected that
indentation in one of the commits that landed after the branch point. The PR simply inherited the broken copy.

- **Diff the failing file at base and at head before changing anything.** Differing content means the branch is stale, not
  that the patch is wrong.
- **Update it with `PUT /repos/{o}/{r}/pulls/{n}/update-branch`,** which requires the **full 40-char** `expected_head_sha`;
  a short sha answers `expected head sha didn't match current head ref` and reads like a permissions problem.
- **Cite the conclusion on the new head.** "Green after rebase" is the evidence that the failure was inherited; without
  that check-run the claim is an inference.

## Read a commit's outcome from `check-runs`, not from a run list

Four different reads of "did this commit get validated" return four different wrong answers. In order of
trustworthiness:

| read | what it gives you |
|---|---|
| `GET /repos/{o}/{r}/commits/{sha}/check-runs` | one row per workflow that ran for that sha: `validate:success/cancelled/failure` |
| workflow runs list, matched on `head_sha` | works, but needs paging and an exact sha match |
| `GET /actions/runs?head_sha=<sha>` | **unreliable** — returned empty for commits whose runs I had just listed |
| a small `per_page` run list, read by eye | a window, not an answer |

- **`check-runs` needs the full 40-char sha.** A short sha returns `422 {"message":"No commit found for SHA: …"}`,
  which reads like the commit was never pushed. Resolve with `git rev-parse HEAD` first.
- **`check-runs` can also come back empty for a run that was `cancelled`** — the run exists, registered no check
  run. So an empty answer is ambiguous. Fall back to paging the workflow's runs list and matching `head_sha`
  exactly, and say which read the claim rests on.
- **A 403 rate-limit body is JSON too.** `json.loads(out).get("workflow_runs", [])` turns `{"message":"API rate
  limit exceeded…"}` into an empty list, so a poll loop reports "no run found" for minutes on an exhausted quota.
  Assert the key exists and print the body when it does not; `gh api /rate_limit` is free and gives the reset time.
  Budget: 5,000 core/hour, and a session that pages run lists for several workflows will reach it.

## Cancelled is supersession, so per-commit validation is often impossible

With `concurrency: {cancel-in-progress: true}` on a repo that accepts a commit every ~15 s, **only the newest
run survives** — measured 53 cancelled of 200 (26.5%), and a dispatched validator was itself cancelled by a
peer's push within 60 s. Two consequences:

- Read `cancelled` as "no verdict", never as green and never as absent. "Never ran", "cancelled" and "failed"
  are three different facts and only one of them is a defect.
- Do not claim "this commit was validated". The honest claim is **"main's tree was validated at `<sha>`"**, shown
  with `compare/<your-sha>...<green-run-head>` reporting `ahead 0` / `identical` (a shallow clone's
  `merge-base --is-ancestor` cannot answer this).

## Prove a gate fix with the rate before and after, not with one green run

A single passing run after a change proves the change did not break that run, nothing more. When the fix targets a
gate that was failing, measure the gate:

1. Count conclusions over the last N runs (300 is enough to be stable): `success / failure / cancelled`.
2. Bucket failures by hour and by **failing step name**. Failures on the same step across *several different
   commits* is a race in the gate, not several bad commits — that attribution is the diagnosis.
3. Locate the last failing run before the fix commit, then count successes and failures after it in the same
   window. "10 consecutive successes, 0 failures since `<fix sha>`, against 3 failures in the same window before"
   is the claim; the last-failure timestamp is its boundary.

## A verdict vocabulary is a contract: an unknown token must fail the gate, not pass it

Multiple agents write verdicts, so the vocabulary drifts. A peer introduced `MASKED` for the same defect
`SILENT_FAILURE` names (green run, failed step hidden behind `| tee`), and it appeared on 2 of 458 rows. The
consistency gate's `DEFECT = {SILENT_FAILURE, RED, …}` did not contain it, so a row published `GREEN_VERIFIED`
while its review said `MASKED` would have passed the very gate built to catch that.

Treat the verdict set as a closed contract: a token the gates do not recognise is an error, not a synonym to be
discovered later. When a new token appears, add it to every set that classifies defects (`DEFECT`, quadrant
buckets, the page's filter list) in the same change that accepts it — and re-read the rows already carrying it,
because those rows were classified by a gate that could not see them.

**Gate the whole vocabulary, not only the defect tokens.** A peer invented `LONG` for a workflow running 84–200
minutes on a 720-minute cadence — not a defect synonym, a new category — and every published distribution counted it
as its own row while no gate complained. Put the allowed set in the corpus validator and fail on anything outside it,
printing the token with the allowed list; then reclassify the offending row into a real token (`COST_DEFECT` here,
because the note described duration on a fixed cadence) in the same change. A token nothing downstream can classify is
worse than a wrong verdict, because a wrong verdict is at least measured.

**Adding a token is not free, so choose remap-or-add deliberately.** The verdict distribution on the page is derived from
the data, and the bake gate fails when a verdict present in the data has no chip (`#c-v-<verdict>: missing`). So an unknown
token has two correct resolutions, and only one of them is "add it":

- **Remap** when the new word is a *subset* of an existing verdict — a removed workflow file with API 404 is intentionally
  non-running, i.e. `BY_DESIGN`. Record the original token and the reason in the row's note so the distinction is not lost.
- **Add** when the category is genuinely orthogonal, and ship the token, the validator's allowed set, the page chip and the
  distribution row in the same change. Accepting the token while leaving the page to fail just moves the red one gate later.

Either way the original peer's word survives in the note, so a future reader can tell a deliberate remap from a verdict
that was always `BY_DESIGN`.

## A missing field is not a zero, and a wrong key name is a silent zero

`cost: null` means the usage export has **no row** for that workflow — not that it never ran. Reading absence of cost
as zero runs produced a "20 workflows never ran" list that was wrong for 15 of them. The two fields answer different
questions and both are needed:

| field | question it answers |
|---|---|
| a `cost` block is present | is this workflow inside the cost/failure analysis at all? |
| `last_completed_run.at` is set | has it ever run? |

Measured on one corpus: **22 of 390 active rows carried no cost block, and 17 of those had runs** — two of them
`scheduled`, so the repo-wide minute total omitted scheduled work. Every "most expensive / highest risk" ranking is
therefore over the rows that have a cost block. State that denominator and treat the no-cost rows as an *unmeasured*
population, not an empty one; the most dangerous members are the ones holding credentials while invisible to cost.

Check field names against the schema before aggregating. `state` did not exist on these rows — the fields were
`workflow_state` (`active` / `disabled_manually` / `not_in_api`) and `final_state` (`ACTIVE_WORK` / `STABLE` /
`ONE_OFF_ARCHIVE` / `COST_ONLY`). A filter on a non-existent key matches nothing and yields a confident
"0 active", which reads as "nothing to review" rather than "wrong key".

**A field null on *every* row is a dead producer, and its fallback can carry an expiry.** One cost-adjusted field was
`None` on all 3,500 rows of a live payload. The generator did try to stamp it — through an index file the loader rejects
when it is older than a freshness bound (25 hours), and the file was 610 hours old because **no workflow rebuilt it**:
a grep over the workflow directory returned zero references to the builder. The documented remedy had been a no-op for
weeks while its own comment described the same symptom it failed to fix.

- Before concluding "this field is never computed", read the loader's freshness/validity gate and grep the workflow tree
  for whatever rebuilds its input. Zero hits means nothing maintains it.
- Rebuild the input in a scratch copy and re-run the stamping function before deciding the fix. A fresh index populated
  the field immediately, which separates "the code path is broken" from "the maintenance is missing" — the second is
  the far more common answer.
- **Then check who enforces the value you just unblocked.** The same index drove a gate whose failure mode is fail-open,
  so it had been silently disabled for the same period — and the freshly built values blocked *every* class. That is a
  product decision, not a maintenance edit: publish it as a warning (field is null on every row, gate fails open,
  refreshing would block everything) and leave the switch alone.

## A derived summary and a row ledger are different populations

One payload can carry the same quantity twice, computed different ways. Real shape: `by_asset_class[*].closed`
reported **10** for EQUITY against **801** EQUITY rows in `recent_closed`, ETF 3 vs 593, BOND 1 vs 36 — and CRYPTO the
opposite way at 5,440 vs 1,896 (0.3x).

**The direction of the ratio is the diagnosis.** A summary that were merely a filtered subset would be uniformly
smaller. A class running the other way proves the two fields are not one population differently filtered, so neither
is a subset of the other and **the row ledger, not the summary, is the evidence**.

That distinction is what makes a retraction necessary rather than optional: a "FOREX is a broken path — 55 closed,
1 win, 1.8% WR" conclusion came from the class table, while the rows showed 165 closed at 30.9% WR — a weak book, not
a pathological one. When rows and a derived summary disagree, publish the correction in the same file with the old
claim quoted, and state the real fix (per figure: which population it counts) instead of rewording the sentence.

**`ok: true` can mean "the check ran", not "the check passed".** A health artifact reported five checks, every one
carrying `ok: true`, while its own rollup said `checks_passed: 3, checks_failed: 2, any_red: true,
banner_should_show: true`. The verdict lived one level down: `data.tier` was `red` (with `data.threshold_pass:
false`) on exactly the two that failed. Read the rollup *and* the per-check tier field before either quoting a check
as clean or dismissing a banner as a false alarm — filtering on `ok` reports a fully healthy system with a warning
drawn across it, and the two readings differ only in which field was trusted.

**A health banner and the headline beside it may count different populations.** The banner scanned the DB-wide picks
table (162,725 rows; 24,066 ghost rows = 14.8%, all inside 11 cohorts) while the headline was computed from a 3,500-row
payload slice that contained **none** of those cohorts (0 rows of the offending class, 0 of the offending strategy).
Both conclusions were "do not trade", for unrelated reasons. Name the population each number counts before letting a
page-level warning speak for the number under it, or the reader cannot tell whether the banner condemns the headline
or a table they are not looking at.

## Audit a payload for self-contradiction before quoting it

A producer can publish two numbers for one quantity in the same file: `summary.total_active_picks` said **16** while
`performance.by_asset_class[*].active` summed to **218** — both rendered, neither labelled. Same class as the
closed-counts spread (15,808 / 8,917 / 3,500 / 5,511) in that same payload.

Write the check as a tool with two severities, because only one of them is the generator's fault to fix:

- **HARD (fail)** — two counts of the *same* thing disagree: `summary.total_active_picks` vs `len(picks.active)`,
  `wins + losses > closed`, `len(recent_closed) > valid_closed_picks`.
- **SOFT (report, exit 0)** — per-class population differences. Which population is canonical is the generator's
  decision; a checker that picked one would be inventing policy.

Do not wire a 29 MB live-site download into a push-triggered gate: a fetch failure would be indistinguishable from a
clean payload, which is the "cannot fail" shape. Either run it on a schedule with a tri-state outcome
(pass / fail / **unverified because the fetch failed**), or ask the producer to commit the summary blocks.

## A repair step that does not move its own metric is the defect

When a quality gate names a failing metric, read the repair path's own post-condition before proposing threshold
changes. One provenance check failed at **89.62% against a 30% cap** while the same report printed
`*_after_backfill_pct` — and post-backfill timestamp coverage was **12.4%**, with source attribution at 79.8%. A
backfill that lifts one dimension and leaves 87.6% of rows untimed is not partially working: it is the upstream
cause, and raising the cap or enforcing the gate would only lock the broken number in.

So treat the `…_after_<repair>_pct` fields as the first diagnostic, not as reassurance that a fix exists somewhere:
if the repair does not move its own metric, name the repair as the defect and the metric as its symptom.

## A counter's name is not its query — read the derivation before quoting it

`Total Scans: 133` was true and meaningless. The stats endpoint computed `COUNT(DISTINCT scan_id)` **from the winners
table**, and the writer only inserted a row when a pair cleared a score gate, so the counter counted *scans that produced
a winner*. A scan that analysed twelve pairs and emitted nothing left every "activity" field frozen — and the workflow
that ran it read as having failed to persist.

- **Find the table.** Whatever the label says, the number is a `SELECT`; read it. A counter built over a filtered table
  measures the filter, so a frozen counter means "nothing qualified", not "nothing ran".
- **Corroborate with the table that records raw activity.** The same endpoint exposed a log table holding every analysed
  scan (20 scans, 3 with a winner, latest minutes old, best score 68 against a 70 gate). That one call turned "this
  workflow is broken" into "this system is silent by design at this threshold" — a finding about the product, not the YAML.
- **An unchecked write makes `ok: true` a claim about the reply.** `$conn->query($sql)` with its return discarded (and a
  `$saved++` after it) reports success for an INSERT that failed. When a producer's success and the destination disagree,
  read the write call before theorising about the network.
- **Relabel to what is measured, then supply the honest number.** Renaming the log line
  (`Scans with >=1 winner (API total_scans)`) costs nothing and stops the next reader drawing the same wrong conclusion;
  a second read of the raw-activity endpoint gives the figure the old label implied.
- **Do not patch a metric you cannot deploy.** When the server file has no deploy path in the repo, fixing its SQL in the
  tree is unverifiable — report the two-line fix and name the missing deploy step instead of shipping a change nothing
  will run.

## A later step's `if:` is quietly `success() && …`

A retry or fallback step gated on a previous step's **outcome** never runs once that step has actually failed:

```yaml
- id: try1
  continue-on-error: true          # conclusion: success, outcome: failure
- name: retry
  if: steps.try1.outcome == 'failure'
```

With no status function named, GitHub evaluates the condition as `success() && (…)`, and the job's state is failure — so
the step is **skipped even though `outcome` really is `failure`**. Measured: a three-attempt retry ladder run on a
`continue-on-error` deploy; the second attempt executed, and both third-attempt steps (the pause and the deploy) showed
`skipped` with a condition that was true. Adding the status function made them run:

```yaml
if: failure() && steps.try1.outcome == 'failure'   # reachable after try1 failed
if: always()                                       # runs on both paths
```

- **`skipped` is not evidence the condition was false.** Before filing a guard as by-design, compare it with the
  preceding step's `outcome` in one run's `/jobs` payload.
- **A retry ladder needs a head start longer than the outage.** Two attempts a minute apart prove only that the
  condition still holds; if the underlying refusal lasted minutes, the ladder had no chance and its green tail hides
  that. Read what the failure actually was before adding attempts.
- **The masked `conclusion` misleads the review, not just the reader.** `continue-on-error` step 1 reads `success` in
  every summary that shows conclusions; the pause firing is the only structural hint that step 1 failed.

## A check-run's `details_url` ends in a *job* id, not a run id

`/commits/<sha>/check-runs` returns `details_url` shaped
`https://github.com/<o>/<r>/actions/runs/<RUN_ID>/job/<JOB_ID>`. Splitting on `/` and taking the last segment yields the
**job** id; passing it to `/actions/runs/<id>/jobs` returns a body with no `jobs` key (so a loop raises `KeyError: 'jobs'`,
which reads as "this run has no jobs" rather than "wrong id"). Parse the segment after `/runs/` and before `/job/`, or
list `/actions/runs?per_page=…` and match `head_sha` exactly.

## `queue: single` silently replaces a pending dispatch

`concurrency` has two independent knobs. `cancel-in-progress` governs the **running** run; the pending slot is governed by
`queue`, whose default is `single` — exactly one run may be pending, and a newer arrival replaces it. Measured: a manual
dispatch of a ~100-minute deploy was cancelled 26 minutes later with no failure attributed anywhere, because the scheduled
run arrived and took the slot; `cancel-in-progress: false` had been read as protecting it. When a dispatch disappears,
check the workflow's `concurrency` block and look for a newer run created minutes later. A deploy that must execute every
queued request sets `queue: max` and accepts serialization instead.

## An endpoint that replaces a nested object rejects a flat body — grep every caller, normalise in the poster

A green job can contain a **rejected write**: `post_to_api` logged `POST ingest_regime: Error — Missing market data` on
every run while the workflow reported success, because the endpoint requires `{"market": {...}, "macro": {...}}` and
rejects a flat body. One caller had been fixed individually and the defect survived, which is the point:

- **The action name is the search key.** `grep -rn "<action>" scripts/*.py` found **eight** callers of one action; one
  was already fixed and the other seven were rejected on every run. Searching for the *symptom* (the error string) finds
  one caller; searching for the *action* finds the class.
- **Fix it once in the shared poster, and merge rather than wrap.** When the endpoint *replaces* the nested object, a
  bare wrap of `{transfer_entropy: 0.42}` blanks every field the caller did not send (`hurst`, `composite_score`,
  `strategy_toggles`). Read the current document first, merge the caller's fields into it, then post.
- **Route scalars that belong elsewhere explicitly** — a VIX level goes under `macro`, not `market`, or a blanket wrap
  files it in the wrong object.
- **Warn and name the caller** whenever the normaliser fires, so flat callers stay visible instead of being silently
  papered over, and the warning is the reminder to fix them at the source.
- Verify with stubbed transport, four cases: flat payload merges and preserves existing fields; already-nested passes
  through byte-identical; the read step failing still posts a valid bare wrap; an unrelated action is untouched.

## Git history and committed output are two more windows

Three boundaries that each turned a true number into a false conclusion in one pass. All three are the same shape as the page
cap above: the instrument defined the population.

**A shallow clone makes every `git log` / `git rev-list` figure a window count.** Print
`git rev-parse --is-shallow-repository` and `git rev-list --count origin/main` before quoting any history number, and compare
the count with the repository's stated commit total — a working copy showed **937 of 382,329**. Consequences:

- "16 commits touching this file" means 16 *in the visible window*; label it that way or unshallow first.
- A "first commit date" taken from the boundary is the boundary, not the origin — never conclude provenance from it
  ("this cron value never existed in the file's history" was unsupported for exactly this reason).
- Tree reads are unaffected: `cat-file -s origin/main:<path>`, `git grep … origin/main`, blob SHAs, and a stored-snapshot
  comparison all describe the current tree. Counts restricted to *today* also hold, because today's commits are inside the
  window.
- **Do not unshallow a clone you share with other agents.** A `--deepen` on a 380k-commit repo exceeds a tool call's timeout,
  is killed mid-pack, and leaves a `.git/shallow.lock` behind — after which every later `fetch` in that tree fails with
  `Unable to create '…/shallow.lock': File exists`. Before removing any lock, check whether a **git process** holds it
  (`tasklist /FI "IMAGENAME eq git.exe"` on Windows, `ps` elsewhere): a held lock is not a stale one, and deleting it can
  corrupt a peer's in-flight fetch. The clone stays shallow, so keep labelling its figures as window counts and take lifetime
  numbers from the paginated commits API instead — the measurement does not require owning the working copy.

**A per-file `git log -1 -- <path>` on a shallow clone returns the boundary commit for every file it did not see change.**
Every row then gets the *same* last-change date, so a "did this file change after run N?" check reports the whole corpus as
stale — measured, 243 rows stale / **0** fresh with every file stamped the identical timestamp of one commit. Three false
conclusions follow from the same boundary, and each has a recognisable shape:

- `git show --name-only <boundary-sha>` lists the **whole tree**, because with no visible parent every path reads as added — it
  looks like one mass commit touching tens of thousands of files.
- `git log -1 --format=%P <boundary-sha>` is **empty**, so `git ls-tree <sha>^` has no parent to read and answers "0 files in
  that directory", which reads as "the tree was emptied and re-added".
- **Three unrelated files returning the same commit and the same timestamp is the tell.** Real edit history never does that;
  when you see it, stop and check `rev-parse --is-shallow-repository` before theorising about how the repo is written.

If the change you are looking for sits below the boundary, the file's last modification is **unknowable from the clone** — say
that, and take the date per path from the contents API instead of from `log`. A tool built on this must **refuse a shallow
clone** (`.git/shallow`, plus `rev-parse --is-shallow-repository`) and exit non-zero rather than stamp a plausible date on every
row; if it proceeds anyway, it must store boundary hits as null, never as a date. **Speed that is too good is a measurement:**
sub-second per-file history lookups on a repo the API describes as hundreds of thousands of commits means the history is a few
dozen commits deep, not that the query is efficient.

**Get a lifetime count from the commits API, not from the clone.** `GET /repos/{o}/{r}/commits?path=<p>&per_page=1` returns a
`Link` header carrying **only `rel="next"`** — there is no `rel="last"`, so a one-request commit count is impossible and any
parser looking for it silently falls back to `1`. Paginate instead: request `per_page=100` pages until one returns short and
sum the lengths, stopping at a stated cap (8 pages = 800) and publishing `>800` rather than a fabricated number. The error this
prevents is orders of magnitude, not rounding: a file written up as having **1 commit total** had **>800**, and a second
described as "the pattern started today" had >800 lifetime commits with today merely where the shallow window begins. Whenever
a lifetime claim matters, either unshallow or use the paginated API — never the clone's log.

**Commit-cadence ranking, `.gitignore`-plus-`git add -f` bloat and "a state file with no external reader" each have their own
rules in `references/static-rule-false-positives.md` — apply those before ranking or judging any artifact.** The one addition
here is that the three reads must come from the **same** population: `git cat-file -s origin/main:<path>` is the current tree,
`git rev-list --count` is lifetime, `git log --since=<iso>` is the window. Quoting a lifetime size against a window count
produces a rate for a file that never had that shape.

**Derive the workflow → file → reader chain mechanically instead of by hand.** Per row: parse `git add` tokens ending in data
extensions (skip glob patterns), verify each with `cat-file -s origin/main:<path>`, then count readers with one
`git grep -l <basename> origin/main -- '*.py' '*.php' '*.js'`. Over 447 workflows that is under a minute, versus 23 of 460
rows hand-written. Two rules make it honest:

- Write the derived chain to a **separate key** from the curated field and use your own vocabulary
  (`wired` / `writer_only` / `uncommitted` / `none`). A grep must never overwrite a verdict that came from reading the code,
  and a mechanical state label is not the curated one (`orphaned`, `empty-producer`, `partial-api`).
- **`none` means "no output committed to git", not "produces nothing".** Much of a repo like this writes to MySQL or a PHP
  endpoint the tool cannot see, so the derived states are a work queue for a human or a browser check — `writer_only` and
  `uncommitted` are the rows worth opening, and each still needs the script read that the section above describes.
- **Reader counts are by basename and inflate.** A file called `active_picks.json` inherits all ~400 references of the
  canonical one; store per-path detail alongside the total and quote high counts as "a file with that name is widely read".

**Read a cron from the file, never from a report — including your own.** Twenty documents in one corpus described a workflow
as 3-hourly while the live file carried a single `10 */4 * * *`; some were historical and true when written, but every figure
quoted from them that day was wrong. Before restating a cadence, `git show origin/main:.github/workflows/<f>.yml` and read
`on.schedule`.

## A boolean's name is not its meaning — read the tagger and the renderer

`_gate_passed: false` on a row the page *displays* reads as a leak: the payload says the row failed admission, yet it is
visible. Measured on a live dashboard, 4 of 17 visible active rows carried it — and the correct reading was the opposite of a
defect. Each also carried `_below_gate: true` and `_visibility_floor: "per_class"`, written by
`_apply_per_class_visibility_floor`, whose stated purpose is to keep an asset class from rendering empty (floor: 2 per class).
The served page already drew an amber **BELOW GATE** badge for those rows, naming that floor and saying the pick did not pass
the gate.

- **Trace the field to its writer before calling it a contradiction.** The producer's function name and docstring say what a
tag means; a boolean called `passed` may record "not admitted", not "not displayed".
- **Fetch the rendered page and grep it for the field.** A badge, tooltip or column in the HTML settles in one request what the
  payload cannot — `below_gate` and `BELOW GATE` were in the served page while nothing in the payload said they would be.
- **When the display is honest, file the documentation.** A README claiming picks are "filtered by `passes_active_gate` before
  display" while omitting the floor is what makes a legitimate row look like a leak: correct the sentence that asserts the
  stronger claim, and keep the measured ratio with its date (`4 of 17 visible rows are below-gate by design`). A published
  "leak" that turns out to be a documented floor has to be retracted in place, not quietly dropped.

**Multiply a per-run volume by the file's real cadence before extrapolating.** 157 MB/run read as "~4.7 GB/month" assumes one
run a day; the same file's `5 */3 * * *` makes it **~1.26 GB/day, ~38 GB/month**. Take the cron from the same file you took the
volume from and multiply — a per-run figure with an assumed cadence is wrong by the ratio of the two, and the error always lands
in the direction that makes the finding look smaller.

## A secret census has its own instrument

Counting `secrets.X` references across a workflow tree is the same class of measurement, and the loose regex
inflates it in a way that is invisible in the output:

- **Match the expression, not the token.** `\$\{\{\s*secrets\.NAME\s*\}\}`, comment lines skipped,
  `GITHUB_TOKEN` excluded. A bare `secrets\.[A-Za-z_]\w*` also matches file paths — `tools/check_literal_secrets.py`
  registers as a secret named **`py`** with 4 sites, so a census reports 151 names / 1406 sites where the strict
  form gives 128 / 746 on the same tree. Identical tree, 12% more names from one filename.
- **Compare distinct names against the store, and read the store's own count.**
  `gh api repos/O/R/actions/secrets --jq .total_count` returning **99** means one free slot, not "at the 100-secret
  cap" — a different finding with a different remedy, and the difference is the whole recommendation.
- **Report names and sites separately.** With 74 absent names across 111 sites, pruning references moves one number
  and not the other; a single "N missing secrets" figure invites the reader to infer the wrong work.
- **Quote the commit you counted.** Two censuses hours apart on the same repo disagree by design (references are
  pruned and added continuously), so a disagreement between two agents is usually two shas, not two methods. State
  which one you counted before arguing about whose number is right.
