# PR check forensics: is this PR red, or is main red under it?

For every red check on an open PR, the only useful verdict is one of three: **the PR's own diff**,
**main is red under it** (the PR is innocent and unblocking it is a main fix), or **stale evidence**
(the check last ran against an older base and will flip on the next push). Anything else is noise
that reviewers re-triage by hand.

## Routes that work when GraphQL is down

- `gh pr list --json statusCheckRollup` silently returns `[]` when the GraphQL endpoint errors
  (HTTP 502). An empty answer is indistinguishable from "zero open PRs" — never report a count
  from one `--json` call. Cross-check with the REST list before concluding anything:
  `gh api repos/{o}/{r}/pulls?state=open&per_page=100`.
- Per-PR check state: `gh api repos/{o}/{r}/commits/{head_sha}/check-runs?per_page=100`, then filter
  `conclusion in (failure, timed_out, cancelled)`. Parse `details_url` (`.../actions/runs/<id>/job/<jid>`) for
  the run id.
- Fastest single-PR view of failing jobs with clickable run URLs: `gh pr checks <n> --repo {o}/{r}`
  (tab-separated `name  fail|pass  duration  url`). Two checks can share a name (e.g. two `guard`
  jobs) — `--log-failed` on the wrong one returns cleanup noise instead of the error.
- `pull_request` list rows have no `changed_files`; use `pulls/{n}` or the list's `changed_files`
  only where present, or the JSON parse throws `KeyError`.

## Classifying a red

1. Pull the failing check's log: `gh run view <run> --log-failed` (see `github-actions-log-access`).
2. Extract test ids: `re.findall(r"FAILED (\S+::\S+)", log)`; if empty, look for `##[error]` and the
   failing step's own output (a non-pytest guard usually reports there).
3. Compare those ids with the current reds on `main` (`gh run list --workflow <w> --branch main`).
   Identical ids ⇒ main-inherited: quote the pair and say the PR's diff is not implicated.
4. Count checks: `no red check` is not `mergeable` — split it into settled (all checks completed) and
   still running, and say which.

## Version skew: base-branch YAML, PR-head script

On `pull_request` events GitHub runs the workflow YAML **from the base branch** but checks out the
**PR head**. So a CLI flag added on main breaks every branch that predates it, with an error that
looks like a code bug but is an argument parse failure:

```
protected_path_guard.py: error: unrecognized arguments: --merge-base <sha>
##[error]Process completed with exit code 2
```

The guard's own self-tests pass in the same job first (`Ran 17 tests ... OK`), which is the tell: the
code is fine, the caller and callee disagree.

Diagnose by byte/flag comparison, not by reading the diff:

- `gh api repos/{o}/{r}/contents/<path>?ref=main` and `?ref=<pr_head_sha>`, base64-decode, and test
  `"--merge-base" in src` plus `len(src)`. A size split across a whole fleet (e.g. 9,406 B on every
  older branch vs 12,374 B on main) is one changed CLI, not N broken PRs.
- Sweep **all** open PR heads the same way: the count is the blast radius. Branches whose guard last
  ran before the flag landed are green on stale evidence and will fail on their next push — say that
  explicitly instead of calling them healthy.
- Fix is per-branch rebase onto main, or make the caller tolerant (probe `--help` for the flag, or
  fetch the script from the base ref instead of the PR head copy). Never delete the non-zero
  "undecidable range" exit: a guard that goes green without checking is worse than a red one.

## Blind gates: red with zero test failures

Read the summary line before believing a red test job. `9958 passed, 0 failed` plus
`Required test coverage of 10% not reached. Total coverage: 8.22%` means nothing broke — a floor was
set above the measured value, and every branch inherits the red. Same shape for dependency bots:
`Dependabot::NotImplemented` with a job definition of `command=recreate, package-manager=github_actions`
is a self-retrying loop (bot comments "trying to update" every 30–90 min), not a broken PR.

Rules that follow:

- Quote the pass/fail counts and the gate's own message together; a red count alone misleads.
- Re-measure before repeating an earlier verdict: floors and pins get fixed by peers within hours, so
  a claim from one run list can be stale by the next check. Re-query the branch, and say plainly when
  a previous finding is now historical.
- Proposed fix must keep the gate honest: lower a floor to the measurement or move it to a
  non-gating job — never widen `--cov` excludes to inflate the percentage.

## A red before any git range work: stale workspace, not merge-base depth

