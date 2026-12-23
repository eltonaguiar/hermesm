---
name: ci-collection-error-repair
description: Use when a CI collection error blocks the whole test gate.
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [windows, macos, linux]
metadata:
  hermes:
    tags: [ci, testing, collection-error, orphaned-tests, pytest]
    category: software-development
---

# CI collection error repair

> Use when pytest collection fails - an import of a removed symbol, or of a name that resolves to the
> wrong file - aborting the entire gate before any test runs.

## When to Use

CI fails at test collection with an error like
`ImportError: cannot import name '<symbol>' from '<module>'`. The collection error
interrupts the whole pytest invocation, so no test in the gate runs — every PR is
red for a reason unrelated to the change under review. This skill applies when the
removed symbol's subject is already covered by other test files, making the orphan
test safe to delete.

## Procedure

1. **Read the collection error.** Identify the orphan test file path and the
   removed symbol name from the error message:
   `ERROR collecting tests/test_orphan.py — ImportError: cannot import name 'X' from 'module.Y'`

2. **Check origin/main before fixing.** Confirm the orphan test file exists on
   origin/main (not just local main). If origin/main has already removed it, the
   fix is already deployed and no local fix is needed — local main is simply
   behind origin/main. `git ls-tree -r origin/main --name-only | grep <orphan-file>`
   returns nothing when already fixed upstream.

3. **Confirm nothing else references the removed symbol.** Grep the entire repo
   for the symbol name across `*.py *.txt *.yml *.json *.md`. Zero matches after
   excluding the orphan test file itself means nothing depends on it.

4. **Verify replacement coverage exists.** Find the test file(s) that now cover
   the orphan's subject. Run them and confirm they pass. The orphan's subject
   being covered by replacement tests is what makes deletion safe.

5. **Delete the orphan test file.** Use `git rm <path>` (not plain `rm`) so the
   deletion is staged and tracked. Commit with a message naming the removed
   symbol, the commit/PR that removed it, and the replacement test files.

6. **Verify no remaining references.** Grep again for both the removed symbol
   and the orphan test file name. Zero results confirms the deletion is clean.

