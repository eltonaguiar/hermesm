# Cost accounting: occupancy, frequency, cadence

Companion file: `references/gate-selftests-and-blind-spots.md` — what a green badge hides (self-tests that must fail,
tracked-not-working-tree counts, a volatile field inside a compared document, inline `run:` code outside every
`*.py` gate, and why `skipped` is not `passed`).

Three questions look alike and need different arithmetic. Mixing them up produces findings that reverse on
re-measurement — the same data quoted as "1.5 slots" and "1.00 slot" in one session.

## 1. Occupancy — "how many runner slots does this cost?"

Job-level only:

```bash
gh api repos/O/R/actions/workflows/<wf>.yml/runs?per_page=12   # run list
gh api repos/O/R/actions/runs/<id>/jobs                          # jobs[] per run
```

For each job with both timestamps: `busy = Σ(completed_at − started_at)`;
`occupancy = busy / (last_completed − first_started)`; `average concurrent slots = busy / span`.

**Never** use `updated_at − run_started_at` as a duration. `run_started_at` is set at creation, so that difference is
queue + execution; summing it can exceed 100 % of wall clock (a 33 h span computed to 149.9 %, i.e. an imaginary 1.5
slots, where job-level gave exactly 1.00). Queue is still useful — report it separately as
`jobs[0].started_at − created_at`.

### Utilisation against a cadence (ρ) — execution, never wall time

When the question is "is this group saturated?", the ratio is
`ρ = median(job.completed_at − job.started_at) / cron_interval`. Queue delay belongs to the **group**, execution
belongs to the **run**; adding them and dividing by the interval overstates load. Measured properly on a 3-hourly
dashboard pipeline: execution median **105 min** (max 120) against a 180-min cron → **ρ = 0.58**, while end-to-end
wall time reached 261 min. The 155-minute gap on that run was a tick *waiting for the group*, not work — a claim of
"ρ ≥ 1, the group is never idle" derived from wall time was wrong for four cycles.

Report the distribution, not one moment:

```
# per completed run, from two calls
queue_min = job.started_at − run.created_at      # group pressure
 exec_min = job.completed_at − job.started_at     # real work
ρ = median(exec_min) / cron_interval
```

A clean split is common and diagnostic: seven of nine runs started within 5.4 min while four waited 89–156 min. Median
ρ below 1 with a tail above 1 means **stable in execution, unstable in queueing** — one slow run pushes the next tick
behind it, and a `queue: max` policy keeps that tick instead of dropping it, so a single bad cycle costs a full
cadence. Cutting the cron in that state is the wrong lever (it has spare headroom); shortening the longest step is
the right one.

**Attribute the execution time to steps before proposing a fix.** The longest single step is usually the lever and it
is rarely degrading: an FTP deploy held **56.9 of 105 min (54 %)** while its own durations across the day were flat
(58.0, 53.8, 58.2, 44.3, 47.5, 56.9, 63.1). "Stable but dominant" and "getting slower" are different findings with
different fixes — upload only changed files, or parallelise the targets, and say that dropping stale ticks instead is
a policy call, because it can leave the published page a full cadence stale.

**An incremental/delta mode is a design gate, not a quick patch.** When the dominant step is a full re-sync
(measured here: a 628 s "Full MySQL sync" inside a 45 min run), the saving looks free and it is not. Before proposing
it: (1) grep the module AND the workflow for an existing `--since` / `--delta` / `--incremental` flag and for a
persisted watermark — if neither exists, the work is a design, and say so instead of shipping a patch; (2) size the
win as a share of the run (`628 s of 3,078 s`) rather than in the abstract; (3) write the guardrails into the
proposal — keep the full mode as the default and the recovery path, require a parity check against a full run before
trusting the delta, and fail loudly when a delta finds zero new rows, because a broken watermark that silently stops
syncing corrupts the canonical store far more cheaply than the minutes it saves. Also read the workflow's own
comments first: they frequently name the deferred phase ("Phase B: delta-only sync is a separate future PR"), which
turns your finding into a documented plan and stops you from re-deriving it.

