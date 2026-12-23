# Silent green defects in a workflow estate

Defect classes where every run is green and nothing reports a problem. Each is detectable from the
workflow YAML plus three cheap API reads: the workflow list (names), the repo secret list (names
only), and the last commit date per file. Run this list before writing "CI is healthy".

## 0. Green on a PR head is not green on main

    gh run list --repo R --workflow ci-tests.yml --json databaseId,event,conclusion,headSha,createdAt

Keep only `event == "push"`. A green whose head is a branch commit says nothing about main. Confirm
ancestry with `gh api repos/R/compare/main...<sha>`: `status: behind` with `ahead_by: 0` proves the
commit is an ancestor; `diverged` means it was never merged. A fix sitting on an open PR leaves main
red indefinitely, and every later push pays for another red run. Anchor the red streak on the last
green **push** run, and report hours-red plus failing-push count, not just the latest colour.

To find why a main failure keeps recurring, check whether the fixing commit is reachable from main at
all (`repos/R/commits?path=<test file>&per_page=1` — if the history shows only the pre-fix commit, the
fix never landed).

## 1. Undefined secret resolves to the empty string

`secrets.X` where X is not defined and has no `||` fallback becomes `""` with **no warning and no
failure** — the step runs unauthenticated and stays green.

- Compare against `gh api repos/R/actions/secrets` (names only), plus environment secrets
  (`repos/R/environments/<env>/secrets`); org scope only exists on org accounts.
- Exclude builtins: `GITHUB_TOKEN`.
- Split the findings: **bare** (silent) vs guarded by `||` on the same expression (benign, but often
  decorative — the fallback hardcodes the value into the workflow).
- Report both counts: `(workflow, secret)` pairs *and* distinct secret names. Pairs run ~1.7x larger
  and the two numbers otherwise look like they contradict each other across reports.
- Look for spelling drift: the same provider under 2-3 names, only one of which is defined.

## 2. `workflow_run.workflows` names must resolve

Each name is matched against the target workflow's `name:` field, not its filename. Resolve every
reference against `gh api repos/R/actions/workflows` and report misses: a renamed or deleted upstream
is an **inert trigger**, and such workflows often have `workflow_run` as their only live path, so an
entire deploy can stop firing while its run history still looks busy. Check the event mix of recent
runs (`--json event`) to show the trigger list really is the only path.

## 3. `actions/cache` key containing `github.run_id`

`run_id` is unique per run, so the exact key can never match. Prefix `restore-keys` still work, which
hides the defect — but every run writes a new entry and nothing fingerprints the inputs, so a restored
cache cannot be shown to match the code about to use it. Test for `run_id` **anywhere** in the key,
including appended after a `hashFiles(...)` segment; "does the key contain hashFiles" is the wrong test.

## 4. Literal concurrency group shared across workflows with asymmetric `cancel-in-progress`

Expressions like `${{ github.workflow }}-${{ github.ref }}` are per-workflow and safe. Only literal
names matter. If two workflows share one literal group and disagree on `cancel-in-progress`, one can
kill the other's deploy and never the reverse. Report the asymmetry and the direction of the kill.

## 5. `paths:` entry naming a path that does not exist

Only concrete paths. Skip anything containing `*` or `?` (globs are legitimate) and anything prefixed
`!` (negation). A naive first-segment check flags every glob and manufactures a dozen false findings.

## 6. `generated_at` is not freshness

A generator writes the stamp; a later commit can edit the file without it. Compare, per artifact:

    last commit date   gh api repos/R/commits?path=P&per_page=1
    stamp at HEAD      range-read the first ~64 KB of the raw file and regex "generated_at"

A gap beyond a few minutes means the artifact contains changes its own stamp denies. Do not repair by
editing the stamp — regenerate from the generator, or the bug is recreated. Artifacts with **no** stamp
at all (especially ones a gate trusts) are the worse case. When you gate this, allowlist schema and
config files or the check fails on day one for uninteresting reasons.

## 7. `cancelled` is two different things

Fetch jobs per run.

- **0 jobs** -> cancelled while queued: queue-side reclamation, no runner ever attached. Neither green
  nor red; exclude from both sides of any reliability ratio.
- **jobs with completed steps** -> a real mid-run cancellation, usually `cancel-in-progress` doing what
  it declares for PRs.
- Before blaming capacity: a long-queued run with `pending_deployment: false` is **not** waiting on an
  environment or approval — it is stale and safe to cancel. Watch for runs queued past ~30 min rather
  than trusting the green/red/cancelled trichotomy.
- Capacity arithmetic is worth stating once: runs/hour x mean duration gives job-hours/day, and one
  long-lived bot can hold a large share of a small concurrency ceiling. Do not, however, infer that
  capacity pressure explains *specific* stuck runs — freeing slots while they stay queued refutes it.

## 8. Grep traps that manufacture findings

- Workflow logs echo the script text at the start of each `Run` group. Grepping for `::warning`,
  `##[error]` or `Skipping deploy` matches **source lines**, not emitted annotations. Count real
  annotations (`##[warning]` / `##[error]` in emitted output) or read the job's own probe output.
