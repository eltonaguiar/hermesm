"""Count the state_meta rows that the idle pollers scan for, read-only."""

import sqlite3
import sys
from pathlib import Path

db = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.home() / "AppData/Local/hermes/state.db"
if not db.exists():
    print(f"no db at {db}")
    raise SystemExit(1)

uri = f"file:{db.as_posix()}?mode=ro"
conn = sqlite3.connect(uri, uri=True, timeout=5)
try:
    total = conn.execute("SELECT COUNT(*) FROM state_meta").fetchone()[0]
    rows = conn.execute(
        "SELECT key, length(value) FROM state_meta WHERE key LIKE 'loop:%' OR key LIKE '%heartbeat%' "
        "ORDER BY key LIMIT 20"
    ).fetchall()
    prefixes = conn.execute(
        "SELECT CASE WHEN instr(key, ':') > 0 THEN substr(key, 1, instr(key, ':')) ELSE key END AS p, "
        "COUNT(*) FROM state_meta GROUP BY p ORDER BY COUNT(*) DESC LIMIT 12"
    ).fetchall()
finally:
    conn.close()

print(f"db: {db}  state_meta rows: {total}")
print("loop/heartbeat rows:", len(rows))
for key, size in rows:
    print(f"  {key[:70]}  ({size} bytes)")
print("top key prefixes:")
for prefix, count in prefixes:
    print(f"  {count:6d}  {prefix}")
