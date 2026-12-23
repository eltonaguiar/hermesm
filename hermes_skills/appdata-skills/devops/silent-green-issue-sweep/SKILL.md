---
name: silent-green-issue-sweep
description: "Use when sweeping a repo's open issues: verify, fix, close."
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [github, issues, ci, triage]
    category: devops
---

# Sweeping a repo's open issues (fix / close / dispatch)

## When to Use
A user dumps N open issues + PRs on one repo and wants them analysed, fixed and pruned.

## Rules that keep it honest
1. **Re-fetch state first, then again as you go.** Issue/PR counts change mid-sweep (3 competing PRs for one issue appeared within an hour). `gh api repos/<o>/<r>/issues?state=open&per_page=50` returns PRs too - filter entries with a `pull_request` key.
2. **Never merge or close without evidence.** Close an issue only when a run proves the fix (e.g. log line `inserted 6 row(s)`), and quote that evidence in the closing comment. PRs: merge only when checks pass AND mergeable; post a triage comment otherwise. A repo may have GitHub auto-merge disabled (`Auto merge is not allowed for this repository`) - merge directly instead of passing `--auto`. `mergeStateStatus` `DIRTY`/`CONFLICTING` means rebase before merging.
3. **Verify the defect against origin/main before believing the issue body.** Local checkout lags; read `origin/main`.
4. **Assume another agent is fixing the same issue concurrently.** Before writing a fix, read `git show origin/main:<path>` and re-check the issue state; after it lands, confirm with `git log --oneline origin/main -- <path>`. If your branch shows no diff against `origin/main` (the fix already landed), close your PR as superseded instead of merging - a redundant PR burns CI and a merge slot. Multiple agents on one repo routinely fix the same issue within the same hour.
5. **Distinguish PR-caused vs pre-existing CI failures.** Reproduce the failing test in a worktree whose tracked files are identical to origin/main. If it fails there too, it is pre-existing - say so on the PR with the test name and assertion, and recommend landing anyway only if the PR is unrelated.
6. **Read the failing shard, not the aggregate job.** A coverage/ratchet job that fails because 'a test shard did not pass' is downstream noise; the shard log has the real `FAILED tests/...` line.
7. **One small branch+PR per issue** with `Closes #N`; never push to main; never force-push.
8. **A green "reliability test" can be fail-open — read the probe's own per-source verdict, not the conclusion.** A healthcheck that exits 0 on `any(source ok)` stays green while the primary sources return 0 rows. When a workflow's purpose is probing (healthcheck / reliability test), fetch the log of the newest green run (`gh run view <id> --log`) and grep for `FAIL`, `ERROR`, `stale`, `0 rows`; also read the health JSON the run committed (`gh api repos/<o>/<r>/contents/<health>.json?ref=<sha> --jq .content | base64 -d`). Fix both halves: make the probe fail closed (exit 1 listing the failed sources so the workflow's `if: failure()` alert step fires) and fix the underlying check. One recurring mechanism: an OHLCV freshness check that compares the candle OPEN timestamp against a fixed 15-minute limit calls 1h data stale from minute 16 of every hour, and compares UTC-naive ccxt timestamps against local `datetime.now()` — use "interval + grace" and compare naive timestamps in UTC. Prove the new tests catch it by running them against the unmodified files first (must fail) and then against the fix (must pass).

## Dispatching agents on it
- Split by theme (silent-green, auth/masked, discarded-output, bad-input, ops), one group per agent, each with explicit issue numbers and the report format `#N FIXED -> #PR | BLOCKED(reason) | CLOSED(reason)`.
- **Spread across different model routes.** A single saturated free pool returns `HTTP 429 ... keys are paused` and kills every child on the same route; distinct routes survive.
- When the pool is exhausted, do the triage yourself instead of re-dispatching into 429s. A free route that imposes a context cap rejects a repo-context-heavy prompt with `HTTP 400 ... over the free limit ... tokens`; route those tasks to a big-context model, not another cheap route.
- A child's `completed` report is a self-report: before closing anything on its say-so, inspect the tree it actually touched (`git status`, `git diff`, `git show origin/main:<path>`). A child can claim N fixes while the worktree is clean and main carries none.
- **For a fleet sweep, dispatch one subagent per PR/issue rather than per theme** — each gets its own issue numbers, the report-format contract, and explicit merge authorization when checks are green; this maximizes parallelism on a busy repo. Before writing each goal, substitute every angle-bracket placeholder (e.g. `<workflow file>`) with a real value — the delegate_task dispatcher rejects goals containing unexpanded markers and refuses the whole batch.
- **Verify a CLOSED issue was actually fixed, not just closed:** `stateReason=COMPLETED` only means it closed via a commit/PR. Confirm by finding the cross-referenced PR (timeline `CrossReferencedEvent`) and checking `state=MERGED` plus that its changed files touch the root cause named in the issue body. An issue closed without a merged fix (or closed as a duplicate of a still-open sibling) must be reopened.

## Verifying a CI fix before closing (exact recipe)

When the issue is an auto-filed CI failure and the fix has merged, prove the fix on a real run before closing:

1. **Find the run on main AFTER the merge.** `gh run list --repo O/R --workflow <file> --limit 10 --json databaseId,event,status,conclusion,createdAt,updatedAt,headSha` and pick the first `event=schedule` run created after the merge commit's time.
2. **Prove the run's tree contains the fix.** `gh api repos/O/R/compare/<merge_sha>...<run_head_sha> --jq '{status,ahead_by,behind_by}'` must show `behind_by: 0` and `ahead_by >= 1`; then re-read the fixed file at that exact sha: `gh api "repos/O/R/contents/<path>?ref=<run_head_sha>" --jq .content | base64 -d` and grep for the fix. A green run on a tree without the fix proves nothing.
3. **Read the log, not just the conclusion.** `gh run view <id> --repo O/R --log > <scratch>/run.log`, then grep for the exact failure strings the issue named (e.g. `not uptodate`, `ModuleNotFoundError`) and for the fix step's command. Evidence = `conclusion: success` + 0 hits for the failure strings + the fix step present in the log.
4. **Quote ids and times in the closing comment**: run id, run conclusion + timestamps, head sha, the compare result, grep counts, and the job's start/end. Then `gh issue close <n> --repo O/R --reason completed` and read `state`/`stateReason`/`closedAt` back.
5. **Report non-fatal residual errors as a follow-up, not a blocker.** A successful job can still log fetcher ERROR lines on fallback; name them in the comment but do not keep the issue open for them.

## Shared-clone hazards
- Multiple agents working in one clone race on `.git/worktrees/<wt>/index.lock`. On `index.lock` errors: confirm no git process is mid-operation, delete the stale lock, `git reset` (mixed - keeps the working tree), then `git status` before touching anything.
- After an interrupted worktree checkout, `git checkout -- .` restores files from the index but also reverts YOUR uncommitted edits - re-apply them.
- Push can exceed a 180 s timeout on huge repos; give it 280 s+.
- For a huge repo do not check out the whole tree: `git worktree add --no-checkout --detach <dir> origin/main`, then `git sparse-checkout init --no-cone`, `git sparse-checkout set /file1 /dir/`, `git checkout`. On Windows `git worktree remove` can report Permission denied after unregistering the worktree; finish with `shutil.rmtree` and `git worktree prune`.
- `gh pr create` reads the git state of its cwd: run it inside the repo (a wrong cwd reports hundreds of unrelated uncommitted changes and aborts) and add `--head <branch>`. When the clone sits on a detached HEAD (`git checkout main` on a worktree can detach it), create the branch locally first (`git branch <name>`), then push an explicit refspec `git push origin +<name>:refs/heads/<name>`; `git push origin HEAD:<name>` can populate the remote branch without a local tracking branch.
- A branch pushed from a detached/sparse worktree has **no remote-tracking ref in the main clone**: `git show origin/<branch>:<path>` fails with `fatal: invalid object name`. Run `git fetch origin <branch>` and read `FETCH_HEAD`, or fetch with an explicit refspec (`git fetch origin <branch>:refs/remotes/origin/<branch>`). Same for `git ls-remote origin refs/heads/<branch>` when you only need to confirm the push landed.

## Dependency-conflict class (example)
pandas 3.1.2 requires `numpy>=2.0.2` (py<3.14) / `>=2.3.3` (py>=3.14). Prove a pin fix with `pip install --dry-run -r requirements.txt`: old pins exit 1 with ResolutionImpossible, new pins exit 0. Check PyPI metadata (`https://pypi.org/pypi/<pkg>/<ver>/json`) rather than guessing the floor.
