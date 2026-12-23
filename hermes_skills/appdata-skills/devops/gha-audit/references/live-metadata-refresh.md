# Live metadata refresh for a stored GHA inventory

Use when the inventory (one JSON row per workflow) must stop being a snapshot: states flip in the UI, runs land continuously, and a month-old `last_completed_run` makes every "is it green?" answer wrong.

## What to update, what to leave alone

| Field | Source | Update? |
|---|---|---|
| `workflow_state` | `actions/workflows` → `state` (`active` / `disabled_manually`) | yes — map to `active` / `disabled` |
| `last_completed_run {id, at, conclusion, branch}` | per-workflow `runs?branch=main&per_page=5`, first `status == completed` | yes |
| `verdict`, `verdict_note`, `evidence`, `claimed_by` | a human/agent review | **no** — a run listing is not a review |
| `cost` (`minutes`, `runs`, `failure_pct`, `avg_minutes_per_run`) | a usage export over a stated window | **no** — re-deriving it from run listings silently changes the window |
| `refreshed_at` (root) | now, UTC, ISO-8601 seconds | yes — it is what makes a deploy verifiable |

## Request budget

`ceil(workflows/100)` listing calls + 1 call per workflow. 434 workflows ≈ 440 calls: fine inside a 5,000/hour token, impossible with a few hundred left.

```
pass A (quota low):  cached listing pages + the newest runs page(s)  -> state for all, stamps for the few workflows that ran recently
pass B (after reset): per-workflow latest-run on main               -> stamps for everyone
```

Record both passes separately in the note; "434 workflows, 250 stamps updated, 0 errors" is honest, "full refresh" after pass A is not.

## Run lookup

```python
GET /repos/{owner}/{repo}/actions/workflows/{id}/runs?branch=main&per_page=5
# take the first run with status == "completed" AND head_branch == "main"
```

`branch=main` is not decoration: without it the newest run is often a `fix/...` or PR-head run, and a failed branch run presents as a failure of the live workflow. When an existing stamp's branch is not `main`, replace it even if the id happens to match.

## Script shape that survived contact

- `gh_json(path)`: urllib + `Authorization: Bearer <token>`; token from `GH_TOKEN` / `GITHUB_TOKEN`, else `gh auth token` run through an absolute `gh` path. Do **not** call the `gh` CLI via `subprocess` from a script that might run detached — the child dies with `WinError 5` before `gh` starts, and the traceback reads like a rate-limit abort.
- Rewrite each `meta.json` through `tmp` + `os.replace`, then reparse it; refuse to rewrite a file that does not parse.
- Before touching anything, exit if the root payload contains `<<<<<<<` / `>>>>>>>` (an autostash conflict swept in by `git add -A`).
- Stop the pass cleanly on the first HTTP error and keep what was written; the next run resumes because every write is idempotent.

## Reading the result

```python
fail = [r for r in rows if (r.get("last_completed_run") or {}).get("conclusion") == "failure"]
drift = [r for r in fail if "GREEN" in (r.get("verdict") or "")]   # the finding
```

- Report `len(fail)` with the newest timestamps: that is the live red set.
- Report `len(drift)` separately: a green verdict over a failed run means the review is stale, not that the workflow is fine. Surface it on the page next to the verdict rather than in a footnote.
- Cross-check the API's own denominator (`active` vs `disabled_manually`) against the inventory: file-based counts (`.disabled`, `.draft`, retired YAML, entries whose file was deleted) inflate the number you can actually act on.

## Verifying the publish

Poll the public data URL for the new `refreshed_at` with a cache-buster; a deploy run being green only proves an upload happened. The first fetch after a push can still return the previous payload — retry for a minute before calling it stale.
