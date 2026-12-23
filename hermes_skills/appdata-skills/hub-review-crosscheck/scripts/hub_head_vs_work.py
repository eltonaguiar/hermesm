#!/usr/bin/env python3
"""Compare hub rows between git HEAD and the working tree.

Usage: run from the repo root on the host (gx10 checkout).
Prints row-count delta, rows only in one side, and per-row status / data_kind
changes. Equality (no rows only-in-X, no status/kind changes) proves that a
subagent's claimed "regenerated hub" or "committed" work did NOT land.
"""
import json
import subprocess
import sys


def sh(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True).stdout.strip()


def parse(text):
    h = json.loads(text)
    rows = h if isinstance(h, list) else h.get("strategies", h.get("rows", []))
    return {r.get("id"): r for r in rows}


# MUST point at the hub file in the checkout being verified.
HUB = "docs/strategy_hub/strategies_hub.json"

head_json = sh(f"git show HEAD:{HUB}")
if not head_json:
    sys.exit("git show HEAD failed — is the file tracked?")
work_json = open(HUB).read()

head = parse(head_json)
work = parse(work_json)

print(f"HEAD rows: {len(head)} | WORK rows: {len(work)}")
print(f"Only in HEAD: {sorted(set(head) - set(work))}")
print(f"Only in WORK: {sorted(set(work) - set(head))}")

changes = dk = 0
for rid in sorted(set(head) & set(work)):
    if head[rid].get("status") != work[rid].get("status"):
        print(f"  status {rid}: {head[rid].get('status')} -> {work[rid].get('status')}")
        changes += 1
    if head[rid].get("data_kind") != work[rid].get("data_kind"):
        print(f"  kind   {rid}: {head[rid].get('data_kind')} -> {work[rid].get('data_kind')}")
        dk += 1
print(f"status changes: {changes} | data_kind changes: {dk}")
if changes == 0 and dk == 0 and set(head) == set(work):
    print("RESULT: HEAD == WORK — no claimed hub change actually landed.")
else:
    print("RESULT: working tree differs from HEAD — inspect the diffs above.")
