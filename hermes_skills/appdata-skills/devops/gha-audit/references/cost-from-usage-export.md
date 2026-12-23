# Cost from a repo's own Actions usage export

When a repo checks in its Actions usage export (typically `_state/usage/<YYYY-MM>/`), every cost question is
answerable with **zero API calls** — which matters when the shared token is near its ceiling. Prefer this over
enumerating runs.

## Files and columns

| file | columns that matter |
|---|---|
| `workflow_minutes_*.csv` | `Workflow`, `Total minutes`, `Workflow runs`, `Jobs` |
| `workflow_failure_*.csv` | `Workflow`, `Has job failures`, `Avg run time`, `Workflow runs` |
| `job_minutes_*.csv` | `Job`, `Workflow`, `Total minutes`, `Job runs` |
| `job_failure_*.csv` | `Job`, `Workflow`, `Failure rate`, `**Avg queue time**`, `Job runs` |
| `os_minutes.csv` / `os_failure.csv` | totals plus the export's own run count — use to sanity-check your sum |

Suffixed pairs (`_a`, `_b`) are **separate exports**, not halves of one list. Sum each separately and report them
separately; a suffix pair is the most common source of a double count.

## Recompute, do not restate

```python
import csv
rows = list(csv.DictReader(open(path)))
num = lambda x: float(x) if x not in (None, "") else 0.0
total = sum(num(r["Total minutes"]) for r in rows)
runs  = sum(num(r["Workflow runs"]) for r in rows)
fail  = {r["Workflow"]: num(r["Has job failures"]) for r in failure_rows}
waste = sum(num(r["Total minutes"]) * fail.get(r["Workflow"], 0) / 100 for r in rows)
```

Then produce, in this order: total minutes and minutes/run; the top ten workflows by minutes with each one's share (a
handful of workflows is usually 40%+ of everything); waste per workflow with its share of all waste; and the count of
workflows whose share is below noise (so the reader knows the tail exists).

## Reconcile before quoting

A published total and an export sum rarely match exactly, and the difference is usually a row filter, not a defect.
State both numbers, the workflow counts behind each, and the difference — then pick which one your sentence uses. Never
quote one figure and compute the other's shares.

## The window is the denominator

If the window is recorded as a label (`"<YYYY-MM> export (windows A+B)"`) with no dates, then minutes/day and
utilisation are **not derivable**. Do not invent a rate, and do not use such a total to argue that the estate is
saturated. Load has to be measured live (in-progress versus queued, twice, timestamped).

## What the export cannot see

- **Queue time** — `Total minutes` is execution only; `Avg queue time` lives in the per-job failure CSV and is the
  only place a long wait for a runner shows up.
- **Per-run cost concentration** — `minutes / runs` separates a chatty cheap job from one enormous invocation. A
  workflow with a few dozen runs and hundreds of minutes each is a service in disguise, and it will sit in the
  lowest-priority quadrant because its failure rate is zero.
- **Whether the minutes are billed** — on a public repo they are not; name what you are actually saving (check noise,
  queue pressure, runner load) instead of money.
