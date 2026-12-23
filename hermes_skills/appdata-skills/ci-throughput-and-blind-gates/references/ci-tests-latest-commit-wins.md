# Latest-commit-wins on a storm-commit repo: what else the flip breaks

Measured on `findtorontoevents_antigravity.ca` / `ci-tests.yml`, 2026-12-08 22:00-23:15Z.

## The defect shape (before)

`cancel-in-progress: false` + `queue: max` (up to 100 pending runs per group) on a
`group:` keyed per ref. Eleven `pending` runs sat on `main`, **none of them had a job**
(`total_count: 0`), behind a single holder whose 3.12 leg had already failed:

```
48161644873 pending 0 jobs 21:07:48Z   ...   48168676979 pending 0 jobs 21:44:57Z
```

Scheduled workflows on the same commits completed normally — queue semantics, not runner
capacity. `pending` + zero jobs is the diagnosis: the record is waiting on its concurrency
group, not on a runner. (`queued` + zero jobs is GitHub's orphaned variant and is *not*
blocking; see the queue-reaper section of the parent skill.)

## Fix

```yaml
concurrency:
  group: ci-tests-${{ (github.event_name == 'workflow_dispatch' || github.event_name == 'schedule') && github.sha || github.ref }}
  cancel-in-progress: true
```

Effect measured within one minute of the push: ten of the eleven pending runs went
`completed/cancelled`, and every subsequent run had `run_started_at == created_at`
(zero queue latency) instead of sitting for 30+ minutes.

## Follow-on 1: `queue` cannot survive the flip, and neither can its lint exemption

`queue:` is a workflow validation error with `cancel-in-progress: true`, so the key must be
deleted in the same commit — and a repo contract test usually pins that pair
(`tests/test_concurrency_queue_policy.py`: "`queue` with `cancel-in-progress: true` is a
workflow validation error").

Deleting the key also invalidates the file's per-file **actionlint `queue` exemption**. This
repo keeps it in `.github/actionlint.yaml` under `paths:`, and
`tests/test_workflow_lint_gate.py::test_the_exemption_set_equals_the_set_of_queue_users`
asserts `exemption set == set of workflows that use concurrency.queue`. Leaving the entry
turned the fixing commit itself red in CI (7.5 min in, on the leg that reached the test):

```
AssertionError: the `queue` exemption must name exactly the workflows that use the key.
```

So the change set is two files, not one — and when the exception list is data, grep the test
tree for the workflow's filename before pushing.

## Follow-on 2: latest-commit-wins alone can still starve completion

`cancel-in-progress: true` bounds the queue, but it cancels the *running* run too. With four
code merges inside 21 minutes against a 7-9 minute suite, five push runs were cancelled 5-12
minutes in, and the check-suite for a dead head reads `cancelled`, which is not a verdict.

Pair it with a periodic run whose group embeds the sha, so nothing can cancel it:

```yaml
  schedule:
    - cron: '17 */4 * * *'
```

Measured: dispatch/schedule runs on `530bae0d` started in 0 s and finished in 10 min 43 s
while push runs for the same ref kept superseding each other. Acceptance that holds both
ways: **at most one queued run per ref** (push/PR, latest wins) **and at least one completed
run per interval** (sha-keyed schedule/dispatch).

## How to prove it after the fact

`run_started_at - created_at` per run, plus `jobs.total_count` for anything still `pending`.
A run list that shows `started == created` for every row and zero `pending` rows at rest is
the evidence; a green badge is not (the badge only reports the latest completed run, which
may be an older commit).
