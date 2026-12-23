# Deploy staleness, PR check state, and acceptance-test hermeticity

Three measurement traps that make a GHA audit report the wrong cause. Each entry states the
rule, the measurement, and the correction.

## 1. "The deploy is an hour behind" is usually the sync, not the build

Read the Pages config first: `gh api repos/{o}/{r}/pages` → `build_type` and `source`.

- `build_type: legacy` with `source.branch: gh-pages` means Pages builds **each gh-pages push**.
  Measure it: `build.created_at` minus the built commit's `commit.committer.date`. A sub-minute
delta (observed 0.0–0.1 min, durations 18–25 s) proves the build is not the bottleneck.
- The staleness is then the **main → gh-pages sync cadence**. Builds seen at ~hourly intervals
  (mean 59.0 min, max 67.3 across six samples) mean the published site can trail main by most of
  an hour regardless of how fast Pages itself is.
- Report the lag three ways, never one: (a) deploy interval mean/max from the gh-pages commit
  timestamps, (b) staleness now = `now − last_deploy`, (c) content distance = `compare/<deployed_sha>...main`
  → `ahead_by` (measured 104 commits / 75 min behind at the time of the check).
- **Find the publisher before proposing a YAML gate.** gh-pages commits titled `deploy: <main sha>`
  can come from an external scheduler (host cron, peer tooling) rather than a workflow. Paginate the
  whole workflow list (`?per_page=100&page=N` — 400+ is common, the first page is not the registry),
  grep each `deploy-*` file for `gh-pages` and `cron:`. If nothing in Actions performs the sync, the
  fix belongs to the scheduler and a workflow PR cannot gate it.
- Recommendation that fits this shape: push/`workflow_run`-triggered deploy on CI success, keep the
  hourly job as the missed-run fallback, and add a post-deploy smoke check (3 known pages return 200
  and a version stamp matching the deployed sha).

## 2. PR check state

- **Duplicate job names across workflows are common and `gh pr checks` collapses them visually.** Two
  rows can both read `guard` while one is `Protected Path Guard` (failing) and the other
  `panel-filename-guard` (passing). Identify a check by its workflow/run URL (or `checkSuites.app.name`
  via GraphQL), never by the job label alone — "guard is green" from the passing row is a wrong answer.
- **`mergeable` / `mergeStateStatus` returning `UNKNOWN` is a lazy recompute, not a finding.** Re-read
  once a few seconds later before publishing it; the same PR has been observed returning
  `UNKNOWN` then `MERGEABLE/UNSTABLE` for an unchanged head.
- **A red check on a PR is often stale, not new.** Compare the failing check's run `head_sha` with the
  PR's current head: if they differ, the branch predates the fix (or the run) and the PR is carrying an
  old result. State it as "PR head X, red check from sha Y".
- **Streak arithmetic needs per-workflow history, not the newest global window.** A 60-run global fetch
  can contain zero failures while a low-frequency workflow's own last runs are all red, and a
  `cancelled`/`skipped` run stops a streak (so "3 failures in the last 4 runs" can still be `streak=2`).
  Query `/actions/workflows/{id}/runs?per_page=N` per workflow, report `streak`, `first_failing_sha`
  and its timestamp, and say the window size so the number is auditable.

## 3. Acceptance tests that load a committed artifact are not hermetic

Signature: a test calls `apply(..., artifact=None)` or `load_valid(path=None)` intending "no artifact",
but `None` means **load the default path**, and the repo ships that file. The case then asserts against
real data, so its pass/fail flips when the artifact is added, regenerated or invalidated — and it looks
like a gate defect while the gate logic is correct.

Diagnose with a two-way run, always both directions:

```
# clean tree containing the repo's real artifact + matrix
python tests/test_<gate>.py        # artifact present  -> record pass/fail counts
# same tree, artifact renamed away
mv docs/.../artifact.json docs/.../artifact.json.bak && python tests/test_<gate>.py
```

A hermetic case passes in BOTH directions. If it only passes one way, the case is the defect.

Fix shapes, in order of preference: stub the loader for that case (`orig = mod.load_valid; mod.load_valid =
lambda *a, **k: (None, ["unavailable"]); try: … finally: mod.load_valid = orig`), or point the documented env
override (`PBO_CSCV_PATH`-style) at a path inside the case's `TemporaryDirectory`. Never relax the production
gate to make an acceptance case pass, and quote the before/after counts (`6 passed / 1 failed` → `7 passed /
0 failed`) rather than "fixed".

When the fix already landed, re-verify it on current main instead of trusting the commit message: fetch the
test file, check the guard is present (`grep PBO_CSCV_PATH`-style token), re-run the suite, and record that the
implemented fix can differ from the one you proposed — say so explicitly so the record is not misleading.
