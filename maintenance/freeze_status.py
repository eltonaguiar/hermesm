#!/usr/bin/env python3
"""FreezeWatch start/stop/status for hermesm.

Controls the Windows Performance Monitor data collector set named FreezeWatch
and reports whether it is running, where it writes, and how fresh its CSV is.

    python freeze_status.py status
    python freeze_status.py start
    python freeze_status.py stop

No third-party modules. Uses logman + schtasks on Windows.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

COLLECTOR = "FreezeWatch"
SNAPSHOT_TASK = "FreezeWatchSnapshot"
PERFLOGS = Path(os.environ.get("FREEZEWATCH_DIR") or r"C:\Users\zerou\perflogs")


def _run(args, timeout=30):
    """Run a command and return (exit_code, combined text)."""
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                           errors="replace")
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except FileNotFoundError:
        return 127, "%s not found" % args[0]
    except subprocess.TimeoutExpired:
        return 124, "%s timed out" % args[0]


def _parse_query(text):
    """Pull the fields we print out of `logman query FreezeWatch` text."""
    info = {}
    for line in text.splitlines():
        if ":" not in line:
            continue
        key, _, val = line.partition(":")
        key = key.strip().lower()
        val = val.strip()
        if key == "name" and val and "name" not in info:
            info["name"] = val
        elif key == "status":
            info["status"] = val
        elif key == "root path":
            info["root"] = val
        elif key == "output location":
            info["output"] = val
        elif key == "sample interval":
            info["interval"] = val
    return info


def _latest_csv(folder):
    """Newest freezewatch_*.csv in the folder, if any."""
    try:
        files = sorted(folder.glob("freezewatch_*.csv"), key=lambda p: p.stat().st_mtime)
    except OSError:
        return None
    return files[-1] if files else None


def _csv_tail(path, n=1):
    """Return the last n non-empty lines of a PDH CSV, or []."""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            lines = [ln.rstrip("\r\n") for ln in fh if ln.strip()]
    except OSError:
        return []
    return lines[-n:] if n else lines


def query_collector():
    code, text = _run(["logman", "query", COLLECTOR])
    if code != 0:
        return None, text
    return _parse_query(text), text


def query_task():
    code, text = _run(["schtasks", "/Query", "/TN", SNAPSHOT_TASK, "/FO", "LIST"])
    if code != 0:
        return None
    out = {}
    for line in text.splitlines():
        if ":" in line:
            key, _, val = line.partition(":")
            k = key.strip().lower()
            if k in ("status", "last run time", "next run time", "taskname"):
                out[k] = val.strip()
    return out


def status(as_json=False):
    info, raw = query_collector()
    task = query_task()
    csv_path = None
    csv_rows = 0
    csv_last = None
    csv_age = None
    if info and info.get("output"):
        csv_path = Path(info["output"])
    else:
        csv_path = _latest_csv(PERFLOGS)
    if csv_path and csv_path.exists():
        rows = _csv_tail(csv_path, n=1)
        try:
            csv_rows = sum(1 for _ in open(csv_path, "r", encoding="utf-8", errors="replace"))
        except OSError:
            csv_rows = 0
        if rows:
            first = rows[-1].split('","')[0].strip('"')
            csv_last = first
            try:
                stamp = datetime.strptime(first.split(".")[0], "%m/%d/%Y %H:%M:%S")
                csv_age = (datetime.now() - stamp).total_seconds()
            except ValueError:
                pass

    result = {
        "collector": COLLECTOR,
        "running": bool(info and info.get("status", "").lower() == "running"),
        "status": info.get("status", "not found") if info else "not found",
        "output": info.get("output") if info else None,
        "interval": info.get("interval") if info else None,
        "csv_exists": bool(csv_path and csv_path.exists()),
        "csv_path": str(csv_path) if csv_path else None,
        "csv_rows": csv_rows,
        "csv_last": csv_last,
        "csv_age_seconds": csv_age,
        "snapshot_task": task,
    }

    if as_json:
        import json
        print(json.dumps(result, indent=2))
    else:
        print("FreezeWatch collector")
        print("  state   : %s" % ("RUNNING" if result["running"] else result["status"]))
        print("  output  : %s" % (result["output"] or "(unknown)"))
        print("  interval: %s" % (result["interval"] or "(unknown)"))
        if result["csv_exists"]:
            age = result["csv_age_seconds"]
            age_txt = ("%.0f s ago" % age) if age is not None else "unknown"
            fresh = "FRESH" if (age is not None and age <= 60) else "STALE"
            print("  csv     : %s rows=%d last=%s (%s, %s)" % (
                result["csv_path"], result["csv_rows"], result["csv_last"], age_txt, fresh))
        else:
            print("  csv     : missing")
        if task:
            print("Snapshot task %s: %s (last run %s)" % (
                SNAPSHOT_TASK, task.get("status", "?"), task.get("last run time", "?")))
        else:
            print("Snapshot task %s: not found" % SNAPSHOT_TASK)
    return 0 if result["running"] else 1


def start():
    info, raw = query_collector()
    if info and info.get("status", "").lower() == "running":
        print("FreezeWatch is already running.")
        return 0
    code, text = _run(["logman", "start", COLLECTOR])
    if code != 0:
        print("Failed to start %s: %s" % (COLLECTOR, text.strip()))
        return code or 1
    print("Started FreezeWatch.")
    return status()


def stop():
    info, raw = query_collector()
    if not info:
        print("FreezeWatch collector not found.")
        return 1
    if info.get("status", "").lower() != "running":
        print("FreezeWatch is already stopped.")
        return 0
    code, text = _run(["logman", "stop", COLLECTOR])
    if code != 0:
        print("Failed to stop %s: %s" % (COLLECTOR, text.strip()))
        return code or 1
    print("Stopped FreezeWatch.")
    return status()


def main(argv=None):
    parser = argparse.ArgumentParser(prog="freeze_status.py",
                                     description="FreezeWatch collector control")
    parser.add_argument("action", nargs="?", default="status",
                        choices=["status", "start", "stop", "check"])
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.action in ("status", "check"):
        return status(as_json=args.json)
    if args.action == "start":
        return start()
    if args.action == "stop":
        return stop()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
