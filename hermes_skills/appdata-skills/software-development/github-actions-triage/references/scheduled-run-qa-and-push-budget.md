# Scheduled-run QA and push-budget recipe

Depth for recurring triage: auditing the event:schedule fleet, and fixing
"Commit/push budget exhausted" failures on commit-dense repos.

## Push-budget recipe

Symptom: workflows die with `Commit/push budget 360s exhausted before backoff;
aborting` — the helper wall-clock budget expires retrying a contended push to
main. Verified fix on two workflows:

```yaml
env:
  MAX_TOTAL_SECONDS: "1500"
  SAFE_COMMIT_INITIAL_JITTER_MAX: "90"
  GIT_PULL_TIMEOUT: "180"
```

Why: pre-push rebase timed out at the default 75s pull cap, so local HEAD never
synced before each push → repeated `(fetch first)` rejections; only 2 of 8
retries fit in 360s. Raise pull timeout AND budget; jitter avoids re-collision.

Verify with the repo's quality framework (`--check` → 0 parse errors, edited
files absent from findings). Push via `git commit-tree` onto fresh origin/main to
bypass a case-collision dirty tree (`.claude/skills/thingstocheck-June2026`).
A deploy workflow run from your commit proves the edited file is pipeline-clean.

## Scheduled-run inventory semantics

Scan all pages of event:schedule (40×25=1000 runs; empty trailing page = end).
Classify each non-success row: failed / cancelled / pending / in-progress.

- Pending = serialization, not stuck (`concurrency` group, cancel-in-progress:false;
  starts when holder finishes regardless of outcome).
- Cancelled near 5m with green neighbors = superseded by next trigger
  (cancel-in-progress:true). Durations just under a round number are the tell.
- Keep-alive bot: scheduled runs cancelled ~2-3h while github-actions[bot] manual
  runs succeed ~5.5h = designed watchdog restart, not defects.
- Fail-fast batch = pre-fix residue: identical ~1-2m failures all predating the
  fix commit are resolved. Check failure window vs fix date; a post-fix green
  run with real-work duration (12m+ vs 90s fail-fast) confirms already-fixed.
- Prove a YAML fix by triggering a fresh run and watching a real job execute; a
  phantom failure ("graph cannot be shown" / "Invalid workflow file (Line N)")
  means the workflow never reached jobs.

## Browser-CDP specifics (no Actions API at user request)

- Run number ≠ URL id: UI #6856; URL needs `/actions/runs/<digits>`; direct
  `/actions/runs/6856` 404s. Derive id from runs-list row link.
- Fan out one subagent per suspicious workflow: each returns run id, jobs,
  failed step, error text, fix recommendation.
- Logs are virtualized; innerText shows step names, not bodies. Read run-page
  Annotations first (they name failing step + message).
