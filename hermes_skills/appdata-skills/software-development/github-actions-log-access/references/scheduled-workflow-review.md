# Reviewing a scheduled workflow — what the write-up must contain

"It is green" is not a review. Every row must answer four questions, because each one has produced a wrong
verdict when skipped.

## 1. Performance — split queue time from run time

Report cap / max / median minutes over the last ~8 scheduled runs, then separate the two clocks:

- queue = `run_started_at − created_at` (time waiting for a runner)
- execution = `updated_at − run_started_at`

A run can be 22 minutes long with only 10 minutes of job execution — quoting the total as "slow job" is wrong,
and the queue figure is itself a finding (measured: 12m9s of queue on a workflow whose median run is 1.6 min).
Read max against the median: `median ≈ 1 min, max ≈ cap` is an intermittent hang, not a heavy job;
`median ≈ 0.8 × cap` is AT_LIMIT and will start being cancelled as data grows.

## 2. Caching — check it, never assume it

Grep the workflow for `cache: pip` on `setup-python` and for `--no-cache-dir`. State how many of the batch use
it (measured: 1 of 10). Re-installing dependencies every run costs 8–60 s per job and is the cheapest saving on
the longest ones; "no defect" is still worth writing down so the next reviewer does not re-derive it.

**Do not decide caching from a log grep — it is wrong in BOTH directions.** A `setup-python` step with
`cache: 'pip'` caches pip but prints no line containing the word "cache", so a grep scores it `NO_CACHE` on a
workflow that IS cached (verify against the YAML, not the log). Inversely a comment such as
`# 'Cache save failed ... pyarrow/fastparquet'` matches a "Cache save failed" grep yet is inert script text,
not a runtime failure. Decide from the workflow YAML (`actions/cache`, `setup-python cache:`) and quote the
surrounding line before calling any cache hit a defect — a false "cache broken" flag wastes a fix cycle.

## 3. Skipped runs — count them and name the mechanism

Count `cancelled` across the inspected runs, then attribute each:

- annotation `The job has exceeded the maximum execution time of Nm0s` → killed at its own cap
- a `concurrency:` block with `cancel-in-progress: true` → superseded by a newer run
- no `concurrency:` block at all → a late schedule piles up behind a stuck job instead of replacing it

`skipped` post-steps (`Post Set up Python`) appear only in cancelled runs and evidence nothing themselves.

## 4. Evidence class — say whether the log was pulled

Tag every verdict `log-verified` (step timings or log lines) or `conclusion-only` (run list / UI durations).
Only `log-verified` rows may be marked done; the rest keep their numbers and stay open. Writing "reviewed" over
a conclusion sweep is the failure this label exists to prevent.

**A sweep must not advance its own done-set on a fetch FAILURE.** If the runs fetch returned 403 / rate-limit
(core 0), or any non-200, that row is un-reviewed — filter rows whose result is an error before persisting
progress. Measured: a loop that did `done |= set(batch)` unconditionally after a core-0 hour marked 15 workflows
reviewed that it never read, and the next pass skipped them as done. Advance progress only for rows whose fetch
actually returned data.

## 5. False success — classify the signal before calling it a defect

A green run whose log mentions errors is usually NOT a defect. Triage every hit into one of these before writing a
verdict, because each has produced a wrong "REAL_DEFECT" that had to be retracted:

- **Echoed script text / comments.** The `run:` body and its comments are printed before the step runs, so a
  substring grep counts them as errors. Exclude `echo "…"`, `::warning::`, `|| echo`, `[SKIP]`, and any line whose
  MESSAGE (after the log's timestamp/`\t`) starts with `#`. Test the message part, not the raw line — a timestamp
  prefix defeats a `^#` anchor, so `2026-…Z   # Cache save failed …` reads as an error under a naive pattern while it
  is a pure comment. A bare `Traceback` header, `except Exception:` and `pass` are the same script text.
- **Upstream geo-block / outage — degraded, not failed.** A US-hosted runner calling Binance `fapi` gets
  `HTTP 451 (geo-block)`; the workflow logs dozens of WARNINGs, skips symbols, exits 0. A real (systemic) problem
  worth fixing — route via a non-US endpoint/proxy or mark the path best-effort and stop retrying 451 — but label it
  `UPSTREAM/degraded`, never "green healthy".
- **A guard that fails because it found something is the guard working.** A step that prints findings then exits 1
  under `FAIL_ON_FINDINGS` (large-blob / branch-bloat guard, duplicate guard) is reporting a REAL condition. Read its
  own summary (bytes / branch count wasted) and fix the SOURCE (prune branches, gitignore + `git rm --cached` the
  `.db` / large JSON), never raise the threshold. `FAIL_ON_FINDINGS: true` + a findings list = intended red.
- **The one real false success:** success conclusion + a step that emitted `##[error]` yet exited 0 with a caught
  `TypeError` / `OperationalError` / `FTPError` in the log — that masked failure is the defect to record.

## Verdict vocabulary for a recently-fixed workflow

`RED->REMEDIATED` exists so a real historical defect is neither re-reported as live nor excused: the failing
runs predate a specific fix commit and post-fix runs of the same workflow are green — name the commit and the
guard it introduced. Keep the siblings distinct:

- still live (newest run still hits the cap/hang) → `RED`
- now fails loudly instead of hanging (post-fix runs report a budget-exhausted error) → that is the guard
  working: `GREEN_VERIFIED` with a note, not a regression

## Handing the sheet to another agent

When someone else owns the tracker sheet, deliver a paste-ready block: one row per slug with `verdict` and a
short `comment` in the operator's voice — what ran, the numbers, what was fixed and by which commit, and the one
thing still worth changing. Name any extra columns worth adding (e.g. `runner_queue_minutes`, `pip_cache`). Keep
the numbers; do not paraphrase evidence into praise.
