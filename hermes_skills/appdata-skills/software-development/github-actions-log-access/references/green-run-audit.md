# Auditing a green run: what a passing run hides

"CI is green" is a claim about the checks that were *selected*, not the checks that exist. Before
accepting it, pull four numbers out of the log and reconcile them. Each of the four has produced a
false "healthy" verdict when skipped.

## 1. Read all four terms of the pytest summary

```
= 9399 passed, 67 skipped, 87 deselected, 2 xfailed, 1 warning in 498.60s (0:08:18) =
```

- **`deselected` is the hidden surface.** Those tests cannot fail because they never run. Never quote
  "N passed" without the deselected count beside it.
- **Reconcile the workflow's own exclusion list against pytest's number.** The list is usually written
  inline and converted to args:

```bash
cat > /tmp/<list>.txt <<'EOF'
<test ids>
EOF
DESELECTS=$(grep -vE '^[[:space:]]*(#|$)' /tmp/<list>.txt | sed 's/^[[:space:]]*/--deselect=/')
```

  Count the heredoc's non-comment entries (`grep -vc '^#'`) and compare with pytest's `deselected`.
  A file listing 73 entries that deselects 87 items means parametrised ids expanded; report both
  ("87 deselected, 73 entries in the file") instead of silently choosing one.
- Grep the collection line too — it is the only place the split is stated:
  `collected 9545 items / 87 deselected / 10 skipped / 9458 selected`.

## 2. Any non-blocking "visibility" job: count what it EXECUTED

A companion job that re-runs the quarantined tests with `|| echo "::warning ..."` looks like a
compensating control. Read its output for an actual test count:

```
##[notice]known-drift test skipped at collection (payload-gated): tests/...::test_...   (x70)
##[notice]no quarantined test is collectable in this environment
```

then exit 0 ⇒ **zero tests executed**. Rules:

- **A notice is not a verdict.** Report "exits 0 having executed 0 of N", and recommend raising the
  empty-set branch from `::notice` to `::warning` — exiting 0 with nothing run is the failure mode.
- The usual cause is a gitignored fixture the suites need at import time (module-level `pytest.skip`
  ⇒ pytest `ERROR: found no collectors`). The fix is materialising that fixture in CI, not widening
  the deselect list — a workflow comment may already say so, which makes the blindness a known,
  unfixed one worth quoting.
- Distinguish the two shapes: a job with no pytest result lines at all is a no-op; a job with
  `N passed` is real coverage.

## 3. The coverage table names the unexercised gate

The run prints `===== tests coverage =====` with `stmts miss cover missing-lines` per module. Quote the
row for the module that makes the decision:

```
tools/pbo_gate.py        124  108  13%   41, 45, 52-128, 133-139, 144-175
tools/<artifact_builder>.py  249 249  0%
```

Then check whether the **decision** lines fall inside `missing`. A gate at 13% coverage whose uncovered
range is the decision function is a gate whose failure modes are untested: say "green, and the gate's
decision lines never executed" rather than "green". This is the cheapest available measure of whether
CI means anything for the specific gate being audited.

## 4. An absent `PASSED` line is not evidence of deselection

Suites wired as `python tests/test_x.py` run outside pytest and print their own `case  PASS` lines, so
a search for `PASSED` returns zero while the suite passed. Before claiming a test was quietly dropped,
read the step header (`##[group]Run ...`) for that file and grep its own output shape. State the false
suspicion and its refutation rather than deleting it — the next reader needs to know the check was run.

Related: warning strings inside a log must be counted as `##[warning]`/`##[error]` emitted lines, not
as substrings — the `run:` block is echoed before it executes (see the parent SKILL.md discriminator).

## 5. pytest-style suites are not run by `python file.py`

