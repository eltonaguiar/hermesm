# Inherited Red vs. Your Red

Use when a PR check fails and you are about to debug it.

## Rule: compare against main before investigating

List the most recent runs of the same workflow on `main` and extract the failing test ids from one of them. If the failing set on your PR is identical to main's, the red is inherited: report it with the run id / sha evidence and do not try to fix it inside your PR. Three recent main runs all red on the same ids is stronger evidence than one.

## Downstream failures are not regressions

A dependent job (coverage ratchet, aggregate gate) can fail with a message like "a test shard did not pass; no verdict is possible". That is a consequence of the upstream shard, not an independent regression - diagnose the shard, not the ratchet.

## Never claim a check passed

- A job stuck in QUEUED (busy runners) never ran: record it as "never ran", not as passed.
- Treat a SKIPPED run as neither pass nor fail; a fully skipped scheduled run still exits 0 and renders green.

## Long suites

Test suites that run longer than a short foreground cap (minutes) must be launched as a background process writing to a log file, then polled from the log. Do not hold one poll cell open for the whole runtime - it gets killed at the cap and loses the kernel state.
