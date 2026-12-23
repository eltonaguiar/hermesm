# Measured PR-check cost (findtorontoevents_antigravity.ca, 2026-12-11)

Per-workflow PR-run totals over the last 200 pull_request runs: CI Tests 220m (avg 12.9m), Secret Scan 93m (4.6m), Protected Path Guard 82m (4.1m), F821 64m (4.9m), Conflict Marker 60m (3.2m), actionlint 58m (4.8m), panel-filename-guard 55m (6.9m), walkforward-gate 44m (7.2m). One workflow owns the cost; the rest are cheap.

## Lessons

- **Check `fetch-depth` before blaming tests.** walkforward-gate and secret-scan's PR job both use `fetch-depth: 0`; on this 371k-commit repo a full-history checkout dwarfs a lint step. secret-scan.yml itself documents the 10-18 min full-checkout cost (the reason its push trigger was removed). Prefer `fetch-depth: 1` unless a tool needs history.
- **Cache downloaded tool binaries.** gitleaks and actionlint tarballs are re-downloaded from GitHub releases every run; `actions/cache` keyed on version is a one-block fix.
- **Serial pytest may be intentional.** CI Tests' `Run all tests` step is 533-757s of a 10.7-14.8 min job. `-n auto --dist loadfile` was tried 2026-12-09 and reverted: 7 tests fail under xdist because fixtures mutate shared module state (strategy blocklist) that other workers read. Do not re-propose sharding without first isolating global state. Safe alternatives: split independent test dirs into separate jobs only after proving isolation, restrict `--cov` to one leg, read `--durations=10`.
- **PR matrix is already single-leg.** CI Tests runs 3.12 only on pull_request; 3.11 is main/push only.
- **Duplicated push runs.** actionlint and Conflict Marker Check each run twice per PR push (pull_request + push) - a small but real cancellation win.
- **Verify delegated timings.** Subagent reports can mislabel seconds as minutes (a "54 min checkout" when the workflow averages 4.6 min). Check any delegated number against per-run aggregates before posting.
