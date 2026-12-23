---
name: ci-throughput-and-blind-gates
description: Use when CI may be too slow or blind to gate a busy repo.
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [windows, macos, linux]
metadata:
  hermes:
    tags: [github, actions, ci, throughput, audit, gates]
    category: software-development
    related_skills: [github-actions-triage, github-actions-log-access]
---

# CI throughput and blind gates

Topic depth: `references/` (linked files; incl. pr-check-cost-profiling, cost-accounting, gate-design-and-verification, trigger-visibility-and-cancellation).

## A run with no jobs is queued, not hung

Read `.../runs/{id}/jobs` first. Zero jobs + `pending` = queued behind its concurrency group. Zero jobs +
`completed` = never executed (parse error or dropped at the queue): no log, **not** a failure — check the file at
the run's head sha.
Jobs that exist but whose `started_at` is far behind `created_at`, with a `runner_name` set, waited on runner
capacity; that is starvation, not a stuck workflow. Measure the delay in the report; a 50-minute wait on a
nine-minute suite is the finding.

`cancel-in-progress: false` + `queue: max` is a deliberate trade (no lost verdicts, unbounded staleness), so
do not flip it to `true` blind — that restores the cancellation rate it was chosen to kill. Instead cancel
every pending run per ref except the newest (`POST /actions/runs/{id}/cancel`) to drain the backlog, and
propose a cron janitor for it, or move the full suite to PRs plus a nightly default-branch run.

## When to use

- CI "passes" on a repo that commits faster than a run completes, so the green cannot be gating anything.
- A scheduled or quarantined test suite may be executing zero tests while reporting success.
- A deployed page or artifact is claimed live — verify with a duty cycle, not a green deploy job.
- A gate exists in two ports, or a status loop may let an input skip the classifier.
- A workflow's reruns sit `pending` for tens of minutes while its scheduled siblings complete on the same commit — that is a serialized concurrency group, not a runner outage. Check `concurrency:` for `cancel-in-progress: false` with one group per ref: every code push then queues behind a full suite on a storm-commit repo and the gate's newest verdict is always hours stale. Detection: several `pending` runs on the same ref with the same commit cohort green elsewhere. Fix: either `cancel-in-progress: true` (latest commit wins; a stale verdict gates nothing) or move the heavy suite to `pull_request` + a nightly `schedule` and keep a smoke subset on push. Acceptance, plus the two follow-ons the flip forces: `references/ci-tests-latest-commit-wins.md`.
- You are about to report a CI or site defect and need to know whether prior art in `reports/` already covers it.

Decide with arithmetic first, then inspect. Every rule below is a measurement, not a suspicion — state the
number that proves it.

## 1. The yardstick: commits per CI-run-duration

`commits_per_hour × run_duration_hours`. Above **1.0** the triggered suite cannot gate — the tree is
history by the time the run ends. Measured case: 600 commits/24 h, 128/h peak (0.5 min apart, 68.5 %
from `github-actions[bot]`), `ci-tests` 8.3 min → **~16 commits per run**. Corollary: of 100 timed
runs, all 28 that queued >1 min failed vs 19 % for immediate starts — queue wait predicted the
verdict better than anything in the run. Read that wait per run as `run_started_at − created_at`; a fresh
sample reproduced the direction (three runs queued 64.2 / 50.2 / 5.0 min → all three failed; zero-queue
runs went 6 success / 4 failure / 1 cancelled).

When the ratio exceeds 1, stop calling the triggered suite a gate; gate nightly against a frozen tip.

**A `paths:` filter moves the denominator — state it before calling the ratio a gate defect.** The ratio
above counts *every* commit, but a workflow that triggers only on code paths only has to cover the
commits touching those paths. Measured: ~34 commits landed per suite run while the suite fired four
times in two hours, and most of those commits were never in scope. Compute over commits that match the
filter, or label the number as repo churn rather than proof the gate is stale.

## 2. Count-based scans collapse on high-volume streams

`per_page=100 × 4 pages` reads as "400 runs" but at 240–400 runs/hour it is a **1.66-hour window**, so
a 30/90-minute threshold is unreachable by construction (a 90-min bucket can only fire for runs
created in the first 9 minutes). `queued_stuck: []` under those settings is the expected output.

Scan by `created_at` (`since=T-24h`); assert `window ≥ 3 × largest threshold`; print span and rate.

**When the tool already holds the right query, a report that uses the wrong one is the defect.** A queue
report printed `Queued stuck >30m: 0` twice in the same run where its own reaper logged `stale>30m=2` and
a dry run listed **4** — because the audit path counted from the recency scan while the reaper used a
status-scoped loader, and the file's own docstring said the recency scan is *"precisely how a silent
multi-day starvation hides"*. Two numbers for one condition inside one artifact is the signature: find
which source each number came from, then make the report read the source the docstring recommends. A
committed report is what a human reads; a correct reaper behind a wrong report is a blind gate with good
internals. The fix is not a bigger page window (that only moves the horizon): compute the stuck set **once**
from the enforcement path's loader and selection function, publish that same list, and have the reaper reuse
it — the two numbers then cannot diverge. Two supporting rules: the report must split a permanently-true
count into its causes (`orphaned` non-cancellable vs cancellable) so an old known defect is not read as a
new regression, and a failed status listing must exit non-zero with `status_loader_ok: false` rather than
publish `0`. Pin it with a fixture whose age is outside the recency window and show it fails the old tool.

## 3. Cancelled ≠ failed; zero jobs is its own class

Filter `conclusion == "cancelled"`, then require `len(jobs) == 0` to find runs that tested **nothing**.
Measured: 10 of 100 `main` runs, each superseded by the next push within 0.1–10.2 min — despite the
workflow declaring `cancel-in-progress` only for pull requests and its own comment claiming main
runs "queue and are allowed to finish". The declaration is not the behaviour; compare both.

## 4. Rank by "failing AND cannot notify"

Cumulative failure counts are dominated by historical run-storms from triggers that no longer exist,
and say nothing about whether anyone would learn. Grep each failing workflow's YAML for any
notification step (mail, slack, discord, webhook, create-issue, telegram). Measured: six of the seven
most-failing workflows had none, four of them scheduled. Also split *failing* from *failing now*:
44 cumulative failures followed by 40/40 green runs.

## 5. Failure logs often carry no diagnosis

Sample one failing run per workflow. Measured over 10: **5 had no message beyond `##[error]Process
completed with exit code N`**; 2 were push races (`failed to push some refs`, one burning a 600 s
retry budget); 1 real data failure; 1 assertion; 1 a 2.36 MB log with the cause buried. A 37-byte
failed log is a defect in itself. Ask for one `::error::` line naming the reason per failing step.

**A retry backoff shorter than the committer cadence loses every attempt by construction.** A push race
retried at 6 s and 10 s against a repo whose own bots commit every 15–20 s re-fetches, re-merges and loses
again — three attempts, then `All push attempts failed — another workflow likely has the lock`, with the
payload build, the gate and the deploy **41 of 58 steps skipped**. Compare the delay to the measured commit
interval before calling a race flaky, and make the fix `delay > cadence` with jitter (15 s / 45 s / 120 s ±30 %)
or a branch-then-fast-forward single writer — not more attempts at the same delay. A race that costs a
45-minute pipeline everything is not a flake, even at 1 in 15 runs.

**A hand-rolled gate script is invisible to pytest-summary triage.** A checker that prints `PASS`/`FAIL`
per case and exits 1 emits **no** `FAILED tests/...` line, so a grep for failing test ids classifies the
run as "failed for no reason" — and the failure was in fact a named, actionable case. Read the ~20 lines
above `##[error]` before concluding anything, then make the script greppable (convert it to a real test
module, or emit `FAILED <script>::<case>`). Measured: six failing runs whose 226 KB logs looked green
became one sentence — *"no PBO artifact caps CANDIDATE at OBSERVE — FAIL"* — once read from the right offset.

