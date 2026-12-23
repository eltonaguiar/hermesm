# Auditing a whole workflow registry (hundreds of workflows) without lying to yourself

Use when asked to "review every workflow / every run" in a large monorepo. The failure mode is not the
API — it is inference from a sample that silently truncates.

## The sampling trap (this has produced a published false positive)

- `gh run list --limit N` and `GET /actions/runs?per_page=100&page=N` **both stop at 1,000 results per
  query**. On a repo that fires thousands of runs a day, one 1,000-run sample covers a few hours.
- Consequence: subtracting the workflow names you saw from the active-workflow list produces a large
  "these workflows have not run" set that is pure artifact. Measured on one repo: 1,000 runs covered
  ~4.8 h of a 4,848-run day (21%), and a "189 silent workflows" result was **zero** once checked per
  workflow.
- **Rule: never infer "silent / stale / no recent runs" for a specific workflow from a global sample.**
  Query that workflow directly: `gh api repos/{R}/actions/workflows/{id}/runs?per_page=20`.
- To state true volume, sum `total_count` over **per-hour windows**:
  `gh api 'repos/{R}/actions/runs?per_page=100&created=2026-01-01T00:00:00Z..2026-01-01T01:00:00Z'`
  and add each window's `total_count`. Never present a capped number as the total.

## Window arithmetic runs the other way for `status=failure`

`GET /actions/runs?status=failure` returns an **all-time** `total_count`, while the pages you can fetch
cover weeks — so calling that number "last 24 h" overstates the window by an order of magnitude. Read
the oldest and newest `created_at` you actually hold and state that range. The same caution applies to
`status=success` and any other server-side filter: the filter chooses the population, not the window.

## Rank by recency, never by lifetime count

A workflow with 44 lifetime failures can be 40/40 green now; one with 30 can be 24-failing in its last
40. Pull each workflow's own `/runs?per_page=40`, report the conclusion mix, and keep the lifetime number
only as "history". Ranking by lifetime points the reader at recovered workflows and hides the sick one.

## Silent red: can this workflow tell anyone it broke?

Measure the pair, not the count. Grep each workflow file for any notifier — `send-mail`, `action-send-mail`,
`slack`, `discord`, `webhook`, `create-issue`, `issues: write`, `telegram`, `teams`. A workflow with dozens
of failures and no notifier has never reported anything, and a scheduled one failing every run is invisible
indefinitely. Rank by "failing AND cannot notify"; raw failure counts are dominated by historical storms
from triggers that no longer exist.

Before blaming a cron slot for a cluster, print the per-run list including `event`. Hour-of-day clustering
is usually one push burst (`event: push`, many failures in tens of minutes), not the schedule — scheduled
runs can be 9 of the last 10 green while the hourly bucket looks catastrophic.

## Zero-job cancellations are untested checkpoints

`conclusion == "cancelled"` with **no jobs** is not a failed test — the run never started. For each one,
find the next run of the same workflow: a 0.1–10 minute gap means supersession by the next push. Then
compare the declared concurrency to observed behaviour:

- `cancel-in-progress: ${{ github.event_name == 'pull_request' }}` claims main push runs queue and finish.
- Zero-job push cancellations on main falsify that claim — quote the workflow's own comment next to the
  measurement rather than calling the cancellations unexplained.

Grade the damage correctly: `/compare/{sha}...{main}` with `behind_by: 0` means the SHA is an ancestor of
main (it shipped), and if no completed run ever had that SHA as head, that **checkpoint** was never gated.
Its changes do reach later tested trees, so the honest sentence is "no run evaluated this tree", not
"untested code shipped".

## The ratio that explains the rest of the estate

Commits per CI-run duration. Bucket `GET /commits?sha=main&since=…` by hour and divide by the suite's
wall-clock time. **Above 1.0 commit per run the gate is decorative** — the run finishes against a tree that
has already moved. Intervals of 30–60 s against an 8-minute suite mean ~16 commits land per run, which
simultaneously produces zero-job cancellations, red/green flip-flop and push-run storms; chasing those
symptoms one at a time never converges. Break down commit authors (bot share) to show whether the triage
load is self-generated, and count auto-committing workflows (`git push`, `git-auto-commit-action`) plus
whether each guards concurrency only against itself.

