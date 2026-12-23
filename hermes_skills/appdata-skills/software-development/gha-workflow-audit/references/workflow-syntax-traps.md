# Workflow syntax and exit-status traps that manufacture false success

Every trap here produces a **green run with a red defect**. They are cheap to check and expensive to miss; each was found by
reproducing the step locally rather than reading the diff.

## 1. Batch "disable delivery" edits leave `env:` null and kill dozens of workflows

Commenting out the only keys under a step's `env:` leaves the key with no children:

```yaml
env:
  # DISCORD_WEBHOOK_...: ${{ secrets.X }}
run: |
```

`env` parses as `null`. actionlint rejects it ("expecting a single ${{...}} expression or mapping value for env section, but found
plain text node"); GitHub then creates failure runs **named after the file path** — that naming is the fingerprint of an unparseable
workflow, not of a real job failure.

- Find them: for each `^(\s*)env:\s*$`, skip blank/comment lines; if the next real line is dedented to `<=` the `env:` indent, the
  section is empty. Drop the `env:` line (keep the comments) or comment the key out too.
- When you see a burst of path-named failures, establish whether the commit is even on main **before** fixing anything:
  `git merge-base --is-ancestor <sha> origin/main` — a branch push produces the identical signature and needs no main-side repair.

## 2. Comments inside a block scalar are literal text

```yaml
if: >
  steps.a.outputs.x == 'true' &&
  # require an explicit pass          # <-- this is part of the expression
  steps.b.outputs.y == 'true'
```

`#` only starts a comment outside a block scalar. Inside `if: >`, `run: |`, `with: |` it is data — the condition becomes
`... && # require an explicit pass steps.b...` and the step errors instead of deciding.

**Verify by parsing, not by reading:** `yaml.safe_load` the file and print the resolved value of the field you changed
(`repr(step['if'])`). A clean diff and a clean YAML parse both tolerate this bug.

## 3. Pipes discard the exit status you actually care about

```bash
python tools/gate.py 2>&1 | tee /tmp/gate.log
rc=$?                       # tee's status: always 0
```

The gate can never fail, and any `if: steps.x.outputs.rc != '0'` downstream never fires. Correct forms:

```bash
rc=0; python tools/gate.py > /tmp/gate.log 2>&1 || rc=$?
# or
set -o pipefail; python tools/gate.py 2>&1 | tee /tmp/gate.log
```

Note Actions runs `bash -e`: a non-zero command aborts the script **before** `rc=$?` runs, so capture with `|| rc=$?` rather than a
bare following line. Prove it locally with a fixture that exits 3 — `naive rc=0`, `pipefail rc=3`.

## 4. `python -c "..."` inside a `run:` block is a shell string, not Python

Two live metacharacters truncate or execute the program:

| in the comment/Python text | shell does |
|---|---|
| `"` | ends the double-quoted string → program truncated at that point |
| `` `word` `` | command substitution → shell **executes** `word` |

Symptom in the log: `line 1: results: command not found` followed by the program's *first* branch output, with `conclusion: success`.
Use single quotes in comments, and reproduce by extracting the step's `run:` block (start after the `run:` line, strip the common
indent) and executing it with bash directly. Also grep the block for `$(` and backticks; both expand inside double quotes.

## 5. A missing gate verdict reads as a pass when the test is `!= 'false'`

```yaml
if: steps.gate.outputs.passed != 'false'   # '' also satisfies this
```

If the gate step is skipped, crashes before writing `$GITHUB_OUTPUT`, or its `run:` ends in `exit 0`, the output is empty and the
dependent step proceeds **unchecked**. Gate on `== 'true'` so absence means "do not proceed", and keep the gate step's own failure
signal honest (no trailing unconditional `exit 0` without a documented reason).

## 6. PyYAML accepting a file proves nothing about GitHub accepting it

PyYAML is lenient where actionlint and the Actions parser are strict (null `env:` above is the canonical case). Validate workflow
edits with actionlint (or the repo's lint workflow) as well as PyYAML; "parses" is not "valid".

## 7. Structural "gate swallows failure" scans need the neighbouring steps

A `continue-on-error: true` on a gate-named step is often deliberate scaffolding: the run must continue so a Summary step can render,
and a following `Fail if gate failed` step does the enforcing. Before reporting a decorative gate, read the next two steps and the
step's own comments — several carry an explicit `ENFORCE` repo-variable switch.

## 8. Endpoint health checks must compare row counts, not just connectivity

`{"ok":true,"db":"connected","signals":{"total":0}}` is a failure wearing a success payload. When a config change repoints a
service at another database, verify **counts and a max timestamp** against the previous response; a database that exists with none of
the expected tables authenticates fine and serves zeros.

## 9. `os.environ.get(key, default)` does not fall back for a missing Actions secret

GitHub sets an unmapped secret to the **empty string**, so it is present-but-empty and the default never applies — `DB_HOST`
becomes `''` rather than the fallback. Use `os.environ.get(k) or fallback`, or pin the constant.
