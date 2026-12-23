# Validating workflows by log content

A conclusion is a claim; the log is the evidence. When the task is "prove every workflow is
healthy" (not "which badge is red"), classify from log text and treat the conclusion as a hint.

## Rule 1: a green badge is not a validation

Scan the logs of SUCCESSFUL runs for error markers before retiring them. Measured on one sweep:
of 22 workflows with green runs, **3 contained real errors inside the badge** — a `git pull` that
refused to run (`fatal: refusing to merge unrelated histories`) leaving the job with nothing
committed, and a `python: can't open file` that the step's `|| echo "(non-fatal)"` swallowed.
Retire only after the log is clean, or you will mark broken work as done.

## Rule 1a: split conclusion, branch, and log review

A full registry needs three independent axes before any workflow is called healthy: the latest
conclusion, the branch that produced it, and whether the log was reviewed. Use these buckets in the
report:

| Latest conclusion | Branch | Log reviewed | Bucket |
|---|---|---|---|
| success | `main` | clean, no hard error, no required skip | `HEALTHY_MAIN` |
| success | feature/PR | any | `HEALTHY_BRANCH` — not proof for `main` |
| success | any | hard error, failed fail-open step, or required step skipped | `FALSE_GREEN` |
| success | any | not reviewed | `UNCHECKED` |
| failure/timeout/startup_failure | `main` | any | `FAILED_MAIN` |
| failure/timeout/startup_failure | feature/PR | any | `FAILED_BRANCH` |
| any | any | workflow disabled | `DISABLED_*` |
| no run | — | — | `NEVER_RUN` — split reusable/manual from a gap |

Do not merge these buckets into one "healthy" count. A registry can be mostly conclusion-green and
still have only a handful of log-clean workflows. Quote the denominator and the log-coverage number
alongside every green count.

## Rule 2: build the error pattern in two layers, or the counts lie

Match both:

1. explicit annotations — `##[error]`, `##[warning]`;
2. exception/transport signatures — `Traceback (most recent call last)`, `\w+Error:`, `fatal:`,
   `command not found`, `No such file or directory`, `exit code [1-9]`.

**Never add a bare `Failed to ` alternative.** In any repo that calls external APIs, the commonest
line in the whole log is `Failed to fetch https://...` logged at WARN level by a retry helper.
Matching it fabricated roughly ten "errors" per workflow and inflated a defect tally by a third.

## Rule 3: strip ANSI before any line-anchored filter

Logs carry colour codes, so a source line arrives as `\x1b[36;1mexcept ImportError as e:`. Any
filter keyed on `^\s*(except|import|from ...)` **silently never fires**, because the line starts
with ESC, not whitespace. Strip `\x1b\[[0-9;]*m` from the line first, then test.

Symptom that you hit this: the same workflow keeps reporting the same inflated count after you
"fixed" the source filter — the filter never ran.

## Rule 4: skip echoed source code

The `run:` block is printed verbatim into the log, so `except ImportError as e:`, `raise ValueError(`,
and `import x` appear whether or not they executed. After stripping ANSI, drop lines that look like
source (`^\s*(except|try:|import |from \w+ import|raise |def |class |elif |else:)`). Without this a
workflow whose only sin is having a `try/except ImportError` reports 19 errors.

**This includes `::error` annotations that are guard arms, not failures.** A script that prints its own
`::error` when a condition trips puts those strings in the log for *every* run, so counting `::error`
fabricates reds. Check the surrounding line: inside `echo "::error::..."`, `print(f'::error...')`, a
heredoc, or an unselected `case` arm (`2) echo "::error title=...::RED ...";;`), it is source. Only the arm
that actually ran counts, and the same block usually has the success arm (`##[notice]GREEN`) next to it.
Comment lines inside `##[group]Run` blocks describe OLD bugs — `` # "[external] fetch failed: No module
named 'yfinance'" and then exited 1 `` documents a fix, it is not a failure.

## Rule 7: a commit line proves the producer ran, not the consumers

