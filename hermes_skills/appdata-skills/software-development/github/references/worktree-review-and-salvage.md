# Reviewing a worktree and deciding whether it can be deleted

Use when asked to review a (Kilo/agent) worktree and see if it can be removed, or to salvage its uncommitted work. Deliverable: keepers committed and PR'd, regressions excluded, worktree deleted, all verified.

## Procedure (order matters)

1. **Inventory** — `git worktree list`, then for the target:
   - `git -C <wt> branch --show-current`
   - `git log --oneline main..<branch>` — empty means all value lives in uncommitted files, not commits.
   - `git -C <wt> status --short` — the full set to classify.
2. **Classify every dirty file** — keep (safe, additive, paper-only docs/tools) vs discard (regression, hardcoded absolute paths, weakened guards). Read the diffs; newer is not automatically better — a rewrite that removes a guard is a regression even if it looks like progress.
3. **Commit the keepers on the worktree branch**, push, open a PR from it (gh pr create).
4. **Before trusting that PR, check the branch's distance from main:** `git rev-list --count origin/main..origin/<branch>`. If it is hundreds of commits behind, do NOT PR from it — the PR will carry all the stale history and read CONFLICTING. Instead: create a fresh branch off `origin/main` in a NEW temporary worktree, cherry-pick just your commit, and PR from there.
5. **Verify the cherry-picked diff is exactly the intended files** — `git diff --stat origin/main..HEAD | tail` must match what you meant to ship. If it shows thousands of changed lines, the conflict resolution pulled in a stale base; fix before pushing.
6. Delete the worktree only after the valuable content is safely on a branch: `git worktree remove --force <path>`, then confirm with `git worktree list` (0 matches).

## Pitfalls (all measured)

- **A worktree branch with zero extra commits can still be 223 commits behind main.** "No commits not on main" means nothing to add — not that the base is current. Always count `origin/main..origin/<branch>` before opening a PR from it; a fresh PR from a stale branch is a 1.5M-line conflicting monster.
- **A dirty main worktree blocks fresh branches.** `git checkout -b X origin/main` aborts with "Please commit your changes or stash them" when the main checkout is full of unrelated uncommitted files (other agents' leftovers). Use `git worktree add -b <branch> <dir> origin/main` — never disturb the dirty checkout.
- **Never resolve a cherry-pick conflict of a generated/data file by taking `--theirs` wholesale.** The old branch's version replaces main's canonical data (a 47,000-line diff that reverts main's evolution). Keep main's version of data files; carry only the additive changes. For new files, checkout the desired version explicitly, then re-verify the final diffstat.
- **After a botched cherry-pick, reset hard to `origin/main` and re-add only the additive paths** — `git cherry-pick --abort; git reset --hard origin/main; git checkout origin/<src> -- <additive paths>`. Do not try to surgically repair the conflict state.
- **Force-push with `--force-with-lease`** when overwriting a branch that already holds a bad version of the same change (e.g. a previously-pushed wrong content); plain `--force` is fine here only because the branch is yours alone.
- **Verify PR state after opening**: `gh pr view <n> --json state,mergeStateStatus,mergeable` — MERGEABLE + UNSTABLE means CI is still running, not that the PR is bad.

## Worktree hygiene

- `git worktree list` is the source of truth for what exists; it also shows branches and detached HEADs. Remove only what the task asked for.
- A removed worktree's branch still exists on the remote — deleting the worktree does not delete the branch. Offer to delete the remote branch separately if it is now inert.

## Delivering a verified patch when pushing is off-limits

Some tasks ("write the artifact under docs/, do not push") still want a fix that has actually been run, not advice
about a fix. Build it in a detached worktree and hand over the diff:

1. `git worktree add --detach <scratch>/<name> origin/main` — never `git checkout` in a shared clone another agent has
dirty; a detached worktree leaves their branch and their uncommitted files untouched.
2. Edit there, then run the project's own test entrypoint with an **absolute** interpreter and `PYTHONPATH`/
`PYTHONHOME` popped. Prove RED before GREEN: `git checkout -- <path>` restores the pre-fix file, run only the new
cases and record the failure counts, restore the patch and re-run for the green counts. Both numbers go in the
artifact — "20 tests, FAILED (failures=2) before / OK after" is the claim that has value.
3. Save the diff: `git diff -- <paths> > <docs>/<topic>.patch`; quote its byte size and sha256 in the summary.
4. **Prove the saved patch is the change you tested**: `git -C <worktree> apply --check --reverse <patch>` must exit 0
against the patched tree. That only holds when the file reproduces the working tree exactly, so a hand-written patch
or one captured before the last edit fails here — it is the cheap equivalent of re-applying to a clean tree.
5. State the base sha the patch was cut against (`git rev-parse --short HEAD` in the detached worktree), that nothing
was pushed, and that the consumer should `git apply --check` first.

- **A shallow clone cannot answer history questions about other PRs' bases.** When the local clone is shallow, say
"could not re-run against the two real PRs; merge-base is unavailable locally" and substitute a synthetic test that
builds the same divergence in a temp repo. Do not present a history query you could not run as if you had.
- **Editing a tool to fix a gate also means editing its test file in the same patch.** Ship the new cases with the
fix or the next agent re-derives the proof from scratch; name the accept / reject / undecidable trio explicitly so
the reviewer can see the gate still has teeth.
