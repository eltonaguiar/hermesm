#!/usr/bin/env python3
"""Verify that log quotes in review sections are literal substrings of the run log.

Why this exists: a write-up that quotes an error line it never saw is worse than no
write-up, and the two easy mistakes (a colourised log, an elided quote) both make a
CORRECT quote look wrong — so verification has to be mechanical and its own failures
debugged before the sections are trusted.

Usage:
    python verify_log_quotes.py <sections_dir> <logs_dir> [--report out.md]

    <sections_dir>  *.md files; one per run, filename must contain the run id
                    (e.g. ci-tests-48336853557.md) to be asserted. Files with no run
                    id are treated as prose and are NOT asserted (listed as such).
    <logs_dir>      <run_id>.log files, fetched with the run-zip route. Missing logs
                    are reported, never silently passed.

Rules enforced:
  * only ```log fenced blocks are treated as log evidence — commands, artifact JSON and
    YAML excerpts cannot appear in a log, so asserting them produces false failures;
  * quotes are matched after stripping ANSI/colour escapes and collapsing whitespace;
  * an elided quote (contains `...` or `\u2026`) fails: quote the exact text instead;
  * a section must name a verdict token; secret-shaped strings fail the section;
  * if no live log exists for a run (mid re-run, quota), you may pass a stored evidence
    JSON via <sections_dir>/run_<id>.json; matching then reports VERIFIED_STORED, not
    verified-against-log, so the weak claim is visible.
"""
from __future__ import annotations

import json
import os
import re
import sys

ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
WS = re.compile(r"\s+")
FENCE = re.compile(r"```(\w*)\n(.*?)```", re.S)
RUNID = re.compile(r"(\d{8,})")
VERDICT = re.compile(r"\b(REAL_DEFECT|MASKED|KNOWN_OWNER_GAP|UPSTREAM|TEST_STALE|FALSE_POSITIVE|"
                     r"TRUE_POSITIVE|MIRROR_LAG|POLICY_CONFLICT|UNVERIFIED)\b")
SECRET = re.compile(r"(gh[pousr]_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|"
                    r"password\s*=\s*['\"][^'\"]{6,})", re.I)
ELIDED = ("...", "\u2026")


def norm(text: str) -> str:
    return WS.sub(" ", ANSI.sub("", text)).lower()


def load_log(run: str, logs_dir: str) -> tuple[str, str]:
    path = os.path.join(logs_dir, run + ".log")
    if os.path.exists(path) and os.path.getsize(path) > 1000:
        return open(path, encoding="utf-8", errors="replace").read(), "live log"
    ev = os.path.join(logs_dir, os.pardir, "run_%s.json" % run)
    if os.path.exists(ev):
        rec = json.load(open(ev, encoding="utf-8"))
        lines = []
        for hit in rec.get("evidence") or []:
            lines += (hit.get("context") or []) + [hit.get("line", "")]
        return "\n".join(lines), "VERIFIED_STORED (live log unreadable)"
    return "", "no log and no stored evidence"


def check(md_path: str, logs_dir: str) -> dict:
    name = os.path.basename(md_path)
    md = open(md_path, encoding="utf-8").read()
    m = RUNID.search(name)
    run = m.group(1) if m else None
    problems, notes, matched, checked = [], [], 0, 0

    if SECRET.search(md):
        problems.append("secret-shaped string in section")

    if not run:
        notes.append("no run id in filename: prose section, log quotes not asserted")
        return {"section": name, "run": None, "problems": problems, "notes": notes,
                "matched": 0, "checked": 0}

    log, source = load_log(run, logs_dir)
    corpus = norm(log)
    for lang, block in FENCE.findall(md):
        if lang != "log":
            continue
        for line in block.splitlines():
            q = line.strip()
            if len(q) < 12 or q.startswith("#"):
                continue
            while q[:1] in "+-*":
                q = q[1:].strip()
            checked += 1
            if any(e in q for e in ELIDED):
                problems.append("elided quote cannot be verified: %r" % q[:70])
                continue
            if norm(q) in corpus:
                matched += 1
            else:
                problems.append("quote not found (%s): %r" % (source, q[:90]))
    if checked == 0:
        notes.append("no ```log fenced block: nothing asserted")
    if not VERDICT.search(md):
        problems.append("no verdict token")
    if source != "live log":
        notes.append("corpus: " + source)
    return {"section": name, "run": run, "corpus": source,
            "matched": matched, "checked": checked, "problems": problems, "notes": notes}


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print(__doc__)
        return 2
    sections, logs_dir = argv[1], argv[2]
    rows = [check(os.path.join(sections, f), logs_dir)
            for f in sorted(os.listdir(sections)) if f.endswith(".md")]
    bad = [r for r in rows if r["problems"]]
    for r in rows:
        state = "FAIL" if r["problems"] else "PASS"
        print("%-52s %-4s quotes %d/%d" % (r["section"], state, r["matched"], r["checked"]))
        for p in r["problems"]:
            print("    ! " + p)
        for n in r["notes"]:
            print("    . " + n)
    print("\nsections=%d fail=%d" % (len(rows), len(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
