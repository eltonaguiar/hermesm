# Judging a run from its log — the failure modes that produce wrong verdicts

The verdicts below were all produced by careful-looking reviews and were all wrong. Each one has a mechanical check
that catches it. Run the checks before writing a verdict, especially when a subagent produced it.

## 1. Evidence must be a RUNTIME line, not source echoed into the log

Inline `run:` blocks are printed into the log before they execute. A quote like
`print("findtorontoevents.ca FTP credentials not set, skipping")` or `ftp.storbinary(...)` is the script's own text, not an
outcome.

Extraction recipe that yields only runtime output:

```
gh run view <run-id> --repo <owner>/<repo> --log
# split each line on the leading "<job>\t" prefix, then keep lines matching ^\d{4}-\d\d-\d\dT
# and drop any that match  print( | def | f" | f' | ^\s+#   (those are source, not output)
```

The same trap applies to `::error` / `##[error]` strings: a `::error` inside an `echo`/`print` is the *source* of a guard
being displayed, not a triggered failure.

## 2. A retry message is not a verdict

`Push failed on attempt 1, backing off 4s...` followed by `Pushed successfully on attempt 2` seven seconds later is a
**success**. Read the terminal line of the sequence, never the first alarming one.

## 3. `skipped N unchanged` in a manifest-driven deploy is the optimisation working

A deploy that hashes files and skips identical ones logs `skipped 26 unchanged file(s)` and emits **zero** `Uploaded` lines
when nothing changed. That is idempotence, not a silent failure. Confirm by checking the workflow has a manifest/SHA step
before grading it as a no-op.

## 4. Run ids must come from that workflow's OWN runs endpoint

```
gh api repos/<owner>/<repo>/actions/workflows?per_page=100&page=N   # all pages; match path case-insensitively
gh api repos/<owner>/<repo>/actions/workflows/<id>/runs?branch=main&per_page=3
```

Two workflows in one batch reported with the **same** run id means one of them was never read — the deciding line belonged
to a different workflow. The runs API is also case-sensitive on the workflow path, so a slug lowercased from a mixed-case
filename silently resolves to 404 and looks like "no runs ever".

## 5. A commit line proves the job wrote something, not that its consumer worked

`[main abc1234] chore: ...` only proves a commit happened. Grade the next hop separately: the DB upsert, the deploy
verification step, the artifact read. This is how a workflow that committed every run while its breaker never evaluated
anything passed review twice.

## 6. `continue-on-error: true` hides the failure inside a green job

Before grading green, grep the workflow for `continue-on-error` and, if present on the step that matters, grade **the
step**, not the job. Same for `git add ... || true`: it converts "artifact missing" into silence.

## 7. A path-named run with zero jobs and no log is an INVALID WORKFLOW FILE

When a run's name is the workflow path itself, it has no jobs, and `--log` 404s, the YAML failed schema validation — the
job never existed. Do not record it as "no runs" or "insufficient evidence".
A frequent cause in reusable workflows: leaving `workflow_call.secrets:` with a **null** value after commenting out every
secret under it. Delete the key entirely instead; an empty `secrets:` mapping invalidates the whole workflow and then every
push produces one zero-job failure.

## 8. Delegate enumeration, never adjudication

File classification, inventory counts and "which workflows install X" delegate fine. Measurement and verdicts do not:
the same adjudication failures above reappear, plus fabricated counts. Re-derive every number and every verdict from the
log yourself before it reaches a sheet or a corpus record, and treat a child's `readback_identical` / "verified" as an
untested claim.

## 9. Verify remote artifact paths with the exact case you committed

A corpus that stores `WORKFLOWS/<slug>/...` returns 404 when probed as `workflows/<slug>/...`. That 404 is indistinguishable
from "the file never landed". Confirm the path with `git show --name-only HEAD` (or the API listing) before concluding a
push failed, and re-check with the exact case before rewriting anything.

## 11. The LAST exception is usually the cleanup path; the cause is the FIRST one

A failing run's final traceback can belong to error handling rather than to the defect. Observed shape: the log ended with

```
pymysql.err.InterfaceError: (0, '')
```

which is not the cause — it is `rollback()` on a connection that had already died. Two frames earlier, in the same log:

```
pymysql.err.OperationalError: (2013, 'Lost connection to MySQL server during query')
```

Reading only the tail sends you to the `except` block; the actual defect was an idle socket, minutes upstream. So:

- grep the **whole** log for the first `Traceback` / `ERROR` / non-zero exit, not just `--log-failed`'s last lines, and say
  which line you are treating as the cause.
- If the last error comes from cleanup (`rollback`, `close`, `finally`, an `atexit` handler), treat it as a *second* symptom
  and keep walking back.
- The code-side rule that follows: a cleanup path must never raise. Wrap `rollback()`/`close()` so the original exception is
  what surfaces — a masked root cause costs an extra run to re-diagnose.

**A long-running job that writes after a slow fetch must reconnect before writing.** Fetches measured in minutes (rate-limited
price APIs, retry loops) outlive the server's `wait_timeout`, so the first write lands on a dead socket. `ping(reconnect=True)`
before `execute()`/`commit()` — with the connection config retained so it can be rebuilt — is the fix, and a rollback that
tolerates a dead socket keeps the next crash legible.

**Verify it by the numbers the job prints, not by the green badge.** The confirmation for that class of fix is the summary the
step emits on the way out (`entries opened: 19, exits closed: 25, NAV snapshots: 123`): a run that reconnects and then writes
nothing produces the same green as one that works. Run it once by dispatch and quote those counters in the issue.

## Judge the fix's scope, not just its exit code