**A merge failure class is a git-config question, not a scheduling question — name it before tuning retries.**
When split counters separate true push collisions from merge failures (`push_collisions` vs
`merge_failure_causes`), read the merge class: a first-attempt `fatal: could not fetch <sha> from promisor
remote` / `upload-pack: not our ref <sha>` means a partial-clone (`filter: blob:none`) lazy fetch raced
origin/main advancing mid-merge — retrying pays a full backoff interval and burns an attempt that exists
for real ref-lock races. Do not pay it; re-negotiate once before the merge loop with
`git fetch --refetch --filter=blob:none origin main` (fetches commits+trees, not blobs — ~0.4 s even on a
cold reproduction, versus the backoff). Keep the class visible in the run summary so the change is provable
from the run page alone. Local reproduction recipe (real server required — file:// ignores `--filter`):
`references/promisor-partial-clone-repro.md`.

## 6. Coverage of the code that decides the verdict

Read the coverage table from the green run's own log, not a badge. Measured: the promotion gate
carried **13 %** coverage with its decision lines in the uncovered range; the artifact builder feeding
it **0 %**; three of four gate modules 0 %. That is evidence about the tests, not about the gate.

**A hand-listed coverage set is the same blind gate, and widening it pays immediately.** A syntax check
running `compileall` over three named directories covered **2,540 of 6,167** tracked `.py` files (41.2 %);
replacing it with `git ls-files -s -z -- '*.py'` plus an explicit, commented exclusion list covered
**6,161 / 6,163 (99.97 %)** — and found **two files that do not compile** on the interpreter the lint job
pins. Prefer a computed file list to a hand-written one, print `compiled/total` in the log *and* the job
summary, and expect the first widened run to be red: that red is the coverage you were missing.

**Prove the widened gate reaches the new area by planting a defect there — and announce the probe.** A larger
`compiled/total` shows a bigger list, not that the gate *reaches* the tree you added. Plant a deliberately
broken file in exactly that tree, confirm the red run names that file, then delete it in the next commit:
measured, a probe in an `incubator/` tree (690 files, entirely uncovered before) produced
`SYNTAX ERROR incubator/_ci_syntax_probe.py` and a one-file delta (`compiled 6163/6164`), then `6163/6163`
green after removal. Two obligations keep the proof honest — the commit subject states the intent
(`test(ci): plant a deliberately broken file in <tree> to prove the widened gate goes red`) so a red `main`
is not read as a regression, and the probe is removed in the very next commit, because a probe left behind
is a permanently red gate that silently overwrites the fix you just verified.

**Expect the newly covered files to be corrupt, not merely unformatted, and repair rather than exclude.**
First widened pass over 6,169 tracked `.py` files (12 never parsed by anything) found: a whole file
HTML-escaped (`&#10;`/`&#39;`), a test with tool-call junk appended after `asyncio.run(main())`
(`</content>`, `<parameter name="filePath">`), a real newline left inside a printed string so one
`print(` split into two lines, a block copy-pasted at column 0 inside a function (module-level `return`),
four stray `]` in comparisons, an unclosed trailing docstring, and one 1.7 KB file named with
box-drawing characters holding an ASCII table. Each is a mechanical repair; an exclusion list would
have hidden exactly the class the gate exists to catch. Delete a file only when its content is not code.

**A checklist that enumerates its own subjects is a blind gate — derive the set from a source of truth.**
When a suite "tests the scripts it happens to enumerate" (a hand-written list of functions or a `main()`
tuple), a script added tomorrow inherits the blind spot until someone notices it is missing. Derive the
covered set from the live registry that defines the estate — e.g. the cron `jobs.json` for scheduled
scripts, `git ls-files` for tracked code — and fail by name on any scheduled member with neither a
contract test nor a clocked allowlist entry. The allowlist entries must carry an expiry so deferred work
fails on its clock (an entry that never expires is the same as a hand-maintained list); expired entries
fail like absent tests. Report deployed-but-never-scheduled members separately as dead weight rather than
as failing coverage, and print counts plus the names added so growth is visible. The same "derive, don't
enumerate" rule applies to any gate whose completeness claim is about a set (watchdogs, guards, pages): a
list that is hand-maintained is the defect, not the implementation.

**A `git rev-parse HEAD~1` fallback silently disables a changed-files gate on a shallow clone.**
On a depth-1 checkout `git rev-parse HEAD~1` prints `HEAD~1` on stdout before exiting 128, so
`$(git rev-parse HEAD~1 || git rev-parse HEAD)` yields a **two-line** base; `git diff "$base" HEAD`
then fails, the step reports "no Python files changed", and ruff never runs — on every
`workflow_dispatch`. Use `git rev-parse --verify --quiet 'HEAD~1^{commit}'`, and prove it by reading
the base the log prints (it was the literal string `HEAD~1` plus a sha on the dispatch runs).

**A compile gate can pass locally and fail in CI on a language-version floor, and `ast.feature_version`
will not reproduce it.** Same-quote reuse inside an f-string (`f'{d['k']}'`, `f'{event.get('id')}'`) is
legal only from **Python 3.12** (PEP 701), so a 3.11 lint job rejects files that a 3.14 dev host compiles
clean — which is why nobody sees them. `ast.parse(..., feature_version=(3,11))` accepts both, because the
f-string quoting rules live in the **tokenizer** and are not gated by `feature_version`; do not use it as
the proof. Either rewrite with mixed quotes (safe under every version) or raise the job and declare the
floor everywhere those scripts run. Do not add the two files to an exclusion list — they are the evidence
the widened gate works.

**A test whose subject files are absent from its runner's `paths:` filter can never fire on the edits it
polices — and a test listed under a workflow's `paths:` but never executed by it is theatre.** When a test
asserts an invariant over non-Python files (`.github/workflows/**`, `docs/**`, `scripts/**`, JSON/CSV
artifacts, HTML templates), find which workflow(s) actually EXECUTE it (grep the workflow tree for a pytest/
playwright invocation naming the test — a `paths:` mention or a `grep pytest` return of 0 is not execution),
then intersect the test's subject paths with that workflow's `paths:` globs. If the subject is absent from
the filter, the very edit that breaks the invariant (e.g. adding `concurrency.queue` to a workflow while the
exemption test reads `.github/workflows/**`) triggers a different job or nothing at all, and the gate is red
only when an unrelated file in the filter list changes. Fix by adding the subject glob to the executing
workflow's `paths:` (or moving the run into the workflow those edits do trigger). The mirror-image check is
just as real: a test named in `paths:` but never executed by that workflow makes the workflow re-run and
changes no verdict. Audit the handful of tests asserting over non-Python subjects, not the whole suite.

**An unreachable coverage floor reddens every branch while zero tests fail — read the pytest summary before the exit code.** A gating step that ends `##[error]Process completed with exit code 1` right after its own line `9958 passed, 67 skipped, 2 xfailed` is not a test failure; grep the log for `Coverage failure`, `Required test coverage of N% not reached`, and the `TOTAL` row. Measured: `--cov-fail-under=10` against a measured **8.22%** (446656 stmts / 409947 missed) reddened 26 of 80 recent failures across *every* branch, including `main`, with 0 failing tests in each run — a floor set above reality is a permanently red gate that hides every real verdict behind it. Prove it is the floor by reading two independent runs reporting the same percentage (two runs, same 8.22 %), then choose: lower the floor to the measured value, or move `--cov-fail-under` into a non-gating coverage job and keep the tests gating. Never "fix" it by excluding modules from `--cov` to inflate the number — that is the same blind gate with a better badge.

**Before blaming the tests, confirm the suite's own pass/fail counts are in the log at all.** A step that dies in argument parsing, dependency install, or coverage reporting never prints `N passed`; absence of that line means the failure is upstream of the suite, and a `FAILED tests/...` grep returning nothing is evidence of *that*, not of flaky tests.

## 7. Quarantine lists can hide what they claim to watch

A workflow that deselects N tests, then runs a "non-blocking visibility" pass over the same ids, can
execute **zero**: if the suite is payload-gated (module-level `pytest.skip` because a gitignored data
file is always absent in CI), the ids are uncollectable, the runnable list is empty, and the step
exits 0 after printing notices. Measured: 87 deselected, 73 listed, 70 uncollectable, **0 executed**,
no warning emitted. Print the executed count; raise the empty case to a warning.

## 8. Check prior art inside the repo before filing

Big repos accumulate `reports/GHA_*.md`. Two push-race findings from an earlier pass were already
fixed (missing `--autostash`; a cron-gated step whose cron did not exist), so the residual failures
were *post-fix*. Read the reports directory, then verify the fix by reading the file today (grep the
flag, the cron) instead of trusting the report's date.

Corollary: when a retry helper grows to hundreds of lines citing many run ids and a dozen commits in
a week, treat its **size** as the metric. That is a mitigation stack around a throughput problem, and
only the throughput fix shortens it.

## 9. A gate duplicated across ports drifts — count the keys, not the files

When the same rule exists as JS + one or more Python ports, a parity workflow can be green while one
copy silently applies a different rule. Do not read the parity job's verdict; compare the inputs each
implementation consumes. Grep every implementation for the class/threshold keys it reads and diff the
sets:

- canonical JS read **7** per-class floors; port A read 7; port B read **3** and fell through to a
generic fallback for the other four classes — a **+20 point** stricter floor on one class, invisible in
any verdict comparison because the affected rows carried no value for that field.
- The parity workflow's `paths:` filter named only port A, so port B's copy was never compared by it even
though a second workflow checked it on a different schedule.
- A test suite existing for port B proves nothing: 24 tests, and the string for the drifted gate appeared
**zero** times. Verify coverage of the specific gate by symbol, not by file existence.

Also check for a self-disabling default: `params.get("floorKey", 0) or 0` turns the gate OFF when the
config key is missing, and a suite that pins params to a fixture "regardless of live config" can never
notice. Keep one assertion that the live config still declares each key, and make a missing key raise
rather than disable.

**A committed parity baseline is payload-scoped, so 0 divergences proves nothing on its own.** Parity
workflows diff the two ports over an *input sample* (e.g. the last 3,500 closed picks) and commit the
resulting count. That count is valid only for the rows it ran on: the sample rotates, and a lane that
read `0` can read dozens the next day with the same code. Re-measure against the **current** input
before declaring a drift closed, and isolate causes by flipping **one** parameter at a time — with a
multi-key drift, patching one key moves the count without reaching zero, and only a single-value edit
applied against the same input proves which key owns the residual.

**A test named "no artifact" must not reach the loader's default path.** `apply(..., artifact=None)`
typically means "load the default one", and once the repo ships that file the case silently asserts
against real data and flips pass/fail as the file changes. Make it hermetic — stub the loader
(`load_valid = lambda *a, **k: (None, [reason])`, restored in `finally`) or point the documented path
override (e.g. `PBO_CSCV_PATH`) at a temp path that cannot exist. A test that passes because the
committed artifact happened to be invalid is not coverage.

**A gate implemented as a parser over the submitter's own text is opt-in, not a control.** Some gates do
not evaluate a rule; they evaluate whether the submitter *wrote* the rule. Measured: the concentration and
tail-loss controls read `PF < X after dropping the largest Y%` out of each row's `falsifier` string, so a
row that simply omits the sentence is never tested for concentration — **1 of 223 rows carried the clause,
leaving 222 outside the only tail control the system had**, including every promoted row. For each gate ask
*what makes it run* and count the population it actually covers; a control whose trigger is the subject's
wording is self-attestation. Fix by computing the statistic for every row against a default threshold and
keeping the submitter's clause as an override with its own X and Y — then price the default before proposing
it (a 0.75 ratio flagged 68 rows and demoted **0 of 21** promoted ones, which is what made the ask cheap).

## 10. An early exit above the classifier makes every gate optional

Audit a status/verdict loop for `continue` or `return` statements that appear **before** the first
assignment to the verdict. Each one is a row that never gets classified and keeps whatever status it
shipped with. Measured: two exits — `except MissingCostError: … continue` and `if not nets: … continue` —
sat above **all eight** status transitions, so a row that simply omitted a declared cost skipped the
promotion ladder, both data-integrity gates and the statistical demotion in one move. The submitter
controls whether that exception is raised; that makes the gate an opt-out, not a gate.

Run `scripts/check_gate_bypass.py <module>` — AST-based, two checks: ordering inside the named
function, and `except <Name>Error: … continue` inside any status-assigning function. Measured
precision: the ordering rule is 1-in-129 sites module-wide (usable only when scoped to the function
that owns the ladder), while the named-error rule fires **once** in 178 functions and lands on the real
bypass. Prefer the narrow rule module-wide and the ordering rule scoped.

**Scope the scan by signature before trusting its count.** Walk every function that assigns any
`<var>["status"]`, then split by what the function *receives*: a function whose argument is a **single row**
(`def recompute_status_from_ledger(r)`) abandons that row when it returns early, so its exits are real; a
function taking a **list** (`def apply_forward_evidence(rows)`) usually returns because there is no work yet
— missing artifact, unreadable ledger file — which is benign. Measured: 12 functions / 45 exits module-wide,
but the entire real class was **2 single-row classifiers** (`reclassify_from_trades` 3,
`recompute_status_from_ledger` 2) while the top offenders (`apply_forward_evidence` 10,
`apply_measured_ledgers` 6) were all list-level early returns; the honest report was "2 real, 39 a review
list", not "45 defects". Do not key the scan on the variable name either: the same module wrote `s["status"]`
in one classifier and `r["status"]` in another, so a scan hardcoded to `s` silently missed the second
function entirely. Confirm the fix the same way you found it — apply the PR's hunk to a copy of the tip and
re-run the scoped scan (2 → 0), since a PR title can name a function it does not fully clear.

Fix by reordering (run the gates before the precondition) and by turning a missing declaration into an
explicit status instead of a `continue` — never by loosening the test that caught it.

**Prove the ordering with relative line numbers at two refs, not with a description.** Fetch the module
at the commit before the suspected change and at the current tip, extract the body of the one function
that owns the ladder (from `def <name>` to the next top-level `def`), and record the relative offset of
each marker: the precondition call, the `except …: continue`, the gate invocation, the status assignment.
Report both sides, e.g. `before: gate 386 / assign 398 / no restate call` vs `after: restate 92 /
except 94 / gate 409 / assign 421`. A ≈315-line gap between the bypass and the gate is a fact a reviewer
can check; "the precondition was added above the gate" is an assertion they have to trust.

## 11. Ship a register, not a comment archive

A long audit produces one comment per iteration; nobody acts on an archive. Consolidate into a single
register with one row per finding: `id | severity | status | finding | fix | size (S/M)`.

- **Status taxonomy that does the work:** `LIVE` (changes today's output), `LATENT` (real defect in the
  code path, no live flip yet — say what would trip it), `STRUCTURAL` (throughput/economics), `FIXED`.
- **Re-verify at consolidation time, do not copy forward.** Run the cheap check again against the current
  tip — a defect can be fixed between iterations, and a register that repeats a stale entry teaches readers
  to skim it. State which rows were re-measured this pass.
- **Keep FIXED rows in the register.** They stop the next reader from re-filing a defect that was already
  closed, and they distinguish "this repo never fixes anything" from "this repo fixed two of mine".
- **Order by (blocking × fix size), not by discovery order.** Two blockers sharing one edit belong on one
  line; a one-line fix outranks a structural finding it does not depend on.

**A register that never lands is only another archive — publish a merge order beside it.** In a repo that
commits faster than it reviews, branches pile up and two of them touching the same files make each other
stale. Before recommending any merge, intersect each open PR's file set with the **merged tip** and with
every other open PR: measured, a 59-file and a 42-file branch shared **39 files**, and the 59-file one also
carried 19 hunks already on the tip — either merge order as-is yields a conflict and a second rebase. Order
zero-overlap first, cut the duplicate down to the files the other does not touch, and state when a repo's
per-PR gate is red for **pre-existing** reasons so the red is not read as a rejection. The queue length with
zero merges is itself a finding: verified work accumulating faster than it lands. See
`references/merge-queue-triage.md`.

**An all-green backlog is a merge-sequencing finding, not a success.** When zero open PRs carry a red check, stop
reporting CI health and report merge order instead: measured, 13 open PRs / 0 red checks / **48 files** touched by
≥2 PRs. Lead with that arithmetic; "everything is green" is what makes a sequencing report urgent rather than
reassuring. `mergeable: UNKNOWN` on most rows is GitHub computing laziness, not evidence of a conflict — say so
instead of listing it as a blocker.

**Overlap is not duplication until you read the base sha.** A child PR stacked on another has `base.sha` equal to the
parent's `head.sha`, so every file the parent touched shows as "shared" by inheritance. Thirteen PRs that read as four
duplicate pairs were **3 stacks plus 7 roots**; publishing the duplicate reading was wrong and had to be retracted.
Read `base.sha`/`head.sha` for every PR first — only a pair with *different* bases can be a duplicate.

**Decide supersession by resulting values, not by "merges clean".** Compare the config key's value at `main`, at each
head, and count files that still differ. Measured: the branch that conflicted still carried 46 of its 59 files' worth
of unlanded change while the clean branch covered 39 of those, so closing it would have dropped 7 files. "Merge clean"
proves applicability, never containment.

**Measure conflicts with a real merge, not file intersection.** `git merge-tree --write-tree --name-only <main> <head>`
runs the three-way merge in memory and exits 1 listing conflicted paths (git ≥ 2.38, no worktree needed). **Parse the
path block, not the line count**: even with `--name-only` the command writes its `Auto-merging <file>` and
`CONFLICT (content): Merge conflict in <file>` notices to stdout beside the paths, so counting stdout lines reported
**57** conflicted files for a branch that had **19**. Skip the tree-OID first line, drop lines beginning `Auto-merging` /
`CONFLICT` / `warning:` / `error:`, then dedupe. Fetch each
head as a single ref — `git fetch origin refs/pull/<n>/head:refs/remotes/pr/<n>` — because a wildcard
`+refs/pull/*/head` fetch times out on a repo with 1,500+ PRs and `git fetch origin <sha>` is refused
(`couldn't find remote ref`: the server will not serve arbitrary reachable SHAs). Measured on one tip: 7 clean /
6 conflicted, and the conflicted set was directly actionable — one branch died on 19 workflow files, four others on
the *same generated JSON artifact* (regenerate in stack order, do not hand-resolve a six-figure-row file), one on a
single YAML file.

**Staleness and conflict risk are independent axes.** `compare/<head>...main` gives `behind_by`; measured, a branch
15 commits behind merged clean while branches 1 behind conflicted. Publish both columns, and treat a green check on a
stale head as evidence about that head, never about the merge result.

## 12. Spend the API budget you actually have

GitHub meters REST **core** and **GraphQL** as separate 5,000/hour pools, and a day of polling burns one
while leaving the other untouched (measured mid-audit: core 3,063 used / 1,937 left against GraphQL 31
used / 4,969 left). Route each question to the cheaper pool:

- **Check state for one or many commits → GraphQL, 1 point.** `repository(owner:,name:){object(expression:$sha){... on Commit{checkSuites(first:20){nodes{app{name} status conclusion checkRuns(first:50){nodes{name conclusion}}}}}}}` returns every check on a commit for `cost: 1` — versus one REST call per commit against `core`. Read `rateLimit{cost remaining}` in the same response so the cost is in the artifact instead of assumed.
- **Run lists you will re-read → REST with a disk TTL cache.** Cache the JSON under the scratch dir
  keyed by `(endpoint, params)` with a short TTL and print `cache_hit=True|False`; a second identical
  sweep must cost zero calls. That flag is the proof the cache works. `scripts/gha_cache.py` in this
  skill implements both routes (`rate`, `checks <repo> <sha…>`, `runs <repo> [--ttl 300]`).
- **Logs are the one thing with no cheap path.** Download once (`gh run view <id> --log-failed` or
  `--log`, or the job-log endpoint) and analyse the file; never re-fetch per grep.
- `actionlint` validates workflow YAML with zero API calls and is the first thing to run on a suspected
  workflow defect; `act` only approximates hosted runners, so treat it as YAML smoke-testing, not as
  proof a run would pass.

**An exhausted pool answers with an error body, and a parser reads that as "nothing to report".** `gh api` on a spent
quota returns `{"message": "API rate limit exceeded …"}` with a non-zero exit, so a loop that wraps `json.loads` in a
`try/except` and defaults to `{}` turns every call into an empty result: measured, a compare sweep over the whole open-PR
set returned no `ahead_by`/`behind_by` for any PR, which reads exactly like "nothing has diverged" — and the earlier
pass's real answer had been 1–1607 commits behind per branch. Check `rate_limit` before a sweep and surface the
remaining count in the artifact, print the per-call error instead of swallowing it, and treat "every row empty" as a
suspected quota failure until a known non-empty row reproduces. When the pool is spent, switch to the git wire protocol,
which is not metered: `git init` + `git fetch --depth N origin <sha>` (both ends) + `git merge-base`, `git log`, or
`git merge-tree` answer ancestry, depth and conflict questions for free — the same probes the API would have been asked.

## 13. "Green" proves the steps ran — check the ones that used to be skipped

When a step early in a job fails, every later step is `skipped`, so a run can be red without ever
reaching the suite and green without covering it. After a fix, open the successful run and assert on
the **step list**: the gating step and any quarantine/visibility step must show `success`, not
`skipped`, and the pytest summary line must quote the executed count (`9404 passed, 67 skipped, 87
deselected, 2 xfailed`). Then reconcile the skip counts: deselected + skipped tests cannot fail, so say
which subset the green does not cover rather than implying the suite is exhaustive.

**A standing red does the same damage in reverse, and it is easy to mistake for an outage.** One
permanently failing P0 verdict reddens the whole job, so every other gate in it is unreadable — the log
surfaces only the last failing step — and every step *after* the failing one is `skipped` on every run.
Measured: 25 of 25 completed runs red from one pair of verdicts, and a coverage check invoked after the
failing aggregator had therefore not executed in any of them, an unmeasured gap. Read the failed run once
to get the blocking verdicts, then split verdicts into their own job (or aggregate with
`continue-on-error` per gate) and put coverage checks **before** any step that can block. "CI is red" is
not a finding until you can say which gate is red and which gates are merely invisible.

**The most common standing red is a missing TOOL, not a failed assertion. Read the first traceback line.** A
fail-closed step that has been red "forever" tells you nothing about the data until you see why it died. Measured:
`tests/test_class_benchmark_regeneration.py` was the only pytest-native test in a gates workflow and the workflow
installed no packages, so the step ended `Traceback ... ModuleNotFoundError: No module named 'pytest'` - and because
it sat at step 22 of ~31, **steps 23-27 were skipped on every push, including the fail-closed render-time gate**,
while the separate "Deploy GitHub Pages" workflow stayed green. The site shipped for days with no render gate
executing, and every earlier audit of the data was moot. Fetch the job log with
`gh api repos/<owner>/<repo>/actions/jobs/<job_id>/logs --allow-escape-sequences` (strip ANSI), read the traceback,
and fix the dependency rather than the step's name. Then run the previously-skipped tail locally before pushing:
those steps can fail for their own reasons the moment they execute (in that session the un-skipped step immediately
surfaced a truncated published cell). Expect two local environment traps when re-running a CI gate on a workstation:
a tool that shells BARE `git` needs `C:/Program Files/Git/cmd` on PATH (otherwise a "read the status from the working
copy" diagnostic appears, which is not a defect), and gitignored derived inputs (`docs/all_trades_canonical.json`)
must be copied into a fresh worktree or an unrelated gate reports a missing-input FAIL. Programs that regenerate
their own artifacts (`--stamp`, report writers) leave modified files: `git checkout --` them before committing and
commit only the file the fix touches.

**A tool that encodes a three-way verdict in its exit code loses it in a `run: |` block.** GitHub runs the block
under `bash -e`, so the first non-zero exit aborts the step and the next command never runs. A checker returning
`0` in sync / `1` drift / `2` unreadable is flattened to "failed" the moment it returns 2. Measured: a tool that
printed `VERDICT: SOURCE UNAVAILABLE` and exited 2 was reported as a drift failure, on a step deliberately placed
first — so a foreign repo's transient 404 reddened the job and skipped every later gate. Capture the code
(`rc=$?`), retry the unreadable class with backoff, and give it a **third** published state (`unknown`/`null`)
rather than choosing true or false: the original defect in that class was publishing `true` when nothing could
be read.

Put the policy in a wrapper (`tools/<gate>_gate.py`), not in the YAML: it owns `0 continue / 1 fail closed / 2 retry
(3 attempts, 20 s then 60 s) / other → exit 3 GATE ERROR`, prints a distinct final `VERDICT:` line, and is unit-
testable. The workflow only captures and branches (`set +e … rc=$? … set -e`; `1`/`2`/`-ne 0` each with their own
`::error::`), which keeps the two failure classes distinguishable **in the log** as well as in the exit code. Two
details that make it honest: `null` is published into the tracked artifact (never a stale `true`, never a `false`
nobody measured) with the previous value kept as `*_last_measured_*` fields, and a fallback comparison against the
last good commit is labelled STALE and still exits 2 — a green run that measured nothing current would be the
same defect. The regression test must run the step's **own bash with the codes stubbed** (`bash -e -c` on the
`run:` body, gate command → `bash -c 'exit N'`, follow-up command → marker), not just assert on the YAML text:
the text test passes while a YAML key added above `run:` breaks the block, and it cannot prove `--require-sync` is
skipped for 1/2 and reached for 0. Mutation-check it (drop the retry → cases fail; map 2→1 → the null-state case
fails; put the bare command back → the workflow cases fail).

## 14. A deployed URL is a measurement with a shelf life

"The workflow is green" and "the page is live" are different claims, and a repo can hold both while the
URL is 404 for most of the hour. Measure the deployment the same way you measure the gate.

**Enumerate every publisher of the site — there is usually more than one.** Grep the workflow tree for
each publication mechanism and record what each one writes: `peaceiris/actions-gh-pages` with a
`publish_branch`, `actions/upload-pages-artifact` + `actions/deploy-pages`, and any FTP/lftp upload step.
Measured case: an hourly branch push (9-entry dashboard tree) and an artifact deploy every ~20 min
(`_site/` including a `hub/` directory) both targeted one Pages site whose source of record was the
**branch**. Each deploy replaced the other's tree, so each workflow's URLs were dark whenever the other
had run last.

**Compute the duty cycle, don't assert the collision.** For each artifact deploy, the visible window is
`next branch push − deploy time`. Measured: windows alternated **12–32 min**, median **23.1 min of a
60-min cycle = 38 %**. That single number is the finding — two thirds of every hour, `/hub/`,
the dashboard and the wired subpages returned 404 while both workflows reported success.

**Never verify inside the publishing job.** A check that fetches its own URLs seconds after deploying is
true only for the instant it runs: the artefact is served then, and the next branch push overwrites it
12–32 minutes later. Schedule the assertion as a **separate job ≥15 min after** the deploy so it observes
the post-collision state, and have each publisher assert the *other* publisher's critical URL — a
deployment that only checks itself cannot detect being overwritten.

**A file in the repo is not a published page.** For each generated page, grep the whole uploader set for
its directory, then probe its public URL. Measured: a 4 MB strategy page was regenerated, gated and
committed hourly — and **0 of 41** FTP/upload workflows referenced its directory, so it was published
nowhere and 404 on every host. Neither job failed, because no job was responsible for it.

**Probe every host before declaring an outage.** Enumerate the hosts from the workflows' own targets
(`SITE_ROOT`, FTP host secrets, the Pages `html_url`) and probe each, including any mirror. Measured: a
`docs/`-less Pages mirror serving a 9-entry dashboard returns 404 for the real site's paths — reading it
first would have produced a false outage report while both production hosts were serving 200.

**Sort oldest-first before computing any interval.** GitHub's list endpoints return newest-first; pairing
each deploy against `[b for b in branch_pushes if b > t][0]` silently takes the *latest* push and produced
a nonsense 290 % duty cycle. `sorted(...)` first, then the nearest later event.

A model that only explains the past is not yet a measurement: state the next flip as a prediction, test
it, and record the refutation when the cadence assumption behind it fails.

**A green default-branch run is a snapshot with a timestamp — always time-stamp the good news.** The
same discipline applies to CI verdicts, not just pages. Measured: `ci-tests` on `main` went
`1 failed / 9,413 passed` → **9,414 passed** at 02:18:30 (the merge that fixed it) → **9,411 passed /
6 failed** at 02:21:56 (an unrelated edit three minutes later), → reverted → pending. Report a green as
**"green at T, for N seconds"**, never "main is green": the next commit is usually already in flight,
and a reader who returns an hour later needs to know which claim they are holding.

**A dependency a workflow calls can be dead in the repo AND on the host — audit outbound URLs as a set.** Enumerate every
`https://<site>` reference in the workflow tree, drop the ones containing `$`, `{{`, `<` or backticks (shell templates, not
URLs), then probe sequentially with `curl -s -o /dev/null -w "%{http_code}" --max-time 12 -L`. Measured: 434 workflow files →
165 distinct site URLs → 148 probeable → 112 × 200, 8 × 403, 22 × 404, 6 × no answer. Classify before reporting: 403 is
alive-but-gated (a directory answering 403 is *deployed*; a 404 for a script inside it means the script is absent), and a 404
is only a defect if the workflow does not create the file itself — diagnostics that upload over FTP and then fetch are 404 at
rest by design (measured 5 of the 22). Of the rest, splitting by the owning workflow's trigger is the starting point, **not the verdict**: 17 dead
URLs sat in 8 `schedule`d workflows across two subsystems (a whole `api/*.php` surface plus a db-export endpoint whose own
comment recorded a working workaround filename that is now 404 too) while 112 of 148 dependencies still answered 200 —
but the last 20 runs of each said six of those eight workflows were **20/20 green**, one was 19/1 with the single failure
being the dead endpoint, and one failed 9/20 for a MySQL grant the log named outright. A dead URL inside a passing
workflow is latent debt, not an incident: pull `conclusions` per affected workflow before writing "bleeding", check
the failing run's own `::error` line for a cause unrelated to HTTP, and drop `.disabled` files from any count of
scheduled workflows — GitHub never registers them. State
the remediation choice per subsystem — repoint at the surviving path, restore **and version** the file, or retire the workflow
— and note that "could not parse results" in a log is usually this defect one step downstream.

See `references/deployment-publication-audit.md` for the enumeration and duty-cycle recipe.

## 15. Verify a completed patch by applying it, not by reading its summary

A handoff (card result, subagent summary, peer report) is a self-report. Treat the *diff* as the claim.

- **Find the workspace and read `git status --porcelain` there.** File mtimes are useless: a fresh
  sparse checkout stamps every file with the checkout time, so an mtime filter returns thousands of
  false hits. If the workspace is empty, the work is gone — say so instead of reporting the claim.
- **A workspace is scratch, not storage.** Unpushed patch work is deleted at card completion. Two cards
  producing patches with zero pushes ended with one workspace still holding its edits and one wiped — and
  a follow-up card 10 minutes later found the source worktree **gone**, so the 26-file patch had to be
  rebuilt from the attached `concurrency_writer_flag_fix.json` (per-file `old_value`/`new_value`/`line`)
  plus live `main`. The artifact survived because it was attached at completion; the worktree did not.
  Commit to a branch before completing anything whose deliverable is a patch, and make the artifact carry
  the edit plan (file, old, new), not just a summary.
- **A "done" with no artefact anywhere needs four checks, and one rule on the card.** Measured three cards in one
  night: one's workspace was wiped, one had queried the wrong repo and reported live PRs as 404, and one described
  behaviour that existed on no branch, in no PR and nowhere in the module's source — the literal fallback string it
  claimed to replace was still on the line. Check in order: the claimed file on `main` (grep for the new symbol), the
  open-PR file lists, the branch list, the last N commits. Then make the acceptance rule one line — **the closing
  comment cites a commit sha on `main` or a PR number where the new symbol can be grepped** — which turns an
  unfalsifiable summary into a check a reviewer can repeat in ten seconds.
- **Count classes of edit, not the total.** A patch described as "14 files, one change" was 26 files in
  four classes: 13 exact `true → false`, **8** `${{ … }} → false` where the expression evaluated to
  `false` anyway, **2** genuine behaviour changes, and **2** flipped to the *opposite* value of the
  card's stated intent. Read every hunk's before/after pair, then group.
- **"Behaviourally dead" is not "safe to pin" — grep `tests/` for the filename first.** An expression
  that can never be true at runtime can still be a **contract a test pins**. Measured: three workflows
  (`value_screener_weekly`, `swing_screener_daily`, `value_resolver_quarterly`) had
  `cancel-in-progress: ${{ github.event_name == 'push' }}` while declaring no `push` trigger, so
  replacing it with literal `false` looked like a no-op — `tests/test_ueps_workflow_yaml.py` lists them
  as `RUNTIME_WORKFLOWS` and asserts the substring `github.event_name` is present, with the docstring
  *"without this we re-introduce the manual-cancellation toil PR #436 fixed"*. The pin turned `main` red
  within **3 min 26 s** of an unrelated merge, 6 failures (3 tests × 2 legs), `assert 'github.event_name'
  in 'False'`.
- **Classify a `${{ github.event_name == 'X' }}` guard against the workflow's own `on:` block before
  deciding the hunk matters.** Always-*false* when `X` is not a declared trigger (a no-op pin — which may
  still be a pinned contract, above); always-*true* when `X` **is** a trigger, meaning the guard is
  cancelling exactly the runs the patch wants to let finish. Measured: of six expression hunks, four were
  always-false and two always-true (`== 'push'` in a push-triggered writer, `== 'schedule'` in a scheduled
  one) — those two were the behavioural core, and calling them "dead" would have invited a reviewer to
  skip them. Neither the diff nor the runtime evaluation tells you which; only the trigger set does.
- **When a test pins a pattern, two remedies — pick by what is being cancelled.**
  (a) *Satisfy the pattern with the expression that is actually right*: `github.event_name != 'schedule'`
  keeps manual runs superseding each other, cron queues, and needs no test edit.
  (b) *Make the test trigger-aware*: read the workflow's own `on:` block, require the expression only
  where `push` is declared and the literal otherwise. Prefer (b) when the cancelled run is a **writer** —
  a manual dispatch cancelling an in-flight commit run is the exact hazard the patch exists to remove,
  so the test's "manual runs auto-cancel" intent is the part that is wrong.  Measured: (b) landed as
  +37/−8 in one test file (`declared_events(workflow)` helper, reason in the assertion message). Say which
  you picked and why in the PR body; it is a policy decision, not a mechanic.
- **Extracting an inline retry loop into a helper breaks the test that pins the loop shape.** A guard
  requiring `for i in …; do` after `git stash push` fails the moment the loop moves into
  `push_with_cadence_backoff.sh`, even though the ordering contract is intact. Update the guard to assert
  the real contract — stash precedes the helper invocation, and the helper still owns the pull, the
  `git merge --abort`, and the push — rather than deleting it or re-inlining the loop. The refactor's CI
  run names this test immediately; do not merge on a local-only pass.
- **A pinned test is how this class of no-op is caught — gate the merge on the suite, not just the lint.**
  `workflow-lint` (actionlint) was green on all 26 files on the same commit where `CI Tests` was red: the
  YAML was valid and the *contract* was broken. Run the suite that owns the file before merging.
- **Two `concurrency:` blocks are not automatically one redundant block — read the `group:` lines.** A
  job-level block is invisible to a workflow-level census *and* to any YAML-parsed map, and it may carry a
  **different literal group used as a cross-workflow lock**: `deploy-fte-events-json.yml`'s job block held
  `group: fte-ftp-deploy`, the same lock as `deploy-fte-index.yml` (workflow level) and
  `deploy-fte-integrations.yml` (job level), so deleting it would have un-serialized three FTP deploys.
  Collapse by **moving the literal group up to the workflow level** (single job ⇒ identical semantics) and
  deleting only the duplicate; delete outright only when the group is unique to that file.
- **The hygiene/gate tool may live in a different repo from the thing it gates.** `tools/check_workflow_hygiene.py`
  is not in `findtorontoevents_antigravity.ca` (the repo it audits) — it is in `antigravity_review_Nov192026`,
  together with `tests/test_workflow_hygiene.py` and `tools/workflow_hygiene_baseline.json`. Before concluding
  "the file the card names does not exist", glob the other checkouts for the filename; a rule added to a tool
  that gates a *second* repo means two PRs and an explicit merge order (fix first, rule second, and never
  base-line a finding the other PR removes — `--strict-baseline` then goes stale on the next unrelated push).
- **Windows checkouts of workflow YAML are CRLF.** Split with `splitlines(True)` and reuse the replaced
  line's own terminator; writing `"\n"` into one line yields mixed EOLs inside a single file. For native
  tools pass `C:/...` paths — MSYS `/c/...` is not translated.
- **Check whether part of it already landed.** One of the 26 was already on the tip from another
  author, so that hunk was a duplicate that would conflict rather than apply.
- **Apply it to a copy of the current tip and re-run your own checker.** `gh pr diff <n> > p.patch`,
  then `git apply -p1` from a temp root **with the file laid out at its repo-relative path**
  (`<tmp>/tools/mod.py`, not `<tmp>/mod.py`) — otherwise apply fails `No such file or directory` and
  you will wrongly conclude the patch is broken. Re-running your own checker on the patched file is
  what separates "the title says fixed" from "the defect survives".
- **When the checker imports the package, extract its helper instead of cloning.** A guard that does
  `from tools.module import STATUSES` cannot run against two loose files. Pull the helper's own source
  out of the diff — `ast.parse(patch_text)` the added test file, take the `FunctionDef` nodes you need,
  `ast.get_source_segment` each, `exec` them in a namespace containing `ast` — then run the extracted
  function on a fresh download of `main`'s module and on the patched copy. That is a real mutation test:
  the same code reports N on the unpatched file and 0 on the patched one, with no clone, no venv and no
  package import, and it takes one cell.
- **Separate the questions one commit answers.** A PR can be the *fix* for a red suite and still not
  close the defect the audit filed: it moved one precondition above the classifier and left two
  status-less `continue`s. Answer both explicitly, in those words, or the reader takes one for the other.
- **Decide "is this the fix?" with passed-count arithmetic.** Main `1 failed / 9,413 passed`; PR head
  on both interpreter legs `9,414 passed, 0 failed` — `9,413 + 1 = 9,414` names the single test as the
  delta, so merging turns the suite green. Quote the two summary lines and the subtraction; that is
  evidence a reviewer can check without re-running anything.

## 16. Measure the baseline before you publish a defect list

A list of findings reads as a verdict on the whole estate unless you say what the estate is doing.

Measure a recent window first and lead with it. Measured: 1,000 runs / 5 h / 227 workflows → **96.9 %
success**, 19 cancelled (1.9 %), **8 failures, all 8 in one workflow**, and zero workflows with ≥3 runs
and no success. The correct sentence is "the failure surface is one workflow", not "CI is broken" —
and the hazard findings stay valid *as risks* rather than descriptions of an outage.

**Reconcile every rollup against the top-level count before publishing.** A per-group tally said 12
failures while the run-level counter in the same cell said 8; the gap was exactly the `conclusion: null`
rows, which a `{"failure": …}.get(conclusion, "f")` default had bucketed as failures. Map unresolved
conclusions to their own bucket and assert `sum(groups) == len(rows)` — two lines, and it is the check
that turns a wrong headline into a right one.

The same discipline applies to hazards you have already filed: if 40+ writers sit on a
`cancel-in-progress: true` setting and 1,000 runs contain 19 cancellations, report it as a hazard, not
an incident. Count the damage before naming it.

**Size a hazard with a funnel, and publish every stage.** A text predicate over-counts by an order of magnitude:
"declares `cancel-in-progress: true` AND writes to the repo" gave **50** files; restricting to a *constant*
concurrency `group:` (the rest grouped on `${{ github.ref }}`, which scopes cancellation per branch) gave **23** —
all schedule-only with zero `push` triggers, so the real mechanism was *next tick cancels a still-running previous
tick*, not a push killing a writer; sampling each workflow's last 30 runs gave **7** with any `cancelled` conclusion
and **1** material (10 of 30). Publish the funnel and say which stage each figure came from. Two traps in the same
pass: a run span of ~167 days (241,125 min) is a never-finalised run, so its duration is unusable while its
conclusion count is real; and `conclusion` is `null` on in-flight rows, so bucket unresolved separately.

**A text census must read `permissions:` and the enclosing line, not just the pattern.** Three of nine files
flagged as writers were read-only: one matched `git add` inside a step's **name** (the linter's own rule text),
one matched `git push` inside a markdown code fence, one scanned history while declaring `contents: read`. Require
`contents: write` (or a real `run:` command outside a comment/fence) before counting a file as a writer, and
expect the count to fall by roughly a third.