A guard/test check can fail on `can't open file '<repo>/tests/test_x.py'` while the reported cause
is "merge-base resolution on a huge repo". That error comes from the unit-test step, which runs
BEFORE any range logic, so history depth cannot be the cause. Disambiguate with three cheap reads:

- Existence at every relevant ref: `gh api repos/{o}/{r}/contents/<path>?ref=<head|base|main> --jq .sha`.
  The same blob sha at all three refs proves the file is not missing from the tree the runner checked out.
- Sibling runs: `gh run list --workflow <w> --limit 10`. Successes of the same workflow minutes
  apart (often on another PR) rule out a standing infra or depth defect; a `cancelled` run sharing
  the same self-hosted runner around the same minute is a prime suspect for a half-checked-out
  workspace left behind by a job killed mid-checkout.
- Runner liveness before re-running: `gh api repos/{o}/{r}/actions/runners --jq '.runners[] | [.name,.status,.busy]'`.
  All busy means the rerun only stacks in the queue - say "queued", never imply a result.
- **Never rerun a run whose job is still `queued`.** `gh run rerun` supersedes the pending attempt:
  the queued job becomes `cancelled` and the rerun starts a new attempt from the back of the queue.
  Check `gh run view <id> --json status,attempt,jobs` first; rerun only when it is `completed`.
  A busy runner pool is a reason to WAIT, not to rerun.
- **Before blaming a `cancelled` check on a concurrency cascade, read the workflow's
  `concurrency:` block.** A per-PR group with `cancel-in-progress: false` (and `queue: max`) makes a
  workflow-side cancel impossible, so the cancellation came from your own rerun or another actor -
  say that instead of escalating it as an infrastructure defect.

The substantive check can be settled without a runner at all: `compare/{base}...{head}` returns
`merge_base_commit` plus the file list with additions/deletions, which is exactly what a
deletion-under-protected-roots guard evaluates. Report that verdict plus the rerun id, and do not
diagnose the PR's diff from a check whose failing step never looked at the diff.

## Local reproduction, cleanly

- Detached worktree at the exact CI commit: `git fetch origin <branch> --depth 1` then
  `git worktree add --detach <scratch>/wt_<name> origin/<branch>`. Reproducing inside a clone that
  is behind main produces a false green.
- Verify the file really is the CI copy before blaming it: `contents?ref=<sha>` gives length and
  sha256 to compare with the worktree. A 0-byte `content` from the API means the file is too large to
  inline (not empty) — check `size` before drawing conclusions.
- Run one test, with plugin autoload off, when the interpreter's plugin set conflicts
  (`seleniumbase` vs `pytest-playwright`):
  `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest tests/<file>::<test> -q -p no:cacheprovider`.
- Print the failing assertion's data, not just PASS/FAIL: importing the module and calling its audit
  function directly (`audit(measure(registry))`) gives the per-row table that explains *why* the case
  fails, and often reveals a logic dead zone (a branch no input can satisfy) worth reporting as the
  real finding.

## Ship the detector as a gate, not as a paragraph

When the verdict is "N branches carry an older X", the finding decays the moment someone pushes. Turn the
sweep into a checker under `docs/<scope>/check_<thing>.py` with gate exit codes — `0` clean, `1` findings,
`2` configuration error — so a cron or CI step can run it unchanged, and hand off the path and its sha256
together with the evidence JSON.

- **Key the detector on the FEATURE, never on a byte size or a timestamp.** `"--merge-base" in src` keeps
  working after the next edit; a `len(src) == 9406` rule silently stops matching and reports "clean".
- **Prove it keys on the feature with a control run.** Point the checker at a different path whose copies
  also lack the flag and confirm it flags them — copies of a *different* size being flagged is the proof it
  is not hardcoded to one length. A checker that has only ever printed "skew present" is untested.
- **Use the REST API over `urllib` with `GH_TOKEN`/`GITHUB_TOKEN` instead of shelling out to `gh`.** A script
  spawned from an agent kernel can be denied process creation for its own grandchild
  (`PermissionError [WinError 5]`) while `gh` works fine one level up, and the REST form also runs where `gh`
  is not installed. Read the token from the environment; never write it into the file.
- **Quote the exit code and the report body in the hand-off** (`rc 1, open_prs 28, skewed_prs 12`) — "the
  script exists" is not verification of anything.
- **State the fix in the checker's own voice too**, as a `verdict` field: the consumer of a gate wants
  "these PRs fail the guard on their next re-run", not a list of numbers to interpret.
