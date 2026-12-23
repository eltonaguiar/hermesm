# Verdict contract and the deterministic classifier

Two artifacts a fleet needs before N agents can review in parallel without contradicting each other:
a **classifier** that turns workflow YAML/artifacts into counters, and a **verdict enum** that a row
must use. Neither is bureaucracy — measured across six subagents over 331 workflows, free-form
verdicts produced 33 distinct label strings and 85/331 (26%) disagreement on a binary fact.

## 1. Classifier counters (objective; no judgement words)

Per workflow, count from the parsed YAML (not from prose, not from a log):

| counter | why it matters |
|---|---|
| `run_steps`, `coe_steps`, `coe_pct` | share of steps that ignore failure |
| `swallowed_tail` | run block whose **last** line is `\|\| true`, `\|\| echo`, `; true` |
| `warn_where_error` | `::warning` emitted by a step whose name is a gate/verify/health/fail word |
| `fail_signals` | `exit 1`, `sys.exit(1)`, `raise SystemExit`, `::error` |
| `masked_gates` | a step with an error-signal body that is itself `continue-on-error: true` |
| `heavy_installs`, `pip_cache` | `pip install` of requirements/pandas/numpy/scipy/torch/… with no `cache: pip` |
| `slow_clone` | `fetch-depth: 0` without `filter: blob:none` |
| `job_timeouts`, `cancel_in_progress`, `pushes` | writer + cancellation interaction |

Derived classes (counters only): `MASKED_STRONG` (≥60% of run steps are continue-on-error **and** no
fail signal anywhere), `MASKED_GATE` (the only fail signal sits inside a masked step), `MASKED_WEAK`
(no fail signal elsewhere), `FAIL_CAPABLE`, `NO_RUNNABLE_STEPS` (no `run:` at all).

Two properties make the output usable: it is **reproducible** (same YAML → same counters) and it is
**re-checkable in seconds**, which is what a disputed verdict needs.

## 2. Verdict enum (reject anything else)

- `REAL_DEFECT` — fails, or is green while its output is broken, in code/workflow we control.
- `MASKED` — green because a step swallows the failure (`continue-on-error`, `|| true`, `::warning` where an error belongs).
- `KNOWN_OWNER_GAP` — correct-by-design failure needing an out-of-band action (secret, host config); must name the action and owner.
- `UPSTREAM` — the producer lies (`ok:true` with an empty payload); our workflow behaved correctly.
- `PARTIAL_PUBLISH` — the run produced the artifact and delivered it to ONE surface but not the one consumers read
  (a push lost after its retries with `data is on disk + FTP'd`, so the git copy other jobs read never got it). Not
  green — the product is absent from the surface that matters — and not `REAL_DEFECT` either: the workflow's own work
  succeeded. Fix is contention (one writer per generated path, conflicts on `add/add` files) plus making a lost push
  an `::error` when git is the consumer surface.
- `TEST_STALE` — the test asserts a policy the code deliberately changed.
- `INSUFFICIENT_EVIDENCE` — the run is green and the log holds **no step body at all**: only checkout config,
  credential teardown, `Cleaning up orphan processes`, `Evaluating <job>.if`, `Result: true`. Nothing can be shown to
  have run and nothing can be shown to have failed. Do not promote it to green on "exited 0" and do not call it red on
  absent evidence; the row says what is missing and what the step must print. Same fix as case 4 in §5.
- `FALSE_POSITIVE`, `BY_DESIGN`, `NEVER_RAN`, `GREEN_VERIFIED` — compatibility tokens for an existing corpus.

`MASKED` and `TEST_STALE` are the two that keep getting collapsed into `REAL_DEFECT`. They are not
the same fix: one edits the workflow, the other edits the test, and the evidence that separates them
is `git log -1 <head_sha>` — read the commit that produced the run before calling a failing
assertion a defect.

## 3. Evidence contract per reviewed row

1. **Run anchor** — `run_id`, `attempt`, `head_sha`, `event`, `conclusion`. No anchor, no verdict.
2. **Quoted evidence** — log quotes are asserted literal substrings of that run's ANSI-stripped log; elided quotes (`…`) rejected. YAML/JSON/command blocks are exempt from the log-substring rule.
3. **Verdict** from §2, exactly.
4. **Fix proposal** + whether it is code, workflow or owner action. Optional only for `BY_DESIGN` / `GREEN_VERIFIED`.
5. **What could not be verified** — always present.

Enforce 1-5 with a validator before publishing; a validator run on six sections caught four of my own
before any peer read them (ANSI escapes, an elided quote, an artifact JSON used as log evidence).

## 4. Grading a subagent report

- Compare only the fields that are **binary and mechanically derivable** (cache present, depth, timeout, code count). Narrative verdicts are not gradeable; that is why the classifier exists.
- Re-check every disagreement against the artifact by hand before reporting a rate. In one wave all 12 hand-checked disputes went to the classifier, and the disagreements were systematic per seat (two seats over-flagged any `pip install`, two looked for the cache key in the wrong place, one used a different column layout).
- Report per-seat agreement, not a single average: a seat at 55% and a seat at 87% need different follow-ups.

## 5. Green-but-inert: the detector the badge cannot give you

`GREEN_VERIFIED` requires evidence that the run *did* something. A `success` conclusion plus a clean log only
proves nothing crashed. Three mechanical checks catch the green-but-inert class, and all three need at least
**two consecutive runs** — one run cannot distinguish "produced nothing" from "a quiet day":

1. **Identical self-reported counters across runs.** When a workflow prints its own state block, diff it across
   runs. The same `total_scans` and the same `last_scan` timestamp on three consecutive scheduled runs means the
   job is not recording its own work — an upstream that answers `ok: true` while persisting nothing. Verdict
   `UPSTREAM` (producer lies) or `REAL_DEFECT`, never green.
2. **A work counter pinned at zero.** `Tickers processed: 0`, `rows upserted: 0`, `0 records` on repeated runs is
   not "no results today" — a fetch loop that iterates over nothing reports zero, while a fetch loop that ran and
   found nothing reports its own universe size. Ask which number is zero: the *input* count or the *output* count.
3. **A gate that suppresses the product.** A hold/quality gate doing its job (`HOLD MODE — accuracy 36.2% < 50%
   threshold`), a filter rejecting every row (`0 of 12 picks pass score>=70`), or a `skip` branch taken on every
   run adds up to a scheduled job whose output is always empty. That is `COST_ONLY`/`INERT`: the code is correct,
   the *cadence* is the defect. Name it as a cadence/cost decision for the owner, and never record it as a clean
   green pass — the badge is accurate and the product is absent, and both facts belong in the row.

4. **No step output at all.** Read the whole archive before classifying: if the only lines are the checkout
   configuration, `Removing credentials config`, `Cleaning up orphan processes`, `Evaluating <job>.if` and
   `Result: true`, the job printed nothing — no `##[group]Run …` body, no counts, no artifact line. This is its own
   verdict (`INSUFFICIENT_EVIDENCE`), and it is the worst shape for a **health check / watchdog**, because silence is
   exactly what a healthy run and a broken one both look like. The recommendation is always the same: have the step
   print `checked=N broken=M` unconditionally (zeros included) and fail when the checked count is 0. Four slugs in one
   wave were in this state; a badge-only review would have recorded all four as clean greens.

State which of the three you measured and the run ids you compared. "It looked empty" is not a finding; "identical
counter block on runs A, B, C" is.
