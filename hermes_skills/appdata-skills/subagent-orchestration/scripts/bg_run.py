#!/usr/bin/env python3
"""Detach a long job and return immediately with a progress log.

A tool call that blocks for minutes renders as a bare timer with no text, which the user reads as a hang. This
starts the job detached (no console window), records it, and returns in well under a second.

    python bg_run.py --name daily -- <command...>
    python bg_run.py --status                 # every tracked job: RUNNING/finished, pid, start, last log line

The job's combined stdout/stderr goes to %LOCALAPPDATA%/hermes/logs/<name>-<epoch>.log. Poll that file, not the
process; report the verdict plus the log path to the user.
"""
import argparse
import json
import os
import subprocess
import sys
import time

H = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "hermes")
LOGS = os.path.join(H, "logs")
STATE = os.path.join(LOGS, "bg_state.json")
CREATE_NO_WINDOW = 0x08000000


def stamp() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())


def _alive(pid: int) -> bool:
    try:
        out = subprocess.run(["tasklist", "/fi", f"PID eq {pid}", "/fo", "csv", "/nh"],
                             capture_output=True, text=True, timeout=15,
                             creationflags=CREATE_NO_WINDOW).stdout or ""
        return str(pid) in out
    except Exception:
        return False


def _last_line(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = [l.strip() for l in f.read().splitlines() if l.strip()]
        return lines[-1] if lines else ""
    except Exception:
        return ""


def _load() -> dict:
    try:
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="job")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("cmd", nargs=argparse.REMAINDER)
    a = ap.parse_args()
    os.makedirs(LOGS, exist_ok=True)

    if a.status:
        st = _load()
        if not st:
            print("bg: nothing has been started from this helper")
            return 0
        for name, rec in st.items():
            state = "RUNNING" if _alive(rec.get("pid", 0)) else "finished"
            print(f"{name:14s} {state:8s} pid={rec.get('pid')} {rec.get('started')} :: "
                  f"{_last_line(rec.get('log', ''))[:100]}")
        return 0

    cmd = [c for c in a.cmd if c != "--"]
    if not cmd:
        print("bg: no command given")
        return 2

    log = os.path.join(LOGS, f"{a.name}-{int(time.time())}.log")
    with open(log, "w", encoding="utf-8") as f:
        f.write(f"[{stamp()}] start: {' '.join(cmd)}\n")
        f.flush()
        p = subprocess.Popen(cmd, stdout=f, stderr=subprocess.STDOUT, cwd=os.getcwd(),
                             creationflags=CREATE_NO_WINDOW)

    st = _load()
    st[a.name] = {"pid": p.pid, "log": log, "started": stamp(), "cmd": cmd}
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=1)
    print(f"bg: started {a.name} (pid {p.pid}); progress -> {log}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
