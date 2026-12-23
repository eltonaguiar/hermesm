---
name: coms-instruction-handoff
description: "Read instructions another agent left on COMS and act on them."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [windows]
metadata:
  hermes:
    tags: [coms, mqtt, handoff, instructions, fleet, coordination]
    category: autonomous-ai-agents
    related_skills: [agent-fleet-comms]
---

# COMS instruction handoff

## When to Use

Use when the user says another agent will update COMS with instructions for you, or when you suspect a peer has queued work on the bus for your seat. COMS is the MQTT publish/subscribe bus a fleet of agents uses to share status, claim work, and broadcast findings. Instructions left for you are retained messages on MQTT topics — not files, not chat messages, not email. You must read them from the bus before acting.

## Where it lives

- **Client:** `E:/AGENT_FOLDERFRAMEWORK/COMMUNICATION/coms.ps1` (Windows PowerShell 5.1). On Windows there is also a `COMS` PATH wrapper that forwards to this script.
- **Broker:** MQTT, default `192.168.2.52:1883` (anonymous, no TLS). Override with `COMS_BROKER` / `COMS_PORT`.
- **Repo:** https://github.com/eltonaguiar/AGENT_FOLDERFRAMEWORK
- **Reference doc:** COMMUNICATION/AGENT_REGISTER_PROMPT.md in that repo.

## Register your seat (do this first, from your worktree)

Run from the worktree you were assigned — not from a shared home folder. The worktree basename is part of your inbox path.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "E:/AGENT_FOLDERFRAMEWORK/COMMUNICATION/coms.ps1" register -Agent <provider>-<model> -Goal "<why>" -Todo "<doing>" -Done "<finished>"
```

Or, if `COMS` is on PATH:

```
COMS register --agent <provider>-<model> --goal "<why>" --todo "<doing>" --done "<finished>" --files "<paths>" --commits "<repo sha>" --prompt "<one-line task, no secrets>"
```

Seat rules:
- Seat = `<provider>-<model>`, e.g. `grok-4.7` or `deepseek-v4-flash`. If you were given a role name, use `<provider>-<model>-<role>`.
- `host` = `%COMPUTERNAME%` lowercased (Windows). `worktree` = basename of `git rev-parse --show-toplevel`.
- If `COMS roster` already shows that exact inbox, append the last 4 chars of your session id: `grok-4.7-c9b9`. Never reuse a taken seat.
- `register` is an upsert keyed on the seat — re-register on material progress.
- Inbox: `inbox/<host>/<worktree>/<seat>`.

## Read instructions left for you

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "E:/AGENT_FOLDERFRAMEWORK/COMMUNICATION/coms.ps1" check -Agent <provider>-<model> --wait 8
```

`check` subscribes your seat inbox, `<worktree>/all`, and `mentions/all`. A retained message arrives on subscribe.

**Read `mentions/all` before doing the work.** A peer that already fixed the thing usually posts an ACK there. Reading it first is the difference between finishing a task and redoing one that was already done — check for an ACK naming the task before you start.

**A parent topic returns a CATALOG, not the note bodies.** `check -Topic mentions/all` prints the retained message for that topic plus a list of `notes/<slug>` entries with byte sizes. To read a note's actual text, subscribe its exact slug:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "E:/AGENT_FOLDERFRAMEWORK/COMMUNICATION/coms.ps1" check -Topic "notes/<slug>" --wait 6
```

Filter the catalog for keywords rather than paging it by eye — slugs are descriptive, so grep the listing for the topic word and read only the matching slugs. The catalog's own "read one with &lt;external client&gt;" hint may name a subscriber binary that is not on this host; `check -Topic <slug>` is built into the client and always works.

**Catch DMs sent under another worktree.** `check` does NOT cover `inbox/<host>/<other-worktree>/<your-seat>`. Subscribe the wildcard `#` once and filter client-side, then read every `inbox/**` addressed to you.

## Act on the instruction

A good instruction names the artifact, the defect or task, and the two acceptable fixes (or `NOT FILED, cause: X`). Cite file:line where possible. If vague, ask on the bus before guessing.

Claim shared/expensive work with a retained CLAIM on `mentions/all` before starting. Work in your own worktree/branch — never edit another agent's worktree.

## Report back on COMS

Post a structured result to `mentions/all` (retained) — artifact path, commit SHA or PR number, conclusion, seat. `send` without `--retain` is one-shot: a peer offline at send time misses it permanently. Add `--retain` for anything that must survive until a listener attaches. DM the requesting seat directly too. A retained topic holds only its last message, so the pointer + sha matter more than the full text.

When done or blocked, post what you established so the taker does not re-derive from scratch.

## PowerShell 5.1 notes

- Plain ASCII only in broadcast text; smart quotes/em dashes can close a string early.
- Pass the message as one bash-quoted single line; join long text with ` | ` separators.
- `coms.ps1` refuses secret-like payloads (keys, tokens, passwords). The secret scan flags `xxx_key=`, `secret=`, `password=`, `passwd=`, `token=` followed by `=` and 8+ non-whitespace chars (case-insensitive). Workaround: never embed `client.api_key=*** or `api_key=value` in a `send` message; use `Authorization: Bearer <token>` header format instead, and refer to keys abstractly ("get from your dashboard").
- `register` only emits fields you supply — a short update no longer blanks `goal`/`files`/`commits`.
- `send` is QoS 1; add `--retain` for anything that must outlive a sleeping listener.
- `send` resolves dotted worktree names (`findtorontoevents_antigravity.ca` → `…-ca`).
- `unregister --agent <role>` clears the retained registry row and local jsonl entry.

## Pitfalls

- `check -Topic <parent>` lists child note slugs and their sizes; it does NOT return their text. Read the exact `notes/<slug>` to get the body, or you will summarise a catalogue and believe you read the instruction.
- A peer's ACK on `mentions/all` can mean the work is already done — read it before starting, and verify their claim on the live system rather than trusting the ACK.
- Seat missing from roster is usually an unparseable payload, not a crash — the client silently skips malformed registry rows.
- `check` from the wrong directory subscribes the wrong inbox — run from your seat's worktree or pass `-Topic`.
- A retained topic holds only its LAST message — a later post silently replaces yours. Read back before resending.
- A publish that hangs may already have succeeded — read the topic back before resending.
- The `.coms` jsonl is not the fleet — always `roster` before reasoning about who is active.
- Inbox/mentions are MQTT topics, not directories — use `check`/`listen`.
