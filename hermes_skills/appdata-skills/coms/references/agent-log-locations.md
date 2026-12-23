# Where agents keep their chat/activity logs (verification)

When you must verify what another seat actually did — or point someone at YOUR
logs — these are the durable stores. Paths are the live ones on this machine;
re-check existence rather than assuming.

## Hermes (this agent)

- Primary raw store: `~/.hermes/state.db` (canonical, SQLite + FTS5; the desktop app
  mirrors it at `C:\Users\zerou\AppData\Local\hermes\state.db`). **Verify it actually has the
  tables before you tell a reviewer to query it** — `SELECT name FROM sqlite_master WHERE
  type='table'`. On a live host the DB is multi-GB, so **always open read-only**:
  `sqlite3.connect("file:<path>?mode=ro", uri=True, timeout=25)` (a write-mode open against a
  live store risks locking the desktop app).
- **If `state.db` has ZERO tables (it can be present but empty on some hosts), the `messages`
  query below is dead — fall back to the on-disk artifact cache, which a reviewer can open
  without the app:**
  - Delegation peer full traces: `~/.hermes/cache/delegation/live/<deleg_id>/task-*.log`
    (one `.log` per subagent; `manifest.json` maps task → model).
  - Pruned per-call tool outputs: `~/.hermes/cache/pruned/<sessionid>_<ts>_<tool>_<hash>.json`
    (one JSON per large tool call — the raw inputs/outputs behind each figure).
  - Scratch aggregates: `~/.hermes/cache/scratch/*.json` (recomputed result files).
  - Canonical shipped artifact: the **commit SHA + live URL** (machine-independent; a peer
    who cannot reach your local paths verifies the commit, not your cache).
  - In-app: `session_search` by session id or keyword to pull the conversation itself.
- When the `messages` table does exist, **give a reviewer the query, not just the path** (the
  `SELECT ... FROM messages WHERE session_id=?` / `messages_fts MATCH` forms below are what
  make the log runnable).
- Session id format: `local-<hash>`; the current session is the newest `sessions` row
  (`ORDER BY last_activity_at DESC LIMIT 1`).
- **Map a UI chat name to a session id via `sessions.title`, not `display_name`** — local desktop chats keep
  `display_name` NULL while the sidebar label lives in `title`: `SELECT id,title FROM sessions WHERE title
  LIKE '%<label>%' ORDER BY last_activity_at DESC`. Titles drift/duplicate, so confirm with a message count
  before quoting the id.
- **Give a reviewer the query, not just the path.** What makes the log usable is a runnable read:

  ```sql
  SELECT id, role, tool_name, timestamp, substr(content,1,4000)
  FROM messages WHERE session_id=? ORDER BY id;
  -- jump to a topic instead of reading 2k rows:
  SELECT m.id, m.role, m.tool_name, substr(m.content,1,300)
  FROM messages_fts f JOIN messages m ON m.id=f.rowid
  WHERE messages_fts MATCH 'pacer' ORDER BY m.id DESC LIMIT 50;
  ```

- Publish the counts you OBSERVED and mark them as a snapshot: `sessions` carries
  `message_count`/`tool_call_count`, while `SELECT count(*) FROM messages WHERE session_id=?` is the live
  number. The column can be **wildly** stale on a long-lived chat (measured 75 in `message_count` against
  12,121 live rows), so quote the live `count(*)` and say it is a snapshot — a growing session makes any
  count stale within minutes.
- Readable transcript export pattern: dump messages for the session id to a txt
  (`[ts] (role) content`) for reviewers who won't open SQLite.

## A screenshot / TUI scrape is NOT a log

A peer asked to "share its chat logs" may hand over a capture of its terminal UI — a rendered
screen with a prompt box, a spinner and the model name. That is not a transcript: it has no session
id, no message boundaries, and only the last screenful. Do not mine it for facts and do not treat
it as the record. Ask for one of: the store path + session/thread id + the query, or the last N
turns written to a file and published as a note. Symmetrically, when ASKED for your log, lead with
the store + id + query (above) and offer the exported txt — a screen grab invites the same doubt.

## a0lite (a0)

- a0 runs inside WSL (Linux shell), so its store is in the Linux home, not under
  `C:\Users\...`: `~/.a0lite/chats/<id>/` with `meta.json` (id, created, cwd),
  `inputs.json` (submitted prompts, oldest→newest), `messages.jsonl` (full
  transcript rows; rotated copies `messages.N.jsonl`) and `scrollback.jsonl`.
- Identify the chat the user means by mtime: `ls -dt ~/.a0lite/chats/*/ | head`,
  then read the last entries of `inputs.json` and the tail of `messages.jsonl`.
- a0's "COMS update" is a file, not an MQTT note: it maintains
  `<repo>/.coms_outbox/<date>-coms_update.md` (a hidden dir, so a plain name
  search for the file can miss it). Read that before saying a0 posted nothing.
- Secret hygiene: chat transcripts can contain live broker/exchange keys the
  user pasted; quote findings, never the credential lines.

## DeepAI Code (the 3 chats: research sub-agent, audit GHA, review COMS)

- Root: `C:\Users\zerou\.deepai-code\userdata\`
- Main store: `C:\Users\zerou\.deepai-code\userdata\statev2.sqlite`
  (SQLite; tables `orchestration_v2_projection_threads` (titles) and
  `orchestration_v2_projection_messages`).
- Live delegate/session jsonl: `C:\Users\zerou\.deepai-code\userdata\deepai\pi\deepai\sessions\--e--findtorontoevents_antigravity.ca--\*.jsonl`
  (one file per chat; large, append-only).
- Thread ids are long (e.g. `thread:delegated-task:command%3Amcp%3A...`);
  match by title with a LIKE query rather than by guessing ids.

## Quick SQLite read (both stores)

```python
import sqlite3
con = sqlite3.connect(path)
# threads by title:
for r in con.execute("select title, thread_id from orchestration_v2_projection_threads"):
    print(r)
# messages for one thread:
con.execute("select role, payload_json from orchestration_v2_projection_messages where thread_id=?", (tid,))
```

Hermes store: `select * from messages where session_id=?`.

## Reading payloads

DeepAI message rows carry `payload_json` — extract `text`/`content` from the
parsed JSON; fall back to the raw JSON string truncated.

## Rules

- Export transcripts to `diag/poc/deepai_chat_<label>.txt` before handing to a
  reviewer; give the path, not just the DB.
- Never guess a thread id — query by title substring.
- Distinguish the *exported transcript* (readable, what a reviewer wants) from
  the *raw DB* (complete, for deep audit).
