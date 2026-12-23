# Gate design: self-tests, blind spots, and what a green badge hides

A gate that cannot fail, or that fails for the wrong reason, is worse than no gate: it converts "unchecked" into
"checked and green". These are the failure shapes that survive review because every badge stays green.

## 1. Wire a negative test with every gate, and run it before the gate

A check that has never failed is indistinguishable from one that cannot fail. Each gate ships with a self-test that
constructs the failing input and requires a non-zero exit, in the same job, **ordered before** the real check:

```yaml
- name: Self-test (the trigger gate must reject a contradicting record)
  run: |
    set -euo pipefail
    tmp="$(mktemp -d)"                       # throwaway corpus, never the real tree
    ...build the contradictory input...
    if python3 tools/check_x.py --root "$tmp"; then
      echo "::error::gate passed a contradictory record"; exit 1
    fi
    echo "self-test OK: contradictory record rejected"
- name: Trigger consistency
  run: python3 tools/check_x.py
```

Order matters for a second reason: when an earlier step in the job fails, GitHub marks every later step `skipped`, and
any summary that counts `failure` will report "0 failures". A skipped gate reads as a passing gate everywhere except
the run page.

Give every checker a `--root` (or equivalent) so the self-test can point at a fixture tree. Without it the only way
to prove the gate can fire is to corrupt the real artifact first.

## 2. The self-test must mutate what the check reads

If the gate compares against `git ls-files`, the fixture must be a repository *and the mutation must be committed*:

```bash
git -C "$tmp" init -q; git -C "$tmp" config user.email t@example.invalid; git -C "$tmp" config user.name t
git -C "$tmp" add -A; git -C "$tmp" commit -qm base
python3 tools/count.py --write --root "$tmp" && python3 tools/count.py --check --root "$tmp"
...add the file, then commit it...            # untracked files are invisible to the check by design
if python3 tools/count.py --check --root "$tmp"; then echo "::error::stale figure passed"; exit 1; fi
```

An untracked mutation passes the test for the wrong reason and hides exactly the bug the check exists to catch.
Expect the first CI run of a new self-test to fail on a *fixture* problem rather than a logic problem — a fixture
that is not a git repo makes `git ls-files` exit non-zero. That failure is the test proving it reads what the check
reads; fix the fixture, do not weaken the check.

## 3. Counts come from tracked content, through one shared helper

A count built by walking the working tree reports untracked files as published evidence: 39 PR directories on disk
against **1** tracked, and 24 unreviewed slugs against **23** in a clean checkout. Both were caught by CI, not by
review.

Put the definition in one module and have every counter import it:

```python
# tools/corpus_files.py
def tracked_files(root, repo): ...        # git ls-files -z -- <repo>, paths relative to repo
def git_exe(): ...                       # CORPUS_GIT, then PATH, then the platform install path
```

**A per-tool fix is not a fix.** The same walking-the-tree bug was fixed in one counter and reintroduced in the next
counter the same day, because the correction lived in a file rather than in a shared definition. If two tools need
the same notion of "contains", it belongs in a module.

## 4. Never put a volatile field in a document a check compares

A `--check` that diffs every key of a published artifact becomes time-dependent the moment that artifact carries
`generated_at` / `run_id` / a timestamp: recorded and measured differ on every invocation, so the gate can never go
green again. Stamp the timestamp *and* exclude it from the comparison:

```python
VOLATILE = {"schema", "generated_at", "basis"}
diff = {k: (old.get(k), got[k]) for k in got if k not in VOLATILE and old.get(k) != got[k]}
```

The comparison then covers the counts — the claim — and not the moment they were taken. A stale count still fails.

## 5. A validator's pattern cannot tell a quotation from the thing it quotes

A corpus validator that greps for conflict markers will reject any document that *documents* a conflict, because
`<<<<<<<` at column 0 inside a fenced block is indistinguishable from a live marker. Indent quoted markers two
spaces and say why; do not remove the evidence and do not weaken the validator.

## 6. Inline `run:` code is outside every `*.py` gate

`ruff` and an undefined-name gate configured with `paths: ['**.py']` do not see a YAML `run:` block. The largest
program in a deploy path can therefore be un-linted, un-importable, un-testable and unreviewable as code — 28,068
lines of `run:` bodies in one estate, with a single 815-line step that was also the longest-running.

Measure and bound it rather than refactoring a live pipeline during saturation:

```python
# per workflow: run-block line counts, and how many lines look like code
blocks = [b for b in blocks_in(text)]      # dedent-delimited `run: |` / `run: >` bodies
# gate: > 250 lines must be baselined with a reason; a new one fails; a baselined one growing > 10 % fails
```

Prefer the gate to the extraction when the step publishes production: pulling the body out of the step that deploys,
while its concurrency group is saturated, is how a page goes dark. Say so in the finding and leave the refactor to a
quiet window.

## 7. "Cites a log line" must mean a quotation, not the word

An evidence metric that substring-tests for `log` passes 97 % of documents that quote nothing. Require a fenced block
or a blockquote line, and publish the distribution, not the adjective:

```python
QUOTE = re.compile(r"```|^\s*>\s*\S", re.M)
meets_rubric = cites_run_id and states_verdict and quotes_log
```

The same rule applies to a corpus page: a page that says "regenerate, don't hand-edit" must not hand-type its own
health numbers. Derive them from the published payload at load and mark each element (`data-derived="1"`), keeping
the static values only as the no-JS fallback. And a page cannot cite the commit that contains it — it is rebuilt
after that commit — so print the measurement timestamp instead of a hash.

## 8. A green job is not a green step

Before claiming a workflow passed, read `steps[]` and confirm the step you care about is `success`:

```bash
gh api repos/O/R/actions/runs/<id>/jobs --jq '.jobs[].steps[] | "\(.number) \(.conclusion) \(.name)"'
```

`skipped` is the dangerous value: a failing earlier step skips every later one, so a brand-new gate "runs" without
executing. Conversely, a validation step that can veto a publish must carry `if: always()` — without it, a failed
commit/collect step silently skips every content check and the publish proceeds unguarded, while the run only shows
the commit failure.