**A YAML regex census also matches the comments.** `cancel-in-progress: true` written inside a `#` block that documents the file's history — including the value it used to have — reads exactly like a live declaration. Measured: 421 matches, **403** real; **3 of 50** files flagged as `true` actually declared `false` and matched only through comment prose. Skip whole-line comments, strip trailing comments outside `${{ }}`, and print both counts so the gap is visible.

**`queued` is not automatically starvation — check whether the group contains the sha.** A run queued 9.9 h while
its workflow declares `group: ci-${{ github.sha }}` cannot be blocked by concurrency at all (two commits never
share a group); it is waiting for a **runner**, so the finding is capacity, not queue semantics. Conversely
`cancel-in-progress: false` lets a queued-but-never-started run block its group **forever** — GitHub never expires
it (measured: one stuck run starved a shared `github-pages` group for 5 days, 193 of 200 runs cancelled, 5
succeeded). So "flip the writers to false" trades a rare mid-commit cancel for an unbounded silent starvation and
needs a queue reaper first — whitelisted away from test workflows, where a cancelled queued run is
indistinguishable from a passing one.

See `references/silent-drop-audit.md` for the swallow-the-unit family,
`references/measurement-pitfalls.md` for the counting traps that produced wrong numbers in this class of
audit, and `references/derived-artifact-integrity.md` for checking a report against the store that
produced it (a summary can contradict its own hub; a commit stamp is not a fetch time; a check on an
absent field reads like a pass).

