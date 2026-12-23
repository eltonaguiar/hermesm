#!/usr/bin/env python3
"""Audit GitHub Actions workflows: inventory, run aggregation, auto-flagging."""
import json
import subprocess
from pathlib import Path

REPO = "eltonaguiar/findtorontoevents_antigravity.ca"

def gh_api(endpoint, jq_filter):
    cmd = ["gh", "api", f"repos/{REPO}/{endpoint}", "--jq", jq_filter]
    return json.loads(subprocess.check_output(cmd, text=True))

def main():
    workflows = gh_api("actions/workflows", ".workflows[]")
    runs = gh_api("actions/runs?per_page=100", ".workflow_runs[]")

    run_stats = {}
    for r in runs:
        name = r.get("workflow_name") or r.get("name")
        if not name:
            continue
        s = run_stats.setdefault(name, {"count": 0, "last_run": None, "last_event": None})
        s["count"] += 1
        created = r.get("created_at")
        if not s["last_run"] or (created and created > s["last_run"]):
            s["last_run"] = created
            s["last_event"] = r.get("event")

    report = []
    for w in workflows:
        name = w["name"]
        state = w["state"]
        stats = run_stats.get(name, {"count": 0, "last_run": None, "last_event": None})
        flags = []
        if state == "active" and "schedule" not in str(w.get("events", [])):
            flags.append("NON_SCHEDULED_ACTIVE")
        if stats["count"] <= 1 and state == "active":
            flags.append("SINGLE_RUN_POSSIBLE_ONEOFF")
        if stats["count"] > 50:
            flags.append("HIGH_FREQUENCY")
        financial = any(k in name.lower() for k in ["finance", "market", "trade", "stock", "crypto", "alpha", "pnl"])
        if financial:
            flags.append("FINANCIAL_REVIEW")
        report.append({
            "name": name,
            "state": state,
            "path": w.get("path"),
            "financial": financial,
            "runs_30d": stats["count"],
            "last_run": stats["last_run"],
            "last_event": stats["last_event"],
            "flags": flags
        })

    for item in sorted(report, key=lambda x: x["runs_30d"], reverse=True):
        print(json.dumps(item, indent=2))

if __name__ == "__main__":
    main()
