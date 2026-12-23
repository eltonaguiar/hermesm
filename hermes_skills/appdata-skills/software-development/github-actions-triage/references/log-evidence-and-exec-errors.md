# Log evidence, exec-error traps, and census inputs

Why a "green" run can still be a defect, why a red run can lie about its own step, and which inputs
make a whole-fleet census defensible. Commands verified against a 434-workflow estate.

## The evidence bar for calling a run broken

A run is a defect only when its log carries a **content-bearing** line: an exception name with detail,
a path that is missing, an HTTP status, or an assertion printing the offending values.

- `Traceback (most recent call last):` alone is NOT evidence — it is a header. A fleet sample of 13
  such citations were 13 bare headers with no exception line beneath. Grep the line BELOW the header,
  or `##[error]`, `E   `, `FAILED `, `Error:`.
- `##[error]Process completed with exit code 1.` names no cause — dig to the line above it.
- `##[error]` inside a **digest/monitor** workflow is usually quoted content about OTHER runs, not a
  failure of the digest. Check the workflow's purpose before counting it.
- The highest-value find is the inverse: a green conclusion containing a content-bearing error line
  (`##[error]All premiumIndex endpoints failed`, `FileNotFoundError: <path>`, `403 Client Error`,
  `The truth value of a DataFrame is ambiguous`). Read green logs; do not trust the badge.

Read per-step conclusions before pulls of megabytes:

```
gh api repos/<R>/actions/runs/<id>/jobs --jq '.jobs[].steps[]|select(.conclusion=="failure")|.name'
gh api repos/<R>/actions/runs/<id>/check-runs --jq '.check_runs[]|.name+" -> "+(.conclusion//"pending")'
```

Failed step NAMES usually locate the defect class without reading the log at all.

## Exec-error traps that make a working step look broken

Three of these stacked on a single step; each hid the next, and any one alone sends you after the
wrong cause.

1. **`python script.py args | head -N` makes Python exit 120.** When the reader closes the pipe,
   Python's stdout flush fails at interpreter shutdown and it exits 120 — a SUCCESSFUL script
   reporting a nonzero rc. Never pipe a script whose rc you inspect.

   ```
   set +e
   python tools/script.py --json --top 50 > /tmp/out.json 2>&1
   rc=$?
   head -50 /tmp/out.json
   ```

   `rc=${PIPESTATUS[0]}` does not save you: the 120 originates in the script, not the pipeline.
2. **A script with a required argument exits 2 on argparse before touching any input.** `error:
   provide at least one source_system or --top N` means the step could never have run — no file,
   token, or network path was involved. Fix the invocation, not the data it "required".
3. **A step's own warning text can misattribute the cause.** One step hard-coded "requires
   <generated file>, absent from a clean checkout" while the true blockers were the missing argument
   and then the closed pipe. Treat a step's explanatory echo as a claim to test. After fixing one
   layer, reword the warning to point at the tool's own output instead of asserting a second cause
   you have not proven.

Fix one layer per PR and re-run: a three-layer defect resolved in one commit cannot be verified,
because you cannot tell which layer was load-bearing.

## `conclusion: failure` with zero jobs means the YAML is unparseable

GitHub cannot create a job from a workflow file it cannot parse, so the run has no jobs and no log.
Reading it is a dead end. Check the ref's file instead:

- A branch carrying `<<<<<<<` / `=======` markers in `.github/workflows/*.yml` makes every push to it
  fire the whole affected set, all with zero jobs, while `main` is clean. Name the branch; do not
  report the estate as broken.
- Confirm which side is clean with a code search for `<<<<<<<` under the workflow dir, then read each
  hit — a merge-marker DETECTOR workflow legitimately contains the marker string.

## Verify an edit by file content, never by commit history

A merged PR whose commit is an ancestor of `main` can still have its edit absent from the files: a
later merge resolution restores the old block while the merge commit stays in the graph. Before
claiming a fix landed — or accepting a peer's "already fixed" — fetch the file and grep your token:

```
curl -fsS https://raw.githubusercontent.com/<R>/main/.github/workflows/<wf>.yml | grep -n -- '--top 50'
```

Then prove the fix by RUN ID plus the specific log line (`rc=0`, expected output present, the warning
absent), not by `conclusion: success` — a masked step also succeeds.

## Census inputs that hold up

- **Scheduled = a parsed `on.schedule`, not a regex for `cron`.** Parse every workflow YAML and read
  the `on:` keys; regexes also match cron lines in comments and docs (10 false members in one 434-file
  estate).
- **Active/disabled comes from the API, not the directory:**
  `gh api repos/<R>/actions/workflows?per_page=100` returns `total_count` plus per-file `state`
  (`active` / `disabled_manually`). A file count is not an active count.
- **Join last runs reliably:** list recent `branch=main` runs, then for any workflow missing from that
  window call `repos/<R>/actions/workflows/<id>/runs?branch=main&per_page=1`. Workflows that never
  ran on main are a legitimate class (PR-only gates, `workflow_call` templates) — label them, do not
  count them as failures.
- **Sub-1-KB logs are suspicious, not empty:** check `runs/<id>/jobs` first. In-progress runs and runs
  with no jobs produce tiny logs; only then call the run broken.
- **Your own API quota looks like a repo defect.** A batch of 0-byte logs pulled in one sweep is
  usually rate limiting — re-pull with `gh run view --log` on fresh budget before publishing a
  "no log content" count.
- **Batch extraction to a file, aggregate in code.** One JSON per census (slug, class, evidence line,
  root cause, action); counts are recomputed from it, never hand-maintained in a page or report.

## Metadata uploads are a second, cheaper evidence source

A companion repo mirroring the estate per workflow yields cost and staleness without spending log
budget:

- `WORKFLOWS/<slug>/meta.json` — `category`, `event_type`, `crons`, `last_completed_run`,
  `evidence.log.run_id`, `reviewed_at`, and a `cost` block (`runs`, `avg_minutes_per_run`,
  `failure_pct`, `wasted_minutes`, `window`). Saved logs/job payloads sit beside it
  (`runs/<slug>/logs/`, `runs/<slug>/jobs_<id>.json`), with an index at `data/log-manifest.json`
  (`total_log_files`, `bySlug`).
- Use it to RANK work (top wasted minutes; `failure_pct >= 25%` with enough runs = systemic) and to
  audit the mirror: compare `last_completed_run` / `evidence.log.run_id` with the live latest run and
  state the delta. A mirror on a slow refresh cadence is not a defect — say which it is, with evidence.

## Peer notes about the same runs

A peer note naming a run and a fix is evidence to verify:

- The peer fixed a workflow and posted `SUCCESS` for a dispatch while a LATER scheduled/push run of
  the same workflow is red again — re-check the workflow's latest run before repeating "fixed".
- The peer's fix can be merged but absent from the file (above). Read the file.
Timing is the usual explanation; state which run id you checked and when you checked it.
