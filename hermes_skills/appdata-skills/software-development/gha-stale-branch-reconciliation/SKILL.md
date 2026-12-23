---
name: gha-stale-branch-reconciliation
description: "Stale-branch reconciliation + coe-baseline pruning."
version: 1.0.0
author: Hermes Agent
license: MIT
tags: [github-actions, stale-branches, coe-baseline, kanban]
related_skills: [gha-audit, gha-workflow-remediation, kanban-board-ops]
---

# gha-stale-branch-reconciliation

General procedure for reconciling stale fix branches and pruning coefficient-baseline entries in a GitHub Actions workflow repo, following the user's specifications.

## Always-on rules (SKILL.md)

### 1. Never open a PR from a stale branch as-is
- Both the audit-dashboard and stepif-coe branches were stale (branched from old main; main had advanced 100–800+ commits with runtime data-file churn).
- **Rule**: Always re-derive or rebase onto `origin/main` so the PR diff contains only the intended files.
- **Why**: Main has accumulated runtime data-file churn; a stale branch diff would leak spurious changes and fail review.

### 2. Investigate measured runtime before setting timeout-minutes
- The audit-dashboard remeasurement: last 14 runs by job duration = 72.4–111.5 min (max success 110.2, max failure 111.5); file's own recorded worst case 125; set timeout to 145 = 125 + 20 buffer.
- **Rule**: Set `timeout-minutes` to `measured_runtime + 20 min buffer`, NOT a hardcoded value.
- **Why**: Blindly setting 90 would time out; the measured runtime + buffer is the user's verified convention.

### 3. Remove `queue: max` first — it serializes dispatches into a backlog
- Root cause of ~7.5h serial dispatch backlog.
- **Rule**: `queue: max` must be removed as the primary fix before any other coe adjustments.
- **Why**: Without this, later coe changes are ineffective because dispatches are serialized.

### 4. Remove masking `continue-on-error: true` flags (fail-loud)
- Review each: only keep a coe if it is a genuinely benign best-effort/notify step.
- **Rule**: Fail-loud on real failures; do not mask them.
- **Why**: Masked failures (e.g., the Hyro ML optimizer whose `coe:true` nullified its own exit-1 dep probe) cause silent data loss and inflated baseline pins.

### 5. Verify yaml.safe_load + actionlint rc=0; diff must contain ONLY intended files
- `git diff --stat origin/main` = ONLY the target workflow file(s), no data-file leak.
- **Rule**: Post-verify before pushing; any data-file incursion blocks the PR.
- **Why**: Prevents runtime-data churn from leaking into workflow diffs.

### 6. Baseline prune must land after its dependency branches merge
- The coe-baseline-prune branch (44 stale entries → 190 silent steps) must land after stepif-coe and audit-dashboard merges, else the ratchet gate fails with new silent steps.
- **Rule**: Open the prune PR as a stacked PR on the already-merged dependency branches.
- **Why**: Main absorbs coe changes from merged PRs; pruning alone leaves stale entries that break the ratchet.

