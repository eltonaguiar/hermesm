---
name: sqlite-query
description: Efficient SQLite database introspection and querying for Hermes/session data. Replaces the 89x repeated inline Python queries.
version: 1.0.0
author: Hermes Agent
license: MIT
tags: [sqlite, database, inspection, hermes, session, debugging]
platforms: [windows]
---

# SQLite Query Helper

Efficient SQLite introspection for the Hermes environment. Avoid copying the 89x repeated inline Python query pattern.

## When to Use

- Investigating Hermes session state (`state.db`)
- Querying session tables for debugging
- Need to inspect database structure without writing inline Python each time
- Comparing session models or runtime behavior

## The Hermes State Database

Default location: `C:/Users/zerou/AppData/Local/hermes/state.db`

Key tables:
- `sessions` - session metadata (id, title, source, model, last_activity_at, ended_at)
- `messages` - conversation messages (role, tool_name, content, timestamp)
- `session_admissions` - admission records for resumable sessions
- `session_turn_leases` - turn lease information

## Usage Patterns

### Query Sessions

```bash
sqlite3 "C:/Users/zerou/AppData/Local/hermes/state.db" \
  "SELECT id, title, source, model, last_activity_at FROM sessions WHERE ended_at IS NULL ORDER BY last_activity_at DESC LIMIT 10"
```

### Inspect Table Schema

```bash
sqlite3 "C:/Users/zerou/AppData/Local/hermes/state.db" ".schema sessions"
```

### Recent Messages for a Session

```bash
sqlite3 "C:/Users/zerou/AppData/Local/hermes/state.db" \
  "SELECT role, tool_name, substr(content, 1, 100) FROM messages WHERE session_id = 'SESSION_ID' ORDER BY timestamp DESC LIMIT 3"
```

### Count Active Sessions

```bash
sqlite3 "C:/Users/zerou/AppData/Local/hermes/state.db" \
  "SELECT COUNT(*) FROM sessions WHERE ended_at IS NULL"
```

## Proven Inline Query Template

For quick inline Python (when you need JSON output):

```python
python3 -c "
import sqlite3,json,datetime
con=sqlite3.connect('file:C:/Users/zerou/AppData/Local/hermes/state.db?mode=ro',uri=True)
con.row_factory=sqlite3.Row
def fmt(t): return datetime.datetime.fromtimestamp(t).strftime('%m-%d %H:%M:%S') if t else None
rows=con.execute('SELECT id,source,session_key,title FROM sessions WHERE ended_at IS NULL ORDER BY last_activity_at DESC').fetchall()
print(json.dumps({'sessions': len(rows), 'active': [{'id':s['id'][:8],'title':s['title'],'last':fmt(s['last_activity_at'])} for s in rows[:5]]}))
"
```

## Windows Path Note

Always use Windows-native path `C:/Users/...` for the Python sqlite3 module. Using `/c/Users/...` causes MSYS path mangling issues.