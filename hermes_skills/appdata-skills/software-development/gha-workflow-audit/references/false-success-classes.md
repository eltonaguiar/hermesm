# False-success classes (a green run that did not do its job)

Use when assigning or defending a `GREEN` verdict. Each class has a signature visible in the log and a check that
falsifies it. Work top to bottom: the earlier classes account for most false greens.

## The one rule that covers half of them

**A commit (or a written file) proves the PRODUCER ran. It proves nothing about the consumers.** Any workflow with more
than one write path — pick write, DB push, outcome resolution, publish — can commit its JSON while the steps that make
that JSON usable sat under a construct that cannot fail the job. Before calling a workflow green, read the outcome of
every step that writes or publishes, not just the one that left a trace in git.

## Class 1 — `continue-on-error: true` on a write or resolve step

Signature: the step body is `audit_push.py` / `outcome_resolver.py`-style with `continue-on-error: true`.
Effect: DB write failures and unresolved positions never reach the conclusion. The scanner's commit still lands, which
reads as proof of health.
Check: `grep -n 'continue-on-error' <workflow>`; every hit on a step that writes data is a masking site. Removing it is
a deliberate policy change (the job may start going red) — say that when you propose it.

## Class 2 — `git add <artifact> || true`

Signature: `git add path || true`, `|| echo`, or a commit step guarded so a missing artifact exits 0.
Effect: the artifact is absent and the run is green.
Check: list the artifacts the job claims to produce and confirm each appears in the log or the commit. Prefer replacing
`|| true` with an explicit `::warning title=<wf>::artifact missing` — warn, not fail, only where an empty run is
legitimately allowed to produce nothing.

## Class 3 — verdict-producing workflows that never evaluated their verdict

Signature: the job's product IS a decision — a circuit breaker, a gate, a threshold audit, a freshness verdict.
Failure mode: a **field-name / unit mismatch** makes the comparison vacuous. Reading `win_rate` on rows that expose
`win_rate_pct`, or comparing a `0.45` threshold against a `0-100` value, yields "everything fails" or "everything
passes" while the job stays green. Iterating the JSON envelope instead of its child collection does the same.
Check: never accept GREEN for these on commit evidence alone. Find the line that prints the verdict and read it. If it
reports a condition triggered while the run concluded success, that is the defect — and the fix is to assert, not log.

A calibration self-test is the strongest check: a validator whose "known edge" arm and "random" arm come out
statistically identical is broken regardless of what it says about real strategies.

## Class 4 — `::error` strings that are the SOURCE of a guard being echoed

Signature: `print(f"::error title=...")`, `2) echo "::error ...";;`, `echo "::error::Failed to push after 3 attempts"`.
Effect: a grep for `::error` counts them and produces a false RED; the run never failed.
Check: for each hit, decide whether the line is source text or execution output. Case arms, `echo` inside a retry guard,
and python `print()` lines are source. Corroborate with the commit line or the absence of a traceback.

## Class 5 — comments describing an OLD bug

Signature: `##[group]Run # ... No module named 'x' ... and then exited 1` — a run-script comment documenting a failure
that has since been fixed.
Effect: grep-driven review calls a healthy job broken.
Check: install lines in the same log (`Collecting <pkg>` / `Using cached <pkg>`) are the contradicting evidence.

## Class 6 — products delivered as artifacts, not commits

Signature: `Artifact <name> has been successfully uploaded! Final size is N bytes` with zero commits.
Effect: a commit-based heuristic calls a working job a no-op.
Check: treat an uploaded artifact as the product — "no commit" is not "no output".

## Class 7 — connecting to the wrong (empty) database

Signature: `ok:true, db:connected` together with `total:0` / `last_updated:null`, or a config repointed at a sibling DB.
Effect: the endpoint is honest about the connection and wrong about the data.
Check: pair the verdict with counts and the newest timestamp, and cross-check a direct `COUNT(*)` on the DB the endpoint
should read. Two DBs on one account both authenticate; only one holds the schema.

## Class 8 — stale evidence

Signature: a review file citing a run id OLDER than another review's.
Effect: a fixed defect keeps being reported, and a newer regression gets waved through.
Check: compare run ids, never file mtimes or commit order. When two reviews disagree, the higher run id wins unless it
has no log.

## Empty run vs broken run is a real ambiguity

When a step may legitimately produce nothing (`continue-on-error`, an opt-in sidecar), a green run with no product is
indistinguishable from a broken one **by the badge**. Either read the guard's own message ("wrote 0 picks", "scanned 66
signals=0", "module not found - skipping") and classify it as an honest zero or a silent skip, or mark the row
`INSUFFICIENT_EVIDENCE`. Do not upgrade it to GREEN because the badge is green.

## Reporting honesty

Count **log-read verdicts** separately from **verdict cells filled in**. A tracker where most rows carry a verdict only
because someone wrote "recent runs success" is not reviewed — the badge was restated. When quoting coverage, say which
of the two numbers you mean, and prefer the smaller one.
