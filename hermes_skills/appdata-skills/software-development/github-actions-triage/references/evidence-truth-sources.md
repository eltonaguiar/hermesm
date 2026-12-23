# Authoritative evidence sources when auditing GHA data

Distilled from a large workflow-corpus session. Three places where the cheap local view
lies and a single API call gives the truth.

## Blob sizes: never measure on a blobless clone

A `--filter=blob:none` worktree does not have the blob contents, so `git ls-tree -r -l`
prints `-` for every size. A parser that casts those to numbers reports every large blob as
0 bytes, and a duplicate-large-blob scan can "prove" zero findings while the API shows 7+
multi-MB blobs. Rule: for real blob sizes use the Git tree API
(`GET /repos/{owner}/{repo}/git/trees/{sha}?recursive=1`, sizes included, with a subtree
fallback when the listing truncates on huge repos) or fetch the blobs. Never trust
`ls-tree -l` bytes from a blobless clone.

## Disabled workflow state: the API is the source of truth

A workflow's enabled/disabled status is `GET /repos/{owner}/{repo}/actions/workflows`
(`state`: `active`, `disabled_manually`, `disabled_inactivity`, `disabled_by_default`).
Do NOT infer disabled status from file naming (`.disabled` suffix) or from a corpus's
category field — those undercount (e.g. 15 `.disabled` files vs 23 API-disabled
workflows). Record the API state per workflow and re-derive counts from it. Also note
GitHub excludes disabled workflows from run feeds, so "no recent run" + `disabled_manually`
is expected, not a coverage hole.

## Post-merge verification: don't trust rc=0

`gh pr merge` exits 0 with no output even when it silently does nothing or the PR is
already merged/closed. Verify the merge actually landed and contains the change:
- `gh pr view N --json state,mergedAt,mergeCommit` → state must be `MERGED` with a
  `mergeCommit.oid`.
- Then re-fetch the touched file at the target branch
  (`GET /repos/{owner}/{repo}/contents/<path>?ref=<branch>` with the raw Accept header)
  and grep for a marker of the change.

## Rebasing orphan/stale PR branches

When a clean PR is conflict-stale because main moved (storm-commit repos):
- `gh api --method POST repos/{owner}/{repo}/pulls/{n}/update-branch` may return 404
  (endpoint not enabled / fork head) — that is an environment signal, not a code bug.
- Before force-updating a branch, check the kanban board for an owning task; if another
  seat owns it, do not push to it. Orphaned PRs (no owning card) are fair game.
- Use `git merge-tree --write-tree --messages <base> <head>` to detect real conflicts
  without a worktree (requires full history; shallow fetches return rc=128). If the
  conflict is a genuine content conflict in shared files, stop — that is an owner
  decision, not a mechanical rebase.
