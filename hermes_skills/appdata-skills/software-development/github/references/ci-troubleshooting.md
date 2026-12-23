# CI Troubleshooting Quick Reference

Common CI failure patterns and how to diagnose them from the logs.

## Reading CI Logs

```bash
# With gh
gh run view <RUN_ID> --log-failed

# With curl — download and extract
curl -sL -H "Authorization: token $GITHUB_TOKEN" \
  https://api.github.com/repos/$GH_OWNER/$GH_REPO/actions/runs/<RUN_ID>/logs \
  -o ~/.hermes/cache/scratch/ci-logs.zip && unzip -o ~/.hermes/cache/scratch/ci-logs.zip -d ~/.hermes/cache/scratch/ci-logs
```

## Fleet health vs a single failing run

`gh run view` answers "why did this run fail". "Which workflows are actually broken right now" is a different question, with its own traps. On a busy repo (~1,000 runs/day) a flat failure list is worthless: most failures recover within minutes, so a list of 190 failures can mean the fleet is healthy.

### Classify each workflow into exactly one bucket, worst wins

| Bucket | Rule | What it costs |
|---|---|---|
| **BROKEN** | last completed run failed/timed_out AND no success after it | a pipeline silently dying unwatched |
| **RECOVERED / FLAPPING** | a success exists after the last failure | **not an issue** — report a count, not a list |
| **QUEUE HOG** | zombie `queued` >1 day with zero jobs · `in_progress` for hours · cancelled/total > 50% | runner minutes, queue saturation |
| **STALE / PRUNE** | no run within `max(3 × cadence, 48h)`, cadence read from the workflow's own `on:` | dead weight in every future triage |

Say which buckets are **empty**. "0 broken, 190 recovered suppressed" is a finding; 190 named failures is noise dressed as work.

**Deliver it as a dated report committed to the repo, not only as chat prose.** Fleet-health findings go to `GHACTIONS_<YYYY-MM-DD>/<YYYY-MM-DD_HH-MM>_EST_<slug>/REPORT.md` on the default branch — the local-time stamp in the path is how the user finds a specific run afterwards. When the finding covers one axis of the repo (branch inventory, secrets, queue load), give it its own root-level file as well. Commit and verify the push; a report that lives only in the conversation cannot be read by the other agents working the same repo.

### Misreads that produce false alarms

- **An in-flight retry is not broken.** A run with `conclusion: null` and `run_attempt > 1` that is newer than the last completed failure is a live retry, not a dead workflow — GitHub re-runs it itself. Fetch the single run (`GET /actions/runs/{id}`) before promoting anything to a P0.
- **Cancelled is not failed, and `jobs_executed == 0` means it never started.** Those runs are concurrency-slot replacements. A repo whose history reports "97% failures" is usually reporting this, not broken code.
- **Read `on:` from the local workflow file before calling anything stale.** `workflow_dispatch`-only commands and `workflow_call` templates never run on their own and are correct. Trigger facts come free from the YAML; do not spend API calls inferring them from run frequency.
- **`disabled_manually` is a decision, not a defect.** List the set and check whether the disabled ones share a theme (a deliberately retired product area) before proposing re-enables.
- **Perpetually-skipped jobs are usually a manual escape hatch.** A job whose `if:` tests a `workflow_dispatch` input that exists in the file is opt-in by design. Confirm the input is declared before deleting the job; if it is declared, leave it alone and note the runner cost.
- **Enumerate from `/repos/<owner>/<repo>/actions/workflows`**, not from a page of recent runs. A workflow with no runs in the scanned window is *unverified*, not dead — say so and name what would settle it.

### Metrics worth computing per workflow

From a window of completed runs (`?status=completed&per_page=20..30`):

| Metric | Formula | Threshold that matters |
|---|---|---|
| queue wait | `run_started_at − created_at` (p90) | >60 min = saturation |
| runtime | `updated_at − run_started_at` (p90, max) | >60 min = runner monopolist |
| cancel churn | `cancelled / total` | >50% = concurrency eating its own runs |
| skip rate | `skipped / total` at **job** level | job skipped in every sampled run |

High queue wait is the symptom; the cause is the few workflows with the largest runtime. Fix the monopolists, not the 20 victims waiting behind them.

#### Counting facts across workflow files: comments are not declarations

