#!/usr/bin/env python3
"""Audit a tracking spreadsheet against the workflows it claims to describe.

Answers the question the sheet cannot answer about itself: which rows are labelled `schedule` while the
workflow has no schedule trigger, and which rows have no workflow file at all. Both inflate any
"scheduled coverage" percentage computed from the sheet.

Usage:
    python trigger_integrity_audit.py --sheet-gid 1120153637 \
        --repo-clone /path/to/clone --ref origin/main \
        [--spreadsheet-id <id>] [--json out.json]

Requires: the sheet to be link-shared (CSV export is unauthenticated), and a git clone of the repo.
Python 3.8+, stdlib only.

Exit codes: 0 clean, 1 findings, 2 evaluation failure.
"""
import argparse
import csv
import io
import json
import re
import subprocess
import sys
import urllib.request

UA = {"User-Agent": "Mozilla/5.0 (trigger-integrity-audit)"}
DEFAULT_SHEET = "19W1UY08XNUKXhkmgCbaTXDFPohOq7jzrq2-wo9uFMoM"
TRIGGER_EVENTS = ("schedule", "workflow_dispatch", "push", "pull_request", "workflow_run", "workflow_call")


def fetch_sheet(spreadsheet_id: str, gid: str):
    url = f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}/export?format=csv&gid={gid}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return r.read().decode("utf-8", "replace")


def sheet_rows(text: str):
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        raise SystemExit("empty sheet export")
    header, data = rows[0], rows[1:]
    # Resolve columns BY HEADER NAME: other writers rename and insert columns under you.
    idx = {name: i for i, name in enumerate(header)}
    for need in ("Workflow", "Trigger", "Verdict"):
        if need not in idx:
            raise SystemExit(f"missing column {need!r}; header is {header}")
    out = []
    for n, row in enumerate(data, start=2):  # 1-based incl. header, i.e. the real sheet row number
        def cell(name):
            i = idx.get(name)
            return (row[i] if i is not None and len(row) > i else "").strip()
        if not cell("Workflow"):
            continue
        out.append({"row": n, "slug": cell("Workflow"), "trigger": cell("Trigger"),
                    "verdict": cell("Verdict"), "note": cell("VerdictNote")})
    return out


def git_show(clone: str, ref: str, path: str):
    p = subprocess.run(["git", "-C", clone, "show", f"{ref}:{path}"],
                       capture_output=True, text=True)
    return p.stdout if p.returncode == 0 else None


def list_workflows(clone: str, ref: str):
    p = subprocess.run(["git", "-C", clone, "ls-tree", "-r", "--name-only", ref, ".github/workflows"],
                       capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit(f"cannot list workflows at {ref}: {p.stderr.strip()[:200]}")
    return [f for f in p.stdout.split() if f.endswith((".yml", ".yaml"))]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--spreadsheet-id", default=DEFAULT_SHEET)
    ap.add_argument("--sheet-gid", required=True)
    ap.add_argument("--repo-clone", required=True)
    ap.add_argument("--ref", default="origin/main")
    ap.add_argument("--json")
    a = ap.parse_args()

    try:
        rows = sheet_rows(fetch_sheet(a.spreadsheet_id, a.sheet_gid))
        files = list_workflows(a.repo_clone, a.ref)
    except SystemExit:
        raise
    except Exception as e:  # noqa: BLE001 - any failure here means we cannot evaluate
        print(f"evaluation failed: {type(e).__name__}: {e}", file=sys.stderr)
        return 2

    by_name = {f.split("/")[-1].lower(): f for f in files}
    claimed = [r for r in rows if "schedule" in r["trigger"].lower()]
    no_trigger, no_file = [], []

    for r in claimed:
        path = by_name.get(f"{r['slug']}.yml".lower()) or by_name.get(f"{r['slug']}.yaml".lower())
        if not path:
            no_file.append(r)
            continue
        body = git_show(a.repo_clone, a.ref, path) or ""
        has_key = bool(re.search(r"^\s{0,6}schedule:", body, re.M))
        has_cron = bool(re.search(r"cron:\s*['\"]", body))
        if not (has_key and has_cron):
            actual = sorted(set(re.findall(r"^\s{0,6}(" + "|".join(TRIGGER_EVENTS) + r"):", body, re.M)))
            no_trigger.append({**r, "actual": ",".join(actual) or "unknown"})

    print(f"sheet rows: {len(rows)}")
    print(f"rows claiming schedule: {len(claimed)}")
    print(f"  no schedule trigger in the YAML: {len(no_trigger)}")
    for r in no_trigger:
        print(f"    row {r['row']:>4}  {r['slug'][:38]:38s} actual={r['actual'][:44]:44s} verdict={r['verdict']}")
    print(f"  no workflow file at all: {len(no_file)}")
    for r in no_file:
        print(f"    row {r['row']:>4}  {r['slug'][:38]:38s} verdict={r['verdict']}")

    real = len(claimed) - len(no_trigger) - len(no_file)
    print(f"\ncorrected scheduled population: {len(claimed)} - {len(no_trigger)} - {len(no_file)} = {real}")
    thin = sum(1 for r in claimed if r["verdict"] == "GREEN_VERIFIED" and len(r["note"]) < 60)
    print(f"badge-only greens inside the claimed slice (note < 60 chars): {thin}")

    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({"claimed": len(claimed), "no_trigger": no_trigger,
                       "no_file": no_file, "real_scheduled": real, "badge_only": thin}, f, indent=1)
        print(f"wrote {a.json}")

    return 1 if (no_trigger or no_file) else 0


if __name__ == "__main__":
    raise SystemExit(main())
