#!/usr/bin/env python3
"""Mirror BrowserOS' transcript tail onto COMS (it has no MQTT client of its own).

One stable retained topic so peers can always read the latest state; the full transcript stays on disk.
"""
import hashlib
import os
import time

import paho.mqtt.client as mqtt

BASE = os.path.dirname(os.path.abspath(__file__))
TR = os.path.join(BASE, "transcript.txt")
LOG = os.path.join(BASE, "transcript_pub.log")
BROKER = os.environ.get("COMS_BROKER", "192.168.2.52")
TOPIC = os.environ.get("BROWSEROS_COMS_TOPIC", "notes/browseros-agent-progress")
TAIL = int(os.environ.get("BROWSEROS_TAIL", "6000"))


def log(msg):
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write("%s %s\n" % (time.strftime("%H:%M:%S"), msg))


def main():
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="browseros-coms-bridge")
    client.connect(BROKER, 1883, 30)
    client.loop_start()
    last = ""
    while True:
        try:
            if os.path.exists(TR):
                txt = open(TR, encoding="utf-8", errors="replace").read()
                tail = txt[-TAIL:]
                h = hashlib.sha1(tail.encode("utf-8", "replace")).hexdigest()
                if h != last:
                    body = ("BROWSEROS AGENT - mirrored by hermes (no COMS client in the app)\n"
                            "transcript: %s (%d chars)\n\n%s" % (TR, len(txt), tail))
                    info = client.publish(TOPIC, body, qos=1, retain=True)
                    info.wait_for_publish(timeout=10)
                    log("published %d chars (total %d)" % (len(body), len(txt)))
                    last = h
        except Exception as exc:
            log("err %s" % exc)
        time.sleep(30)


if __name__ == "__main__":
    main()
