---
name: prompt-existing-chats
description: "Use when a process must prompt an existing chat."
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [orchestration, sessions, acp, resume, multi-agent]
    category: autonomous-ai-agents
---

# Prompt an existing Hermes chat from another process

## When to Use

Use when an orchestrator (or a cron job, or a script) must put a prompt into an existing chat
and get the answer back, instead of spawning a fresh subagent that knows nothing.

All numbers below were measured on this host, 2026-12-07, Hermes 0.23.5, native Windows 11
(Store build). Do not trust blog posts on this topic; two of them were wrong about this build.

## Answer first — the latency contract

The operator judges this work by the reply, not by the tool chain. Three rules, non-negotiable:

1. **Write the answer in the same turn as the work.** A chain of tool calls that ends without a sentence is
   read as a hang, even when every call succeeded.
2. **Never run a blocking dispatch before replying.** A `session/prompt` into a busy chat waits out the whole
   timeout; two 600 s attempts cost the operator ~20 minutes of silence and the turn was killed with
   `orphan recovery — effect UNKNOWN` before any text existed. Cap every cross-session dispatch at
   240 s, and if the answer does not come back in time, report "target busy" and move on.
3. **One tool call per reply when the chain is long.** A single hung call takes the whole turn down with it,
   including the text you had already prepared.

Do the work in a detached script or cron and report from its log next turn, instead of holding the
conversation open on it.

## Which channel actually works

| channel | status | notes |
|---|---|---|
| `hermes acp` + `session/resume` + `session/prompt` | **WORKS** | appends to the real chat, streams events, returns usage |
| `hermes chat --resume <id\|name> -q "..."` | **WORKS** | simplest; prints one answer, no events |
| `POST :8642/v1/chat/completions` + `X-Hermes-Session-Id` | **DENIED (409)** | auth is fine (`/v1/models` 200) but session targeting is refused |
| `hermes mcp-serve` → `messages_read` / `conversations_list` | **READS everything** | returns every session with `session_id`, `platform`, `updated_at` — the cheapest census of what exists |
| `hermes mcp-serve` → `messages_send` | **CANNOT target a local chat** | `target="local:<full-session-id>"` returns `Could not resolve '<id>' on local. Run `hermes send --list``. Only platform channels are sendable (`whatsapp:<jid>`, `a2a:<ctx-id>`) |
| inbound A2A (`platforms.a2a`) | **works, but a separate chat** | 200 + `TASK_STATE_COMPLETED` in ~3.6 s; creates its OWN session (`source=a2a`), it does not append to the tab you named |
| `hermes peer dm <peer>[/<agent>]` | cross-machine only | needs the peer's `api_server` + its key registered locally |
| screen / GUI automation of chat windows | last resort | ACP/CLI already carry full context; drive the GUI only when the operator explicitly wants to watch the turn land |

## ACP recipe (preferred for orchestration)

Spawn `hermes acp` and speak newline-delimited JSON-RPC on stdin/stdout. Logs go to stderr;
read that separately or discard it.

```python
import json, subprocess
p = subprocess.Popen(["hermes", "acp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                     stderr=subprocess.DEVNULL, text=True, bufsize=1)
def call(obj, stop_id, wait=90):
    p.stdin.write(json.dumps(obj) + "\n"); p.stdin.flush()
    events = []
    while True:
        line = p.stdout.readline()
        if not line: break
        events.append(line)
        if '"id":%d' % stop_id in line: break
    return events

call({"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":1}}, 1)
call({"jsonrpc":"2.0","id":2,"method":"session/resume",
      "params":{"sessionId": SID, "cwd": r"C:\\Users\\zerou", "mcpServers": []}}, 2)
call({"jsonrpc":"2.0","id":3,"method":"session/prompt",
      "params":{"sessionId": SID, "prompt":[{"type":"text","text":"..."}]}}, 3)
```

Return shape: a stream of `session/update` notifications (text deltas with a `messageId`, then
`usage_update`), and finally `result.stopReason: "end_turn"` with token counts. Verified the
target session's message rows grew (6 → 8): it writes into the real chat, not a copy.

