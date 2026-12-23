# Validating a fix: the run must contain the fix, and the same line must change

A merged PR, a green run and a fixed defect are three different facts. This file is the protocol that separates them, and it
exists because a run was reported as a validation twice while its `head_sha` predated the merge.

## 1. A run inherits its `head_sha` when it is QUEUED, not when its job starts

Read `created_at` **and** `head_sha` together, then compare the sha against the merge time of the fix. A queue delay is
routinely tens of minutes on a busy repo, and it hides every merge that landed in between.

Measured: a run created `14:31:51` waited **39.6 min** and began executing at `15:11:30`; two fixes had merged at `14:42`. Its
sha contained neither, so the run could not validate them — a fact that was invisible in `run_started_at` and obvious the
moment `created_at` was compared with the merge time.

One-shot check, before reading any log:

```bash
gh api repos/$R/contents/$PATH?ref=$SHA --jq .content | base64 -d | grep -c '<string the fix introduces>'
```

Zero occurrences means the run cannot speak to the fix, whatever its conclusion says. State that and stop; do not read the
log hoping for the best. Corollary: "the run started after the merge" is not evidence. Only the sha is.

## 2. State the prediction first, then go and read

Because the sha lacked the fix, the prediction was concrete and falsifiable: *step 13 must still print
`no such column: timestamp`*. It did. That confirmation is what makes the disappearance on the next sha evidence rather than
coincidence — without a pre-stated prediction, a missing error line has a dozen innocent explanations (different data, a
skipped branch, a log that truncated).

Write the prediction down in the report **before** the run is read, with the step number and the exact string. Then quote both
the prediction and its outcome.

## 3. A validation is a before/after pair on the same line of program output

Same workflow, same step, two shas, quoted verbatim:

```
# sha WITHOUT the fix
[AUDIT SYNC] MySQL sync failed: no such column: timestamp
[AUDIT SYNC] Complete: 0 snapshots, 785 trades, 4 ML metrics, 0 MySQL rows (PUSH FAILED - see the MySQL sync line above)

# sha WITH the fix
[AUDIT SYNC] MySQL: 647 rows pushed to ejaguiar1_stocks
[AUDIT SYNC] Complete: 0 snapshots, 785 trades, 4 ML metrics, 647 MySQL rows
```

The error string is gone **and** the quantity it blocked is now non-zero. Both halves are required: a disappeared error with
no effect is a silenced step, and a non-zero effect with the error still present is two producers.

## 4. Four states, and they are not interchangeable

| state | evidence required |
|---|---|
| **merged** | PR closed, merge commit on the default branch |
| **executed** | a run whose `head_sha` contains the change, with the step running to completion |
| **validated** | the specific defect output is gone **and** the effect it blocked is present |
| **improved** | the same cost/latency metric measured before and after, with n |

Report which one you hold. "Merged and green" lands in row 2 at best.

## 5. A partially fixed step is not a fixed step — name the sub-claim that did not move

In the same step that went from `0 MySQL rows` to `647 MySQL rows`, `Portfolio snapshots: 0 rows inserted` was **0 before and
0 after**. The SELECT fix is validated; the snapshot insert is untouched and still yields nothing, and whether 0 is correct
(no new snapshots since the last run) or the insert path is still broken is a separate open question. Say that in the same
breath as the success, or the next reader will assume the whole step works.

## 6. One post-fix sample cannot support a speed claim — and the direction is often unflattering

The batching change's first run was the **slowest of six**: job 55.9 min against 37.8–53.9, step 13 at 35.5 against 28.8–33.0.
That single sample cannot attribute the delta (the step's cost tracks data volume), but it certainly does not show the saving
that was predicted — so publish the series and say the sample is not attributable.

Check the premise before promising a saving. The step the batching targeted had also run in **1.0 min on unbatched code**, so
"cuts 15 minutes to seconds" was derived from two runs that were never representative. A latency claim needs the same step
measured across several runs on both sides of the change, or it is a guess with a decimal point.

## 7. Logs are only downloadable after the job completes

`GET /actions/runs/<id>/logs` answers with a short plain-text body (a few hundred bytes) while the job is in flight, and
`zipfile.ZipFile` raises `BadZipFile: File is not a zip file` — which reads like an outage rather than "not ready". Poll
`/actions/runs/<id>/jobs` until the job's `status` is `completed`, then download. Reading a step's log means waiting for the
**job**, not the step.

## 8. When the clone cannot be trusted, publish the record through the API

A validation report still has to land somewhere. Before committing anything from a working copy, check the relationship:

```bash
git rev-list --left-right --count HEAD...origin/main   # e.g. "66   876"
git merge-base HEAD origin/main                         # empty output = unrelated histories
```

An **empty merge-base** with a large ahead/behind pair means the tree is an unrelated history (a repo that had a "main-only
stripped reset") or has been switched under you by a peer agent sharing the checkout. Do not push from it, and do not read
corpus state from it: a `git status` there showed none of the files a deletion loop had just removed, because those paths do
not exist in that HEAD.

- Publish the report with the contents API instead — `PUT /repos/<o>/<r>/contents/<path>` with base64 `content`, `branch:
  main`, and the existing `sha` when updating — then **read it back** (`GET …?ref=main`) and check byte length and first
  line. That read-back is also the cheapest way to confirm work you believed was committed is really on `main`.
- Ask `origin/main` what survived (`git ls-tree -r --name-only origin/main -- <dir>`, or the contents API), never the local
  tree. A destructive-looking local change that never reached the remote is a good outcome, not a loss.

## 9. A merge is not a maintenance window

After the fix merges, the thing that generated the noise may already have stopped — verify with the population, not the run:
count the events after the merge. Measured for a rename that retired a phantom-run template: **15 push runs after the merge,
0 phantom runs**, against one phantom per push before it, with the last phantom timestamped before the fix landed. That ratio
is the validation; "the PR is merged" is not.
