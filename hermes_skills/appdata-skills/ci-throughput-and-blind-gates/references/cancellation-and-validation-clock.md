# Cancellation cost, and the validation clock

Two measurements that explain most of a busy repo's CI "waste" without blaming the tests.

## Cancellation is a cost, not a saving

`concurrency: cancel-in-progress: true` does not remove work on a busy ref — it destroys it. When a job's duration
exceeds the interval between triggers, every new trigger kills a run that was about to produce a verdict, and the
killed run still burned the minutes it ran before dying.

Measure both numbers before calling the cancellation housekeeping:

```
completed-run duration (mean AND median)   vs   trigger-to-trigger interval (median)
```

Worked shape: 100 runs → 26 success / 37 cancelled / 37 failure; completed mean 10.6 min; median push gap 7.6 min;
38 of 57 gaps shorter than the suite. Conclusion: `1 - 7.6/10.6 ≈ 67 %` of pushes cancel the suite by construction,
and the 37 cancelled runs burned ~5.1 min each (~189 min per 100 runs) producing nothing.

Remedies, in order of safety:

1. **Shrink wall-clock below the trigger interval.** Shard by *test file*, not by interpreter — shards must run in
   parallel to shorten wall-clock; a version matrix doubles minutes without shortening it.
2. **Move the expensive legs off the busy event.** Put extra interpreters/OSes on `pull_request` and `schedule`; run
   one leg on `push`.
3. **Reduce what each trigger owes** (path filters, `guard` jobs that skip the heavy job entirely).

Never "fix" it by setting `cancel-in-progress: false`: when arrival is faster than service, the queue grows without
bound and the waste becomes latency (plus a growing backlog of stale verifications nobody reads).

Distinguish the two red classes before optimising: a **deterministic** test failure gating both matrix legs is one
test, not a flaky suite — fixing it restores the signal; cancellations are a *ratio* problem and fixing the test
will not touch them.

## The validation clock

A workflow whose only trigger is a cron cannot be validated faster than:

```
cron interval + queue delay + run duration
```

Add the measured terms, state the ETA, and name the check. A `PENDING_VALIDATION` note with no ETA is
indistinguishable from an abandoned one. Queue delay = trigger time → `run_started_at`; do not assume it is
negligible because the cron says `*/3` — a 3-hourly job with a 20-minute queue and a 4-hour run gives one attempt
every three hours and most of a day to prove two changes.

Beware the fresh-looking artifact: a run that **started before** the commit produces a payload stamped *after* it
and containing none of the change. Check the producer's `head_sha`/start time against the commit, not the artifact's
`generated_at` alone.

If the producer has no `push` trigger, say so explicitly when a fix cannot be validated promptly — and quote the
next tick time rather than leaving it open.
