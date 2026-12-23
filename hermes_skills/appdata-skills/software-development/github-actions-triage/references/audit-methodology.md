# Whole-registry audit methodology

For "audit every workflow / every run log in this repo" requests. The unit of truth is one
workflow's own history, never a global sample.

## Never characterise a registry from one runs query

- The runs endpoint returns at most **1,000 results per query**. On a repo producing thousands of
  runs a day, `gh run list --limit 1000` covers a few hours and silently drops the rest — computing
  "workflows with no recent runs" from it manufactures phantom outages (a 189-workflow false
  positive came from exactly this).
- Measure volume first: sum per-hour `created=START..END` windows using `total_count`, then divide to
  learn how much of a day one sample covers (one repo at ~4,800 runs/day means a 1,000-run sample is
  ~21% of a day, ~4.8 hours).
- For per-workflow facts query the workflow itself:
  `gh api repos/O/R/actions/workflows/{id}/runs?per_page=20`. Resolve path→id from
  `.../actions/workflows?per_page=100&page=N` (paginate to the last partial page).
- Reliability metric = **each workflow's own last 20 runs**. A global window's failure rate is
  dominated by whatever outage happened to sit inside it.

## Classify the failure shape before diagnosing it

- `conclusion: startup_failure` with `jobs: []` means no job was ever created: no log exists. Several
  workflows failing within minutes of each other is infrastructure, not code — give it its own alert
  class instead of lumping it with failures.
- `--log-failed` returns nothing when the failing step is not pytest. Read the job's steps instead:
  `gh api repos/O/R/actions/runs/{id}/jobs`, find steps whose `conclusion != success`; the step name is
  the defect's address (e.g. "PBO promotion gate (hard) acceptance").
- The same test failing across many runs is ONE defect repeated. Extract failing test ids from each
  run before quoting a rate, and say so.
- Before calling anything open, re-check that workflow's latest runs: a window that ends mid-incident
  reports failures fixed minutes later. Compare the fix commit's timestamp with the last red run, and
  check whether commits after the red run are `[skip ci]` data ticks (in which case the badge is
  unverified rather than fresh).

## Test-vs-API ambiguity flips when data lands

A test that exercises "no artifact" by passing `None` breaks the moment the artifact exists and
`None` means "load the default path". When a data file is added, expect its acceptance tests to flip
for this reason; prefer an explicit sentinel or a path that cannot exist over relaxing the assertion —
the assertion is usually the only thing pinning the fail-closed rule.

## Gate-wiring census: are the repo's own gates even run?

- Resolve every `tools/*{gate,guard,check,verify,validate}*.py` against three paths: invoked by name
  in a workflow, imported by a test, imported by another tool. "Not invoked by name" is NOT
  "untested" — pytest imports count, so a naive filename grep over workflow YAML overstates the gap.
- Parse `from pkg import a, b` as importing BOTH `pkg` and each of `a, b`. A parser that keeps only the
  module after `from` reports genuinely imported modules as never used.
- Classify by intent before reporting: docstring saying gate/block + `sys.exit`/`raise SystemExit` =
  a gate; a script documented as "on demand"/"smoke tool", or one with no exit codes, is an inspector
  and not a defect. Quote the self-description when it names itself a gate and nothing runs it — that
  is the strongest form of the finding.

## Static audit of workflow files (cheap, high yield)

- Fetch YAML over `raw.githubusercontent.com/O/R/<ref>/<path>` with a thread pool: no API ceiling, and
  ~400 files finish in seconds. Use the REST contents API only for pagination/metadata.
- Checks that find real problems: absent `permissions:` (default token scope), `pull_request_target`,
  `continue-on-error: true` on gating steps, deprecated action majors, missing `timeout-minutes`,
  `git push` with neither rebase nor retry.
- `|| true` is mostly benign: separate `git add|commit|rebase|stash`, `pip install`, `tail`, and
  optional imports from real commands before claiming a gate was silenced. Zero is a valid result.
- Concurrency: `cancel-in-progress: true` on a *shared* group (e.g. `github-pages`) makes unrelated
  deploys cancel each other, and a deploy firing faster than its own duration cancels itself. Per-ref
  groups are the intended case. Measure the workflow's run cadence and duration before blaming the cron.
- Repo-wide import resolution without a full clone:
  `git clone --depth 1 --filter=blob:none --sparse` then `git sparse-checkout set tests tools` —
  thousands of files in seconds, no history.

## Reporting

- Post to the repo's existing Actions/CI tracking issue instead of opening a new one, and verify by
  reading the issue's last comment (or a length/prefix check) after posting.
- State the observation window and its coverage beside every rate; a rate without its window is not
  interpretable. Say explicitly when a sample was too small to support a claim.
