# Green-badge verdict pitfalls

Two misreads that cost a correction mid-tick. Apply both before publishing a verdict.

## 1. A green job whose tool prints FAIL is not automatically a silent failure

`anti-overfit-gate` run 48723187869 logged `RESULT: FAIL` and exited 0. First read: GREEN_WITH_ERRORS.
Wrong. The workflow has **two** gate steps:

```yaml
      - name: Run anti-overfit gate (blocking)
        if: github.event.inputs.blocking == '1'
        run: python tools/anti_overfit_gate.py --top 5

      - name: Run anti-overfit gate (report only)
        if: github.event_name == 'schedule' || github.event_name == 'pull_request' || github.event.inputs.blocking == '0'
        run: |
          python tools/anti_overfit_gate.py --top 5 --allow-empty \
            || echo "::warning title=anti-overfit-gate report-only::gate failed ...; NOT blocking this run"
```

and the log carries `##[warning]gate failed (pre-existing null cohort); NOT blocking this run`. Verdict:
**BY_DESIGN**, not a defect.

Checklist before labelling GREEN_WITH_ERRORS / SILENT_FAILURE:

1. Grep the workflow for `continue-on-error`, `|| echo`, `|| true`, `--allow-empty`.
2. Count steps that run the same command — a second `if:`-gated step usually means the author already
   separated advisory from blocking.
3. Look for a named `##[warning]`/`::warning title=...` in the log; a named warning is the intended signal.
4. Only an exit-0 with **no** guard and **no** warning is a silent failure.

## 2. `in_progress` from the API can be stale

Run 48758001168 read `status: in_progress` with a job at `Checkout repository / in_progress` for what
looked like 18 minutes; the corpus doc asserted a hang. The object's own timestamps said the job finished
in 37 s (`started_at 09:52:29Z`, `completed_at 09:53:06Z`), and the run completed at `09:53:06Z`. The
status field was stale, and `gh run view --log` refused with "run ... is still in progress; logs will be
available when it is complete".

Rules:

- Assert a hang only from timestamps: no later step timestamp, or `updated_at` older than the poll by more
  than the job's `timeout-minutes`.
- Prefer `completed_at` / per-step `completed_at` over `status` / `conclusion` for anything you publish.
- If logs are refused as "still in progress", wait for `completed_at` or verify the effect instead (read
  the commit the job should have created) — never narrate a run from the status field.

## 3. Same class, confirmed twice in production: `git add` aborts on an unmatched pathspec

Both workflows were green while staging nothing:

- `asterdex-paper-trading.yml`:
  `git add trading/data/dashboard_data.json trading/data/signals_log.json trading/data/last_run.txt 2>/dev/null || true`
  — two of the three paths untracked/ignored, so git aborted the whole invocation: `No changes to commit`
  every hour and a committed copy frozen for months.
- `analyst-tracker.yml`: `git add predictions/data/*.json predictions/data/*.csv 2>/dev/null || true` — no
  `.csv` exists, so nothing staged, and the committed `analyst_leaderboard.json` is still a 124-byte
  `{"leaderboard": [], "total_analysts": 0}` stub from nine months earlier.

Detection: if a commit step's log shows `M <file>` lines (or `Unstaged changes after reset`) followed by
"no changes"/"nothing to push", the `git add` staged nothing — an unmatched glob or an ignored pathspec
aborted it and `2>/dev/null || true` hid the fatal. Fix by staging one path per `git add` and drop
`2>/dev/null` so the next failure is visible.
