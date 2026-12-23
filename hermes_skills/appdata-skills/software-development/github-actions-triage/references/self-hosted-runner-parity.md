# Self-hosted runners: what actually breaks, and how to prove it

Measured on a 5-runner WSL x64 fleet plus a 3-runner ARM64 box, auditing a
377-workflow repo. The generic advice ("pin Python, install deps, use
`container:`") is largely irrelevant to what actually failed. Check these first.

## Rule 1: a red badge on a persistent runner does not prove a bug

Seven workflows were classified "needs-fix" from red runs that had all landed on
the SAME runner. On that runner the checked-out workspace had
`alpha_engine/` = **0 files, no `__init__.py`**; the other four runners had 858
files. The same workflow passed elsewhere with identical code. The "bug" was a
poisoned workspace.

Before assigning any fix, answer: **which runner did the red land on, and is
that runner's workspace complete?** The fastest single-call check for a "file missing" error: the
log names `can't open file '<ws>/tests/test_x.py'` while `git ls-tree origin/main --name-only
tests/test_x.py` lists it (or `git cat-file -e origin/main:tests/test_x.py` succeeds) - that is a
stale workspace, not the PR. Say exactly that on the PR with the two commands, hold the merge, and
ask for a re-run on a clean workspace instead of debugging the change against a phantom error.

**Do not accept "merge-base / history depth" as the explanation before checking where the run died.** A red diff-scoped gate on a huge repo invites that theory, and it is wrong whenever the failing step is a test/unit step that runs BEFORE any git range logic. Three checks settle it: the failing step's position in the job; whether the missing file exists at head, base AND main (`gh api repos/$R/contents/<path>?ref=<sha> --jq .sha` returning the same blob for all three means the checkout is wrong, not the tree); and sibling runs of the SAME workflow on other PRs minutes apart (a pass there means it is not the repo). Also check for a concurrently CANCELLED run sharing the runner: a cancel mid-checkout leaves a half-materialised worktree, and the tell is a checkout step finishing in seconds where a healthy one takes a minute or more. A re-run is then justified, but call it an infra re-run, not a fix, and verify its conclusion before closing the ask.

```bash
gh api repos/$R/actions/runs/$ID/jobs --jq '.jobs[] | [.name, .conclusion, .runner_name]'
```

Then compare workspaces across runners on disk -- file counts, not existence:

```bash
for n in 1 2 3 4 5; do
  W=/root/actions-runner-*-wsl-$n/_work/$REPO/$REPO
  echo "wsl-$n files=$(ls "$W/alpha_engine" 2>/dev/null | wc -l) init=$([ -f "$W/alpha_engine/__init__.py" ] && echo yes || echo NO)"
done
```

## Rule 2: `actions/setup-python` works on self-hosted -- stop chasing sys.path

When a self-hosted job fails with `ModuleNotFoundError` for a repo-local module
while the hosted run passes, the instinct is "different interpreter / wrong
PYTHONPATH". Verify before rewriting workflows: read the job log for
`Successfully set up CPython` and the resolved interpreter path.

```bash
gh api repos/$R/actions/jobs/$JOB/logs | grep -E "Successfully set up CPython|_tool/Python|PYTHONPATH:"
```

If setup-python reports a version and `PYTHONPATH` already points at the repo
root, the environment is NOT the fault -- go to Rule 1.

## Rule 3: `libpythonX.Y.so not found` is NOT a broken toolcache

`_work/_tool/Python/<ver>/x64/bin/python` raising
`error while loading shared libraries: libpython3.11.so.1.0: cannot open shared
object file` looks like a corrupt install and invites a wipe. Check first:

```bash
ls <toolcache>/lib/libpython3*                              # present?
LD_LIBRARY_PATH=<toolcache>/lib <toolcache>/bin/python -V   # works?
```

`actions/setup-python` ships a portable build whose interpreter needs
`LD_LIBRARY_PATH` set to its own `lib/` -- which the job environment supplies, so
in-workflow it works fine. The link error appears only when YOU probe that binary
directly from a shell that lacks the variable. That is a probe artifact, not a
defect: deleting the toolcache "fixes" nothing and costs a re-download. Repair a
poisoned runner by wiping `_work/$REPO` (the workspace), never `_work/_tool`.

## Rule 4: free RAM on a shared AI box is borrowed, never capacity

A box that also runs inference can show 70 GB `MemAvailable` because model
processes were **temporarily** stopped to free memory. Dispatching against that
snapshot over-commits it and re-triggers swap exhaustion when the models return.
Note that high swap *usage* with high `MemAvailable` and low load is stale pages,
not pressure -- read `available` and load average, not the swap line alone.

Gate dispatch on a live check plus a worker cap, and make the gate refuse:

```bash
AVAIL=$(ssh box "free -m | awk '/^Mem:/{print \$7}'")
[ "$AVAIL" -lt 40000 ] && { echo "REFUSING: models resident again"; exit 1; }
```

Prove both refusal paths (raise the bar above reality, lower the worker cap to
below current) before trusting the gate.

## Rule 5: the gaps that ARE real on WSL self-hosted

- **`/mnt/c` bleed-through.** `docker` and `npm` resolve to `C:\Program Files\...`
  Windows binaries instead of Linux ones. Fix needs `appendWindowsPath=false`
  and a `wsl --shutdown`, which kills running jobs -- do it only when idle.
- **No passwordless sudo.** `playwright install-deps` escalates and then waits on
  a password that never comes: one job burned 24m50s at 0.4% CPU. Gate it on a
  non-interactive sudo check and a `timeout-minutes`.
- **A bare distro is not an Ubuntu runner image.** Check `jq`, `unzip`, `zip`,
  `build-essential`, `pkg-config`, `python3-dev`, `default-mysql-client` before
  routing anything that touches them.
- **The runner service does not inherit shell env.** `RUNNER_ALLOW_RUNASROOT`
  must go in a systemd drop-in
  (`Environment=RUNNER_ALLOW_RUNASROOT=1`), not an exported variable -- otherwise
  the service is `active` locally while GitHub reports the runner `offline`.

## Rule 6: a runner restart manufactures red runs that look like defects

A `##[error]The runner has received a shutdown signal` / `The operation was
canceled` is a service restart, not a code failure. Grep the log for that
string before diagnosing, and never count such a run in a defect tally.

## Rule 7: routing is per file, never a shared variable

A single repo variable (`runs-on: ${{ vars.ACTIONS_RUNNER_LABEL || 'ubuntu-latest' }}`)
can move hundreds of workflows at once and strands cron jobs as `queued` when
that runner is offline. Route by editing individual `runs-on:` lines on a
verification branch, keep a list of what was routed, and dispatch one run per
file to prove it. Successes from those runs retire work; they do not need a
second look.

## Rule 8: re-dispatching can cancel the run you are waiting on

Many workflows declare

```yaml
concurrency:
  group: <name>
  cancel-in-progress: true
```

A second dispatch of the same workflow **silently kills the in-flight run**. The dead
run records `cancelled`, which validates nothing but looks exactly like a flaky
runner. Measured: 14 of 40 completed runs were self-inflicted cancellations, caused
by re-dispatching workflows that were already queued (one batch for a warn-only
tranche, another for stale archives, overlapping).

Before every batch, read what is already live and skip it:

```bash
gh api "repos/$R/actions/runs?per_page=100&branch=$BRANCH" \
  --jq '.workflow_runs[]|select(.status!="completed")|.path' | sort -u
```

**Gotcha that hid this:** these files are CRLF, so `grep 'cancel-in-progress: true'`
returns ZERO matches (the line ends `true\r`). Grep the key alone, or strip `\r`,
before concluding a workflow has no concurrency group. A zero-match grep is not
evidence of absence when the file has DOS line endings.

## Rule 9: a job that takes a free-text runner label can land on Windows and fail as bash

A `workflow_dispatch` input interpolated into `runs-on` (`[self-hosted, "${{ inputs.runner_label }}"]`)
lets one file run on Linux, WSL or Windows. On Windows the default shell is PowerShell, so POSIX
script fails with `ParserError: ... Missing '(' after 'if' in if statement` on `if [ ... ]` — which
reads as a logic bug rather than a shell mismatch. The job's own labels prove it:

```bash
gh api repos/$R/actions/runs/$ID/jobs --jq '.jobs[] | [.name, .runner_name, .labels]'
```

### A hardcoded OS/arch label makes a label-parameterised job unmatchable

Passing the input on top of fixed labels is worse than omitting them:

```yaml
runs-on: [self-hosted, Windows, X64, "${{ inputs.runner_label }}"]   # WRONG
```

Dispatching that with a Linux runner name requests `[self-hosted, Windows, X64, <linux-runner>]`,
which nothing can ever satisfy — the job sits `queued` indefinitely rather than failing, so it reads
as a slow runner, and it also means the harness can only ever validate Windows runners. Keep the
label list to what is genuinely fixed and let the input carry the rest:

```yaml
runs-on: [self-hosted, "${{ inputs.runner_label }}"]
```

Declare the shell at job level so it covers every step:

```yaml
jobs:
  scan:
    runs-on: [self-hosted, "${{ inputs.runner_label }}"]
    defaults:
      run:
        shell: bash
```

A per-step `shell:` does not help when the failure is on the fourth line of a multi-line `run:`.

## Rule 10: `spawn EPERM` from `actions/checkout` is a PATH problem, not permissions

`Error: spawn EPERM ... errno: -4048 ... actions/checkout/dist/index.js` on a Windows self-hosted
runner means the job's `PATH` resolves `git` to a binary the runner service cannot execute (an app-
container or bundled toolchain directory), not that the account lacks rights. Read the resolved path
in the log before touching ACLs, then pin the interpreter the job should use:

