# Run-diagnosis signatures: reading a red or green run correctly

Topical depth for the false-success hunt. Each signature below maps an observation to a cause, so the
first guess is the right one.

## Run name is the file path, and jobs = 0

`name` in the run list equals `.github/workflows/foo.yml` instead of the workflow's `name:` field, and
`jobs` totals 0, and the conclusion is `failure`. That is GitHub failing to **parse** the workflow at
that commit — not a job that ran and broke.

- Confirm by extracting the file at the run's `head_sha` and parsing it (`yaml.safe_load`), then
  checking for conflict markers (`<<<<<<<`, `=======`, `>>>>>>>`) at line starts.
- One push can produce dozens of these at once, all sharing the same sha and branch; they are one
  defect, not dozens. Group by `head_sha` before reporting counts.
- The same file usually parses fine on `main`. Say so explicitly — it is the evidence that the
  workflow is healthy and the branch was broken.
- Direct pushes to a feature branch bypass conflict-marker gates that run on `pull_request` only, so
  this class appears on branches, never on PRs. A branch can keep the broken sha for days; note that
  pushing to it again re-breaks the same workflows.

## A guard's "N of M clean" is not evidence about a past event

Run counts are not a time window. In a repo with roughly one run per minute, the most recent 100 runs
span minutes, so a guard that scans the last 300 runs covers well under an hour. Before citing such a
number about an event from yesterday, compute the actual span: fetch the oldest and newest
`created_at` in the sample and report that span. If it does not reach the event, the guard is blind
there and the closure has to rest on other evidence (file parses, scheduled runs succeeded since).

## Green job, traceback in the log

A per-component `try/except` that prints and continues leaves the job green while a component is
broken. The traceback is the finding; the swallow is the second finding.

- Fix the crash first — it is usually a small, provable change with a RED-first test.
- Then record, in the verdict, that the swallow remains: a future failure of the same component will be
  invisible again. Do not silently upgrade the workflow to green on the strength of one fixed crash.
- The summary line (`N/M modules OK`) is the cheapest evidence that the swallow fired; quote it.

## The `None`-default class in Python analysis code

`.get(key, default)` supplies the default only when the key is **absent**. A row that carries
`"exit_date": None` returns `None`, and the next operation raises:

| follow-on operation | error |
|---|---|
| `[:10]` slice / `[0]` index | `TypeError: 'NoneType' object is not subscriptable` |
| `.lower()`, `.strip()`, `.split()` | `AttributeError: 'NoneType' object has no attribute ...` |
| `sorted(..., key=lambda p: p.get(k, ""))` | `TypeError: '<' not supported between 'NoneType' and 'str'` |

Fixing one instance does **not** clear the class: after any hit, sweep the whole file for both
`.get(...)[` and `.get(...).method()` and fix every one. Coerce at the boundary: `str(x or "")` for
text, `float(x or 0)` for numbers. A regression test with an explicit `None` in each affected field is
the proof — run it against the unpatched file first and confirm it fails with the production error.

Do not attempt to decide nullability by static scan across a whole codebase: `.get(k, {})` and
`.get(k, [])` dominate the hits and are safe, so a repo-wide regex returns hundreds of false positives
and no actionable list. Fix the field that actually failed, then sweep the single file.
