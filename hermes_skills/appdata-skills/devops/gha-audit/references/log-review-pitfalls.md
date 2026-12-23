# Run-log review pitfalls (reading GitHub Actions logs for real defects)

Rules for turning a run log into a verdict — apply to any per-workflow review that greps logs for errors, caching, and "false success".

## Metrics overstate; the log decides
- `fail%`, `avg duration`, and `k/10` flapper counts are leads, not verdicts. A workflow with fail%>0 and long runtime is often a benign flapper with zero real error text. Confirm against the run log before calling a defect.
- "N real-error lines" is meaningless until echoes/comments are filtered (below). Re-grep with a clean signal set before flagging.

## Error-grep false positives (filter these)
A grep for `Error|Exception|FAILED|404|timed out` massively overcounts:
- **Echoed shell**: lines containing `echo "` or `|| echo` — the script printing the error text it *handles*.
- **Comments**: the message part (after the `\t` log prefix) starting with `#`. Gotcha: GitHub prefixes each line with an ISO timestamp, so the comment looks like `2026-...Z   # ...`. **Strip the leading `YYYY-...Z ` token first, then test for `#`** — a naive `startswith('#')` misses timestamp-prefixed comments and manufactures phantom defects (e.g. a literal `# ...ModuleNotFoundError on every run` comment).
- **`::warning::`** lines and `|| echo "::warning::..."`.
- **By-design data skips**: `[SKIP]`, `Skipped <sym>`, `[summary unavailable]`.
- **Bare `404` matches digit substrings** — `Updating files: 68% (34048/50070)` matches `404`. Match `HTTP 404` / `Error 404` / JSON `"code":"Not Found"` in context, never bare `404`.

## Clean signal set that indicates a real problem
`##[error]`, `Traceback (most recent call last)`, `ModuleNotFoundError`, `OperationalError`, `TypeError: `, `KeyError: `, `ValueError: `, `fatal: `, `Permission denied`, `command not found`, `HTTP 4xx/5xx` (word-boundary), `remote: error`.

## False success (run concludes success but actually failed)
Signature: conclusion=`success` yet the log has a real `##[error]`/`Traceback`/`Permission denied`/`Nothing to push`. Typical causes: `set +e` / `|| true` swallowing a failed `git add`/push; a guard step marked `continue-on-error`; a step that logs an exception but exits 0. Pull the emitting step with `gh run view <id> --log-failed` and name the swallowed command.

## Scheduled main failures vs peer-branch push noise
- Query `.../actions/runs?branch=main&status=failure&per_page=N` separately from the all-branch list. High fail% is often inflation from `push`-triggered runs on feature branches.
- A failing run with **0 jobs** (`/actions/runs/<id>/jobs` -> `total_count: 0`) is a **startup failure** (bad workflow syntax / concurrency / permissions on that branch), NOT the scheduled job failing. Exclude it from scheduled-health math.

## Caching checks need the YAML, not just the log
- `actions/cache` prints `Cache restored`/`cache-hit`. But `setup-python` with `cache: 'pip'` caches pip WITHOUT printing the word "cache" — a "0 cache lines" grep undercounts and will wrongly flag "no caching". Read the workflow YAML to confirm a cache step before recommending one.
- A literal `'Cache save failed ... pyarrow/fastparquet'` in a log may be a shell COMMENT describing the problem, not a runtime failure — confirm it is uncommented and in an error context.

## Duration math
- Minutes = `updated_at - run_started_at`. Queue/skipped runs can yield absurd values (hundreds of thousands of minutes) when start is null; drop values `> ~600 min` before averaging, or one bad row destroys the mean and manufactures a false "LONG" flag.
