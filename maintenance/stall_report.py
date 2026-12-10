#!/usr/bin/env python3
"""Explain a stalled Hermes chat: who held the writer mutex, for how long, and why.

Background (measured 2026-12-10, Hermes v1.0.0 build 2026.9.24):

* ``state.db`` has ONE in-process writer mutex per gateway process. Every write
  path takes it, and every reader that cannot get a read-pool permit also takes
  it (``_read_ctx`` degrades after a short wait -- see
  ``persistence/sqlite/_state/readpool.py``).
* The read pool is ``_READ_POOL_MAX = 8`` connections per database file, and it is
  a hard-coded constant with no environment override.
* ``max_concurrent_sessions`` (config.yaml) is what decides how many readers can
  exist at once. When it is larger than the permit budget, the surplus readers
  queue on the writer mutex instead, so an ordinary read holds the write lock for
  as long as it runs and every writer in the process stalls behind it.

The symptom is a chat that hangs while ``errors.log`` repeats::

    in-process writer mutex unavailable within write patience for ...:todo:get_latest_todo_result
    held by thread 'asyncio_15' in ... (held for 153.0s)

This script reports exactly those numbers plus the config that produced them. It
is READ-ONLY: it never opens state.db for writing and never restarts anything.
"""

import argparse
import json
import os
import re
import sqlite3
import sys
import time

HERMES_HOME = os.environ.get("HERMES_HOME") or os.path.join(
    os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "hermes")
CONFIG = os.path.join(HERMES_HOME, "config.yaml")
STATE_DB = os.path.join(HERMES_HOME, "state.db")
LOG_DIR = os.path.join(HERMES_HOME, "logs")
READPOOL_PY = os.path.join(
    HERMES_HOME, "hermes-agent", "persistence", "sqlite", "_state", "readpool.py")

# Fallbacks if the installed file cannot be read (it is the vendor's to change).
DEFAULT_POOL_MAX = 8
DEFAULT_POOL_WAIT_S = 0.5

LOG_TAIL_BYTES = 4 * 1024 * 1024
LOG_NAMES = ("errors.log", "agent.log", "gateway.log")

STAMP_RE = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})")
HOLD_RE = re.compile(r"held by thread '([^']+)' in (.+?) \(held for ([\d.]+)s\)")
PATH_RE = re.compile(r"mutex unavailable within write patience for (.+?)(?:\s*->|$)")
POOL_RE = re.compile(
    r"read pool stats for .*?: reads=(\d+) peak_in_use=(\d+)/(\d+) waits=(\d+) "
    r"wait_total=([\d.]+)s wait_max=([\d.]+)s")
CONCURRENCY_RE = re.compile(r"^max_concurrent_sessions:\s*(\d+)", re.MULTILINE)


def _tail(path, limit=LOG_TAIL_BYTES):
    """Last *limit* bytes of *path*, or [] when it does not exist."""
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as fh:
            if size > limit:
                fh.seek(size - limit)
                fh.readline()  # drop the partial first line
            data = fh.read()
    except OSError:
        return []
    return data.decode("utf-8", "replace").replace("\r", "").splitlines()


def _parse_ts(line):
    m = STAMP_RE.match(line)
    if not m:
        return None
    try:
        return time.mktime(time.strptime(m.group(1), "%Y-%m-%d %H:%M:%S"))
    except ValueError:
        return None


def read_pool_limits():
    """(max connections per file, degrade wait seconds) from the installed code."""
    pool_max, wait_s = DEFAULT_POOL_MAX, DEFAULT_POOL_WAIT_S
    try:
        with open(READPOOL_PY, "r", encoding="utf-8", errors="replace") as fh:
            text = fh.read(200_000)
    except OSError:
        return pool_max, wait_s, False
    m = re.search(r"^_READ_POOL_MAX\s*=\s*(\d+)", text, re.MULTILINE)
    if m:
        pool_max = int(m.group(1))
    m = re.search(r"^_READ_POOL_WAIT_S\s*=\s*([\d.]+)", text, re.MULTILINE)
    if m:
        wait_s = float(m.group(1))
    return pool_max, wait_s, True


def configured_concurrency():
    try:
        with open(CONFIG, "r", encoding="utf-8", errors="replace") as fh:
            text = fh.read(200_000)
    except OSError:
        return None
    m = CONCURRENCY_RE.search(text)
    return int(m.group(1)) if m else None


def store_sizes():
    def mb(path):
        try:
            return os.path.getsize(path) / 1048576.0
        except OSError:
            return None
    return mb(STATE_DB), mb(STATE_DB + "-wal")


