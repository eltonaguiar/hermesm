# Watcher liveness — a silent watcher is indistinguishable from a healthy one

`[SILENT]`-when-healthy is the right contract for the *user*, and it is a blind spot for the
*operator*: a watcher that has died emits nothing, exactly like a watcher with nothing to say. Do not
infer liveness from the absence of messages — read the scheduler's own record and assert on it.

## Four failure modes, because they need different fixes

| Mode | Detection | What it means |
|---|---|---|
| `NEVER_RAN` | enabled + scheduled, `last_run_at` is null | the job definition or scheduler is broken, *not* the agent |
| `OVERDUE` | last run older than ~2× its own interval | something stopped firing |
| `SILENT_STREAK` | N consecutive runs that reported nothing | running and conveying no information |
| `FAILING_STREAK` | N consecutive non-ok statuses | running and erroring |
| `SILENT_NOOP` | the brief demands a report, but stored output is empty run after run | firing and doing nothing — the failure that looks the healthiest of all |

Report them separately — a never-fired job and a silent one send you to different files.

## Rules that keep the detector trustworthy

- **Gate on `enabled` and `state` before alerting.** Disabled/paused/completed jobs must report `RETIRED`,
  not "dead" or "firing but producing nothing". A finished burst is not an outage, and an alerting tool
  that cries wolf spends the trust the real alarm needs.
- **Diff every alert against the engine's own error field before trusting it.** Status names differ from
  what you expect: one engine records a *successful* run as `completed`, so counting anything not-`ok` as
  failure manufactured a 12-run failing streak on a job whose own `failure_streak` was `0`. An explicit
  success set (`ok|success|completed|done|running|skipped`) fixed it. A monitor that disagrees with the
  source of truth has the bug in the monitor.
- **Read the schedule from its structured field, not its display string.** A cron expression converted to
  a single interval misreports the overdue test; leave cron-scheduled jobs without an interval rather than
  guessing one, because a wrong interval produces false alarms in both directions.
- **Ship it silent-when-clean.** An `--alert-only` mode that prints nothing when all watchers are healthy
  turns the check into a watchdog: an empty tick means all clear, any message is a real alert. Point the
  scheduler at a thin wrapper that calls the versioned implementation in the repo, so there is one source
  of truth and the alerting logic stays reviewable.
- **Measure "produced" as artifacts, not words.** Counting commits over a window answers who actually
  advanced something; over 24h two live seats showed ~150 commits each while all four watchdog jobs showed
  **0** — monitoring had grown faster than measuring. Report that number, because it is the one that says
  whether the fleet is working or only busy.
- **Expect the watchdog to catch the watcher.** A newly deployed liveness check found two enabled jobs that
  had never fired and, within minutes, an agent-watch going `OVERDUE` — the supervisor of the panels had
  itself stopped. Treat "who watches the watcher" as answered by this check existing, and run it as a
  scheduled job rather than something a human remembers to launch.
- **An alert is not a job failure — exit 0 when you alert.** A script-only job that returns non-zero gets
  recorded as `Cron failed: Script exited with code 1`, so a monitor that correctly *found* a problem reads
  to the scheduler and the user as a monitor that *broke*. Every correct alert then arrives dressed as a
  failure, which is how a real alarm gets trained out of the reader. Exit 0 whenever the check ran and
  delivered a finding; reserve non-zero for "this monitor could not read the scheduler state at all".
- **Judge lateness against the observed cadence, not the declared interval.** A job declaring `every 5m`
  that actually lands every ~14m is not overdue — but the 2× rule fires on it every single tick, forever,
  on a job whose own `last_status` is `ok`. Compute the median gap across recent executions and test
  against that, then raise the real problem as its own mode: `SCHEDULER_LAG` when the observed gap exceeds
  ~1.5× the declared interval, reported with the fraction of intended frequency (e.g. "5m declared, 14m
  observed, 36% of intended frequency"). A permanently-overdue alert on a healthy job is a calibration bug
  in the monitor, not a finding.
- **Unmeasured is not zero.** Any path that catches a timeout or a non-zero exit and returns `0` converts
  "could not measure" into "measured nothing", which then drives downstream silence and misclassification.
  A repository too large to log quickly inside the subprocess budget returned `0` on one run and `218` on
  the next — the disagreement is what exposed it. Return `None` on failure, render it as `?`, give it a
  distinct status (`UNMEASURED`), and raise the timeout rather than letting a slow read become a claim.
- **Give a newly created job a grace period.** A job created moments ago has not "never run"; it has not
  had its first tick. Without the grace window a freshly deployed monitor alarms on itself, which is the
  worst possible first message.

## Reading the record

The state is usually in two places: the scheduler's job list (per-job `enabled`, `state`, `schedule`,
`last_run_at`, `failure_streak`) and a per-run store (statuses plus captured output). Parse both, and
key on the field names the engine actually uses — a schema assumption (`job_id` vs `id`, a string
`schedule` vs a `{kind, minutes}` object) fails on the first run, which is cheap, but the same wrong
assumption inside an alerting path ships a monitor that silently checks nothing.

## Thresholds

Streak length is a policy choice, so state it where the number is argued with: a 6-tick silence
threshold matches "reported nothing for six consecutive runs", and 3 for consecutive failures. Both are
low enough to catch a stall inside an hour at a 5-10 minute cadence and high enough that a single slow
run does not page anyone.
