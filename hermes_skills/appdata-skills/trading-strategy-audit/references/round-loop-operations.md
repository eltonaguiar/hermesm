# Operating a recurring strategy-research loop

For a cron/agent loop that proposes strategy families, backtests them under a pre-registered gate and publishes results. The failure modes below were all observed; the rules are what fixed them.

## Deterministic runner, not LLM-authored rounds

- Split the loop in two: a queue-builder script (rotation, dedupe, queue JSON) and a runner script that executes the queue and writes results. The cron prompt is then a command wrapper: run the script, gate on its stdout, post the output.
- Gate the cron output on a machine-checkable marker (e.g. stdout must start with the round id). If the marker is absent, the round is a failure even if the response reads like a good report.
- The reason: an LLM round recycled numbers from an old REPORT.md, claimed families that were never written to disk, and produced no new evidence. Treat any round summary as a claim until the results lines exist on disk.

## Append-only trial ledger

- Keep trials in an append-only log (`rounds/sr_trials.jsonl`) that is authoritative for the deflated-Sharpe / multiple-testing correction. The JSON archive is a mirror only.
- Never let two runs read-modify-write the archive: concurrent cron and manual rounds each rewrote it from a stale copy and silently dropped trials. Append one line per trial instead; rebuild the mirror from the log.
- Verify a round by counting NEW lines appended to the ledger, not by the round's self-report.

## Round hygiene

- Rotate asset classes with a persisted state file and dedupe families with a seen-set, so coverage grows instead of re-testing the same idea.
- Missing data for a symbol is NOT_RUN, never zero-fill. Prefer swapping to a symbol that has data over letting a family fail as NOT_RUN.
- Parameter sweeps are not independent hypotheses: cap variants (e.g. 20) and count every variant as a trial in the ledger.
- All-KILL rounds still get recorded with their real numbers - the ledger is the evidence base, and the DSR ceiling falls as trials accumulate, which is itself the signal to seek genuinely new mechanisms/data classes rather than more variants.

## Environment note

- On multi-interpreter Windows hosts install with `python -m pip install <pkg>` and import with the same `python`; bare `pip` and bare `import` can hit different interpreters.
