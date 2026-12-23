# Reporting fleet-wide Actions health into an existing digest issue

Use when asked to "look into the CI analysis work", "produce a per-job health report", or to
contribute to a repo that already has a failure digest issue and its own pull/cost tracking.
The job is a report into someone else's workflow, not a takeover of it.

## Do not write the owner's tracker

Repos that track Actions cost carry a local database (`gha_tracker/gha_job_tracker.sqlite3` and
similar). Treat it as read-only-to-you: do not open it for write, do not "fix" its schema, do not
duplicate it. Produce your own artifact (JSON or markdown) and post the finding where the owners
read it. Two writers to one tracker is how a cost ledger becomes untrustworthy.

If the repo ships a pull ledger (`tools/gha_pull_ledger.py` with `coverage`, `check`, `record`),
use it instead of inventing bookkeeping:

```bash
python tools/gha_pull_ledger.py coverage          # what is already pulled, and is it stale
python tools/gha_pull_ledger.py check --kind run_logs --key run:123456   # before re-pulling
python tools/gha_pull_ledger.py record --kind run_jobs --key run:123456 \
  --summary "<the conclusion, not 'I called the endpoint'>" --cost 11 --agent <seat>
```

Record one entry per pull with the REST cost, so the next agent does not pay for the same sample.
A `--summary` of "fetched jobs" is worthless; "both matrix legs fail on one test, writer emits 7
optional keys the fixture does not expect" is the thing worth caching.

## The health sample that actually finds failures

**A last-N-runs window can be completely green while the repo is red.** High-frequency workflows
dominate it: measured on one repo, the last 100 runs were 87 success + 13 in flight with **zero
failures**, while 20 failures sat just outside the window. Always ask for failures explicitly:

```bash
gh api "repos/$R/actions/runs?status=failure&per_page=20" --jq '.workflow_runs[] | "\(.created_at) \(.name) \(.head_sha[0:7])"'
gh api "repos/$R/actions/runs?per_page=100" --jq '[.workflow_runs[].conclusion] | group_by(.) | map({(.[0]|tostring): length})'
```

Report both: the window's pass rate ("not currently red") and the filtered failure list ("these
fire red every time"). Those are different facts and only the second is actionable.

## Per-job table: runs → jobs → failing step

A run-level table hides which job broke. Resolve one level down, capped at ~10 runs so the cost stays
around a dozen calls:

```bash
gh api "repos/$R/actions/runs/$ID/jobs?per_page=40" \
  --jq '.jobs[] | select(.conclusion=="failure") | {name, step: ([.steps[] | select(.conclusion=="failure") | .name][0])}'
```

Group the result by workflow **and** by failing step. Repeated identical step names across matrix
legs mean one defect, not N — say "12 failing jobs, 6 runs, one shared step" rather than reporting 12.

## Root-cause exactly one run, not all of them

`gh run view <id> --log-failed` returns tens of thousands of lines; the last ~40 carry everything you
need: the `N failed / M passed / K skipped` summary, the `FAILED <test>::<case>` line, and the assert
diff. Pull it once and quote it. Reading logs for every failing run burns quota to learn the same
thing.

Reading the ratio is the diagnostic:

- **`1 failed, 9217 passed`** — fixture drift, not a product break. The writer/payload changed shape
  and one assertion was not updated. Fix by asserting a **subset** (`expected.items() <= row.items()`)
  when the payload is documented as additive, so the next added field does not red the suite again.
- **A whole file or stage failing** — real break; treat as a defect, not a fixture.
- **Same step failing in every run since one sha** — deterministic, so report the streak and that sha.

## What makes the report useful

- **Streak + first failing sha per workflow**, not "latest run failed". Every workflow in a mature repo
  either passes or fails deterministically; "has failed 6 times since `abcdef1`" is the sentence a
  maintainer can act on.
- **Label jobs that fail by design.** A job that fails only when secrets are absent should be
  `neutral`/skipped, not `failure`; report it as a classification bug rather than counting it as a defect.
- **State the sampling limits** in the report: one page of workflows, N runs, which logs you actually
  read, and that you did not touch the tracker.

## Posting and verifying

```bash
# write the body from Python with LF endings, then
gh issue comment <number> -R owner/repo --body-file ./report.md
gh api repos/owner/repo/issues/comments/<comment_id> --jq '{created_at, user:.user.login, len:(.body|length)}'
```

Verify by reading the comment back and checking for a phrase that only your report contains — a
successful `gh issue comment` prints a URL, which is not proof the body arrived intact. If you quote
paths with backticks, remember your probe string must include them.