BLOCKED_SQL = (
    "SELECT admission_id, target_session_id, status, outcome, intent "
    "FROM session_admissions "
    "WHERE outcome LIKE '%unknown%' OR status LIKE '%unknown%'")


def blocked_admissions():
    """Turns fenced as 'unknown' — the session cannot run another turn until discarded.

    doctor reports these as "has an input whose outcome was lost (unknown_execution)",
    which reads like a warning but is a hard block: new input on that session just sits
    there, so the chat looks hung. ``hermes sessions discard <id>`` clears it and does
    not replay the lost input.
    """
    try:
        con = sqlite3.connect("file:%s?mode=ro" % STATE_DB.replace("\\", "/"),
                              uri=True, timeout=10)
        try:
            return [dict(zip(("admission_id", "session_id", "status", "outcome", "intent"), row))
                    for row in con.execute(BLOCKED_SQL).fetchall()]
        finally:
            con.close()
    except (sqlite3.Error, OSError):
        return None


def collect(minutes=180):
    """Parse the logs of the last *minutes* and summarise the contention."""
    cutoff = time.time() - minutes * 60
    holds, unavailable, pool = [], [], None
    unparsed = 0
    for name in LOG_NAMES:
        path = os.path.join(LOG_DIR, name)
        for line in _tail(path):
            ts = _parse_ts(line)
            if ts is None:
                continue
            if ts < cutoff:
                unparsed += 1
                continue
            m = HOLD_RE.search(line)
            if m:
                holds.append({
                    "at": time.strftime("%H:%M:%S", time.localtime(ts)),
                    "thread": m.group(1),
                    "path": m.group(2),
                    "seconds": float(m.group(3)),
                    "log": name,
                })
                continue
            if "writer mutex unavailable within write patience" in line:
                pm = PATH_RE.search(line)
                unavailable.append({
                    "at": time.strftime("%H:%M:%S", time.localtime(ts)),
                    "path": pm.group(1) if pm else "?",
                    "log": name,
                })
            pm = POOL_RE.search(line)
            if pm:
                pool = {
                    "reads": int(pm.group(1)),
                    "peak": int(pm.group(2)),
                    "max": int(pm.group(3)),
                    "waits": int(pm.group(4)),
                    "wait_max": float(pm.group(6)),
                }
    return {"holds": holds, "unavailable": unavailable, "pool": pool,
            "window_minutes": minutes}


def _short(path):
    """Last two path components -- enough to name the caller, short enough to read."""
    parts = re.split(r"[\\/]", path)
    return "/".join(parts[-2:]) if len(parts) > 1 else path


