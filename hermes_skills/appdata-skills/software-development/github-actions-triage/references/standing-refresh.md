# Standing refresh: "is this repo green right now?"

A recurring request shape: *"refresh GitHub Actions + open PRs, say whether X is green, read-only, no re-runs."* Run it in this order and quote the numbers; the speed comes from the sequence, not from more data.

## 1. The run window

```bash
gh api "repos/$REPO/actions/runs?per_page=60" --jq '.workflow_runs' > runs.json
```

Group by `.name` (workflow display name, not path), sort each group newest-first, and compute the streak:

- **streak = consecutive failures from the newest run backwards**; a success, cancelled, skipped, timed-out, neutral or stale run STOPS the count; in-flight runs are skipped, not counted.
- Report `first_failing_sha` = the sha of the OLDEST run in the current streak (that is the commit that introduced the red), plus the newest failing sha, the branch, and the **failing step name** from the job's `steps[]` where `conclusion == "failure"`.
- A cancelled run inside a red streak means the streak looks shorter than the damage. State both: "streak 2 (a cancelled run at HH:MM breaks the count, but 3 of the last 4 completed runs failed)".
- `per_page=60` on a busy repo spans minutes, not days. If a low-frequency workflow appears once, its streak is censored at 1 — say so instead of implying it is healthy.

## 2. Getting per-workflow runs without shell-quoting damage

`gh run list --workflow "CI Tests"` breaks on git-bash/Windows quoting (`The filename, directory name, or volume label syntax is incorrect`). Resolve the workflow to an id once and use the API:

```bash
gh api "repos/$REPO/actions/workflows?per_page=100" --jq '.workflows[] | "\(.id)\t\(.name)\t\(.path)"'
gh api "repos/$REPO/actions/workflows/<id>/runs?per_page=4" --jq '.workflow_runs[] | "\(.created_at) \(.conclusion) \(.head_sha[0:7]) \(.head_branch)"'
```

`/actions/workflows?per_page=100` is paginated — on a repo with hundreds of workflows a named workflow can be missing from the first page. If a name is not there, query the known id directly rather than concluding the workflow was deleted.

**Parse in Python, not with `--jq` inside a shell string.** A jq expression containing a pipe or parentheses (`.files|length`, `select(.x)`), passed through `shell=True`, gets split by the shell: you get `'length)' is not recognized as an internal or external command` instead of a result. Either keep every `--jq` expression a single quoted literal, or call `gh api <path>` with no `--jq` and `json.loads` the stdout — the second form survives quoting, nested structures and pagination you forgot about.

## 3. Open PRs

```bash
gh pr list -R $REPO --state open --limit 30 --json \
  number,title,headRefName,headRefOid,createdAt,mergeable,mergeStateStatus,changedFiles,additions,deletions,statusCheckRollup
```

- `mergeable: UNKNOWN` is GitHub's **lazy recompute**, not a verdict. Re-read the single PR (`gh pr view N --json mergeable,mergeStateStatus`) a few seconds later before writing anything down, and if it is still UNKNOWN say so explicitly.
- Count the rollup by `conclusion` and name the failing check. Distinguish *stale branch* red from *new* red: compare the PR head sha with the sha of the failing run; if the run predates the last push, the branch simply has not run the fixed code yet.
- **Two different workflows can ship the same job name** (e.g. a `guard` job in both a protected-path workflow and a panel-filename workflow on the same commit). A PR then shows one green and one red `guard`. Always carry the workflow name beside the check name, and flag the collision — it makes the PR status unreadable for a human.

## 4. Pages: green is not current

`/repos/$REPO/pages/builds/latest` gives `status`, `commit`, `created_at`, `duration`. Compare `commit` against `main` head:

- `status: built` + a commit that is not head means **deployed but stale**, not broken. Say which build sha, when, and how far behind (compare a few builds to learn the cadence — legacy Pages builds run hourly and can trail main by up to an hour).
- `build_type: legacy` means the build is scheduler-driven, so a bad commit can publish before CI catches it. Report that as a risk, not as a failure.
- **Do not prove staleness with `/compare/<build_sha>...<head>`** — it 404s whenever the build commit is not an ancestor of head (rewritten history, a build from another branch), and a 404 is not evidence either way. Compare the two shas directly and read consecutive `pages/builds` timestamps to argue the lag; if you need an ancestry check, compare `main...<sha>` and read `ahead_by`/`behind_by`.

## 5. When the red is a failing acceptance test, not the product

A CI job that dies on one assertion before the rest of the steps run (watch for `skipped` steps after the failure) is blocking the whole suite over one case. Read the assertion, then reproduce it **outside** CI:

1. Fetch the test, the module under test, and every fixture artifact it loads into a scratch tree that mirrors the repo layout (`tools/`, `docs/...`, `tests/`).
2. Run the real test file there. A failure that reproduces locally is diagnosable; a failure that does not is an environment/payload issue.
3. Suspect **non-hermetic fixtures** first: a case that passes `None`/`""` to mean "absent" often falls back to a loader that reads the repo's own committed artifact. That case passes while the artifact is missing and fails the moment a valid artifact is committed, because the loader returns `[]` errors and the assertion's `and errs` clause goes false.
4. Fix by isolating the fixture, not by changing production semantics — point the loader's path override (`*_PATH` env var, if the loader honours one) at a path inside the test's temp dir, and pop it in a `finally`. Verify by running the file before (expected red) and after (expected green), and quote both counts.

Keep the gate intact: if the artifact is what the gate consumes, a test that "needs" it to be absent must be made hermetic, never the gate relaxed.

## Reporting shape

Three lines: window (runs / workflows / conclusion counts) → streak (workflow, streak, first failing sha, step) → PRs and Pages (number, mergeable state, failing check; build sha vs head). Then the artifact path, its sha and parsed size. Numbers first, adjectives never.
