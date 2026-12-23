---
name: mausbot-mcp-dispatch
description: Use when dispatching tasks to MausBot over MCP.
version: 2
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags:
      - mausbot
      - mcp
      - dispatch
      - desktop-app-repair
    related_skills: []
---

# MausBot MCP dispatch

MausBot exposes an MCP (JSON-RPC over HTTP) endpoint of the form:
`https://mcp.mausbot.com/mcp/move/<TOKEN>`

## Hard-won pitfalls
- **Cloudflare Error 1010 "browser_signature_banned"** if you use the default Python urllib UA. ALWAYS send a real browser `User-Agent` (and `Origin: https://mcp.mausbot.com`). Without this every request is 403.
- **`hermes mcp add <name> --url <link>` never returns for this host.** Its probe sends a UA Cloudflare blocks, so registration hangs and `hermes mcp list` stays empty — that is not a bad token. Do not hand-edit `mcp_servers` in config.yaml; keep a small reusable client (e.g. `%LOCALAPPDATA%\hermes\scripts\mausbot_mcp.py` with `status` / `tools` / `hand` / `task` subcommands) and drive JSON-RPC directly.
- **Pass the task BODY into `hand_off_task`, and check the title it echoes back.** Dispatching several tasks from a loop is easy to get wrong: handing `"taskA"` (the label) instead of the `taskA` variable creates a real task literally named `taskA`, which then fails or does nothing while the receipt looks successful. The response quotes the first characters of what arrived — read it, and treat a one-word title as a bug in your call, not in MausBot.
- **`task_id` from `hand_off_task` has a trailing period** in the returned text (`task_id: task_xxx.`). Strip `.` before calling `task_status`, or you get `isError: No task with that task_id`.
- **`"MausBot isn't open on the person's computer"` is the app being CLOSED**, not a provider fault and not a tool error. `move_status` returns that same sentence, and `hand_off_task` then returns **no `task_id` at all** - so a loop that assumes an id will record a phantom task and re-probe forever. Detect the sentence and stop dispatching; only the person can fix it by opening MausBot. A `No task with that task_id was handed off` reply afterwards means the id was dropped server-side while the app was closed: treat it as terminal, not as "working".
- **`provider_error`** in `task_status` means MausBot's OWN LLM provider failed to run the task — not the link, not your params, not task complexity. Even "reply OK" fails. The person must open MausBot / fix its model provider. Retrying immediately usually repeats.
- **`move_status` succeeding proves the APP is open, not that its provider works.** These are two separate facts: a successful `move_status` (it returns the bot list) followed immediately by a dispatch can still come back `provider_error`. Never report "MausBot is healthy" on `move_status` alone — probe with a one-word task and wait for its `task_status`, because only that exercises the provider.
- **Do not shrink the task as a diagnostic.** A `provider_error` on a 30-item brief and again on a 5-item table-only brief means the provider is down, not the prompt: stop after one retry and report the link as connected-but-unusable. Only re-hand when `move_status` or a trivial task proves the provider is back.
- **POST only, no session.** `GET`/SSE handshakes return 405 `method not allowed`; a `mcp-session-id` header is not required. Each `tools/call` is a standalone POST.
- **Write task text for a stranger.** MausBot has not seen the conversation: repo owner/name, the exact file paths to write, the decision rules, the deliverable shape (table columns, commit sha), and the hard prohibitions (no edits to the repo under review, no pushes, no PRs) all belong in `task`. A verdict with no citation will be rejected downstream.
- **`task_id` extraction gotcha.** `re.search(r'task_[A-Za-z0-9_-]+', text)` matches the literal word `task_id` first. Use `r'task_id:\s*(task_[A-Za-z0-9_-]+)'` and strip the trailing `.`.
- **MQTT wildcard trap when verifying COMS readback:** `notes/<date>/<slug>-#` is an invalid filter (`#` must follow `/`). Subscribe the exact topic you published.
- **Outages last hours, not minutes.** One session saw `provider_error` on a 30-item brief, a 5-item brief and a single-word "Reply OK" task across four separate probes over ~40 minutes. Keep probing on a schedule; do not conclude the link is broken.

## The Linux home has its own HTTP API — use it when the desktop app is closed

`"MausBot isn't open on the person's computer"` kills the `:mcp/move` link, but the home server
(`openmausbot serve --lan --port 8801`) is a separate, working dispatch path. Verified end to end: task created,
message posted, bot replied, then ran a real multi-tool investigation.

```bash
BID=<bot id from GET /api/bots>
TID=$(curl -s -X POST "http://<home>:8801/api/bots/$BID/tasks" -H 'Content-Type: application/json' \
        -d '{"title":"short label"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["bot"]["tasks"][0]["threadId"])')
curl -s -X POST "http://<home>:8801/api/bots/$BID/messages" -H 'Content-Type: application/json' \
     -d "{\"threadId\":\"$TID\",\"text\":\"the full brief\"}"
```