`initialize` advertises `loadSession: true` and `sessionCapabilities: {fork, list, resume}`.
**`session/list` returns an empty array** — not wired to the session store — so get the id from
`hermes sessions list` or a state.db query.

## CLI fallback (one-shot, no JSON-RPC)

```
hermes sessions rename <session_id> <name>       # do this once per worker
hermes chat -c <name> -q "<prompt>"              # resume by name
hermes chat --resume <session_id> -q "<prompt>"  # resume by id
```

Those two lines (`Resumed session …`, `Model restored from session: …`) prove **history loaded**, not that the
prompt was accepted. One detached `--oneshot` dispatch printed both and then sat at ~4 MB RSS for minutes
without ever writing a user row. The delivery proof is a row in state.db:

```sql
SELECT role, timestamp FROM messages WHERE session_id=? AND content LIKE '%<distinctive phrase>%'
```

Search for a distinctive phrase, **not the whole prompt** — normalised whitespace and quotes make a
full-text match return nothing, which reads as a failed dispatch when the prompt landed fine. If no row
ever appears while the process is still alive, kill the PID and retry with a shorter prompt; that is what
unblocked it (the long prompt never committed, the tighter one did within seconds).

## Return shape that will crash a naive parser

`session/update` carries `params.update.content`, which is **sometimes a dict and sometimes a LIST of parts**.
A parser written as `content.get("type")` raises `AttributeError: 'list' object has no attribute 'get'` on the
first multi-block reply - after the turn already succeeded, so it looks like a transport bug when it is your own
code. Normalise first:

```python
parts = content if isinstance(content, list) else ([content] if isinstance(content, dict) else [])
text = "".join(p["text"] for p in parts if isinstance(p, dict) and p.get("type") == "text")
```

The successful call returns `result.stopReason == "end_turn"` with a `usage` block (input/output/cached/thought
tokens). A real check-in on an idle worker returned 923,810 total tokens against 613,707 cached - cache-read is
most of the cost, so a short prompt into a long session is cheap.

## Rules that prevent damage

1. **A busy session will not accept a prompt.** Sending `session/prompt` to a session that is mid-turn blocks
   past the deadline and nothing is persisted (the SQLite write-lock is held by the in-flight turn). Gate on
   idleness before you inject; a timeout is the expected answer to interrupting a worker, not a failure to retry.
2. **Never truncate a session id.** `local-<64 hex>` looks like `local-<46 hex>` in a terminal dump; a truncated
   id resumes with `error -32603 Internal error / details: not_found`, which reads exactly like a missing
   session. Store the full string from `SELECT id ...` and pass it verbatim.
3. **Rename before targeting.** Bare `local-<hash>` ids are unguessable and un-auditable.
4. **Log which session id answered**, or the result is unattributable.
5. **Resume runs the full agent loop in THAT session** — it inherits the target's tools, memory, model and
   standing instructions. Read them before pointing it at someone else's worker.
6. **Launch background dispatchers hidden and unbuffered.** On Windows a detached `subprocess.Popen` without
   `creationflags=CREATE_NO_WINDOW` pops a blank console window on the operator's desktop, which reads as a
   stuck program; and a redirected child's stdout is block-buffered, so the log stays empty while the child
   works. Use `creationflags=0x08000000 | 0x00000200` and run the script with `-u` (or `PYTHONUNBUFFERED=1`).
7. **Match the idle threshold to the UI, not to your comfort.** An operator looking at a chat list calls a chat
   idle when it is not generating — roughly 2 minutes — not the 10-12 minutes a cautious gate picks. A gate that
   is stricter than the operator's eyes produces "nothing to do" while four chats sit waiting.
8. **Sort candidates longest-idle first.** Otherwise the same chat is picked on consecutive runs and the others
   starve; the operator sees one chat working and three idle.
9. Prefer `delegate_task` or kanban when the work does not need the target's history; resume is for when context
   is the point.

## Scheduled check-ins (find idle workers and hand them work)

When the ask is "check in on these chats every N minutes and give idle ones something to do", build it
as a deterministic script, not an agent turn — the policy is arithmetic and must not drift.

Policy that works:

