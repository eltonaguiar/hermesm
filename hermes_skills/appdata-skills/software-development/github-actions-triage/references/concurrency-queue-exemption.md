# `concurrency.queue` — valid GitHub syntax that actionlint rejects

Learned 2026-12-10 reviewing a PR that added `queue: max` to two workflows.

## The key is real

- GitHub changelog 2026-05-07: `concurrency.queue: single|max`.
- `single` (default) = one pending run per group; a new arrival cancels and replaces the pending one.
- `max` = up to 100 pending runs, processed FIFO by time-queued (not by dispatch time).
- `queue: max` + `cancel-in-progress: true` is a **validation error** — the workflow will not run.

## The linter is behind

- actionlint 1.7.7 (and reportedly 1.7.12) has no schema entry and reports
  `unexpected key "queue" for "concurrency" section`. Tracked as rhysd/actionlint#657 / #746.
- So a red `Workflow lint (actionlint)` on a `queue:` change is **not** proof the YAML is wrong.

## But the repo's own contract may still make it a real defect

In `eltonaguiar/findtorontoevents_antigravity.ca`:

- `.github/actionlint.yaml` holds a per-file `paths: -> ignore:` entry for every legitimate `queue`
  user, with the message `'unexpected key "queue" for "concurrency" section'`.
- `tests/test_workflow_lint_gate.py::test_the_exemption_set_equals_the_set_of_queue_users` does
  `exempted == _queue_users()` over parsed workflow YAML (both workflow-level and job-level
  `concurrency:` blocks), so a new `queue:` user without an entry fails deterministically with
  `uses queue, not exempted: [...]`. A stale entry fails as `exempted but unused`.
- The lint step deliberately has **no** global `-ignore` flag (`test_there_is_no_global_ignore_flag`),
  because that would also swallow a genuinely invalid `concurrency` key in the other 400+ workflows.
- `tests/test_workflow_lint_gate.py` also rejects duplicate mapping keys in the config — a duplicate
  `paths` key is invisible to `yaml.safe_load` but makes actionlint exit 3 and the whole gate dead.

## Correct review response

1. Confirm the key is the documented one (changelog/docs), not a typo.
2. If the repo has an exemption mechanism, the finding is "add the entry for `<file>`" — a real defect
   in the PR, phrased as the smallest concrete fix.
3. Do not merge on `mergeStateStatus=UNSTABLE` alone: that means "permitted", not "verified".
   A red lint handed to main is worse than a delayed fix.
4. When a shared static concurrency group plus `queue: max` is the fix, note the behaviour change:
   the daily job is *delayed* by an hourly backlog rather than *cancelled*.