For **statistical-basis** defects in a published board — one metric computed under two dispersion
conventions, a benchmark annualised from a single series across incompatible windows, a row benchmarked
against the wrong asset class, or one quantity published in two units — see the `hub-artifact-integrity`
reference inside the `trading-strategy-audit` skill. These are the same failure shape as a blind gate: the number ships,
looks authoritative, and no check exists for the thing that makes it wrong.

## 17. Three ways a PR reads red when it is not

A PR's check list is a set of runs, not a property of the branch. Before reporting a PR as blocked, rule out
these three, because each produces a confident, wrong red:

- **The failing run is on a superseded head.** Compare the failing run's `head_sha` with the PR's current
  `headRefOid`. Measured: two PRs still listed a failure whose run was on a head two pushes old, while the
  current head had a green run of the same suite — reporting them as blockers would have hidden the fix.
  Read `headRefOid` and the check's run sha in the same breath, and when they differ say "green at <new sha>,
  old red at <old sha>".
- **Two workflows can expose a check with the same name.** `gh pr checks` then prints two rows both called
  `guard`, one failing and one passing, with no way to tell which gate rejected the PR. Disambiguate by run
  id and workflow name (`actions/runs/<id>` → `jobs` → `workflow_name`) before naming the check, and say
  which workflow owns it. A repo whose jobs share a name will keep producing this confusion.
