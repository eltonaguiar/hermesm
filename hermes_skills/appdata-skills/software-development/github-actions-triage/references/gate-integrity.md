# Gates that report red or green for reasons unrelated to the code

A CI gate is a measurement instrument. Before triaging what it says, confirm the instrument worked. Every case below
produced a run conclusion that named the wrong thing, and each cost a wrong diagnosis.

## A tool-install step that cannot verify its tool turns a download error into a verdict

The actionlint gate delegated its install to the upstream helper:

```yaml
- name: Install actionlint 1.7.7
  run: bash <(curl -sSf https://raw.githubusercontent.com/rhysd/actionlint/main/scripts/download-actionlint.bash) 1.7.7
```

That helper fetches a release tarball with **no retry and no integrity check**. A truncated download surfaced as
`actionlint 1.7.7  tar: Error is not recoverable: exiting now` + `Process completed with exit code 2` — 21 times,
each read as a lint failure. Install explicitly, retry, and assert the binary answers before the gate uses it:

```yaml
- name: Install actionlint 1.7.7
  run: |
    set -euo pipefail
    version=1.7.7
    url="https://github.com/rhysd/actionlint/releases/download/v${version}/actionlint_${version}_linux_amd64.tar.gz"
    for attempt in 1 2 3; do
      if curl -fsSL --retry 3 --retry-delay 2 --max-time 120 -o /tmp/actionlint.tgz "$url" \
         && tar -xzf /tmp/actionlint.tgz -C "$PWD" actionlint; then break; fi
      echo "::warning::actionlint ${version} download attempt ${attempt} failed - retrying"
      rm -f /tmp/actionlint.tgz actionlint
      sleep 5
    done
    ./actionlint --version
```

Rule: **a gate whose tool is downloaded must end its install step with the tool's own `--version`**. Without that
assertion, "the tool is missing" and "the code violates the rule" are the same red run, and the triage goes to the
wrong file.

## `cache: 'pip'` on setup-python is inert for ad-hoc installs — audit by log line, never by YAML

`cache: 'pip'` keys on a **dependency file**. A workflow that installs ad hoc (`run: pip install pandas numpy
requests`) has nothing to hash, so setup-python caches nothing **and logs nothing**. "Has a cache line" is not "is
cached"; an audit that greps for `cache: pip` overcounts.

Get one reproducible count instead of quoting the last figure (three greps on one tree gave 188, 109 and 176). Split
every workflow that runs `pip3? install` into: real `actions/cache` / only `cache: 'pip'` (inert) / neither, and state
the filter with the number.

Insert the cache **immediately above** the install step, with a per-workflow slug so caches do not evict each other
and a trailing restore-key so a cold dependency hash still reuses wheels:

```yaml
      - name: Cache pip wheels
        uses: actions/cache@v6          # match the version already used elsewhere in the repo
        with:
          path: ~/.cache/pip
          key: pip-${{ runner.os }}-<workflow>-v1-${{ hashFiles('**/requirements*.txt') }}
          restore-keys: |
            pip-${{ runner.os }}-<workflow>-v1-
            pip-${{ runner.os }}-
```

**Prove it with a cold/warm dispatch pair on your branch**: run 1 prints `Cache saved with key: <key>`, run 2 prints
`Cache restored from key: <key>`. A green job proves nothing about caching; that pair is the evidence.

**Then measure what it bought before claiming it.** Step durations come from `gh run view <id> --json jobs`
(`steps[].startedAt/completedAt`), not from the log. `ubuntu-latest` preinstalls pandas/numpy/scikit-learn, so measured
install steps were 10–32 s across ten hourly workflows — roughly an hour of runner time per day. Prioritise the next
batch by **measured install minutes** (torch, playwright browsers, source builds, self-hosted pools), never by "has no
cache line": the grep cannot tell 8 s from 4 minutes.

## `cancel-in-progress: true` on a *scheduled* writer destroys work and hides behind `cancelled`

For a push-triggered CI run, cancelling a superseded run is correct. For a scheduled data pipeline it is work loss:
the new run kills the predecessor mid-write, GitHub files that run as `cancelled` — a conclusion triage reads as noise
— and the file it was writing stays half-written.

