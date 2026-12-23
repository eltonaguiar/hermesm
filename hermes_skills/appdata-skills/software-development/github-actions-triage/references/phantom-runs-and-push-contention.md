# Phantom runs and push-contention fixes

Two recurring failure mechanisms that look like code defects but are actually workflow-file or
writer-side problems. Diagnose them before touching the job's logic.

## Phantom runs: zero jobs + failure = the workflow file is invalid (or empty)

Signature from the API/UI: `conclusion: failure`, `0 jobs started`, no job log to quote, and the
run's `name` is the raw file path instead of the workflow's `name:`. Three distinct causes, in
the order to check them:

1. **YAML syntax error** — `yaml.safe_load` RAISES with the exact line/col; that error IS the
   diagnosis. Repair and prove with `yaml.safe_load` AND `bash -n` over each extracted `run:`
   block (see `scripts/validate_workflows.py`).
2. **Duplicate top-level key** (`concurrency:`, `permissions:`, a second `env:`, a second
   `on:` key) — `yaml.safe_load` PASSES (last one wins, legal YAML), so the local parse gate
   proves nothing. Count keys before adding a top-level block (`grep -c '^concurrency:'` must
   be 1) and re-count after.
3. **Empty `env:` block containing only comments** — no real `KEY: value` entry. Also valid to
   `yaml.safe_load` (comments are legal), but GitHub rejects the file, so every push to that
   branch spawns a phantom failed run whose graph "cannot be shown". Fix: add a real key, or
   delete the `env:` block entirely. Always check this before blaming a duplicate key when the
   file's `safe_load` passes.

Never spend a run working out which of the three it is. If a run appears with no jobs and the
file parses, grep for both a duplicate top-level key and a comment-only `env:`.

Triggering a fresh verification run is the definitive proof a fix landed: a real job row appears
(no "graph cannot be shown"), and the run proceeds past the previous instant-failure point.

## Push contention: the writer is starving, not the job

On a commit-dense `main` (dozens of `[skip ci]` writers/hour), scheduled workflows whose final
step commits+pushes data routinely die with the helper's budget error:

- `Commit/push budget <N>s exhausted before backoff; aborting`
- `! [rejected] main -> main (fetch first)`
- `Commit results` timing out at the job cap

The job's compute finished; the long tail is failed push attempts. Two distinct fixes, chosen by
which budget is the bottleneck:

- **Helper default budget too small for the contention** (e.g. `safe_commit_push.sh` default
  360s on a busy repo): RAISE the wall-clock budget AND add initial jitter
  (`MAX_TOTAL_SECONDS: "1500"`, `SAFE_COMMIT_INITIAL_JITTER_MAX: "90"`) so attempt-1 is less
  likely to collide with other writers. This is the proven remedy for `360s exhausted` failures;
  apply the identical env block to every scheduled workflow that calls the helper.
- **Retry budget longer than the step cap** (helper `MAX_RETRIES=8` × 90s per-op inside a
  5-min step): do NOT raise the step cap (one hung call then burns the whole job). Give the
  helper a wall-clock deadline under any common cap (`BUDGET_SEC=${SAFE_PUSH_BUDGET_SEC:-270}`,
  exit non-zero once past it).

Both fixes are writer-side; they do not change what the job computes.

## Pushing workflow fixes from a Windows checkout with case-duplicate paths

A repo that tracks both `dir/Foo.md` and `dir/foo.md` (case-only difference) makes the Windows
working tree permanently dirty — `git reset --hard`, `git checkout HEAD --`, and `git stash` all
fail to clear it, which blocks `git pull --rebase` ("you have unstaged changes") and any normal
push. Workarounds that WORK:

- Fresh shallow clone into a new directory, apply only the edited files, commit, push. If the
  duplicate-case file is still dirty there, stage everything (`git add -A`) — but that stages
  unwanted deletions, so prefer the next option.
- Bypass the working tree entirely: `git fetch origin main`, then build the commit with
  `git commit-tree <tree> -p origin/main` (tree from your existing commit, parent = the fetched
  `origin/main`), and `git push origin <newsha>:main`. This lands exactly your commit on the
  latest main with zero working-tree involvement.

Do not delete the case-duplicate file in a scratch clone to "clean" it — that stages a deletion
of a tracked path and risks pushing a removal you did not intend.
