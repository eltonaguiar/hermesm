# Dispatch a task to a running OpenMausBot server over HTTP

Use when the MCP link is dead (the desktop app being closed makes the `mcp.mausbot.com/mcp/move/<id>`
tunnel unreachable - it answers "MausBot isn't open on the person's computer") or when the server runs on
another host and you want to submit work from a shell. A running server has its own REST API; the MCP
tunnel is not required.

## Shape of the API

Read `origin` from `%APPDATA%/openmausbot/environments.json` (`activeId` → that env's `origin`, typically `http://127.0.0.1:<localPort>`). That port is the SSH tunnel, not the remote listen port. Substitute it for the examples below.

```bash
curl -s http://127.0.0.1:<origin-port>/api/health      # app, version, pid, doctor{}
curl -s http://127.0.0.1:<origin-port>/api/bots        # list: id, name, activity, busy, modelSelection.model
curl -s http://127.0.0.1:<origin-port>/api/bots/<id>   # one bot + tasks[]; activity/busy may be missing here — use the list for idle/working
```

## Submit: two calls, not one

`POST /api/bots/<id>/messages` with only `{"text": "..."}` also queues **and wakes** the bot — it answers
202 with a `threadId` you can read back. The task-creation call is what gives the thread a title and a
workspace, not what triggers the turn. Post to `/messages` alone when you just need the bot to start; use
the pair below when you want a titled thread you can find again.

Creating a task alone leaves an empty thread the bot never answers. Create the task, take `threadId` from the **201** body's `bot.tasks[0]` (newest first on this server — do not hunt by title in a 100-row list), then post the instruction:

```bash
TID=$(curl -s -X POST "http://127.0.0.1:8801/api/bots/$BID/tasks" \
  -H 'Content-Type: application/json' -d '{"title":"Short task title"}' \
  | python3 -c "import sys,json;print(json.load(sys.stdin)['bot']['tasks'][0]['threadId'])")

curl -s -X POST "http://127.0.0.1:8801/api/bots/$BID/messages" \
  -H 'Content-Type: application/json' \
  --data-binary @payload.json      # {"threadId":"$TID","text":"...the whole brief..."}
```

Write the body to a file and pass `--data-binary @file` rather than fighting shell quoting; task briefs
contain backticks, braces and quotes.

## Read the result back

```bash
curl -s "http://127.0.0.1:8801/api/threads/$TID/messages"
```

Bot messages are mixed kinds, so "the last message" is usually empty and looks like a failure:

- `kind: "text"` carries `role`, `text`, `turnId`, `turnSucceeded`;
- `kind: "activity"` carries a `tool` object (`name`, `spoken`, `step`, optional `ok`) and **no `text`**;
- approve/deny rows appear as `approved shell (full access): <command>` with `ok: true`.

Filter before concluding anything:

```python
bot_text = [m for m in msgs if m.get("role") == "bot" and m.get("kind") == "text" and m.get("text")]
```

Live `activity` rows naming `github-mcp-server-*`, a shell command, or a COMS publish are the proof a turn
is running. An idle bot with zero messages means the `/messages` call never landed.

## Notes

- **A 200 from a guessed route does not mean the route exists.** Unknown `/api/*` paths — including
  `/api`, `/api/openapi.json`, `/api/tasks`, `/api/queue`, `/api/teams` — return the single-page-app
  HTML with status **200**, not 404. A probe that only checks `status == 200` "confirms" every guess.
  Require a JSON body (`content-type` contains `json`, or the text starts with `{`/`[`) before treating a
  route as real. There is also no wake/run endpoint at all: `/api/bots/<id>/wake`, `/run`, `/start` and
  `/api/threads/<id>/run` are 404, because `/messages` is what wakes the bot.
- **A `202` that leaves the bot `idle` is a model failure, not a lost message.** Check the thread for a
  `bot` row `kind: digest` whose text reads "finished without replying" / "no tool activity observed in
  this turn" — and note it can carry `turnSucceeded: true` while the text holds
  `Error: You have exceeded your monthly quota`, so read the text before the flag. Re-posting the same
  brief just burns another turn; walk the `fallback[]` chain with a `Reply with exactly: OK` probe instead
  (see the rebind walk in SKILL.md §3). Report which binding actually answered so the next operator does
  not re-walk it.
- **Parse the whole body; slice only for display.** Trimming a response to N bytes and then `json.loads`
  raises `Unterminated string starting at …` and reads like a broken endpoint. `/api/bots` is large — read
  it fully, then format what you print.
- Routes are built dynamically; `/api/openapi.json` 404s and the minified bundle only holds template
  strings such as `` `/api/bots/${id}/messages` ``. After an upgrade, rediscover with
  `grep -rhoE '`/api/[^`]{0,60}`' dist-server/ | sort -u`.
- `POST /api/threads/<id>/messages` 404s; messages go to `/api/bots/<id>/messages` with `threadId` in the body.
- The task body must be self-contained (repo, exact questions, deliverable, and the prohibitions - no
  signup, no API keys, no pushes, no config edits); the bot cannot ask follow-ups mid-turn.
- Never paste credentials into a task body. Threads and task workspaces persist under the data dir; point at a
  path or a secret name instead.
- `modelSelection.instanceId: githubCopilot / auto` is what a fresh task inherits; check `GET /api/bots` for the
  model a bot is really on before blaming the task for a weak answer.
- Threads are also where a bot publishes its own COMS note - if it claims "published", verify the retained
  topic on the broker rather than trusting the chat text.
