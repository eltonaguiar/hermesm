# Trigger visibility and cancellation: the two ways a gate is blind without being wrong

A gate can be perfectly correct and still never run on the commits that carry the defects. Two causes, each measurable.

## `paths:` filters - `*` does not cross `/`

In GitHub Actions path filters, a bare `*.json` matches only repo-root files. `a/b/c.json` never triggers it. This is not
rare: a corpus repo whose busiest directory was `CLAIMS/` had no `CLAIMS` pattern at all, and nested data under
`eltonaguiar/<repo>/CLAIMS/**` was invisible to every push.

```yaml
paths:
  - '*.json'      # root only - nested files invisible
  - '**/*.json'   # crosses directories - what you almost always want
```

**Enumerating subdirectories is how the hole appears.** Each pattern added is a claim about where content lives, and the
next directory (a new peer work area, a `CLAIMS/`-style queue) is not in the list. Prefer covering the tree plus root
artefacts:

```yaml
paths:
  - 'INDEX.json'
  - 'corpus/**'        # everything under the tree, however nested
  - 'data/**'
  - 'tools/**'
  - '*.md'
  - '*.MD'             # extension case is literal; '*.md' does not match 'X.MD'
  - '.github/workflows/validate-corpus.yml'
```

## Measure coverage instead of reading the YAML

Do not eyeball the filter. Compute it: take the last N commits with their changed files, apply the same dialect
(`**/` spans directories, `*` is `[^/]*` trailing `.*`, `!` negates), and report the share of commits that match nothing.

```python
def glob_to_regex(p):
    neg = p.startswith("!");  p = p.lstrip("!") if neg else p
    out, i = "", 0
    while i < len(p):
        if p.startswith("**/", i): out += "(?:.*/)?"; i += 3
        elif p.startswith("**", i): out += ".*"; i += 2
        elif p[i] == "*": out += "[^/]*"; i += 1
        else: out += re.escape(p[i]); i += 1
    return neg, re.compile("^" + out + "$")
```

Ship this as a gate (`check_trigger_coverage.py --check`, threshold ~10% blind on a 25+ commit sample, with a `--self-test`
proving a root-only glob is not treated as recursive). Measured on a real repo: 57.3% of 651 commits started no
validation; after covering the tree, 0.0%.

## A filter that matches NO file is not narrow, it is dead

Narrowness (a root-only `*.json`) is one failure shape; total non-match is another, and cheaper to prove. Screen every
positive pattern in `paths:` and `paths-ignore:` under **every** trigger against the tree at `origin/main`.

Three causes seen in the wild:

- **The artifact is gitignored.** A push diff only contains tracked files, so `paths: [audit_dashboard/data/dashboard_data.json]`
  can never match. Confirm with `.gitignore` **and** a contents-API 404 before believing the trigger exists.
- **The file was renamed.** `battle_test.yml` became `battle_test.yml.retired`; `x-ROOCODE.yml` moved to
  `disabled/x-ROOCODE.yml.disabled`. The pattern still names the old path.
- **The pattern's shape never existed.** `tools/foo_registry*.py` when the tooling lives at `tools/foo/h0*.py` — a guard
  whose whole purpose is to run when its tooling changes, silently not running.

`fnmatch` has no `**` semantics (it demands a literal `**` segment) and treats `!pattern` as a path — write the matcher
from the snippet above, skip negations, and read the tree from a fresh fetch or the contents API, never a working tree.
A stale clone invents "missing file" findings that look exactly like the real defect.

Ship it as a ratchet: allowlist each dead row with its named fix in the reason, fail on **any** row that is not
allowlisted, and ratchet the allowlist size rather than a count ceiling.

## Widening is not always the fix — read the comment above the trigger

Identical `push` and `pull_request` `paths` mean every PR pays for the check twice. That is measurable: count the
workflow's push runs by `head_branch` and compare `main` against the rest.

Scoping `push` to `main` is the tempting fix and sometimes the wrong one. A `branches: ['**']` may be a **deliberate**
widening, with the reason written in a comment above it — typically that a prefix allow-list cannot cover every
`fix/*` and `claude/*` branch, and that the gate had already missed a conflicted merge on one of them where every
workflow died at YAML parse time with zero jobs. Narrowing it silently re-blinds the gate to exactly that class.

