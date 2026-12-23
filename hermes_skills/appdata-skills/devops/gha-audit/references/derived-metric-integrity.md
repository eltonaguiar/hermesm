# Derived metrics: failure %, priority quadrants, wasted minutes

A repository's usage/cost export gives you `minutes`, `runs` and `failure_pct` per workflow. Two of the
headline products of a GHA audit are computed from those: a priority ranking ("which workflow should be
looked at first") and a cost statement ("N minutes wasted on failures"). Both inherit one flaw.

## The flaw

`failure_pct` in the export counts a run **cancelled by a newer push** as a failure. On a repo whose bots
commit every few minutes, supersession is the largest single term, so the export measures busy-ness, not
defect rate.

Measured on one repo, last 100 runs **on main**, counted from the API:

| workflow kind | export fail% | cancelled share | true failure |
|---|---|---|---|
| heavy test suite | 60.73 | 54% | **23.0%** |
| push/PR lint guard | 15.35 | 16% | **8.0%** |
| path guard | 4.33 | 0% | **0/100** |
| another guard | 11.32 | 0% | **4.0%** |

Every one of the four "fails a lot and runs often" priority rows was wrong except the suite: three guards
qualified only because they are superseded often. The ranking promoted the busiest workflows, not the broken
ones — and the cost headline ("11,686 min wasted") was ~2.4x the measured figure, one workflow contributing
8,567 of it from cancellations alone.

## Procedure

1. Recompute per workflow from the branch you mean:

```bash
gh api "/repos/{o}/{r}/actions/workflows/{wf}.yml/runs?per_page=100&branch=main" \
  --jq '[.workflow_runs[]|.conclusion//"running"]|.[]' | sort | uniq -c
```

2. Compute `true = failure / (success + failure + cancelled)` and also keep the **cancelled share**; the two
   together are the finding (`23% fail, 54% cancelled` says something different from `23% fail, 0% cancelled`).
3. Rebuild the priority quadrant from `true`, not from the export. Anything below the threshold drops a class
   (Q1 -> Q2). When you relabel a row, write the measurement **and the window** into the row's own note so the
   move is auditable instead of an unexplained edit.
4. Recompute the cost statement from `true × minutes` for the rows that carry most of the total. The top ten
   usually carry >95%, so measuring ten rows corrects the headline without a 400-workflow sweep.

## Rules

- Quote a failure rate as `failures / completed runs on <branch>, <window>`. A bare percentage from an export
  is not a measurement.
- Never mix windows silently. Minute totals often come from a monthly export while the rate comes from the last
  100 runs; applying one to the other is an order-of-magnitude correction, not an exact recompute — say so.
- The correction is **not uniformly downward**. One row measured 6.0% against an export figure of 2.13%, so its
  real waste was ~2.8x the published number. Recompute every contributor you are going to quote.
- A metric that cannot distinguish "cancelled" from "failed" is a defect metric; when a page or dashboard
  presents it as a failure rate, the label is the bug even if every number is arithmetically right.
- A high cancelled share also explains why a genuinely red workflow survives unnoticed: a breakage appears in a
  minority of *completed* runs, so nobody sees a clean signal. That is an observation problem, not a frequency
  problem — cutting the cron does not fix it; dispatching the workflow on the default branch does.
