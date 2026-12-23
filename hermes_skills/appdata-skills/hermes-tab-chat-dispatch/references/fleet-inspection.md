# Fleet inspection: who is idle, for how long, doing what

One pass over the open tab strip plus `state.db`. Run this **before** any nudge, and quote it verbatim —
the operator asking "inspect the chats, see when they were last active" wants minutes and current work,
not a state vocabulary.

## 1. The tab strip

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File %LOCALAPPDATA%\hermes\scripts\hermes_tabs.ps1 -Tabs
```

```
OPEN_TABS=6
  Bot Chat                                             
  WHATSAPP                                             Session running
  Re-dispatch failed units annualization test task     Finished — unread
  Hello response                                       Finished — unread
  Create skill for COMS agent instructions             Session running
  Work highest-priority kanban task and update COMS    Session running
```

`Bot Chat` is always blank — a surface, not a session; it still accepts a dispatch. The two
`Finished — unread` rows are the idle set; `Session running` means a turn is in flight.

## 2. Title → session, and minutes since the last real turn

Session ids are full (`local-<64 hex>`). Never build a query key from a truncated id — `[:34]` returns
zero rows and `max(timestamp)` comes back `None`.

```python
import sqlite3, os, datetime as dt

con = sqlite3.connect(f"file:{os.path.expanduser('~/AppData/Local/hermes/state.db')}?mode=ro", uri=True)
ids = [r[0] for r in con.execute("SELECT id FROM sessions")]
sid = lambda prefix: [k for k in ids if k.startswith(prefix)][0]   # exactly one match, or KeyError
now = dt.datetime.now(dt.timezone.utc).timestamp()

for title, prefix in tabs:            # tabs = [(tab-strip title, full-id prefix), ...]
    s = sid(prefix)
    last_turn = con.execute(
        "SELECT max(timestamp) FROM messages WHERE session_id=? AND role IN ('assistant','tool')",
        (s,)).fetchone()[0]
    mins = round((now - last_turn) / 60, 1) if last_turn else None
    when = dt.datetime.fromtimestamp(last_turn, dt.timezone.utc).astimezone()
```

`messages.timestamp` and `sessions.last_activity_at` are **epoch floats**; `fromtimestamp` is required.
A `strftime` on the raw value raises.

## 3. "Doing what" — the newest assistant sentence

```sql
SELECT timestamp, content FROM messages
 WHERE session_id=? AND role='assistant' AND content IS NOT NULL AND length(content) > 40
 ORDER BY timestamp DESC LIMIT 1;
```

Collapse whitespace, cut at ~150 chars. That sentence is what makes the report useful — "0.7 min, claiming
t_5f8a6440" tells the operator the fleet is working; "Session running" does not.

## 4. Report shape

One line per tab, minutes first:

```
Re-dispatch   Finished — unread   6.8 min   re-claiming after a daemon took its card
Hello resp.   Finished — unread   6.6 min   (no turn since 00:36)
Bot Chat      blank               2.8 min   iteration #133 on the deploy-gen recorder
```

Then the send: `-Broadcast -Tabs -DryRun` for the split, the real send, and the prompt-row check
(`SELECT count(*) … role='user' AND content LIKE '%START WORKING THIS TURN%' AND timestamp > ?`) per target.

## 5. Judging the result

- `assistant`/`tool` activity within ~1 min of the send on every target = the nudge landed and turns started.
- A target still at its pre-send minutes 60 s later = the prompt row may exist but no turn began; say that
  instead of claiming it is working.
- Row growth alone is not proof: cron deliveries and peer seats write `role='user'` rows into idle sessions.
- The composer-based `UNCERTAIN` verdict is a known false negative; the aggregate `failed=` bucket inherits
  it, so reconcile per target before reporting a failure.
