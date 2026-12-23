#!/usr/bin/env python3
"""Benchmark Hermes desktop launch latency and report (optionally prune).

Reads $HERMES_HOME/logs/desktop.log, pairs each `[boot] Resolving Hermes backend`
with the following `[boot] Hermes gateway is ready`, and reports the duration plus
how many `An update is finishing` polls that launch paid.

Why last-N is reported separately from the window: after a fix the window still
contains the pre-fix slow launches, so quoting the window median as "current"
reads as a failed fix when the fix is working.

Usage:
    python bench_launch.py                 # report only
    python bench_launch.py --apply         # prune >90d sessions + try optimize
    python bench_launch.py --json          # machine-readable

Never passes --force to `sessions optimize`: compacting under a live gateway can
leave every agent refusing turns, so it is reported as deferred instead.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime

HERMES_HOME = os.environ.get("HERMES_HOME") or os.path.join(
    os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "hermes"
)
LOG_DIR = os.path.join(HERMES_HOME, "logs")
DESKTOP_LOG = os.path.join(LOG_DIR, "desktop.log")
STATE_DB = os.path.join(HERMES_HOME, "state.db")
REPORT = os.path.join(LOG_DIR, "launch-bench.log")
LOCK = os.path.join(HERMES_HOME, "hermes-agent", ".git", "hermes-update.lock")

TS = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3})")
RE_BOOT = re.compile(r"\[boot\] Resolving Hermes backend")
RE_READY = re.compile(r"\[boot\] Hermes gateway is ready")
RE_WAIT = re.compile(r"An update is finishing")


def parse_ts(line):
    m = TS.match(line)
    if not m:
        return None
    try:
        return datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S,%f")
    except ValueError:
        return None


def benchmark_launches(limit=20):
    """(duration_s, marker_waits, start_ts) for the last N completed launches."""
    if not os.path.isfile(DESKTOP_LOG):
        return []
    launches, start, waits = [], None, 0
    with open(DESKTOP_LOG, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if RE_BOOT.search(line):
                if start is not None:
                    launches.append((None, waits, start))
                start, waits = parse_ts(line), 0
            elif start is not None and RE_WAIT.search(line):
                waits += 1
            elif start is not None and RE_READY.search(line):
                ts = parse_ts(line)
                if ts:
                    launches.append(((ts - start).total_seconds(), waits, start))
                start, waits = None, 0
    return [l for l in launches if l[0] is not None][-limit:]


def db_stats():
    out = {"db_mb": None, "wal_mb": 0.0, "sessions": None, "messages": None}
    try:
        out["db_mb"] = round(os.path.getsize(STATE_DB) / 1048576, 1)
    except OSError:
        pass
    try:
        out["wal_mb"] = round(os.path.getsize(STATE_DB + "-wal") / 1048576, 1)
    except OSError:
        pass
    try:
        import sqlite3

        uri = "file:%s?mode=ro" % STATE_DB.replace("\\", "/")
        c = sqlite3.connect(uri, uri=True, timeout=5)
        out["sessions"] = c.execute("select count(*) from sessions").fetchone()[0]
        out["messages"] = c.execute("select count(*) from messages").fetchone()[0]
        c.close()
    except Exception:  # noqa: BLE001 - read-only probe, absence is reportable
        pass
    return out


def run(cmd, timeout=900):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except Exception as exc:  # noqa: BLE001
        return None, "failed to run %s: %s" % (" ".join(cmd), exc)


def gateway_pids():
    rc, out = run([
        "powershell", "-NoProfile", "-Command",
        "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | "
        "Where-Object { $_.CommandLine -match 'gateway' } | "
        "ForEach-Object { $_.ProcessId }",
    ], timeout=120)
    return [l.strip() for l in out.splitlines() if l.strip().isdigit()] if rc == 0 else []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="prune/optimize, not just report")
    ap.add_argument("--older-than", default="90d")
    ap.add_argument("--db-threshold-mb", type=float, default=1200.0)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    launches = benchmark_launches()
    durs = sorted(d for d, _, _ in launches)
    recent = launches[-5:]
    recent_durs = [d for d, _, _ in recent]
    waits_total = sum(1 for _, w, _ in launches if w)
    waits_recent = sum(1 for _, w, _ in recent if w)
    stats = db_stats()
    pids = gateway_pids()

    rep = {
        "at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "launches_measured": len(durs),
        "launch_p50_s": round(durs[len(durs) // 2], 2) if durs else None,
        "launch_min_s": round(durs[0], 2) if durs else None,
        "launch_max_s": round(durs[-1], 2) if durs else None,
        "recent_launches": len(recent_durs),
        "recent_p50_s": round(sorted(recent_durs)[len(recent_durs) // 2], 2) if recent_durs else None,
        "launches_with_marker_wait": waits_total,
        "recent_launches_with_marker_wait": waits_recent,
        "last_launch_at": launches[-1][2].strftime("%Y-%m-%d %H:%M") if launches and launches[-1][2] else None,
        "db_mb": stats["db_mb"], "wal_mb": stats["wal_mb"],
        "sessions": stats["sessions"], "messages": stats["messages"],
        "stale_lock_present": os.path.isfile(LOCK),
        "gateway_pids": pids,
        "prune_candidates": None, "prune_removed": None,
        "actions": [],
    }

    if args.apply:
        rc, out = run(["hermes", "sessions", "prune", "--older-than", args.older_than, "--dry-run"])
        text = out or ""
        if re.search(r"no sessions match", text, re.I):
            rep["prune_candidates"] = rep["prune_removed"] = 0
        else:
            m = re.search(r"(\d+)\s+session", text, re.I)
            rep["prune_candidates"] = int(m.group(1)) if m else None
            rep["prune_removed"] = 0
            if rep["prune_candidates"]:
                rc2, out2 = run(["hermes", "sessions", "prune", "--older-than", args.older_than, "--yes"])
                m2 = re.search(r"(\d+)\s+session", out2 or "", re.I)
                rep["prune_removed"] = int(m2.group(1)) if m2 else 0
                rep["actions"].append("prune rc=%s removed=%s" % (rc2, rep["prune_removed"]))
        if (stats["db_mb"] or 0) >= args.db_threshold_mb:
            rc3, _ = run(["hermes", "sessions", "optimize"])
            rep["actions"].append(
                "optimize: reclaimed" if rc3 == 0
                else "optimize deferred (a live gateway holds state.db; run it at next full shutdown)"
            )

    if args.json:
        print(json.dumps(rep, indent=1))
    else:
        print("HERMES LAUNCH BENCHMARK  " + rep["at"])
        if durs:
            print("  window: p50 %.2fs  min %.2fs  max %.2fs  (n=%d, last %s)"
                  % (rep["launch_p50_s"], rep["launch_min_s"], rep["launch_max_s"],
                     len(durs), rep["last_launch_at"] or "unknown"))
            if rep["recent_p50_s"] is not None:
                print("  last %d: p50 %.2fs   marker waits in those: %d"
                      % (rep["recent_launches"], rep["recent_p50_s"], waits_recent))
            print("  marker waits across window: %d of %d  (window includes pre-fix launches)"
                  % (waits_total, len(durs)))
        else:
            print("  no completed boot->ready pairs in desktop.log")
        print("  state.db %.1f MB (+%.1f MB WAL)  sessions=%s  messages=%s"
              % (rep["db_mb"] or 0, rep["wal_mb"] or 0, rep["sessions"], rep["messages"]))
        print("  stale update lock present: %s" % rep["stale_lock_present"])
        print("  gateway processes: %d" % len(pids))
        if rep["prune_candidates"] is not None:
            print("  prune older than %s: candidates=%s removed=%s"
                  % (args.older_than, rep["prune_candidates"], rep["prune_removed"]))
        for a in rep["actions"]:
            print("  action: " + a)

    try:
        with open(REPORT, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rep) + "\n")
    except OSError:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