`[main abc1234] <subject>` plus a green badge means one step wrote one file. It says nothing about the
rest of the job. Check every write path before calling the run healthy:

- **The product IS a verdict** (gate, circuit breaker, audit, threshold check): read the verdict line, not
the commit. Measured failure: the breaker iterated the JSON envelope (`{test_date, results: {...}}`)
instead of `results`, and read `win_rate` while each strategy row exposes `win_rate_pct` (0-100) — every
row compared as `0.0% < 0.45`, the log said "breakers triggered", and the run stayed green for weeks.
- **Multiple writers** (DB push, outcome resolution, publish, notify): `continue-on-error: true` on one of
them makes it unable to affect the conclusion while a different step supplies the commit you are reading.
Search the job for `continue-on-error` and judge each writing step separately.

## Rule 8: artifact-delivered products have no commit

A job that uploads an artifact (`Artifact <name> has been successfully uploaded`) commits nothing, so a
commit-based heuristic calls it a no-op. Look for the artifact line before concluding nothing happened,
and check the artifact's size — a 200 KB "database snapshot" is an empty-header stub, not a backup.

## Rule 9: `workflow_call.secrets:` left empty invalidates the whole file

Commenting out the last entry under `workflow_call: secrets:` leaves `secrets:` null, and GitHub reads the
file as an **invalid workflow**. Signature: every push creates a run named after the *file path*
(`.github/workflows/x.yml`) with **zero jobs** and no log — `gh run view <id> --log-failed` answers
`failed to get run log: log not found`. A "zero-job run" guard failing on a busy repo is usually this, not
concurrency. Fix by deleting the `secrets:` key entirely, not only its children; a `workflow_call` secret
must also be a mapping (`required`/`description`), so assigning `""` to disable it is itself invalid
(`secret of workflow_call event is scalar node but mapping node`).

## Rule 10: verify the trigger before trusting a "scheduled" denominator

A registry row or tracking sheet can claim `schedule` while the workflow has no schedule trigger at all —
deploy scripts on `workflow_dispatch`/`push`/`workflow_run` are the usual offenders. Check for
`^\s{0,6}schedule:` and a `cron:` in the file before counting it, reclassify the mismatches, and restate
the denominator: a "297 scheduled workflows" population measured out to 275, of which 265 could run on a
cron at all.

## Rule 11: compare run ids, not file mtimes

When two reviews disagree, the newer **run** wins. Evidence citing an older run id is stale the moment a
later completed run exists, and propagating it turns a fixed workflow into a permanent red. Re-adjudicate
from the newest completed run and record both ids (`run_ids: [old, new]`) so a reversal is auditable.

## Rule 12: paginate the registry endpoints

`/repos/{repo}/actions/secrets` and `/repos/{repo}/actions/workflows` are paginated (default 30, max 100).
A first page of 30 made an existing secret look missing; a two-page assumption truncated a 435-workflow
registry at 200. Loop `?per_page=100&page=N` until a page returns empty, and prefer the `total_count` the
workflows endpoint returns over counting what arrived.

## Rule 5: retire only with a CURRENT archive

Keep a ledger per workflow: `{workflow: {run, verdict, archive_is_current}}`.

| log clean? | archive current? | action |
|---|---|---|
| yes | yes | retire |
| yes | no (`stale-clean`) | one fresh run — the clean log describes older code |
| no | any | stays in the queue with its top error |
| no archive | — | needs a run before it can be judged |

A green run **on your verification branch** retires work immediately: it executed the code you
are validating. Do not re-run anything already green on that branch.

## Rule 6: attribute each red to its runner before assigning a fix

A red is not evidence of a code defect until you know where it ran. See
`self-hosted-runner-parity.md` Rule 1 — one poisoned workspace produced seven "defects" that all
went green on a clean runner with identical code.

## Reporting shape

Four buckets — `CLEAN` / `WARN` / `ERRORS` / `NO-ARCHIVE` — as counts, then a table of the top
errors with one representative line each. State the denominator (workflow files, not runs) and
quote how many were retired by log rather than by badge, because that is the difference the
user cannot see.
