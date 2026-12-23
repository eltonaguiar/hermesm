#!/usr/bin/env python3
"""Detect gates that a precondition can skip: a loop that can exit before it classifies.

Two checks, deliberately different in scope (see references/gate-layering-and-pbo.md #5):

  1. ORDERING (scoped, default one function) - a `continue` / non-trivial `return` inside a
     loop body may not appear before the first `<row>["status"] = ...` in that same body.
     Nested loops are not descended into, so an inner loop's legitimate exits are not
     charged to the outer one.
  2. DECLARED-FIELD EXITS (module-wide) - `except <Name>Error: ... continue` inside any
     function that assigns a status. A named error the *submitter* can trigger (an omitted
     declared field raises it) is an opt-out from every gate below it.

Precision matters more than reach: a blanket rule over a 178-function module measured
129 hits with exactly 1 real defect. Keep check 1 scoped; keep check 2 narrow.

Prove it in both directions before trusting it:
    python check_gate_bypass.py path/to/strategy_hub.py          # exit 1, names real lines
    python check_gate_bypass.py well_ordered_module.py          # exit 0

Exit 0 clean / 1 findings / 2 unreadable or function not found.

Usage:
    python check_gate_bypass.py <file.py> [--func NAME] [--status-key status]
"""
from __future__ import annotations

import argparse
import ast
import sys


def is_status_assign(node, key):
    """True for `<row>['status'] = ...` / `<row>[STATUS] = ...`."""
    if not isinstance(node, ast.Assign):
        return False
    for tgt in node.targets:
        if isinstance(tgt, ast.Subscript):
            sl = tgt.slice
            val = getattr(sl, "value", getattr(sl, "s", None))
            if isinstance(val, str) and val == key:
                return True
    return False


def loop_body_nodes(loop):
    """Nodes in the loop's own body - nested loops are not traversed."""
    stack = list(loop.body)
    while stack:
        n = stack.pop(0)
        yield n
        for child in ast.iter_child_nodes(n):
            if isinstance(child, (ast.For, ast.AsyncFor, ast.While)):
                continue
            stack.append(child)


def check_ordering(tree, func_name, key):
    fn = next((n for n in ast.walk(tree)
               if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == func_name), None)
    if fn is None:
        return None
    problems = []
    loops = [n for n in ast.walk(fn) if isinstance(n, (ast.For, ast.AsyncFor))]
    for loop in loops:
        first_status = next((n.lineno for n in loop_body_nodes(loop) if is_status_assign(n, key)), None)
        for n in loop_body_nodes(loop):
            if isinstance(n, ast.Continue) and (first_status is None or n.lineno < first_status):
                problems.append(f"line {n.lineno}: `continue` precedes the first {key!r} assignment "
                                f"(line {first_status or 'never'}) - this row is never classified")
            if isinstance(n, ast.Return) and n.value is not None and (
                    first_status is None or n.lineno < first_status):
                problems.append(f"line {n.lineno}: `return` before the first {key!r} assignment "
                                f"(line {first_status or 'never'})")
    return problems


def assigns_status(fn, key):
    return any(is_status_assign(n, key) for n in ast.walk(fn))


def check_declared_field_exits(tree, key):
    """`except <Name>Error: ... continue` inside a status-assigning function."""
    out = []
    for fn in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
        if not assigns_status(fn, key):
            continue
        for eh in [n for n in ast.walk(fn) if isinstance(n, ast.ExceptHandler)]:
            if not any(isinstance(x, ast.Continue) for x in ast.walk(eh)):
                continue
            name = (eh.type.id if isinstance(eh.type, ast.Name)
                    else (ast.unparse(eh.type) if eh.type else "bare"))
            if name.endswith("Error"):
                out.append(f"{fn.name}() line {eh.lineno}: except {name} -> continue skips every "
                           f"{key!r} assignment below it")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--func", default="reclassify_from_trades")
    ap.add_argument("--status-key", default="status")
    a = ap.parse_args(argv)

    try:
        tree = ast.parse(open(a.path, encoding="utf-8", errors="replace").read())
    except (OSError, SyntaxError) as exc:
        print(f"GATE_BYPASS unreadable: {exc}")
        return 2

    ordering = check_ordering(tree, a.func, a.status_key)
    declared = check_declared_field_exits(tree, a.status_key)

    if ordering is None:
        print(f"GATE_BYPASS func-not-found: {a.func}()")
        return 2

    if not ordering and not declared:
        print(f"GATE_BYPASS_OK {a.path}")
        return 0

    print(f"GATE_BYPASS_FAIL {a.path}")
    for p in ordering:
        print("  [ordering] " + p)
    for p in declared:
        print("  [declared-field] " + p)
    return 1


if __name__ == "__main__":
    sys.exit(main())
