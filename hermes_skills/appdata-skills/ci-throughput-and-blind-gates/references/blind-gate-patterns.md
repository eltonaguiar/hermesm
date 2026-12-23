# Code shapes that make a gate stop checking

A gate that cannot fail is not a gate. When a check has been green for a long time, verify it can still see what
it claims to see — the effect must appear in the log, not only in the conclusion.

## Guarded import with a `None` fallback

```python
try:
    from pkg.mod import compute
    except ImportError:
        compute = None  # "verification disabled"
```

A missing dependency then disables the check while the run stays green. Fix the dependency **and** add a step that
asserts the guard did not fire: exit non-zero when the symbol is `None`, print a success line when it is not. The
success line is what makes the fix visible in a green run, which the conclusion alone can never show.

## Install and stage masking

`pip install ... || true`, `continue-on-error: true`, and `try/except` wrapped around a pipeline stage all convert a
broken dependency or source into a quiet no-op. Prefer a hard failure, or an explicit `::notice::` naming what was
skipped.

## Flags read at import time

```python
_X_DISABLED = os.getenv("X_DISABLED", "0") == "1"   # frozen at import
```

Two consequences, both real: the documented rollback does nothing in a process that already imported the module
(so an operator must restart mid-incident), and tests become import-order dependent — `importlib.reload(caller)`
cannot re-read a constant a *dependency* already froze. Read flags at call time, matching any sibling that already
does (`os.environ.get(...)` inside the function). Behaviour is unchanged for a steady environment.

## Sources invoked unconditionally that need a secret

A scraper/API stage guarded only by `except Exception: return []` is indistinguishable from a quiet one. Gate it on
the secret's presence, print `SKIPPED, <KEY> not set`, and keep the result counter at 0 so downstream counts keep
their shape. Check the output artefact's commit age to separate "dead" from "produced nothing this run".

## Verdict fields nobody reads

A gate whose verdict is published but never consumed by the publish path is decorative. Trace the value to the
consumer before calling it a gate.

## Parallelising a test suite

Before splitting a serial suite across workers, confirm the tests are hermetic. Symptoms of shared state: failures
that name one test's expectation but another module's reason, or `ImportError: module X not in sys.modules` after a
reload. File-level distribution (`--dist loadfile`) keeps a *file* on one worker but does not isolate state that
crosses files, so it will not fix them.

Measure the win before shipping it: serial 409 s → two workers 311 s is ~25%, not the ~50% that would justify the
risk. A useful design keeps **one serial leg authoritative** and parallelises the other, so contamination shows up
as a leg divergence in a single run instead of shipping a flaky gate.
