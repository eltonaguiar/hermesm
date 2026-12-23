#!/usr/bin/env python3
"""Find the ways one source tree contradicts itself. No execution - it parses.

Three findings, all silent at runtime:
  duplicate_definition  a top-level def/class bound twice (the later wins; the earlier is dead code that reads as live)
  duplicate_dict_key    one dict literal setting the same constant string key twice (the later wins)
  shared_artifact       a docs/ path OPENED FOR WRITE by more than one tool (last writer wins, unrecorded)

    python self_collision_scan.py [--tools-dir DIR] [--json]
Exit 9 on any finding, 0 when clean.

Wire this AND its self-test into the daily contract as separate rows. The self-test must plant each class in a SCRATCH
copy of the tree (rewrite the tools-dir constant, append the defect there) so proving the detector cannot corrupt what
it audits; one case = one defect class = one assertion on the emitted kind.
"""
from __future__ import annotations
import argparse, ast, collections, json, os, re

HERE = os.path.dirname(os.path.abspath(__file__))


def duplicate_definitions(tree):
    seen = collections.defaultdict(list)
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            seen[node.name].append(node.lineno)
    return {name: lines for name, lines in seen.items() if len(lines) > 1}


def duplicate_dict_keys(tree):
    out = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Dict):
            continue
        at = {}
        for k in node.keys:
            if isinstance(k, ast.Constant) and isinstance(k.value, str):
                if k.value in at:
                    out.append((k.value, at[k.value], k.lineno))
                at[k.value] = k.lineno
    return out


def write_mode(call):
    """Mode of an open() call, or '' - the operation decides, never a mention of the path."""
    mode = ""
    if len(call.args) > 1 and isinstance(call.args[1], ast.Constant):
        mode = str(call.args[1].value)
    for kw in call.keywords:
        if kw.arg == "mode" and isinstance(kw.value, ast.Constant):
            mode = str(kw.value.value)
    return mode


def shared_artifacts(tools_dir):
    writers = collections.defaultdict(set)
    for f in sorted(os.listdir(tools_dir)):
        if not f.endswith(".py"):
            continue
        try:
            tree = ast.parse(open(os.path.join(tools_dir, f), encoding="utf-8", errors="replace").read())
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            if (getattr(node.func, "id", None) or getattr(node.func, "attr", None)) != "open":
                continue
            if not node.args or not isinstance(node.args[0], ast.Constant):
                continue
            path = node.args[0].value
            if not isinstance(path, str) or not path.startswith("docs/"):
                continue
            if any(ch in write_mode(node) for ch in "wa+"):
                writers[path].add(f)
    return {p: sorted(v) for p, v in writers.items() if len(v) > 1}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tools-dir", default=os.path.join(os.path.dirname(HERE), "tools"))
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    findings = []
    for f in sorted(os.listdir(a.tools_dir)):
        if not f.endswith(".py"):
            continue
        try:
            tree = ast.parse(open(os.path.join(a.tools_dir, f), encoding="utf-8", errors="replace").read())
        except SyntaxError as exc:
            findings.append({"kind": "syntax", "file": f, "detail": str(exc)})
            continue
        for name, lines in duplicate_definitions(tree).items():
            findings.append({"kind": "duplicate_definition", "file": f, "name": name, "lines": lines,
                             "detail": f"{name} defined {len(lines)} times; the last wins"})
        for key, first, again in duplicate_dict_keys(tree):
            findings.append({"kind": "duplicate_dict_key", "file": f, "key": key, "lines": [first, again],
                             "detail": f"key {key!r} set twice in one literal; the last wins"})
    for path, writers in shared_artifacts(a.tools_dir).items():
        findings.append({"kind": "shared_artifact", "path": path, "writers": writers,
                         "detail": f"{path} written by {len(writers)} tools: {', '.join(writers)}"})
    if a.json:
        print(json.dumps({"schema": "self_collisions/v1", "findings": findings}, indent=1))
    print(f"self-collisions: {len(findings)} finding(s)")
    for fi in findings:
        print(f"  {fi['kind']:22s} {fi.get('file') or fi.get('path')} - {fi['detail']}")
    return 9 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
