# A red run with zero test failures: the gate, not the tests

When a job is red but the log says `N passed, 0 failed`, the failure is in a *gate* step, not in
the tests. Classify before proposing any test fix — a "fix the failing tests" answer here is wrong
and wastes a PR.

## Procedure

1. `gh run view <id> --repo <owner/repo> --log-failed` and grep for the gate output, not for the
   word `failed`:
   - coverage floor: `grep -E 'Total coverage|Required test coverage|Coverage failure'`.
     `ERROR: Coverage failure: total of 8 is less than fail-under=10` is a blind gate: pytest
     exited 0, coverage.py exited 1.
   - other common gates: `##[error]Process completed with exit code 1.` immediately after a
     passing summary line means the *next* command in the same `run:` block failed.
2. Open the workflow file at the failing step's `run:` block and read the exact flags
   (`--cov-fail-under=`, `--cov=`, custom `exit 1` guards, minimum-file glob guards).
3. Confirm the number is systematically unreachable, not a one-off: fetch one more run of the same
   workflow and compare the measured value. Two runs with the identical percentage is proof that
   the floor, not the code, is the cause.
4. Report the *measured* value next to the *required* value and say how many of the sampled red
   runs share this cause (count them; do not say "many").

## Fix options, in preference order

- Set the floor to the measured value (or move `--cov-fail-under` into a separate non-gating
  coverage job and keep tests gating).
- Never "fix" a coverage floor by adding modules to `--cov` exclusions or removing `--cov` targets:
  that inflates the percentage and removes the signal.

## Self-retrying infra loops (another zero-test-failure shape)

A workflow that fails identically every 30-90 minutes with no code change is usually an infra
retry loop, not a defect. Signature: `Dependabot::NotImplemented` from a Dependabot job whose
logged job definition reads `"command":"recreate"` with `"package-manager":"github_actions"` —
the updater does not implement recreate for that ecosystem, the check reddens the default branch,
and the bot retries the same PR later.

Distinguish self-retry from agent interference before blaming a peer: fetch the PR's comments
(`gh api repos/<o>/<r>/issues/<n>/comments --paginate`) and check the authors and cadence. All
comments from the bot at a fixed interval = self-retry. Comments from a user/agent = someone is
issuing commands.

Recommended handling: stop issuing the retry command, close the stale PRs of that ecosystem and
let the weekly schedule reopen clean ones, then bump SHA pins manually (SHA-pinned actions can't
be recreated by the bot).

## Inherited red: diff the failing set against main before owning it

A red test shard on a PR is not evidence your diff broke anything. Pull `gh run view <id>
--log-failed` for your PR and for the newest run on `main` of the same workflow, extract the
`FAILED tests/...` lines from each, and compare the SETS. Identical sets = inherited red: record
it on the PR with both run ids and move on instead of debugging your change.

- A downstream job (e.g. a coverage ratchet) that fails with `a test shard did not pass` is a
  CONSEQUENCE of the shard failure, not a second defect and not a coverage regression - it says no
  coverage verdict was possible, not that coverage dropped. Read its own message before counting
  two reds.
- Mergeability is a separate axis from red checks: a PR whose only reds are inherited can still be
  merged when `mergeStateStatus` is `UNSTABLE` (non-required checks red or queued); `BLOCKED` is
  the state that actually refuses.
- Before calling a shard red "inherited", make sure you compared the same workflow on both sides:
  a repo can run several test workflows, and a green run of a different one proves nothing.

## Cheap access when the REST quota is exhausted

- The Actions HTML list page still works: `GET https://github.com/<o>/<r>/actions?query=is%3Afailure`
  and regex `/actions/runs/(\d+)` for run ids. Group by branch/workflow via the run page `<title>`
  (`<workflow-or-PR title> · owner/repo`), which is *not* the workflow name for PR-triggered runs —
  say so in the artifact instead of mislabelling it.
- Run pages are React-rendered: the jobs list has `data-ssr="false"` and its `embeddedData` blob
  carries only a `summaryHref`, so scraping job names/steps from HTML returns nothing. Job data
  requires `gh run view <id> --json jobs` (or the REST jobs endpoint); wait for quota instead of
  inventing a parser.
- GitHub's contents API returns an EMPTY `content` field for files above ~1 MB. Check the `size`
  and `encoding` fields before concluding a file is empty, and never hash-compare an empty-body
  response against a local file.