## Secret references vs defined secret names

`GET /actions/secrets` returns **names only, never values** — safe to call. Diff against
`secrets\.([A-Za-z_][A-Za-z0-9_]*)` across the workflow files and classify every occurrence:

| class | verdict |
|---|---|
| defined | fine |
| automatic (`GITHUB_TOKEN`) | never a defect — exclude it from the count |
| undefined but with an inline default (`\|\| 'host'`, `:-`) | intentional optional override — not a defect |
| undefined, no default | passes an empty string — THIS is the defect count |
| near-miss typo of a defined name | fix first; a one-character edit with a key already waiting |

A raw "N undefined" headline overstates by roughly 2x once automatic tokens and defaulted references are
excluded; publish the classification table. Also list near-duplicate **defined** pairs (both spellings
populated) — nothing enforces the twins hold the same value. Severity comes from silence: an empty string
is not an error, so the expression evaluates, the step runs, and the client throws or degrades quietly.

## Artifact volume: traffic is not storage

Newest 100 artifacts: span `created_at` first→last for artifacts/hour. Bucket by
`expires_at − created_at`. **0-day artifacts are upload traffic** (a deploy wrapper re-uploading a whole
site and discarding it); 30–90-day ones are the retained footprint. Extrapolate retained GB/day, never
total GB/day — the two differ by roughly an order of magnitude. Then check which workflows declare
`retention-days` at all: undeclared means the 90-day default, and that is what accumulates.

## Classifying a red run before calling it an incident

1. **Is it still red?** Re-query the workflow's latest runs. A 1,000-run window that ends mid-incident
   reports failures that no longer exist; three of four failure classes were already green when read.
2. **`startup_failure` is its own class.** The API returns `jobs: []` and **no log exists**. Several
   different workflows failing inside a few minutes is infrastructure, not code. Check the next
   scheduled run before reporting it.
3. **Read which step failed, not just which test.** `gh api repos/{R}/actions/runs/{id}/jobs` names the
   step; `gh run view <id> --log-failed` prints that step's own stdout. A red "tests" workflow can be
   failing on an acceptance/gate step that never reaches pytest.
4. **Two red bursts can be two different defects.** Classify each burst separately: a 35%-failure
   workflow may be one fixed bug plus one open one, not chronic flakiness.

## Cancellations: find the concurrency group before blaming the workflow

- `concurrency: {group: <shared-name>, cancel-in-progress: true}` **serialises across workflows**. A deploy
  that joins a generic group (e.g. `github-pages`) is killed by, and kills, every other workflow in that
  group. Print the group name; often only a handful of files reference it, which makes the fix small.
- Self-cancellation happens when trigger cadence < run duration: measure both. A workflow declaring a
  twice-hourly cron but firing every ~8 minutes with 4-minute runs will collide with itself.
- Per-ref groups (`group: guard-${{ github.ref }}`) cancelling superseded pushes are **expected**, not a
  defect. Separate those from shared-group collisions in the report.

## Static scan of the workflow files (cheap, finds different things than run history)

Fetch every file under `.github/workflows` from `raw.githubusercontent.com` (concurrent threads; no API
budget) and grep for:

| Check | Why |
|---|---|
| `pull_request_target` + checkout of PR head | fork PR can reach secrets |
| `sk-`, `ghp_`, `AKIA`, `xoxb-` literals | committed credentials |
| `echo ... ${{ secrets.` | secret printed to a public log |
| `actions/checkout@v1-3`, `setup-python@v1-4`, `upload-artifact@v1-3`, `cache@v1-2` | deprecated runtimes get force-migrated/broken |
| missing `timeout-minutes` | a hung step burns the job cap |
| missing `permissions:` | workflow inherits the repo default token scope |
| `continue-on-error: true` | advisory step that looks gating |
| `git push` with neither rebase nor retry | push-race class (see `github-actions-triage/references/push-race-fixes.md`) |

**Classify `|| true` by what it wraps.** Almost every hit is git plumbing (`git add`, `commit`,
`rebase --abort`, `stash`), `pip install`, or a log tail — benign. Only `|| true` on a *test or gate
command* means the gate cannot fail. Read the comment above the line: `# Warning-only` is a deliberate
decision, not a defect, and saying so beats filing it.