```powershell
# <runner-root>/.env  - read by the runner service on start
PATH=C:\Program Files\Git\cmd;C:\Windows\System32;C:\Windows
```

Restart the runner service for it to take effect, then re-dispatch: the proof is a checkout step
printing a normal `HEAD is now at ...`.

## Rule 11: a hardcoded WSL distro name fails on every host that names it differently

`wsl -d UbuntuRecovered -- bash -c '...'` works on the machine the workflow was written on and dies
elsewhere with `There is no distribution with the supplied name. Error code: Wsl/Service/W...
`0x8007019e` (the message arrives UTF-16, so it reads as mojibake in the log). Since the same job
can land on any runner with that label, a status check turns into a permanent red on the ones that
do not have the distro. Detect instead, and treat "no WSL here" as a skip rather than a failure:

```powershell
$distro = $env:WSL_DISTRO
if (-not $distro) {
  $installed = @(wsl -l -q 2>$null | ForEach-Object { $_.Trim() } | Where-Object { $_ })
  $distro = (@('Ubuntu','UbuntuRecovered','Ubuntu-24.04') | Where-Object { $installed -contains $_ } | Select-Object -First 1)
  if (-not $distro) { $distro = $installed | Select-Object -First 1 }
}
if (-not $distro) { Write-Host "::warning::No WSL distribution on this runner - skipping"; exit 0 }
```

An explicit `WSL_DISTRO` env var first, a preference list second, warn-and-exit third. A monitor job
should not red a host for not having the thing it monitors.

## Rule 12: a reusable workflow with BOTH `workflow_call` and standalone `on: push` cancels itself

When a gate/lint workflow is invoked by a caller (e.g. `pages.yml` uses
`uses: ./.github/workflows/js-lint.yml`) AND the same file also declares a
standalone `on: push` trigger, a single push runs the workflow TWICE. Both runs
land in the same `concurrency` group, and with `cancel-in-progress: true` the
newer run is "higher priority" and silently **cancels the older one — which is
often the deploy-critical call**. The deploy then records `cancelled` within ~1s
with no failure log to triage, and the annotation says `Canceling since a higher
priority waiting request for <group> exists`.

Fix: give a gate/lint workflow ONLY the `workflow_call` trigger and drop its
standalone push trigger, so it runs exactly once per push, inside its caller. If
you need the failure visible on the commit itself, run the lint as a step in the
caller's job instead of as a second workflow copy. Diagnose by checking the
cancelled run's `ANNOTATIONS` for the "higher priority waiting request" line —
that string is the fingerprint of this self-cancellation, distinct from a
provider failure or a normal stop.

## Validating without spending API quota

Classify once into a ledger (`{workflow: {verdict, run_id, archive_is_current}}`), then count:
`retired-clean` with a current archive, plus any green run on the verification branch, is done.
A **`clean-stale`** verdict (clean log, older commit) is NOT done -- it needs one fresh run,
because the clean log describes code that has since changed. Everything else stays in the queue.

**The ledger must be monotonic: persist the validated set and never recompute "done".** Rebuilding
the count from the last N runs makes the number travel backwards as new red runs land on old files —
the user reads that as losing work, and the argument is unwinnable mid-pipeline. Only a finished run
whose log you actually read may be added, and nothing is ever removed.
Re-read only the queue, and read cached log zips rather than re-fetching.

For the log-reading itself (which lines count as errors, and the three ways a naive pattern
inflates them), see `validating-runs-by-log.md`.

## Proving a workspace repair

A wipe is not verified by "the directory exists again". Compare the tracked-file count against the
repo's own total and require an exact match:

```bash
git -C "$W" ls-files | wc -l        # workspace
git -C "$REPO" ls-files | wc -l     # authoritative clone
```

Equal counts plus a clean `git status --porcelain` is the proof; a directory that merely exists can
still be a partial checkout. Confirm the specific paths that failed (`test -d cross_aggregation`)
before re-dispatching, and re-dispatch the exact workflows that failed on that runner rather than
assuming the whole class is fixed.

## Rule 13: a failure inside checkout's own phase is workspace state, and there are TWO states

When the red lands in `actions/checkout`, before any step of your own runs, the job never evaluated
your code at all. Two distinct shapes need two different repairs, and the first does not fix the
second:

| Symptom | State | Repair |
|---|---|---|
| `error: Path '<file>' not uptodate; will not remove from working tree`, raised by the checkout step itself | **dirty tracked files** left by a previous run in the same reused workspace | `git reset --hard -q` + `git clean -ffdxq` before checkout |
| checkout step succeeds, then a later step dies `python3: can't open file '...': [Errno 2] No such file or directory` | **skip-worktree bit on an absent file** — the S bit tells git the file is intentionally not present | `git ls-files -v \| awk '/^S/{print substr($0,3)}' \| while IFS= read -r p; do git update-index --no-skip-worktree -- "$p"; done` |

