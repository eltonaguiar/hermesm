# Menu UTF-8 subprocess fix (2026-12-19)

## What was broken

Menu option 11 ("Provider / model / auth status") crashed with:

```
UnicodeDecodeError: 'charmap' codec can't decode byte 0x90 in position 166
```

Trace: `threading.py` -> `subprocess.py` -> `encodings/cp1252.py`. The
`hermes auth list` command emits UTF-8 output containing `←` (`e2 86 90`),
but the menu captured it with `subprocess.run(..., text=True)` and no
explicit `encoding=`. On Windows, `text=True` without `encoding=` defaults
to the locale codepage (cp1252), so the UTF-8 arrow crashed the reader
thread.

## What changed

`hermes_menu.py`: every subprocess capture site now passes
`encoding="utf-8", errors="replace"` alongside `text=True` — 14 sites
(`_capture`, `_run_capture`, `run_hermes_command`, WhatsApp bridge/npm
checks, sessions discard/prune, `venv_sync_check`, `restart_desktop_app`,
etc.). One site (npm install) already had a trailing `encoding=`; the patch
was normalised there so there is exactly one encoding kwarg per call.

This branch is isolated on purpose: the pre-existing uncommitted
`tools/openhands_server_manager.py` rewrite and the `openhands_server_manager()`
candidate-path change in `hermes_menu.py` are **not** in this diff. They stay
in the working tree untouched.

## How it was verified

- `python -m py_compile hermes_menu.py` — OK on both checkouts
  (`~/hermesm/` and `~/repos/`, the live one via `~/bin/hermesm`).
- Direct capture: `hermes auth list` via `_run_capture` returns rc 0 with the
  `←` arrow intact.
- End-to-end: menu option 11 prints config model/provider/retention,
  `state.db` size, and the full auth list with no crash.

## Note for reviewers

`text=True` + explicit `encoding` follows the same pattern the file already
used at the npm-install call. `errors="replace"` guarantees a bad byte can
never crash the menu again, at the cost of a replacement glyph in the worst
case.
