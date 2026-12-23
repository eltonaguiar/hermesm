#!/usr/bin/env python3
"""Fail when a classification loop can exit before it classifies anything.

Two checks, both AST-based and stdlib-only:

  ordering       inside the target function's loops, a `continue`/`return` may not
                 precede the first assignment to <row>["status"]. Scope this check
                 to the function that owns the ladder: run module-wide it is
                 ~1-in-129 precise (most early exits are legitimate input guards).
  declared-field anywhere in the module, `except <Name>Error: ... continue` inside a
                 function that assigns a status. Fires about once per hundred
                 functions and lands on real bypasses, because a submitter controls
                 whether a named error is raised.

Usage:
    python check_gate_bypass.py path/to/module.py [--func reclassify_from_trades]

Exit 0 clean, 1 violations, 2 unreadable input / function not found.
Edit STATUS_KEY if the codebase uses a different field name (verdict, decision, tier).
"""
from __future__ import annotations

import argparse
import ast
import sys

STATUS_KEY = "status"
DEFAULT_FUNC = "reclassify_from_trades"


def is_status_assign(node: ast.AST) -> bool:
    """True for `<row>['status'] = ...` / `<row>[STATUS_KEY] = ...`."""
    if not isinstance(node, ast.Assign):
        return False
    for tgt in node.targets:
        if isinstance(tgt, ast.Subscript):
            sl = tgt.slice
            val = getattr(sl, "value", getattr(sl, "s", None))
            if isinstance(val, str) and val == STATUS_KEY:
                return True
    return False


def inner_nodes(loop: ast.AST):
    """Nodes in a loop body, NOT descending into nested loops."""
    stack = list(loop.body)
    while stack:
        n = stack.pop(0)
        yield n
        for child in ast.iter_child_nodes(n):
            if isinstance(child, (ast.For, ast.AsyncFor, ast.While)):
                continue
            stack.append(child)


def assigns_status(fn: ast.AST) -> bool:
    return any(is_status_assign(n) for n in ast.walk(fn))


def check_ordering(tree: ast.AST, func: str) -> list[str]:
    fn = next((n for n in ast.walk(tree)
               if isinstance(n, ast.FunctionDef) and n.name == func), None)
    if fn is None:
        return [f"{func}() not found"]
    problems: list[str] = []
    loops = [n for n in ast.walk(fn) if isinstance(n, (ast.For, ast.AsyncFor))]
    if not loops:
        return [f"no loop found inside {func}()"]
    for loop in loops:
        first_status = None
        for n in inner_nodes(loop):
            if is_status_assign(n):
                first_status = n.lineno
                break
        for n in inner_nodes(loop):
            before = first_status is None or n.lineno < first_status
            if isinstance(n, ast.Continue) and before:
                problems.append(
                    f"line {n.lineno}: `continue` precedes the first status assignment "
                    f"(line {first_status or 'never'}) - this row is never classified")
            if isinstance(n, ast.Return) and before and n.value is not None:
                problems.append(
                    f"line {n.lineno}: `return` before the first status assignment "
                    f"(line {first_status or 'never'})")
    return problems


def check_declared_field_exits(tree: ast.AST) -> list[str]:
    out: list[str] = []
    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        if not assigns_status(fn):
            continue
        for eh in [n for n in ast.walk(fn) if isinstance(n, ast.ExceptHandler)]:
            if not any(isinstance(x, ast.Continue) for x in ast.walk(eh)):
                continue
            name = (eh.type.id if isinstance(eh.type, ast.Name)
                    else (ast.unparse(eh.type) if eh.type else "bare"))
            if name.endswith("Error"):
                out.append(f"{fn.name}() line {eh.lineno}: except {name} -> continue "
                           f"skips every status assignment below it")
    return out


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--func", default=DEFAULT_FUNC,
                    help="function that owns the ladder (ordering check is scoped to it)")
    a = ap.parse_args(argv[1:])
    try:
        tree = ast.parse(open(a.path, encoding="utf-8", errors="replace").read())
    except (OSError, SyntaxError) as exc:
        print(f"GATE_BYPASS unreadable: {exc}")
        return 2

    ordering = check_ordering(tree, a.func)
    declared = check_declared_field_exits(tree)
    for label, problems in (("ordering", ordering), ("declared-field", declared)):
        if problems:
            print(f"GATE_BYPASS_FAIL [{label}] {a.path}")
            for p in problems:
                print("  " + p)
    if not ordering and not declared:
        print(f"GATE_BYPASS_OK {a.path}")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
