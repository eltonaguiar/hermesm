# PR/open-merge checks without REST quota (git protocol fallback)

When the per-user REST quota is exhausted, `gh run list`, `gh api` and `gh pr list` all return
HTTP 403 `API rate limit exceeded for user ID …`. All three draw from the same quota, so a busy
audit can 403 mid-task. The git protocol is NOT counted against the REST budget — use it to answer
PR-state questions with zero REST calls.

## Which questions this answers

- "Is PR #N merged?"
- "Which PR heads are still open / unmerged?"
- "Which branch does PR #N's head belong to?"

## Recipe

```bash
# 1. PR number -> head sha (refs/pull/*/head exists for EVERY PR ever opened, open + closed)
git ls-remote origin 'refs/pull/*/head'

# 2. merged vs unmerged (works per head sha)
git merge-base --is-ancestor <head-sha> origin/main && echo merged || echo unmerged

# 3. resolve a head sha back to its branch (when you need the branch name)
git ls-remote origin 'refs/heads/*' | grep <head-sha>
```

## Caveats

- `refs/pull/*/head` includes closed/merged PRs too — always pair with `merge-base --is-ancestor`
  against `origin/main` to classify open vs merged.
- `git merge-base --is-ancestor` needs object availability: a full clone is fine; a blobless/partial
  clone may trigger lazy fetches (network, but NOT REST quota).
- Output format of `ls-remote` is `<sha>\t<ref>`, e.g. `abc123…	refs/pull/1665/head`.
- Verify PRs this way before re-running any REST call that just 403'd — the quota has an hourly
  reset, not per-call relief.
