# GitHub Actions push-race fixes

Recurring workflow failures on auto-commit jobs are usually push races, not auth.
Diagnose from the failing job log BEFORE assuming a provider/key problem: a step
that dies ~50ms after the local commit with stderr suppressed, before the push
script ever runs, is a shell-`-e` race kill, not a network failure.

## The brace-group `bash -e` kill (multi-asset-scanner.yml pattern)

A hand-rolled push fallback like:

    git pull --rebase -X theirs origin main 2>/dev/null || {
      git rebase --abort 2>/dev/null
      git checkout --theirs ...
      git pull --no-rebase ... || true
    }
    safe_push.sh

dies under GitHub's `bash -e` because the brace group's intermediate commands can
exit non-zero with nothing to abort: `git rebase --abort` exits 128 when no
rebase is in flight. `bash -e` then kills the step instantly (log shows exit 128
~50ms after the commit, `2>/dev/null` hides it), and `safe_push.sh` never runs.

Fix: do not hand-roll pull/fallback in the workflow. Delegate the rebase+push
to a dedicated `safe_push.sh` (pull --rebase --autostash -X theirs with bounded
retries/backoff), wrapped as `push_ok=true/break` with an explicit `exit 1`
after N failed attempts. Keep the scoped `git add -A -- <data dirs>`. Verify
YAML parses and `bash -n` passes before pushing.

## Contention is a property of the branch, not of the workflow

When several unrelated writers fail with `failed to push some refs` followed by
`Commit/push budget <N>s exhausted before backoff`, stop reviewing one workflow: measure the target
branch's write rate first.

```bash
gh api repos/{o}/{r}/commits?sha=main&per_page=100 \
  --jq '[.[] | .commit.committer.date] | (length as $n | "n=\($n) newest=\(.[0]) oldest=\(.[-1])")'
```

Take the 100 newest commits, keep those inside the window you care about, and compute commits/hour plus
the **median gap between consecutive commits**. Measured on a real repo: 100 commits in 4 h = 25/h,
median gap **17 s**. At that cadence a pull→compute→push writer loses the race most of the time, so
budgets of 300 s, 360 s, 600 s and even 1500 s all exhausted — five distinct workflows, one class.

Count the writers and their overlay mode before proposing anything:

```bash
grep -l safe_commit_push .github/workflows/*.yml | wc -l
grep -l SAFE_COMMIT_INDEX_ONLY .github/workflows/*.yml | wc -l
```

35 writers, 2 using the index-only overlay, on that same branch.

**Check whether the failing step sets any env at all before tuning the numbers.** A commit step written as a bare
`safe_commit_push.sh "<msg>" <files>` inherits the helper's default 360 s whole-tree rebase path; the defect is the
missing `env:` block, not a budget that is 120 s too small. Grep the step for `MAX_TOTAL_SECONDS` and
`SAFE_COMMIT_INDEX_ONLY` — absence of both is the finding, and "raise the budget" is the wrong card.

What helps, in order:

1. **Index-only overlay mode for the failing writers.** It builds a private index over *origin's* tree and
   overlays only the workflow's own paths, so a lost race costs one retry instead of a full rebase of a tree
   that changed while it computed.
2. **Cut the cosmetic commit cadence.** Rank commits by message over the window; the top few bots (status
   snapshots, "update picks", provenance chains) are most of the 25/hour and carry no coordination value.
3. **Keep compute-before-pull ordering** so the race window is a single push, not a rebase loop.

What does not help: raising the budget (it converts a red run into a slower red run) and adding one global
serialize group for all writers (it queues the whole fleet — the commit helper's own header forbids exactly
that). Do not report "the writer workflow is broken" when the branch is simply faster than the writer.

## Prove an index-only fix without pushing anything

Do not ship an `env:` change on the strength of a green YAML parse. Reproduce the step against a local
bare remote with a concurrent writer, so the race is real but no remote is touched:

1. `git init --bare <scratch>/probe.git`; seed it from a tiny repo holding `.github/scripts/safe_commit_push.sh`,
   two data files, and a `main` branch.
2. Push an unrelated commit to the bare from a second clone, so the target branch moves under the step.
3. Run the step's command verbatim with the env the workflow now sets:
   `SAFE_COMMIT_INDEX_ONLY=1 MAX_TOTAL_SECONDS=480 bash .github/scripts/safe_commit_push.sh "<msg>" <files...>`
   (the helper stages the file list itself in this mode — no prior `git add` needed).
4. Require all three, and quote them: the mode is actually exercised (`=== Index-only push attempt 1/8`),
   the push lands (`Pushed <sha> on index-only attempt 1`, `EXIT=0`), and the bare's tree kept every path
   it did not own (`git ls-tree -r --name-only main`) while carrying the new contents.
5. A workflow that already sets `SAFE_COMMIT_INDEX_ONLY=1` and still exhausts its budget is NOT fixed by
   the flag — suspect the fetch side (`GIT_NET_TIMEOUT`, blobless fetch refused) instead of raising the
   budget again.

