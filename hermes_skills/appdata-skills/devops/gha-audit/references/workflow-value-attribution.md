# Is this workflow worth its minutes?

Answering "which workflows cost more than they produce" produces false positives at every step unless the method is
disciplined. These rules were each earned by getting them wrong first.

## Rule 1 — follow the output file, never the workflow name

Grep the workflow's slug in the published payload and you will "prove" there is no consumer. Three ways that lies:

| false positive | shape | how it looks |
|---|---|---|
| **different source name** | the workflow writes `cross_aggregation/data/super_signals.json`; the payload labels the rows `super_signals` | slug absent, data present 300+ times |
| **consumed by the builder, not by the payload text** | `dashboard_generator.py` reads `battleground/data/baby_strats_dashboard.json` and folds it in | the string appears nowhere in the published JSON |
| **primary consumed, secondary dead** | one workflow writes three files; two have zero readers, the third is read by two modules | judging by a dead secondary condemns a live workflow |

Procedure: read the workflow's written paths out of its `run:`/`git add` lines → for each path, count readers outside
the writer (`os.walk` over `*.py|*.html|*.js|*.php|*.yml`) → check whether a reader is the payload builder → only then
claim "no consumer", and name the path and the reader count in the finding.

A claim of this shape must survive all three traps. One that does: a file with **exactly one mention in the repo (the
writer)**, **404 at every plausible live URL**, and no builder reading it.

## Rule 2 — a workflow that cannot fail cannot be ranked by failure rate

```yaml
- run: python genome/evolver_a.py || echo "A failed (non-fatal)"
- run: python genome/evolver_b.py || echo "B failed (non-fatal)"
...                      # every compute step wrapped
- run: git commit -m "..."        # the ONLY unguarded step
```

`|| echo` returns 0, so every compute step can crash and the run stays green. The only thing that can redden it is the
final `git commit` finding nothing staged. Therefore **green means "at least one file changed", not "something
worked"** — and the workflow's 0.0 % failure rate is a property of the masking, not evidence of health.

- Classify workflows where *all* compute steps are masked as **unfalsifiable**, separately from healthy ones. They
  should not count as green or as passing in an estate-wide health number.
- The right fix is job-level `continue-on-error: true` for genuinely optional work — the runner then records the
  outcome as an annotation — not per-step `|| echo`, which launders a crash into exit 0.
- Distinguish this from a *partially* masked workflow (one optional notify step), which is normal and useful.

## Rule 3 — "active" is a claim about time, so report the dated share

A row count is not a pool. Compute, per source: rows, how many carry a timestamp, and the age distribution of the dated
ones. A pool where half the rows have **no timestamp at all** and a third of the rest are months old is not "active" —
and a display gate that shows a small fraction of it is the only defensible response, not an over-tight filter.

Report `N rows / M dated` and the age cuts (>1d, >7d, >30d, >90d, >180d). Only the dated subset can be audited.

## Rule 4 — frequency and occupancy are different axes

- **Run count** answers "how noisy is this?" — measure it from real run timestamps (`created_at` deltas over a
  sampled window), not from an export whose window has no dates. A workflow can be the estate's busiest by run count
  and still cost almost nothing per day.
- **Occupancy** answers "how much capacity does this hold?" — and it must be computed **job-level**
  (`jobs[0].started_at → completed_at`), never from run-level timestamps, because a run's duration includes the time it
  waited for a runner. Run-level arithmetic on the same data gave 149 % coverage ("1.5 slots") where the job-level
  truth was 1.00 slot at 99.7 % occupancy.
- Reduce the noise axis by fixing duplicate/incoherent triggers; reduce the capacity axis by shortening the job or
  moving it off the shared queue. One number for "most frequent" hides which problem you have.

## Rule 5 — cost without a consumer is a COST_DEFECT, not a failure

When a workflow is expensive and its output is read by nothing, the finding is a question for the owner (should this
output exist?), not a bug you fix by optimising code. Report it with: runs, minutes, per-run cost, the output path, the
consumer count, and a priced menu of options (wire a consumer / cut the cadence / delete the duplicate). Do not
unilaterally disable a deliberately-built pipeline — a 120-minute run with a 150-minute timeout is somebody's design,
and removing an entry point is an owner decision even when it has never been used.

## Sanity check before publishing any of this

Re-derive the top-N cost table from the usage export, then verify 2-3 of the largest claims against the live payload
and the repo before writing them down. Every rule above exists because the first version of a claim was wrong.
