#!/usr/bin/env python3
"""COMS viewer: what is on the agent bus, from the command line.

    python coms_status.py                 # summary: topic groups + newest notes
    python coms_status.py notes           # every retained note with size
    python coms_status.py notes --since 2026-12-13
    python coms_status.py read <topic>    # print one retained payload
    python coms_status.py inbox           # mailboxes
    python coms_status.py search <text>   # substring match inside payloads
    python coms_status.py roster          # registry topics
    python coms_status.py --json

Read-only: it subscribes, prints, disconnects. It never publishes.
Needs paho-mqtt; if the interpreter lacks it the script re-execs under one that has it.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import warnings

warnings.filterwarnings("ignore", category=DeprecationWarning)
from collections import defaultdict

BROKER = os.environ.get("COMS_BROKER", "192.168.2.52")
PORT = int(os.environ.get("COMS_PORT", "1883"))
PY_CANDIDATES = [
    r"C:\Users\zerou\AppData\Local\Programs\Python\Python314\python.exe",
    r"C:\Users\zerou\AppData\Local\Programs\Python\Python313\python.exe",
]


def _import_paho():
    try:
        import paho.mqtt.client as mqtt  # noqa: F401
        return mqtt
    except Exception:
        return None


def ensure_paho():
    mqtt = _import_paho()
    if mqtt:
        return mqtt
    if os.environ.get("COMSS_REEXEC"):
        print("paho-mqtt is not installed in this interpreter and no fallback worked", file=sys.stderr)
        raise SystemExit(2)
    import subprocess
    clean = {k: v for k, v in os.environ.items()
             if k.upper() not in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV")}
    clean["COMSS_REEXEC"] = "1"
    for cand in PY_CANDIDATES:
        if os.path.exists(cand):
            raise SystemExit(subprocess.call([cand, os.path.abspath(__file__)] + sys.argv[1:], env=clean,
                                              creationflags=0x08000000))
    print("paho-mqtt missing. Install with: python -m pip install paho-mqtt", file=sys.stderr)
    raise SystemExit(2)


def sweep(mqtt, topic: str, wait: float):
    """Collect retained messages under a topic filter."""
    got = {}

    def on_connect(c, u, f, rc, *a):
        c.subscribe(topic, qos=0)

    def on_message(c, u, msg):
        got[msg.topic] = msg.payload.decode("utf-8", "replace")

    c = mqtt.Client(client_id="hermesm-coms-%d" % (os.getpid() % 10000), protocol=mqtt.MQTTv311)
    c.on_connect = on_connect
    c.on_message = on_message
    try:
        c.connect(BROKER, PORT, 30)
    except Exception as e:
        raise SystemExit("broker %s:%s unreachable: %s" % (BROKER, PORT, e))
    c.loop_start()
    time.sleep(wait)
    c.loop_stop()
    try:
        c.disconnect()
    except Exception:
        pass
    return got


def group_topics(topics):
    g = defaultdict(list)
    for t, p in topics.items():
        head = t.split("/")[0]
        g[head].append((t, len(p.encode("utf-8"))))
    return g


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Review what is on the COMS bus (read-only)")
    ap.add_argument("verb", nargs="?", default="summary",
                    choices=["summary", "notes", "read", "inbox", "search", "roster", "topics", "ls"])
    ap.add_argument("arg", nargs="?")
    ap.add_argument("--since", help="notes: only topics containing this date string, e.g. 2026-12-13")
    ap.add_argument("--limit", type=int, default=40)
    ap.add_argument("--wait", type=float, default=8.0)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)

    mqtt = ensure_paho()

    if a.verb == "ls":
        filt = a.arg or "#"
        if "#" not in filt and "+" not in filt:
            filt = filt.rstrip("/") + "/#"
        got = sweep(mqtt, filt, a.wait)
        rows = sorted(((t, len(p.encode())) for t, p in got.items()), key=lambda x: x[1], reverse=True)
        if a.json:
            print(json.dumps([{"topic": t, "size": s} for t, s in rows])); return 0
        for t, s in rows[:a.limit]:
            print("%-72s %8d" % (t, s))
        return 0

    if a.verb == "read":
        if not a.arg:
            print("usage: coms read <topic>"); return 2
        got = sweep(mqtt, a.arg, max(3.0, a.wait / 2))
        if not got:
            print("(no retained payload on %s)" % a.arg); return 1
        if a.json:
            print(json.dumps(got, indent=1)); return 0
        for t, p in got.items():
            print("===== %s (%d B) =====" % (t, len(p.encode())))
            print(p)
        return 0

    filt = {"summary": "#", "notes": "notes/#", "inbox": "inbox/#",
            "roster": "registry/#", "topics": "#"}.get(a.verb, "#")
    if a.verb == "search":
        if not a.arg:
            print("usage: coms search <text>"); return 2
        filt = "#"
    got = sweep(mqtt, filt, a.wait)

    if a.verb == "search":
        needle = a.arg.lower()
        hits = [(t, p) for t, p in got.items() if needle in p.lower()]
        hits.sort(key=lambda x: -len(x[1]))
        if a.json:
            print(json.dumps({t: p[:4000] for t, p in hits}, indent=1)); return 0
        print("%d topic(s) whose payload contains %r\n" % (len(hits), a.arg))
        for t, p in hits[:a.limit]:
            i = p.lower().find(needle)
            snip = p[max(0, i - 90):i + 160].replace("\n", " ")
            print("  %-70s %6d B  ...%s..." % (t[:70], len(p.encode()), snip))
        return 0

    if a.verb in ("summary", "topics"):
        g = group_topics(got)
        if a.json:
            print(json.dumps({k: {"count": len(v), "bytes": sum(s for _, s in v),
                                  "topics": sorted(v, key=lambda x: -x[1])[:20]}
                              for k, v in g.items()}, indent=1)); return 0
        total = sum(len(v) for v in g.values())
        print("COMS %s:%s  %d retained topics\n" % (BROKER, PORT, total))
        for head in sorted(g, key=lambda h: -len(g[h])):
            v = g[head]
            print("  %-12s %4d topics  %9d B" % (head, len(v), sum(s for _, s in v)))
        notes = sorted(g.get("notes", []), key=lambda x: -x[1])[:a.limit]
        if notes:
            print("\n  largest notes:")
            for t, s in notes:
                print("    %7d B  %s" % (s, t))
        return 0

    if a.verb == "notes":
        notes = [(t, len(p.encode())) for t, p in got.items()]
        if a.since:
            notes = [x for x in notes if a.since in x[0]]
        notes.sort(key=lambda x: x[0], reverse=True)
        if a.json:
            print(json.dumps([{"topic": t, "bytes": s} for t, s in notes[:a.limit]], indent=1)); return 0
        print("%d note(s)%s\n" % (len(notes), (" since " + a.since) if a.since else ""))
        for t, s in notes[:a.limit]:
            print("  %7d B  %s" % (s, t))
        if len(notes) > a.limit:
            print("  ... %d more (raise --limit)" % (len(notes) - a.limit))
        return 0

    if a.verb == "inbox":
        rows = sorted((t, len(p.encode())) for t, p in got.items())
        if a.json:
            print(json.dumps([{"topic": t, "bytes": s} for t, s in rows], indent=1)); return 0
        print("%d inbox topic(s)\n" % len(rows))
        for t, s in rows[:a.limit]:
            print("  %7d B  %s" % (s, t))
        return 0

    if a.verb == "roster":
        rows = sorted((t, len(p.encode())) for t, p in got.items())
        print("%d registry topic(s)\n" % len(rows))
        for t, s in rows[:a.limit]:
            print("  %7d B  %s" % (s, t))
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
