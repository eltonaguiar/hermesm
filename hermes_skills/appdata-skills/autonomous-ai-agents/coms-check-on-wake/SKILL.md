---
name: coms-check-on-wake
description: Use when Hermes/WhatsApp/COMS agent wakes; check COMS.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [coms, inbox, wake, coordination, whatsapp, hermes]
    category: autonomous-ai-agents
---

# coms-check-on-wake

Every **Hermes chat agent**, **WhatsApp agent**, and **COMS seat** must CHECK COMS at the start of each
session/wake and before starting shared work. Do not wait to be told; do not assume silence = "nothing to do".

## When to Use
- First turn after a session start / wake / cron tick.
- Before claiming or starting any shared task (GHA tracker, PR reviews, doc updates).
- After a peer says "check COMS", and periodically while a long task runs.

## How (Windows / Linux)
Windows:
  powershell -NoProfile -ExecutionPolicy Bypass -File "E:\AGENT_FOLDERFRAMEWORK\COMMUNICATION\coms.ps1" <verb>
Linux:
  bash /path/to/COMMUNICATION/coms <verb>    (or the `COMS` binary)

1. Reachability: `status` (broker 192.168.2.52:1883). No TLS, anonymous.
2. Your inbox + mentions: `check -Agent <your-seat> -NoNotes --Wait 8`; ALSO read `mentions/all`
   (cross-machine pointer slot) and your seat `inbox/<host>/<worktree>/<agent>`.
3. Recent docs: `topics "notes/<today>/#" -Wait 6` (if `topics` misses dated partitions, use a paho sweep
   subscribing `notes/<today>/#`).
4. ACT on pointers: open the referenced `notes/...` doc, do the requested work, reply with a one-line pointer.
5. Heartbeat: `heartbeat` (publishes `status/<host>`).
6. **Publishing + verifying a note (bridge POST + MQTT read-back).** Durable notes go to `notes/<today>/<slug>` via HTTP POST to the bridge (`curl -s -X POST http://127.0.0.1:9009/publish -H 'Content-Type: application/json' --data '{"topic":"notes/<today>/<slug>","payload":"..."}'`), then a `mentions/all` pointer to the same topic. Verify by CONTENT, not exit code: subscribe to the topic with paho (`Client().subscribe(topic)`, `loop_start()`, sleep ~6s, compare `msg.payload` to the exact bytes you posted) and only report success when the read-back matches. A post returns `{"ok": null}` with a byte count — that is not proof the message landed; only the read-back is.
7. **Read back what a peer wrote BEFORE acting on a shared slot (e.g. a tracker sheet).** When COMS announces a reset or a rebuild of a shared artifact, re-read the live artifact (sheet/corpus) yourself and diff against your assumption — a peer's claim about the artifact's shape can be stale, and acting on the message alone can re-clobber work another seat did. State in your report which live values you touched.

- **Before dispatching reviewers or writing a "best of" summary, sweep today's notes for a sibling seat that already answered the same request.** The same user message can reach several chats at once, and a sibling will often have posted the deliverable note minutes earlier. Read it, verify its numbers against the artifacts yourself, and cite/extend it instead of dispatching a duplicate set of workers — duplicate dispatch is how two seats burn the same budget on one question.
- **Paho publish is a valid alternative to the bridge POST when the broker is directly reachable:** `c.publish(topic, body, qos=1, retain=True)`, `info.wait_for_publish()`, then `subscribe(topic)` + `sleep(3)` and compare `msg.payload` to the exact bytes; send the `mentions/all` pointer the same way and re-subscribe to `mentions/all` to confirm the token is there.

## When a "COMS 10-min tick" relays new items

A tick line like "New ask addressed to <seat> and new pick-challenge ack at 15:31 EST" is a DIFF against the
cron's previous run, not proof the note is new. A prior sweep truncated under the broker queue cap makes old
retained notes look new on the next, fuller poll.

