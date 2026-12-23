# Two YAML traps that turned main red for hours (2026-12-10)

Both hit this repo the same day and neither is visible to `php -l`, `yaml.safe_load` alone, or a careful-looking diff.

## 1. Commenting out all of a key's children leaves the key NULL

```yaml
    secrets:
      # DISCORD_WEBHOOK_URL:  # delivery disabled 2026-12-10 (owner directive)
      #   (declaration removed, not emptied)
        # required: false
```

Every child is a comment, so `on.workflow_call.secrets` resolves to **null**. `workflow_call` requires a mapping there, GitHub rejects the
whole file, and **every push** produces a run with `total_count: 0` jobs whose *name is the file path* (the `name:` key was never parsed) and
conclusion `failure`.

Same shape broke ~44 workflows when `env:` was emptied the same way: `env:` present, null, invalid.

**Rule:** when disabling a feature by commenting, delete the parent key too, or leave one real child. "Comment out the values" is not the same
as "remove the key".

**Detector** (client-side, catches it before a push):

```python
# a key whose remaining children are all comments/blank -> null
m = re.match(r'^(\s*)([A-Za-z_][\w-]*):\s*$', line)
# walk forward past blank/comment lines; if the next real line dedents to <= len(group(1)), the block is empty
```

Do not flag a bare `steps:` whose next real line is `- name: ...` at the **same** indentation — YAML permits sequence items at the key's
indent, and a naive dedent test reports ~32 false positives on this repo.

**Symptom to recognise:** a red run whose `name` is a `.github/workflows/*.yml` path and whose job list is empty. That is a parse/schema
rejection, never a runtime failure — do not go looking in the logs, there are none.

## 2. A literal-secret scanner must strip inline YAML comments first

After the Discord-disable edits, 56 lines looked like this:

```yaml
DISCORD_WEBHOOK_FRESHPICKS: ""  # Discord delivery disabled 2026-12-10 (owner directive)
```

An **empty** value. `tools/check_literal_secrets.py` did:

```python
v = val.strip().strip("\\\"'")        # removes the leading "" and stops at the space
if "${" not in val and len(v) >= 6:  # ...leaving the COMMENT text, which is > 6 chars
```

so every `KEY: ""  # note` line was reported as a newly committed credential and the ratchet went red on main for every push.

Fix: `val = re.sub(r"\s+#.*$", "", val)` before judging. This is what YAML means, and it does **not** weaken the gate — a real literal
followed by a comment (`KEY: abcdef123  # prod`) still trips it. Assert both directions with fixtures when changing any secret scanner;
the dangerous regression is the one that makes a commented literal invisible.

**Never fix this class by adding the findings to the baseline.** Budgeting empty strings as approved credentials hides the parser bug
permanently and silently weakens the gate.

## Reporting discipline that made these findable

- Check `actions/runs/<id>/jobs` → `total_count: 0` before reading any log; it distinguishes "never validated" from "ran and failed".
- A failure is only on **main** if `git merge-base --is-ancestor <sha> origin/main` is true. Branch pushes against a stale base will show
  inherited reds for files the PR never touched — say so on the PR instead of letting the author debug someone else's breakage.
- Read files from `origin/main:<path>` (`git show`), never the working tree. A checkout 3 commits behind produced a reported defect that had
  already been fixed, and the correction cost more than the original finding would have.
