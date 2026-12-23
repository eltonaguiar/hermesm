# Scheduling rates, queue stability, and gates that cannot fail

Depth for the questions "can this frequency be reduced?", "is this producer keeping up?" and "is this
gate real?". Every number below was measured against a repo with ~335 scheduled workflows.

## Derive frequency from cron, never from run counts

`frequency = sum over `on.schedule[*].cron`` — each cron entry spawns its own run, so a workflow with
three crons runs at the sum. Run counts measure *attempts* and inflate whenever `push`/`dispatch`/retries
are mixed in, and they go stale the moment someone changes a cron.

Same workflow, three different answers: "96/day" from a run-count export, 48/day from its cron, 87 in the
last 24 h because it also fired on every push. Quote the cron-derived figure and say which one it is.

## A multi-cron workflow may be a multiplexer, not drift

Before deleting what looks like leftover crons, grep the file for `event.schedule`:

```
if: github.event.schedule == '29 * * * *'      # health check
if: github.event.schedule == '6-59/10 * * * *' # main scan
if: github.event.schedule == '28 */3 * * *'    # resolve + snapshot
```

Three crons, three functions. Deleting the "extra" two silently disables two features while every badge
stays green. `grep 'event.schedule'` before touching any multi-cron workflow.

## Dispatch jitter defeats minute-level staggering

Measure delay = (run `created_at`) − (its scheduled cron slot). 60 runs over 6 workflows:
**median 9.6 min, p90 23.6, max 56; 47 % started more than 10 minutes late.**

Consequences:

- Crons placed 3–5 minutes apart (to "avoid collision") are closer together than half the jitter, so they
  land in the same minute about half the time. Finer staggering cannot fix a 10-minute jitter.
- A 30-minute cadence is really 30 min ± 10 — consecutive runs can be 20 or 40 minutes apart. Any
  freshness claim reads "every N minutes, plus a median 10".
- A tick with no run 10–15 minutes after its slot is **normal, not missing**. Do not report a missing
  tick until the delay exceeds the measured distribution.

Real levers: separate the *hour band* (not the minute), serialise in-job with a lock rather than by cron
minute, or run fewer bigger jobs. Adding crons to "spread load" multiplies the runs that can coincide.

## ρ = service time / cron interval decides whether a producer is slow or unstable

| workflow kind | cron | measured duration | ρ | verdict |
|---|---|---|---|---|
| healthy producer | 60 min | median 14.6 min (n=10) | 0.24 | fine |
| long dashboard job | 180 min | 180–261 min | 1.00–1.45 | **unstable** |

At ρ ≥ 1 the queue does not settle, it grows: the backlog advances by (service − arrival) every tick, and
`queue: max` converts that into a long tail of stale runs (up to 100 pending, each hours long) instead of a
visible drop. The fix is a ratio change — halve the frequency, or shrink the service time — never a
concurrency tweak.

Corollaries:

- **Do not lower `queue: max` on a long-cron workflow.** The default `queue: single` makes a new trigger
  *replace* the pending run, so a workflow whose wall-clock exceeds its cron silently loses ticks. The
  repo's own concurrency lint encodes this as a duration check.
- **`cancel-in-progress: true` is a cost, not a saving.** On a busy ref it discards work whenever job
  duration exceeds the trigger interval (37 of 100 runs cancelled, ~5.1 min burned each). Turning it off is
  not the fix when arrival > service — the queue grows without bound.
- **Measure the distribution before calling a run slow.** An 11-minute run is normal at a 14.6-minute median
  and alarming against a 3-hour cron.
- **A 0.0-minute run is a start-up failure**, never a job that ran and failed. Exclude `failure` runs with
  zero jobs from any failure rate.

## Gates that cannot fire

1. **A skipped guard is not a passing guard.** A veto step with no `if:` is skipped the moment anything
   upstream fails, and a deploy gated on `steps.<id>.outcome != 'failure'` treats `skipped` as passing — so
   the one case the guard exists for is the case where it never runs. Give the veto step `if: always()`, or
   gate on `== 'success'`. Verify the pairing, not just the presence of the condition.
2. **A `paths:` filter is a claim that the path can change.** Check it exists and is tracked:
   `git check-ignore -v <path>` — a filter naming a gitignored or absent path can only ever match a
   force-add, so the workflow is decoration. One such guard sat dark for 196 days with zero runs.
3. **A comment that describes a control is not the control.** Before trusting "fails the build to stop X",
   grep for `needs:`, `workflow_run:`, or a consumer of the output. None of the three = documentation.
4. **A workflow that cannot fail cannot be ranked by failure rate.** Steps wrapped in
   `|| echo "... failed (non-fatal)"` return 0, so a 0 % failure rate is a property of the masking, not
   evidence of health. Classify all-masked workflows separately, before estate-wide health numbers. If a
   step is genuinely optional, say it once at job level with `continue-on-error: true`, where the runner
   records it.
5. **A check that consumes the resource it checks reports the resource's absence as its own failure.**
   Validating a push token with `GET /repos/{repo}` spends one core-quota unit; `GET /rate_limit` is
   documented as not counting. Probe the free endpoint first, and report "quota exhausted" at notice level
   rather than emitting a warning in every workflow.
6. **A workflow that overwrites one artifact hourly keeps no more information than a daily one** — unless a
   consumer reads the freshness. Check for a consumer before treating the cadence as load-bearing.

## Verifying a landing

`raw.githubusercontent.com` can serve the pre-change file for a minute after a push. Confirm a landing with
`git show origin/main:<path>` (fetch first), not with the raw CDN. On a shallow clone, also distrust
`--diff-filter=A` and `rev^:<path>` — see the `findtorontoevents-push` skill.
