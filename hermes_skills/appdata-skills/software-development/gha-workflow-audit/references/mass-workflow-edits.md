# Editing many workflows at once (disabling a cross-cutting feature)

When the instruction is "turn off <feature> in every workflow" (notifications, an integration, a webhook):

1. **Inventory first, at step level, not file level.** Grep finds files; the sending step is what matters. Parse each
   workflow and classify steps as sender / consumer / unrelated. Report the three counts before editing — a file-level
   grep overstates the change and an under-scoped edit leaves live senders behind.
2. **Prefer emptying the value over commenting the key.** Replace `KEY: ${{ secrets.X }}` with `KEY: ""  # reason`.
   Commenting the key instead orphans its nested children (`required: false` under a secret declaration) and can leave a
   mapping (`env:`, `secrets:`) with no entries, which is structurally different from an unused variable.
3. **A `workflow_call` secret declaration cannot be a scalar.** `SECRET_NAME: ""` inside `workflow_call.secrets` is
   invalid; remove the whole declaration (key + children) or the file stops parsing.
4. **Announce the change in the value**, not only in the commit message: a trailing comment on each edited line stops the
   next auditor from "restoring" the empty string.
5. **Finish with a mechanism check, not a vibe check:** for every sender, state why it cannot fire now (value empty, step
   gated on a repo variable that does not exist, shell guard `[ -n "$VAR" ]`). A sender gated only on an `if:` that reads
   something you neither created nor removed is the one that still fires.

## The failure mode to watch for: an invalid workflow file

A workflow whose YAML is structurally invalid does **not** fail with a red step. GitHub registers a run **named after the
file path** (`.github/workflows/<file>.yml`), with **zero jobs**, and `gh run view --log-failed` returns
`failed to get log: log not found`. It re-fires on every push, so it looks like an infrastructure storm.

Recognition:
- run name equals the workflow path instead of a human name
- the run finishes in seconds with no steps / `jobs` empty
- a repo guard that watches for zero-job runs starts failing — that guard is the symptom, not the disease

Diagnosis:
- fetch the file **at the failing commit**, not at HEAD:
  `https://raw.githubusercontent.com/<owner>/<repo>/<sha>/.github/workflows/<file>`
- parse it and inspect the trigger block: a key whose value parses as `None` (e.g. `workflow_call.secrets:` with nothing
  under it) is the usual culprit
- diff the trigger block against the parent commit to see which edit introduced it

Repair: delete the now-empty mapping key outright. Then confirm the following pushes produce no path-named runs — a clean
HEAD is not evidence by itself, because the bad commit keeps firing for as long as it is HEAD.

## Lint coverage gap worth knowing

`actionlint` catches the scalar-vs-mapping case in `workflow_call.secrets` (`secret of workflow_call event is scalar node
but mapping node`) but **does not** flag a `secrets:` mapping that has become empty. A green lint run is necessary, not
sufficient: after a mass edit, also assert that every workflow you touched still has at least one job, and that no run
named after a path appears in the next pushes.

## Verifying a mass edit before committing

- Parse every modified file; fail the batch if any file stops parsing.
- Confirm the only changed lines are the intended ones by diffing the **parsed structure** (per-step `run`/`with`/`env`),
  not just the text — a line-for-line text diff makes over-commenting look harmless.
- Prefer a one-key-per-line substitution: equal insertions and deletions are trivially reviewable, a rewrite of the same
  region is not.
