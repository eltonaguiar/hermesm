#!/usr/bin/env python3
"""Stack-based HTML tag balance check.

A bare <div>/</div> count reveals an imbalance but not where it is; this scan
reports each unclosed/extra element with a byte offset and the offending tag, so
the fix is seconds. Usage:  python check_html_balance.py file.html [file2.html ...]
"""
import re, sys

def check(path):
    txt = open(path, encoding="utf-8", errors="replace").read()
    stack = []
    problems = []
    for m in re.finditer(r"</?[a-zA-Z][a-zA-Z0-9]*[^>]*>", txt):
        tag = m.group(0)
        if tag.startswith("</"):
            name = re.match(r"</([a-zA-Z0-9]+)", tag).group(1)
            if stack and stack[-1][0] == name:
                stack.pop()
            else:
                problems.append(("EXTRA CLOSE", name, m.start()))
        elif tag.endswith("/>"):
            continue
        else:
            name = re.match(r"<([a-zA-Z0-9]+)", tag).group(1)
            stack.append((name, m.start()))
    for name, pos in stack:
        problems.append(("UNCLOSED", name, pos))
    print(f"{path}: {len(problems)} structural problem(s)")
    for kind, name, pos in problems:
        ctx = txt[max(0, pos-60):pos+40].replace("\n", " ")
        print(f"  {kind} <{name}> at byte {pos}: …{ctx}…")
    return len(problems)

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(2)
    total = sum(check(p) for p in sys.argv[1:])
    sys.exit(1 if total else 0)
