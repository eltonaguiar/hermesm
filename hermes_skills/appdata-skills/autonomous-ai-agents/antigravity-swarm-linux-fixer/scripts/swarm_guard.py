#!/usr/bin/env python3
"""Antigravity swarm guard (watchdog; prints ONLY when something is wrong).

Runs over SSH to gx10:
 - validates every members.json; repairs 'Extra data' corruption by truncating to the
   last complete JSON value and saving a .bak-<timestamp> copy
 - checks the agy swarm process is alive
 - checks board.jsonl is still growing (state in /tmp/swarm_guard_state.json)
 - kills the known broad appender scripts (/tmp/poster_*) that append board posts to
   any file they match, including members.json

Usage: swarm_guard.py [--verbose]
Cron: every 10m, no_agent=true, stdout delivered only when non-empty.
Alerts are de-spammed: an unchanged issue set is re-emitted only every 6h (state in
%LOCALAPPDATA%/hermes/cache/swarm_guard_alert.json), and a recovery line is printed once.
--verbose always prints.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

HOST = "eaguiar2015@gx10-c9b9.local"

REMOTE = r'''
import json, os, time, subprocess

issues = []
root = os.path.expanduser("~/.gemini")
paths = []
for dp, dns, fns in os.walk(root):
    if "members.json" in fns:
        paths.append(os.path.join(dp, "members.json"))

dec = json.JSONDecoder()
for p in sorted(paths):
    try:
        raw = open(p, "rb").read()
    except Exception as e:
        issues.append("READFAIL %s: %r" % (p, e))
        continue
    try:
        json.loads(raw)
        continue
    except Exception as e:
        err = str(e)
    txt = raw.decode("utf-8", "replace")
    try:
        obj, end = dec.raw_decode(txt)
    except Exception as e2:
        issues.append("UNFIXABLE %s: %s / %s" % (p, err[:80], e2))
        continue
    bak = p + ".bak-" + time.strftime("%Y%m%d%H%M%S")
    try:
        open(bak, "wb").write(raw)
        open(p, "w", encoding="utf-8").write(txt[:end])
        issues.append("REPAIRED %s (stripped %dB trailing garbage)" % (p, len(txt) - end))
    except Exception as e3:
        issues.append("REPAIRFAIL %s: %r" % (p, e3))

# agy alive?
r = subprocess.run("ps -eo pid,etime,pcpu,cmd | grep '[a]gy --dangerously' | grep -v grep",
                   shell=True, capture_output=True, text=True)
if not r.stdout.strip():
    issues.append("AGY DOWN (no agy --dangerously process)")

# board progression (largest/newest board.jsonl)
boards = []
for dp, dns, fns in os.walk(root):
    if "board.jsonl" in fns:
        p = os.path.join(dp, "board.jsonl")
        try:
            st = os.stat(p)
        except Exception:
            continue
        boards.append((st.st_mtime, st.st_size, p))
if boards:
    boards.sort()
    mtime, size, bp = boards[-1]
    lines = 0
    try:
        with open(bp, "rb") as fh:
            for _ in fh:
                lines += 1
    except Exception:
        pass
    state_path = "/tmp/swarm_guard_state.json"
    prev = None
    try:
        prev = json.load(open(state_path))
    except Exception:
        pass
    if prev and prev.get("path") == bp and prev.get("lines") == lines:
        age = time.time() - prev.get("ts", 0)
        if age > 900:
            issues.append("BOARD FROZEN at %d lines for %dm (%s)" % (lines, int(age // 60), bp))
    try:
        json.dump({"path": bp, "lines": lines, "ts": time.time()}, open(state_path, "w"))
    except Exception:
        pass
else:
    issues.append("NO board.jsonl found under ~/.gemini")

# kill known broad appenders (they append JSON lines to any matching file)
r = subprocess.run("ps -eo pid,cmd | grep -E '/tmp/poster_' | grep -v grep",
                   shell=True, capture_output=True, text=True)
for line in r.stdout.splitlines():
    parts = line.split()
    if not parts:
        continue
    try:
        pid = int(parts[0])
        os.kill(pid, 9)
        issues.append("KILLED broad appender pid=%d" % pid)
    except Exception as e:
        issues.append("KILLFAIL pid=%s: %r" % (parts[0], e))

print("\n".join(issues))
'''

STATE = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"),
                     "hermes", "cache", "swarm_guard_alert.json")
REMIND_AFTER = 6 * 3600  # re-emit an unchanged alert at most this often


def _load_state():
    try:
        with open(STATE, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {}


def _save_state(d):
    try:
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        with open(STATE, "w", encoding="utf-8") as fh:
            json.dump(d, fh)
    except Exception:
        pass


def _digest(text):
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:16]


def _emit(report, verbose):
    """Print only on a new issue set, every REMIND_AFTER, or on recovery."""
    now = time.time()
    st = _load_state()
    d = _digest(report)
    if report:
        if d != st.get("digest"):
            print(report)
            _save_state({"digest": d, "first_ts": now, "last_emit": now,
                         "issues": report.splitlines()[:20]})
        elif now - float(st.get("last_emit") or 0) >= REMIND_AFTER:
            age_h = int((now - float(st.get("first_ts") or now)) // 3600)
            print("SWARM STILL BROKEN (same issue set for %dh; repeats every %dh until fixed)"
                  % (age_h, REMIND_AFTER // 3600))
            print(report)
            st["last_emit"] = now
            _save_state(st)
        elif verbose:
            print(report)
    else:
        if st.get("digest"):
            print("SWARM RECOVERED: agy alive, board advancing (previous: %d issue(s))"
                  % len(st.get("issues") or []))
            _save_state({})
        elif verbose:
            print("SWARM OK: members.json valid, agy alive, board advancing")


def main():
    verbose = "--verbose" in sys.argv
    ssh = shutil.which("ssh") or "C:/Windows/System32/OpenSSH/ssh.exe"
    try:
        p = subprocess.run([ssh, "-o", "ConnectTimeout=10", HOST, "python3 -"],
                           input=REMOTE, capture_output=True, text=True, timeout=90)
    except Exception as e:
        _emit("SWARM GUARD FAILED: %r" % (e,), verbose)
        return 0
    report = (p.stdout or "").strip()
    if not report and p.returncode != 0:
        report = "SWARM GUARD ssh rc=%d: %s" % (p.returncode, (p.stderr or "")[:200])
    _emit(report, verbose)
    return 0


if __name__ == "__main__":
    sys.exit(main())
