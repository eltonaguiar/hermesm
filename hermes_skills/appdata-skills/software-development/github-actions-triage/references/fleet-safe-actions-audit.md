# Auditing a shared repo's Actions without burning quota or clobbering a fleet tracker

For repos where several agents push concurrently and a peer already keeps a job database. The goal is
one honest health report that a maintainer can act on, produced without re-pulling what the fleet
already knows and without writing into somebody else's state.

## Respect the existing pull ledger before you call the API

Check for a repo-side ledger tool first (`tools/gha_pull_ledger.py` is the common shape) and read its
COVERAGE, not its docs:

```bash
python tools/gha_pull_ledger.py coverage     # records, fresh/stale, total REST cost, by kind
python tools/gha_pull_ledger.py recent       # newest conclusions, including keys peers named differently
```

Then pull only what is stale, and record what you pulled **as the conclusion**, not as a call log:

```bash
python tools/gha_pull_ledger.py record --kind runs_list --key runs:failure-<window> \
  --summary "20 most recent failures: CI Tests 12 jobs / 6 runs, all at the same step; ..." \
  --cost 2 --source api --agent <seat> --ttl-min 240
```

Why it matters: the recurring incident in these repos is two agents pulling the same 400 logs in one
morning and exhausting a 5,000/hour budget. The ledger exists because "do we know this yet?" must be
answerable without asking GitHub again. `--cost` is REST calls actually spent, so the next agent can
budget.

**Never open or write the fleet's own tracker** (`gha_tracker/gha_job_tracker.sqlite3` and friends). Read
it if you must, but a second writer corrupts somebody's incremental state; publish your findings as your
own JSON artifact plus an issue comment instead, and say in the report that the tracker was untouched.

## Sampling that answers "is CI healthy?"

`runs?per_page=100` is dominated by whatever fires most often, so it reports a healthy-looking window
while six workflows fail every time they fire. Pull both:

```bash
gh api repos/$OWNER/$REPO/actions/runs?per_page=100            # base rate + in-flight
gh api repos/$OWNER/$REPO/actions/runs?status=failure&per_page=20   # the actual defects
```

A repo can legitimately be "87 success / 13 in flight / 0 failures in the last 100 runs" and still have
a workflow that has never once passed — say both, and say which window each number covers.

## Per-job health, which is what a maintainer needs

Workflow-level conclusions are too coarse to act on. For each recent failing run, fetch the jobs and
name the **step**:

```bash
gh api repos/$OWNER/$REPO/actions/runs/$RUN_ID/jobs --jq \
  '.jobs[] | select(.conclusion=="failure") | {job:.name, step:(.steps[] | select(.conclusion=="failure") | .name)}'
```

Then pull ONE log per distinct failure mode — not per run — and quote the summary line and the
assertion, which is what makes the report actionable:

```bash
gh run view $RUN_ID -R $OWNER/$REPO --log-failed | grep -E 'FAILED|assert|Error|passed' | tail -40
```

A per-job table (workflow · job · failing step · count · root cause) is worth more than any number of
run links, because the same step failing 12 times across two matrix legs is one defect, not twelve.

## Distinguish a fixture drift from a product break, and say which

`1 failed, 9,217 passed` at a single step is a contract change, not a red product: report the exact test
id and the assertion diff, then recommend the assertion change that restores the additive-field
contract (assert a SUBSET of keys, not dict equality) rather than loosening the writer.

## `startup_failure` on every workflow is not your YAML

When all workflows fail with `startup_failure` at once, do not start editing workflow files. Rule out, in
this order: (1) did the failing commits touch `.github/workflows/` at all — `git show --name-only`;
(2) `actions/permissions` enabled and `allowed_actions`; (3) every workflow `state` still `active`;
(4) githubstatus.com incidents. If all four are clean, the cause is outside the repo (account limit, org
policy) and it usually clears on its own — say so and keep the verification item open rather than
churning your own files.

## What to publish

Post to the repo's existing CI digest issue rather than opening a new one; include the window you
sampled, the per-job table, the root cause with the exact log line, and the limits of the sample (first
API page, N runs, only one log pulled). Recommend reporting **failure streak + first failing sha** next
to each workflow: every one of these fails deterministically when it fires, so "latest run failed" is less
actionable than "failed 6 times since sha X".
