# False-positive audit signals

Things that read as a finding and are not. Check each of these before an audit conclusion leaves your hands; every one of
them has produced a confident, wrong report.

## A comment that describes a control is not the control

Before you report — or trust — "this gate stops X from shipping", grep for the dependency that would make it true:
a `needs:` edge, a `workflow_run` trigger, or a consumer that reads the artifact. If none exists, the gate is
documentation. A red run is then an advisory badge in the Actions UI and the downstream publishes regardless.

```bash
# who actually depends on it?
grep -rn "workflow_run\|needs:" .github/workflows/ | grep -n "<workflow-name>"
grep -rn "<artifact-filename>" --include=*.py --include=*.js --include=*.yml .
```

Two consequences. First, do not credit the estate with a safety property it does not have. Second, do not silently wire
the gate: making a build fail or skip on a red upstream is a publishing-policy decision, and it belongs to the owner.
Correct the claim (comment) and record the two coherent options — wire it, or stop paying hourly for it — instead of
picking one yourself.

## A membership test against an untyped object reads as a finding

`k not in p` means three different things: dict-key lookup (`p` is a dict), substring search (`p` is a str), element
test (`p` is a list). When `json.load()` returns a dict and the code does `for i, p in enumerate(picks)`, it iterates the
**key names as strings**, and `[k for k in required_keys if k not in p]` becomes a substring test on the key name. The
check then inspects zero records while printing one warning per top-level key.

How to recognise it without reading the code first — the log carries a fingerprint:

- the "missing" set differs per index only in the *short* keys;
- the indices where a short key disappears map exactly onto the key names that contain that letter
  (e.g. `'n'` absent for `generated_at`, present for `threshold`/`top`/`all_scores`);
- the item count equals the number of top-level keys, not the number of records you expect.

Rule: **when a check reports "all keys missing" on every item, suspect the object before the data.** Replay the old
logic against the file as it is on main and diff the output against the archived log — a character-for-character match
proves the mechanism instead of asserting it. Then fix the reader (select the real list, skip and count non-dict
entries) and make the summary state how many records were inspected, so `no warnings` can never be read as
`checked and complete`.

## `failure` with zero jobs is a startup failure

`conclusion=failure`, `jobs: []`, and `created_at == updated_at` (failed in the same second) means the workflow never
started — an invalid/unavailable workflow file at that sha, or an event it could not run. This is not a red run and it
carries no defect evidence: subtract it before quoting failure rates or wasted minutes. A red badge with no job is not
a failure; it is a workflow that did not exist as code at that commit.

**Find the cause in one call — fetch the workflow file at the run's own `head_sha` and parse it.**

```bash
SHA=$(gh api "/repos/<o>/<r>/actions/runs/<id>" --jq .head_sha)
gh api "/repos/<o>/<r>/contents/.github/workflows/<wf>.yml?ref=$SHA" --jq .content \
  | base64 -d > /tmp/wf.yml
python -c "import yaml;yaml.safe_load(open('/tmp/wf.yml'))"   # traceback names the offending line
```

Unresolved merge markers (`<<<<<<< HEAD`) at column 0 are the commonest cause, and they exist only on that branch, so
`main` reads clean while every push to it re-fires the workflow.

**N workflows failing at once with zero jobs is ONE file-level cause, not N defects.** Measured shape: 20 workflows
whose last run was `failure` with no jobs, all sharing a `head_branch`, and all 20 of their files carrying 1–6 conflict
markers at that head. Report it as one finding on one branch, naming how many workflows it covers — listing 20 broken
workflows sends reviewers to 20 files that are fine on `main`.

**A code search for `<<<<<<<` returns the detectors, not the defects.** Repos that guard against markers contain the
literal inside their own scan regexes and `includes()` calls. A genuine marker sits at column 0 of a line in a data or
workflow file; a hit inside a regex string, a comment, or an `echo` guard is a detector. Read every hit instead of
counting them, and confirm `main` is clean before blaming it.

**A marker gate scoped to an allow-list of branch prefixes misses the branches agents push to.** A gate listing
`[main, 'copilot/**', 'codebuff/**']` scans none of a repo's 100+ `fix/*` branches, so a conflicted push there is never
checked. Widen to `branches: ['**']` and let the existing `paths:` filter control volume; prove coverage by pushing a
throwaway probe branch, confirming a run appears against it, then deleting the probe.

## A filtered query's `total_count` is not the size of its result

`status=` filters the run list but **not** the repo-wide `total_count`: `GET /actions/runs?status=in_progress&per_page=1`
reported `total_count: 67` on a repo whose same-filter listing with `per_page=100` held **17** runs. A backlog or
occupancy figure taken from a filtered query's `total_count` invents load in the direction that starts a false incident.
Take the filtered list and `len()` it, and timestamp the reading — a queue is bursty, so one sample is never structural.

## A payload timestamp is not evidence your commit is in the build

`generated_at` in a published payload is when the producer finished writing, not when it started. A producer that
checked out `main` before your commit writes a fresh timestamp from stale code. Confirm inclusion with the run's
`head_sha` and `created_at` against your commit time:

```bash
gh api "/repos/<o>/<r>/actions/workflows/<wf>.yml/runs?per_page=4" \
  --jq '.workflow_runs[]|"\(.id) \(.status) \(.created_at) \(.head_sha[0:9]) \(.event)"' | cat
gh api "/repos/<o>/<r>/commits/<sha>" --jq .commit.committer.date | cat
```

## Read the trigger block before you promise an ETA

Before saying a fix will show up "soon", read `on:` on main: the cron cadence, whether a push trigger exists at all,
and its `paths:` filter. Then measure the real latency from recent runs — tick→start (queue wait) and run duration.
A workflow with only `schedule` + `workflow_dispatch` gives a code change **one attempt per window**, and a 3-hourly
cron plus a 70–125 minute run means up to ~4.5 h before the change can be observed. State that number; do not say
"pending validation" indefinitely when the clock itself is the finding.

## Verify a key before you "fix" it

GitHub's `concurrency` block accepts `group`, `cancel-in-progress`, and `queue` — `queue: max` is real (shipped
2026-05-07; up to 100 pending runs per group; it cannot be combined with `cancel-in-progress: true`, which is a
validation error). So a repo lint that demands `queue: max` is not inventing syntax, and "this key is ignored, remove
it" is a false report. Confirm against the docs before proposing removal of anything the repo's own gates require.

## A check that consumes the resource it checks

A token preflight that calls `GET /repos/{repo}` spends one unit of core REST quota. When the shared token is drained
it answers `403 API rate limit exceeded`, the classifier matches "rate limit", and **every** workflow that pushes
emits a warning — N workflows reporting one exhausted token as N problems.

Fix shape (proven): probe `GET /rate_limit` first — GitHub documents it as not counting against the limit — and when
`resources.core.remaining == 0`, emit a `::notice` and skip the billable call entirely. The token is not in question
there (the repo call would have failed on quota, not auth), and `git push` uses the git protocol, which does not draw
on REST quota. Keep the existing validation for `remaining > 0` so a genuinely bad token still fails fast, and let an
unparseable probe fall through to the old path.

Generalise: **a check that consumes the resource it checks reports the resource's absence as its own failure.**
Probe the free endpoint before the billable one, and say the exhaustion at notice level rather than once per workflow.