- **A protected-path guard that diffs `base_tip..head` instead of `merge_base..head` accuses a stale branch
  of deleting everything main added since it forked.** Measured: a PR 2,762 commits behind reported 14
  "deleted" protected paths while its own diff removed **0** of 53 files. Prove it with a three-ref
  existence matrix — for each flagged path check `contents?ref=<merge-base>`, `ref=<base tip>`, `ref=<head>` —
  and a phantom deletion is one that is **absent at the merge-base, present at the base tip, absent at the
  head**.  Report `14/14 phantom` rather than "probably stale", and fix the guard to resolve
  `compare/${base}...${head}` → `.merge_base_commit.sha` and diff from there.

  **Fixing that guard means changing the caller's fetch depth too — a "skip when there is no merge base" fallback
  silently disables it.** The merge base does not exist under the fetch pattern these workflows actually use
  (`actions/checkout` with `fetch-depth: 1`, plus `git fetch --depth=1 origin "$base"`), so a patch that resolves
  the merge base and then returns `skipped -- no merge base` turns **every** PR green without checking anything.
  Measured: my own first patch did exactly that — its unit suite was 20/20 green while a simulated depth-1 checkout
  returned exit 0 "skipped" for a branch that had really deleted a protected file, i.e. a guard that had been
  quietly switched off. The fix is three coordinated parts, and all three are required:
  1. tool: diff `merge_base(base, head)..head`;
  2. tool: no merge base ⇒ **fail closed** (exit 2 naming the remedy, "fetch more history"), never a skip — the same
     rule as a missing head, since an uncomputable range is a configuration error, not an absence of findings;
  3. workflow: deepen the fetch **and loop it** — a single fixed depth still fails closed on the most stale PRs. Measured across
     33 open PRs, `behind_by` ran 1–1607: an active PR resolves its merge base at depth 10, one 79 commits behind needs 100,
     one 1,607 behind needs ~1,608. So the depth is a function of the backlog, not a constant:
     `for depth in 50 200 2000; do git fetch --no-tags --depth="$depth" origin "$base" || true; git fetch --no-tags --depth="$depth" origin "$head" || true; git merge-base "$base" "$head" >/dev/null 2>&1 && { echo "resolved at $depth"; exit 0; }; done`
     and warn, letting the guard fail closed, only when the cap is exhausted. Read `behind_by` from `compare/<base>...<head>` to
     size the cap, and measure the depth empirically in a throwaway repo (`git init` + `git fetch --depth N` of both shas +
     `git merge-base`) — that is git wire protocol, so it costs no REST quota when the pool is spent.
  Prove it by reproducing the caller's fetch pattern, not by unit tests against full local repos: build a temp repo
  where main adds a protected file *after* the fork, clone `--depth N --branch <pr>` and fetch the base at `--depth N`,
  then require three verdicts — depth 50 + a real deletion ⇒ rc 1, depth 50 + the fork-point addition ⇒ rc 0 clean,
  depth 1 ⇒ rc 2 fail-closed.  Quote the depth-1 result as the proof the guard cannot be silently disabled; say
  plainly that the depth-N assumption is a simulation until CI runs it against the real history.

  **Before calling a range-diff bug systemic, grep the tree for the pattern — and copy the correct sibling.** One search for
  `git diff` with a `--diff-filter`/`--name-status` flag across all `.py`/`.sh`/`.ps1`/workflow files answers whether the bug
  is a class or a single site: expect most hits to be working-tree or `--cached` diffs with no ref range at all, which are
  safe by construction. Measured: 6 candidates in 6,323 files, of which 4 were index/worktree diffs, 1 already wrote
  `{base}...HEAD`, and 1 passed a caller-supplied range — zero other offenders. The sibling that already does it right is the
  argument for the fix ("house idiom", not a new pattern) and often carries the fail-safe shape to copy as well. Publish the
  negative result: it stops the next session re-running the same audit.