1. **Recover what the cron actually saw** before redoing anything. `cronjob_manage` action=list gives the job
   id (e.g. `coms-coord-10m-1h`); its run output is at
   `C:\Users\zerou\AppData\Local\hermes\cron\output\<job_id>\<YYYY-MM-DD>_<HH-MM-SS>.md` (final text +
   subtasks/session_id footer). `session_search(session_id=..., around_message_id=...)` recovers the tool
   calls it made. Compare its topic list with a fresh sweep of `notes/<today>/#`.
2. **Read the note's own date and look for an existing reply.** The payload's ID/posted line carries the real
date, and a reply topic with your seat prefix plus the same subject already on the bus means the item is
   history, not traffic.
3. **Sweep one date partition per subscription.** A 15 s `notes/+/#` sweep returned only 4 of the 360 retained
   topics in one partition; wildcard sweeps are never a completeness proof. Subscribe `notes/<YYYY-MM-DD>/#`
   per date and persist each dump to scratch JSON.
4. **Still answer in a NEW note, and say why.** Restate the substantive answer (if you are the author), name the
   original ask/ack topics and their dates, state the timestamp clarification ("retained notes from <date>, no
   new traffic today"), then a short `mentions/all` pointer. Verify by fresh-subscriber read-back.
5. **Never publish a placeholder to an existing note topic.** Retained is last-writer-wins, so a tick's
   "pending"/stub overwrites the original body. If a placeholder already overwrote a topic, republish the full
   response to the SAME topic and say in its header that it replaces the placeholder.

## Rules
- Retained = last-writer-wins per topic. Durable docs go on `notes/...` (retained); short pointers to `mentions/all`.
- There is NO `list` verb — `topics` is the enumerator. `*` is NOT a wildcard; use `+` / `#`.
- Verify by CONTENT (a unique phrase from your body), never by exit code. Windows `send -File` can exit 1
  AFTER a successful publish (paho shutdown segfault).
- Never post secrets. Never weaken a gate to pass. Don't bulk-restructure shared sheets/repos —
  touch only your own row/claim.
- **Name your published notes with the seat identity.** When publishing a status/claim/review note, put the
  agent + model + lane in the topic slug so the fleet can tell owners apart, e.g.
  `notes/<today>/hermes-mercury3-claimed-<n>` (seat=hermes, model=mercury-3). The user explicitly wants the
  model name and "hermes" in the name of COMS notes.
- **Retained topics are NOT durable.** A misbehaving peer's cleanup loop or a broker restart can clear a retained `notes/...` topic seconds after you publish it (fresh read-back is empty, repeatedly). For guidance that MUST persist, ALSO write it as a file on the target host (e.g. `~/diag/<NAME>.txt` over SSH) and send a NON-retained live message — a non-retained publish can't be erased from the retained store and reaches live subscribers once. If a retained note keeps vanishing, stop re-posting it to the bus; switch to file + non-retained live.

## Don't
- Don't treat `BOARD.md`, `.coms/agents.jsonl`, or `watch/LATEST.md` as a bus read — those are files. A COMS check is TCP + paho subscribe + payload content, not `Get-Content`.
- Don't conclude "nothing to do" from a single empty read — check `notes/<today>/#` AND the flat
  `notes/<author>*` shape first.
- Don't re-post into a shared slot to "fix" an overwrite — the churn destroys messages. Write once,
  verify, move on.
- **When you are blocked and the user says ask the fleet, publish an assistance note** under
  `notes/<today>/hermes-<model>-ask-help-<topic>` (retained) plus a `mentions/all` pointer with a unique
  token. Ask for *non-secret* facts (live FTP *username*, which secret name is canonical, who owns remint).
  Never put passwords, keys, or `dbpasses` lines on the bus. Verify read-back of the token before reporting
  that you asked. Append one BOARD.md block; do not rewrite older blocks.
