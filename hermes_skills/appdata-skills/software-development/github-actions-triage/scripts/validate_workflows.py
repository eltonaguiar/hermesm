#!/usr/bin/env python3
"""Validate every GitHub Actions workflow locally, before spending a run on it.

Catches the two failure families that both surface as `conclusion: failure` with
ZERO jobs and no job log to read:

  1. invalid YAML  -> yaml.safe_load raises with line/col (this is the whole diagnosis)
  2. broken shell in a run: block -> bash -n on the extracted script fails

It also flags the corruption class seen in the wild: an escape sequence expanded
into a REAL newline inside a `run: |` block scalar, which leaves a line ending in
an unterminated quote or a lone backslash and terminates the scalar mid-command.

Usage:
    python validate_workflows.py [repo_path] [-q]

exit 0 = every workflow parses and every run block is valid shell

exit 1 = at least one problem (details on stdout)
"""

import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml


DANGLING = re.compile(r"(?:'|\\|\|\s*')\s*$")


def workflow_files(repo: Path):
    base = repo / ".github" / "workflows"
    if not base.is_dir():
        return []
    out = []
    for pat in ("*.yml", "*.yaml"):
        out.extend(sorted(base.glob(pat)))
    return out


def iter_run_blocks(node, path=""):
    """Yield (label, script) for every `run:` value anywhere in the document."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "run" and isinstance(v, str):
                yield path or "run", v
            else:
                yield from iter_run_blocks(v, f"{path}.{k}" if path else str(k))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from iter_run_blocks(v, f"{path}[{i}]")


def shell_ok(script: str):
    """bash -n the script without ever running it."""
    with tempfile.NamedTemporaryFile("w", suffix=".sh", delete=False, newline="\n") as fh:
        fh.write(script if script.endswith("\n") else script + "\n")
        tmp = fh.name
    try:
        return subprocess.run(
            ["bash", "-n", tmp], capture_output=True, text=True, timeout=20
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        class Fake:
            returncode = 1
            stderr = f"bash -n unavailable: {exc}"
        return Fake()
    finally:
        Path(tmp).unlink(missing_ok=True)


def suspicious_lines(text: str):
    """Lines that look like a block scalar broken by an expanded escape sequence."""
    hits = []
    lines = text.splitlines()
    for i, line in enumerate(lines, 1):
        if DANGLING.search(line):
            nxt = lines[i] if i < len(lines) else ""
            if nxt and not nxt.startswith((" ", "\t")):
                hits.append((i, line.strip()[:90], nxt.strip()[:60]))
    return hits


def check(path: Path, quiet=False):
    problems = []
    raw = path.read_text(encoding="utf-8", errors="replace")
    try:
        doc = yaml.safe_load(raw)
    except yaml.YAMLError as exc:
        problems.append(f"YAML: {str(exc).splitlines()[0]}")
        for i, line, nxt in suspicious_lines(raw):
            problems.append(
                f"  suspicious line {i}: ends {line!r} -> next starts at col 0 {nxt!r}"
            )
        return problems

    runs = list(iter_run_blocks(doc))
    for label, script in runs:
        res = shell_ok(script)
        if res.returncode != 0:
            first = (res.stderr or "").strip().splitlines()
            detail = "; ".join(first[:2]) if first else "syntax error"
            problems.append(f"shell ({label}): {detail}")

    for i, line, nxt in suspicious_lines(raw):
        problems.append(
            f"corruption pattern at line {i}: ends {line!r} -> next starts at col 0 {nxt!r}"
        )

    if not quiet:
        print(f"    {len(runs)} run block(s) checked")
    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("repo", nargs="?", default=".")
    ap.add_argument("-q", "--quiet", action="store_true")
    args = ap.parse_args()

    repo = Path(args.repo).resolve()
    files = workflow_files(repo)
    if not files:
        print(f"no workflows under {repo / '.github' / 'workflows'}")
        return 0

    bad = 0
    for f in files:
        rel = f.relative_to(repo)
        print(f"[{rel}]")
        problems = check(f, args.quiet)
        if problems:
            bad += 1
            for p in problems:
                print(f"  FAIL {p}")
        else:
            print("  ok")

    print(f"\n{len(files)} workflow(s), {bad} with problems")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
