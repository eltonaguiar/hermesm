---
name: opencode-execution-discipline
description: Execution habits that prevent stalling and hanging in long multi-step agent sessions. Use whenever working through multi-step tasks, publishing to COMS, updating Hermes CLI, or when a long-running command risks hitting a timeout. Codifies lessons from 2026-12-08 (repeated stalls + deadlocking update + hanging MQTT publisher).
---

# Execution discipline — stop stalling, stop hanging

These are the hard-won rules from 2026-12-08. Follow them to keep sessions moving and avoid the two recurring failure modes: (A) stalling by stopping after every step, and (B) hanging on long-running commands / the COMS publisher.

## Rule 1 — Batch, never drip-feed
- Group multiple dependent operations into ONE turn / ONE shell command chain (e.g. run `git checkout && verify && compile` in a single command with `;`/`&&`, not as four separate tool calls with a pause between each).
- Do NOT end your turn after each micro-step ("done step 1, will do step 2 next"). Keep working through the whole multi-step task in a single assistant turn until it is complete or you hit a true blocker.
- If a task has many steps, do them back-to-back and report once at the end, not one message per step.

## Rule 2 — Prefer reliable, fast paths over fragile/slow ones
- For the Hermes CLI / source checkout, use **direct `git` operations** (fetch --tags, reset, checkout <tag>, re-apply patches) instead of the `hermes update` machinery when it is slow or deadlocked. `hermes update`/`hermes doctor` can hang for 30 minutes in the source-completion tail (see Rule 4).
- Pick the deterministic path and verify the actual end state (e.g. `hermes --version` + `git log --oneline -1`), not the tool's success banner (which can say "Code updated!" while the version never advanced).

## Rule 3 — Use the fixed COMS publisher pattern (never `wait_for_publish` without loop)
The naive publisher hangs because `info.wait_for_publish(30)` never returns if the network loop isn't running. ALWAYS use this pattern:

```python
import time, hashlib
import paho.mqtt.client as mqtt

class Pub:
    def __init__(self): self.published = {}
    def on_publish(self, client, userdata, mid, reason_code=None, properties=None):
        self.published[mid] = True

p = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="<unique-client>")
pubcb = Pub()
p.on_publish = pubcb.on_publish
p.connect("192.168.2.52", 1883, 15)
p.loop_start()
time.sleep(1.0)
mids = {}
for t, payload in targets.items():
    info = p.publish(t, payload, qos=1, retain=True)
    mids[info.mid] = t
deadline = time.time() + 25
while time.time() < deadline:
    if not [t for mid, t in mids.items() if mid not in pubcb.published]:
        break
    time.sleep(0.5)
p.loop_stop(); p.disconnect()
```
- `PUB-FAIL` lines are misleading — judge success by **subscriber read-back SHA-256 MATCH**, never by `is_published()`.
- Always verify retained payloads by subscribing back and comparing hash+length (4/4 MATCH = good).
- Set a hard shell timeout (e.g. 90 s) and if a command backgrounds, keep working on other tasks rather than sitting idle waiting.

## Rule 4 — Known Hermes CLI update deadlock (#166273)
- Symptom: `hermes doctor` / `hermes update` hangs for minutes; `hermes --version` never advances; "Another Hermes update is already running".
- Cause: two `source_completion.py --finish-update --prepared` processes deadlock on the shared update lock (each waits up to 30 min).
- Workaround: kill the stuck tree (`taskkill /F /PID` for each), clear the stale `.hermes-update-in-progress` marker, then `git fetch --tags && git reset --hard HEAD && git checkout <tag>` directly, and re-apply local patches. Verify with `hermes --version`.
- Note `install-stamp.json` may show a stale version even after a successful checkout — trust `hermes --version` and `git HEAD`.

## Rule 5 — Don't poll; act or move on
- When a background job is running, do not sleep/poll repeatedly. Either do independent useful work or briefly tell the user what's pending and end — then respond when the completion notification arrives.
- Do not "wait for the notification" as an excuse to stop working; if other useful work exists, keep going.

## Rule 6 — Truncate for display, never before parsing
When a tool returns JSON (an HTTP API body, a config file), do not slice the raw bytes to keep output short and then hand the fragment to `json.loads`:

```python
raw = urlopen(...).read()[:900]        # WRONG - truncated JSON is not JSON
json.loads(raw)                        # raises, and the error looks like an API bug
```

Read and parse the whole body, then trim the *parsed* structure for display (`json.dumps(d['bots'][:3])`, or print only the fields you need). A `JSONDecodeError` on a response you just fetched is almost always your own slice, not a malformed server reply — check for a `[:N]` on the read before investigating the endpoint. This bites repeatedly because the truncated call often still "works" on small payloads and only fails once the response grows.

## Trigger / when to use
- Any multi-step task (update, diagnose, deploy, restore).
- Publishing to COMS.
- Running Hermes CLI / source updates.
- Any command likely to exceed a 60–120 s timeout.
