#!/usr/bin/env python3
"""Patch the local mini-swe-agent install so lone UTF-16 surrogates do not crash it.

Upstream issue: https://github.com/SWE-agent/mini-swe-agent/issues/1116
Fork branch:    https://github.com/eltonaguiar/mini-swe-agent/tree/fix/1116-lone-surrogate-encode

What it does (idempotent; marker file: minisweagent/utils/.surrogate-patch):
  - adds   minisweagent/utils/text.py        (clean_surrogates, contains_surrogate, safe_write_text)
  - patches minisweagent/__init__.py        (PYTHONIOENCODING=utf-8 + stdout/stderr errors="replace")
  - patches minisweagent/agents/default.py   save() writes utf-8/replace with cleaned JSON
  - patches minisweagent/agents/interactive.py  clean_surrogates() before console.print(content)
  - patches minisweagent/agents/utils/prompt_user.py  lazy PromptSession + clean_surrogates(r)
  - patches minisweagent/run/mini.py         clean_surrogates() on the --task string

Usage:
  hermesm patch-mini [--dry-run] [--verify] [--target PATH]

Exit codes: 0 = patched/already patched, 1 = patch failed, 2 = usage error.
A pip reinstall or upgrade of mini-swe-agent overwrites the patch; run this again.
"""
from __future__ import annotations

import argparse
import importlib.util
import pathlib
import sys

MARK = "mini-surrogate-patch-20261216"
MARKER_NAME = ".surrogate-patch"

TEXT_PY = '''"""Text helpers that make lone UTF-16 surrogates safe for the terminal.

mini-swe-agent issue #1116: a pasted or tool-returned string can carry lone
surrogates (U+D800..U+DFFF). Encoding such text as UTF-8 raises
UnicodeEncodeError: surrogates not allowed and ends the run / drops the
trajectory. These helpers replace lone surrogates with U+FFFD and join valid
pairs; they never raise.
"""


def contains_surrogate(text) -> bool:
    """True when *text* has any surrogate code point."""
    return isinstance(text, str) and any(0xD800 <= ord(ch) <= 0xDFFF for ch in text)


def clean_surrogates(text):
    """Replace lone surrogates and join valid pairs. Never raises."""
    if not isinstance(text, str) or not any(0xD800 <= ord(ch) <= 0xDFFF for ch in text):
        return text
    out = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        o = ord(ch)
        if 0xD800 <= o <= 0xDBFF:
            if i + 1 < n and 0xDC00 <= ord(text[i + 1]) <= 0xDFFF:
                out.append(chr(0x10000 + ((o - 0xD800) << 10) + (ord(text[i + 1]) - 0xDC00)))
                i += 2
                continue
            out.append("\\ufffd")
        elif 0xDC00 <= o <= 0xDFFF:
            out.append("\\ufffd")
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def safe_write_text(path, text, encoding: str = "utf-8") -> None:
    """Write *text* with replacement so a lone surrogate never raises."""
    from pathlib import Path

    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(clean_surrogates(text), encoding=encoding, errors="replace")
'''

LAZY_PROMPT_PY = '''from prompt_toolkit.formatted_text.html import HTML
from prompt_toolkit.history import FileHistory
from prompt_toolkit.shortcuts import PromptSession

from minisweagent import global_config_dir
from minisweagent.utils.text import clean_surrogates


class _LazyPromptSession:
    """Build the PromptSession on first use.

    prompt_toolkit constructs Win32Output at PromptSession() time, which raises
    NoConsoleScreenBufferError when no Windows console buffer exists (pipes,
    service hosts, non-interactive CI). Building it lazily keeps ``import
    minisweagent`` and every non-interactive path working.
    """

    def __init__(self, **kwargs):
        self._kwargs = kwargs
        self._session = None

    def _get(self) -> PromptSession:
        if self._session is None:
            self._session = PromptSession(**self._kwargs)
        return self._session

    def prompt(self, *args, **kwargs):
        r = self._get().prompt(*args, **kwargs)
        return clean_surrogates(r) if isinstance(r, str) else r

    def __getattr__(self, name):
        return getattr(self._get(), name)


_history = FileHistory(global_config_dir / "interactive_history.txt")
prompt_session = _LazyPromptSession(history=_history)
_multiline_prompt_session = _LazyPromptSession(history=_history, multiline=True)


def _multiline_prompt() -> str:
    return _multiline_prompt_session.prompt(
        "",
        bottom_toolbar=HTML(
            "Submit message: <b fg='yellow' bg='black'>Esc, then Enter</b> | "
            "Navigate history: <b fg='yellow' bg='black'>Arrow Up/Down</b> | "
            "Search history: <b fg='yellow' bg='black'>Ctrl+R</b>"
        ),
    )
'''