## Log-backed fleet review: population, classes, deliverable

When the ask is "review every active workflow, with logs", the pass has four stages. Do them in this order;
each one has a wrong answer that looks right.

1. **Population = a YAML parse, not a file listing and not a regex.** Fetch every `.github/workflows/*.yml`
   from `raw.githubusercontent.com` (no API cost, concurrent), `yaml.safe_load` each, and read triggers from
   `d.get(True) if True in d else d.get("on")` — an unquoted `on:` key parses as boolean `True`. Schedule
   membership is `on["schedule"][*]["cron"]`. A regex over the text pulls in comments mentioning "cron"
   and `workflow_call` inputs named `schedule` (measured: 10 false members out of 345). Record `triggers`
   per workflow at the same time — `workflow_dispatch` on nearly every file is normal, not a finding.
2. **Last run = the newest run on the branch and event you actually mean.** Bulk: page
   `/actions/runs?branch=main` (caps at 1,000 → a few hours on a storm repo), join by `workflow_id`. Fallback
   per workflow: `/actions/workflows/{id}/runs?branch=main&per_page=1`. **Without `branch=` you inherit other
   branches' push runs** — one branch with a YAML break made 117 workflows look failed on main inside the
   same four minutes. Once `head_branch` shows it, call it a branch incident, not a main outage.
3. **Read the log of every run you call green, not just the red ones.** `gh run view <id> --log`, then search
   for runner-emitted `##[error]` at line start and `Traceback`. A green conclusion carrying either is
   `GREEN_WITH_ERRORS` — the defect happened and nothing reported it. Exclude `::error::` inside a
   `##[group]Run` block unless the step exits non-zero; that is the workflow's own script text echoed.
4. **Classes to publish**, one row per workflow with its run id and log size: `GREEN` ·
   `GREEN_WITH_ERRORS` · `FAILED` · `CANCELLED` · `SKIPPED` (jobs exist, every one skipped) ·
   `NO_RUN_ON_MAIN` (PR-only gates and `workflow_call` templates belong here by design — say so) ·
   `IN_FLIGHT` · `DISABLED`, plus separately `failures_in_window` = workflows that failed earlier and are
   green now. Publish both "failed now" and "failed earlier", or the page contradicts last hour's.

Deliverable: a generated JSON (counts + rows) that the page renders, plus a markdown report. Never hand-edit
a rendered page's numbers — regenerate from the JSON, then verify by fetching the live URL and comparing its
`counts` against the JSON you wrote. Quote one log line per defect (the `##[error]` text, or the traceback's
`TypeError: …`) so every row is falsifiable.

### Three numbers that are almost always wrong on the first pass

| suspect number | why it is wrong | what to do |
|---|---|---|
| "N workflows have no log content" | your own quota exhausted mid-sweep; the fetches returned ~500 B 403 bodies | check `bytes < 1200`, re-check `rate_limit`, re-read that set after reset |
| "N workflows failed at HH:MM" | per-workflow `runs?per_page=1` returned **branch** runs | re-query with `branch=main`, print `head_branch` |
| "N workflows are broken" | the failure was already fixed and the latest run is green | report as `failures_in_window` and keep the log evidence for the past failure |

Withdraw each of these on the same channel you published it, naming the wrong figure and the measurement
that replaced it. A page that quietly drops a row teaches readers to distrust the whole table.

## Reporting shape that survives review

- Per-workflow table over **each workflow's own last N runs**, not a global sample: name, runs in window,
  ok/fail/cancel. This is the only table that can rank reliability.
- Quote the window and its cause next to any rate. A window containing one platform blip will rank every
  workflow that happened to be scheduled inside it.
- State which failures are **open** vs **already recovered**, with the commit or timestamp that closed them.
- When you get a number wrong, retract it in the same channel and publish the measurement that proves the
  retraction — a corrected method is worth more to peers than a clean-looking table.

## A fix can turn its own test red

When a test exercises "no artifact exists" by passing `artifact=None`, and the code reads `None` as "load
the default path", **adding the default artifact breaks the test** — the test is right, the call is
ambiguous. Do not relax or delete that case: it is usually the only test pinning fail-closed behaviour.
Fix the call (explicit sentinel or `artifact_path=`), or point the test at a path that cannot exist.
