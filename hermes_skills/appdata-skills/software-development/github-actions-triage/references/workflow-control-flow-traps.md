# Workflow control-flow traps

Defects that make a workflow *report* something other than what it did. All of them are invisible in the YAML and
visible in `/repos/{owner}/{repo}/actions/runs/{id}/jobs`, which lists every step with its own conclusion. Read that
step list before believing a run conclusion - it is the only place masked and skipped steps appear.

## A step's `if:` does not run after a failed predecessor unless it names a status function

```yaml
- name: pause before the third attempt
  if: steps.try2.outcome == 'failure'      # true, and still skipped
```

Once `try2` fails without `continue-on-error`, the job state is failure, and a step whose `if:` names no status
function is not run. The condition was true and the step still did not execute - which reads as "the retry did not
help" when in fact the retry never ran.

```yaml
- name: pause before the third attempt
  if: failure() && steps.try2.outcome == 'failure'
```

Diagnose from the step list: a `skipped` retry/fallback step whose condition variable provably holds the compared
value is this defect, not a data problem. Every `if:` on a fallback path needs `failure()` or `always()`.

## `continue-on-error: true` reports `conclusion: success` with `outcome: failure`

A step with `continue-on-error: true` gives the job a green `conclusion` while its own `outcome` is `failure`.
Anything gating on `conclusion` is blind, and anything gating on `steps.<id>.conclusion` is doubly blind because it
reads the coerced value. Read `steps.<id>.outcome` in a later step with `if: always()` and act on that; this is the
legitimate way to mask-and-check, as distinct from masking and moving on.

## `cancel-in-progress: false` protects the RUNNING run only

```yaml
concurrency:
  group: ${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: false   # default queue is `single`
```

With the default `queue: single`, exactly one run may be *pending*, and a newer arrival replaces it. The replaced
run shows up as `cancelled` - not as "never dispatched" - so a manual `workflow_dispatch` that was queued can
silently disappear while the workflow you were waiting for is still executing. Two consequences:

- Do not queue a dispatch and walk away. If one is pending and a scheduled run fires, yours is gone.
- For deploy/publish workflows where a lost pending run means a stale artefact, set `queue: max` so every arrival
  is kept; `cancel-in-progress: false` alone does not do that.

## Annotation versus exit code

When the finding is a truth no commit can fix - a data-quality backlog, a strategy whose measured win rate is far
below chance, an inconsistency that must be reported but not blocked - emit an annotation and keep the run green:

```python
print(f"::warning title=<short finding>::<the numbers that prove it>")
```

Reserve `exit 1` for runtime failure. Failing a cron because the thing it measures is bad makes the workflow
permanently red for a reason no code change repairs, which trains everyone to ignore red. The annotation is visible
on the run page either way. Where a caller genuinely wants enforcement, add an opt-in threshold flag
(`--max-orphans N`) rather than making the default fatal.

## Verifying a change that ships outside the repo

A workflow, PHP file, or asset change is not verified by the commit landing. Find the workflow whose `paths:` filter
covers the changed file, let it deploy, then read the live artefact:

```bash
# which workflow owns this path?
git grep -n '<path-fragment>' origin/main -- .github/workflows/
# after the deploy run completes, save the live response and inspect it separately
git --version >/dev/null
# (fetch the endpoint with the http client available in your environment, write it to a file,
#  then parse that file - do not pipe a network response into an interpreter)
```

Compare the live response's key set against what the change added; a `significance` block that gained
`p_value_one_sided`, `test` and `direction` is proof the deployed file is the patched one. If the changed file has
no deploy path, say so - "merged" is then the whole claim you have.

## Order of operations when a green workflow is wrong

1. `/runs/{id}/jobs` - step-level conclusions, including `skipped` and steps with an `outcome` differing from their
   `conclusion`.
2. The step's own log (`gh run view {id} --log`), filtered to the step, not the runner boilerplate.
3. Only then the workflow YAML - and when editing it, parse the YAML, mutate the step's `run` string, and write it
   back through a strict duplicate-key loader; splicing by assumed indentation is how a file becomes unparseable to
   GitHub while parsing fine locally.
