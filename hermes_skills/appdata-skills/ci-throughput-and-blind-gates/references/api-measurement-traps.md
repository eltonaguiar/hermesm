# Counts that lie, and the `gh api` calls that fail on size

Every trap here produced a wrong number or a wrong conclusion in a live audit, not a crash.

## A 0-byte read is not an empty file

`GET /repos/{owner}/{repo}/contents/{path}` returns `content: ""` with `encoding: "none"` for files above
1 MB, while `size` still reports the true value — an internally inconsistent response that reads exactly like
a committed empty file. A 743 KB file in the same call returns base64 and works, which is what makes the
failure look like "these two specific files are empty".

Read large files with `https://raw.githubusercontent.com/{owner}/{repo}/{ref}/{path}` or `/git/blobs/{sha}`.
Symptom to recognise: a comparison against a live copy reports "both files differ" for precisely the biggest
files, and the reported sizes are 0.

## A capped page is not a count

`per_page=100` returns **at most 100** runs. Read as "runs in the last 24h" it reports the cap for any workflow
busier than 100/day — a workflow delivering 151 runs/day showed "98 in 24h", which became a published "~56% of
the cron ask is delivered" claim that had to be retracted. The number was a page size.

Rate = unique runs ÷ the span those runs cover, or paginate until a page comes back short:

```python
ts = set()
for page in (1, 2, 3):
    runs = gh(f".../workflows/{wf}/runs?per_page=100&page={page}&branch=main")
    ts |= {r["created_at"] for r in runs}
    if len(runs) < 100: break
rate_per_day = len(ts) / max(1e-9, (now - min(ts)).days)
```

Re-measured this way the same workflow delivered 156/day (89% of a 176/day ask) and a 20-workflow sample
delivered 97% of its combined ask. That inverts the decision: delivery is near-complete, so cutting a cron
really does cut runs, instead of being swallowed by throttling. Publishing the capped number would have argued
the opposite.

Same shape applies to any per-page listing you divide by time: `commits?per_page=`, `PRs`, log archives.

## `?head_sha=` filtering returns empty for commits that DO have runs

`GET /repos/{o}/{r}/actions/runs?head_sha=<sha>` answered `[]` for two commits whose runs were in the same
endpoint's unfiltered list seconds earlier — verified against both, along with a third control commit whose run
I had just read. A filter that silently returns nothing is indistinguishable from an absence, and absence is
exactly what a "CI never ran for this commit" claim rests on.

Ask per-commit state from the checks endpoint, which is scoped to the sha and unaffected by run volume:

```
gh api /repos/{o}/{r}/commits/<full-sha>/check-runs \
  --jq '[.check_runs[]|.name+":"+(.conclusion//.status)]|join(", ")'
```

It needs the **full 40-hex sha** (an abbreviated one answers `422 No commit found for SHA: <short>`), and
`cancelled` in that output is a verdict of its own — see the skill's cancellation section, and never read it as
"no verdict means green".

## `total_count` ignores the status filter

`/actions/runs?status=in_progress&per_page=1` reported `total_count: 67`; the same filter with `per_page=100`
listed 17 runs. Count the returned rows. Never quote `total_count` as a backlog or concurrency figure.

## "queued" can be an orphan, not a queue

A run can report `status: queued` for days with **zero jobs**, and `POST /actions/runs/{id}/cancel` answers
`409 Cannot cancel a workflow run that has not been queued yet` — GitHub does not consider it queued even
though it reports it as such. The same workflow runs normally in the meantime, so nothing is waiting behind it.

Before treating queued runs as backlog: require jobs to be attached and the age to be plausible. Orphans from
a mass-trigger event stay in the list forever and make any queue metric permanently non-zero and uncancellable.

## `gh api` invocation limits

- `-f content=<base64>` builds one argv string. Large payloads fail with
  `FileNotFoundError: [WinError 206] The filename or extension is too long` — send the JSON body on stdin with
  `gh api <path> --input -` instead.
- Never send a body on a GET: `gh api <path> --input -` without a method returns 404 even though the bare GET
  works. Pass `--input -` only for POST / PATCH / PUT.
