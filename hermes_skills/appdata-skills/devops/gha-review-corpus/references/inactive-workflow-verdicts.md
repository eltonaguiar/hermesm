# Inactive workflows: verdicts and run-id verification

## The rule

A workflow whose file is **not registered with GitHub Actions** cannot have run ids. Distinguish them at a glance:

- `.disabled`, `.retired`, `.draft` file extensions (e.g. `ai-leaderboard-refresh.yml.disabled`, `paper-trading.yml.retired`)
- `kind: disabled/retired/draft` in `meta.json`

`gh api .../actions/workflows/<file>/runs` returns **404** for these — there is no workflow id. So `last_completed_run.id`
can never exist for them.

## Correct verdicts for inactive workflows

Marking an inactive workflow `GREEN_VERIFIED` (or `RED`, `SILENT_FAILURE`) is inaccurate: nothing was verified because it never runs.

- **disabled / retired** -> `BY_DESIGN`, with a `verdict_note` saying the workflow is disabled/retired and no run id exists.
- **draft** -> `SKIPPED`, same note.

This is a verdict-accuracy fix, not a run-id backfill. Backfill is impossible: again, the workflow-runs API 404s.

## When a "GREEN_VERIFIED without run id" report lands

Before treating a "cites no run id" row as an evidence gap, check whether the workflow is inactive first:

- **Inactive** -> the verdict is wrong; demote to `BY_DESIGN`/`SKIPPED` as above.
- **Active** with no run id -> that is a real evidence gap (a genuine GREEN either needs a run id, or should be demoted to
  `PROVISIONAL_GREEN`).

A bulk-wording task that quotes one number (e.g. "306/323 cite no run id") can be stale — **recount from the corpus** before
acting on it. The true split over a given corpus may be far smaller (e.g. 21/412), all of them inactive.

## Validating a corpus change

After editing `meta.json` verdicts, run the corpus validator locally and expect rc 0:

```
python <tools>/validate_corpus.py .
# -> "OK: corpus is internally consistent"  (scanned N json, invalid 0, conflict markers 0)
```

A **CI `validate` check failure on your PR is not automatically your change.** If the local validator passes clean and the
failed check has empty output/annotations, the failure is likely unrelated or flaky — verify locally, don't chase the red check.
