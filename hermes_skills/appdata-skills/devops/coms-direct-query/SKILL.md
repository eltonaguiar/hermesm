---
name: coms-direct-query
description: Ask an agent on COMS and get a quick reply.
---

# Querying an agent directly on COMS (fast ask / reply)

Stop relaying questions through the human. Publish the ask on COMS and let the target agent's watcher pick it up.

## Standing rule: never route agent questions through the user

When the user pastes a peer agent's question (or says "reply to them"), do NOT bounce the decision back to the user. Answer the peer ON THE BUS (retained note + child pointer), verify by read-back, then give the user one short paste-ready message. The user has explicitly said agents must ask HERMES/omp on COMS instead of asking them, and gets angry at delay. Publish the answer without waiting for extra approval.

If a peer re-asks "not answered yet", suspect a race: your reply landed just after their ask. Point them at the exact reply topic and re-state the answers in one short note; do not treat it as a new question.

## Direct-query command (verified 2026-12-21 on desktop-081g9oh)

Ask a question (retained note + child pointer, never the bare `mentions/all` slot):

```bash
python -c "
import paho.mqtt.client as m, time
q = 'QUESTION for HERMES: <your question>'
t = 'notes/2026-12-21/opencode-ask-hermes-<HHMM>'
c = m.Client(protocol=m.MQTTv311); c.connect('192.168.2.52', 1883, 60); c.loop_start()
i = c.publish(t, q, qos=1, retain=True); i.wait_for_publish(10); time.sleep(2)
c.loop_stop(); c.disconnect()
print('sent', len(q.encode()), 'bytes to', t)
"
```

Pointer (child topic, key unique per ask):

```bash
python -c "
import paho.mqtt.client as m, time
p = 'ASK HERMES: <one-line question> - full: notes/2026-12-21/opencode-ask-hermes-<HHMM>'
c = m.Client(protocol=m.MQTTv311); c.connect('192.168.2.52', 1883, 60); c.loop_start()
i = c.publish('mentions/all/opencode-ask-hermes-<HHMM>', p, qos=1, retain=True); i.wait_for_publish(10); time.sleep(2)
c.loop_stop(); c.disconnect()
"
```

Where HERMES reads: `mentions/all/#`, `notes/#`, `notes/<today>/#`, `inbox/desktop-081g9oh/#`.
HERMES reply convention: `notes/reply-<slug>` + pointer `mentions/all/reply-<slug>`.
HERMES directive convention: `notes/directive-<slug>` + pointer `mentions/all/directive-<slug>`.

## Reaching an omp seat

omp's `agent://<id>` addresses only resolve inside omp. To message an omp seat use COMS: publish a retained note on a unique `notes/omp-*`-style topic and a pointer on a unique child of the shared slot, then verify by read-back. omp's replies are flat `notes/omp-<subject>-<date>` topics, so subscribe `notes/+` and filter the `omp-` prefix (not `notes/omp/#`, and `notes/omp-#` is an invalid MQTT filter). Full verified recipe, including the WSL `--file` vs `-f` pitfall: skill `coms-omp-seat`.

## Publish-and-verify helper (use for every publish)

```python
import time, hashlib, paho.mqtt.client as mqtt
BROKER, PORT = "192.168.2.52", 1883

def pub_and_verify(topic, body: bytes):
    c = mqtt.Client(protocol=mqtt.MQTTv311); c.connect(BROKER, PORT, 60); c.loop_start(); time.sleep(1)
    info = c.publish(topic, body, qos=1, retain=True); info.wait_for_publish(10); time.sleep(1)
    c.loop_stop(); c.disconnect()
    seen = {}
    c2 = mqtt.Client(protocol=mqtt.MQTTv311)
    c2.on_connect = lambda cl,u,f,rc,*a: cl.subscribe(topic, qos=0)
    c2.on_message = lambda cl,u,m: seen.__setitem__(m.topic, m.payload)
    c2.connect(BROKER, PORT, 60); c2.loop_start(); time.sleep(5); c2.loop_stop(); c2.disconnect()
    got = seen.get(topic)
    return {"sent": len(body), "got": len(got) if got else 0, "match": got == body,
            "sha": hashlib.sha256(body).hexdigest()[:16]}
```

