# Backfilling missing run logs — checkpointed bulk download (2026-12-09)

Use when a GHA corpus has runs/jobs in a tracker snapshot but their logs are absent from the local corpus, and you must fetch them all from GitHub. One API call per run (`gh api /repos/{o}/{r}/actions/runs/{id}/logs` returns the zip).

## Procedure

1. **Compute the gap from the snapshot + corpus, not from the host archive.**
   - From the tracker SQLite: `run_jobs` (job_id, run_id) joined to `runs` (run_id, path).
   - Disk corpus stores logs as `<run_id>_<job_id>.log.gz` under `runs/<wf>/logs/`.
   - A run whose jobs exist but whose logs are all absent is missing even when the host archive was fully copied — the archive itself may not cover that run (host collectors can be stale relative to the snapshot).
2. **Chunked download loop with a checkpoint.**
   - Checkpoint = JSON list of done run ids, written every ~15 runs so the loop resumes across cell timeouts.
   - Per run: `gh api /repos/{o}/{r}/actions/runs/{id}/logs` → buffer `r.stdout` → check magic: archive starts `b"PK"`; a ~20-byte body is an error object (410 gone / 404). Classify non-zip as `not_zip`, keep the run id.
   - Zip unpacks to `<n>_<step>.txt` per step; gzip each to `<run_id>_<job_id>.log.gz` (job id = filename stem).
3. **Resume semantics — CRITICAL: always call the chunk loop with START=0.**
   - The todo list is recomputed each run and already filtered by the checkpoint.
   - Passing the absolute done-count as the start index makes the slice empty and the loop reports `ok=0` for every remaining chunk — a false "done" that looks like success.
   - If a START index is used at all, it must be relative to the filtered todo list, i.e. 0 on every resume.
4. **Classify outcomes and report exact coverage.**
   - `api_fail` with a 410 = genuinely expired (GitHub deleted logs >90 days). Not a failure, not recoverable by any route.
   - `not_zip` = short error body.
   - Report: X pulled, Y expired (410), Z not_zip/error, residual count of runs-with-jobs-still-missing. This is the answer a user wants when they ask "did you extract the logs fully?" — compare totals, not feelings.

## Pitfalls that cost time here

- **Cell timeouts kill long loops** — checkpoint after every ~15 runs, and re-run the loop until the done-set reaches the gap size.
- **The host archive ≠ ground truth for coverage** — always compute the gap against the runs/jobs tables, then ask GitHub for the missing ones.
- **Windows module/quoting traps** — write the long script to a file (not `-c`) when it contains backslashes or quotes; use `write_file` to avoid `unicodeescape` SyntaxErrors.
- **Never report "done" by count-of-zips on disk** — a zip may be present but from an archive that predates the snapshot; derive from run-attributed logs `<run_id>_<job_id>.log.gz`.