A pytest test file (fixtures like `monkeypatch`/`capsys`, `@pytest.mark.parametrize`, no
`if __name__ == "__main__":` block) executes ZERO tests under `python tests/test_x.py` and exits 0
with empty stdout. A "green" step wired that way proves nothing, and a mutation or quarantine check
run that way will falsely report every test as passing. Always run such suites with
`python -m pytest tests/test_x.py`; treat a step whose command is bare `python file.py` as executing
nothing unless the file emits its own `case PASS` lines (a script-style runner).

## 6. Skip reasons come from the `-rs` summary block, not the progress lines

The per-test progress lines print only `SKIPPED [ 4%]` — the reason lives in the summary block near
the end of the run, in the form `SKIPPED [n] path:line: reason`. Sum the bracket counts; they
reconcile to the summary's `skipped` total. Strip ANSI color escapes (`\x1b\[[0-9;]*m`) from every
log line before matching — step logs are colorised, and a regex for `tests/` fails on the raw text.
Classify each skip: (a) payload-gated by design — reason names a data file absent on CI (e.g.
`dashboard_data.json`); (b) platform-conditional / env-pinned — missing dependency, CLI/network,
env-var gate, or a pinned dated regression; (c) silently dead — the reason names a feature or symbol
that no longer exists in source, which you must verify by grepping the repo before recommending
deletion. Report `N total / N by design / N dead`.

## 7. Population sweep: which of N green runs hid a failed step

Sections 1-6 audit one run. The fleet question — "is this estate actually green?" — needs a sweep, and the
answer is always a small number, so measure it rather than sampling badges.

Procedure: pull every completed run's log archive (see the parent skill's bulk-scan recipe — in memory, one
JSONL row per run), then count at line start, after stripping the `<timestamp>Z ` prefix:

| pattern | meaning |
|---|---|
| `##[error]` whose text ends `Process completed with exit code N` | a step really failed |
| `##[error]<domain message>` (`All X endpoints failed`, `FTPError: 530 ...`) | the script annotated and exited 0 — **masked** |
| `Traceback (most recent call last)` | a crash, possibly caught |
| `##[warning]` only | a degraded but honest run |

Measured on 214 green scheduled runs: **5 emitted `##[error]`, 41 warnings only, 168 clean.** Of the five, one
was a digest quoting other runs' errors (not a defect), leaving four genuine masked failures — two of them a
credential/network failure that meant the declared side effect never happened while the badge stayed green.

Rules that make the sweep honest:

- **Report the denominator and the class counts together** (5 of 214, split by class). "N silent failures"
  without the population invites the reader to assume every green run is suspect.
- **Open every member of the error set before publishing it.** A digest/reporter workflow copies other runs'
  annotations into its own log; a `continue-on-error: true` step is a deliberate mask; a self-annotating script
  that exits 0 is an accidental one. Only the last two are findings, and only the third is a bug.
- **Cross-check the workflow for masking constructs** (`continue-on-error`, `|| true`, `|| echo "::warning::..."`)
  before deciding whether the annotation was swallowed deliberately. A file with 15 of them is best-effort by
  design; a file with none, emitting `##[error]` and still green, is the defect.
- **Track warning volume per run as a health metric, not just failures.** The loudest workflow in a sweep can be a
  green one emitting 94 warnings per run — a workflow quietly losing half its inputs scores perfectly on every
  conclusion-based metric. A workflow whose warnings outnumber its pick count is unmeasured, not healthy.

## Checklist

- [ ] `passed / skipped / deselected / xfailed` all quoted
- [ ] deselect list entries reconciled with pytest's `deselected`
- [ ] every non-blocking companion job's **executed** count stated
- [ ] coverage % of the module under audit quoted, with uncovered decision lines named
- [ ] any "test was silently dropped" claim checked against the step's own runner (pytest vs script)
- [ ] skipped suite actually run via `pytest`, skip reasons pulled from the `-rs` summary, ANSI-stripped
- [ ] for a population claim: denominator stated, `##[error]` members classified (masked / by-design / digest-noise)
