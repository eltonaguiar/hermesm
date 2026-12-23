# Mass deletion recovery (stale-index bot commits)

A job whose checkout is older than the files it commits will stage every path created after
that checkout as a **deletion**. The push succeeds, so nothing fails loudly; the damage surfaces
hours later as "workflow not found", "module missing", or a green run that deployed nothing.

## Signature

- Automated author (`[AUTO]`, `[skip ci]`, `github-actions[bot]`), committed seconds after the job started.
- Hundreds of removals in one commit across unrelated trees; additions near zero.
- The deleted paths are newer than the job's checkout — they were never in its index.
- Files the job legitimately wrote are present; everything else that appeared since checkout is gone.

## Detect and scope

```bash
gh api "repos/$R/commits?per_page=50" --jq '.[]|"\(.sha[0:8]) \(.commit.author.date) \(.commit.message|split("\n")[0])"'
git show --stat <sha> | tail -3                              # insertions vs deletions
git show --diff-filter=D --name-only <sha> | wc -l           # pure deletions
git show --diff-filter=D --name-only <sha> | cut -d/ -f1 | sort | uniq -c | sort -rn
```

**Counting only `.github/workflows` understates the damage by an order of magnitude.** Group by
top-level directory first and report the per-directory counts; the workflow list is the part that
shows up as red, not the largest part.

## Establish the last good state

- Use the commit immediately before the deletion on the default branch (`<bad>^`), or the base the
  bot job checked out from. Restoring main's own prior state is repair; importing another agent's
  branch is not, and must not be presented as the same thing.
- For each deleted path, test whether it exists at that revision:
  `git cat-file -e <good>:<path>`.
- Paths created *after* `<good>` cannot be restored from it. Enumerate them and say plainly they
  are unrecoverable from that tree rather than silently dropping them.

## Restore

```bash
<deleted paths> > /tmp/deleted.txt   # from the --diff-filter=D listing
while read -r p; do git cat-file -e "<good>:$p" 2>/dev/null && echo "$p"; done < /tmp/deleted.txt > /tmp/restorable.txt
git checkout <good> -- $(cat /tmp/restorable.txt)
```

- Do it on a real clone. A per-file contents-API loop works but costs one call per path and will
  exhaust the hourly budget past a few hundred files.
- **Never pipe a push through `tail`/`head`.** The pipeline returns the last command's status, so a
  rejected push reports success and the restore silently does not land:
  `git push > push.log 2>&1; echo $?` and read the exit code.
- Verify after the push against `origin/main`, not against the local working tree: re-run the
  deletion list and count what is still missing.

## Verify the repo actually healed

- Dispatch each restored workflow (or wait one cron) and read the conclusion.
- Grep the restored helper modules from the workflows that import them.
- A restored workflow that fails with a bare exit code and no traceback is missing a tool the same
  commit deleted — go back to the per-directory deletion counts.

## Prevent recurrence

In the shared push helper, refuse a staged-deletion burst:

```bash
DELETED=$(git diff --cached --name-only --diff-filter=D | wc -l)
if [ "$DELETED" -gt "${SAFE_PUSH_MAX_DELETIONS:-15}" ] && [ "${SAFE_PUSH_ALLOW_MASS_DELETE:-0}" != "1" ]; then
  echo "::error::refusing to push $DELETED staged deletions (limit ${SAFE_PUSH_MAX_DELETIONS:-15})" >&2
  git diff --cached --name-only --diff-filter=D | head -20 >&2
  exit 3
fi
```

The override keeps deliberate bulk cleanups possible. State the limitation when reporting it: this
protects only callers that use the helper. The auto-committer itself must stop staging deletions —
`git add` its own output paths, never `-A`/`add .` from a checkout older than the repo.
