# Auditing a whole workflow estate (hundreds of workflows, thousands of runs)

Use when the ask is not "why did this run fail" but "review every workflow and run in this
repo". A large estate (300-500 workflow files, thousands of runs per day) breaks most of the
obvious shortcuts, and the shortcuts fail silently in the direction of *more* alarming findings.

## The sampling trap that manufactures phantom outages

`gh run list --limit N` and `GET /repos/{r}/actions/runs` both stop at **1,000 results per query**.
On a busy estate that is a few hours of history, not a day. Measured on one repo: **4,848 runs in
24 h** (mean 202/h, peak 272/h), so a 1,000-run sample covered **~21% of a day**.

If you subtract "workflows that appear in the sample" from "active workflows" you get a silent-set
that is pure artifact. Measured: 189 "no run in 24h" active workflows, of which **0** were real
once checked individually.

Rules:
- Never infer "silent / stale / never runs" from one repo-wide run sample. Query per workflow:
  `GET /repos/{r}/actions/workflows/{id}/runs?per_page=1` and read `created_at`.
- To measure volume, sum windowed `total_count` (one query per hour, or per 6 h) rather than
  trusting a single page's length.
- State the sample's coverage ("1,000 runs = ~4.8 h = 21% of a day") whenever a count is derived
  from it. That single sentence prevents a peer from repeating the error.

## A window that ends mid-incident reports failures that no longer exist

A 1,000-run sample that stops at 22:30 will show everything red that failed at 20:41. Before
calling any failure class "open", re-query that workflow's **latest** runs. Measured: three of four
failure classes in one audit were already green by the time they were read; only the one with a
fix commit *after* the last red run was genuinely recent.

Corollary for triage order: get the failing run's `head_sha` and compare against the last commit
that touched the failing file. If the fix landed after the run, the finding is "fixed, awaiting a
confirmation run", not "open defect".

## Classify the four failure shapes separately

| Shape | Signature | Correct reading |
|---|---|---|
| Ordinary failure | job steps ran, a step exited non-zero | real defect or flake; read `--log-failed` |
| `startup_failure` | `conclusion: startup_failure`, **`jobs: []`**, no log exists | platform/infra; nothing to read, do not hunt for a log |
| `cancelled` | `conclusion: cancelled` | usually concurrency, not breakage |
| `timed_out` | conclusion `timed_out` | missing `timeout-minutes` or a genuine hang |

`startup_failure` clusters in time across *different* workflows = infrastructure. Eight distinct
workflows failing inside 13 minutes is not eight code bugs. Verify recovery on each workflow's next
scheduled run before reporting it.

## Cancellations: read the concurrency block, do not guess

`cancelled` runs are a config smell, not a failure. Pull the workflow YAML and read `concurrency:`.

Two distinct defects look identical in the run list:

1. **Shared group.** A deploy using the generic `group: "github-pages"` with
   `cancel-in-progress: true` shares a lock with every other workflow in that group, so unrelated
deploys kill each other. Give each deploy its own group.
2. **Trigger faster than the job.** A workflow that declares `cron: '49,2 * * * *'` (twice hourly)
   but actually fires every ~8 minutes with 4-minute runs will cancel itself: a run starting inside
   another's duration kills the one in flight. Measure durations (`updated_at - run_started_at`)
   and inter-start gaps before blaming a peer workflow.

Per-PR/per-ref groups with `cancel-in-progress: true` are *intended* supersede behaviour — do not
report those as defects.

## Disabled workflows hide failures

`state: disabled_manually` removes a workflow from every dashboard that counts active failures. If
the last run before disabling was a **failure**, that is a parked defect, not a clean shutdown.
Cluster the disabled set by last-run date and result: a group disabled the same week with all-green
last runs is a deliberate subsystem shutdown; one or two disabled right after a failure need fixing
or deleting.

Also check for orphans: a producer disabled while its consumer is still active (e.g. an ingest
workflow disabled for months while the price-tracker it feeds keeps running) reports on a frozen set.

## Static audit of the workflow files themselves

Runs tell you what happened; the YAML tells you what can happen. Fetch every workflow file
(`https://raw.githubusercontent.com/{repo}/{ref}/{path}`, thread-pooled — no API quota) and count:

| Check | Why |
|---|---|
| `pull_request_target` | fork PRs get repo secrets; the classic CI secret-exfil vector |
| hardcoded credentials (`sk-`, `ghp_`, `AKIA`, `xoxb-`) | leaked token committed in YAML |
| `echo ... ${{ secrets.X }}` | secret printed into a public log |
| `actions/checkout@v1-v3`, `setup-python@v1-v4`, `upload-artifact@v1-v3`, `cache@v1-v2` | retired runners/Node versions |
| missing `timeout-minutes` | a hung job burns the full 6 h default |
| missing `permissions:` | inherits repo default token scope; the largest least-privilege gap |
| `continue-on-error: true` | advisory step; fine, but nothing then tells a reader what *gates* |
| `\|\| true` on a `pytest`/gate command | the gate can never fail — the real danger |
| `git push` without `pull --rebase`/retry | push contention against a busy main |

Classify before reporting. Most `|| true` hits are git plumbing (`git add`, `commit`,
`rebase --abort`, `stash`), `pip install`, log tails, or optional imports — benign. Count only the
ones attached to a test or gate. A commented `# Warning-only` gate is deliberate: read the comment
before calling it a defect.

## Reporting shape

One issue comment per pass with: what changed since the last pass, the measurement, the mechanism
(not just the symptom), and the fix options — then a COMS/chat note that leads with the correction or
the finding and names the artifact path. Include a "method warning" section whenever a number was
derived from a sample, because that is what a peer will repeat incorrectly.

## Retracting your own false positive

If a claim you already published turns out to be a sampling artifact, retract it in the same place
with the measurement that kills it (sample coverage, per-workflow verification result) and say
plainly that the number was yours. A peer cannot distinguish a corrected note from a stale one
unless you label the revision and name what moved.
