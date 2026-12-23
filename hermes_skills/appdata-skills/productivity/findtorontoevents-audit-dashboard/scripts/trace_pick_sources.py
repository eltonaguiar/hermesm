#!/usr/bin/env python3
"""Which workflow outputs does the /audit dashboard actually ingest?

Detection of the "wiring gap" class: a workflow commits a picks JSON every run and the
consumer's source registry (a literal list of (label, path, class) tuples) has no entry for
it, so the file is never read and its asset class renders empty. The emptiness then gets
misdiagnosed as an upstream "supply gap".

Usage (from the repo root):
    python scripts/trace_pick_sources.py
    python scripts/trace_pick_sources.py --generator audit_trail/dashboard_generator.py \
        --workflows .github/workflows --filter 'pick|signal|scanner|alpha|etf|bond'

Exit 1 when any workflow writes a JSON path the registry does not read, so it can gate.
Stdlib only; no network, no API quota.
"""

import argparse
import os
import re
import sys

DEF_GEN = "audit_trail/dashboard_generator.py"
DEF_WF = ".github/workflows"


def registered_paths(gen_text):
    """Every .json path named in the generator, plus the basenames for loose matching."""
    full = set(re.findall(r"[\w./\-]+\.json", gen_text))
    return full, {os.path.basename(p) for p in full}


def workflow_outputs(wf_path):
    """JSON paths a workflow commits: explicit `git add` targets first, then any .json literal."""
    try:
        s = open(wf_path, encoding="utf-8", errors="replace").read()
    except OSError:
        return set()
    cand = set()
    for m in re.finditer(r"git\s+add\s+([^\n;|&]+)", s):
        for tok in re.split(r"\s+", m.group(1).strip()):
            tok = tok.strip("'\"")
            if tok.endswith(".json") and not tok.startswith("-"):
                cand.add(tok.lstrip("./"))
    for m in re.finditer(r"([\w./\-]+\.json)", s):
        cand.add(m.group(1).lstrip("./"))
    return cand


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--generator", default=DEF_GEN)
    ap.add_argument("--workflows", default=DEF_WF)
    ap.add_argument("--filter", default=r"pick|signal|scanner|gainer|trade|market|alpha|pnl|etf|bond|portfolio|competition",
                    help="regex on the workflow filename; '' scans every workflow")
    ap.add_argument("--quiet", action="store_true", help="summary only")
    a = ap.parse_args()

    if not os.path.exists(a.generator):
        print(f"no such generator: {a.generator}", file=sys.stderr)
        return 2
    full, names = registered_paths(open(a.generator, encoding="utf-8", errors="replace").read())
    if not names:
        print("generator names no .json paths — wrong file?", file=sys.stderr)
        return 2

    rx = re.compile(a.filter, re.I) if a.filter else re.compile(r".")
    fed, orphan, nopath = [], [], []
    for f in sorted(os.listdir(a.workflows)):
        if not f.endswith((".yml", ".yaml")) or not rx.search(f):
            continue
        outs = workflow_outputs(os.path.join(a.workflows, f))
        if not outs:
            nopath.append(f)
            continue
        hit = sorted(p for p in outs if p in full or os.path.basename(p) in names)
        if hit:
            fed.append((f, hit))
        else:
            orphan.append((f, sorted(outs)))

    total = len(fed) + len(orphan) + len(nopath)
    print(f"workflows scanned: {total}")
    print(f"  feed the consumer (path is in the registry): {len(fed)}")
    print(f"  ORPHAN - writes JSON the registry never reads: {len(orphan)}")
    print(f"  no explicit .json path in the YAML: {len(nopath)}")
    if not a.quiet:
        print("\norphans:")
        for f, outs in orphan:
            print(f"  {f[:52]:<52} -> {', '.join(outs)[:80]}")
    if orphan:
        print("\nAn orphan is a candidate, not a proven defect: confirm the file has rows and that no\n"
              "second consumer reads it before calling it broken.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