def default_target() -> pathlib.Path:
    """Locate the installed minisweagent package."""
    try:
        spec = importlib.util.find_spec("minisweagent")
        if spec and spec.origin:
            return pathlib.Path(spec.origin).resolve().parent
    except Exception:
        pass
    for base in (pathlib.Path.home() / "AppData" / "Local" / "Programs" / "Python",):
        for cand in base.glob("Python*/Lib/site-packages/minisweagent"):
            return cand
    raise FileNotFoundError("minisweagent is not installed")


def _find(sp: pathlib.Path, *candidates: str):
    for c in candidates:
        p = sp / c
        if p.exists():
            return p
    return None


def _read(p: pathlib.Path) -> str:
    return p.read_text(encoding="utf-8")


def _write(p: pathlib.Path, s: str, dry: bool) -> None:
    if dry:
        print("would write", p)
        return
    p.write_text(s, encoding="utf-8", newline="\n")
    print("patched", p)


def _patch_one(path: pathlib.Path, s: str, old: str, new: str, dry: bool) -> tuple[str, bool]:
    if old not in s:
        return s, False
    _write(path, s.replace(old, new, 1), dry)
    return s.replace(old, new, 1), True


def patch(target: pathlib.Path | None = None, dry_run: bool = False) -> int:
    sp = pathlib.Path(target) if target else default_target()
    if not sp.is_dir():
        print("ERROR: not a minisweagent package dir:", sp)
        return 1
    marker = sp / "utils" / MARKER_NAME
    if marker.exists():
        print("already patched:", sp)
        return 0

    # 1) utils/text.py
    text_py = sp / "utils" / "text.py"
    if not text_py.exists():
        if dry_run:
            print("would create", text_py)
        else:
            text_py.write_text(TEXT_PY, encoding="utf-8", newline="\n")
            print("created", text_py)

    # 2) __init__.py: stdio reconfigure at import
    init = sp / "__init__.py"
    s = _read(init)
    if MARK not in s:
        old = 'global_config_file = Path(global_config_dir) / ".env"\n'
        new = old + (
            "\n# A lone UTF-16 surrogate (U+D800..U+DFFF) in model/tool text raises\n"
            "# UnicodeEncodeError from rich.Console.print (strict UTF-8) and from the\n"
            "# trajectory save. Make stdio utf-8/replace at import.\n"
            'if not os.getenv("PYTHONIOENCODING"):\n'
            '    os.environ["PYTHONIOENCODING"] = "utf-8"\n'
            "for _stream in (_sys.stdout, _sys.stderr):\n"
            "    try:\n"
            '        _stream.reconfigure(encoding="utf-8", errors="replace")\n'
            "    except Exception:\n"
            "        pass\n"
            "  # " + MARK + "\n"
        )
        if old in s:
            if "import sys as _sys" not in s:
                s = s.replace("import os\n", "import os\nimport sys as _sys\n", 1)
            s, _ = _patch_one(init, s, old, new, dry_run)
        else:
            print("ERROR: __init__.py anchor not found (version changed?)")
            return 1

    # 3) agents/default.py: save()
    p = sp / "agents" / "default.py"
    s = _read(p)
    if "clean_surrogates(json.dumps(" not in s:
        old = "from minisweagent.utils.serialize import recursive_merge"
        if old in s and "from minisweagent.utils.text import clean_surrogates" not in s:
            s, _ = _patch_one(p, s, old, "from minisweagent.utils.serialize import recursive_merge\nfrom minisweagent.utils.text import clean_surrogates", dry_run)
        old = "            path.write_text(json.dumps(data, indent=2))"
        new = (
            "            # never raise on a lone surrogate in the trajectory: write U+FFFD instead\n"
            "            path.write_text(\n"
            "                clean_surrogates(json.dumps(data, indent=2, default=str, ensure_ascii=False)),\n"
            '                encoding="utf-8",\n'
            '                errors="replace",\n'
            "            )  # " + MARK
        )
        if old in s:
            s, _ = _patch_one(p, s, old, new, dry_run)
        else:
            print("ERROR: default.py save anchor not found")
            return 1

    # 4) agents/interactive.py: console.print(content)
    p = sp / "agents" / "interactive.py"
    s = _read(p)
    if "clean_surrogates(content)" not in s:
        old = "from minisweagent.models.utils.content_string import get_content_string"
        if old in s and "from minisweagent.utils.text import clean_surrogates" not in s:
            s, _ = _patch_one(p, s, old, old + "\nfrom minisweagent.utils.text import clean_surrogates", dry_run)
        old = "console.print(content, highlight=False, markup=False)"
        new = "console.print(clean_surrogates(content), highlight=False, markup=False)"
        if old in s:
            s, _ = _patch_one(p, s, old, new, dry_run)
        else:
            print("ERROR: interactive.py print anchor not found")
            return 1

    # 5) agents/utils/prompt_user.py: lazy session (upstream 2.4.6 has no lazy class)
    p = sp / "agents" / "utils" / "prompt_user.py"
    s = _read(p)
    if "_LazyPromptSession" not in s:
        if dry_run:
            print("would rewrite", p)
        else:
            p.write_text(LAZY_PROMPT_PY, encoding="utf-8", newline="\n")
            print("patched", p)

    # 6) run/mini.py: clean the task string
    p = sp / "run" / "mini.py"
    s = _read(p)
    if "clean_surrogates" not in s:
        old = "from minisweagent.utils.serialize import UNSET, recursive_merge"
        if old in s:
            s, _ = _patch_one(p, s, old, old + "\nfrom minisweagent.utils.text import clean_surrogates", dry_run)
        old = '    if (run_task := config.get("run", {}).get("task", UNSET)) is UNSET:'
        new = (
            '    _task = config.get("run", {}).get("task", UNSET)\n'
            "    if isinstance(_task, str):\n"
            '        config["run"]["task"] = clean_surrogates(_task)\n'
            + old
        )
        if old in s:
            s, _ = _patch_one(p, s, old, new, dry_run)
        else:
            print("ERROR: mini.py task anchor not found")
            return 1

    if dry_run:
        print("dry run; nothing written")
        return 0
    marker.write_text(MARK, encoding="utf-8")
    print("done. Re-run after any pip upgrade of mini-swe-agent.")
    return 0


