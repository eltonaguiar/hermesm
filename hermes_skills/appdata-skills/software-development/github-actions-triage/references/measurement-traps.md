# Measurement traps when auditing a busy repo's Actions estate

Rules for deciding *whether a CI measurement means anything* before reporting it. Each one is a
trap that produces a confident wrong answer; the fix is a different measurement, not more prose.

## 1. Check the instrument's window against its own threshold

Before believing an audit that reports empty buckets ("nothing stuck", "no long runs", "no
failures"), compute the span of what it actually scanned.

**Rule: a sampling window must be at least 3x the largest threshold it tests, and the artifact must
print the span and the event rate.**

Why: a count-based scan (`runs_scanned: 400`) silently becomes a time-based scan on a high-volume
repo. At a few hundred runs/hour, 400 runs is under two hours, so a 90-minute threshold is reachable
only for runs created in the first few minutes of the window. The audit is correct and useless at the
same time, and a reader sees empty arrays and concludes health.

Fix: scan by `created_at` window (`since=T-24h`) rather than by count, and fail the audit when the
window is smaller than its thresholds. A second pass over completed runs older than the window is
needed for long-queue events.

## 2. Queue wait predicts the verdict better than anything inside the run

Measure `run_started_at - created_at` (queue) against `updated_at - run_started_at` (duration) per
run before attributing failures to code. On a saturated estate the separation is total: runs that
started immediately fail at the normal rate, runs that waited more than a minute fail ~100% of the
time. Report queue p50/p90/max alongside the pass rate; a run that waited 40+ minutes then executed
for 7 minutes tested a tree that was already history.

## 3. Compute commits-per-run-duration before calling CI a gate

`commits/hour ÷ (60 / run_duration_minutes)` = commits landing per run. Above 1.0 the gate is a
sampler: every green run is a green snapshot of a stale tree. This single ratio explains, without
further investigation: low pass rates, superseded/cancelled runs, red-then-green flip-flops on the
same code, and "fixed" findings that reappear.

When the ratio is above 1, stop writing findings against individual runs and say the write rate is
the defect. Remedies that address it: batch the auto-committers into one writer, gate on an explicit
pinned SHA plus a `HEAD == checked-out SHA` assertion, publish commits-per-run-duration as a health
metric, or gate nightly on a frozen tip.

## 4. A cancelled run is not evidence for or against the code

Count `conclusion == cancelled` with **zero jobs** separately. These never executed a step, so they
belong in neither numerator nor denominator, and their SHAs were never evaluated at their own head.
Verify by checking whether each cancelled SHA has any completed run at that head; also confirm the
SHA is an ancestor of the branch (a diverged SHA means a force-push, which is a different story).

When a workflow's own comment claims "main runs now queue and are allowed to finish", treat that as
a falsifiable claim and test it: zero-job cancellations of push runs falsify it even when
`cancel-in-progress` is scoped to pull requests.

## 5. Distinguish "no notification" from "no diagnostic"

Two independent gaps, both invisible in a green summary:

- **Unannounced.** Scan workflow YAML for any failure-notify mechanism (mail, Slack, Discord,
  webhook, issue creation, Telegram). A scheduled workflow with none can fail every run forever.
- **Unexplained.** Read `gh run view <id> --log-failed` and ask whether the log contains anything
  beyond `Process completed with exit code N`. Half of sampled failures typically do not. A failed
  step whose log is a few dozen bytes is a defect in itself: the run failed without leaving evidence.

Rank published dashboards by *failing and cannot notify*, not by raw failure count. Cumulative
counts are dominated by historical storms from triggers that no longer exist; always pair a
cumulative ranking with a last-40-runs recency column before naming an owner.

## 6. Read the green run too, not just the red ones

A passing run still has to be checked for what it did not do:

- Collection line (`collected N items / X deselected / Y skipped`) — deselected items never gate.
- Quarantine/visibility jobs: a "non-blocking visibility run" that reports `no quarantined test is
  collectable` executes **zero** tests and exits 0. Empty `RUNNABLE` should be a warning, not a
  notice; print the executed count in the job summary.
- Coverage of the module that makes the decision. A promotion/gate module at low double-digit
  coverage means its failure modes are untested even while the job is green.
- Steps that invoke a script directly (`python tests/test_x.py`) are outside pytest's accounting.
  Confirm the script has a `__main__` runner that exits nonzero on failure (see
  `regression-test-verification`).

## 7. Check prior art before filing a defect as new

Large repos accumulate audits in a reports/ directory. Grep it for the failure class, then verify
**remediation** rather than assuming novelty or assuming the old finding still holds: read the file
the earlier report named and check whether the specific defect is present or fixed.

This cuts both ways. A defect documented weeks ago and still live is a much stronger finding than a
new one; a defect documented and fixed means your fresh observation is a different (probably
structural) cause. When a fix helper has grown into hundreds of lines citing many past runs, that
size and commit count is itself the argument that the underlying condition was never addressed —
mitigation stacks are evidence, not reassurance.

## 8. Attribution: don't stop at the first plausible mechanism

When a symptom appears in several workflows, sample one newest failing run *per workflow* and
classify by the first actionable line. The taxonomy is usually dominated by two or three classes
(push race / missing diagnostic / genuine data failure / assertion), and each class has a different
owner. Reporting "N failures" without the taxonomy sends work to the wrong place.