- Tokenising `git add` picks up shell variables and redirects (`$f`, `$STATE`, `2>/dev/null`, `\`).
  Filter to literal path shapes before comparing writer sets. "N workflows push commits" sounds risky
  and is usually fine: check for path collisions rather than assuming them.
- PyYAML resolves the bare key `on:` to boolean `True`. Use `doc.get("on") or doc.get(True)` or every
  trigger set silently comes back empty.
- An `if:` whose `event_name` literal is undeclared is not automatically dead: `!=` makes the clause
trivially true and `||` may have a live disjunct. Read the operator before reporting a dead branch.

## 9. Masked step failure: green step, `##[error]` in its own log

A `run:` block's exit status is the **last** command's. Without `set -e` (or `shell: bash -eo pipefail`)
an earlier failing command leaves the step green while the runner still emits
`##[error]Process completed with exit code 1.` — so step, job and run all report success, nothing
is red, and no alert fires.

- The jobs API **cannot** detect this class. For a step that exited 1, GitHub reports
  `conclusion: success` **and** `outcome: None`. Never "improve" a detector by switching from the
  log text to step conclusions — it silently returns zero findings forever.
- A structured finding keyed on `step.conclusion == failure && job.conclusion == success` can only
  fire for an explicit `continue-on-error` step the API records as failure, which is not what this
  class produces. Treat any structured detector that has never fired as a **defect, not coverage**: a
  field that reports "0 masked step failures" while the log scan finds several is worse than absent,
  because a reader concludes there are none.
- Detection is the anchored text scan (`^##[error]` after stripping per-line timestamps), and its
  false positives come from **content, not position**: a workflow whose job is to report other runs'
  errors (a failure digest) prints markers it found elsewhere. Discriminate on the line itself — a
  marker ending in a backtick, or prefixed by a reporter's `file:` annotation, is quoted output.
  Position does not help: in genuine cases the marker sits mid-log (e.g. 197/367, 344/422, 674/1296)
  because the workflow keeps executing after the failing command.
- Fix the workflows, not the detector: `set -euo pipefail` where the commands matter, and an explicit
  `cmd || { echo "::warning::cmd failed, continuing: $?"; true; }` where a failure is genuinely
  tolerated. A deliberate continuation must say so in the log; `continue-on-error` says nothing.
- A real exit code can be semantic, not a failure: a health check using 0/1/2 for GREEN/YELLOW/RED
  should map to `::notice`/`::warning`/`::error` and exit 0, letting the verdict step own the gate.
  Forcing exit 0 with `continue-on-error` prints `##[error]` for the informational case.

## 10. Attribute a fix to the run that actually exercised it

Before crediting a workflow change with a run, resolve what the run checked out:

    gh api repos/R/actions/runs/<id> --jq .head_sha
    gh api "repos/R/contents/<changed path>?ref=<head_sha>" --jq .sha   # 404 => not in that tree

A run whose `created_at` is *after* the fix still executes pre-fix code if its `head_sha` predates the
commit — runs started minutes before a merge are the norm on a busy branch. Also expect the **last
green success to predate** the fix and log lines about the *old* strategy (retry counts, backoff
values); quoting those as evidence for the new code is the standard way this goes wrong.

When unmasking a swallowed failure, expect the first honest red to be a **real bug that compiled** —
e.g. an undefined name raising `NameError` at runtime while `py_compile` passes. Do not re-mask it and
do not wrap it in `try/except`; add the missing coverage (a test that imports the module or runs the
entry point with subprocess/network calls stubbed), because "compiles" was doing duty as "works".

## Encoding it as a gate

One script, five checks, exit 1 on findings: `--snapshot <json>` for offline runs (dict of path->text),
`--repo O/R` to fetch. Tag each finding with the workflow's `state` so callers can split active vs
disabled, and emit both pair-level and name-level counts. Baseline the noisy class (undefined secrets)
behind an allowlist so the gate can go green on day one and ratchet down; gate the mechanical classes
immediately.

## Reporting shape

Every finding gets: the measured value, the source you measured it from (endpoint + row count), and the
construction. When a claim is retracted mid-audit, post the retraction in the same thread rather than
editing the earlier comment away — the correction is part of the evidence.

## Dead schedule guard: a branch that can never execute

A step or job guarded on the raw cron string is dead the moment the cron moves:

```yaml
on:
  schedule:
    - cron: '22 6 * * *'        # shifted off minute 0 to dodge top-of-hour congestion
jobs:
  backtest:
    steps:
      - if: github.event.schedule == '0 6 * * *'   # never matches -> always skipped
```

`github.event.schedule` is the literal cron expression, minute included, so a one-minute shift
silently retires the branch. The job reports success, the step reports `skipped`, and no feed
alarms. Detect it by diffing every guard literal in a workflow against that same file's `cron:`
list; treat `contains(github.event.schedule, '…')` as a partial match (it never matched
`1 6 * * 0` when the guard said `'0 6 * * 0'`). Both spellings exist in the wild and a `==`-only
regex misses the shell form `[ "${{ github.event.schedule }}" = "…" ]`.

Do not "fix" it by editing the literal to today's cron — the next shift recreates it. Parse the
firing expression once (minute/hour/dom/month/dow) and branch on `dow`/`hour`; a helper job that
exports those fields via `needs.<job>.outputs.*` also works at job level, where `env` is not
available. Then prove the branch executes: find a scheduled run **before** the fix whose guarded
step is `skipped`, and the next scheduled run of the same cron where the same step succeeds —
quote both run ids.