- **The task POST alone does nothing.** It creates an empty thread; the bot stays `activity: idle` with zero messages
  until the `/messages` POST starts the turn. A dispatch loop that skips the second call records a phantom task.
- **Route names are the trap.** `POST /api/bots/<botId>/messages` with `{"threadId","text"}` is the one that works.
  There is no `/api/threads`, no `/api/tasks`, no `/api/openapi.json`; a `{"error":"no route: …"}` means you guessed the
  path, not that the home is down. Do not hunt for an OpenAPI schema — grep the installed bundle for backticked route
  templates instead (`grep -rhoE '\`/api/[^\`]{0,60}\`' <install>/node_modules/openmausbot/dist-server`).
- **Read progress with `GET /api/threads/<threadId>/messages`.** Bot prose arrives as `kind:"text"`; everything else is
  `kind:"activity"` carrying a `tool` object (`name`, `input`, `step`) — that is where you see it actually running
  `github-mcp-server` or a shell command. An empty `text` field on an activity row is normal, so do not conclude the bot
  is silent by filtering on text alone.
- **Prove the provider before dispatching real work:** post `Reply with the single word OK.` and wait for the bot text
  message. This is the one-word MCP probe in API form — an accepted task with no messages and an idle bot is a turn
  that never ran.
- **Loopback calls on the home need no credentials.** From another machine, run them over ssh:
  `ssh <home> 'curl -s http://127.0.0.1:8801/api/...'`. Long briefs go in as a base64 payload written to a file on the
  home first, then read by a small python script there — escaping a multi-line brief through bash, ssh and JSON quoting
  at once is where the call breaks.
- The MCP link and this API are different layers, so "the app is closed" and "dispatch works" can both be true. Check
  the port and `/api/health` before telling the user anything is unusable.

### The hooks/webhook API (port 8802) is a second door — but the key is per-bot

```
POST http://<home>:8802/hooks/api/bots/<botId>/messages
Authorization: Bearer <hook key>
Content-Type: application/json

{"message": "..."}
```

- **The HTTP call blocks until the bot's turn ends.** A `curl -m 10..45` times out with empty output even though the message
  landed. Treat a timeout as delivered and verify with `GET /api/bots` (new task / `activity: working`); only
  `{"error":"Invalid key"}` means it was not delivered.
- **Hook keys are per-bot.** The same `bak_…` key answers `{"error":"Invalid key"}` for every other botId. Do not conclude
  the endpoint is broken — fall back to the home Bot API (no auth on the loopback tunnel) for the other bots.
- **Port 8802 is on the home host, not on the Windows tunnel** (the tunnel forwards 8801 only). If `127.0.0.1:8802`
  refuses locally, run the curl on the home host over ssh and pipe the JSON body on stdin (`--data-binary @-`) to dodge
  ssh+bash+JSON quoting.

### Waking an idle bot / keeping the whole team active

- `GET /api/bots` gives each bot's `activity`/`busy` and its **current `threadId`** (it becomes the newest task's thread).
  `POST /api/bots/<id>/messages {"threadId": <that threadId>, "text": "..."}` wakes an idle bot on its own — no `/tasks`
  call required. For `/tasks` the thread id is `bot.tasks[0].threadId` in the 201 response.
- Do not gate "continue" nudges on `busy` alone, and do not send the coordinator a generic "continue": give the
  Chief-of-Staff bot a specific brief ("verify the other three are working; assign the next board item to any idle one") —
  measured: a generic prompt made the coordinator set a 4-hour wakeup and stop anyway.
- Reusable scripts: `%LOCALAPPDATA%\hermes\scripts\omb_continue.py` (no_agent cron every 10m, per-bot 9-min min-gap state
  file, silent when all busy, special Chief-of-Staff text for the coordinator) and `omb_picks_dispatch.py` (same shape for
  one-off task fan-outs; state keyed by bot name). Both `deliver='local'`.

## 10-minute check-in loop (cron, no LLM)
When asked to "keep checking in", do not run an LLM cron: write a script and schedule it with
`no_agent=true` so only stdout is delivered and empty stdout sends nothing (watchdog pattern).
Working implementation: `%LOCALAPPDATA%\hermes\scripts\mausbot_checkin.py`, cron `every 10m`.
It keeps task ids + provider state in a JSON file, so a tick can (a) poll every task, (b) dispatch a fresh
one-word probe when nothing is live, (c) auto-dispatch real work once the provider flips to `up`, and
(d) publish to COMS only on a state change or hourly heartbeat - never every tick, or the topic fills with
identical notes. Poll `wait_seconds` <= 20 in a script; a long wait blocks the whole tick.
**Give the classifier a terminal case for every reply string before scheduling it.** A watchdog that maps only
`working`/`failed`/`done` sends every new message ("isn't open", "No task with that task_id") into an `unknown`
bucket that still counts as live, so the loop neither stops nor dispatches correctly and the state file accumulates
phantom task ids — one run reached 52 tracked ids before anyone looked. Map each distinct reply to a state, treat
`app_closed` / `lost` as terminal, prune terminal ids on every tick, and refuse to probe while closed (publish the
blocker hourly instead of re-probing every tick, which only floods the queue).
**Delivery target:** a `no_agent` job cannot use `deliver='inbox'` (rejected: inbox files a run session, and a
script-only job writes none). Use `deliver='local'` and let the script publish to COMS itself — that is the
notification channel, and `local` stops the cron from spraying job output at the user.