Grepping a workflow key over `.github/workflows/*` over-counts on any repo that documents its history in comment
blocks. Measured on one tree: `cancel-in-progress:` matched 421 times, of which 403 were real declarations — and 3 of
50 "risky" workflows actually read `false` and had matched only through their own prose. Skip lines whose first
non-space character is `#`, strip trailing comments only outside `${{ }}`, and publish both numbers
(`421 raw / 403 declared`) so the gap is visible. The same applies to `on:` triggers inferred by regex, and to any
per-file classification built on a substring rather than a parse.

### Cron inversion: runtime > interval silently loses fires

GitHub keeps **one pending run per scheduled workflow** (`queue: single` is the default). When a fire arrives while a run is still executing, the *pending* run is replaced and recorded as `cancelled` with `jobs_executed = 0`.

Consequences that people get wrong:

- `cancel-in-progress: false` does **not** save a scheduled workflow — the replacement target is the pending run, not the running one.
- `cancel-in-progress: true` on a scheduled workflow makes it strictly worse, and grouping on `${{ github.event.inputs.x }}` where `x` only exists for `workflow_dispatch` collapses **all** scheduled runs into one group, so each tick kills the last.
- The fix for runtime > interval is to **widen the interval** (or add `queue: max`, which allows up to 100 pending). Widening is correct when runtime is much larger than interval; `queue: max` is for jobs that only need headroom. `queue: max` + `cancel-in-progress: true` is a validation error.
- A `timeout-minutes` **below measured p99 is a guaranteed kill**. Jobs whose duration sits at exactly the same value run after run are hitting their own timeout, not a concurrency cancel — that is the tell.
- **Rate severity by whether the schedules can actually overlap.** Two crons hours apart against a short job cannot collide, so a `cancel-in-progress: true` block there is a hygiene fix, not a live loss. Say which of the two it is: overstating a latent landmine as an incident costs more trust than missing it, and the block is still worth removing because it buys no protection.
  Push the rating down one more level with run evidence before reporting it: a text heuristic ("declares
  `cancel-in-progress: true` and also writes to the repo") overstated one fleet by an order of magnitude — 50
  candidates became 23 with a *constant* concurrency group, 7 with any cancelled run in their last 30, and 1 with
  material loss (`10 of 30`). Sample `?per_page=30` conclusions per workflow and count `cancelled`; a workflow at
  0/30 is hygiene, 10/30 is an incident. Also check the group key: `${{ github.ref }}` scopes cancellation per
  branch, a constant key makes every run contend, and a copy with **no** cancel key queues behind the long run
  instead of replacing it, which is the worse failure.

### Phantom queued runs

Runs that have been `queued` for days produce a contradictory state where the API refuses both verbs:

| Call | Result |
|---|---|
| `POST /actions/runs/{id}/cancel` | `409 Cannot cancel a workflow run that has not been queued yet` (while the run still reads `queued`) |
| `DELETE /actions/runs/{id}` | `204` for the removable subset — a classic PAT with `repo` scope is enough |
| `DELETE` on the corrupted remainder | `403 Could not delete the workflow run` |

The 403 is not a scope problem and not worth retrying: report those ids for a GitHub Support purge and stop. Do not conclude "deletion needs admin scope" from one 403 — try the whole batch first, because the deletable majority will succeed.

### Detector design: never map a fetch error to "stale"

A monitoring script that treats an unreadable workflow history as "no runs" emits a confident, wrong report (this reading produced 232 false STALE entries in one pass). Rules for any fleet script:

- Distinguish `404` from everything else: GitHub 404s `/runs` for a workflow with genuinely zero runs, so 404 is real staleness; `403`/network is *unknown*.
- Bucket unknowns separately (`unknown`), never into `stale`.
- Count fetch errors, print them in the report, and **exit non-zero** when the rate exceeds a few percent — an incomplete sweep must not look like a clean one.
- Check `/rate_limit` before the sweep. A sweep costs roughly 1.1 calls per workflow; unauthenticated 60 req/hr cannot finish it. Get a real token (see `references/auth.md`, and note `git credential fill` only returns the stored credential when run **inside the repo**).
- Build every URL from one base constant that already contains `/repos/<owner>/<repo>`. A missing prefix 404s on **every** workflow, and the 404-means-stale rule above then turns that bug into a confident, fully-populated all-stale report.

### Non-default branches: workflow definitions are per-ref

A workflow file is read from **the ref that triggered the run**, so the default branch's state is not the repository's state:

- Deleting or disabling a workflow on the default branch removes it there only. Every existing branch keeps its own copy, and a `push` to that branch **runs it**. Dead workflows resurrect this way; the tell is a run whose display name is the raw path (`.github/workflows/x.yml`), because that YAML has no `name:` key.
- A fix does not propagate either. A timeout or trigger corrected on `main` leaves every branch running the old copy, so branch runs of that workflow keep failing after the merge. The only durable remedy is deleting the ref — patching workflow files branch-by-branch is unbounded work.
- `schedule:` fires from the default branch only, so cron copies on branches are inert. `push:` and `pull_request:` copies are live. `pull_request` checks execute the base/merge definition, so a PR lint suite is `main`'s current code, not a duplicate of it.
- Only a deploy-source branch (`gh-pages` and equivalents) feeds a real artifact from non-main. Treat that one as production and never delete it.

Find the stale set for free, with no API calls:

```bash
git ls-tree -r main --name-only | grep '^\.github/workflows/.*ya\?ml$' | sort > /tmp/main_wf
for r in $(git for-each-ref --format='%(refname:short)' refs/remotes/origin | grep -v '/HEAD$'); do
  git ls-tree -r "$r" --name-only | grep '^\.github/workflows/.*ya\?ml$' | sort \
    | comm -13 /tmp/main_wf - | sed "s|^|$r\t|"
done | sed 's|\.github/workflows/||' | sort | uniq -c | sort -rn
```

Before proposing deletions, split the refs three ways: already merged (`git branch -r --merged main`), scratch (agent-generated names such as `claude/*`, no open PR), and deploy source. Delete merged and scratch refs, keep the deploy branch, and enable automatic head-branch deletion so the pile-up stops recurring. Record SHAs first — deletion is recoverable only for a window.

### A failure that current HEAD cannot produce = stale-head run

The failing run may have executed an earlier revision, not the code you are looking at. Before debugging the code, compare the run's `headSha` to main's HEAD (`gh run view <id> --json headSha` vs `gh api repos/<o>/<r>/commits/main`), and read the blamed file's recent commit history (`gh api repos/<o>/<r>/commits?path=<file>&since=...`) for a later fix/restore. Reverted-then-restored fixes are common: a routine data commit can revert a dependency-import fix, and a later PR restores it minutes after the failed run. If a restore landed after the failure, rerun the workflow on main (`gh workflow run <wf> --ref main`) and verify the latest completed runs pass — no code change is needed.

### Verify a workflow change against the next run, not the diff

A cron/trigger/timeout edit only takes effect from the **default branch**, so a fix parked on a branch changes nothing. After merging: read the value back out of the merged branch (`git show <remote>/main:.github/workflows/x.yml | grep -m1 cron:`) and then check the *next* run's conclusion. A prior fix that looked correct in the diff left a workflow at 0 of 30 completed runs because the real killer was its own timeout.

Run `scripts/gh_actions_audit.py --repo owner/name` for a first pass (add `--secondary owner/other --secondary-runs 2` to spot-check a second repo); it exits 1 when anything is flagged, so it doubles as a watchdog. Deeper treatment (two-job scheduling, read-only trend monitor, request budgeting) lives in the `trading-strategy-audit` skill's `references/ci-health-monitoring.md`.

## Deciding whether a repo's workflows are redundant vs a second repo

When the user asks "are these workflows ported / can they be disabled" because
two repos seem to overlap (e.g. a legacy site repo vs a consolidated monorepo),
do not guess from names — compare the actual workflow files:

1. List both repos' workflows via the API
   (`gh api repos/<owner>/<repo>/actions/workflows --paginate --jq
   '.workflows[] | {name, path, state}'` — output is newline-delimited JSON,
   parse line-by-line).
2. Normalize paths (strip `.github/workflows/`) and intersect by filename.
   Same filename ≠ same behavior — also grep each file for its live effect:
   lftp/scp/rsync/`tools/deploy_*.py` = DEPLOYS_TO_LIVE (uploads files);
   `curl` to the live domain endpoints = API_TRIGGER_LIVE (mutates site data);
   neither = OTHER.
3. Answer "is it ported" with the split: identical filenames present in both,
   refactored variants (same deploy target, different script), and files that
   exist in only one repo. Only the `only-in-here` set carries disabling risk.
4. Check both repos' Pages (`gh api repos/<owner>/<repo>/pages --jq '.html_url'`)
   — each Pages site is independent; a Pages deploy workflow is repo-specific and
   cannot be assumed covered by the other repo's site.

Disabling the duplicated workflows is safe only when the surviving repo
actually contains the same live deploy/trigger logic. If the user wants to
stop double-deploys, disable the duplicates in the legacy repo and keep the
only-in-legacy set (Pages deploy, unique API triggers) unless they confirm the
live site is served by the other repo. For a large only-in-legacy set,
dispatch parallel subagents to fetch each workflow file and classify it
(DEPLOYS_TO_LIVE / API_TRIGGER_LIVE / OTHER + whether it adds unique value)
before deciding keep vs disable — do not guess from filenames alone.

## Common Failure Patterns

### Test Failures

**Signatures in logs:**
```
FAILED tests/test_foo.py::test_bar - AssertionError
E       assert 42 == 43
ERROR tests/test_foo.py - ModuleNotFoundError
```

**Diagnosis:**
1. Find the test file and line number from the traceback
2. Use `read_file` to read the failing test
3. Check if it's a logic error in the code or a stale test assertion
4. Look for `ModuleNotFoundError` — usually a missing dependency in CI

**Common fixes:**
- Update assertion to match new expected behavior
- Add missing dependency to requirements.txt / pyproject.toml
- Fix flaky test (add retry, mock external service, fix race condition)

---

### Lint / Formatting Failures

**Signatures in logs:**
```
src/auth.py:45:1: E302 expected 2 blank lines, got 1
src/models.py:12:80: E501 line too long (95 > 88 characters)
error: would reformat src/utils.py
```

**Diagnosis:**
1. Read the specific file:line numbers mentioned
2. Check which linter is complaining (flake8, ruff, black, isort, mypy)

**Common fixes:**
- Run the formatter locally: `black .`, `isort .`, `ruff check --fix .`
- Fix the specific style violation by editing the file
- If using `patch`, make sure to match existing indentation style

---

### Type Check Failures (mypy / pyright)

**Signatures in logs:**
```
src/api.py:23: error: Argument 1 to "process" has incompatible type "str"; expected "int"
src/models.py:45: error: Missing return statement
```

**Diagnosis:**
1. Read the file at the mentioned line
2. Check the function signature and what's being passed

**Common fixes:**
- Add type cast or conversion
- Fix the function signature
- Add `# type: ignore` comment as last resort (with explanation)

---

### Build / Compilation Failures

**Signatures in logs:**
```
ModuleNotFoundError: No module named 'some_package'
ERROR: Could not find a version that satisfies the requirement foo==1.2.3
npm ERR! Could not resolve dependency
```

**Diagnosis:**
1. Check requirements.txt / package.json for the missing or incompatible dependency
2. Compare local vs CI Python/Node version

**Common fixes:**
- Add missing dependency to requirements file
- Pin compatible version
- Update lockfile (`pip freeze`, `npm install`)

---

### Permission / Auth Failures

**Signatures in logs:**
```
fatal: could not read Username for 'https://github.com': No such device or address
Error: Resource not accessible by integration
403 Forbidden
```

**Diagnosis:**
1. Check if the workflow needs special permissions (token scopes)
2. Check if secrets are configured (missing `GITHUB_TOKEN` or custom secrets)

**Common fixes:**
- Add `permissions:` block to workflow YAML
- Verify secrets exist: `gh secret list` or check repo settings
- For fork PRs: some secrets aren't available by design

---

### Timeout Failures

**Signatures in logs:**
```
Error: The operation was canceled.
The job running on runner ... has exceeded the maximum execution time
```

**Diagnosis:**
1. Check which step timed out
2. Look for infinite loops, hung processes, or slow network calls

**Common fixes:**
- Add timeout to the specific step: `timeout-minutes: 10`
- Fix the underlying performance issue
- Split into parallel jobs

---

### Docker / Container Failures

**Signatures in logs:**
```
docker: Error response from daemon
failed to solve: ... not found
COPY failed: file not found in build context
```

**Diagnosis:**
1. Check Dockerfile for the failing step
2. Verify the referenced files exist in the repo

**Common fixes:**
- Fix path in COPY/ADD command
- Update base image tag
- Add missing file to `.dockerignore` exclusion or remove from it

---

## Auto-Fix Decision Tree

```
CI Failed
├── Test failure
│   ├── Assertion mismatch → update test or fix logic
│   └── Import/module error → add dependency
├── Lint failure → run formatter, fix style
├── Type error → fix types
├── Build failure
│   ├── Missing dep → add to requirements
│   └── Version conflict → update pins
├── Permission error → update workflow permissions (needs user)
└── Timeout → investigate perf (may need user input)
```

## Re-running After Fix

```bash
git add <fixed_files> && git commit -m "fix: resolve CI failure" && git push

# Then monitor
gh pr checks --watch 2>/dev/null || \
  echo "Poll with: curl -s -H 'Authorization: token ...' https://api.github.com/repos/.../commits/$(git rev-parse HEAD)/status"
```