`git reset --hard` does **not** clear an S bit, so the second shape survives repeated resets and
reads as a permanently missing file. Decide which one you have from *where* the failure sits, not
from how many files are missing: checkout itself → dirty tree; a step afterwards → check the S bits
before suspecting the commit. Neither step can invent a file the checked-out commit does not
contain, so a `required-files` list naming something absent from HEAD is still a content bug.

Land the reset as a step BEFORE `uses: actions/checkout`, guarded so a fresh hosted runner is
unaffected and the cleanup can never become a new failure mode:

```yaml
- name: Reset reused runner workspace
  shell: bash
  continue-on-error: true  # silent-ok: pre-checkout cleanup; failing here leaves the old state
  run: |
    if [ -n "${GITHUB_WORKSPACE:-}" ] && [ -d "$GITHUB_WORKSPACE/.git" ]; then
      cd "$GITHUB_WORKSPACE"
      git reset --hard -q
      git clean -ffdxq
      # an S bit outlives reset --hard; clear it or the file stays absent through every rerun
      git ls-files -v | awk '/^S/{print substr($0,3)}' | while IFS= read -r p; do
        git update-index --no-skip-worktree -- "$p" || :
      done
    fi
```

Details that save a round:

- The workspace is shared because `runs-on:` uses `${{ vars.ACTIONS_RUNNER_LABEL || 'ubuntu-latest' }}`
  and the repo variable points at a self-hosted label, so consecutive runs reuse one directory.