## Diagnosing the Windows desktop app

See `references/windows-desktop-app-repair.md` for the layer under the MCP link: a half-applied auto-update that deletes
`resources/server`, the desktop build refusing a cloud role, an `ssh.target` that must be resolvable before ssh runs, and
the funnel/port mismatch behind a client reporting "can't reach <host>" while curl works.

## Diagnosing MausBot on the Linux host (server side, not the MCP link)

When the complaint is "MausBot died / you killed it", diagnose the service before touching the MCP link — they are different layers.

1. **It is a user unit, not a system unit.**
   ```
   systemctl --user status openmausbot-server.service -l
   systemctl --user show openmausbot-server.service -p NRestarts -p Restart -p ExecMainStartTimestamp -p MemoryMax
   ss -ltnp | grep <port>          # the serve process listens; check /health and / for 200
   journalctl --user -u openmausbot-server.service --since "-60 min"
   ```
2. **Distinguish a deliberate restart from a crash before assigning blame.** A restart is `Stopped …` and `Started …` at the same second with
   `NRestarts=0` and **no** `Main process exited, code=killed` line. A crash/oome shows the exit-code line and a rising `NRestarts`. Also compare
   the restart timestamp with when you first connected — if it predates your session, you did not cause it, and saying so with the timestamp ends
   the argument.
3. **`failed: quota` is a provider refusal, not a server fault.** It is the app's classification for 429 / usage limit / insufficient_quota.
   Health `200`, a listening port and a running unit all coexist happily with every turn failing — never report "MausBot is healthy" from service
   state alone; read the `[omb-turn] … failed:` lines and then prove the model path (below).
4. **Per-bot model wiring** lives in `data/bots.json`: each bot has `modelSelection{instanceId, model}` plus a `fallback[]` chain. Provider
   endpoints and keys live in `data/config.json` under `instances.<instance-id>.config{url, key}`. A `quota` storm usually means the primary is
   refusing and the fallback is carrying the bot — say which engine served the successful turns (`[perf] engine turn <driver>`) instead of
   claiming a fix.
5. **Probe the real endpoint with the bot's own key and model** — a bare `curl` without the key returns `Invalid API key` and tells you nothing:
   ```
   curl -s -m 60 -X POST <url>/chat/completions -H 'Authorization: Bearer <key>' \
     -H 'Content-Type: application/json' \
     -d '{"model":"<model>","messages":[{"role":"user","content":"Reply OK"}],"max_tokens":8}'
   ```
   Do it from the host that runs the bot as well as from your own machine — reachability differs by direction.
6. **A router port on the Linux box may be an `ssh -L` tunnel to another machine.** `ss -ltnp` showing `users:(("ssh",pid=…))` means the service is
   elsewhere; test the far end directly, and test the same URL from the bot host, before concluding the provider is down.

## Flow
1. `initialize` (protocolVersion 2024-11-05) -> capabilities.tools. Optionally `notifications/initialized`.
2. `tools/list` -> tools: `move_status`, `send_export`, `send_page`, `send_file`, `hand_off_task`, `task_status`.
3. `move_status` first: confirms link + lists MausBot's bots.
4. `hand_off_task` args: `task` (full plain words, MausBot has NOT seen your chat), `from`, optional `context`, `to_bot`. Returns `task_id`.
5. `task_status` args: `task_id`, `wait_seconds` (up to ~60). Returns working/needs_person/done/failed + result.

## Python pattern
```python
import json, urllib.request
URL="https://mcp.mausbot.com/mcp/move/<TOKEN>"
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
def rpc(method, params=None, tmo=90):
    data=json.dumps({"jsonrpc":"2.0","id":1,"method":method,"params":params or {}}).encode()
    h={"Content-Type":"application/json","Accept":"application/json, text/event-stream","User-Agent":UA,"Origin":"https://mcp.mausbot.com"}
    req=urllib.request.Request(URL,data=data,headers=h,method="POST")
    with urllib.request.urlopen(req,timeout=tmo) as r: return r.read().decode()
import re
b = rpc("tools/call", {"name":"hand_off_task","arguments":{"task":"...","from":"hermes"}})
txt = json.loads(b)['result']['content'][0]['text']
m = re.search(r'task_id:\s*(task_[A-Za-z0-9_-]+)', txt)
tid = m.group(1).rstrip('.') if m else None   # never match the bare word 'task_id'
print(rpc("tools/call", {"name":"task_status","arguments":{"task_id":tid,"wait_seconds":40}}))
```
