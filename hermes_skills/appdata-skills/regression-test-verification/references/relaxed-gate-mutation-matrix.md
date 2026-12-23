# Mutation matrix for a RELAXED gate

Use when the fix under test is a **loosening**: an assertion narrowed so a second legitimate shape also passes
("if the workflow declares no `push` trigger, the literal `false` is correct"). Reverting the fix proves the *old
test* again; it says nothing about whether the new, wider test still discriminates. The reviewer's real question is
*did the relaxation turn the gate into a rubber stamp?*

## Shape

Build N accept cases and M reject cases, each labelled with its predicted verdict, and run each by writing a real
file, running the suite, restoring, and asserting byte-equality against the saved original.

| id | mutation | predicted |
|----|----------|-----------|
| M0 | unchanged tip (the primary legitimate shape) | PASS |
| M1 | the value the relaxation replaces, restored (`true`) | FAIL |
| M2 | the dead expression the fix removed (`${{ github.event_name == 'push' }}` with no push trigger) | FAIL |
| M3 | second legitimate shape (add the `push` trigger **and** switch to the event_name split) | PASS |
| M4 | push trigger + unconditional `true` | FAIL |
| M5 | push trigger + literal `false` (the newly-admitted shape misapplied) | FAIL |

Measured run: baseline `3 passed, 34 deselected`; M1/M2/M4/M5 each `1 failed, 2 passed`; M3 `3 passed`. Six of six
as predicted, which is the finding — the relaxation widened the accept set without widening the reject set.

## Reporting

- Verdict is the **whole matrix**, not one row: "6/6 as predicted", with the observed counts beside each prediction.
- State the restored-file check literally (`open(f).read() == original`), not "re-ran and green".
- **Say what is not pinned.** These mutations live in a scratch sandbox; the repo test is unchanged. Card the
  follow-up to turn the matrix into permanent parametrised cases over synthetic inputs (dicts, not files) so the
  repo enforces the teeth instead of the artifact.

## Mutation-quality rules

- **An expect-PASS mutation must apply every part of the legitimate shape.** Adding the trigger but leaving the old
  literal value is half a mutation; it fails, and the failure looks like a test defect rather than a typo. If the
  label names two edits, the code must make both — re-read the label before recording a surprise.
- **A stub file named after an installed package shadows the package.** Writing `pytest.py` into the sandbox to fake
  `mark.parametrize` makes `python -m pytest` import the stub from cwd: zero items collected, exit 0, plausible green.
  Delete such stubs and print the real version (`pytest 9.1.1`) before trusting anything run in that directory.
- **Duplicate-option plugin aborts:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` in the child env beats guessing plugin names
  (`-p no:<plugin>` is the narrow form).