When the runs really must be reclaimed, the cheaper direction is usually the opposite: keep the wide `push` leg and drop
the `pull_request` leg, since a same-repo PR already surfaces the branch-push checks. State the cost — a fork PR never
fires `push`, so the trade breaks for forks. Name the measurement, name the trade, leave the decision to the owner.

## Quote the trigger split before proposing a frequency cut

Page `/repos/O/R/actions/runs?created=>=<24h ago>` and bucket by `event` before touching any cron. `schedule` is often
**less than half** the wall-clock; `push` + `pull_request` can equal it, and both vanish from view if you only read
`on: schedule:` lines. Stop at the page cap and report "at least N runs" — never the fetched count as the total. Bucket
minutes by `(workflow, event)`; the largest single line is usually one test suite on `pull_request`, not any cron.

## A file registered as a workflow but unstartable

Zero jobs **and** `completed` says the run never executed. If its `name` equals its file path, GitHub registered the
workflow and could not start it — a `workflow_call`-only file sitting in `.github/workflows/` can still accrue these on
every push, as red X's that hide real failures.

Before touching it, check whether anything calls it: `git grep 'uses:.*<name>'` under `.github/` — a hit inside the file's
own header comment is an example, not a caller. Renaming it to `<name>.yml.template` removes it from the loader's set
(GitHub loads only `*.yml`/`*.yaml`) while preserving the content for re-enabling.

## `[skip ci]` defeats push triggers entirely

`[skip ci]`, `[ci skip]`, `[no ci]`, `[skip actions]` in the commit message suppress push-triggered workflows. On a repo
whose data commits all carry one, every push-side guard is decorative - nine nested-JSON commits produced zero runs. If
the artefacts that matter are written by `[skip ci]` commits, the guard has to be scheduled, not push-triggered.

## `cancel-in-progress` - the gate that starts and never reports

`cancel-in-progress: true` keyed on ref, in a repo accepting a commit every ~15 seconds, means each new commit kills the
run in flight. Measured: **78 of the last 100 runs cancelled**, 18 failed, 4 succeeded. A gate that is killed 78% of the
time is not a gate.

Fix by event, not by removing cancellation (push runs must stay cancellable or the storm queues hundreds):

```yaml
concurrency:
  group: validator-${{ github.event_name == 'schedule' && format('sched-{0}', github.run_id) || github.ref }}
  cancel-in-progress: ${{ github.event_name != 'schedule' }}
```

Scheduled runs get a unique group, so a push arriving one second later cannot cancel the only run that would have
finished. One daily cron is a report, not a gate; pick an interval that bounds the detection window (30 min is cheap for
a shallow clone + grep).

## `queue: single` cancels a pending dispatch and leaves nothing to read

`cancel-in-progress` governs the RUNNING job. The pending slot is governed by `queue`, whose default is `single`: exactly
one run may wait, and a newer arrival **replaces** it. The replaced run is recorded `cancelled` with no job ever created —
no log, no annotation, no failed step — so the natural but wrong reading is "the deploy is just slow".

Measured: a `workflow_dispatch` queued to ship a page fix was `cancelled` 26 minutes later when an unrelated `schedule`
fire claimed the slot; the run already executing (started ~30 minutes earlier) was untouched and finished green.

- **Never wait on a dispatch without confirming it is still the pending run.** Poll by run id (`pending` → `cancelled`
  is the replacement signature; `cancelled` after a job started is cancellation, not replacement).
- **Compare `head_sha`, not "a run exists".** Whether the replacement costs you anything depends entirely on which commit
  the surviving run carries: if it is a later commit that already contains the fix, nothing was lost — and the in-flight
  run predating the fix is the one that will publish stale output. `git show <sha>:<file>` settles it in one call.
- **Deploy workflows should not sit at `queue: single`** when a dropped pending run loses a publish; `queue: max` queues
them instead. For periodic work prefer the cron and treat dispatch as the exception.

## The invariant

Before trusting any green badge, be able to answer with numbers:

1. **What share of recent commits started this workflow?** (paths + skip-ci)
2. **What share of started runs reached a conclusion?** (concurrency)
3. **What share of conclusions was success because the check passed, rather than because the check could not fail?**
   (gate design; see `gate-posture-audit.md`)

A gate that fails any of the three is measuring the repo's weather, not its correctness.
