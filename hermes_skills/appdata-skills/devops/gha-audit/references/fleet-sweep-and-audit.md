# Fleet Sweep and Audit Workflow

When auditing large GHA fleets (>100 workflows) or responding to fleet health reports:

## 1. Tracker Sweep Intake and Classification
External audit trackers (such as GHACTIONS sweep digests) group workflows into status buckets. Map them directly to actionable tiers:
- **FAIL** (`traceback`, `module_not_found`, `import error`): Immediate fix list. These are broken code, missing dependencies, or invalid python versions. Prioritize by runs/day to stop waste immediately.
- **SUSPECT** (`failed_step`, `http_404`, `db_error`): Secondary review. Often broken external APIs, dead scrape targets, or missing DB paths.
- **CONDITION** (`rate_limited`, `http_401_403`, `timeout`): Environmental or quota issues. Check if timeout matches runtime or if frequency needs reduction. Do not add pip caches blindly to workflows that fail due to external auth/rate-limits.
- **CLEAN_IN_WINDOW**: Verify run status in window. Spot check timeout and ensure they aren't silently failing (`|| true`).
- **DISABLED**: Review high-duration disabled jobs (e.g., bots or scrapers running hundreds of minutes) to confirm whether to retain, purge, or delete YAML.
- **UNVERIFIED**: No retained logs. Trigger a dry-run or verify syntax via actionlint/workflow_dispatch.

## 2. API Rate-Limit Survival & Local Tracking Ref Inspection
When `gh api` or GitHub REST returns `HTTP 403 API rate limit exceeded`:
- **Never stop the audit.** Switch immediately to local git refs and cached artifacts.
- Update tracking refs via `git fetch --prune origin '+refs/heads/*:refs/remotes/origin/*'` using native git.
- Audit remote branches entirely locally:
  - Branch age: `git for-each-ref --format='%(refname:short) %(committerdate:unix)' refs/remotes/origin/`
  - Diffs against main: `git diff --name-status origin/main...origin/<branch> -- .github/workflows/`
  - Unmerged scratch branches (e.g. `claude/*`, `rescue/*`) with committer date >90 days and 0 open PRs are safe bulk-deletion candidates.
- Read workflow definitions directly from origin refs:
  `git show origin/main:.github/workflows/<file>.yml`
  Avoid local working tree files when merge conflicts or local edits might be stale.

## 3. Parallel Review Dispatch Architecture
For fleet audits covering dozens or hundreds of workflows:
- Partition the worklist into balanced batches by severity and duration (e.g., 5-7 workflows per batch).
- Use `delegate_task` to spawn parallel subagents across the batches.
- Give each subagent:
  1. The target workflow names and their sweep signatures.
  2. The exact command to read current YAML from `origin/main`.
  3. The specific review schema (YAML file, cron, timeout/concurrency, cache presence, silent-failure risk, and actionable verdict).
  4. An isolated output markdown file in scratch storage.
- Keep one subagent dedicated to cross-cutting concerns: cache key churn (keys embedding run_id/sha), missing concurrency groups, and total fleet compute minutes.

## 4. Per-Workflow Review Verdict Schema
Every workflow reviewed must end with exactly one verdict:
- **keep** — healthy, retained as-is.
- **fix** — code/config defect with concrete patch (missing module, bad auth, wrong timeout).
- **schedule-optimize** — healthy but too frequent; reduce cron rate.
- **disable** — broken beyond quick fix; disable until owner triages.
- **delete** — unused, dormant, or redundant; remove YAML entirely.

Verdicts must include expected compute savings where quantifiable (minutes/week from runs x avg duration).

## 5. Cross-Cutting Fleet Remediation Tiers
- **Tier 1 (keys):** Remove cache keys embedding `run_id`, `run_number`, `github.sha`, or date stamps — they never hit and evict everything else under a 10GB cap.
- **Tier 2 (cache):** Add `actions/cache@v6` or `setup-python cache:'pip'` to scheduled workflows with pip install, ranked by runs/day x avg-minutes.
- **Tier 3 (frequency):** Reduce cron frequency instead of caching for workflows where freshness tolerance exceeds current cadence.
- **Tier 4 (concurrency):** Add `concurrency` groups to workflows lacking them that run on sub-10-minute crons to prevent overlapping runs.

