# Green-but-dead workflows: success that did no work

A job's `conclusion` is a claim about exit codes, not about work performed. A step that fails to
import, is caught as non-fatal, and prints a warning leaves the run `success` with zero output. Triage
that treats the conclusion as the verdict will mark such a workflow fixed forever.

## The three states

| state | evidence | action |
|---|---|---|
| red | conclusion failure; a failed step and an error line | normal repair |
| green, working | conclusion success **and** the step's expected output line present | close it |
| green, dead | conclusion success, but the log shows an import/module error, `non-fatal`, a swallowed exception, or the step produced no output at all | repair the wiring, then re-verify |

## Detect it on a green run

1. Take the last run **on the default branch**, not the latest run overall (see branch-blind below).
2. Read the log of the step that is supposed to do the work, not only the workflow conclusion:
   `gh run view <id> --repo <o/r> --log` and grep for `No module named`, `ModuleNotFoundError`,
   `non-fatal`, `WARNING:__main__`, `skipped`, `no-op`, plus the positive line the step should print.
3. Absence of the positive line is the finding. Measured shape: `python pkg/send_health_score.py`
   printed `WARNING:__main__:Health score send error (non-fatal): No module named 'pkg'` and the run
   was `success` — five consecutive main runs, no health score ever computed.

## The systemic cause and its guard

A step of the form `python path/to/script.py` where the script imports a repo package needs the repo
root on `sys.path`. Without a workflow-level
`env: PYTHONPATH: ${{ github.workspace }}` (or `-m` execution), the import fails, the step's own
`try/except` swallows it, and the job reports success.

- Ship a guard that scans every workflow for `python <path>.py` invocations, resolves the package that
  each script imports, and reports the invocations whose env does not provide the repo root at step,
  job or workflow level. Report `N invocations checked, M violations` — a guard that prints only
  violations cannot show it looked at anything.
- Prove the guard bites: strip the PYTHONPATH from one workflow and require a non-zero exit that names
  the workflow and step; restore and require zero.
- Fix only the flagged workflows; do not rebuild a stale PR that predates a dozen merges. Re-deriving
  the same remedy against the default branch (guard + tests + the N violating files) is faster and
  conflict-free compared to resolving a diverged branch, and it lets the old PR be superseded cleanly.

## Before declaring a schedule dead, read the cron

`cron: '55 15 * * 1'` is Mondays only: a Monday run plus a quiet Tuesday is a healthy schedule, not a
dead one. Always quote the expression and compute the next slot before writing "stopped firing".

A fix merged **after** the last run of a scheduled workflow cannot be judged until the next slot. Call
that state *fixed-pending* and say when it becomes verifiable; never let it read as verified.

## Branch-blind trackers report the wrong colour

A tracker that stores one "latest run per workflow" without the branch will keep calling a workflow
red because the newest run was a push on a PR branch, and will keep calling another green for the same
reason. Every scheduled-workflow verdict needs `runs?branch=<default>` (or a stored branch column plus
a main-only view). Two independent views are worth keeping — repo-wide for push noise, main-only for
scheduled health — and the count of each should be reported separately rather than reconciled by hand.

## Silent-error rows are the real backlog

When the collector starts persisting "run succeeded but logged an error" rows, that table — not the
red list — is the quality backlog: a long tail of green runs that print errors nobody reads. Report it
as its own class (`silent_errors`, grouped by workflow and job) instead of folding it into failures.
