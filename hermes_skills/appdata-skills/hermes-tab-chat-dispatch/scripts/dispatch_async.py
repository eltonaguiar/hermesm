#!/usr/bin/env python3
"""Fire-and-forget dispatcher for Hermes desktop tab chats.

Launches acp_checkin.py DETACHED for one or more chats, returns immediately, then reports
acceptance by assistant/tool row delta. Never blocks on a peer's turn.

  python dispatch_async.py --title WHATSAPP --goal "finish the GHA audit, write the json"
  python dispatch_async.py --session local-<64hex> --prompt "..." --verify 30
  python dispatch_async.py --list            # show targetable sessions with real idle age

Why the shape below (each item cost a wasted session):
  * 0x08000000 CREATE_NO_WINDOW - a bare detached Popen pops a blank console on the desktop.
  * python -u / PYTHONUNBUFFERED - redirected stdout is block-buffered, so the log reads empty.
  * idle age from assistant/tool rows only - cron and other seats write role='user' rows,
    so row growth falsely reports 'busy'.
  * full session id - a truncated id does not resolve.
"""
import argparse, json, os, subprocess, sqlite3, sys, time

HOME = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
HERMES = os.path.join(HOME, "hermes")
DB = os.path.join(HERMES, "state.db")
HELPER = os.path.join(HERMES, "scripts", "acp_checkin.py")
LOGDIR = os.path.join(HERMES, "cache", "scratch", "dispatch_async")

TO_SUCCEED = ("START WORKING THIS TURN, no preamble. {goal}\n"
              "First tool call must be the claim/read command for this task, then every step of it. "
              "Write the artifact under docs/ and verify it parses. Reply in at most 3 lines with the "
              "numbers you measured. Do not ask questions, do not end after one sentence. Do NOT push.")


def connect():
    return sqlite3.connect("file:%s?mode=ro" % DB.replace("\\", "/"), uri=True, timeout=25)


def real_idle_min(con, sid):
    row = con.execute("SELECT max(timestamp) FROM messages WHERE session_id=? "
                      "AND role IN ('assistant','tool')", (sid,)).fetchone()
    return (time.time() - row[0]) / 60.0 if row and row[0] else float("inf")


def rows(con, sid):
    return con.execute("SELECT count(*) FROM messages WHERE session_id=?", (sid,)).fetchone()[0]


def find(con, pattern):
    r = con.execute("SELECT id,title FROM sessions WHERE title LIKE ? "
                    "ORDER BY last_activity_at DESC LIMIT 1", (pattern,)).fetchone()
    if not r:
        sys.exit("no session title matches %r" % pattern)
    return r[0], r[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--session")
    ap.add_argument("--title", help="LIKE pattern, e.g. 'WHATSAPP%'")
    ap.add_argument("--goal")
    ap.add_argument("--prompt")
    ap.add_argument("--timeout", default="600")
    ap.add_argument("--verify", type=int, default=20, help="seconds to wait before the delta report")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()

    con = connect()
    if a.list:
        for sid, title in con.execute("SELECT id,title FROM sessions ORDER BY last_activity_at DESC LIMIT 40"):
            print("%7.1fm  %-46s %s" % (real_idle_min(con, sid), sid[:46], (title or "")[:40]))
        return 0

    sid = a.session
    if not sid:
        if not a.title:
            ap.error("need --session or --title")
        sid, title = find(con, a.title if "%" in a.title else a.title + "%")
    if not (a.prompt or a.goal):
        ap.error("need --prompt or --goal")

    text = a.prompt or TO_SUCCEED.format(goal=a.goal)
    base = rows(con, sid)

    os.makedirs(LOGDIR, exist_ok=True)
    log = os.path.join(LOGDIR, "%s_%s.log" % (sid[:20], time.strftime("%H%M%S")))
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")}
    env["PYTHONUNBUFFERED"] = "1"
    flags = (0x08000000 | 0x00000200) if os.name == "nt" else 0
    proc = subprocess.Popen([sys.executable, "-u", HELPER, "--session", sid,
                             "--prompt", text, "--timeout", a.timeout, "--json"],
                            stdout=open(log, "w", encoding="utf-8"), stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL, close_fds=True, env=env, creationflags=flags)
    print("fired pid=%d session=%s idle_before=%.1fm log=%s" % (proc.pid, sid[:26], real_idle_min(con, sid), log))

    time.sleep(a.verify)
    con2 = connect()
    now = rows(con2, sid)
    print("acceptance: rows %d -> %d (%s) after %ds" %
          (base, now, "ACCEPTED" if now > base else "pending/busy", a.verify))
    print("process %s" % ("still running" if proc.poll() is None else "exited rc=%s" % proc.returncode))
    return 0


if __name__ == "__main__":
    sys.exit(main())
