# Cancellation economics: `cancel-in-progress` on a ref that pushes faster than the job runs

`cancel-in-progress: true` grouped by ref is the standard fix for superseded CI on a busy branch. It becomes a pure
cost the moment the job's duration exceeds the interval between pushes: every new push kills a run that has already
burned minutes and will never produce a verdict.

## The two numbers that decide it

Measure both before treating cancellation as housekeeping:

```bash
gh api "/repos/<o>/<r>/actions/workflows/<wf>/runs?per_page=100&page=1" --paginate \
 | python -c "import sys,json;rs=json.load(sys.stdin)['workflow_runs'];[print(r['created_at'],r['event'],r['conclusion']) for r in rs]"

# duration of runs that finished:  updated_at - run_started_at  (success + failure)
# duration of cancelled runs:      same subtraction, gives the wasted minutes per cancellation
# push-to-push gap:                sort created_at of event=='push' runs, take median delta
```

Decision table:

| job duration vs push interval | `cancel-in-progress: true` | effect |
|---|---|---|
| job **shorter** than interval | fine | rare cancellations, verdicts land |
| job **longer** than interval | **guaranteed** cancellation of most pushes | each cancelled run still burns its partial duration; the branch essentially stops being gated |

Calibration from a bot-driven repo pushing to main every few minutes with a ~10 min suite: of 100 consecutive runs,
26 succeeded, **37 were cancelled** (mean 5.1 min burned each), 37 failed; median push gap 7.6 min against a mean
completed-suite duration of 10.6 min, so **38 of 57 gaps were shorter than the suite**.

## Why "just turn cancellation off" is usually wrong

The concurrency group is a single-server queue. If arrivals are more frequent than service time (arrival rate >
service rate), setting `cancel-in-progress: false` makes the pending queue grow without bound and the newest commit
waits hours for a verdict — worse than cancelling. Check the inequality before recommending it: `job_minutes <
push_gap_minutes` is the condition under which queueing is safe.

## Levers that actually fix the ratio

1. **Cut wall-clock below the push interval** — shard by test file/domain rather than by interpreter version. A
   2-leg Python-version matrix doubles *minutes* and leaves wall-clock unchanged, so it doubles the work each
   cancellation destroys.
2. **Prune the matrix on push** — run one version on `push`, the full matrix on `pull_request`/`schedule`: full
   coverage stays where a human is reviewing, and the firehose branch does less duplicated work.
3. **Narrow the trigger** — a broad `paths:` filter on a data-churning repo fires the suite for commits that cannot
   affect it; narrower paths reduce arrival rate, which is the other half of the ratio.
4. **Move the authoritative gate to PRs** — PR runs are not superseded by unrelated main pushes, so they are the only
   place a full suite reliably completes on a repo where main receives a commit every few minutes.

## Reading the conclusion column honestly

- `cancelled` is **not** a failure and **not** a pass — it produced no verdict. Never fold it into a failure rate or
  into a green count; report it as its own bucket with its wasted minutes.
- A run with `conclusion: failure` and **zero jobs** never executed (parse error, dropped at the queue, or a branch
  whose workflow file is invalid): exclude it from defect statistics, it is not a red test.
- Quote the three buckets together (success / cancelled / failure) plus the interval-vs-duration pair. Any single
  number from that set reads as a different story.
