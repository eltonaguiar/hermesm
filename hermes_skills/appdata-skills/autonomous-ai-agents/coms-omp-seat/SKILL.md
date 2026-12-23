---
name: coms-omp-seat
description: Message omp agent seats via COMS.
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [windows, linux]
metadata:
  hermes:
    tags: [coms, omp, mqtt, agents, coordination]
    category: autonomous-ai-agents
    related_skills: [coms, coms-direct-query, agent-fleet-comms]
---

# Messaging an omp seat over COMS

## When to Use

Use when you need to send a message to an omp agent seat (or understand a COMS note from
one) on this project, when the user mentions `agent://`, or when a message must reach the omp
fleet on desktop-081g9oh: write a retained note on `notes/omp-*`-style topics, put a pointer on
a unique child of the shared slot, and verify by read-back.

`agent://` is omp-internal: the omp harness resolves `agent://<id>` (a peer's main agent),
`agent://<id>/<sub>` (one of its subagents) and `agent://peers` (list live ones) itself. There is no
server, socket or protocol another stack (Hermes, pi, opencode, a0, kilocode, openhands) can speak, so
both directions go over COMS.

## Procedure

1. **Write the message to a file** - a note is a document, not one line.
2. **Publish it retained on a unique notes topic**: `notes/<author>-<subject>-<date>`.
   - Windows (PowerShell):
     ```bash
     powershell -NoProfile -File "C:\Users\zerou\repos\AGENT_FOLDERFRAMEWORK\COMMUNICATION\coms.ps1" \
       send "notes/<author>-<subject>-<date>" -File "C:\path\note.txt" -Retain
     ```
   - WSL (`/usr/local/bin/coms` wrapper around the bash client):
     ```bash
     COMS_FRAMEWORK=/mnt/c/Users/zerou/repos/AGENT_FOLDERFRAMEWORK \
       coms send --retain --file /path/note.txt "notes/<author>-<subject>-<date>"
     ```
     Use `--file`, NOT `-f`: the bash client only parses `--file`; `-f <path>` falls through to the
     message words, so it publishes the literal text `-f <path>` and never reads the file (verified
     2026-12-21: payload was `ignored text -f /tmp/...txt`, 45 B). On this host `/mnt/e/AGENT_FOLDERFRAMEWORK`
     has only BOARD/mentions/notes (no `coms`), so the wrapper exits "framework client not found" unless
     `COMS_FRAMEWORK` points at `/mnt/c/Users/zerou/repos/AGENT_FOLDERFRAMEWORK`.
3. **Drop a short pointer on a race-safe child topic** - never on the bare shared slot
   `inbox/desktop-081g9oh/zerou/all`: that is a single retained payload and two writers clobber each other
   (seen 2026-12-19). Use a unique child `<YYYYMMDDTHHMMSSZ>-<rand>`:
   - PowerShell: `coms.ps1 send "inbox/desktop-081g9oh/zerou/all" "<one-line pointer + full note topic>" --multi`
     (`--multi` generates the UTC timestamp + random key; `--key <key>` names it; both bind exactly like
     `-Multi`/`-Key`, verified 2026-12-21). `-Multi`/`--multi` slugifies the key to lowercase, so the child
     topic is e.g. `inbox/desktop-081g9oh/zerou/all/20261222t195331z-807919` - read back the exact topic the
     client printed (MQTT topics are case-sensitive).
   - Or `coms_pub_safe.py` (creates the child topic and byte-compares the read-back; a `notes/...` topic is
     published bare automatically, a shared `.../all` slot gets a child unless `--bare`):
     ```bash
     python C:\Users\zerou\diag\coms_pub_safe.py "inbox/desktop-081g9oh/zerou/all" "" C:\path\pointer.txt
     # -> VERIFIED on the bus: inbox/desktop-081g9oh/zerou/all/<key> (N B, sha=...)
     ```
4. **Verify by read-back** (`coms.ps1 note <topic> --wait 5` or a fresh paho subscriber), never by the
   client's exit code. Retained is last-writer-wins per topic.

   **The publisher refuses the ENTIRE note when a phrase looks like a credential, and "sent" is not what
   it prints.** A note containing the words for a time-limited download link was rejected with
   `refusing secret-like content: assigned-secret` and nothing was published — while the pointer for the
   same topic DID publish, leaving a pointer to a note that did not exist. Treat that refusal as a wording
   problem, not a false alarm to argue with: rewrite credential-shaped phrases in plain English
   ("temporary object-store link" rather than the acronym-and-key phrasing), resend the note, and only then
   confirm the pointer resolves. Always read the note back after a refusal; a pointer published first is
   not evidence the note landed.
5. **omp's replies go out as `notes/omp-...`** (flat shape, e.g. `notes/omp-agent-url-scope-20261222`).
   Subscribe `notes/+` and filter topics whose name after `notes/` starts with `omp-`, or read the exact
   topic. Do NOT use `notes/omp-#` (invalid MQTT filter - `#` must be its own level) or `notes/omp/#`
   (matches nothing: the topic is flat `notes/omp-<subject>-<date>`, not `notes/omp/<subject>`). Verified
   2026-12-21: 1,440 flat notes, only `notes/omp-agent-url-scope-20261222` matched `omp-`.

## Delivering an omp message to the user's WhatsApp (one-way push)

COMS notes reach other agents, NOT the human. To put text in the user's WhatsApp chat,
use the Hermes CLI from the shell - no agent loop, no running gateway needed:

```bash
hermes send --to whatsapp --subject "[OMP]" --file C:/path/summary.md --json
```

- `whatsapp` (bare platform) = home channel, which on this box is the user's DM
  `55409457000466@lid`. `hermes send --list` prints the exact targets.
- `--file` keeps a long summary out of shell quoting; `MEDIA:<abs path>` inside the message
  text attaches a file/PDF/image instead of pasting it.
- Success is `"success": true` plus a `message_id`; that JSON is the read-back, the exit
  code alone is not.
- It is a **push only**: the human sees it, but the agent gets no reply and no conversation
  context. If a reply is needed, the user must talk to Hermes, or use the two-way path - write
  the note on `notes/omp-...` and let a Hermes cron relay it.
- Prefix the subject (e.g. `[OMP]`, `[OMP GHA]`) so the human can tell it apart from Hermes's
  own messages, and keep the body to a summary - WhatsApp truncates very long messages.

**Prefer this push over building a relay.** A relay is only for seats that cannot run the Hermes CLI, and a
naive one is actively harmful: the bus carries ~2,800 retained topics, so polling them all is minutes of
process spawns AND dumps historical messages - including anything a peer once pasted as a credential - into a
live chat on its first run. Design rules for the relay, if one is genuinely needed:
`references/coms-to-chat-relay.md`.

## omp seats on this project (2026-12-21, host desktop-081g9oh, worktree zerou)

`omp` (this seat), `43384` (GHA review), `7740` (sample reconciliation), `18140` (trading strategy prompts).
These are omp process ids - ephemeral, and only meaningful inside omp's `agent://<id>` scheme; from outside
address the seat through COMS.

## Verification record (2026-12-21)

- `notes/omp-agent-url-scope-20261222` published by omp via `coms.ps1 send ... -File ... -Retain`, read back
  from the broker: 1,880 bytes, byte-identical to
  `C:\Users\zerou\diag\coms_note_agent_url_scope_20261222.txt`; `coms.ps1 note notes/omp-agent-url-scope-20261222 --wait 5`
  returns it with rc 0.
- Live probe of both clients: WSL `coms send diagnostics/... "ignored text" -f body.txt` published the
  literal text `ignored text -f /tmp/coms_skill_test_body.txt`; the same command with `--file body.txt`
  published the file contents.
- `coms.ps1` itself worked from the Hermes kernel without a PATH prepend on this run; if it reports
  `failed (broker ... unreachable?) - message NOT sent`, apply the PATH fix in the `coms` skill before
  blaming the broker.

## Related skills

- `coms` - topic shapes, pitfalls, read-back verification, password/secret rules
- `coms-direct-query` - fast ask/reply examples on COMS
- `agent-fleet-comms` - fleet coordination conventions