# One cause, many red workflows

A red board is a symptom list, not a problem list. Counting distinct workflow names as distinct problems
multiplies one broken input into four tickets.

## Correlate before you count

1. Group the failing runs by name AND by time (`gh run list --json databaseId,name,conclusion,createdAt,event`).
   Two workflows that go red within the same few minutes are usually one event.
2. Read the failing step of the newest run per workflow (`gh run view <id> --log-failed`). Well-built workflows print
   their own diagnosis. A message like "dispatch contract broken: client_payload.source_commit is missing or empty"
   is the whole root cause — the workflow is telling you the sender is at fault, in another repository.
3. Look for the pairs that share a cause: a mirror-sync job reporting `dispatch_failed` and a watchdog reporting
   `dispatch_absent` are the same defect seen from two angles. Fix one and both go green.
4. Distinguish cause classes before fixing anything:
   * **Upstream contract** (a payload field missing, an expired token in the SENDING repo) — needs a secret rotation
     or a change in a repo you may not have cloned. Schedule it; it cannot be fixed from here in one commit.
   * **Stale generated artifact** (a test asserting that a published page is at least as fresh as its input) —
     deterministic and local: regenerate with the repo's own builder, then commit the output. Never relax the
     assertion to match the stale artifact; the assertion is the thing that caught it.

## A meta-gate's red is usually an upstream shard's red

* **Read the meta-gate's own log before trusting its name.** A `coverage ratchet (gating)` job commonly fails with
  `a test shard did not pass (failure); no coverage verdict is possible` - the check name says coverage, the cause is
  one failing test in one shard. Chase the shard, not the coverage number. The same shape applies to any
  aggregate job (lint roll-ups, "required checks" gates): its log states which upstream job failed.
* **Check the default branch first.** `gh run list --workflow "<name>" --branch main --limit 3 --json conclusion,headSha,createdAt`.
  If main is red on the same workflow, every PR inherits it and per-branch debugging is wasted work - reproduce once
  on main and fix it there. When several PRs fail the same check, that is the default hypothesis, not a coincidence.
* **Get the real failing test from the shard's job log**, not from the PR diff:
  `gh api /repos/{o}/{r}/actions/jobs/{id}/logs` then grep `FAILED|short test summary`. A test that fails on main fails in
  every branch regardless of what the PR touches, so its presence in a diff is irrelevant.
* **A merged test can be the only specification for a change that never landed.** Before assuming someone removed the
  behaviour, check `git log -S '<symbol>' origin/main -- <file>`: empty history means the entry was never added, so the
  fix is to apply what the test pins, not to relax the test. Cross-check the test's premise against the current data
  export first - a pinned list can be stale and one of its entries may now be positive.
* **Blocking a strategy or source is a production change**: confirm the data still supports it (verdicts, PF), keep the
  test's "keepers must stay open" half green, and say in the PR that it changes live admission.

## Order of work

Fix the deterministic local reds first (regenerate, commit, confirm the run goes green), then the upstream contract
reds. Doing the cross-repo one first leaves you waiting on someone else's repo while easy work sits undone.

## Tooling notes

* `gh` is frequently NOT on PATH inside a git-bash/MSYS terminal even when installed; resolve the absolute executable
  first (`C:\Program Files\GitHub CLI\gh.exe`) and call it by full path rather than concluding gh is missing.
* Filter failures in code, not by eye: `[r for r in runs if r["conclusion"] != "success"]`, then group with
  `collections.Counter` over `(name, conclusion)`. A 40-run window is enough to spot a workflow that fails on every
  push versus one that failed once.
* A repo can be entirely green while a sibling is red — check each repo separately and say which is which; "CI is
  red" without the repo name sends the next reader to the wrong board.
* Workflow rules that need a secret (PAT expiry, `client_payload` shape) cannot be proven fixed locally: the only
  evidence is a later dispatch-sourced run going green. Say "dispatched, not yet verified" until you see that run.