- Ref updates race on a storm-commit repo (`Update is not a fast forward`, HTTP 422). Create blobs once (they
  are content-addressed), then loop: re-read the head sha, rebuild the tree from that base, create the commit,
  PATCH the ref; retry on 422. Writing the tree against a base read a minute earlier will lose the race.

## A cron minute-total is an aggregate across 24 hours, not a collision

Summing `cron:` minute fields over every workflow in an estate produces numbers that look like a
stampede and are not one. On a 341-cron estate "15 workflows at minute :41" and "31 in hour 06"
both reduced to **at most 2 workflows starting at the same instant** once hour and minute were
counted together — and only 196 of the 341 crons were pinned to an exact hour+minute at all (the
rest are `*/N` or multi-hour lists).

```python
# exact slots only: both fields numeric
if p[0].isdigit() and p[1].isdigit():
    slots[(int(p[1]), int(p[0]))].append(workflow)
worst = sorted(slots.items(), key=lambda kv: -len(kv[1]))[:5]
```

Report `hour:minute` pairs plus how many crons are pinned at all. If the worst exact slot holds one
or two workflows, de-confliction is done and no schedule-side frequency work remains — the only
lever left is a consumer that does not read the output.

## A failure rate without `head_branch` is not a number

The usage-export failure % mixes PR-head runs with main runs, and the two mean opposite things: a
guard failing on a `fix/*` branch is doing its job, while the same rate on main is a defect. Five
recent failures of a lint guard were all on PR branches catching genuinely invalid YAML; treating
that 15% as flakiness would have produced a fix for a defect that did not exist.

Before calling a high rate flaky or expensive, pull the failing runs and read `head_branch`:

```
gh api "/repos/<o>/<r>/actions/workflows/<wf>.yml/runs?status=failure&per_page=10" \
  --jq '[.workflow_runs[]|{br:.head_branch,at:.created_at}]'
```

All-branch-`fix/*` — true positives, leave it enabled. Mixed, with main failures — a real defect.
The same applies when judging cost: PR-triggered guards scale with PR volume, not with landings.

## One word, three numbers: name the field a count came from

"How many scheduled workflows?" had three defensible answers in ONE index: **341** (`category == "scheduled"`),
**346** (`triggers` contains `schedule`), **349** (`event_type == "schedule"`). A published page carried all three
in different places, each unlabelled, so a reader paid to notice arithmetic would have "found" a contradiction
that was not one `-` and would have missed the one that was.

1. **Publish the predicate, not the label.** `event_type == "schedule"`, never "scheduled". A bare label count is
   not a number, the same way a failure rate without `head_branch` is not one.
2. **When two fields disagree, find out what the gap IS before picking the number.** Here 349 > 346 because three
   rows declared `event_type: schedule` while their stored YAML had the `cron:` commented out `-` a data defect
   masquerading as a definitional nicety. Fixing those rows collapsed 349 -> 346 and left one honest residual
   (346 vs 338: eight rows carry a schedule trigger AND a push/PR primary event).
3. **Fix the rows, then publish the relationship.** "346 carry a schedule trigger, of which 338 are scheduled only,
   the other 8 also fire on push/PR" is one sentence and cannot be misread. A table of 349 / 341 / 8 is the
   failure mode: three numbers, no claim.
4. **Sweep every surface before you change one.** Rewriting the page's "341" to "349" beside a readme that still
   said 341 manufactured a fresh inconsistency in the act of fixing one. Grep the whole corpus for the figure,
   or state the relationship where a reader will meet both surfaces.

## A gate's own failure rate is a measurement, and a quarter is not protection

Before treating a red gate as a finding, measure how often it fails: `last 300 runs = 178 success / 77 failure /
21 cancelled`. A gate that is red a quarter of the time is background noise agents learn to ignore, so the rate
itself is the first thing to report — and the failures cluster by step, which names the cause. Three consecutive
failures on `Page literals` from three different commits were one defect in the gate, not three bad commits;
sorting failures by step name is what made that visible in one query.

## Sanity-bound a computed rate before you publish it

A cron-to-runs parser produced **93,267 runs/day** across an estate of 362 workflows and a per-workflow figure of
`2,304/day` for an expression that means 96 — the day-of-week field had been multiplied in as if `*` meant 24 extra
days. The number was never plausible; it survived because it was reported as a total and never compared to anything.

