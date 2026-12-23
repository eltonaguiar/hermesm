# Reproducing a failing gate or acceptance test locally

A red CI step that runs one acceptance script is almost never a mystery to be reasoned about — it
is a case to be reproduced, isolated and flipped. Quoting pass/fail counts from a local re-run is
what separates a diagnosis from a guess.

## Procedure

1. **Name the step and its command first.** `gh api repos/{o}/{r}/actions/runs/{id}/jobs` → the
   failing `steps[]` entry gives the exact command line. One failing acceptance script also makes
   every later step in the job `skipped`, so this single call tells you how much of the suite never
   ran.
2. **Rebuild the smallest tree that reproduces it.** Fetch, at the same commit: the module under
   test, the test file, and *every* data artefact the test resolves by default — committed
   fixtures included (CSCV matrices, JSON artefacts, param files). Run the real test file, not a
   paraphrase of it.
3. **Compare the inputs before touching the code.** If the scratch tree lacks a file CI has, the
   loader takes a different branch and the case can silently flip PASS/FAIL. A failure that only
   exists with the full fixture set is a finding about the test's assumptions, not a flake.
4. **Decide: code defect or test defect?** Reproduce first, then read the assertion. When the
   demotion/guard logic is correct and only the test's premise is wrong, the fix belongs in the
   test — never relax the gate to make a case pass (a hardened gate that is weakened to go green is
   worse than a red build). A guard test often states its own invariant in the docstring and warns
   that editing the assertion means the workflow regressed (e.g. a "targets deploy sequentially"
   test that exists because parallel host pushes make partial success the norm) — when it fires
   after a workflow change, the fix is the WORKFLOW, not the test; reverting the regression is the
   gate-compliant move, and only an explicit owner decision may trade the invariant for throughput.
5. **Prove the fix numerically.** Run the suite before and after and quote counts plus exit codes
   (`6 passed / 1 failed, exit 1` → `7 passed / 0 failed, exit 0`). If the patch cannot move the
   count, it is unverified and must not be reported as a fix.
6. **Ship the minimal diff and the analysis together.** A few lines of test change plus a JSON
   write-up that names the failing case, the mechanism, the measured before/after and the exact
   command used to measure. Keep "fix the test" and "fix the gate" as separate, named decisions.

## Reproduce in a worktree at `origin/main`, not in your dirty clone

A local checkout that passes proves nothing about CI if it is behind the failing commit. Build the
tree from the ref, not from your working copy:

```bash
git fetch origin main --depth 1
git worktree add --detach --force <scratch>/wt <origin/main-sha>
# run the one failing node-id there
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest <test>::<node> -q --no-header
```

- `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` is the fix for the interpreter's own plugin collisions (one
  pytest plugin failing to import takes the whole session down before collection). Add the plugins you
  actually need with `-p`; most single-test reproductions need none.
- **When other agents are committing to the same repo, clone fresh instead of using a shared worktree.**
  A repo with parallel agents holds repo-wide locks (`shallow.lock`) and per-worktree `index.lock`, so
  `git fetch`/`git worktree add` there fails with `Another git process seems to be running in this
  repository` and `pathspec FETCH_HEAD did not match` — and clearing those locks fights whatever is
  mid-push. A throwaway shallow clone is safer and reproducible:
  `gh repo clone {o}/{r} <scratch>/ci_main -- --depth 1 --single-branch --branch main`. A full clone of a
  large repo can exceed a 300 s tool timeout twice over and leave nothing usable, so on a busy monorepo go
  sparse from the first attempt:

```bash
git clone --depth 1 --filter=blob:none --sparse <url> <scratch>/ci_main
cd <scratch>/ci_main
git sparse-checkout set .github/workflows tests tools alpha_engine docs audit_dashboard theory_lab shared
```

  That lands in ~10-15 s and still runs the real test files. Widen the sparse set only as import errors
  name the missing directory (`theory_lab`, `shared`, a committed data dir) instead of guessing the whole
  tree up front; each `sparse-checkout set` is a couple of seconds, a full checkout is minutes. Confirm the
  head you landed on with `git rev-parse --short HEAD` and state it in the write-up, because peers merge
  fixes while you read.