## 6. Reporting
Produce one consolidated review file per batch, plus a fleet summary covering:
- Total workflows audited, scheduled vs non-scheduled counts.
- Verdict distribution (keep/fix/schedule-optimize/disable/delete).
- Estimated weekly compute minutes saved.
- Top offenders by total minutes and failures.

## 7. Latest-run sweep of every scheduled workflow (the pass that finds masked greens)

"Review the latest run of all active scheduled jobs and check for errors" is answered by one call per workflow plus one log download per completed run — no listing pagination, no per-run browsing.

1. Enumerate schedule-declaring workflow files **at origin/main**, not in the worktree: `git ls-tree --name-only origin/main .github/workflows/` then `git show origin/main:<path>` and keep files containing a `schedule:` key under `on:`. A local clone can be a huge number of commits ahead with conflict markers baked into HEAD; its YAML describes a tree that never ran.
2. One request per workflow, threaded (10 workers ≈ 7 s for 336): `/actions/workflows/{file}/runs?per_page=1&event=schedule` → `{id, run_number, head_branch, status, conclusion, created_at}`. Record `status != completed` as in-progress rather than broken; a file with no schedule-triggered run at all is either a reusable helper (`workflow_call`), a monthly job whose slot has not arrived, or a weekly one — say which, never "missing".
3. Download each completed run's log archive (REST zip, or the browser-only per-job route in `review-gha-run-logs-browser` when the token budget matters). Grep for `##[error]`, `::error`, `[ERROR]`, `ERROR:`, `Traceback`, after stripping the ISO timestamp.

**Filter the runner's echo of the step script out of the results.** Before running a step, the runner prints its body, so a script containing `echo "::error::Failed to push…"` or `if [ … ]; then echo "::error::…"; fi` produces lines that look exactly like emitted annotations. Drop any line that starts with `Run `, contains `echo "`, or is part of that pre-run block, and only then match. Measured: a naive grep called **137 of 316** green runs "erroring"; the emitted-only filter left **17**, and the rest were script text or handled exceptions.

**The masked-green classes this surfaces** (each is a real finding even though the run is green): provider outage on every symbol (`[ERROR] Klines fetch failed … HTTP Error 451`), a missing module in a non-gating side path (`No module named 'numpy'` when posting to Discord), missing config (`NANSEN_API_KEY not set`, `No Discord webhook URL configured`), a missing data file a step needed, FTP `530 Login authentication failed`, push-budget exhaustion, and a `⚠ completion with warnings` import error (`name 'nn' is not defined`). Report them as their own class — a green conclusion certifies the job ran, not that each side path worked.

**Read the failing step's first error line, not the tail.** The last line of a failing job is the epilogue (`##[error]Process completed with exit code 1`). The cause sits above it: a pip resolution failure (`Could not find a version that satisfies the requirement X>=v`), a traceback naming the file and line, or a specific `::error::` annotation. Attributing a cause from the tail produced a wrong diagnosis ("the notify step") for a job that had actually died in `pip install` on a dependency floor — the fix was the version floor plus `python-version`, not the notify step.

## 8. Gates that walk the fleet share your API token

A scheduled gate that enumerates every workflow through REST every couple of hours spends the same 5,000/hour core budget your audit spends. Exhaust it and that gate fails inside minutes with `[gate] cannot enumerate runs: HTTP Error 403: Forbidden` → **exit 2 = could not evaluate**, which renders as a red run and reads like a defect.

- Before diagnosing such a run, read its log line and exit code. `exit 2` from a gate is "unreadable", not "findings" — no skipped run was actually detected.
- Report it as collateral of your own quota spend, name which run ids it explains, and do not "fix" the gate's logic.
- The durable fix belongs in the gate: on 403/429, exit 0 with a `::warning` and re-arm next slot (a rate limit is not a finding), or give the gate a token of its own.
- Budget accordingly: a 300-workflow audit + a log download per run is close to one hourly allowance. Run the analysis in passes, check `/rate_limit` first, and prefer the browser-only log route when other agents share the token.