Policy: scheduled **writers queue**, push-triggered **checks cancel**. Check the estate rather than assuming it is
clean; a repo can ship a rewriter for exactly this and still drift back, because the gate enforcing it is advisory:

```bash
python3 tools/gha_queue_scheduled_runs.py --dry-run   # lists files + line count, changes nothing
python3 tools/gha_queue_scheduled_runs.py             # line-level rewrite, only inside files whose on: has schedule
python3 tools/gha_queue_scheduled_runs.py --verify    # 'still cancel-in-progress: true -> 0'
```

Prefer a line-level rewriter over reformatting (one-line diff per workflow), touch only files that declare `schedule`,
and leave an advisory gate advisory unless the owner asks — tightening it is a policy change that blocks other
people's pushes.

## A zero-job run is a file-level failure, and the tool that flags it may name the wrong cause

Symptom: a failed run with **0 jobs** whose page reads `This run likely failed because of a workflow file issue.`
Enumerate causes before fixing. One measured case was a file declaring only `on: workflow_call:` (a reusable template)
with **no callers anywhere in the repo**, which still produced one 0-job failure per push to every branch, including
the default branch — 26 runs in 36 hours — while PyYAML and actionlint both called the file valid.

- Confirm call sites first: `git grep -n '<template-name>' origin/main`. A reusable template with zero call sites is
  dead configuration; remove it or rename it out of the workflow scan path.
- **Do not trust the guard's own hypothesis.** The repo's zero-job guard annotated `the file could not be parsed` for a
  file that parsed fine. Read the guard's step body and its command, not the annotation.
- Verify the way the defect appeared: push something touching that workflow and confirm **no new run** appears for it
  (`gh run list --workflow <file> --limit 3`). A guard that only scans the last N runs can be green either way.

## Rank by failure count per workflow before picking a target

```bash
gh run list --repo <o>/<r> --status failure --limit 80 --json workflowName,databaseId,createdAt,event
```

Group by `workflowName`. On a busy repo two workflows routinely own more than half the red (a per-push zero-job file
plus a flaky tool install). Fixing those two changes the dashboard more than any single product defect, and both are
typically infrastructure rather than code.

## A gate that moves from "any metric below floor" to "best metric below floor" is a re-scope, not a repair

When a threshold gate goes green after the change, read which metric it gated. If the old rule failed on one weak
feature (`confidence`, |spearman| 0.09999 vs a 0.10000 floor) and the new rule passes on the strongest one (0.14126),
the model did not improve — the pass condition did. That can be the right policy (one wobbling feature should not red
the whole board), but it must be **stated as a re-scope** to the user, and the weakened check must still emit
`::warning::` per metric so the degradation stays visible in the log.

Related, and the mirror image: a gate finding is only a false positive once you have read the flagged step. A step
that ends `exit 1` is gate-shaped, yet lines like `sw=$(grep -c '^S') || sw=0` and `entries=$(wc -l) || entries=0`
still mask a real failure — `grep -c` exits 1 on zero matches and `wc -l` on empty input, so the `|| fallback` is the
swallow. Do not dismiss the finding; restructure so the command cannot fail:

```bash
sw=$(git ls-files -v | awk '/^S/{n++} END{print n+0}')        # awk always exits 0
entries=$(git ls-files | awk 'END{print NR+0}')
```

## "The history got shorter" can be the repair, not the loss

A freshness gate that compares `max(exit_ts)` between two builds of the same artifact reports a real mechanism (the
latest exit moved backwards) and an inviting but wrong conclusion (N trades were lost). Before accepting a data-loss
narrative — or asking the owner to restore data — read the ledger itself:

- total row count, and the exit range it spans, not just the latest exit;
- how many rows actually fall inside the disputed window;
- what the PREVIOUS build looked like. A row set going `n 21 -> 217` over a multi-year strategy is a repair: the
  21-row build was the truncated one, and its later max-exit came from bad inputs, not verified trades.

Ship the answer as a command, not a paragraph: a small query that exits 0 when the window holds rows and 3 when it is
empty (expected under a last-complete-month archive) makes the acceptance test re-runnable. A green gate run proves
only that the comparison was allowed through, never that the missing rows came back.

