# GHA Audit — Decision Tables

## Non-Scheduled Workflow Decision Tree

| Trigger | Meaning | Review Code? | Risk If Left Enabled | Action |
|---------|---------|-------------|---------------------|--------|
| schedule | Recurring | Yes — check cron frequency & concurrency | DDoS-like if too frequent; wasted minutes | Optimize cron or disable if unused |
| push / pull_request | Event-driven | Yes — check paths/branches | Runs on every commit; exhausts minutes | Add paths: filters, branch protection |
| workflow_dispatch | Manual only | Optional — only if inputs matter | Zero risk (won't run unless triggered) | Can stay disabled safely |
| release / tag | Release-driven | Yes — check artifact publishing | Runs on tag push; usually intended | Keep if release process active |
| issues / issue_comment | Issue-driven | Yes — check if: conditions | Can spam if poorly guarded | Review if: logic |

One-off signal: workflow_dispatch only + <=2 runs in 30 days -> likely one-off fix; safe to disable (measured: 9 such workflows were all single-purpose ops/deploy probes with 0 minutes consumed while disabled). A single recent manual run does NOT prove a workflow is active — check whether it was a fix-specific dispatch.

## Financial Workflow Value Assessment

| Question | What to Check | Pass -> |
|----------|---------------|---------|
| Trigger | Is cadence justified by market data latency? | keep / reduce frequency |
| Output | Writes to audit page, data source, artifact, or commit back? | identify consumer |
| Downstream | Anything reads output? Pages, API, other workflows? | keep / convert to workflow_dispatch |
| Profitability | Backtesting code? Connected to broker/executor? | validate claim or disable |
| Cost | Job-minutes/month vs value? | optimize or disable |

Consumer-proof rule: a "needs consumer proof" flag is **provisional** — confirm it from the run's own side effects before treating the spend as waste. In the log look for the commit push ("Pushed successfully on attempt 1"), the artifact upload line (with upload ID), or the FTP deploy line; these are the consumers in a repo where the site reads committed JSON. Multiple workflows initially flagged consumer-less (polymarket-signals, signal-engine, etc.) turned out to commit and deploy real outputs — check the side-effect line before adding a disable recommendation. Prioritise the proof by minutes spent (top-cost workflows first), not alphabetically.

## Frequency Optimization

| Frequency | Typical Culprit | Optimization |
|-----------|----------------|--------------|
| Every push | Linting, testing | Add paths: filters |
| Hourly cron | Scraping, market data | Daily or workflow_dispatch |
| Every PR | Full test suite | Fast/slow suites, path filters |
| Large matrix | Node/Python versions | Reduce matrix size |

## Which Run Is Evidence

A verdict is only usable if the run that produced it can actually finish and can be tied to the commit you meant to test.

| Event | Cancellable? | Usable as a verdict? |
|-------|--------------|----------------------|
| `workflow_dispatch` (group keyed on sha) | No — a push cannot cancel it | **Yes — the one to cite** |
| `schedule` (group keyed on sha) | No | Yes, but check how many times it has ever run before calling it a gate |
| `push` | Yes, by the next push | Only if the run concluded; assume most did not |
| `pull_request` | Depends on group + types | Only if the run concluded |
| `workflow_run` (child of another) | Yes, by the next parent completion | Investigate the parent's cadence first |

Counting rule: a conclusion of `cancelled` is not `failure` and not `success`. Drop cancelled runs from any pass-rate you compute, and state the denominator you actually used.

## Where Ground Truth Comes From

Three sources disagree, and only one of them is the branch.

| Source | Proves | Cannot prove |
|--------|--------|--------------|
| `/actions/workflows` entry | the workflow has a run history | that a file exists now — deleting a file leaves the entry and its runs |
| A stored snapshot of `workflow.yml` files | what was true at the capture commit | anything about now; it rots silently |
| `contents/{path}?ref=<branch>` | the bytes on the branch right now | that the workflow ever ran |

- **An entry is not a file.** Deleted workflow files keep their entry and run history; a file retired in place with an empty trigger (`on: {}`) can never run yet still reports `active`. Both count in a denominator and neither is reviewable work — say which of the two you counted.
- **Match filenames from a directory listing, not from a slug.** Workflow `name:` and filename differ in case and suffix (a display name ending in a build codename routinely lives in a file that omits it). A path assembled from the wrong one 404s in a way that reads exactly like "deleted", which is how a phantom finding starts.
- **A snapshot census is a claim about the capture commit.** Before quoting "N workflows lack a timeout" / "M publishers lack concurrency" / "K mask errors with `continue-on-error`", measure the drift between snapshot and branch and state which commit the number describes. A census is a map of **where to look**, never a licence to edit.

```bash
# the file inventory, once
gh api repos/{o}/{r}/contents/.github/workflows?ref=main --jq '.[].name'
# the property, from the branch
gh api repos/{o}/{r}/contents/.github/workflows/{file}?ref=main \
  --jq '.content' | base64 -d | grep -nE 'timeout-minutes|concurrency'
```

## Narrowing a Guard — Checklist

Run all four before removing a trigger path, a file glob, or a `types:` entry from a check:

1. **Read the header comment.** The incident the guard was written for is its spec; if the path you are removing is named there, stop.
2. **Ask whether the trigger even fires.** Count runs by event over the last N. A path glob that looks hot may sit on a trigger that almost never runs (`[skip ci]` data commits), so removing it saves nothing.
3. **Name the replacement coverage.** A different trigger, a downstream parser, or a test that would fail on the same defect — otherwise you have removed a control, not moved it.
4. **Write the measurement into the file.** State the run count and the reasoning next to the change so the next reader does not re-litigate it; if the change is wrong, revert it and say why in the commit.

## Is the Gate Reachable? — Recipe

A guard can be present, correct, and wired into the right step and still never execute. Test reachability
before you trust a green run, and before you write a new guard.

| Symptom in the run | What it means |
|---|---|
| Step passed, artifact unchanged, **no** `::error` annotation | either the guard was skipped (flag defaulted to pass) or an upstream gate silently excluded the artifact |
| Log prints the guard's *skip* branch message (e.g. "blocked from this commit") while the run is green | the condition guarding the check was false, so the check never ran |
| Flag is written to `$GITHUB_OUTPUT` inside an `if` but initialised outside it | any skipped path inherits the initial value — the classic false pass |
| Guard runs and fails, yet the run is green | the verdict step consumes a *different* flag than the one the guard sets |

Steps:

1. Read the gate step and find three things: where the flag is initialised, the condition that runs the
   check, and the verdict step that consumes the flag. The defect is almost always the ordering of the
   first and second.
2. Grep the run log for the guard's *skip* branch text. If that string appears at runtime while the run
   concluded success, reachability is broken — the check did not run.
3. Replay the verdict's conditions in bash with the inputs the run actually had. A five-line harness is
   enough and it is the evidence to cite:

```bash
run_verdict() {            # $1=canonical  $2=flag_init
  canonical=$1; regen_ok=$2; freshness_ok=true; window_ok=true
  if [ "$canonical" = "true" ]; then regen_ok=false; fi   # guard would fail here
  [ "$freshness_ok" != true ] && return 1
  [ "$window_ok" != true ] && return 1
  [ "$regen_ok" != true ] && return 1
  return 0
}
run_verdict false true  ; echo "old init -> $?"    # 0 = the bug
run_verdict false false ; echo "new init -> $?"    # 1 = fixed
```

4. Fix by defaulting the flag to failure and setting success only in the passing branch; emit an
   `::error` on the skip path so a non-evaluation can never be quoted later as a clean run.

## Timing, Budgets and Payload

### Which clock answers which question

| Question | Read | Do not read |
|---|---|---|
| Has the job exceeded `timeout-minutes`? | job `started_at` → `completed_at` | `updated_at − run_started_at` (includes concurrency-queue time) |
| Is the run slow against its own history? | median of per-run `updated_at − run_started_at` over ~15 completed runs | one earlier run |
| Is a step stuck or just working? | `jobs[].steps[]` with `in_progress` + done/total | `updated_at` (does not tick while running) |
| Is the run cancelled by its cap? | the cap value vs job elapsed | the word `cancelled` alone |

A run-level duration that includes an hour parked behind a concurrency group makes a short job look
cap-breaking. State which clock produced any "N runs exceeded the cap" figure, or drop the figure.

### Retry-loop ceiling

`MAX_TOTAL_SECONDS`-style budgets are checked **between** attempts. The ceiling is therefore:

```
real_worst_case ≈ budget_if_still_passing + N_retries × (fetch_cap + pull_cap + push_cap)
example: 8 × (120 + 75 + 120) ≈ 42 min   against a declared "480 s budget"
```

Reading the caps out of the script (not guessing them) is a one-liner and it is what distinguishes
"hung" from "losing the race eight times":

```bash
gh api repos/{o}/{r}/contents/.github/scripts/<helper>.sh --jq .content | base64 -d \
  | grep -nE 'TIMEOUT|MAX_TOTAL_SECONDS|MAX_RETRIES|BACKOFF|git (add|push|pull)'
```

If the loop only stages its `"$@"` arguments, then a commit carrying files that were never passed to it
was made by a **different producer** — flag that rather than attributing it to the workflow you are
reading.

### Job ceiling vs step bound

| Situation | Change | Why |
|---|---|---|
| Long run is legitimate and needs to finish | raise job `timeout-minutes` above the measured max **successful** duration | the cap was set under the observed range |
| Job cap kills the run before its verdict step | put `timeout-minutes` on the long *step* | converts `cancelled` into a named red on the next run |
| Step finished its work but never returned | fix the step, not the cap | a higher ceiling just gives a hang more room |

### Billing work *inside* one step

`jobs[].steps[]` cannot see inside a step, and a pipeline that runs 20 sources in one `run:` block bills as
a single opaque number. The log's own timestamps can: every line is prefixed with an ISO instant, so the gap
between a section's header line and the next section's header is that section's cost.

```python
import re, datetime as dt
rows = []
for line in log.splitlines():                      # raw job log text
    m = re.match(r"^(\d{4}-\d\d-\d\dT[\d:]+(?:\.\d+)?Z)\s+(.*)$", line)
    if m: rows.append((dt.datetime.strptime(m.group(1).split(".")[0], "%Y-%m-%dT%H:%M:%S"), m.group(2)))
marks = [(i, t, s) for i, (t, s) in enumerate(rows) if s.strip().startswith("---")]
for k, (i, t, s) in enumerate(marks):              # cost = start -> last line before next header
    end = marks[k + 1][0] if k + 1 < len(marks) else len(rows)
    print(f"{(rows[end - 1][0] - t).total_seconds() / 60:6.2f} min  {s.strip()[:60]}")
```

Pair every section with what it produced, then rank by minutes — the finding is the pair, not the duration:

| Section | Minutes | Output | Reading |
|---|---|---|---|
| source A | 9.68 | 5 rows | expensive but productive |
| **source B** | **6.45** | **0 rows** | pure loss — the one to fix or retire (~155 min/day at hourly) |
| source C | 1.18 | 53 rows | best value in the run |
| source D | 1.17 | 0 rows | dead endpoint, self-throttled with 0.8-1.5 s sleeps |

Rules that make the table trustworthy:

- **Boundaries are header-to-next-header**, so the last section's cost runs to the end of the log; say so if
the tail contains shared work (dedupe, filters) rather than that source.
- **Zero output is not zero cost.** A source returning `[]` still spent its HTTP timeouts and retry sleeps, and
  a chain of them is paid serially before the sources behind it get a turn — which is how a step cap silently
  truncates the tail of a pipeline.
- **A stale output file does not prove starvation.** A scraper that runs fine and finds nothing commits nothing,
  so commit age is identical to a dead source. Read the log line for the source (`N picks`, `[ERROR] ...`, or an
  explicit skip) before calling it dead; three of the zeros in the run above were missing-credential errors
  (`*_API_KEY not set`) that had been invoked hourly for ~200 days.
- **Check the secret/flag gate before optimising the source.** Unconditional calls to a source whose key is absent
  are free to gate on presence and say so — that is a one-line fix with no behaviour change for a configured env.

### `cancelled` — three different causes

| Evidence | Cause | Action |
|---|---|---|
| job elapsed ≥ cap | platform timeout | raise or bound as above |
| newer run of the same workflow created just before the cancel | someone/another agent replaced it | name it; do not chase a phantom timeout |
| `concurrency.cancel-in-progress: true` and a newer run in the group | concurrency | expected for checks, never for publishers |

With `cancel-in-progress: false` the concurrency group **cannot** cancel an in-flight run — a newer run
queues — so a cancel under that policy came from outside the workflow.

### Did a cancelled deploy actually ship? (HTTP HEAD, every target)

```python
import urllib.request
for u in targets:                       # every surface the workflow uploads to
    req = urllib.request.Request(u, method="HEAD", headers={"User-Agent": "audit"})
    with urllib.request.urlopen(req, timeout=40) as r:
        print(u, r.headers.get("Content-Length"), r.headers.get("Last-Modified"))
```

Identical `Content-Length` on all targets with `Last-Modified` stamps seconds apart ⇒ the sequential
upload completed; the cancellation happened afterwards. Differing stamps ⇒ the deploy really was
truncated. Either way, the steps that were skipped are the finding: a run that shipped and never ran
`Verify deploy freshness` / `Verify URLs` cannot be distinguished downstream from a verified one.

### Payload sizing before blaming contention

```python
import json, collections
rows = json.load(open(path))["strategies"]
per_field = collections.Counter()
for r in rows:
    for k, v in r.items():
        per_field[k] += len(json.dumps(v))
print(per_field.most_common(8))
print("compact", len(json.dumps(rows)), "pretty", len(json.dumps(rows, indent=2)))
```

What the shape tells you:

| Reading | Meaning | Landing it |
|---|---|---|
| one field is most of the file | duplication — check for the same data already published as a sidecar | needs the generator rewired; contract change |
| `pretty` ≫ `compact` | serialization whitespace | safe iff every reader does `json.load` / `JSON.parse` — name them in the commit |
| per-row size is uniform and large | rows embed per-trade arrays | same as duplication |

### Is a `paths:` filter on a PR trigger safe?

```bash
gh api repos/{o}/{r}/branches/{branch}/protection          # 404 = protection off
group  rulesets                                          # then read each ruleset's rules
gh api repos/{o}/{r}/rulesets/{id} --jq '.rules[].type'   # required_status_checks must be ABSENT
```

A skipped check that is *required* sits at "Expected" and blocks every merge. `deletion` +
`non_fast_forward` only = safe to filter.

## Did the Run Write the Artifact?

The badge cannot answer this; the run's own commit can.

```bash
# the commit the run created, by its own timestamp in the message
gh api "repos/{o}/{r}/commits?since=<run_start>&until=<run_end>" \
  --jq '.[] | select(.commit.message | test("<message stem>")) | .sha'
# then list what it touched
gh api repos/{o}/{r}/commits/<sha> --jq '.files[].filename'
```

An artifact absent from that list while a sibling file in the same directory is present means the write
never happened or was excluded from the commit — report SILENT_FAILURE with the log line that explains
it, and state what the next run must show (the stamp advancing in a commit, or a red run).

## A `publish`/`deploy` step under `if: always()` publishes gate-refused payloads

A failing commit step does not stop an `always()` publish, so the expensive half of the job still runs and
ships a payload the repo never accepted.

| Commit step outcome | `if: always()` deploy | Correct? |
|---|---|---|
| transport failure (push lock, auth, partial clone) | deploys | **yes** — that is why `always()` exists: a stale surface behind a green badge is worse |
| **payload gate refused** (`REFUSING: … refusing to push an unverified payload`) | deploys | **no** — publishes exactly what the gate called unverified |
| success | deploys | yes |

Rules:

- **Read the header comment before touching the condition.** `always()` on a publisher is usually a
documented decision made after a stale-surface incident; reversing it silently re-opens that incident.
- **Distinguish the two failure kinds at the script that already distinguishes them.** Have the refusing
  helper exit a distinct code (e.g. `3`) only for a verification refusal, keep every other non-zero exit
  meaning transport, write `PUBLISH_REFUSED=1` to `$GITHUB_ENV` in the commit step when it sees that code,
  and add `env.PUBLISH_REFUSED != '1'` to the publish condition. The documented intent survives and refused
  payloads stop shipping.
- **Price the defect before editing a shared helper.** The recovery cost is the publish duration (measured:
  **47.5 min** of a 98-min job, spent after a refusal). The blast radius is every workflow that calls the
  helper. Count how many failures of that workflow actually take the refusal path (measured: 1 of 4 sampled)
  — if it is rare, this is a correctness fix that needs its own validation run, not the throughput fix.
- **Do not "fix" it by making the commit step non-fatal.** `continue-on-error` on the commit turns a refused
  push into a green run that published unverified data, which is the failure the gate exists to prevent.
