# queue:max, long-cron producers, capacity math, and "is that deploy hung?"

Traps found auditing a 57-step producer whose job takes ~2.5 h on a 3-hour cron.

## Do not lower `queue: max` on a slow scheduled workflow

`queue: max` looks like over-provisioning on a workflow whose job nearly fills its own cron interval. It is the
mitigation, not the problem.

- Default `queue: single`: a newly triggered run **replaces the pending run**. If the workflow's wall-clock (queue +
  job) exceeds its cron interval, ticks are silently lost — no run, no annotation, nothing to notice.
- `queue: max`: up to 100 pending runs in the group, so ticks queue instead of vanishing.

The repo already encodes this as a duration check in `scripts/concurrency_queue_lint.py` (declared cron interval vs
measured run duration → "the next fire can be silently skipped"). Read that lint before proposing `queue: single` for
a slow scheduled workflow: it models the same trade.

Dropping a tick is not cheaper than a backlog — it is the same work disappearing without a record.

Real levers when wall-clock approaches the cadence: **cut the job**, **cut the cadence**, or **accept the backlog**.
Never silently drop ticks.

Worked example (57-step producer, cadence 180 min):

| run | schedule tick | job start (queue) | end | wall clock |
|---|---|---|---|---|
| A | 06:10 | 06:30 (20 min) | 10:51 | **261 min** |
| B | 09:10 | 09:22 → 10:51 (**89 min queue**) | still running at 173 min | >180 min |

Two consecutive schedule runs each met or exceeded the cadence; the second spent 89 minutes waiting for the first.
`queue: max` is what kept that second tick from being replaced.

## Compute ρ before calling a producer "slow"

When service time (queue + job, end to end) meets or exceeds the cron interval, the producer is **unstable**, not
slow. ρ = service / arrival:

- ρ < 1 → stable; slack = arrival − service.
- ρ ≥ 1 → the **backlog** grows, not just the latency. At service 261 vs arrival 180, that is ~1.5 h behind per tick
  ≈ 3.6 runs/day, and `queue: max` will happily hold 100 of them at ~3 h each.

The tell that you are in this regime: a scheduled tick whose job does not start until long after its slot (measured
89 min), and "current run has already exceeded the cadence while still running".

Fix by ratio, not by optimisation: double the interval (arrival 360 vs service 261 → ρ ≈ 0.72, ~99 min slack), or
shrink service below the interval. Halving wall-clock by sharding is the only change that lets `cancel-in-progress`
stop firing.

## A multi-cron workflow is a multiplexer until proven drift

Several `- cron:` entries in one `on.schedule` look like leftovers from an older cadence. They often are not:

```yaml
on:
  schedule:
    - cron: '6-59/10 * * * *'   # 144/day
    - cron: '28 */3 * * *'      #   8/day
    - cron: '29 * * * *'        #  24/day
```

with the jobs branching per entry:

```yaml
if: github.event.schedule == '29 * * * *'        # deploy + health check
if: github.event.schedule == '6-59/10 * * * *'   # the scan
if: github.event.schedule == '28 */3 * * *'      # resolve + snapshot
```

That is three crons driving three functions. Deleting the "extra" two would silently disable the hourly health check
and the 3-hourly resolution while every badge stayed green.

**`grep 'event.schedule'` before touching a multi-cron workflow.** It is either drift (delete the stale entry) or a
multiplexer (delete nothing), and only that grep tells you which.

Frequency is the **sum** of the crons — each entry spawns its own run. Derive frequency from `on.schedule`, never from
run counts: run counts measure attempts (push, dispatch, retries) and inflate whenever a trigger changes mid-window.

## Cron stagger smaller than scheduler jitter staggers nothing

Measure dispatch delay = scheduled cron slot → run `created_at` before trusting minute-level placement. Sampled across
six workflows (60 runs): **median 9.6 min, p90 23.6, max 56; 47 % of runs started >10 min late.**

Consequences:

- Slots 3–5 minutes apart (the usual "staggered off :26 to avoid collision" pattern) are separated by less than half
the median delay, so staggered workflows land together anyway. Finer staggering cannot fix a 10-minute jitter.
- A 30-minute cadence is really 30 ± 10: consecutive runs of a `:22,:52` workflow can be 20 or 40 minutes apart.
  Freshness claims should read "every N minutes, plus a median 10".
- A tick with no run 10–20 min after its slot is **normal**, not missing. Do not diagnose a stall before the delay
distribution says it is one.

What actually serialises work: separate the **hour band** (not the minute), lock inside the job, or run fewer/bigger
jobs. Adding cron entries to "spread load" is the opposite — each inherits the same jitter while multiplying the runs
that can coincide.

## A long deploy step is usually bounded, not hung

An FTP/upload step running 30+ minutes on 3 targets looks stuck. Check the handler's socket timeout before diagnosing:

```python
ftp = ftplib.FTP(host, timeout=300)   # 5 min per connection, at 4 call sites
```

plus the job-level `timeout-minutes` (145 in that file). A finite per-connection timeout under a capped job means
"32 minutes" is arithmetic, not a hang. Keep two questions separate:

1. Is there a per-operation timeout? (socket, curl `--max-time`, request timeout)
2. Is there a step-level timeout distinct from the job-level one?

A step with neither is the one that can burn the whole job budget on one stalled connection.
