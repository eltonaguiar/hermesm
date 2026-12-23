# Mutation-testing regression tests (does the test catch its defect?)

A regression test that passes against the unfixed source proves nothing. When code fixes and tests
land in one commit, verify each test would have caught the defect before calling the merge sound.

## Procedure

1. Baseline: run each new test with `python -m pytest tests/test_x.py` — must PASS on HEAD.
2. Identify the module the test ACTUALLY imports (read its `import` / `from` lines). Do not trust a
   card, issue, or commit message statement of the target file — a mirrored duplicate module is often
   named instead of the real one. Grep the test for `from <module> import`.
3. Mutate: `git checkout <fix_commit>^1 -- <that_module>` (or apply the reverse hunk of the fix).
   The test must FAIL. Record the failing case(s).
4. Restore: `git checkout HEAD -- <module>`, re-run — must PASS again.
5. Verdict: CAUGHT = baseline PASS, mutated FAIL, restored PASS. Anything else is a problem:
   - mutated still PASS ⇒ the test never exercises the fixed code path (wrong target or vacuous).
   - rc 0 everywhere ⇒ the tests ran NOTHING — they are pytest-style and were invoked as
     `python file.py`; re-run under pytest.
6. Leave the worktree clean before concluding.

## Pitfalls

- pytest-style test files (fixtures, `@pytest.mark.parametrize`, no `if __name__ == "__main__":`
  block) execute zero tests under bare `python tests/test_x.py` and exit 0 with empty stdout. This
  makes a wholly inert test look green and turns every mutation into a false "passes unfixed" verdict.
  Run the suite with `python -m pytest`.
- Reverting the wrong file leaves the test green and yields a false "decorative test" conclusion —
  the defect the test guards may simply live in another module.
- Count items, not files: parametrised tests multiply, so report pytest's own `N failed` (which
  already expands them) and name the specific failing test ids.
- Do the mutation on a local clone; never push or branch origin during the check.
