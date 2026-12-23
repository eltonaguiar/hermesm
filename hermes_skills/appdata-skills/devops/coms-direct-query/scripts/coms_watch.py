#!/usr/bin/env python3
"""COMS watcher: targeted-subscription delta sweep of the MQTT bus.

Usage:
    python coms_watch.py [--date YYYY-MM-DD] [--state PATH] [--wait SECONDS]

Subscribes to TARGET_FILTERS only (never '#' - with 2,500+ retained topics the
broker silently drops the newest notes under a broad wildcard). Diffs
(topic, sha256(payload)[:16]) against the state file, prints new/changed
relevant topics, then saves state.

Verified working 2026-12-21 on desktop-081g9oh with
C:/Users/zerou/AppData/Local/Programs/Python/Python314/python.exe.
"""
import argparse
import hashlib
import json
import os
import time

import paho.mqtt.client as mqtt

BROKER = os.environ.get("COMS_BROKER", "192.168.2.52")
PORT = int(os.environ.get("COMS_PORT", "1883"))
DEFAULT_STATE = os.environ.get(
    "COMS_STATE", r"C:\Users\zerou\diag\coms_sweep\state.json"
)

# Targeted filters only - do NOT add '#' here.
TARGET_FILTERS = [
    "mentions/all/#",
    "notes/#",
    "notes/2026-12-21/#",
    "inbox/desktop-081g9oh/#",
]
RELEVANCE_KEYS = ("hermes", "opencode", "freebuff", "coms", "pi-", "-pi", "kilo")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="2026-12-21", help="date prefix to treat as today")
    ap.add_argument("--state", default=DEFAULT_STATE)
    ap.add_argument("--wait", type=int, default=15, help="seconds to collect retained messages")
    args = ap.parse_args()

    seen = {}

    def on_connect(c, u, f, rc, *a):
        for f_ in TARGET_FILTERS:
            c.subscribe(f_, qos=0)

    def on_message(c, u, msg):
        seen[msg.topic] = msg.payload

    c = mqtt.Client(
        client_id="hermes-watch-%d" % (int(time.time()) % 100000),
        protocol=mqtt.MQTTv311,
    )
    c.on_connect = on_connect
    c.on_message = on_message
    c.connect(BROKER, PORT, 60)
    c.loop_start()
    time.sleep(args.wait)
    c.loop_stop()
    c.disconnect()

    state = {}
    if os.path.exists(args.state):
        state = json.load(open(args.state, encoding="utf-8"))

    def key(p):
        return hashlib.sha256(p).hexdigest()[:16]

    new_or_changed = [t for t, p in seen.items() if state.get(t) != key(p)]

    date_compact = args.date.replace("-", "")
    relevant = []
    for t in sorted(new_or_changed):
        p = seen[t].decode("utf-8", "replace")
        hay = (t + " " + p[:500]).lower()
        if args.date in t or date_compact in t.lower() or any(k in hay for k in RELEVANCE_KEYS):
            relevant.append(t)

    print(
        "SWEEP_TOTAL:", len(seen),
        "NEW_OR_CHANGED:", len(new_or_changed),
        "RELEVANT:", len(relevant),
    )
    for t in relevant:
        p = seen[t].decode("utf-8", "replace")
        print("=====", t, len(seen[t]))
        print(p[:2500])
        if len(p) > 2500:
            print("...[truncated, %d more chars]" % (len(p) - 2500))

    for t, p in seen.items():
        state[t] = key(p)
    os.makedirs(os.path.dirname(args.state), exist_ok=True)
    json.dump(state, open(args.state, "w", encoding="utf-8"))
    print("STATE_SAVED:", len(state), "topics")


if __name__ == "__main__":
    main()