def verify(target: pathlib.Path | None = None) -> int:
    """Import the patched package and confirm the helpers behave."""
    sp = pathlib.Path(target) if target else default_target()
    marker = sp / "utils" / MARKER_NAME
    if not marker.exists():
        print("not patched:", sp)
        return 1
    code = (
        "import sys, minisweagent\n"
        "from minisweagent.utils.text import clean_surrogates\n"
        "print('stdout', sys.stdout.encoding, sys.stdout.errors)\n"
        "assert clean_surrogates('a \\ud83d b') == 'a \\ufffd b'\n"
        "sys.stdout.write('x \\ud83d y'); sys.stdout.flush()\n"
    )
    import os
    import subprocess

    env = dict(os.environ)
    env.pop("PYTHONIOENCODING", None)
    env["PYTHONPATH"] = str(sp.parent) + os.pathsep + env.get("PYTHONPATH", "")
    env["MSWEA_SILENT_STARTUP"] = "1"
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=env, timeout=60)
    print(r.stdout.strip())
    if r.returncode != 0:
        print("verify FAILED:", r.stderr.strip()[-300:])
        return 1
    print("verify OK (lone surrogate printed without UnicodeEncodeError)")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="hermesm patch-mini", description="Patch local mini-swe-agent for lone-surrogate safety (#1116)")
    ap.add_argument("--dry-run", action="store_true", help="show what would change; write nothing")
    ap.add_argument("--verify", action="store_true", help="check the installed package after patching")
    ap.add_argument("--target", default=None, help="minisweagent package directory (default: the installed one)")
    args = ap.parse_args(argv)
    rc = patch(pathlib.Path(args.target) if args.target else None, dry_run=args.dry_run)
    if rc == 0 and args.verify:
        rc = verify(pathlib.Path(args.target) if args.target else None)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