- **Check a derived total against a magnitude you already know.** A prior independent measurement of the same estate
  put it near 3,600 runs/day, so 93,267 was off by ~25x and the two cannot both be right. Any estate-wide rate that
  implies more runs than the repo has commits, or a per-workflow rate above 1,440, is a bug in the parser.
- **Re-derive one row by hand** before publishing the aggregate: `6-59/10 * * * *` is six minutes per hour x 24 =
  144, plus a `*/3` hour cron (8) plus hourly (24) = 176/day. If the parser disagrees with the hand count on one
  expression, the aggregate is wrong.
- Multipliers are where this hides: day-of-week, month, and step fields each contribute a factor that `*` should not.
  Write the parser to return `(minutes x hours x days)` explicitly and assert `<= 1440` per expression.

## A window of runs is not the current state

Asking for the last 40 runs and counting conclusions produced "10 failures, 2 successes — still red" when the two
newest runs — the ones that mattered — were both green and every failure predated the fix. The list is newest-first and
nobody re-sorted it.

- **Sort by `created_at` descending and read the head** before any claim about present state; a window is a history,
  not a status.
- **Date the fix, then cut the window at it.** Runs created before the merge commit are evidence about the old tree.
  Quote the runs after it, with their `head_sha`.
- If the newest runs are `cancelled`, the honest answer is "no verdict yet" — not the last non-cancelled conclusion from
  an earlier tree.

## A shallow clone answers every path with the boundary commit

`git log -1 -- <path>` in a **shallow** clone returns the shallow-boundary commit for every file whose real change is
below the horizon. That one fact manufactures three confident, wrong claims at once:

| claim from the instrument | what was actually true |
|---|---|
| "243 rows stale, 0 fresh", every file stamped at one identical minute | one boundary timestamp compared against 243 older run dates |
| "a commit touching 53,640 files" | `git show --name-only` on a parentless boundary lists the **whole tree** |
| "the commit's parent has 0 workflows — the tree was emptied and re-added" | `%P` is empty **at** the boundary, so `ls-tree <sha>^` had no tree to read |

Check before any per-path history claim:

```bash
git rev-parse --is-shallow-repository          # true -> stop
git log -1 --format=%P <sha>                   # empty output for a commit believed to have a parent -> boundary hit
```

- Treat a boundary hit as **NULL**, never as a date. A file whose last change is unknown is unknown.
- Refuse to build a "file changed after this run" gate on a shallow clone: it cannot answer, and its answer is
  uniform across all rows.
- The tell is speed. A per-path history lookup costing 0.6 s on a repository believed to hold hundreds of thousands
  of commits is a measurement: the history was 67 commits deep. **Lookups that are too cheap are data.**
- When a per-row comparison comes back identical for every row, suspect the clone before the repository.

## A stored metric block is a window, not a status

A cost/failure/priority block carried in an index drifts the moment the thing it measured is fixed. One row's stored
block (`849 runs / 14,106 min / 60.73% failure`, ranked top priority) predated the fixes to its own workflow; measured
live over the last 95 completed runs it was **0 failures**, with the cost actually *understated* by ~10× because the
window happened to be a PR storm.

- Before acting on a stored ranking, recompute the **top-ranked row** live over a named window and publish both the
  stored and the measured figure, each with its window.
- Say which half of the metric is stale. Here the failure rate was stale and the cost was understated — one blanket
  "stale" label would have been wrong in one direction.
- **Do not add an override field no code reads.** A hand-set `override: Q2` beside a derived `quadrant` is an inert
  field that looks like a correction; if the builder derives the value, the honest move is the measurement in the row's
  notes plus a report, not a second field pretending to be the authority.
- A ranking derived from a stated window is honest. One silently overridden is not.

## Related

When the input was empty or wrongly shaped rather than wrongly counted (absent file read as empty, a dict iterated as a
list, a grep over a heredoc's invocation line, a truncating display slice, a `str.replace` no-op), see
`references/vacuous-passes.md` — the checks that pass because there was nothing to inspect.
