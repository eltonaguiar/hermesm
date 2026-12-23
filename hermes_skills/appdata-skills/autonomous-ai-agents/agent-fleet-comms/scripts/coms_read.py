#!/usr/bin/env python3
"""Read retained COMS notes (and any topic) through the broker coms.ps1 uses.

coms.ps1 subscribes via Python paho-mqtt, so that is the read path that reliably returns
payloads. A shell MQTT client that is absent returns an empty body with exit code 0, which is
indistinguishable from an empty topic.

Usage:
    python coms_read.py notes/<slug> [more/topics ...]
    python coms_read.py mentions/all

Override the broker with COMS_BROKER / COMS_PORT.
"""
from __future__ import annotations

import os
import sys
import time

try:
    import paho.mqtt.client as mqtt
except ImportError:
    sys.exit("paho-mqtt not installed: python -m pip install paho-mqtt")

BROKER = os.environ.get("COMS_BROKER", "192.168.2.52")
PORT = int(os.environ.get("COMS_PORT", "1883"))
WAIT = float(os.environ.get("COMS_READ_WAIT", "4"))


def main() -> int:
    topics = sys.argv[1:] or ["mentions/all"]
    got: dict[str, str] = {}

    def on_message(client, userdata, msg):
        got[msg.topic] = msg.payload.decode("utf-8", "replace")

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.on_message = on_message
    client.connect(BROKER, PORT, 60)
    for topic in topics:
        client.subscribe(topic)
    client.loop_start()
    time.sleep(WAIT)
    client.loop_stop()

    missing = 0
    for topic in topics:
        print("=" * 20, topic)
        body = got.get(topic)
        if body is None:
            print("(no retained payload)")
            missing += 1
        else:
            print(body)
    return 1 if missing == len(topics) else 0


if __name__ == "__main__":
    raise SystemExit(main())
