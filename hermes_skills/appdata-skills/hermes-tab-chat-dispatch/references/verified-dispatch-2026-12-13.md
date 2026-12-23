# Verified dispatch facts — measured 2026-12-13 (Hermes v1.0.3 stable, Windows desktop)

Every claim below came from a command actually run on DESKTOP-081G9OH, not from documentation.

## The command that works: `hermes chat --resume`

```
hermes chat -q "YOUR MESSAGE" --resume <FULL_SESSION_ID> --oneshot --format text
```

- Measured: exit 0, **12.5 s**, reply printed on stdout, session grew by exactly 2 rows (`user` + `assistant`).
- `--format stream-json` for machine parsing.
- No mouse, keyboard or focused window involved.

## If it hangs, the chat is BUSY — it queues, it does not fail

```
python -c "import sqlite3;c=sqlite3.connect('file:C:/Users/zerou/AppData/Local/hermes/state.db?mode=ro',uri=True);print(c.execute('select conversation_id,holder from session_turn_leases').fetchall())"
```

- Measured: `--resume` into `local-64500b3f...` timed out at **180 s with 0 rows appended**; the lease showed
  `pid=49988 ... platform=kanban` mid-turn in that exact session. Same command against an idle session: 12.5 s, 2 rows.
- The holder string carries `platform=desktop|kanban|cron`, which tells you who is blocking.
- A live turn holds the lease for its whole duration, so `--oneshot` cannot pre-empt it.

## Reading the reply afterwards (read-only, no new turn)

`state.db` table `messages(role, content, timestamp)`. **`timestamp` is epoch seconds (float)** — convert before
printing. Roles include `session_meta`, `user`, `assistant`, `tool`. The reply to an injected prompt is the
`assistant` row immediately above the `user` row.

## Logs

```
C:\Users\zerou\AppData\Local\hermes\state.db            # transcript, ~1 GB
C:\Users\zerou\AppData\Local\hermes\logs\gateway.log       # routing + "Suppressing normal final send" decisions
C:\Users\zerou\AppData\Local\hermes\logs\agent.log         # per-turn activity
C:\Users\zerou\AppData\Local\hermes\logs\errors.log        # exceptions
grep -rl "<SESSION_ID>" C:/Users/zerou/AppData/Local/hermes/logs   # verified to hit all four
```

## Routes that did NOT work (do not re-derive)

- **`scripts/acp_checkin.py --session <id>`** — `session/resume` -> `-32603 not_found` on two real desktop
  sessions; ACP `session/list` returned 1 cwd-scoped session despite the helper's `--cwd C:\Users\zerou`.
- **`POST /api/sessions/{id}/chat`** — 200 with a real reply (`DM_OK`, 4.5 s) but only for **API-created**
  sessions; `GET /api/sessions` listed **0** while a desktop chat held 5,725 rows (separate session store).
- **`POST /v1/chat/completions`** — 200 in 2.5 s but opens a NEW server-side session; carries the full seat
  context (~32k prompt tokens) per call.
- **`hermes peer dm <peer>`** — needs `hermes peer add`; none registered on this box.

## Delivery into a chat with no RPC at all

A cron job whose `deliver` targets the session lands its output as a normal user turn — proven in-conversation by
`sample-picks-tracker` arriving as a chat message. Cheapest auditable handoff; no API key, no port, no input control.

## Security

The API server listens on **`0.0.0.0:8642`**, not loopback. The 21-char `API_SERVER_KEY` in
`%LOCALAPPDATA%\hermes\.env` is then the only barrier between the LAN and a full tool-enabled agent turn. Bind to
127.0.0.1 or firewall to the fleet subnet before advertising the API to peers.