A self-restarting daemon-like workflow has a signature: consecutive jobs touching end-to-start with zero gap, each
ending exactly at its own `timeout-minutes` because it is killed by design every cycle. That is one slot held
permanently, not a series of runs — and 1 slot of 20 is a permanent 5 % of capacity.

### Per-day cost from a short live window — and why the export's daily mean is not it

A usage export gives runs × minutes over a month, so its daily mean hides the shape. Reconstruct the **current** rate from a
few pages of the run list instead:

```python
done = [r for r in runs if r.get("conclusion")]                 # exclude in-flight
busy = sum((updated(r) - started(r)) for r in done) / 60         # runner-minutes
rate = busy / span_hours * 24 / 60                              # runner-hours/day if the rate holds
```

Measured on one suite: 95 completed runs in 4.9 h, median 11.9 min → **995 runner-minutes = 204 runner-min/h ≈ 81.5
runner-hours/day**, against an export implying ~470 min/day — **10× higher**, because a PR storm, not a defect, was driving
volume. Both numbers were correct about their own window; only one described the day in front of the reader.

- Quote the extrapolation as a *rate with its window and its driver* ("81.5 runner-hours/day if today's PR rate holds"), never
  as a fact about the workflow's cost.
- The corollary for a ranking: a derived priority (a quadrant, a tier, a "review first" order) computed from an export stays
  describing that export. Re-measure the hot rows live before repeating the badge — one row carried **60.73 % failure** while its
  last 95 completed runs had **0 failures**, because the export predated the fixes to that file.
- **Record the live numbers beside the derived one; never add an override field.** A `quadrant_override: Q2` that no builder reads
  is an inert field disguised as a correction — the index still derived Q1, so the "fix" changed nothing but the reader's
  impression. Publish `live_metrics` plus a note naming the window, and say the ranking will lag until the export refreshes.

## 2. Frequency — "how often does it actually fire?"

```python
rs = [x for x in runs if x["event"] == "schedule"]
span_days = (ts(rs[-1]["created_at"]) - ts(rs[0]["created_at"])) / 86400
rate = len(rs) / span_days
```

Sample 100 runs and state sample size and span (a >100/day workflow saturates the page). Sanity-check against the
cron: within a few percent means healthy, measured *higher* means duplicate triggers. The gap histogram is the tell —
several gaps under 60 s between *successful* runs is double firing, not retry (retries share a run id).

### A workflow can have several crons, and they add up

`on.schedule` is a list, and **each entry is an independent trigger that produces its own run**. A file carrying
`6-59/10 * * * *`, `28 */3 * * *` and `29 * * * *` fires 144 + 8 + 24 = **176 times a day** — not 144, and not 3.
Compute frequency by expanding every entry (`,`, `a-b`, `*/n`, `a-b/n`, day-of-week ÷ 7) and summing, then compare
that to the measured rate. Derive the figure from the cron, not from run counts: counts include push, dispatch and
retries, and they go stale the moment anyone edits the schedule above you (a workflow quoted at 96/day measured
4.3/day because two crons had already been cut).

**Multiple crons are usually a scheduler multiplexer, not drift.** Before deleting a redundant-looking schedule, grep
the file for the router:

```bash
grep -n 'event.schedule' .github/workflows/<wf>.yml
```

