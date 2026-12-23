# Isolating test imports that collide with repo-level modules

Use when a test needs to load a **script** (a `.py` file that is not an importable package) and that script
does `from utils import …` / `from config import …` against a top-level module name the repo also owns at the
root.

## Which import style is failing

```bash
# two different files claiming the same top-level name
ls utils/__init__.py config.py 2>/dev/null
git ls-tree -r --name-only origin/main | grep -E '(^|/)config\.py$|(^|/)utils\.py$'
```

In CI, the failure looks like one of:

- `ImportError: cannot import name '<symbol>' from '<name>'` and the path in the message is the file you did
  NOT mean (e.g. `.../scripts/config.py`) → the wrong module was cached, or the wrong dir was first on path.
- `ModuleNotFoundError: No module named '<name>'` → neither candidate was importable from the cwd pytest used.

## The loader

```python
# tests/_script_imports.py
from __future__ import annotations
import importlib, sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
_NAMES = ("utils", "config")          # every top-level name the scripts import


def load_script(stem: str):
    """Import scripts/<stem>.py, leaving sys.modules exactly as we found it."""
    saved_path = list(sys.path)
    saved = {n: sys.modules.pop(n, None) for n in _NAMES}
    sys.path.insert(0, str(SCRIPTS_DIR))
    try:
        module = importlib.import_module(stem)
    finally:                            # MUST be here, not in a fixture teardown
        sys.path[:] = saved_path
        for n in _NAMES:
            sys.modules.pop(n, None)
            if saved[n] is not None:
                sys.modules[n] = saved[n]
    return module
```

Usage: `_MOD = load_script("kelly_sizer")` at module level (no prior import of `scripts.kelly_sizer`).
The returned module keeps its own references, so nothing downstream needs the cache to stay.

## Proving it — reproduce the collection order

pytest imports all test modules before running any of them, so the only meaningful test is the
combination:

```bash
# your new file + modules that import the contested name, one session
python -m pytest tests/test_<yours>.py tests/test_<config-user>.py -q

# and the cached-package variant, which is what CI actually does
python -c "import sys; sys.path.insert(0,'.'); import utils; \
import pytest; sys.exit(pytest.main(['tests/test_<yours>.py','tests/test_<config-user>.py','-q']))"
```

Both must pass. Passing the first and skipping the second is how a module-shadowing regression ships.

## Fixing the module instead (preferred when production code is the broken side)

The loader above is for a test that must exercise a script wholesale. If instead the module itself is
unimportable as a package member, repair the module:

```python
try:
    from .utils import post_to_api, call_api
    from .config import API_BASE, ADMIN_KEY
except ImportError:
    from utils import post_to_api, call_api
    from config import API_BASE, ADMIN_KEY
```

and guard the helper's path insert, which is usually the real culprit:

```python
if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from config import API_BASE, ADMIN_KEY
else:
    from .config import API_BASE, ADMIN_KEY
```

### Proving it without running the whole suite

Replicate the ordering pytest produces, and assert *resolution*, not just that the import returned:

```bash
python - <<'PY'
import sys, os, types
root = os.getcwd()
sys.path.insert(0, root); sys.path.append(os.path.join(root, "alpha_engine"))
for n in ("yfinance", "numpy"):           # stub heavy third-party deps
    m = types.ModuleType(n); m.download = lambda *a, **k: None; sys.modules.setdefault(n, m)
import utils                              # the root package pytest has already loaded
__import__("scripts.hmm_regime", fromlist=["*"])
import config
print("sys.path[0]:", sys.path[0])
print("config ->", config.__file__)
PY
```

Run it against the pristine copy first: it should fail with the same message and the same path as CI
(byte-identical is the bar for "I reproduced it"). Then against the patch, and require `sys.path[0]` to be the
repo root and `config.__file__` to be the intended file. Also run the script directly (`python scripts/x.py`)
to confirm the `__package__` fallback branch still works.

## Package stub: ModuleType, never MagicMock

Do not put a `MagicMock` in `sys.modules` as a stand-in for a real package. Importlib looks up
`__spec__` on the parent; MagicMock raises `AttributeError: __spec__` and collection dies on the
*next* test that does `from that_package.sub import …` — often a file the stub author never ran.

```python
import types
from unittest.mock import MagicMock

stub = types.ModuleType("heavy_pkg")   # has a real __spec__
stub.__path__ = []
stub.SomeClass = MagicMock
sys.modules["heavy_pkg"] = stub
```

Prove the old shape fails before shipping the new one: `sys.modules["heavy_pkg"] = MagicMock(); from heavy_pkg.other_mod import x` must raise `__spec__`. Setting only `__path__` is not enough.

After the isolated `exec_module` (or `load_script`) returns, delete the stub from `sys.modules` if it is still yours. A leftover `types.ModuleType("heavy_pkg")` with `__path__ = []` satisfies `__spec__` but hides the real package tree: the next collected file then raises `ModuleNotFoundError: No module named 'heavy_pkg.other_mod'`. Collection still exits 2. Reproduce that second failure on the ModuleType stub *before* claiming the MagicMock swap is enough.

## Checklist

- [ ] contested top-level names enumerated from the script's own imports, not guessed
- [ ] restoration in `finally`, inside the loader
- [ ] new test file run together with a module that imports the contested name
- [ ] the cached-package variant run too
- [ ] no assertion weakened to make any of it pass
