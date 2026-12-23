#!/usr/bin/env python3
"""Probe opencode headlessly and print the verdict as a JSON event, not as a hang.

Usage:
    python probe_run.py -m opencode/flint-40b-free            # config default if -m omitted
    python probe_run.py -m freellmapi/auto --timeout 60 -- "say OK"

Why this exists: `opencode run` blocks forever when stdin is an inherited pipe, and its stdout is lost if
killed. This closes stdin, forces JSON events, and reports the last event (text / step_finish / error) so a
failure is diagnosable rather than silent.
"""
import argparse
import json
import os
import subprocess
import sys
import time

CLI = os.path.expandvars(r"%LOCALAPPDATA%\opencode\opencode-cli.exe")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("-m", "--model", default=None, help="provider/model; omit to use the config default")
    ap.add_argument("--timeout", type=int, default=45)
    ap.add_argument("--cwd", default=os.path.expandvars(r"%USERPROFILE%"))
    ap.add_argument("prompt", nargs="*", default=["reply with exactly: PROBE_OK"])
    a = ap.parse_args()

    cmd = [CLI, "run", "--format", "json", "--print-logs", "--log-level", "ERROR"]
    if a.model:
        cmd += ["-m", a.model]
    cmd += a.prompt

    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    env.pop("PYTHONHOME", None)

    t0 = time.time()
    # stdin=DEVNULL is the part that stops the indefinite hang.
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         stdin=subprocess.DEVNULL, text=True, cwd=a.cwd,
                         env=env, creationflags=NO_WINDOW)
    try:
        out, _ = p.communicate(timeout=a.timeout)
    except subprocess.TimeoutExpired:
        p.kill()
        out, _ = p.communicate()
        print(f"HANG: no exit within {a.timeout}s (killed). This is the stdin/pipe failure or a wedged server.")
        print("  next: kill the pid listening on 127.0.0.1:28894, or pass stdin=DEVNULL explicitly")
        print((out or "")[-400:])
        return 3

    events = []
    for line in (out or "").splitlines():
        line = line.strip()
        if line.startswith("{"):
            try:
                events.append(json.loads(line))
            except ValueError:
                pass
    elapsed = time.time() - t0
    texts = [(e.get("part") or {}).get("text", "") for e in events
             if e.get("type") in ("text", "step_finish")]
    errors = [e["error"].get("data", {}).get("message") for e in events if e.get("type") == "error"]

    print(f"rc={p.returncode} elapsed={elapsed:.1f}s events={len(events)}")
    if errors:
        print("ERROR:", errors[0])
    body = " ".join(t for t in texts if t).strip()
    if body:
        print("TEXT:", body[:300])
    if not events:
        print("NO EVENTS: nothing was emitted - treat as not-working regardless of rc")
    return 0 if body and not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