Workflows commonly branch on the cron string — `if: github.event.schedule == '29 * * * *'` guarding only the health
check while `'6-59/10 * * * *'` guards only the scan — so an "extra" cron can be the sole trigger for an entire code
path. Deleting it disables that function while every badge stays green, and the in-file comment ("staggered to avoid
a collision") is the author telling you it is deliberate.

The same reasoning bounds how you read a run's `event:` field: a `push`-event run of a workflow whose current `on:`
block is schedule-only proves the trigger block **changed after that run**. Score such a run against the file at its
head sha, not at `main`, or a removed trigger will look like a live failure.

An export with no dated window gives counts, not rates; converting counts into per-day figures silently understates
the busiest workflow (96/day claimed vs 153.6/day measured).

## 3. Cadence — "can this gate ever be green?"

```
push_cadence_min = span_min / number_of_push_runs
structurally_unable = push_cadence_min < suite_avg_min   # with cancel-in-progress on
```

With cancellation on and a suite longer than the cadence, most runs die before reporting; the survivors that fail
still land on the default branch, so the badge on the default branch is neither green nor meaningful.

- **Before proposing parallelisation, read the suite's own comments for a tried-and-reverted attempt.** Measured: a matrix block
  recorded that `-n auto --dist loadfile` finished in 311 s against 409 s serial **but seven tests failed that pass serially**,
  because one test's fixture mutates a shared strategy blocklist another worker reads. The remedy then is not a CI knob — it is
  making seven tests hermetic (an owner decision about test isolation), and the parallel run is a *measurement of the ceiling*
  to quote, not a change to ship. A suite that assumes a single process fails differently under sharding, not slower.
- **Check whether the cheap lever already landed before building it.** The same matrix block already carried "PR runs use ONE
  leg" from a prior fix, so the single-leg proposal would have been a duplicate PR. Checking a hot workflow's recent commits on
  its own file is one API call and saves the whole patch.

| remedy | keeps branch gated | note |
|---|---|---|
| shard the suite inside the cadence | yes | only option that keeps the gate |
| `pull_request` + one scheduled branch run | no | post-hoc badge; state it honestly |
| `cancel-in-progress: false` alone | no | queue grows monotonically; "cancelled" → "stale" |
| de-flake the tests | no | does nothing to the cancellation rate |

## 4. Two axes, unrelated fixes

| axis | measure | fix |
|---|---|---|
| run noise | runs/day, gap histogram | de-duplicate triggers, widen cron |
| capacity | slots held, occupancy %, queue minutes | take it off the shared queue, shard, cache |

Quoting one number for "most frequent" hides which problem exists: a 153.6 runs/day scanner can cost 1.7 h/day while a
33-run bot holds one of twenty slots permanently.

## 5. Census before optimising

Classify every active workflow by `(auto-triggered?, runs bucket)`:

- auto + ≥10 runs — the only bucket with real cost;
- auto + 0 runs — suspicious; check for job-less fires before believing the zero;
- manual only + 0 runs — zero harm, leave it (and say so, because "never run" looks like dead weight).

Non-scheduled workflows are regularly more than half the estate's minutes; never treat "scheduled" as the whole
population.

## 6. Data-model and paper-control traps

- **An export's `failure_pct` may count `cancelled` as failure, so `wasted = failure_pct × minutes` books concurrency
  loss as defect.** Re-derive the rate from the run list before repeating a cost claim:
  `Counter(x["conclusion"] for x in runs)`. Measured on one 40-run window: 10 failure + 12 cancelled + 17 success —
  **25 % failed by conclusion, 55 % by the export's arithmetic**, against a stored row quoting 60.73 %. The two
  numbers imply opposite fixes (de-flake tests vs. re-scope a gate vs. accept that a 1-2 min commit cadence
  supersedes runs on purpose), so quote the conclusion split and the window with the figure. Cancellation is also
  cheap — mean 4.5 min per cancelled run against 12.5 per success — so even the entire cancelled share was ~54 min
  on an estate total of ~156k, a rounding error rather than "55 % of the waste".
- **A failure rate describes its window, not the tree — decompose it into causes and re-check each against
  current `main` before reporting it as open.** Sample the failing runs, pull the failing node ids
  (`FAILED <file>::<test>`), then ask of each cause: does the test still exist (`def <name>` in the file at
  `main`), and does the latest green run pass it? Measured: 23 failures in the last 100 main runs reduced to
  four causes — two tests already deleted upstream, one family fixed hours earlier, one still defined and
  passing — so the workflow was healthy while its window read 23 %. Identify the modal failing test first: one
  long-lived red test can supply most of a rate, and a rate published without its dominant cause sends the
  reader to fix a defect that no longer exists.
- **Cron collisions must be counted per `(hour, minute)` slot, not per minute and not per hour.** Summing
  `cron.split()[0]` across entries reports "15 workflows start at :41" when they start at :41 of *different hours*;
  summing the hour field reports "31 in hour 06" for the same reason. Both read as a stampede that does not exist,
  and either can be published as a finding before the arithmetic is checked. Count only crons whose minute and hour
  are both literal, key on both, and state how many are `*/N`-shaped (unpinned, therefore not colliding at all):

  ```python
  if p[0].isdigit() and p[1].isdigit():
      slots[(int(p[1]), int(p[0]))].append(workflow)
  ```

  Measured on 341 crons: 196 pinned, worst slot **2** workflows — no de-confliction work left. When collisions are
  already flattened, a "reduce frequency" recommendation has to come from the consumer side (unread outputs), never
  from the cron table.
- `cost.runs` (or any export row count) is **job-based**: a definition that fires and produces no jobs — parse error,
dropped at the queue — reads as 0 runs. Check the run list before calling a workflow dormant.
- A trigger block that looks redundant probably is not. Read the `on:` block at the run's head sha before publishing a
"duplicate trigger" defect; it is often already `branches: [main]` with a path filter whose comment explains the
storm it prevents.
- **A bare trigger key is not an absent key.** `pull_request:` with a null value means every branch with **no** path
filter; a missing `pull_request` key means the workflow never runs on PRs. A classifier that tests
`ob.get(key) is None` collapses both into "absent" and silently converts the worst offenders — the unfiltered ones —
into "no trigger", which inverts the finding. Test membership first (`key in ob`), then read the value.
- **A comment that describes a control is not the control.** A step header saying "fails the build to stop X from
reaching Y" reads like a gate and is worth nothing unless something is wired to it. Grep for `needs:`, for
`workflow_run`, and for a reader of the step's output file before believing it; a job that runs on its own cron
with no downstream consumer cannot block anything, so a RED run is a badge in the UI and the pipeline publishes
anyway. Report the two coherent repairs (wire the dependency — it becomes load-bearing and stays expensive — or
drop the cadence because nothing reads it), never the comment fix alone as a fix.
- **A membership test against an untyped object is a type error that reads as a finding.** `k not in p` is a dict key
test, a substring test on a `str`, and a list test — one expression, three meanings. A check that loads a JSON
artifact without asserting its shape will happily iterate a dict's **keys** and report every required key missing
for every "item". The fingerprint is unmistakable: a required key shows up as present/absent according to the
letters in the item's own name (a key `n` reported missing exactly on the entries whose names lack the letter n).
When a check reports "all keys missing" on every item, suspect the object before the data, then make the summary
state how many items it actually inspected so "no warnings" can never read as "checked and complete".

## 7. Validating a fix when the schedule will not cooperate

Dispatch it (`gh workflow run <wf>.yml --repo O/R --ref main`) and cite the dispatched run id. Dispatch starts in
~0.1 min where the scheduled path can queue 96–155 min behind the same concurrency group, so waiting on cron jitter
is not a validation plan. Still not validated until the run completes and its log shows the new behaviour.

## 8. Narrowing a trigger is a proof, not an optimisation

Adding a `paths:` filter to a gate is safe only when the filter covers every input that can change the verdict.
Prove it in this order:

1. **Name the inputs from the job body.** Read the `run:` block — the globs it greps, the files its script reads.
   The filter must be a superset. A workflow that only lints `*.yml` cannot be affected by a diff touching no YAML.
2. **Mirror an existing filter instead of inventing one.** If `push:` is already filtered, copy its `paths:` into
   `pull_request:` verbatim, negations (`!docs/**`) included — the authors already decided which inputs matter.
3. **Grep the test tree for the workflow's filename** before changing a trigger. Exact-equality assertions that pin
   a guard's trigger block are common; one will fail CI and force a revert. A comment reference is harmless.
4. **Check what a skipped run can block.** `gh api repos/O/R/branches/main/protection` (404 = none) plus the
   rulesets API — with no required status checks, a skipped run cannot gate a merge, which is what makes the
   narrowing low-risk in the first place.
5. **Verify the landing with git, then confirm the effect in later run counts.** Not the web CDN, which lags.

Two rules that outlive the checklist:

- **A gate whose verdict the diff cannot influence must not run per PR.** If the job downloads an external artifact
  and asserts a property of it, every PR pays for an identical verdict. Move it to a schedule or a post-merge run —
  and say plainly that this is a policy change, not a bug fix; the owner decides.
- **Some unfiltered triggers are deliberate.** A guard that catches deletions must see every merge diff, because a
  stale tree deletes files through the merge instead of changing them. Read the trigger's own comment before
  calling it a missing filter.

## 9. Load mix — where the runs actually come from

"Which workflows are most frequent" and "what is the estate spending runs on" are different questions. For the
second, bucket a bounded window by `event`:

```bash
# 2-3 pages of 100 is plenty; count client-side
gh api repos/O/R/actions/runs?per_page=100&page=1..3
# -> bucket by .event; distinct .head_sha; runs_per_commit = runs / distinct_shas
```

**State the window and sample size in the finding.** "300 runs, 12:29-13:14Z, ~405 runs/hour, 49.7 % schedule /
28.3 % pull_request / 17 % push" is a measurement; "45 % is code-triggered" without the window is a claim about
the estate that 44 minutes cannot support.

**Never build the share from `created=<date>` + `total_count`.** Querying `/actions/runs?created=YYYY-MM-DD` with an
`event=` filter returned per-event counts summing to more than twice the unfiltered total (2043 + 1905 + 1536 + …
against 2500) — the endpoints cap or scope differently, so the arithmetic is nonsense before it is a finding. Page
the sample and count what you received.

**Cost per commit is the unit, and the mean hides the shape.** A 300-run sample over 96 distinct commits averaged
3.1 runs per commit, while every commit touching workflow files cost **10-16** — nine guard workflows, each firing
its own run. Report the distribution alongside the mean; an optimisation sized to the mean under-delivers by an
order of magnitude, and "most frequent workflow" will not name the real cost.

**Three plausible examples are not a pattern — count before naming a mechanism.** Three consecutive commits each
showed a `push` run and a `pull_request` run of the same workflow seconds apart, which reads as systematic double
evaluation; over the whole window it was 6 (commit, workflow) pairs, 2 % of runs. In the same pass a hypothesis that
the guard fleet was unfiltered died on inspection: 12 of 14 guards carried tight `paths:` filters that correctly
exclude the hourly data commits. A config-shaped hypothesis needs a config check (read the `on:` block) before it
becomes a recommendation.

**Duplicate commits are a coordination defect that bills in runner starts.** Two agents can land the same change
seconds apart: identical message, identical file effects (`+7/-1`, `+154`, `+80` across the same three paths),
different shas. Detect by grouping commits on (message, per-file addition/deletion signature); each duplicate pays
the full fan-out twice and produces two identical CI evaluations for one change. It is a scheduling defect, not a
workflow defect — but it belongs in the cost report, because it is measured in runs.

**When fan-out dominates, consolidate before trimming cadence.** If one commit starts 9-16 separate workflows, the
lever is one workflow with parallel jobs — every check kept, N runner startups collapsed into one — and not a cron
cut, because the crons are frequently the only thing making the pipeline run at all. Two ownership notes belong in
the finding rather than in an unrequested edit: separate workflows usually mean separate required-check badges, so
consolidation is a merge-policy decision; and `concurrency:` keyed on `${{ github.sha }}` would collapse the
push/PR duplicates, but a cancelled run can read as a failed required check, so the merge policy decides first.
State which lever you are proposing and who owns it instead of silently changing merge behaviour.