- **Allowlist by title**, and **exclude the orchestrator's own session id** — injecting into yourself
  is a loop.
- **Idle = last activity older than the threshold AND no growth in the turn counter since the previous
  run.** Activity alone is not enough: a session can be 0.6 minutes "idle" and still be mid-turn. Take
  both readings from `sessions(id, title, message_count, last_activity_at)` read-only.
- **One session per run.** A check-in turn into a 21k-row session cost ~924k tokens (614k of them
  cache-read); fanning that out to five workers every half hour is how a budget disappears.
- **Bound the answer to three lines** — what you are doing or `idle`, are you blocked, and (if idle)
  claim ONE matching ready kanban task and name it. Add a fourth line only if you want it to check a
  message bus and reply once.
- **Log every attempt** with the session id, return code and first reply line, and keep a small state
  file of `{session_id: {rows, last_prompt_at}}` so the growth check has a previous reading.
- **A timeout is a healthy outcome** — the worker was busy; do not retry it this run, and let the next
  tick pick a different candidate.
- Register it as a script-only cron (`no_agent: true`, script under the hermes `scripts/` dir,
  `deliver: local`) so no LLM is spent deciding whether to spend an LLM.

For the full driver loop — atomic task claim, per-chat standing goals, work-order template, hard limits and
how to keep the board fed — see `references/fleet-driver-loop.md`.

## Why the desktop tab still looks empty after a successful dispatch

ACP writes straight into `state.db`. The Desktop tab renders from the **gateway's live event stream**, so an
external write does not repaint it — the chat sits showing "idle" while its rows grow. Before concluding a
dispatch failed, read the session:

```sql
SELECT role, substr(content,1,90), timestamp FROM messages WHERE session_id=? ORDER BY id DESC LIMIT 3
```

If the prompt and the worker's output are there, delivery succeeded and the window simply has not re-read the
session (a tab switch pulls it in). Say that plainly instead of re-dispatching.

For messages that appear **without** a tab switch, the only supported path is the inbound A2A platform
adapter — but it does not inject into the tab you name. Measured: a `message/send` returned
`TASK_STATE_COMPLETED` in 3.6 s and the reply appeared as a **new session** titled
`[A2A inbound — message from …]` with `source=a2a`, not as a turn in the WhatsApp/worker tab. Budget for that:
genuinely live and gateway-rendered, but a parallel conversation.

It needs a platform block, not just the enabled toolset:

```yaml
platforms:
  a2a:
    enabled: true
    extra: {port: 8770, agent_name: hermes-desktop}
```

and a gateway reload to start the listener (a `/.well-known/agent-card.json` 404 on the api_server port means it
is not listening yet). The `a2a-platform` plugin's toolset being "enabled" in `hermes tools list` is NOT the same
thing, and `hermes doctor` reports it as `(system dependency not met)` when the tools are absent from a session
that started before the enable.

A2A evidence lives outside state.db, which is where to look when the operator asks "where is that context
session?":

```
%LOCALAPPDATA%\hermes\a2a_audit.jsonl                          one inbound/outbound line per task, with task_id
%LOCALAPPDATA%\hermes\a2a_conversations\ctx-<id>.jsonl          the context transcript
state.db → sessions WHERE source='a2a'                          the Hermes session it created
```

## Vendor instructions that waste a session

Blog and vendor write-ups describe `hermes mcp-serve` as "post a message to any chat". It posts to
**platform channels**, not to local sessions, and the pre-plugin form `hermes mcp serve` no longer exists
(`hermes mcp: 'serve' is not a hermes mcp command`). Verify a claimed channel against `hermes send --list`
before building anything on it: if the target chat is not in that list (local tab chats never are), the
channel cannot reach it and ACP is the answer.

## Getting a session id without guessing

```python
import sqlite3
con = sqlite3.connect("file:C:/Users/zerou/AppData/Local/hermes/state.db?mode=ro", uri=True, timeout=25)
con.execute("SELECT id, title, message_count, last_activity_at FROM sessions ORDER BY last_activity_at DESC LIMIT 10")
```

Titles are only useful once renamed; otherwise they are agent-generated labels like "Hello response".