### 7. Parallel worker collision resolution
- Two workers can independently regenerate the same baseline; verify byte-identical hashes before closing one as duplicate.
- **Rule**: When two branches produce identical `--verify` output (rc=0, 190 silent == 190 pinned, 0 new, 0 stale), keep the one already open (PR #1808) and close the other as duplicate with blob-proof.
- **Why**: Avoids merge-order conflicts and redundant PRs.

#### 8. Deletion predicate is containment, not "the PR says merged"
A live branch whose name equals a merged PR's `headRefName` is not a delete candidate: a squash/rebase merge discards the branch's commits, and later commits can land on the branch after the merge. Prove containment with
`gh api repos/{owner}/{repo}/compare/main...<branch>` — one call returns `status`, `ahead_by`, `behind_by` and `files`. Only `ahead_by == 0` with `files == []` and `merge_base_commit.sha == branch tip` proves nothing unique is lost; recovery is then just `git branch <name> <sha>` from main's history.
- **Why**: in a squash-merging repo `ahead_by > 0` is the normal state for a genuinely-merged branch, so this test is sufficient but never necessary. For those, compare the branch's net diff (merge-base..tip) against the squash commit's diff from its parent, using `git patch-id --verbatim` as evidence plus a look at the actual diff. Never compare the branch tree to the merge commit's *parent* — that parent predates the squash and carries unrelated changes.

### 9. Protection is a ruleset question, not a branch-protection question
Query `repos/{owner}/{repo}/rulesets` (and `orgs/{owner}/rulesets`) before calling a repo unprotected. The legacy branch-protection endpoint and `branches?protected=true` can both answer `[]` while an active repository ruleset still blocks deletion and non-fast-forward on the protected ref.

### 10. A peer “purge-safe” list is a hypothesis
Cross-check every name against `compare/main...<branch>` before deleting. “Has a closed or merged PR” plus “tip not newer than PR `updated_at`” still leaves unique files vs main (squash dropped them, or the closed PR never landed). `refs/pull/N/head` is a recovery hint, not containment. Import unique paths (or archive-tag) first; only the SAFE row in the compare table is a delete.

### 11. Conditional delete: lease, or GET-then-DELETE
Prefer `git push --force-with-lease=refs/heads/<name>:<EXPECTED_SHA> origin :refs/heads/<name>`. When `git push` cannot authenticate but `gh api` can: GET `/git/refs/heads/<name>`, abort if `object.sha` ≠ expected, DELETE that ref, GET again and require 404. Re-inventory live `refs/heads` totalCount after the batch.

### 12. Unique one-file families: import before delete
When a family of branches each add one path absent from main (generated logs under a protected tree such as `updates/`), bulk-fetch the files (`contents/<path>?ref=<branch>` raw), land them on a docs PR from current main, merge, then re-compare. Only after `ahead_by==0` and `files==[]` is the ref a SAFE delete. Do not silent-delete unique files because Actions still has the run history — the markdown is a written snapshot.

## Pitfalls (generalizable rules + WHY)
Pitfall: Re‑creating the audit-dashboard fix on the old stale branch (fix/audit-dashboard-20261209). That branch was a dead snapshot (0 unique commits); the fix was lost. **Always re‑base off `origin/main`**.

Pitfall: Spreadsheet column drift — when copying data between Google Sheet and local CSV, always verify the header row (row 1) and first data row (row 2) match before and after transfer. The Google Sheet column order (A–R) must match the local CSV column order exactly; a single column shift (e.g., Assignee ending up in row 2 instead of row 1) causes downstream assignment failures. Always validate with `read_file` + `json.load` before and after any write.
- **Pitfall**: Setting `timeout-minutes: 90` without measuring runtime. The file's own worst case was 125 min; 90 would time out. **Always measure + buffer**.
- **Pitfall**: Leaving 17 stale baseline entries after #1806/#1807 merged. Main had also absorbed the audit-dashboard coe cleanup (#1806), so the prune grew to 44 deletions. **Always re‑verify against current main**.
- **Pitfall**: Opening a stacked PR on a stepif-coe branch that was already merged to main. Check `git ls-remote --heads origin fix/stepif-coe-20261209` — if the branch no longer exists, rebase onto `origin/main` instead.

Pitfall: In a `blob:none` partial clone, `git ls-tree -r -l` hangs (it lazily fetches every blob for its size); use `git ls-tree -r` and take sizes from the working tree or the contents API.

Pitfall: **never compute ahead/behind locally without checking `git rev-parse --is-shallow-repository` first.** In a shallow clone `git rev-list --count origin/main..<branch>` returns a number that describes only the fetched window, and it can block for minutes fetching missing objects. Use the `compare` API for the counts; reserve local git for what it is actually good at in a partial clone (ref listing, tip dates, `ls-tree`).

Pitfall: **`git for-each-ref --merged origin/main` is the same trap and worse, because it returns an empty list that reads as a FINDING.** In a shallow partial clone (one fleet checkout carried 451 commits of ~371k) it reported **zero** merged branches out of 502 remote refs — a reader concludes "nothing is merged, nothing is safe to delete", when in fact ancestry simply cannot be walked past the shallow boundary. It also contradicts `compare/main...<branch>` answers taken from the API in the same session, so the two disagree silently. Before publishing ANY merged/unmerged or delete-safe verdict, assert `git rev-parse --is-shallow-repository` is `false`; if it is `true`, either `git fetch --unshallow` first or take containment from the compare API and say which source the verdict came from. A number that is wrong looks like a number; an empty list looks like an answer.

Pitfall: a `compare` call that 404s with **"No common ancestor between main and <branch>"** is a KEEP signal, not an error to skip. Those refs hold an unrelated root history (rescue/backup branches) that main cannot reproduce, so they cannot be rebuilt from main at all. Count them separately, never delete them, and say so in the report.

Pitfall: **a PR head branch can already be deleted while the PR shows MERGED.** Check `gh pr view <n> --json state,mergedAt,headRefName` before pushing a follow-up commit — recreating the ref yourself (`POST /git/refs`, because `PATCH` answers `422 Reference does not exist`) leaves an orphan branch behind. If the fix still matters after the merge, open a fresh branch off `main` instead of resurrecting the merged PR's ref.

Pitfall: before deleting any ref, audit **named dependencies**: scan the workflow tree for `ref: <branch>`, `uses: owner/repo@<branch>`, `branches:` filters and `workflow_dispatch` targets. A deleted ref breaks `checkout`, dispatch and deploy steps even when every commit is already merged. Also delete conditionally — `git push --force-with-lease=refs/heads/<name>:<EXPECTED_SHA> origin :refs/heads/<name>` — so a tip that moved since the inventory aborts the delete instead of discarding new work.

See `references/branch-enumeration-classification.md` for the full branch-purge and cross-branch duplication-scan procedure.

## references/ (topical depth — only needed sometimes)

### Baseline regeneration recipe (inline)
Procedure for regenerating `docs/silent_continue_on_error_baseline.json`:
1. `python tools/silent_continue_on_error.py --verify --baseline docs/silent_continue_on_error_baseline.json` → note stale entries printed.
2. Delete the reported stale entries (never hand-edit indices).
3. Re-run `--verify` until it prints zero stale and zero new, with `190 silent == 190 pinned, baseline 190`.
4. Open a PR to main; diff = that ONE JSON file.

### Merge-order dependency table (inline)
Decision table for prune-branch merge order:
| Dependency branch status | Prune action | Rationale |
|---|---|---|
| Not merged | PR must land after dependency merge | Main absorbs coe changes; ratchet fails if prune merges in isolation |
| Already merged to main | PR can land independently | Dependency changes already on main; prune only removes stale pins |
| Merged but branch still on remote | Rebase prune onto main, then land | Avoids orphaned branch; merge-order already satisfied |

### Parallel-worker collision (inline)
When two workers independently regenerate the same baseline:
- Run `python tools/silent_continue_on_error.py --verify --baseline docs/silent_continue_on_error_baseline.json` on both.
- Compare blob hashes of the JSON file.
- If identical: close the newer PR as duplicate, keep the earlier open PR, include blob-proof in closing comment.
- If different: investigate which is correct; do not merge both.

### `references/branch-enumeration-classification.md`
Full remote-branch inventory + safe-delete classification: paginated `gh api /branches` and `/pulls?state=all` loops, `merged_at` (not `merged`) as the merged signal, open-PR keep set, `json.loads` on raw array (never line-split JSON). Use before any deletion script.

## Workflow summary (run-through)
1. `git fetch origin main; git checkout -b fix/audit-dashboard-redo-20261209 origin/main`
2. Measure actual audit-dashboard run durations (GHACTIONS tracker or GitHub API). Set `timeout-minutes = measured_runtime + 20`.
3. Remove `queue: max` (primary fix for serial backlog).
4. Review and remove masking `continue-on-error: true` flags (fail-loud).
5. `yaml.safe_load` clean; `actionlint` rc=0; `git diff --stat origin/main` = ONLY audit-dashboard.yml.
6. Push branch, open PR to main (clean 1-file diff).
7. `git fetch origin main fix/stepif-coe-20261209`; verify branch still exists on remote.
8. If stepif-coe branch exists: `git checkout -b rebase-stepif origin/fix/stepif-coe-20261209 && git rebase origin/main`. Resolve conflicts by re-applying intended coe removals onto main's current version.
9. If stepif-coe branch no longer exists (already merged): rebase prune onto `origin/main`.
10. Run `python tools/silent_continue_on_error.py --verify --baseline docs/silent_continue_on_error_baseline.json`. Remove stale entries until rc=0 with `190 silent == 190 pinned, 0 new, 0 stale`.
11. Open PR: stacked on already-merged dependency branches. Title states explicit merge order.
12. Both PRs green, post-merge workflow-lint on main succeeds.

[SKILL_PRUNED: reload with skill_view(...)] markers appeared in the input; reload affected skills before use.