- **When the clone already has `origin/main` fetched, a sparse worktree beats both a fresh clone and the dirty tree:**

```bash
git -C <existing-clone> worktree add --no-checkout -b <fix-branch> <scratch>/wt origin/main
git -C <scratch>/wt sparse-checkout set --no-cone /tests/<the test>.py /tests/conftest.py /ci/ /updates/
git -C <scratch>/wt checkout
```

  No fetch, no network, and the clone's dirty files are untouched. Then run the one test with the agent's own
  interpreter: `python -m pytest tests/<the test>.py -q` from the worktree root. Each `ImportError: cannot import name
  'config' from 'alpha_engine'` means the sparse set is missing a package directory - add it (`/alpha_engine/`) and
  re-run; that loop converges in a few iterations and costs seconds per step.
- Confirm the worktree really contains the failing revision: if the file you are chasing is missing or
  a different size than the run's head, you fetched an older `main` and are reproducing the past.
- A committed artefact that is too large for the contents API comes back as `content: ""` with a
  `size` field — an empty body is not an empty file. Compare the `size`/download URL, never the decoded
  body, or you will "discover" that a 18 MB registry is 0 bytes.

### Pitfall: a red run's log describes ITS commit, never current main

A run's conclusion and log are a snapshot of the commit it ran on. On a repo with concurrent agents that
snapshot is routinely stale by the time you read it, and every conclusion drawn from it inherits the lag.

- **The tell:** the same assertion text appears across many red branches at once. Those branches each
  carry their own copy of the offending file, so they reproduce the *same historical* defect — which is a
  rebase problem, not a live defect. Diff a branch's copy of the file against main's before writing a fix;
  when they are identical, main is already fixed and the branch only needs rebasing.
- **The rule:** before reporting a failure as live, run that test file against current `origin/main` in the
  scratch tree above, and quote the sha (`red at 62c3da52`). "CI is red on X" without a sha is a claim about
  the past.
- **Corollary — the log may also under-report.** A job page shows only the excerpt it rendered; the full
  offender list (every pin, every path) is what tells you the blast radius. Read the assertion message's
  own list, not the first three lines of it, or you will fix one of four violations.

### Pitfall: a stray module on `sys.path` invents failures

Before believing any local failure, print the offending module's real path:
`python -c "import m; print(m.__file__)"`. A stale same-named file earlier on `sys.path` — a shared scratch
directory, a sibling worktree, a helper an earlier agent left behind — is imported instead of the repo's, and
the tree then produces failures that do not exist at the commit under test. The tell is an `AttributeError`
for a function you can see in the file, or a `KeyError` on a field the shipped module returns.

pytest prepends ancestors of the invocation directory, so any directory above the clone holding a same-named
`.py` shadows `<repo>/tools/*`. Move the strays aside and re-run: the same tests pass. Never "fix" the phantom
failures, and grep the tree for that filename before touching the real module.

## When the failing step died in zero seconds

If a step's own `started_at == completed_at`, nothing was attempted: it is an argument, path or
setup error, and every theory about timeouts, quota or flakiness is wrong. Two classes cover most of
them and both reproduce locally in well under a second, with no token and no network:

- **A helper invoked bare.** A script that requires `(message, files)` exits on its usage line when the
  workflow calls it with no arguments — run the exact command from the step and quote the `EXIT=`.
- **`git add` of paths that do not exist.** `fatal: pathspec '…' did not match any files` fails
  instantly, so a producer step can be green while the commit step dies because the tool wrote
  nothing. Create the files by hand and re-run the same `git add` to separate "gitignore/paths" from
  "producer produced nothing" (check `git check-ignore -v` first; rc 1 means not ignored).

