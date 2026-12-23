# Registry-first Actions audit: classes, cost, and the repair loop

`gh run list` shows the newest N runs, so a workflow that has not fired in three weeks is invisible in a
200-run window of a busy repo. That is the structural blind spot a registry audit closes: enumerate every
workflow object on the branch, then get five runs for each.

## Cost

| Step | Calls |
|---|---|
| `/actions/workflows` (4 pages at 100) | 4 |
| runs per workflow (`?per_page=5&branch=main`) | 1 each |
| jobs of the newest green (only for findings + a stride sample) | 1 each |
| run-zip log of sampled greens | 1 each (3 if via `gh run view --log`) |

A 412-workflow repo with ~200 log targets is ~820 calls: fine on a PAT (5,000/h) and still inside the Actions
`github.token` budget (1,000/h per repo) if the log sample is 10–20. Check `gh api rate_limit` first and pick
the sample size from the remaining budget, not from ambition.

## Classification order (order matters)

1. **Ghost first.** A worklow whose `path` is absent from `git ls-tree -r origin/main .github/workflows` can
   never be fixed from the repo. Tag it and skip every other check — otherwise it also collects NEVER_RUN and
   inflates the counts twice under two names.
2. **State.** `disabled_*` is `DISABLED`, and the last run proves nothing about a schedule that is off.
3. **Zero runs.** Split into PR-only / manual-only / reusable / genuine `NEVER_RUN` from the `on:` block.
4. **Conclusion + jobs.** Cancelled latest with a success ±2h earlier is contention; a skipped job is only a
   false green when no `if:` exists for it.
5. **Freshness.** Parse the cron properly (see SKILL.md) — one-shot, monthly, weekday and multi-cron all need
   their own interval before an age means anything.
6. **Logs of greens.** Only this step can see `SILENT_ERROR` / `MASKED_STEP_FAILURE`.

## False-positive signatures worth recognising instantly

- `declared 0.25h` on a workflow whose observed runs are exactly 6h apart → a commented-out cron was parsed.
- `age 140h` on a workflow named `*-month-end` / `*-weekly` → cadence fell through to 24h.
- `LOW/HIGH` flip on the same workflow between two runs minutes apart → the classifier, not the workflow, is
  unstable; the run list did not change.
- `MED` counts dominated by `HEAD_UNCOVERED` on ~25 deploy workflows → those carry `paths:` filters and only
  fire for their own subtree, so an older SHA is expected behaviour.

## Validate a coverage/ledger report BEFORE trusting its never-ran counts

A generated per-workflow ledger can report `NEVER_RAN` for workflows that obviously run. When hundreds
of workflows show "never ran" but you know some of them run constantly (you have seen their runs), the
ledger is broken, not the repo. Two audit-tool bugs produce exactly this shape:

- Passing the repo-relative path (`.github/workflows/foo.yml`) instead of the bare file name (`foo.yml`)
  as the workflow id to `/actions/workflows/{id}/runs` returns 404, which the tool treats as "no runs".
- Checking file presence against the local feature-worktree checkout instead of `origin/main`, which flags
  any workflow that landed after the branch point as "missing".

Before trusting any coverage/never-ran claim, spot-check a few known-live workflows directly —
`gh api repos/$R/actions/workflows/<file>/runs?per_page=3` — and if they show hundreds of runs, the
ledger is the defect. This is the mirror image of the "run-feed sample is not a census" rule: a ledger
can over-claim absence through a query bug just as a feed can under-claim coverage.

## Actions usage CSV exports: two schemas, don't misread the units

The Actions "usage/performance" export comes in two shapes, and mixing them or misreading units produces
wildly wrong long-running-job lists.

- **Total-minutes schema** — header `Job,Workflow,Total minutes,Job runs,Runner type,Runner labels`
  (job-level) or `Workflow,Total minutes,Workflow runs,Jobs,Runner type,Runtime OS` (workflow-level).
  Minutes are already minutes; `Total minutes` per job is the spend, for distribution of cost.
- **Failure/avg schema** — header `Job,Workflow,Failure rate,Avg run time,Avg queue time,Runner type,
  Runner labels,Job runs`. **`Avg run time` and `Avg queue time` are in MILLISECONDS** — divide by
  60,000 to get minutes (a 20525944 value is 342 minutes, not 20.5M minutes). Failure rate is a
  percentage string (`0.00`, `16.67`), already in percent.

Other rules:

- Exports land as UUID filenames and several may be downloaded in one batch; the `(1)` suffixed
  duplicates are byte-identical (verify via sha256) — dedupe before analysis.
- A single export can pair a job-level and a workflow-level file for the SAME window; identical job
  counts + identical total run counts are the tell they are the same window in two formats.
- Distinguish windows by total run count, not by file order: larger total runs = longer window
  (compare per-workflow run counts across exports to rank month > week > yesterday > today).
- Verify raw cells with the first data line of each file before trusting any computed metric: a
  header mismatch or a units assumption is easy to bake into the whole aggregation.

## Artifact staleness: the silent-failure probe that proves green is green

A workflow can be green for weeks while writing nothing. The decisive check is not the run conclusion
but the freshness of what it is supposed to produce:

1. Enumerate the data files a workflow should write (trader profiles, picks, databases, JSON reports).
2. For each, get the last commit date: `gh api repos/$R/commits?path=<file>&per_page=1`.
3. Any file whose last commit is months older than the workflow's cadence is a dead feed — the runs
   are green but the data is stale. Measured: 75 of 131 source files last touched months ago while
   the workflow ran green daily.
4. Root-cause the silence in the workflow source: steps wrapped in `continue-on-error: true` +
   `git add ... || true` swallow scraper deaths; a scraper that dies (or a feed that stopped
   returning data) leaves the stale file committed unchanged and the job green.
5. Fix by removing `continue-on-error` from per-source steps (fail when a source yields 0 rows or
   returns the prior file hash) or add a staleness watchdog step that hard-fails when any expected
   source is older than its cadence.

## Reporting shape

Report the raw tier counts, then the corroborated ones, then the delta with reasons — "HIGH=9 before
corroboration, 2 real" is a usable report; "9 failures" is not. Name the single class that produced most of
the noise, and say what changed in the classifier. Keep the genuine list short and owned: a red that needs a
permission grant or an owner decision belongs in a different bucket from one a code change fixes.

## Re-runnable auditor

The implementation used here lives in the review repo at `scripts/gha_workflow_audit.py` (registry enumeration,
ghost detection via `git ls-tree`, severity sets including `INFO_CODES`, timestamp-stripped single-pass log
scan, `--only <substring>` for re-checking a handful of workflows without paying for the full sweep, and a
`--no-logs` mode for a pure registry pass). Schedule it report-only: artifact plus job summary, never fail the
default branch, and give it a stride-based log sample so a daily run stays inside `github.token`.

Two operational notes:

- **Redirect a long audit to a file you own.** A background run whose stdout stays in a job buffer hides its
  own failure (a missing script exits silently and the report simply never appears). Write to
  `audit_full.log` and poll for the JSON.
- **`--out` takes a NATIVE path.** A native Python on Windows interprets `/c/Users/...` as `C:\c\Users\...`,
  so the report lands in a directory you will not look in while the run prints a clean summary.