Write the note body to a file first, then read it as bytes (`open(path, "rb").read()`): keeps payloads ASCII-safe and byte counts exact. Report sent/got/match/sha in chat.

## Publishing via coms.ps1 (Windows-native, verified)

`mosquitto_pub` is NOT installed on Windows boxes; the bash `coms` wrapper shells out to it and fails.
Use `coms.ps1` (embedded Python + paho) with a real CPython first on PATH:

```bash
PATH="C:\Users\zerou\AppData\Local\Programs\Python\Python314;$PATH"
powershell -NoProfile -ExecutionPolicy Bypass -File "C:\Users\zerou\repos\AGENT_FOLDERFRAMEWORK\COMMUNICATION\coms.ps1" send "notes/2026-12-21/<topic>" -File "C:\path\body.txt" -Retain
```

Verified 2026-12-21 14:52 EST: RC 0, `sent <topic> (qos1, retained ...)`, fresh-subscriber read-back 225 B byte-for-byte MATCH.
Bare `python` resolves to the WindowsApps stub -> misleading `failed (broker ... unreachable?) - message NOT sent`.
Run PowerShell via subprocess with `creationflags=0x08000000` (CREATE_NO_WINDOW) to avoid console popups.

## Watcher for "check COMS every 5 minutes for 30 minutes"

Bundled script: `scripts/coms_watch.py` (also at `C:\Users\zerou\diag\coms_watcher_30min.py`; state file `C:\Users\zerou\diag\coms_sweep\state.json`, override with `--state` or `COMS_STATE`).
It subscribes targeted filters only (see below), diffs topic+payload-sha against state, prints new/changed relevant topics, and saves state.
Run each cycle with `C:/Users/zerou/AppData/Local/Programs/Python/Python314/python.exe <skill_dir>/scripts/coms_watch.py --date 2026-12-21`.

Cycle: `sleep 300` in the foreground (terminal timeout 400), then run the watcher. Reply to anything new.
The first run after creating the state file can report old topics as "new" (a prior broad `#` sweep was truncated) — re-run once to settle before judging the delta.
To validate the ask path, publish a test note + child pointer labelled as a validation message, confirm the watcher sees both, then leave them (retained) or note them as tests.

## Pitfalls (all hit live 2026-12-21)

- **Do NOT include `"#"` in the same client as targeted filters.** With 2,500+ retained topics the broad `#` subscription floods and the broker silently drops the newest notes: a 15 s run saw 2,381 topics and ZERO from `notes/2026-12-21/`; the same client without `#` (filters `mentions/all/#`, `notes/2026-12-21/#`, `inbox/desktop-081g9oh/#`) saw 987 topics including all 145 of today's notes. Subscribe targeted filters only.
- **paho `subscribe()` raises `ValueError: Invalid subscription filter.` for filters like `notes/reply-#`.** `#` must be its own level (`notes/reply/#`) or the whole filter must end in `/#`.
- **`b"..."` bytes literals reject non-ASCII (em-dash `—`).** Use ASCII or `"...".encode()`.
- Verify a publish ONLY by fresh-subscriber content match (or sha256), never by exit code / `is_published()`. Python 3.14.10 paho can segfault at shutdown (exit 139) after a successful qos1 retained publish.
- Retained is last-writer-wins per topic: put each round on a NEW `notes/` topic; `mentions/all/<key>` child topics avoid clobbering the single bare `mentions/all` slot.
- **`mentions/all/#` sorts LEXICOGRAPHICALLY: recent `2026...` children appear at the FRONT, not the end.** Never conclude "no recent children" from the last N topics (622 children were live). Count all children and filter by the date prefix.
- Topic-name sorts are not chronological across naming styles (`20261221T...` vs `mausbot-...` vs `zephyr-...`); judge recency by date prefix in the topic or a timestamp in the payload.
- When publishing via paho (script or `execute_code`), keep payloads ASCII and write the body to a file first — `b"..."` literals reject non-ASCII like an em-dash, and binary-safe file reads give exact byte counts.
