# Counting runs so phantom failures never reach a fail%

A fail% derived from `conclusion` alone mixes three populations. Bucket every run by `(conclusion, jobs>0)`
before quoting any number, and say which buckets you found.

## The three populations

| conclusion | jobs | meaning | counts as |
|---|---|---|---|
| `failure` | 0 | never executed — workflow-definition parse error, or discarded at the queue by `cancel-in-progress` | **nothing**. No log exists |
| `cancelled` | any | superseded before finishing | **nothing**. Carries no verdict |
| `failure` | >0 | ran and failed | a defect signal |

`GET repos/{o}/{r}/actions/runs/{id}/jobs` gives the count. `jobs: 0` is the tell; treat
`failure + 0 jobs` as `NO_VERDICT_NEVER_RAN` in the schema, never as a failure.

This is the mirror of "a green badge is not evidence": **a red badge with no job is not a failure.**

## Diagnosing a `failure + 0 jobs`

1. Fetch the run page (or its check-runs) — a parse error surfaces as `error in your yaml syntax on line N`.
2. Fetch the workflow file **at the run's head sha**, never at `main`. A file repaired on `main` afterwards
   parses clean and hides the cause; comparing head to `main` is what separates "still broken" from "was broken".
3. Grep that sha's file for `<<<<<<<`. Committed conflict markers are the most common cause of a whole
   workflows directory failing at once, and their line numbers vary per file, so sample several files rather
   than accepting one clean parse as proof.

## Branch pushes are a run amplifier

One push to a non-default branch can create **one run per workflow file in the pushed tree** — hundreds from a
single event. Measure before proposing trigger changes:

- `GET repos/{o}/{r}/actions/runs?branch=<branch>&per_page=100` → `total_count`, then group by `head_sha` and
  `conclusion`. One sha plus hundreds of runs plus `mean duration < 0.02 min` is a phantom burst, not traffic.
- Sample 100-run pages and group by `(event, head_branch)`; report the time span the sample covers. A 300-run
  sample can span only minutes in a hot repo, which is itself the finding.

Do not reach for `branches: [main]` as the fix until the trigger semantics are verified: a workflow whose file at
the pushed sha declares no `push` trigger can still receive a push run, so a branch filter does not provably bound
the blast radius.

## Required status checks need unique check names

Required checks match by **context name**, so duplicated `jobs.*.name` values make a required-check policy
inexpressible — `scan` on 25 workflows cannot say which one must pass.

- Audit names first: load every workflow file, collect `jobs.*.name or job_id`, count duplicates.
- If a name repeats, give the gate job an explicit unique `name:` **before** proposing the required check, and
  land that rename as its own change.
- Never add a context that has not reported yet: GitHub blocks every merge until it appears. Sequence is
  rename → observe one run reporting the new name → then add it to the ruleset.

## Log retrieval order of preference

Run-level archive first: `GET repos/{o}/{r}/actions/runs/{id}/logs` returns a zip whose members are per-step text
and are usually complete. The per-job endpoint (`.../actions/jobs/{job_id}/logs`) can return **0 bytes** on the same
run. Zero bytes plus zero jobs means nothing ran — stop looking for a log.
