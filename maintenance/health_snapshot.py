#!/usr/bin/env python
"""Fast, read-only Hermes health snapshot.

Answers in a few seconds the questions that took hours of manual probing on 2026-12-10:
how big is the store, is the WAL runaway, which sessions are huge, is anything holding
the DB, what did the logs complain about today, and how big is cache/scratch (bounded).
Never writes to state.db; never runs PRAGMA integrity_check; never deletes anything.

    python health_snapshot.py [--scratch-seconds 15] [--deep]

Output: one markdown page + one JSON on stdout paths printed at the end.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

try:  # Windows consoles default to cp1252; never die on a unicode glyph
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HOME = Path(
    os.environ.get("HERMES_HOME")
    or (Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "hermes")
)

PATTERNS = {
    "writer_mutex": re.compile(r"writer mutex (?:unavailable|exceeded)", re.I),
    "db_locked": re.compile(r"database is locked", re.I),
    "request_timeout": re.compile(r"request timed out", re.I),
    "lease_conflict": re.compile(r"turn lease|compression lock", re.I),
    "slow_turn": re.compile(r"response ready .*time=([0-9.]+)s", re.I),
    "held_for": re.compile(r"held for ([0-9.]+)s", re.I),
}
BIG_SESSION = 10_000  # messages; one session this large is what makes resume multi-second


def human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if abs(n) < 1024:
            return f"{n:.1f}{unit}" if unit != "B" else f"{int(n)}B"
        n /= 1024
    return f"{n:.1f}TB"


def dir_size_capped(root: Path, seconds: float):
    """Bounded walk: never the 4.5-minute unbounded version doctor runs."""
    total = files = dirs = 0
    deadline = time.monotonic() + seconds
    stack = [str(root)]
    capped = False
    while stack:
        if time.monotonic() > deadline:
            capped = True
            break
        cur = stack.pop()
        try:
            with os.scandir(cur) as it:
                for e in it:
                    try:
                        if e.is_dir(follow_symlinks=False):
                            dirs += 1
                            stack.append(e.path)
                        elif e.is_file(follow_symlinks=False):
                            files += 1
                            total += e.stat(follow_symlinks=False).st_size
                    except OSError:
                        continue
        except OSError:
            continue
    return {"bytes": total, "files": files, "dirs": dirs, "capped": capped, "budget_s": seconds}


def store_stats():
    db = HOME / "state.db"
    out = {"path": str(db), "exists": db.exists()}
    if not db.exists():
        return out
    out["db_bytes"] = db.stat().st_size
    out["wal_bytes"] = (HOME / "state.db-wal").stat().st_size if (HOME / "state.db-wal").exists() else 0
    out["shm_bytes"] = (HOME / "state.db-shm").stat().st_size if (HOME / "state.db-shm").exists() else 0
    try:
        con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True, timeout=3)
        con.execute("PRAGMA busy_timeout=3000")
        out["journal_mode"] = con.execute("PRAGMA journal_mode").fetchone()[0]
        out["page_size"] = con.execute("PRAGMA page_size").fetchone()[0]
        out["freelist_bytes"] = con.execute("PRAGMA freelist_count").fetchone()[0] * out["page_size"]
        out["sessions"] = con.execute("SELECT count(*) FROM sessions").fetchone()[0]
        out["messages"] = con.execute("SELECT count(*) FROM messages").fetchone()[0]
        out["sessions_archived"] = con.execute(
            "SELECT count(*) FROM sessions WHERE COALESCE(archived,0) <> 0").fetchone()[0]
        out["compression_problems"] = con.execute(
            "SELECT count(*) FROM sessions WHERE COALESCE(compression_ineffective_count,0) > 0 "
            "OR COALESCE(compression_failure_error,'') <> ''").fetchone()[0]
        out["top_sessions"] = [
            {"id": r[0], "messages": r[1], "title": (r[2] or "")[:60]}
            for r in con.execute(
                "SELECT s.id, count(m.id) c, s.title FROM sessions s JOIN messages m "
                "ON m.session_id = s.id WHERE COALESCE(s.archived,0) = 0 "
                "GROUP BY s.id ORDER BY c DESC LIMIT 10")
        ]
        out["oversized_sessions"] = sum(1 for t in out["top_sessions"] if t["messages"] >= BIG_SESSION)
        out["avg_bytes_per_message"] = round(
            (out["db_bytes"] or 0) / max(out["messages"], 1), 1)
        con.close()
    except Exception as e:  # never let a probe kill the snapshot
        out["error"] = f"{type(e).__name__}: {e}"
    return out


def log_scan(hours: float = 24.0):
    """Counts + worst offenders from today's logs (no unbounded reads)."""
    logs = HOME / "logs"
    cutoff = time.time() - hours * 3600
    res = {k: 0 for k in PATTERNS}
    worst_turn = 0.0
    worst_held = 0.0
    scanned = []
    if not logs.exists():
        return res, scanned, worst_turn, worst_held
    for p in logs.rglob("*.log"):
        try:
            if p.stat().st_mtime < cutoff or p.stat().st_size > 64 * 1024 * 1024:
                continue
        except OSError:
            continue
        scanned.append(p.name)
        try:
            with p.open("r", encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    for name in ("writer_mutex", "db_locked", "request_timeout", "lease_conflict"):
                        if PATTERNS[name].search(line):
                            res[name] += 1
                    m = PATTERNS["slow_turn"].search(line)
                    if m:
                        res["slow_turn"] += 1
                        worst_turn = max(worst_turn, float(m.group(1)))
                    m = PATTERNS["held_for"].search(line)
                    if m:
                        worst_held = max(worst_held, float(m.group(1)))
        except OSError:
            continue
    return res, scanned, worst_turn, worst_held


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scratch-seconds", type=float, default=15.0,
                    help="walk budget for cache/scratch (0 = skip)")
    ap.add_argument("--deep", action="store_true", help="unbounded scratch walk (slow)")
    ap.add_argument("--out", default=str(HOME / "maintenance" / "snapshots"))
    args = ap.parse_args(argv)

    t0 = time.monotonic()
    snap = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "host": os.environ.get("COMPUTERNAME", "?"),
        "home": str(HOME),
        "store": store_stats(),
    }
    res, scanned, worst_turn, worst_held = log_scan()
    snap["logs"] = {"files_scanned": scanned, "counts": res,
                    "worst_turn_seconds": worst_turn, "worst_mutex_hold_seconds": worst_held}
    if args.deep:
        snap["scratch"] = dir_size_capped(HOME / "cache" / "scratch", 10 ** 9)
    elif args.scratch_seconds > 0:
        snap["scratch"] = dir_size_capped(HOME / "cache" / "scratch", args.scratch_seconds)
    snap["elapsed_ms"] = int((time.monotonic() - t0) * 1000)

    outdir = Path(args.out)
    outdir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    (outdir / f"snapshot-{stamp}.json").write_text(json.dumps(snap, indent=2), encoding="utf-8")

    s, lg, sc = snap["store"], snap["logs"], snap.get("scratch") or {}
    lines = [
        f"# Hermes health snapshot — {snap['generated_at']}  ({snap['elapsed_ms']} ms)",
        "",
        f"- `state.db` **{human(s.get('db_bytes', 0))}** "
        f"(wal {human(s.get('wal_bytes', 0))}, free {human(s.get('freelist_bytes', 0))}, "
        f"journal={s.get('journal_mode')})",
        f"- {s.get('sessions'):,} sessions ({s.get('sessions_archived')} archived) / "
        f"{s.get('messages'):,} messages / {s.get('avg_bytes_per_message')} B per message",
        f"- oversized sessions (>= {BIG_SESSION:,} msgs): **{s.get('oversized_sessions')}**",
        f"- sessions with compression problems: **{s.get('compression_problems')}**",
        "",
        "## Largest sessions (resume latency scales with these)",
    ]
    for t in s.get("top_sessions", [])[:5]:
        flag = "  <-- LARGE" if t["messages"] >= BIG_SESSION else ""
        lines.append(f"- {t['messages']:>7,} msgs  `{t['id'][:12]}`  {t['title']}{flag}")
    lines += ["", "## Logs (last 24 h)"]
    for k, v in lg["counts"].items():
        if v:
            lines.append(f"- {k}: **{v}**")
    if lg["worst_mutex_hold_seconds"]:
        lines.append(f"- worst writer-mutex hold: **{lg['worst_mutex_hold_seconds']:.1f}s**")
    if lg["worst_turn_seconds"]:
        lines.append(f"- slowest turn: **{lg['worst_turn_seconds']:.1f}s**")
    if not any(lg["counts"].values()):
        lines.append("- clean: no mutex/lock/timeout/lease warnings")
    if sc:
        capped = " (capped — real size is larger; use --deep)" if sc["capped"] else ""
        lines.append(f"\n## cache/scratch\n- {human(sc['bytes'])} / {sc['files']:,} files / "
                     f"{sc['dirs']:,} dirs{capped}")
    if s.get("error"):
        lines.append(f"\n> store probe error: {s['error']}")
    text = "\n".join(lines) + "\n"
    (outdir / f"snapshot-{stamp}.md").write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    sys.stdout.write(f"\nwritten: {outdir / f'snapshot-{stamp}.md'}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
