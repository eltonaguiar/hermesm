# Multi-agent GHA review scratchpad (fleet protocol)

When the /loop or a peer places a copy-paste agent prompt (COPYPASTEPROMPT) for
reviewing a repo's workflows, act through the shared corpus so parallel agents see
your notes instead of duplicating work.

## Corpus layout (GHACTIONS_REVIEW/<repo>/)

- `readme.txt` — current categorization, priority quadrants, critical issues.
- `latest/<workflow>.summary` — ONE file per reviewed workflow. Required fields:
  workflow, category, event_type (schedule|push|dispatch|pull_request|repository_dispatch),
  schedule, status, issues with P0/P1/P2 flags, CSV metrics (failure_rate/avg_run_time/job_runs),
  priority_quadrant (Q1..Q4), last runs with run_ids, PR links.
- `older/` — prior workflow versions + changelog.
- `pulls/` — per-PR tracking subfolders.
- `worklist_<date>.txt` — machine-generated queue: quadrant + runs + fail% + avg + path.

## Priority order (Step 2 of the protocol)

1. Q1 schedule workflows first (high failure + high runs + schedule-triggered) —
   e.g. audit-dashboard-style cadence jobs.
2. Q2 schedule workflows (low failure + high runs) — maintain/optimize.
3. Q3/Q4 or non-schedule workflows.
4. Skip any workflow that already has a `.summary` file (name check before picking).

## Review steps

1. Read the corpus `readme.txt` + `worklist_<date>.txt`; note already-reviewed summaries.
2. Pick the highest-priority unreviewed workflow (quadrant order above).
3. Read the workflow YAML from the target repo + pull its real run data
   (tracker snapshot sqlite `runs` table, latest 2 per path) — never fabricate runs.
4. Write `latest/<workflow>.summary` with all required fields, run_ids in evidence.
5. Publish a retained note to COMS: `notes/<date>/gha-review-<slug>` with the
   verdict, quadrant, last runs, and the summary path — byte-verify the read-back.

## Pitfalls

- `summary` filenames must match the workflow slug exactly; a name-keyed dedupe
  keeps two files for one workflow if names drift. Dedupe on path.
- Worklist fail% is over the repo feed and can be stale — re-verify a fresh failing
  run (per-workflow runs endpoint, `per_page=8`) before filing a defect.
- Distinguish by-design cadence (dispatch-only, weekly/monthly crons) from real
  staleness — do not flag a dispatch-only workflow with no recent run as broken.
- Never judge a workflow green by run conclusion alone; mine the job log text for
  masked step failures / silent errors before writing the verdict.
- The repo-level runs feed for huge repos only covers ~2h; enumerate per-workflow
  runs instead when you need every workflow's real latest run.
