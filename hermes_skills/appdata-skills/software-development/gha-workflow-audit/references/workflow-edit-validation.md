# Editing a workflow and proving the edit is valid

Parsing locally is not the same as being valid to GitHub. Three separate checks are needed, in this order.

## 1. Match neighbouring indentation, do not just parse

`yaml.safe_load` accepts edits that GitHub rejects. A key placed one indentation level too shallow does not
fail to parse — it silently *ends* the mapping it belonged to, and the parser is happy.

Real failure mode: adding two keys to a step's `env:` block at 8 spaces in a file whose existing `env:` keys sit at
10 (some of this repo's workflows are double-spaced). PyYAML: fine. GitHub: `failed to parse workflow: (Line: 52,
Col: 9)` and the scheduled run becomes a startup failure with zero jobs. actionlint names it precisely:
`unexpected key "X" for "step" section`.

Rule: after inserting anything block-structured, print the neighbouring keys and compare their indent width
programmatically (`len(line) - len(line.lstrip())`), rather than trusting the parse. Blank lines are common in these
files — always take the indent from the first **non-empty** line of a block, never from `lines[i+1]`.

## 2. `bash -n` does not catch the classic embedded-script bug

When a script lives inside `python -c "…"` or `bash -c "…"` in a YAML `run:` block, shell metacharacters inside the
double-quoted string are **live**:

| character | effect inside `"…"` |
|---|---|
| `"` | ends the string; everything after it is run as shell commands |
| `` ` `` | command substitution — bash *executes* the word between the backticks |
| `$( )` | command substitution, same |

Both faults hide most easily in **comments** inside the embedded program, which nobody re-reads. A comment reading
`# reported "results: WR 0.0%"` terminates the script mid-program; a comment wrapping `` `results` `` runs the command
`results` and substitutes its (empty) output. The result is a *truncated program* that still exits 0 through an early
branch, so the step looks green while the real work — circuit breakers, checks, assertions — never executed.

`bash -n` returns 0 for all of this, because terminating the string early is still valid shell syntax.

Rule: inside an embedded double-quoted string, use only single quotes and no backticks. When editing such a block,
scan it for unescaped `"` and for backticks before claiming success:

```python
import re
suspects = [(i + 1, l) for i, l in enumerate(block_lines)
            if re.search(r'(?<!\\)"', l) or '`' in l]
```

Careful: writing the explanatory comment can reintroduce the bug. A comment that says ``inside a "..." string`` has
two live quotes and breaks the very thing it documents.

## 3. Execute the extracted block; do not eyeball it

Pull the `run:` body out of the parsed YAML, dedent it by the block's own indent, write it to a file, and run it with
fixtures — then assert stderr is clean. Truncation shows up as `line 1: word: command not found` on stderr even when
stdout looks plausible.

```python
# locate the owning step -> its run: | line -> first non-empty line's indent
# dedent, write .sh, run, assert rc==0 and stderr == ''
```

Run at least three fixtures: one that should trigger the check, one that should pass, and the empty/missing-input case.
A program that was truncated usually cannot reach the "pass" path at all, which is what makes the three-fixture check
decisive.

## 4. The only real parser test is GitHub's

After merging, `gh workflow run <wf> --ref main`. A dispatch that returns
`could not create workflow dispatch event: HTTP 422: Invalid Argument - failed to parse workflow` is the authoritative
verdict that the file is invalid, and it arrives faster than reading a scheduled run's failure. If dispatch succeeds and
the run starts, the file parses.

Corollary for review: when another PR's `actionlint` check fails citing a file that PR does not touch, the failure is
in the **base**, not in that PR. Check whether the cited file is in the PR's own file list before writing a review.

## 5. A run created before the merge proves nothing

"Merged" and "verified" are different claims. A run whose `created_at` precedes the PR's `mergedAt` built the old sha,
so its log cannot confirm or refute the fix — and it is easy to read such a run as "the fix did not work".

- Compare `mergedAt` against the run's `created_at` before drawing any conclusion.
- If in doubt, fetch the file at the run's own `head_sha` (`raw.githubusercontent.com/<repo>/<sha>/<path>`) and check
  whether the fix is present. That distinguishes "ineffective fix" from "run predates fix" without guessing.

## 6. Mass failures: check ancestry before believing main is broken

Dozens of workflows failing inside the same minute, with runs **named after their file paths**, can come from a push
to a *branch* that main never contained. Decide it locally before touching anything:

```
git merge-base --is-ancestor <sha> origin/main    # exit 0 => main is affected
```

If it is false, main is fine and there is nothing to revert; the offending commit belongs to a branch owner. Confirm by
scanning the local `origin/main` checkout for the defect's signature (for example, zero `env:`-without-value lines)
rather than trusting the run list, which is dominated by whatever sha was pushed last.

## 7. A cache step is a hypothesis until a run reports a hit

Adding `actions/cache` is configuration, not a win.

- Require `Cache restored from key: …` in a real run before claiming improvement.
- Measure the install step's duration from step timings (`jobs[].steps[].started_at/completed_at`) before and after, and
  subtract measurable overhead: restore ≈ 3 s, save ≈ 2–3 s (`Post …` step).
- Below roughly 10–12 s of install time the cache is **net negative** — removing it is the correct fix, not a
  regression, and the honest report says so.
- Keys of the form `pip-${runner.os}-${hashFiles('**/requirements*.txt')}` are **shared across workflows**: the first
  adopter populates the key and later adopters hit immediately. A "cold miss" is normally the first run of a new key,
  not a broken cache.

## 8. Secrets cannot be defaulted from the environment

`os.environ.get('VAR', 'default')` does **not** fall back when a secret is absent: GitHub Actions sets the variable to
an **empty string**, so the default never applies and a generated config receives `''`. This produces a config that
looks generated but authenticates nowhere.

Use `os.environ.get('VAR') or 'default'`, or drop the indirection and pin the value, and add a deploy-time guard that
refuses to ship a config containing a placeholder or an empty credential.
