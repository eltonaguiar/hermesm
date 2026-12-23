# Derived metrics: supersession is not failure

Any rate computed from the GitHub usage export's `failure_pct` is a **supersession** score, not a defect
score: the export counts a run `cancelled` by a newer push as a failure. On a repo that commits every few
minutes that term dominates the number, so every figure derived from it inherits the error.

## Recompute before quoting

```bash
gh api "/repos/$O/$R/actions/workflows/$WF.yml/runs?per_page=100&branch=main" \
  --jq '[.workflow_runs[]|.conclusion//"running"]|.[]' | sort | uniq -c
```

`true_failure = failure / (success + failure + cancelled)`, and report the `cancelled` share beside it —
the cancelled share is what makes a fix hard to observe, and it is a finding in its own right.

## What it corrupts

- **A priority ranking.** A quadrant like "fails ≥10% AND runs ≥100 → review first" built on this field
  ranks the *busiest* workflows, not the broken ones. Measured on one corpus: 3 of 4 top-priority rows
  were 4–8% true failure once cancellations were excluded, so they never earned the slot.
- **Attributed waste** (`wasted = failure_pct × minutes`). Measured on the same corpus: the published
  total was ~2.4x the recomputed value, and the single largest contributor was overstated by ~5,300
  minutes purely from its cancellation rate.

## Measure the top of the list, not the whole list

Sort rows by the derived quantity first — the top ~10 typically carry ~95%+ of the total. Measure those
with per-workflow calls, apply the measured rates, leave the remainder as published, and name which part
is unmeasured. A ten-call correction is defensible; a five-hundred-call sweep is rarely needed when the
distribution is that concentrated.

## The correction is not one-directional

A row can be **understated** (export 2.13% while measured 6.0%), so its true attributed cost rises.
Report both directions — a summary saying "everything is lower now" is itself a misreading, and it makes
a correction look like advocacy instead of measurement.

## Window honesty

Minute totals come from the export window; measured rates come from the last N runs on the default branch
today. Applying one window's rate to another window's minutes is an **order-of-magnitude** correction, not
an exact recompute. Say which part is approximate; never present the corrected figure as precise.

## Relabelling a derived field

Carry the measurement and its window in the row's own note (e.g. `quadrant_note`) — a relabel with no
provenance is indistinguishable from a hand-edit. Then rebuild the index **and** the page render source so
both surfaces agree before publishing.

## Verifying a published figure

An attached or echoed page snapshot can predate the commits you just made — check whether it names an
older build commit. Before concluding that a live page contradicts the repo, fetch it with a cache-buster
(`https://<site>/?cb=<epoch>` plus a no-cache request header) and diff against `origin`'s file. A snapshot
claiming a stale distribution is usually cache, not divergence; only a live fetch settles it.