- **The branch is running the PRE-fix test.** A rebase-lagging branch executes the *old* test file against *new*
  code, so its red describes a contract that no longer exists on the tip. Discriminate by comparing the test file
  itself across refs — byte size plus a marker unique to the fix (a helper name, a branch keyword) — never by reading
  the assertion message. Measured: two branches failed the same three cases carrying a 16,027 B test with no
  `declared_events` helper, while `main` and a third branch carried 17,359 B with it and that third branch's run was
  **green**. The remedy is a rebase, not a code change, and re-applying the already-merged test edit would be the
  second wrong fix. Before writing any fix recommendation, `git log -- <test file>` on the tip: if the fix merged,
  you are looking at staleness.

- **The branch's copy of the gate script predates the flag the base-branch workflow now passes.** On `pull_request`
  GitHub runs the workflow YAML from the **base** branch but checks out the **PR head**, so a CLI flag added on main
  makes every older branch die in argument parsing while its own code is fine:
  `protected_path_guard.py: error: unrecognized arguments: --merge-base <sha>` → `Process completed with exit code 2`,
  with the script's self-tests passing *first* in the same job (`Ran 17 tests in 1.802s / OK`). That green-then-argparse
  order is the tell. Size the class by flag/byte comparison, not by reading diffs: fetch
  `contents/<path>?ref=main` and `?ref=<pr_head_sha>` for **every** open PR head and test `"--merge-base" in src`
  plus `len(src)`; measured, every stale branch carried the identical 9,406 B copy while main carried 12,374 B — 12 of
  28 open PRs were one changed CLI, not twelve broken branches. Branches whose check last ran before the flag landed
  are green on **stale evidence** and will fail on their next push or re-run, so name which ones rather than calling
  them healthy. Remedy: rebase those branches onto main, or make the caller tolerant (probe `--help` for the flag, or
  fetch the script from the base ref instead of the head copy) — never delete the non-zero "undecidable range" exit,
  because a guard that goes green without checking is worse than a red one.

**After a fix merges, confirm the ordering on the merge commit itself.** Re-extract the owning function at
 the merge sha and show the marker offsets moved; remediation frequently lands as an **earlier** verdict
 assignment above the precondition rather than by relocating the gate, so a check that only looks for the
 gate to be "before" the `continue` will call a correct fix unchanged. "Merged" is not "fixed" until the
 extraction at the merge commit says so.

## 18. A run list is not a workflow — print `event` and `head_branch` first

`actions/workflows/<wf>/runs` without `branch=` returns **every ref** that runs that workflow. With
`concurrency: group: ${{ github.workflow }}-${{ github.ref }}` each ref is its own group, so different
refs are *supposed* to run in parallel: three `in_progress` rows read as a saturated queue when they are
three branches. Measured: four "stacked" runs of one suite were a single `main` push plus three
pull_request refs, all with queue latency 0.0; filtered to `branch=main`, the same suite had fired four
times in two hours. A second error from the same blind spot: a run quoted as "the post-fix run on main"
was `pull_request` on a feature branch, so the claim it appeared to prove was never tested.

Rule: filter `branch=main` whenever the claim is about main, and print `id / head_sha / event /
head_branch / status / conclusion` for every row before saying anything about "runs", "stacked runs" or
"the queue". Same-ref runs serialise; cross-ref runs never contend, so a concurrency block that looks
broken may simply be doing its job.

**Rank streaks by `workflowName` + `headBranch`, never by the display title.**
`gh run list --status failure --limit 80 --json databaseId,workflowName,headBranch,createdAt,displayTitle`
gives one JSON sweep; group by the pair and count, so "26 CI Tests / 19 actionlint / 14 Dependabot" and
"29 on main vs 21 on one fix branch" fall out of one call. `displayTitle` is the *PR or commit title* —
grouping by it produces meaningless buckets where eight rows share one PR headline, and a reader concludes
the same PR failed eight times for eight reasons. Sort by `createdAt` before counting consecutive runs so
"N consecutive on main" is a streak, not a sample. This ranking is the first step of any triage: fix the
largest streak that touches `main` and the rest become visible again.

See `references/ci-truth-refresh-recipe.md` for the repeatable "refresh CI + open PRs" sequence (runs sweep →
streak table → drill to a named test → PR false-reds → deployment lag → artifact + reparse), and the
`github-actions-triage` skill's pr-check-forensics reference for the per-PR verdict work (REST routes that survive
a GraphQL 502, whose-fault-is-this-red, base-YAML/PR-head skew, blind-gate shapes, clean-worktree reproduction).

## 19. Workflow privilege is a census of four numbers

Before calling a workflow estate unsafe — or safe — pull four counts from the files plus one from repo
settings. One parallel fetch of `.github/workflows/*` plus one API call answers all of it:

- `gh api repos/<owner>/<repo>/actions/permissions/workflow` → `default_workflow_permissions` and
  `can_approve_pull_request_reviews`. A **read** default is the fact that makes the rest tolerable; an
  approval grant with no approving workflow is a **latent** permission, not a live hazard — say which it is.
- Count `permissions: write-all`, explicit `permissions:` blocks, and files with **no** block (they inherit
  the default). Measured estate: 415 workflows, **0** write-all, 345 explicit, 70 inheriting `read`, 235
  carrying `contents: write`.
- Count `pull_request_target` (the untrusted-code-with-a-token route) and `workflow_run`. `workflow_run` is
  safe only while the job checks out the **default branch** — read every `ref:` and identify any that checks
  out the triggering run's head. Measured: 7 `workflow_run` files, six unpinned (default branch), one pinned
  to `main`, one checking out nothing; zero executed the triggering run's code.
- Count workflows holding `pull-requests: write` **together with** any merge/approve command (`gh pr merge`,
  `gh pr review --approve`, `enable-pull-request-automerge`). Non-zero overlap is a self-approving bot.

**A force-push regex matches comments.** `git push --force` inside a remediation string, a docs step or a `#`
line reads exactly like a live command, and `HEAD:gh-pages --force` force-pushes a *deploy* branch, not main.
For every hit, read the enclosing step and the refspec before reporting it: measured, two hits were one
comment and one `gh-pages` push, so the correct finding was "no workflow force-pushes main". Likewise
`git reset --hard origin/main` followed by a non-force push risks a **rejected** push, not a dropped commit —
a non-force push cannot discard another writer's work, so do not upgrade it into a data-loss finding.

Use this census to *redirect* the audit, not to close it: a clean privilege result means the defect is
elsewhere (measured: contention — 43 writers, ~16 commits per run), and saying so stops the next reader from
re-filing a security theory.

## 20. The publish gate: five ways a regen ships damage while every gate is green

A regeneration pipeline gates its *output artifact* and calls that a gate. Measure the rest of the path.

