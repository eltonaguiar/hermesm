# Gates that lie about their own failure

Three failure classes where the red run is not a verdict about the code. All three are cheap to confirm from the run's own
log and expensive to misread.

## 1. A gate that installs its own tool must prove the tool ran

A lint gate that downloads its binary inside the job reports the *download's* health as the *code's* health. The upstream
one-liner installers (`bash <(curl … download-X.bash) <version>`) fetch a release tarball with no retry and no integrity
check, so a truncated transfer surfaces as:

```
<tool> 1.7.7  tar: Error is not recoverable: exiting now
##[error]Process completed with exit code 2.
```

— which reads exactly like a lint failure and gets triaged as one. Do not add `|| true` and do not re-run it hoping: make the
install retry and then assert the binary executes before any linting happens.

```yaml
for attempt in 1 2 3; do
  if curl -fsSL --retry 3 --retry-delay 2 --max-time 120 -o /tmp/tool.tgz "$url" \
     && tar -xzf /tmp/tool.tgz -C "$PWD" tool; then break; fi
  echo "::warning::tool download attempt ${attempt} failed - retrying"
  rm -f /tmp/tool.tgz tool; sleep 5
done
./tool --version        # the assertion: no binary, no verdict
```

`--version` is what distinguishes "the tool could not be installed" from "the tree is broken". Apply the same rule to any
step that pins a release binary, a docker image pull, or a package mirror.

## 2. `workflow file issue` with 0 jobs is a file with no runnable trigger, not a YAML defect

```
X This run likely failed because of a workflow file issue.
jobs: 0
```

Before parsing YAML, list the file's triggers. A **`workflow_call:`-only** file is a reusable template: nothing about it can run
on `push`, yet pushes keep producing a failed zero-job run attributed to it. The repo ships `tools/check_zero_job_runs.py`
(workflow: `zero-job-run-guard.yml`) whose annotations name the offending file — read those first; its message guesses
"the file could not be parsed" even when the YAML is valid, so validate independently (`actionlint` on the file, or
`yaml.safe_load`) before believing the guess.

Then ask the question that decides the fix: **does anything call it?**

```bash
git grep -n '_the-template' origin/main     # its own comment block does not count
```

No caller means dead configuration: delete the file and the per-push red run stops. A caller means the file must stay, and the
zero-job runs are the price of keeping a reusable workflow in `.github/workflows/` — say so instead of pretending it is fixed.

## 3. Scheduled workflows must QUEUE, not cancel their predecessor

`cancel-in-progress: true` on a **push** workflow is correct (supersede the stale CI run). On a **scheduled** workflow it kills
the run already executing — mid-write for a data pipeline — and GitHub files it `cancelled`, the conclusion every triage treats
as noise, while the file the job was writing stays half-written.

Do not hand-edit values. Use the repo's own rewriter, which is line-level and idempotent (one line per file, no reformat):

```bash
python3 tools/gha_queue_scheduled_runs.py --dry-run   # what it would change
python3 tools/gha_queue_scheduled_runs.py             # rewrite in place
python3 tools/gha_queue_scheduled_runs.py --verify     # "still cancel-in-progress: true -> 0"
```

**Expect drift when the gate is only advisory.** A count that regressed to dozens of files means nobody was failing on it, not
that the policy changed. Measure the estate (`--verify` prints `scheduled workflows: N`), fix the drift in one batch, and
verify in CI by reading that same line out of the `workflow-lint` job log — the number is the evidence, not the job colour.
Turning the advisory into a blocking gate is a policy change: propose it, do not smuggle it into a cleanup PR.

Related: a `cancelled` conclusion on `workflow-lint` / `ci-tests` for *your* commit is supersession, not failure — verify with a
descendant run whose sha covers yours (see the main SKILL.md's `workflow-lint's verdict on YOUR commit` section).
