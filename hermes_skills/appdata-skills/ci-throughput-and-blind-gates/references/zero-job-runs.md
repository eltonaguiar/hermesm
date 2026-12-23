# Runs that executed nothing

A workflow file that cannot be parsed still produces a **run**: GitHub creates it, parses nothing, executes nothing, and
records `failure` with `total_count: 0` jobs. There is no job log, because there are no jobs, so log tails, `--log-failed`
and any stored-log corpus read **nothing** and report **nothing**. "Saw it and it was fine" and "could not see it" render
identically.

## The three causes, all of which arrive through a merge step

| cause | what the file looks like |
|---|---|
| nested conflict markers | two `<<<<<<< HEAD` in a row, then two `=======` and two `>>>>>>>` closers — `yaml.safe_load` fails at the inner marker's line |
| duplicated top-level key | the same key twice in one mapping (a `PYTHONPATH: ''` added beside an existing `PYTHONPATH:`); valid-looking, refused at parse |
| dropped at the queue | zero jobs *and* `pending`, which is a concurrency queue rather than a parse failure — different diagnosis, see the parent skill |

Both parse causes are introduced by a merge, not by an author: the workflow was valid when it was written. So the check
belongs right after a merge, and it is a **YAML parse of the raw file**, not a log grep.

## A run's own history tells you which window broke

Compare the same workflow's runs by `event`. One gate succeeded on its daily `schedule` and failed only on `push`, twice,
two hours apart — the pushed head carried the markers, the scheduled head did not. That asymmetry dates the breakage to a
specific window and rules out "the workflow is broken" as a description of the workflow.

- Pull `head_sha` for the failing runs and `git show <sha>:<path>` the file at that commit; a clean file on `main` today
  does not mean the file was parseable when the run was created.
- Compare blob sizes as a first signal (`6,567` broken vs `6,201` repaired), then parse to confirm.
- A zero-job run is not evidence the workflow is unwanted; re-run it after repair before writing any disposition.

## Detect it by asking the API, bounded, with a real self-test

The corpus's stored-snapshot check only sees runs it already collected, which is why these were live before any snapshot
caught them. A direct scan is ~48 calls/hour and shape-safe:

1. List the last ~300 runs repo-wide (`/actions/runs?per_page=100&page=N`).
2. Take the ones with `conclusion == "failure"` (success and cancelled runs cannot be parse failures).
3. For each, read `/actions/runs/{id}/jobs` and flag `total_count == 0`.
4. Cap the job lookups (`--max-job-lookups 45`) so the scan cannot run away on a bad day.

Exit codes are the contract: **0 clean, 1 findings, 2 could not evaluate**. Without the 2, an unreachable API renders as a
clean scan, which is the false gate this exists to remove. Emit `::error title=zero-job run::` per finding naming the file,
the run id, the sha, and the parse check to run.

Structure the detector so the decision is a pure function: `evaluate(runs, jobs_fn, max_lookups)` takes the job count as
an injected callable. That makes `--self-test` possible with no network, and the self-test must assert three things — a
zero-job failure **is** flagged, an ordinary failure is **not**, and the cap **stops** lookups. A cap that silently passes
everything is the same defect wearing the guard's name.

## Do not dispatch a brand-new workflow from its own branch

`gh workflow run <file> --ref <branch>` returns `HTTP 404: workflow <file> not found on the default branch` when the file
does not yet exist on the default branch — the dispatch endpoint resolves the workflow by its default-branch identity.
Merge first, then dispatch and verify on the default branch; "validate before merge" is impossible for a workflow that
has no default-branch presence yet, and the self-test step inside the workflow is the pre-merge proof instead.
