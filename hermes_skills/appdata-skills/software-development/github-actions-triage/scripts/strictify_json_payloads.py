#!/usr/bin/env python3
"""Rewrite JSON payloads as STRICT JSON (NaN / Infinity -> null).

Use when a CI gate rejects committed data artifacts with
``not strict JSON (NaN)``: fix the producer separately (pass allow_nan=False and
map non-finite floats to None at write time), then run this once to repair what
is already committed.

Design rules that matter:
  * token-aware: a file without a bare ``NaN``/``Infinity`` value is not touched,
    so the diff stays at the files that are actually broken instead of the whole
    tree (re-serialising everything rewrites whitespace and produces a
    hundreds-of-files diff for a two-file defect);
  * lenient in, strict out: parse with ``parse_constant`` -> None, emit with
    ``allow_nan=False``, so the result is guaranteed browser-parseable;
  * ``--check`` writes nothing and exits 1 when anything is dirty, for CI/hooks.

Usage:
    python strictify_json_payloads.py --check data/ audit_dashboard/data/
    python strictify_json_payloads.py data/ audit_dashboard/data/
    python strictify_json_payloads.py --check specific/file.json
"""
from __future__ import annotations

import argparse
import json
import math
import numbers
import re
import sys
from pathlib import Path

# A non-finite token only counts as a VALUE: it must follow a JSON separator.
# ``"NaN handling note"`` inside a string is not a defect.
TOKEN = re.compile(r'[:,\[]\s*(?:-?Infinity|NaN)')


def clean(obj):
    """Recursively replace NaN / +-Infinity with None."""
    if isinstance(obj, bool):
        return obj
    if isinstance(obj, numbers.Real):
        try:
            f = float(obj)
        except (TypeError, ValueError):
            return None
        return f if math.isfinite(f) else None
    if isinstance(obj, dict):
        return {k: clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [clean(v) for v in obj]
    return obj


def strictify(path: Path, check_only: bool) -> str:
    raw = path.read_text(encoding="utf-8")
    if not TOKEN.search(raw):
        return "clean"
    try:
        obj = json.loads(raw, parse_constant=lambda _tok: None)
    except json.JSONDecodeError as exc:
        return f"SKIP (invalid): {exc}"
    text = json.dumps(clean(obj), indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    if text == raw:
        return "clean"
    if check_only:
        return "DIRTY"
    path.write_text(text, encoding="utf-8")
    return "rewritten"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("targets", nargs="+", help="JSON files and/or directories to scan")
    ap.add_argument("--check", action="store_true", help="report only; exit 1 if dirty")
    args = ap.parse_args()

    files: list[Path] = []
    for t in args.targets:
        p = Path(t)
        files.extend(sorted(p.glob("*.json")) if p.is_dir() else [p])

    dirty = 0
    for f in files:
        status = strictify(f, args.check)
        if status in ("DIRTY", "rewritten"):
            dirty += 1
            print(f"{status:9s} {f}")
    print(f"\n{len(files)} file(s) scanned, {dirty} need strictification")
    return 1 if (args.check and dirty) else 0


if __name__ == "__main__":
    sys.exit(main())