7. **Run the replacement tests.** Confirm they pass locally (or via the CI gate
   if local execution isn't possible). The collection error should no longer
   occur.

## When the collection error comes from a test YOU just added

Not every collection failure is an orphaned import. A newly added test module can break collection for
unrelated modules, because pytest imports **every** test module up front, before any fixture or teardown runs.
Two mechanisms, both invisible locally:

- **Top-level name shadowing.** A repo with both `utils/` (package) and `scripts/utils.py` resolves
  `from utils import x` differently depending on `sys.path` order and on what is already cached. On CI another
  test usually imports the root package first, so `sys.modules['utils']` is the package and your
  `from utils import post_to_api` fails with `cannot import name 'post_to_api' from 'utils'`.
  Same shape for any bare `config`, `shared`, `models` module that exists in two places.
- **A leaked module from your own import.** If a helper puts `scripts/` on `sys.path` and imports
  `scripts/config.py`, it leaves `sys.modules['config']` pointing at the wrong file for the rest of collection.
  Later modules then fail with `cannot import name 'DATA_DIR' from 'config'` — naming a real file that simply
  is not the one they expected.
A MagicMock stuffed into `sys.modules['pkg']` at import time.** A test that stubs a heavy package with
`sys.modules["pkg"] = MagicMock()` (even with `__path__ = []`) poisons every later `from pkg.X import …`.
Python 3.12 importlib reads the parent package's `__spec__`; `MagicMock.__getattr__` raises
`AttributeError: __spec__` and collection aborts the whole gate. Stub with `types.ModuleType("pkg")`
and attach the names the loader needs as attributes. Reproduce: assign the old MagicMock, then import a
*different* submodule than the one the stub was written for — that is the collision CI actually hits.
`__path__ = []` only fixes "'pkg' is not a package"; it does not give `__spec__`.
After `exec_module` of the isolated file, **drop the stub** (`if sys.modules.get("pkg") is stub: del sys.modules["pkg"]`).
Leaving a `ModuleType` package in `sys.modules` makes importlib treat `pkg` as an empty package, so later tests fail with
`ModuleNotFoundError: No module named 'pkg.real_submodule'` — the `__spec__` error is gone and collection is still exit 2.

Rules:

1. **Load the script under test explicitly, and restore immediately.** Drop the contested names from
   `sys.modules`, put the script directory first on `sys.path`, import, then restore both **inside the same
   function in a `finally`**. Recipe: `references/test-import-isolation.md`.
2. **Restoring at teardown is not restoring.** A module-scoped fixture teardown runs long after collection, so
   every test module imported after yours still sees your `sys.modules` edits.
3. **Reproduce the collision before pushing, not after.** Run your new test file in one session together with
   the modules that import the contested name (and, to be exact, pre-import the shadowing package first). If
   that passes, the collection-order hazard is covered; a clean run of your file alone proves nothing.
4. **Never "fix" a correct test to satisfy the shadowing.** Change how the module is loaded, not what the
   assertion checks.
5. **Fix the module when the module is the broken side.** See "When production code, not the test, is the
   broken side" below - a test-side loader hides a module that cannot be imported the way the app imports it.

## When production code, not the test, is the broken side

If the failing import lives in production code (`scripts/x.py`, `pkg/fetcher.py`) and that module fails
whenever it is imported as a package member, fix the module. A test-side loader that works around it leaves
the module just as unimportable for every other caller.

```python
try:                       # package import: resolves against this module's own package
    from .utils import post_to_api, call_api
except ImportError:        # direct execution: no package context
    from utils import post_to_api, call_api
```

And guard any `sys.path.insert` in a *helper* the module imports:

```python
if __package__ in (None, ""):      # only when run as a script - the sole case it is needed for
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from config import API_BASE
else:
    from .config import API_BASE
```

An unconditional insert in a helper is a process-global side effect triggered by an import. It is what turns
one shadowed name into several: every later module that does `from config import DATA_DIR` now gets the wrong
file, and the errors name a *different* symbol each time.

## When pytest refuses to start at all: a duplicate plugin option

A second, unrelated way to get "zero tests ran": pytest exits **3** during argument parsing, before collection.

```
argparse.ArgumentError: argument --browser: conflicting option string: --browser
```

Two registrars are adding the same option — typically `pytest-playwright` alongside another plugin or a `conftest.py` that adds it. Nothing in the
repository is wrong, and uninstalling packages to "fix" it changes the environment for everyone.

1. Reproduce with the plugin disabled for that run only: `python -m pytest -p no:playwright tests/<a>.py tests/<b>.py -q`.
   If the option conflict disappears, that plugin is the duplicate registrar.
2. Report the **pass count**, not just the absence of the error — `17 passed` is evidence the suite ran; a clean exit with no tests is not.
3. Say plainly that this is an environment/config issue and is **not** caused by the branch under review. A green run under `-p no:<plugin>`
   proves the code; it does not prove the repo's own gate is healthy, and the duplicate registration still needs its own fix.

## Pitfalls

- **This failure is intermittent, so a green run does not clear it.** Whether it fires depends on collection
  order: the shadowing package only wins if some earlier module already imported it. A gate can fail a fifth of
  its runs with no code change in between, and re-running the same commit can pass. Treat a run-rate like
  "20 failures in 98 runs" as the fingerprint of an ordering bug, not flakiness to retry — and never rebut a
  collection failure with "it passed when I ran it".
- **Fixing one shadowing error usually reveals the next.** After the first `ImportError` clears, expect a
  second failure naming a different symbol from a different file - the insert that caused the first also
  re-pointed the second. Keep going until the gate is green; "it imports now" is not the finish line.
- **Assert resolution, not just import.** A probe that only reports "imported OK" misses a module that loads
  while `config` still points at the wrong file; the damage shows up in the next test module. Print
  `sys.path[0]` and `imported.__file__`.
- **A collection error aborts the entire gate.** One orphaned import stops every
  test across all test directories from running. Fixing it unblocks the whole
  gate, not just one test.
- **Don't delete without confirming replacement coverage.** The orphan's subject
  must be covered by other test files before deletion; otherwise you lose test
  coverage silently.
- **Use `git rm`, not `rm`.** Plain `rm` leaves the file tracked in git; the next
  checkout restores it and the collection error returns. `git rm` stages the deletion.
- **Hundreds of collection errors at once in a sparse worktree are missing files, not a broken suite.** A `git sparse-checkout` worktree materializes only the directories you named, so pytest aborts with `ModuleNotFoundError` for every module living outside them (a `tools/` helper a test imports, `alpha_engine/`). Add the package directory to the sparse set (`git sparse-checkout add tools`) and re-run - what remains after that is the real signal.
- **Find a Python that has pytest before concluding the suite is broken.** The default `python` on a host may lack pytest while another installed interpreter has it; a one-line `for p in ...; do "$p" -c "import pytest"; done` probe saves a confusing 'no tests ran'.
- **A collection error on one Python version fails both matrix legs.** `test (3.11)`
  and `test (3.12)` both die at collection; fixing once resolves both.
- **The removed symbol may live in a refactored module.** Check `tools/` and the
  module named in the error — the function may have moved to a different file
  or been inlined elsewhere. The symbol name in the ImportError is the search key.
- **A collection error on a PR that did not touch the failing file is still your gate.** Read the
  traceback's first test path; if it is not in the PR diff, grep `sys.modules[` assignments in other
  test modules rather than debugging the PR's YAML. Fix the stub (or isolate it in `finally`) on a
  branch from current main so every open PR's suite can collect.