Also cross-check the workflow's intent against the helper's contract before recommending a fix: a
commit helper that commits *and* pushes must be given the message and file list, so a workflow that
runs its own `git commit` and then calls the helper bare has two bugs, not one.

## A new gate lands, and an unrelated fixture is the only red left

When a builder gains a validation call (a registry check, a parity gate, a horizon derivation), every test
that feeds it a hand-written fixture becomes a caller of that gate. The fixture in an *unrelated* test file
is the one nobody updates, so the red looks like a bug in the new gate. Confirm which side is wrong first:
run the gate against the real committed data (e.g. `python tools/<gate>.py --check` → `OK 8 block(s)
reproduce`); if production data satisfies the gate, the fixture is stale, not the gate.

Fix the fixture by **calling the production derivation instead of hard-coding its output**:

```python
from tools import forward_horizon as fh
test["horizon"] = fh.derive(test, declared_at="2026-12-01T00:00:00Z")
```

Hard-coded dates and day counts drift the moment a module constant changes, and a fixture that disagrees
with the derivation fails exactly like a real defect. Deriving keeps the fixture honest and pins whatever
the module currently computes. Then quote the delta (`1 failed, 22 passed` → `23 passed`) from the same
file, not from a single node id, so the sibling cases are proven to still pass.

## Verify a repaired workflow step by EXECUTING it — with negative controls

A `run:` block is a program; parse-checking it (`yaml.safe_load`, `bash -n`) proves only that it is
typed correctly. Extract the step's script from the YAML and run it exactly as the runner would, then
break it on purpose:

```python
import yaml
wf = yaml.safe_load(open(".github/workflows/x.yml"))
step = [s for s in wf["jobs"][JOB]["steps"] if s["name"] == "<step>"][0]
open("_step.sh", "w", newline="\n").write(step["run"])
# bash _step.sh in the repo, with PYTHONPATH/PYTHONHOME stripped
```

- **Positive run:** assert the real outcome, not rc alone — the line it prints (`dashboard_payload.json:
  18 active picks`, the byte count it fetched), so you know the data path really resolved.
- **Negative control 1 — the source fails:** point the fetch at a path that 404s; with `set -euo pipefail`
  the step must exit non-zero (curl rc 22). A step that prints a warning and continues is exactly the
  silent no-op you were sent to remove.
- **Negative control 2 — the shape is wrong:** stub the fetch (`curl ... ` → `true`), pre-write a payload
  without the expected key, and require the step's own validator to fail with its `::error::` line.
- A heredoc inside a YAML `run: |` block IS dedented by the YAML parser, so `python3 - <<'PY' ... PY` with
  matching indentation works — but only prove that by running it; a terminator left indented relative to the
  block fails at EOF with `here-document delimited by end-of-file`.
- When the step's job is `env:`-driven (a helper's behaviour flags), verify by running the helper with that
  env from a bash line, e.g. `MAX_TOTAL_SECONDS=480 SAFE_COMMIT_INDEX_ONLY=1 bash .github/scripts/x.sh "msg" f1 f2`,
  and quote the mode line the helper prints (`=== Index-only push attempt 1/8 ===`) as the proof the branch
  was taken.

## When local reproduction is impossible: validate on the fix branch, before merging

Some fixes cannot be proven in a scratch tree — the workflow needs model files, credentials, a database, or
a package set that cannot be assembled locally. Do not merge on reasoning alone, and do not report a fix off
a diff. Dispatch the workflow **at your own branch ref** and read that run:

```bash
gh workflow run <file>.yml --repo {o}/{r} --ref <fix-branch>
gh api repos/{o}/{r}/actions/runs/<id>/jobs --jq '.jobs[].steps[] | "\(.conclusion)\t\(.name)"'
```

