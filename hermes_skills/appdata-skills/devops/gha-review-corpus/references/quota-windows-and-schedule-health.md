# Quota, window collection, and schedule health

Traps that cost this review real time, and the tests that catch them.

## 1. Three separate budgets — know which one you are spending

| bucket | limit | what it covers |
|---|---|---|
| token REST core | 5000/h, **shared by the whole fleet** | `gh api`, `gh run view --log`, contents PUT |
| unauthenticated `api.github.com` | **60/h per IP**, separate | runs, jobs, commits, trees on a public repo |
| `raw.githubusercontent.com` | free, always current | workflow YAML and any repo file at a ref |

- The core bucket exhausts fast (`used: 5000, remaining: 0` observed mid-review). When it is dry, keep working on the
  per-IP bucket and raw — do not stop.
- **GraphQL cannot list Actions runs.** `Repository` has no `workflows` field; Actions run history is REST-only. Do not
  burn time writing a GraphQL query for it.
- Job **logs** need the authenticated bucket (`gh run view --log`); run/job **metadata** does not.

## 2. Collect by time window, not only by walking workflows

A walk over workflow → latest runs is blind to an event that touches hundreds of workflows, and expensive: a burst of
**355 distinct workflows failing between 10:44 and 10:48** costs ~355 per-workflow queries to find, and **zero** if the
walk ran before the burst.

```
GET /repos/{o}/{r}/actions/runs?created=2026-12-09T10:40:00Z..2026-12-09T11:00:00Z&per_page=100&page=N
```

512 runs / 355 workflows characterised in **6 paginated calls**. Tool: `tools/fetch_run_window.py` (has `--self-test`).

### `RUN_NOT_STARTED` is not `FAILED`

A run with `run_started_at == created_at` and `conclusion: failure` **created no job**. GitHub still records `failure`.
That is evidence about the *service*, never a reason to move a verdict to RED. Classify it separately. A burst of these
across hundreds of workflows is one infrastructure instant, not hundreds of defects — prove transience by finding the same
workflow succeeding later.

## 3. Never measure duration from the run record

`run_started_at → updated_at` overstates badly: one run read **260.8 min** that way while its job ran **105.2 min** (2.5×).
Use the job's or the step's own `started_at`/`completed_at`.

## 4. Derive cadence from live `main`, never from the stored snapshot

The stored `WORKFLOWS/<slug>/workflow.yml` lags cron edits. Three of sixteen "every 30 minutes" workflows actually ran
12/12/24 per day, so a tier total was **768 → 672** (96 runs/day overstated). Minute fields drift too. Read
`raw.githubusercontent.com/<repo>/main/.github/workflows/<file>`.

### A cron parser must honour day-of-month and day-of-week

Counting only minute × hour scored `34 6 15 * *` (15th monthly) and `59 11 * * 1` (Mondays) as **1/day**. An
"overdue workflow" screen flagged **214** that way; the corrected parser flagged **6** — a 35× overstatement where every
top hit was monthly or weekly.

## 5. A staleness claim needs a live check

Of the 6 workflows the corrected screen flagged, **5 were stale corpus data** — live runs showed them 0.8–8.6 h old on a
`schedule` event, succeeding. The archive cannot distinguish "did not run" from "we did not look". The one real case had
**1,199** completed `event=schedule` runs and then nothing for 37 h on a 4-hourly cron; five other workflows fired within
0.0–1.3 h of the same moment, so it was that workflow, not the repo, not quota, not rate limiting.

## 6. A defect verdict must be reproducible from the archive

- Logs live at `runs/<slug>/logs/<runid>_<jobid>.log.gz` — **not** under `WORKFLOWS/`. Stored YAML is at
  `WORKFLOWS/<slug>/workflow.yml` (root, not `latest/`).
- Measured: 427/460 rows held *some* log, but **0 of 6 defect rows** cited a run whose log was stored (27 logs between
  them, none matching). Check with `tools/check_defect_log_evidence.py` (report-only by default, `--fail` to enforce).

## 7. Two tool-side traps in the corpus itself

- `count_reviews.py` reads **tracked** files (`git ls-files`), so measure *after* committing new review docs, or the
  corpus under-reports exactly the batch you just added. It also crashes with `FileNotFoundError` when a tracked file is
  missing from the **working tree** — the corpus is shared by several agents in one tree, so a peer's unstaged deletion
  kills the gate. Skip-and-warn beats crash.
- Registering a new corpus tool in `check_gate_selftests.py` is meaningless unless a **workflow invokes it** — that gate
  scans the repo's workflow files for tool calls. A corpus-side audit tool belongs in the manual gate list instead.

## 8. A red gate is not a broken workflow

Separate "the gate found what it looks for" from "the gate could not run". `strategy-performance-no-regression` had not
passed since May because it reads `alpha_engine/data/strategy_performance.json` at the PR head and that file **does not
exist anywhere in the tree** (raw 404; 0 matches in 56,873 blobs) — so `open()` raised and `sys.exit(1)` fired every run.
Its own base-side reader already tolerated absence (`count_at` returns `None`), so the defect was the asymmetry. Fix:
catch `FileNotFoundError`, `::notice::` and exit 0, while a **corrupt** file still exits 1.

## 9. Self-tests earn their keep

Writing `classify()` to return `"FAILED"` while the counter tested `"failure"` sent every real failure into an `other`
bucket — the tool would have printed "0 failures" on every window and looked correct. The `--self-test` caught it on the
first run. Any new classifier needs a negative case.