- Disabling sparse checkout is **not** the fix: runs that print `git sparse-checkout disable` still
  fail on the following line, which is how you can tell a dirty tree from a sparse-worktree problem.
- A repo lint that forbids bare `continue-on-error` wants the `# silent-ok: <reason>` annotation on
  that same line, not a removal of the guard.
- Where a workflow already carries a `recover-workspace` action, keep the reset step as well: the
  step should not need a second action to be correct, and the two shapes are not mutually exclusive
  across workflows.

## Rule 14: a shallow or partial clone makes every ancestry conclusion meaningless

`git for-each-ref --merged origin/main` over a `--depth`-limited checkout can return **zero** merged
branches on a repo that has hundreds, because the objects needed for the comparison were never
fetched. That zero looks exactly like a real finding ("nothing is merged, so nothing is safe to
delete") and it is an artifact. Gate the whole class of *merged / stale / safe-to-delete* claims on:

```bash
git rev-parse --is-shallow-repository          # true => ancestry checks are void
git config --get remote.origin.promisor        # present => partial clone, trees/blobs may be lazy
```

If either says yes, report "not evaluable from this checkout" and get the answer from a full clone
or the API — never from the local ref list. Branch *dates* (`%(committerdate:short)`) survive a
shallow clone and can still rank idle branches; branch *relationships* do not.

