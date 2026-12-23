# CI health metrics beyond pass/fail

A green run list says almost nothing. These seven measurements turn a pipeline into numbers, each
with the call that produces it. Run them before calling a pipeline healthy or a failure isolated.

## 1. Commit rate vs run duration - is the gate even a gate?

- Commits/hour: `GET /repos/{repo}/commits?sha=main&since=<iso>&per_page=100`, paginate (6 pages ~ 600).
- CI duration: `updated_at - run_started_at` on a completed run.
- Authors: `commit.author.name` - auto-committing repos are mostly bot traffic; name the bot and its share.
- **Rule: commits-per-run-duration > 1.0 means the run gates a tree that is already stale when it
  finishes.** Report that ratio with any "CI is green" claim. Many auto-committing workflows each
  guarding only against themselves is the usual cause; each commit then fans out to every
  push-triggered workflow (measure fan-out: distinct commits vs push runs).

## 2. Queue latency - the best single predictor of a verdict

- Per run: `queue = run_started_at - created_at`, `duration = updated_at - run_started_at`.
- Cross-tab queue buckets against conclusions. In one board every run that waited more than a minute
  failed (28/28) while immediate starts failed 19% - so treat queue time as a covariate before
  blaming a commit.
- Cancelled runs with **zero jobs** (`GET /actions/runs/{id}/jobs` -> empty) are neither pass nor
  fail: they never started. Count them separately, and check whether that head SHA ever got a
  completed run at all (`GET /compare/{sha}...{tip}`) - an ancestor-of-main SHA with no completed run
  shipped untested.
- A workflow comment claiming "main runs now queue and are allowed to finish" is a claim, not a
  measurement; count the cancellations against it.

## 3. What the suite did not run

- pytest summary: `collected N / M deselected / K skipped / S selected` then
  `= X passed, Y skipped, Z deselected, W xfailed`.
- A quarantine list written inline in the workflow (`cat > /tmp/known_drift_tests.txt <<'EOF'`) is a
  permanent exclusion. Count entries vs the deselected figure - they drift (one board: 73 in the
  file, 87 deselected).
- A "non-blocking visibility" step that drops uncollectable node ids exits 0 having executed nothing.
  Grep its output for result lines (`\d+ passed`), never for `::notice::` - a notice is not a verdict.
- Fixture-gated suites (module-level `pytest.skip` while a gitignored payload is absent) are
  uncollectable forever on CI. The fix is to materialise the fixture, not to drop the ids.

## 4. Coverage of the code that decides

- pytest-cov table: `<file> <stmts> <miss> <cover%> <missing-lines>`.
- The module that makes the decision is usually the least covered one; if the decision branch sits in
  the `missing` range, the decision is untested no matter how many tests pass. Publish the coverage
  figure beside any gate claim, and treat sub-20% on a gate module as "the acceptance test is the
  only evidence".

## 5. Secrets - names only, never values

- Defined: `GET /repos/{repo}/actions/secrets` returns names and timestamps, not values.
- Referenced: regex `secrets\.([A-Za-z_][A-Za-z0-9_]*)` over every workflow file.
- Classify every use: `defined` / `undefined but has an inline default (|| fallback)` /
  `undefined with no default` / `automatic` / `near-miss typo of a defined name`
  (difflib cutoff ~0.9).
- **Only undefined-with-no-default is a defect** - the expression evaluates to `""` and the step runs
  anyway, so it fails silently or degrades. Never report `GITHUB_TOKEN` as missing: it is automatic.
- Also list near-duplicate *defined* pairs (`X` and `X_FREE`, `A_B` and `AB`): both spellings existing
  means nothing checks they hold the same value.

## 6. Artifacts - traffic is not storage

- `GET /repos/{repo}/actions/artifacts` (paginate; `total_count` is the real total).
- Rate: span of the newest 100 `created_at` -> artifacts/hour.
- Bucket by `(expires_at - created_at)` days. 0-day artifacts are upload bandwidth, not retention;
  compute the two separately or you overstate the durable footprint several-fold.
- The dominant producer is usually the pages deploy (whole site re-uploaded per push). Recommend
  `retention-days: 1` there, and check which uploaders set `retention-days` at all - the rest inherit
  the 90-day default.

## 7. Can it tell anyone?

- Scan each workflow for a notify surface: `send-mail`, `slack`, `discord`, `webhook`,
  `create-issue`, `issues: write`, `telegram`, `teams`. A workflow with a schedule and no notify step
  failing every run is invisible.
- Rank by cumulative failures **and** recent rate. Cumulative counts are dominated by historical run
  storms (a burst of push-triggered failures within an hour) and by triggers that no longer exist -
  check the workflow's current `on:` block before assuming the trigger is live.
- Alert on scheduled-failure streaks, not single failures: two runs on an hourly job is noise, six is
  a dead job.

## Reading a run log

- `gh run view <id> --log` to a file; split each line on the first `"Z "` to recover content; step
  boundaries are `##[group]Run ...` / `##[endgroup]`.
- Heredoc bodies and the exact pytest invocation are echoed into the log, so the quarantine list and
  the selected node ids are recoverable from the log alone.
- **Zero `PASSED` lines for a test file is not evidence it was deselected** - check whether the step
  runs it as a standalone script (`python tests/test_x.py`), which prints its own PASS/FAIL text and
  never a pytest result line. Raise the suspicion, then refute or confirm it against the step command
  before reporting it.

## Presenting the numbers

- State the window and denominator with every rate. "175 failures" is meaningless without it: 11 days
  vs 24 h reverses which workflow looks worst.
- When a measurement refutes a hypothesis you already published, record the refutation in the same
  artifact rather than quietly replacing the claim.
- Distinguish latent from live exposure: a bypass that no current row exercises is still worth naming,
  but say that the count is zero today.
