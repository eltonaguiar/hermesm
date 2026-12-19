# Fix: hermesm option 15 crash + launcher/path audit (2026-12-19)

## What was broken

1. **Crash (option 15, Local AI status):** `ai_status.py:159`
   `AttributeError: 'str' object has no attribute 'get'`
   Root cause: port 8000 is OpenHands (not vLLM). `/v1/models` returns the
   web-UI HTML page, `_get()` returns it as a string, and the detail lambda
   called `(b or {}).get("data")` — a non-empty string is truthy, so `.get`
   was called on the string. Same latent bug in the lmstudio / llama.cpp /
   ollama lambdas.
2. **Path mismatch:** `local_ai_status_menu()` and `hermesm ai` looked for
   `ai_status.py` next to `hermes_menu.py`, but the file lives in
   `maintenance/`. The live copy in `~/repos` happened to have a stray
   root-level `ai_status.py`; the repo copy at `~/hermesm` did not, so the
   repo checkout would have printed "Missing".
3. **Broken launchers:** `~/hermesm/bin/*` pointed at `bin/*.py` (does not
   exist — the .py entry points are in the repo root), and `~/bin/hermesmenu`
   / `~/bin/hermes_menu` pointed at `~/hermesmenu.py` / `~/hermes_menu.py`
   in the home root, which do not exist.

## What changed

- `maintenance/ai_status.py` (+ copies in `~/repos/ai_status.py`,
  `~/repos/maintenance/ai_status.py`): the four detail lambdas now use
  `(b if isinstance(b, dict) else {})` before `.get(...)`, so HTML/text
  responses degrade to `{"models": []}` instead of crashing.
- `hermes_menu.py`: `_local_script()` now searches here/, maintenance/,
  hermesm/, hermesm/maintenance/, ~/hermesm/, ~/hermesm/maintenance/ — so
  `ai_status.py`, `coms_status.py`, `coms_dashboard.py` resolve from either
  checkout root (`~/repos` live install or `~/hermesm` git repo).
  `hermesm ai` CLI now uses `_local_script("ai_status.py")` too.
- `bin/hermesm`, `bin/hermesmenu`, `bin/hermes_menu` (+ .bat): point at
  `../*.py` (repo root). `bin/hermesm.bat` keeps the python3/python/Py314
  fallback chain.
- `~/bin/hermesmenu`, `~/bin/hermes_menu` (+ .bat): repointed at
  `C:/Users/zerou/repos/` (the live install `~/bin/hermesm` already used).
  Added `~/repos/hermesmenu.py` alias entry point.

## Verification

- `python -m py_compile` on hermes_menu.py, hermesm.py, hermesmenu.py,
  ai_status.py, all maintenance/*.py, coms_*.py, tools/*.py in both
  `~/repos` and `~/hermesm` — all clean.
- Reproduced crash with a monkeypatched HTML-returning probe, then confirmed
  the fixed code returns empty model lists.
- Ran `hermesm ai --no-remote --watch 1` and menu option 15 — completes,
  reports vllm "up / none reported" (port 8000 is OpenHands HTML), exit 0.
- Smoke-tested menu options 14 (COMS), 16 (FreezeWatch), 18 (patch-mini,
  reports OK), 19 (health), 20 (sessions) — all enter and exit cleanly.
- Smoke-tested every launcher: `hermesm`, `hermesmenu`, `hermes_menu`,
  `~/hermesm/bin/hermesm`, `~/hermesm/bin/hermesmenu` — all open the menu.
