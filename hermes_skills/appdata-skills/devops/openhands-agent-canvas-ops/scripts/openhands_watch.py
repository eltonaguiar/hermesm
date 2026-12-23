"""Cheap deterministic state probe for a Hermes cron `monitor` gating an
OpenHands conversation keep-alive.

Prints ONE compact line; no timestamps, so unchanged state produces identical
bytes and the cron's LLM run is skipped.

Outputs:
  ACTIVE                     - agent is running; do not interrupt
  IDLE n=<count> last=agent  - agent finished its turn, waiting for a reply
  IDLE n=<count> last=user   - finished with no agent reply yet
  STALLED n=<count>          - last event is user's and it is >20 min old
  UNREACHABLE <err>          - server down / auth failed

Edit BASE/CID/KEY_FILE for the target. Key: C:\\Users\\zerou\\diag\\keys\\openhands_session_key.txt
(never printed).
"""
import json
import urllib.request
import urllib.error
from datetime import datetime, timezone

BASE = "http://localhost:8000"
CID = "<conversation-id>"
KEY_FILE = r"C:\Users\zerou\diag\keys\openhands_session_key.txt"


def main():
    try:
        key = open(KEY_FILE, encoding="utf-8").read().strip()
    except OSError as e:
        print("UNREACHABLE nokey", type(e).__name__)
        return
    hdr = {"X-Session-API-Key": key}

    def get(path):
        r = urllib.request.Request(BASE + path, headers=hdr)
        with urllib.request.urlopen(r, timeout=15) as resp:
            return json.loads(resp.read())

    try:
        conv = get(f"/api/conversations/{CID}")
        cnt = get(f"/api/conversations/{CID}/events/count")
    except urllib.error.HTTPError as e:
        print("UNREACHABLE http", e.code)
        return
    except Exception as e:
        print("UNREACHABLE", type(e).__name__)
        return

    status = conv.get("execution_status") or "?"
    n = cnt.get("count", cnt) if isinstance(cnt, dict) else cnt
    updated = conv.get("updated_at") or ""

    if status in ("running", "paused"):
        print("ACTIVE")
        return

    last = "?"
    try:
        evs = get(f"/api/conversations/{CID}/events")
        evs = evs if isinstance(evs, list) else evs.get("items", evs.get("events", []))
        if evs:
            e = evs[-1]
            last = e.get("source") or (e.get("llm_message") or {}).get("role") or "?"
    except Exception:
        pass

    if last == "user":
        age = None
        try:
            t = datetime.fromisoformat(updated.replace("Z", "+00:00"))
            age = (datetime.now(timezone.utc) - t).total_seconds() / 60
        except Exception:
            pass
        if age is not None and age > 20:
            print(f"STALLED n={n}")
        else:
            print(f"IDLE n={n} last=user")
    else:
        print(f"IDLE n={n} last={last}")


if __name__ == "__main__":
    main()
