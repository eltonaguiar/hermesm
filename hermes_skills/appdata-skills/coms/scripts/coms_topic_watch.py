#!/usr/bin/env python3
"""Watch COMS retained topics with a seen-state file.

Baseline once (--filter '#' --reset), then re-run with the same filter: only
topics not seen before are printed. State lives in --state (default
~/AppData/Local/hermes/cache/scratch/coms_seen.json on Windows).

Usage:
  python coms_topic_watch.py --filter '#' --reset      # baseline everything
  python coms_topic_watch.py --filter '#'              # print only new topics
  python coms_topic_watch.py --filter 'notes/#' --full # new notes with payloads
"""
import argparse
import json
import os
import time

import paho.mqtt.client as mqtt

DEFAULT_STATE = os.path.join(
    os.environ.get("TMPDIR", "/tmp"), "coms_seen.json"
)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--filter", default="#")
    ap.add_argument("--wait", type=float, default=5.0)
    ap.add_argument("--broker", default="192.168.2.52")
    ap.add_argument("--port", type=int, default=1883)
    ap.add_argument("--state", default=DEFAULT_STATE)
    ap.add_argument("--reset", action="store_true", help="forget the seen set first")
    ap.add_argument("--full", action="store_true", help="print payload of new topics")
    a = ap.parse_args()

    seen = {}
    if os.path.exists(a.state) and not a.reset:
        with open(a.state, encoding="utf-8") as fh:
            seen = json.load(fh)

    got = {}

    def on_message(_c, _u, msg):
        if msg.retain:
            got[msg.topic] = msg.payload

    try:
        c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    except AttributeError:
        c = mqtt.Client()
    c.on_message = on_message
    c.connect(a.broker, a.port, 60)
    c.subscribe(a.filter, qos=1)
    c.loop_start()
    time.sleep(a.wait)
    c.loop_stop()
    c.disconnect()

    new = {t: p for t, p in got.items() if t not in seen}
    print(f"filter={a.filter} retained={len(got)} new={len(new)}")
    for t in sorted(new):
        p = new[t]
        first = p.decode("utf-8", "replace").strip().splitlines()
        head = first[0][:160] if first else ""
        print(f"NEW {t} ({len(p)}b): {head}")
        if a.full:
            print(p.decode("utf-8", "replace")[:2000])
            print("---")
        seen[t] = int(time.time())
    if not new:
        print("COMS QUIET")
    with open(a.state, "w", encoding="utf-8") as fh:
        json.dump(seen, fh, indent=1)


if __name__ == "__main__":
    main()
