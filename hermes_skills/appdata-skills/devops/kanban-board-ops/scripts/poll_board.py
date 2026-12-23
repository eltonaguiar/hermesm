#!/usr/bin/env python3
"""One-call kanban board snapshot for loop patrols.

Prints: status tallies, the most recent done cards (age in minutes),
and every running card with its heartbeat age. Exit 0 always.

Use in /loop self-paced wakeups instead of reconstructing the queries:
an output of "running=N" with all heartbeats fresh means the dispatcher
is healthy even when the count columns are frozen across iterations.
Heartbeat threshold: <~1 min = live worker; >5 min = investigate that
one card (not the whole fleet).
"""
import os, sqlite3, time


def db_path():
    p = os.environ.get("HERMES_KANBAN_DB")
    if p:
        return p
    home = os.path.expanduser("~")
    return os.path.join(home, "AppData", "Local", "hermes", "kanban.db")


def main():
    con = sqlite3.connect(db_path())
    con.row_factory = sqlite3.Row
    now = time.time()

    tally = dict(con.execute("SELECT status, COUNT(*) FROM tasks GROUP BY status"))
    print("board:", tally)

    latest = con.execute(
        "SELECT id, title, priority, completed_at FROM tasks "
        "WHERE status='done' AND completed_at IS NOT NULL "
        "ORDER BY completed_at DESC LIMIT 4"
    ).fetchall()
    for r in latest:
        age = (now - float(r["completed_at"])) / 60
        print(f"  done {age:.1f}m ago | {r['title'][:50]}")

    running = con.execute(
        "SELECT id, title, priority, last_heartbeat_at FROM tasks "
        "WHERE status='running'"
    ).fetchall()
    print(f"\nrunning={len(running)}")
    for r in running:
        hb = r["last_heartbeat_at"]
        label = "?"
        stale = ""
        if hb:
            try:
                age_min = (now - float(hb)) / 60
                label = f"{age_min:.1f}m"
                if age_min > 5:
                    stale = "  <-- STALE (>5m)"
            except (TypeError, ValueError):
                pass
        print(f"  P{r['priority']} {r['id']} hb={label}{stale} | {r['title'][:40]}")
    con.close()


if __name__ == "__main__":
    main()