## Isolate from peers before reproducing

Several agents often share one clone of the repo. `git fetch`/`reset` there can block on another agent's in-flight
`shallow.lock`/`index.lock`, and clearing the lock can kill a sibling's live fetch. Reproduce in your own tree instead:
`gh repo clone <owner>/<repo> <scratch>/ci_main_fresh -- --depth 1 --single-branch --branch main`, one per session.
Before assuming a lock is stale, inspect the owner (`psutil` cmdline + create time) — a `git push origin HEAD:main`
from a sibling worktree means peers are landing commits while you measure, so re-measure counts right before publishing.

## A green scheduled workflow that trades/writes nothing

A workflow can pass every run and do no work at all. Check the *input* before the logic:

1. **Confirm the input is not gitignored.** `git check-ignore -v <path>` and `git ls-files --error-unmatch <path>`
   (rc 1 = untracked). An ignored data file means a fresh checkout never has it, so the script loads nothing, prints a
   warning, returns an empty list and exits 0.
2. **Make absence fatal, not empty.** In the script, raise with a `::error::` annotation instead of returning `[]`; in
   the workflow, add a fetch step that fails loudly — `curl -fsS --retry 3 --retry-delay 5 --max-time 180 <published url> -o <path>`
   plus a short validity check on the document's shape. Do **not** copy the fleet's `curl ... || echo "::warning::"`
   idiom here: for a no-op that is the whole bug, a warning keeps it invisible.
3. **Keep legitimate emptiness green.** A valid payload with zero rows must still exit 0 — the failure being fixed is a
   missing file, not an empty one.
4. **Verify all four states and quote them:** payload absent → non-zero with the annotation; valid-but-empty → 0; the
   fetch step's own `run:` block extracted from the YAML and executed → bytes + item count; URL typo → curl rc 22;
   document without the expected key → validation rc 1.
5. **Then ask whether the filters can ever match.** A green run after the fix is not proof of work: measured, a pick
   trader loaded 18 active picks and passed 0 because it required `score>=70` while the payload's best score anywhere
   was 60 and both crypto picks were SHORT. Report that as a strategy-owner decision with the distribution, do not move
   thresholds to make the job "do something".

## Verify after a fix
- `gh api repos/<owner>/<repo>/actions/runs?per_page=40&status=completed` —
  only `cancelled` runs (a restart in progress) are fine; `failure` means the
  fix did not hold.
- Pull the failing job log (`gh run view --log-failed <run_id>`) and confirm the
  step is the Commit/push step, not an upstream/dependency step.

## A landed fix that is not there afterwards (lost update)

A different failure from a push race, and it reads as success: the commit landed, its own CI passed, and
minutes later main's copy of the file is the *pre-fix* version while your commit is still an ancestor.

**Mechanism.** A job that checked out before your push and commits a broad or stale working tree writes an
older copy of a file over the newer one. `git pull --rebase -X theirs` compounds it: `-X theirs` resolves a
conflict in favour of the runner's content, so a 60–125 minute publisher can reintroduce content main had
already replaced. Count both before blaming anything:

```bash
grep -l 'git add -A\|git add \.' .github/workflows/*.yml
grep -l -- '--rebase.*-X theirs' .github/workflows/*.yml
```

**Detect.** Never infer from the push. Compare the blob sha your commit produced with the blob main points at now:

```bash
gh api repos/O/R/contents/<path>?ref=<your_sha> --jq .sha      # what you wrote
gh api repos/O/R/contents/<path>?ref=main        --jq .sha      # what is there
```

Different shas with your commit still in `compare/<sha>...main` is a lost update — not a rebase, not a force-push.
`raw.githubusercontent.com` can also serve a stale blob long after the push, so it is not a substitute for this read.

**Re-land** through the contents API (atomic, sha-checked) rather than another clone push, and diff the two
versions first so the restore cannot revert someone else's later work — "differs by exactly these two blocks,
nothing else" is the check to quote. Then re-read the blob again later; one successful re-land is not proof.

**Attribution is genuinely hard here, and saying so is part of the finding.** `git log -- <path>` in a
`--shallow-since` clone reported the boundary commit as the change and printed tens of thousands of "files";
the commits-by-path REST endpoint disagreed with git and dropped a commit from its own listing between two
identical queries. Neither alone can name the culprit; a blob-sha walk inside `compare/<fix>...main` is the only
reliable primitive, and when the evidence cannot be reconciled, report the mechanism plus what was ruled out
instead of a guessed commit.

**Do not silently drop `-X theirs` fleet-wide.** Removing it makes conflicts fail loudly instead of overwriting,
which is usually the better failure — but it is a behaviour change across every publisher that carries it, so name
the owners and roll out deliberately.

**Validate the tree, not the push.** Per-ref concurrency cancels push runs, so a commit's own tests may never
execute and `cancelled` is not `failed`. `gh workflow run <workflow> --ref main` is keyed per-sha, cannot be
cancelled by the next push, and is the only evidence that the tree passes — quote its run id, not a push run's.
