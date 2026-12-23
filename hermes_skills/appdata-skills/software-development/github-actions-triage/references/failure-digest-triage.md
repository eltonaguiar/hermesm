# Triaging an auto-generated CI failure digest issue

Some repos keep a single issue that a scheduled workflow rewrites in place: a list of workflows whose
latest run failed, with a one-line cause each. Treat that issue as a **snapshot with a timestamp, not a
work queue**. Entries age out in minutes on a busy repo, and acting on a stale entry produces a fix for a
defect that no longer exists.

## Procedure, per entry

1. Read the digest's own update time first. Every later comparison is against that instant.
2. Resolve the workflow's real current state by name, not by the run id quoted in the digest:

```
gh api "repos/<o>/<r>/actions/runs?per_page=80" \
  --jq '.workflow_runs[] | select(.name|test("<substring>")) | [.conclusion//"running",.id,.created_at] | @tsv'
```

3. Classify the entry by what the newest completed run says now:
   - `success` on a **newer** run, or the same run id re-run to success -> the entry is stale. Say so.
   - `cancelled` -> concurrency `cancel-in-progress`, not a failure. Say so; do not open work.
   - still `failure` -> real. Only now read the log.
4. Name the failing STEP from the API, not from the run page's annotation:
   `gh run view <id> --json jobs` and read `steps[].conclusion`. A `continue-on-error` step can render a red
   marker while the job is green, and an annotation names a line, not a step.
5. Separate the two kinds of real finding:
   - **code-fixable** (a guard pointed at the wrong path, a workflow bug, a missing `return`), and
   - **owner-action** (rejected FTP/SSH credentials, an expired secret). Never present the second as a PR; it
     cannot be fixed in the repo, and pretending otherwise costs a review cycle.

## Post the triage back on the thread

A digest that only accumulates reds is unreadable by the time anyone opens it. Comment one table - entry,
digest cause, live state, verdict - and call out how many were stale. If several entries were phantom reds
within the hour, say that too: it is a property of the digest, and the fix belongs upstream of the work.

## Pitfalls

- **A re-run rewrites the conclusion of the SAME run id.** `failure` in the digest and `success` now are
  consistent, not contradictory; re-read rather than assuming a second run.
- **`conclusion` is empty while a check is still in flight.** Read `""` (and `null`) as pending. A PR rollup
  that shows one nameless failing check usually means the check had not finished when you read it.
- **A green workflow does not mean its side effect happened.** Confirm the effect (an endpoint's counters, a
  committed file, a pushed branch) instead of the run colour before closing an item as resolved.
- **Report per-entry rather than summarising the digest wholesale.** "5 stale, 1 fixed, 1 needs a credential
  rotation" is actionable; "the digest has problems" is not.