- **A dispatch at a branch ref runs that branch's workflow file and code**, so whatever the run commits
  lands on the branch. Read the artifact from the branch ref
  (`raw.githubusercontent.com/{o}/{r}/<fix-branch>/<path>`), never from `main` — main does not carry the
  change yet, and reading it there "proves" nothing.
- **Assert on the line the fix adds, not on `conclusion: success`.** The workflow was green (or red) before
  the fix too; the verdict is the new warning/summary naming the values the fix now reports, plus the new
  keys in the committed artifact.
- **Grep the runner's rendering, not the token you wrote.** GitHub prints `::warning`/`::error` as
  `##[warning]`/`##[error]` at line start, so searching the fetched log for the literal `::warning` returns
  zero hits on a run where it fired — which reads as "my fix did not run".
- **Then merge and verify the merged head separately.** On a busy repo the merge commit's own checks are
  routinely `cancelled` by the next push; read `commits/<sha>/check-runs` for the head of `main` instead of
  quoting the merge commit's cancelled set as green.
- **Do not leave the claim resting on a branch run** once merged: delete the branch and let the scheduled
  fire (or one dispatch on `main`) produce the durable evidence.

## Pitfall: "missing artefact" cases are rarely hermetic

A case written as "no artefact ⇒ cap/demote" usually passes `artifact=None` (or an empty path) into
an `apply()`/loader that treats `None` as *fall back to the default location*. The moment the repo
commits a valid default artefact, the case stops testing absence and starts testing the committed
file — typically failing on a trailing `and errs` / empty-error-list assertion while the demotion
itself still fires.

Fix it in the test, not in production:

- point the documented override (an env var such as `*_PATH`, or a temp-dir fixture) at a path that
  cannot exist for the duration of that case, and restore it afterwards;
- assert on the *reason* string the loader returns, not merely on the status it produced;
- keep one happy-path case that loads the real committed artefact, so the fallback path stays
  covered.

Verify by deleting the artefact from the scratch tree: the case must still pass with an explicit
"unavailable" reason, and the happy-path case must pass with it present.

## When the fix arrives as a pull request (reviewing someone else's patch)

Reviewing a PR that claims to fix the gate you just diagnosed is a different job from reproducing the
failure: your own measurements are the specification, and the PR has to actually meet them.

1. **Diff the PR's hunks against `main` before reviewing them.** Parallel fixes commonly land twice, so a
   PR can carry a hunk that is byte-identical to what `main` already has — a no-op that only adds conflict
   risk and diff noise. Check `main`'s copy for the change's signature (the stub, the new param key, the log
   line) and report "already on main, drop the hunk" instead of crediting it as part of the fix.
2. **Materialise the PR head, not the PR description.** Fetch the head versions of the module, the test and
   every fixture the test resolves by default into a scratch tree, then run the real test file. Reading a
   patch is not running it.
3. **If the local interpreter lacks the test framework, shim it — do not install.** A test that only needs
   `pytest.approx` runs under a ten-line `pytest.py` placed on the scratch path, driven by a `run_tests.py`
   that imports the file and calls every `test_*`; that yields PASS/FAIL counts without touching the
   environment, and avoids breaking unrelated imports in the agent's own interpreter.
4. **Verify a committed baseline against the run that produced it.** A JSON artifact inside the diff
   (`divergent_count: 0`) is a claim, not evidence: download the workflow run's own artifact for the same
   head sha and compare the numbers. If they disagree with the file, the file is stale.
5. **Separate "fixed" from "latent".** A drift the current payload does not exercise is not fixed. State
   the measured pair explicitly — "0 divergences on today's 3,500-pick payload, N on the payload containing
   key X" — name the key, both values and the condition under which it bites, and file a follow-up instead
   of blocking the PR.
6. **A nondeterministic committed file is a defect even when the numbers are right.** A baseline that
   embeds wall-clock timing changes on every run and dirties the tree; call for that field to be dropped or
   written outside the repo.