When the reported symptom is gone, check the run that is *supposed* to prove it: a fix proven by a manual dispatch does not
prove the cron path, and the next scheduled fire is the real confirmation. Say which one you have. "Engine alive at
`last_updated` advancing" is live-endpoint evidence; "the last scheduled run was green" is different evidence, and neither
substitutes for the other.

## Counting code constructs: strip strings and comments first

Occurrence counts taken with a plain grep over-report by an order of magnitude (a scan that reported 25 short ternaries in
11 files had 4 real ones — the rest were `(?:...)` regex groups and `https?:` inside literals). If a count drives a
verdict or a PR, produce it with a comment/string-aware scanner and state the command that produced it.

## A gate that evaluated 0 rows is its own verdict class (`VACUOUS_NOOP`)

`Strategies evaluated: 0` / `Rows: 0` over an empty input followed by `OK: nothing to do` is not a pass — the gate never
looked at anything. The usual cause is a gitignored input file the workflow never fetches (here
`audit_dashboard/data/dashboard_data.json`; the same shape made the `deploy-riseoftheclaw` quality gate inert). Prove it by
pulling the real input and running the script's own predicate over it; if that yields findings, the green badge was hiding
work. Both halves belong in the verdict: the runtime line saying 0, and the count the same code produces on real data.

## A workflow log's `[main <sha>]` is the pre-rebase commit and will not resolve remotely

Workflows that `git pull --rebase` before pushing print a local short SHA, then push a *different* commit. `GET
/commits/<short>` answers 422 and `compare/<short>...main` answers 404, which reads as "the push never happened". Confirm the
product by message instead: `GET /commits?sha=main&per_page=100&page=N&since=<date>` and match the commit subject
(`[skip ci]` subjects are distinctive). Anchor verdicts on the pushed commit, and never quote the logged SHA as evidence that
code landed.

## An absent JSON key read through `or 0` becomes a fabricated reading, and the verdict it drives is wrong, not conservative

A monitor step printed `Very low signal volume: 0 signals (7d)` in the same second its sibling step printed
`Total Signals: 156`; the key (`signals_7d`) is simply not in the endpoint's payload. The same shape applies to any
threshold that cannot be met by design: a 15-minute freshness gate in front of an hourly scan (measured age 15.25 min)
fires every hour, and because the workflow downgrades the monitor's exit code to `::warning` the false verdict never
shows in the badge. When two components of one job disagree about the same fact, that disagreement IS the finding —
list the payload's actual keys before trusting either side. An adopted fix reports absent as `unknown` (non-failing)
and refuses an API-declared status that is rosier than the measured age.

## Run the corpus tools from the checkout that holds the corpus, or you will file your own stale clone as a defect

`~/GHACTIONS/tools/*.py` and the corpus under `eltonaguiar/<repo>/` must come from the same commit. A 66-commit-old
outer clone's `validate_corpus.py` predated the quoting exemption, so it flagged seven defect-report `verdict_note`s that
quote `<<<<<<<` as evidence (current main exempts a marker inside a parsed string, and CI's own self-test asserts it) and
the rebuild crashed on a `priority_quadrant` that a peer had since added. Result: a pushed commit claiming "the corpus gate
is red on main", seven peers' prose rewritten for nothing, and a revert. Before reporting a gate failure, confirm the
*committed* tool agrees: run `tools/<gate>.py` from a `git worktree add` of `origin/main`, and check the last CI run of
that gate on the same SHA — if CI was green there, your local tool is the difference.

## `rowcount == 0` from `INSERT IGNORE` is dedupe, not data loss — query the table before calling it a defect

A green run printed 83 × `MySQL record_raw_pick wrote no rows for <uuid>; removing the SQLite row so the pick is not
counted as recorded`, ended `0 recorded, 5 skipped`, and looked like total persistence loss. It was dedupe. Three checks
settled it, and all three are cheap:

1. **The uniqueness constraint decides the meaning of 0.** `SHOW INDEX FROM <table>` showed `dedup_hash` with
   `Non_unique = 0`, and the writer is `INSERT IGNORE` returning `cursor.rowcount`. A duplicate returns 0 exactly like a
   server-side rejection, so rowcount alone cannot distinguish them — never grade that line without the index listing.
2. **Probe the ids, not the message.** `SELECT COUNT(*) FROM at_raw_picks WHERE id IN (<all attempted ids>)` → 0 *is*
   consistent with dedupe, because a new UUID colliding on a different unique key never lands. The confirming half is that
   the table is writable in the same window (rows recorded today, `MAX(recorded_at)` fresh) and that a pick with a novel
   dedup_hash in the same run did land.
3. **Check chronicity before severity.** 5/5 consecutive runs, 73–96 lines each, `0 recorded` every time = a steady-state
   dedupe rate, not an incident. A one-off spike is the incident shape.

What remains a real finding in that pattern is the **observability defect**: a benign duplicate is logged at WARNING with
wording that asserts a failed write, ~80 lines per half-hourly run, so every reader diagnoses data loss that did not
happen. The fix is `INSERT ... ON DUPLICATE KEY UPDATE id=id` (rowcount 2 = duplicate) or branching on the warning, with
duplicates at INFO. Report that, with its measured line rate — not "writes are failing".

## Changing a row in INDEX.json without regenerating data/workflows.json fails the Corpus validator

`tools/refresh_page_data.py --check` compares the page payload against `INDEX.json` per row and reports
`page last_completed_run differs at char 9` style diffs; the gate is fatal. After `build_index.py`, always run
`tools/refresh_page_data.py --write`, then `--check`, then `validate_corpus.py`. Publishing is not done until the
Corpus validator run on your pushed SHA is green.