- **Count the orchestrator's exit codes before trusting any step.** `grep 'run('` versus how many results
  reach an `if`. Measured: **13 calls, 1 checked, 12 discarded** — and the discarded set was every step that
  writes a submission, plus two audits invoked `--warn-only`. A producer that crashed and one that found 3
  of 7 declared units leave the same artifact and the same green run. Assert the post-condition on the
  **file** (`len(doc) == len(REGISTRY)`), never the exit code alone.
- **Gate the inputs, not only the output.** A publish gate that restores the generated artifact from HEAD but
  still commits the regenerated *inputs* lets the next run rebuild the damage and pass, because the artifact
  now agrees with its own broken input. Measured: hub restored from HEAD, submissions committed anyway,
  `n=0` returned and satisfied every check.
- **`[skip ci]` defeats every push-triggered gate.** The commit that regressed the artifact was
  `github-actions[bot]` with `[skip ci]`, so a push-triggered regression check would not have run on the one
  commit it exists to catch. Put the check **in-job before the commit** (or on a schedule), and say that a
  push gate cannot see a `[skip ci]` head.
- **Terminal statuses need monotonicity, not a threshold.** An `n ≥ 25 → n = 0` check misses a row that was
  `RETIRED` and came back `BLOCKED_ON_DATA`: the count moved 105 → 0 and the terminal state silently reverted.
  Assert the status rank never decreases without an explicit override recorded beside it.
- **Committed ≠ pinned ≠ served.** When a peer reports "committed main keeps N", fetch the blob at `main`
  *and* at the pinned ref and compare `sha` + `generated_at` before agreeing. Measured: the pinned older blob
  carried n=105 while main carried n=0 from the regressing commit — the pin was serving real numbers and
  the claim about main was false. Files over 1 MB return empty `content` from the contents API: use the API
  for `sha`/`size` and `raw.githubusercontent.com/<owner>/<repo>/<ref>/<path>` for the bytes.

**Restore-and-verify is the pattern that works**, and it is worth copying: on a gate failure, `git checkout`
the generated artifacts from HEAD and then **re-run the gate on the restored file**, failing the job only if
that second run also fails. A restore nobody verified can itself be broken.

## 21. A gate conditioned on the evidence it protects passes when the evidence vanishes

Every property check needs its inputs to exist, and in this class of pipeline the checks are written
*conditional on exactly the quantity that can be lost*. Read each gate for an early skip on its own
subject and count how many fail open:

- `for s in rows: if len(dated) < 75: continue` — the check that every sufficiently-traded row has an
  out-of-sample holdout records **no failure** for a row with 0 trades.
- `if n < 10: return None` — a degenerate-ledger check cannot fire on a zeroed row.
- `if mean <= 0 and n >= 100: return "ELIMINATED"` — with no trades there is no mean, so the row lands on
  the *pending* rung instead of a judged one.

Measured: those three plus the DSR mint all went silent together, so zeroing a row's evidence satisfied
every gate at once and moved it from `ELIMINATED` to `BLOCKED_ON_DATA` — the cheapest state to be in,
with nothing failing and nothing to contradict. **The artefact is most permissive exactly when its input
is most damaged**, and the pipeline's own report reads as "row absent, nothing to say".

Rule: **existence before properties.** Load the baseline (the artifact at HEAD) and fail any row whose
evidence count *fell*, regardless of what the current row now contains; only then run the property
checks. Report the class as a number — "N gates, all fail-open on data loss" — and name the one gate
that already does it right by comparing against a baseline; that becomes the template the others copy.

## 22. An action pin is provenance **plus a maintenance clock**

SHA pinning and freshness are independent axes, and a census that reports only the first reads as clean while the
estate runs a four-year-old dependency.

- **Count the refs, then age every SHA pin.** Resolve each `uses: owner/repo@<40-hex>` through the API and read the
  commit date; the oldest pin is the finding. Measured estate: 415 workflows, 880 `uses:` refs, 19 distinct actions,
  **8 third-party, 7 of them SHA-pinned** (provenance is fine) — but ages ran 37 d to **1,752 d**.
- **Read the pinned `action.yml`'s `using:` runtime against the current one.** A pin can name a runtime the platform
  has retired: measured, a production FTP deploy pinned a 2022 commit whose `action.yml` declares `using: node12`
  while upstream declares `node24`. Prefer bumping the pin that *writes to production* over the pins that only test.
- **A SHA pin has no release identity, so no bot can update it.** Dependabot needs the `# vX.Y.Z` trailing comment to
  know what a SHA corresponds to; without it, adding Dependabot still cannot bump the pin. Check `.github/dependabot.yml`
  exists at all — its absence is why the oldest pin is the oldest.
- **Never "fix" staleness by replacing SHAs with tags** — that reopens the tag-repointing hole the pins were bought to
  close. The target is fresh **annotated** SHAs.
- **Two automated bumps that rewrite the same file set cannot both land.** A dependabot PR bumping `actions/checkout`
  reported 382 changed files and one bumping `actions/setup-python` reported 335, with the first 100 files of each
  byte-identical `.github/workflows/*` paths — merging both produces hundreds of conflicts and rebases every other
  workflow-touching PR twice. Compare the two PRs' file sets before recommending order: merge one, wait for the default
  branch's CI to finish, then rebase the second. The same arithmetic tells you when an automated surge has buried the
  human fixes — lead with that count instead of "more PRs are open".
- **A Dependabot per-update error log is a UI-only artifact — do not fabricate the failing package.** The detail behind
  "Dependabot encountered an error performing the update" lives at `network/updates/<id>` in the web UI; it returns HTTP
  404 via the REST API even with full write scopes, and update jobs are ephemeral so the id may already be gone. Before
  reporting which package failed, verify what IS checkable from outside the log: the `.github/dependabot.yml` config
  (valid, targets exist), the SHA-pin `# vX.Y.Z` comment invariant the config relies on (grep workflow files for bare
  40-hex pins lacking the comment), open PR states (conflicts, failed checks), and alert states. If the failing package
  cannot be named, say so and block the card on `needs_input` for the logged-in UI log rather than guessing a manifest.
- **But the workflow log does name the failing *job*, and `Dependabot::NotImplemented` is a loop, not a defect.**
  `gh run view <id> --log-failed` on the `Dependabot` job carries a `Job definition: {…}` JSON blob with
  `"command"` and `"package-manager"`; `command: recreate` + `package-manager: github_actions` throws
  `Dependabot::NotImplemented` every time, so the check reddens the default branch and GitHub retries the same PR
  30–90 min later, forever. Corroborate on the PR (`gh api repos/O/R/issues/<n>/comments`): identical bot comments
  ("something went wrong … comment `@dependabot recreate`") at a regular cadence. Read the authors first — if every
  comment is the bot, no agent or human is driving it, and the report is "retry loop, not a code defect". Loop
  break: stop issuing the retry, close the stale bot PRs and let the schedule reopen clean ones (SHA-pinned deps
  must be bumped by hand), and only then consider dropping that ecosystem from the updater config.

Recipe and reporting shape: `references/action-pin-audit.md`.

## 23. A queue reaper: the four API facts that decide whether it works

Building `--cancel-stale-queued` into an audit tool looks mechanical and is not. Measured on a 425-workflow repo:

- **`force-cancel` answers `202 Accepted`, not `204`.** Plain `cancel` answers 204. A success set of `{200,204}`
  logs every real cancellation as a failure. The deliberate-starvation harness caught it; the API effect had already
  happened (`completed/cancelled` 9 s later).
- **Stale entries split into two variants and only one is blocking.**
  `pending` + zero jobs = waiting on its concurrency group -> force-cancel 202, run ends, holder keeps running (this
  is the starvation). `queued` + zero jobs = GitHub's *orphaned* variant -> the record never entered the scheduler
  queue, so `cancel` and `force-cancel` both 409 `has not been queued yet` and `DELETE` is 403 while queued; it does
  **not** block its group (prove it: a newer run of the same workflow completed afterwards). Record orphans
  separately (`jobs: 0`, `newer_run_completed_after`, `non_blocking`) instead of failing every cycle.
- **Do not stop paginating on a short page.** For a 109-run queue GitHub answered `page=2` with **one** item while old
  entries sat on page 3; the usual `if len(chunk) < per_page: break` hid 3 of 4 stale runs. Page until the response's
  `total_count` is reached (bounded), and publish `api_reported_total` / `listing_truncated` when it still lags.
  The status filter is not time-bounded, which is what makes a 5-day-old zombie visible at all.
- **Give each workflow a floor from its own `timeout-minutes`.** A `pending` run behind `discord-bot.yml` (355-min job,
  `cancel-in-progress: false` by design) is legitimate for hours. Reap only past `max(max_queued_min, timeout + margin)`
  and keep a repeatable `--exclude-workflow`; never reap `ci.yml` / `test` / `verification` workflows, where a queued
  run that never ran is indistinguishable from a passing one.

Prove it with a dispatch-only harness workflow (`concurrency: {group: <dedicated>, cancel-in-progress: false}`, a
`sleep` input): dispatch twice, force-cancel the waiting run, and assert the **holder stays `in_progress`** while the
waiter turns `completed/cancelled`. Re-check each candidate's status immediately before POSTing so a run that started
mid-scan is skipped, and cap cancellations per run.

## 24. Fixing a workflow on `main` does not retire it — every branch runs its own copy

A push event executes the workflow file **from the pushed commit's tree**, not from the default branch. A workflow
retired on `main` (trigger removed, timeout raised, `cancel-in-progress` flipped) therefore keeps firing for any
branch whose snapshot still carries the old definition — long-lived `claude/*`, `fix/*`, `feat/*` and rescue
branches included.

Measured: ten cancelled runs of one retired repo-wide scan arrived as **ten distinct commits pushed inside 11
seconds**, event `push`, from `rescue/*` branches — and the file *at those shas* still declared `on: push` with
`cancel-in-progress: true`, while `main`'s copy declared neither. Every copy names the **same global concurrency
group**, so those branch runs contend with `main`'s own scheduled run.

Probe — one contents call per branch × workflow:

```python
d = gh_json(f"repos/{repo}/contents/.github/workflows/{wf}?ref={branch}")
text = base64.b64decode(d["content"]).decode()   # 404 => branch carries no copy; count it separately
```

Report `present / with_stale_trigger / of_sampled` with a **Wilson interval** and an extrapolation band, never a bare
point estimate — measured 9 of 23 copies still carried `on: push` (39.1 %, 95 % CI 22.2–59.2 % → 89–237 of 400
branches). Split the stale copies by their cancel value: `true` (cancel the previous scan) and **no key at all**
(queue behind it, the worse failure since nothing is cancelled and runner slots stack).

Check whether the debt is workflow-specific before generalising: two other workflows in the same sample had **zero**
stale-trigger copies, which rules out "branch rot". Remedies in order: (a) a job-level
`if: github.ref == 'refs/heads/main'` guard inside the workflow — the trigger itself cannot be conditional;
(b) delete the copy on the carrying branches; (c) accept and document after pricing the runner minutes. State the
sample size: three workflows out of several hundred is a probe, not a census.

## 25. A verifier must be able to both pass and fail — prove it with two runs

A check that only ever reports one verdict is not a check, and this estate had one of each in a single step.

- **A marker-grep freshness check can be permanently red.** A deploy verifier pulled the live page and
grepped for `Static data updated [0-9-]+`; that phrase occurs **0 times** in the page (any case, with or
without a date) while `2026-12-08` occurs **2,578** times. It therefore printed `no-banner` and warned
`FTP deploy likely partial or failed` on **every green deploy, forever** — the loudest warning in the
pipeline, firing unconditionally, which is exactly why the six real warnings beside it went unread. Bind
freshness to the **generated payload** (`…/data/dashboard_data.json` → `.generated_at` vs now), not to prose
in rendered HTML; a marker phrase breaks on any copy change, a generated field is versioned by its generator.
- **A status-code check that never asserts is a log line.** The same step collected four URLs, printed
`GitHub Pages: 404` next to three `200`s, and exited 0. Verify the 404 independently (it was real — the
`/audit/` path appears never to have been published on that host, while the repo root answered 200), then
rule: **any non-2xx is `::error` naming the URL**, and a URL that has never existed should leave the list
rather than be checked forever.
- **Status is not content.** Two hosts served byte-identical payloads (same length, same `generated_at`)
while a third returned 404 — so probe every host *and* compare the payload, which is what separates "200
because the server is up" from "200 and current".
- **One writer for every measured state, or history launders a stale value.** A tri-state gate published
`null` on *unreadable* but wrote nothing on *drift*, so: artifact says `true` → drift detected (exit 1,
artifact untouched, still `true`) → next run unreadable → `publish_unknown` copies the artifact's `true`
into `registry_last_measured_in_sync`. The artifact then records "last measured: **true**" when the last
actual measurement was **drift**. If a state is measured, it must be written by the same function that
writes the others (`0 → true`, `1 → false`, `2 → null`), and the regression test must run the **chain**
(drift *then* unreadable), not just each exit code alone.

- **An external call with no assertion is green whether or not the endpoint exists.** `RESULT=$(curl -s …)` piped
  into `python3 -c "json.load(…)"` inside `try/except` prints `Setup response not JSON` / `Parse error` and exits 0;
  `curl … > /dev/null 2>&1 || echo "::warning::…failed (previously silenced)"` then echoing `triggered.` does the same.
  Both keep the job green while the endpoint answers 404 HTML, so "green" there means *the curl ran*, not *the site
  answered* — the same shape as a guard that cannot fail. The discriminator is the assertion, not the endpoint:
  measured across six workflows calling one dead API, five swallowed the failure and ran 20/20 green while the single
  workflow that asserted (`grep -q '"ok":true'` → retry → `FAILED=1` → `::error`) was the only red. Rule: every step
  that calls a production endpoint either passes `curl -f`/`--fail-with-body`, or asserts the parsed key and emits
  `::error` naming the URL plus the first 200 chars of the body; and a summary that produced 0 rows must fail rather
  than print. Size the class before calling it incidents — a line-based census of 34 site-calling workflows found 23
  with neither `-f` nor any ok-assertion (a floor: multi-line `curl \` continuations are missed), and the per-workflow
  `conclusions` are what separate latent debt from a live outage.

**A check whose failure path crashes can never turn red — exercise the fail path, not just the output.**
A gate that compares a `--since` ISO string against file mtimes died every run with `TypeError: can't
compare offset-naive and offset-aware datetimes` *before* its verdict logic ran, so the flag meant to
fail on mid-run edits always exited 1 with an empty report — a gate that cannot reach its comparison is
a gate that cannot fail. Parse timestamps and make them tz-aware when naive (compare in UTC: attach
`tzinfo` if the parsed value has none), then prove the fail path returns its designed exit code (e.g.
9), not merely that the tool prints a label. A regression test that only checks the output text would
pass on the broken build; assert the exit code of a planted violation.

**A daily aggregate row that hardcodes its gate's return code is a blind row.** When the suite that runs
a witness records `("concurrent edits", 0, ...)` regardless of what the witness returned, a detected
UNLEASED mid-run change can be printed and still leave the day green. The row must carry the subprocess's
actual returncode; a column that always reads 0 is decorative, and the gate it names is not gating.

**A mid-run change should be attributed to the row that consumed the file, not listed as a coincidence.**
A suite that runs dozens of checks and then reports "4 code files changed mid-run" names edits that may have
had nothing to do with each other — the harm is not "a file changed while tests ran", it is "a specific
check read that file while it was half-written". Scope the finding to what was actually consumed: record,
per row, the code files it executes or imports (the tool script plus its statically imported siblings);
snapshot every tracked code file at the start and end of the run; and invalidate a row by name only when a
changed file is in that row's used set (force its rc non-zero and print "<row> read <file>, which changed
under it"). A change to an unused file stays informational; a run with no overlap stays silent. Attributing
a subprocess call to its owning row in a hand-written orchestrator is mechanical: parse the orchestrator's
own source and associate each `subprocess.run([PY, "tools/X.py"])` with the following `results.append((name,
...))` — no need to edit every call site. Where a row has already hashed a file, a later change invalidates
that row's result rather than merely being noted.

**Name-resolution checks must use an AST, never a regex.** A naive `for Y in` scan misses tuple unpacking
like `for a, Y in ...`, so a guard that "proves" every `X.extend(Y)` resolves will pass a module that binds
`Y` only in a `for a, Y in` target — exactly the bug class it exists to catch (the same reason py_compile
is not a gate: names bind at call time). Walk the AST, collect every binding target (assign, for/with
targets, args, function defs) in module and enclosing-function scope, and assert the symbol resolves in one
of them — this is the same AST discipline as `scripts/check_gate_bypass.py`.

For the full taxonomy — including which failure mode hides which, and the scratch-copy recipe for
exercising all three exit paths of a gate tool before trusting its verdict — see
`references/verifier-integrity.md`. For making a document that describes an interface (topics, fields,
cron ids) prove itself against the code, see `references/document-contract-checks.md`.

## Checklist

- [ ] Concurrency/trigger census parsed comment-aware (whole-line `#` skipped, trailing comments stripped outside `${{ }}`), naive vs real counts published when they differ
- [ ] Any "fixed on main" claim checked for branch copies still carrying the old trigger/cancel value, with sample size and interval
- [ ] File lists from `compare` treated as truncated at 300 before computing overlap
- [ ] Orchestrator `run()` calls counted against the number whose exit code reaches a decision
- [ ] Publish gate checked for input-side coverage (submissions/ledger committed on a refused run) and `[skip ci]`
- [ ] Terminal statuses checked for monotonicity across two regens, not just counts for collapse
- [ ] Any "committed keeps X" claim verified against the blob at `main` and at the pinned ref (sha + generated_at)
- [ ] Commits-per-run-duration computed and stated
- [ ] Status-less-exit scan split by signature (single-row = finding, list-level = review list), and the scan not keyed to one variable name
- [ ] Token-scope census taken: default permission, `write-all`, `pull_request_target`, `workflow_run` refs, approve+merge pairs
- [ ] Force-push / `reset --hard` hits read in their step context and refspec before being called destructive
- [ ] Any run-window audit's span printed; thresholds checked against it
- [ ] Zero-job cancellations counted separately from failures
- [ ] Notification path checked per failing workflow
- [ ] Failure logs sampled for an actionable message, not just an exit code
- [ ] Coverage of the deciding module read from the run log
- [ ] Every red run whose log shows `0 failed` traced to a non-test gate (coverage floor, argument parse, install) before being called a test failure; floor value compared to the measured `TOTAL` percentage
- [ ] `reports/` searched for prior art before filing a defect as new
- [ ] Duplicate implementations of the same gate diffed by consumed keys/floors, not by parity verdict
- [ ] Status loops scanned for early exits above the first verdict assignment (`scripts/check_gate_bypass.py`)
- [ ] Ordering defect proven with relative line numbers at the pre-change and current refs
- [ ] Parity/committed baseline re-measured against the CURRENT input, residual isolated by one-parameter flips
- [ ] After a fix, verified the previously-skipped steps executed and quoted the executed-test count
- [ ] REST vs GraphQL budget stated from `rateLimit`, and REST sweeps cached (second run `cache_hit=True`)
- [ ] A sweep whose rows all came back empty checked for spent-quota error bodies before being read as "nothing to report"
- [ ] Findings consolidated into one register with a LIVE/LATENT/STRUCTURAL/FIXED status, re-verified at consolidation time
- [ ] Every publisher of each site enumerated, and the duty cycle measured as `next rival publish − deploy`
- [ ] Deploy verification scheduled as a separate later job, and each publisher asserts the other's critical URL
- [ ] Each generated page's directory grepped across the uploader set **and** its public URL probed
- [ ] All deploy hosts (plus mirrors) probed before calling an outage; the authoritative host named
- [ ] Intervals computed from ascending-sorted API lists, and the model stated as a testable prediction
- [ ] Baseline window measured first (success %, failures, concentration) and stated before any findings
- [ ] Per-group rollups reconciled against the run-level count; null/in-progress conclusions in their own bucket
- [ ] Completed patches verified by applying the diff and re-running your own checker, not from the summary
- [ ] Every hunk's before/after read, grouped into intended / no-op / inverted; duplicates already on the tip noted
- [ ] Patch work committed to a branch before a card completes — a cleaned workspace destroys unpushed edits
- [ ] `tests/` grepped for every workflow filename before changing a declared value, even one that is behaviourally dead
- [ ] Any "green" verdict reported with its timestamp and how long it held
- [ ] "Is this the fix?" answered with passed-count arithmetic (main vs PR head), and the defect question answered separately
- [ ] Declared-registry vs emitted-artifact unit counts compared (`len(doc) == len(REGISTRY)`)
- [ ] A PR's red check matched against its run `head_sha` and the PR `headRefOid` (stale-run ruled out) before calling it a blocker
- [ ] Before recommending a fix: `git log -- <test file>` on the tip, and the test file's size/markers compared branch-vs-main (rebase lag vs real regression)
- [ ] Same-named checks disambiguated by run id + workflow name
- [ ] PR red checks in the argument-parse class ruled out: base-branch workflow YAML vs the PR head's copy of the script it invokes (flag/byte comparison across all open heads, stale-evidence branches named)
- [ ] Phantom protected-path deletions proven with the merge-base / base-tip / head existence matrix
- [ ] A guard fix that resolves a merge base also deepens the caller's fetch (checkout + base fetch) and fails closed when it cannot, proven at depth 1 and depth N
- [ ] Fix verified by re-extracting the function at the merge commit (ordering delta stated), not by the merge event
- [ ] Every derived count has an observable upper bound asserted against it (e.g. clusters ≤ distinct dates)
- [ ] Each gate's trigger identified and its real coverage counted (opt-in parser, default-off config, path filter)
- [ ] Tests asserting over non-Python subjects (`.github/workflows/**`, `docs/**`, `scripts/**`, artifacts) checked against their executing workflow's `paths:` — subject absent from filter means the edit it polices never fires it; a test in `paths:` but never executed is theatre
- [ ] Merge order published: open-PR file sets intersected against the merged tip and against each other
- [ ] Every PR's `base.sha`/`head.sha` read before calling an overlapping pair a duplicate (stacked children inherit)
- [ ] Conflicts measured with `git merge-tree --write-tree`, parsed for paths (Auto-merging/CONFLICT notice lines dropped) rather than counted by line
- [ ] Any "X supersedes Y" claim checked against the resulting values at main vs each head, not by merge cleanliness
- [ ] `behind_by` reported beside conflict state; a green on a stale head not read as a merge verdict
- [ ] Hazard counts published as a funnel (heuristic → structural → observed runs) with the stage named
- [ ] Runs filtered to `branch=main` (or `event`/`head_branch` printed per row) before any claim about "runs" or a stacked queue
- [ ] Commits-per-run ratio computed over commits matching the workflow's `paths:` filter, or labelled as repo churn
- [ ] Conditional concurrency guards classified always-false vs always-true against each workflow's `on:` block
- [ ] A fix's blast radius intersected with the rows whose inputs actually changed, before attributing the rest to it
- [ ] Any counterfactual field (`*_would`, `*_t_only`) confirmed as not applied by reading the function that writes it, and its bias direction quoted
- [ ] Guard helper extracted from the diff and run against unpatched + patched files when the checker cannot run standalone
- [ ] Aggregate delta decomposed into its causes (one number, one cause is the exception) before quoting it
- [ ] Every gate read for a skip that is conditional on its own subject; rows whose evidence count FELL fail before the property checks
- [ ] A red job's blocking verdict separated from the gates that are merely invisible, and the skipped-on-every-run steps named
- [ ] Queue reaper: 202 accepted, orphans vs group-blocked separated, pagination driven by `total_count`, per-workflow timeout floor, test workflows excluded
- [ ] Every freshness/marker check exercised in BOTH directions — shown to pass on a good state and fail on a bad one, not merely observed to fire
- [ ] Status-code collections asserted (any non-2xx → `::error` naming the URL), and dead URLs removed from the list rather than checked forever
- [ ] Each deploy host's payload compared (length + `generated_at`), not just its HTTP status
- [ ] Tri-state gate: all three states written by one writer, and the drift→unreadable chain tested so a history field cannot copy a stale `true`
- [ ] Push-race retry delay compared to the measured commit interval before calling the failure flaky
- [ ] Report and tool agree on the same run (`queued stuck` vs `stale > N m`); the number a human reads comes from the source the tool's own docstring recommends
- [ ] Hand-listed coverage sets (directories, file lists) replaced with computed ones, and `compiled/total` printed
- [ ] Every gate writes its count to `$GITHUB_STEP_SUMMARY`, and each skip (`no changed files`, unfetchable base) emits `::notice` so a green data-only push cannot read as "checked"
- [ ] Shallow-clone base fallback uses `rev-parse --verify --quiet 'HEAD~1^{commit}'`; the base string in the log is one sha, not `HEAD~1` plus a sha
- [ ] Guard-fix fetch depth is a deepen-until-reachable loop with a stated cap, sized from the highest `behind_by` in the open-PR set, and measured by probing depths in a throwaway repo
- [ ] Outbound site URLs extracted and probed, with 403 counted as alive and the workflow's own upload-then-fetch probes excluded from the dead-dependency count
- [ ] Every production-endpoint call asserted (`curl -f`/`--fail-with-body` or a parsed-key `::error`), and a 0-row summary fails instead of printing
- [ ] A gate's fail path exercised (planted violation returns its designed non-zero exit code), not just its output text — a crash before the comparison (e.g. naive vs aware datetime) means it can never turn red
- [ ] Daily aggregate rows record the subprocess's actual returncode, never a hardcoded 0 for the gate they name
- [ ] Mid-run edits attributed to the row that consumed the file (per-row used-script set ∩ mid-run-changed), with the row invalidated by name; unused-file changes stay informational
- [ ] Name-resolution checks (undefined names, extend-block guards) built on an AST walk, not a regex that misses `for a, Y in` tuple targets