def build_report(minutes=180):
    pool_max, wait_s, pool_known = read_pool_limits()
    concurrency = configured_concurrency()
    db_mb, wal_mb = store_sizes()
    data = collect(minutes)
    holds, unavailable, pool = data["holds"], data["unavailable"], data["pool"]
    blocked = blocked_admissions()

    out = []
    out.append("# Hermes stall report -- %s (last %d min)"
               % (time.strftime("%Y-%m-%dT%H:%M:%S%z"), minutes))
    out.append("")

    out.append("## Contention")
    if holds:
        worst = max(holds, key=lambda h: h["seconds"])
        out.append("- mutex hold events: **%d**; longest **%.1fs** at %s by `%s`"
                   % (len(holds), worst["seconds"], worst["at"], _short(worst["path"])))
        by_caller = {}
        for h in holds:
            key = _short(h["path"])
            entry = by_caller.setdefault(key, {"n": 0, "max": 0.0, "last": ""})
            entry["n"] += 1
            entry["max"] = max(entry["max"], h["seconds"])
            entry["last"] = h["at"]
        for key, entry in sorted(by_caller.items(), key=lambda kv: -kv[1]["max"])[:5]:
            out.append("  - `%s` x%d, max %.1fs (last %s)"
                       % (key, entry["n"], entry["max"], entry["last"]))
    else:
        out.append("- mutex hold events: none (a hold longer than the write patience "
                   "is only logged while it blocks another writer)")
    if unavailable:
        out.append("- writes that gave up waiting: **%d**" % len(unavailable))
        per_path = {}
        for u in unavailable:
            per_path[_short(u["path"])] = per_path.get(_short(u["path"]), 0) + 1
        for key, n in sorted(per_path.items(), key=lambda kv: -kv[1])[:5]:
            out.append("  - `%s` x%d" % (key, n))
    else:
        out.append("- writes that gave up waiting: none")

    out.append("")
    out.append("## Blocked turns (a chat that cannot run at all)")
    if blocked is None:
        out.append("- `session_admissions` could not be read; check manually with `hermes doctor`")
    elif blocked:
        out.append("- **%d blocked admission(s)** fenced `unknown`: input on that session is not "
                   "processed, so the chat looks hung rather than slow" % len(blocked))
        seen = set()
        for b in blocked[:6]:
            if b["session_id"] in seen:
                continue
            seen.add(b["session_id"])
            out.append("  - `%s` admission %s (intent=%s)"
                       % (b["session_id"], b["admission_id"], b["intent"]))
            out.append("    clear with: `hermes sessions discard %s --yes`" % b["session_id"])
        out.append("  - the lost input is not replayed by discard; quarantine it first if it matters")
    else:
        out.append("- none: every admission has a known outcome")

    out.append("")
    out.append("## Read pool vs configured concurrency")
    out.append("- pool: **%d** connections per state.db (degrade wait %.1fs)%s"
               % (pool_max, wait_s, "" if pool_known else " [assumed; install not read]"))
    if concurrency is None:
        out.append("- `max_concurrent_sessions`: not found in config.yaml")
    else:
        out.append("- `max_concurrent_sessions`: **%d**" % concurrency)
        headroom = pool_max - concurrency
        if headroom >= 2:
            out.append("  - headroom %d: readers stay on pooled connections" % headroom)
        elif headroom > 0:
            out.append("  - headroom %d: thin -- any extra reader (API poller, cron "
                       "turn, subagent) can degrade to the writer lock" % headroom)
        else:
            out.append("  - **deficit %d: readers past the pool take the writer mutex, so a "
                       "read holds the write lock and every writer stalls**" % -headroom)
    if pool:
        out.append("- observed peak in use: **%d/%d** (waits=%d, max wait %.2fs)"
                   % (pool["peak"], pool["max"], pool["waits"], pool["wait_max"]))
        if pool["peak"] >= pool["max"]:
            out.append("  - peak hit the ceiling: some reads degraded to the writer lock")

    out.append("")
    out.append("## Store")
    if db_mb is not None:
        out.append("- `state.db` **%.1f MB**; WAL **%.1f MB**" % (db_mb, wal_mb or 0.0))
        if (wal_mb or 0) > 50:
            out.append("  - WAL is large: checkpoint it while no turn is running "
                       "(`hermesm maintenance --stop-gateway`)")
    else:
        out.append("- `state.db` not found at %s" % STATE_DB)

    out.append("")
    out.append("## Verdict")
    findings = []
    if blocked:
        findings.append("%d session(s) are blocked on a lost turn outcome -- new input will not "
                        "run there (`hermes sessions discard <id> --yes`)" % len(blocked))
    if concurrency is not None and concurrency >= pool_max:
        findings.append("concurrency (%d) is at or past the %d-connection read pool -- "
                        "lower it to about half the pool" % (concurrency, pool_max))
    if holds and max(h["seconds"] for h in holds) >= 5:
        findings.append("a read held the writer lock for %.0fs (see Contention); that is the "
                        "stall, not a slow model"
                        % max(h["seconds"] for h in holds))
    if unavailable:
        findings.append("%d writes timed out waiting for the mutex -- user-visible as a "
                        "hung chat" % len(unavailable))
    if (wal_mb or 0) > 50:
        findings.append("WAL above 50 MB slows every read and blocks clean checkpoints")
    if not findings:
        findings.append("no contention found in this window")
    for f in findings:
        out.append("- " + f)
    out.append("")
    out.append("Read-only report. Nothing was restarted, written or repaired.")
    return "\n".join(out), {
        "window_minutes": minutes,
        "holds": holds,
        "unavailable": unavailable,
        "pool": pool,
        "pool_max": pool_max,
        "pool_wait_s": wait_s,
        "concurrency": concurrency,
        "blocked_admissions": blocked,
        "db_mb": db_mb,
        "wal_mb": wal_mb,
        "findings": findings,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Explain a stalled Hermes chat (read-only).")
    parser.add_argument("--minutes", type=int, default=180,
                        help="how far back to read the logs (default 180)")
    parser.add_argument("--json", action="store_true",
                        help="emit the structured report instead of text")
    args = parser.parse_args(argv)
    report, data = build_report(max(1, args.minutes))
    print(json.dumps(data, indent=2) if args.json else report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
