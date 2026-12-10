#!/usr/bin/env python
"""Export archived machine sessions to gzipped JSONL before any prune.

Hermes' own `sessions export` refuses sessions over 20,000 messages and does not offer a
flag for archived rows, which is exactly the set a prune deletes. This reads the store
read-only, streams one .jsonl.gz per session, and writes a manifest that proves every row
made it to disk. A non-zero exit means "do not prune".

    python export_archived_sessions.py --days 30
    python export_archived_sessions.py --days 30 --sources cron,subagent --out D:/backups

Verification per session: exported line count must equal the store's message count for
that session, and the gzip file is re-read to confirm it is complete.
"""
from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

HOME = Path(
    os.environ.get("HERMES_HOME")
    or (Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "hermes")
)
DEFAULT_SOURCES = ("cron", "subagent", "kanban")


def _jsonable(value):
    """Fall back for BLOB/other columns so one odd row cannot abort an export."""
    if isinstance(value, (bytes, bytearray, memoryview)):
        return {"__bytes_b64": base64.b64encode(bytes(value)).decode("ascii")}
    return str(value)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=30, help="only sessions older than N days (0 = all)")
    ap.add_argument("--sources", default=",".join(DEFAULT_SOURCES))
    ap.add_argument("--out", default=str(HOME / "maintenance" / "exports"))
    ap.add_argument("--only-archived", action="store_true", default=True)
    ap.add_argument("--include-unarchived", dest="only_archived", action="store_false")
    args = ap.parse_args(argv)

    db = HOME / "state.db"
    if not db.exists():
        print("no state.db at %s" % db)
        return 2
    sources = [s.strip() for s in args.sources.split(",") if s.strip()]
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    outdir = Path(args.out) / stamp
    outdir.mkdir(parents=True, exist_ok=True)

    con = sqlite3.connect("file:%s?mode=ro" % db.as_posix(), uri=True, timeout=10)
    con.row_factory = sqlite3.Row
    where = ["source IN (%s)" % ",".join("?" * len(sources))]
    params: list = list(sources)
    if args.only_archived:
        where.append("COALESCE(archived,0) <> 0")
    if args.days > 0:
        where.append("started_at < strftime('%s','now',?)")
        params.append("-%d day" % args.days)
    rows = con.execute(
        "SELECT id, source, title, message_count FROM sessions WHERE %s ORDER BY started_at"
        % " AND ".join(where), params).fetchall()
    print("exporting %d sessions from %s" % (len(rows), db))

    manifest, failures, total_bytes = [], 0, 0
    for row in rows:
        sid, source = row["id"], row["source"] or "unknown"
        target = outdir / source / (sid + ".jsonl.gz")
        target.parent.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256()
        exported = 0
        cols = [d[1] for d in con.execute("PRAGMA table_info(messages)")]
        with gzip.open(target, "wt", encoding="utf-8") as fh:
            cur = con.execute(
                "SELECT * FROM messages WHERE session_id = ? ORDER BY rowid", (sid,))
            for msg in cur:
                line = json.dumps(dict(zip(cols, tuple(msg))), ensure_ascii=False,
                                  default=_jsonable) + "\n"
                fh.write(line)
                digest.update(line.encode("utf-8"))
                exported += 1
        stored = con.execute(
            "SELECT count(*) FROM messages WHERE session_id = ?", (sid,)).fetchone()[0]
        # re-read to prove the archive is complete (truncated gzip raises here)
        reread = 0
        try:
            with gzip.open(target, "rt", encoding="utf-8") as fh:
                for _ in fh:
                    reread += 1
        except (OSError, EOFError) as exc:
            print("  !! unreadable: %s (%s)" % (sid, exc))
            reread = -1
        size = target.stat().st_size
        total_bytes += size
        ok = exported == stored == reread
        if not ok:
            failures += 1
            print("  !! mismatch %s exported=%d stored=%d reread=%d" % (sid, exported, stored, reread))
        manifest.append({
            "id": sid, "source": source, "title": row["title"], "file": str(target),
            "messages_exported": exported, "messages_stored": stored, "ok": ok,
            "bytes": size, "sha256": digest.hexdigest(),
        })
        if len(manifest) % 500 == 0:
            print("  ... %d sessions, %.1f MB" % (len(manifest), total_bytes / 1048576))

    con.close()
    (outdir / "manifest.json").write_text(json.dumps({
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "hermes_home": str(HOME), "sources": sources, "older_than_days": args.days,
        "sessions": len(manifest), "failures": failures,
        "bytes": total_bytes, "entries": manifest,
    }, indent=2), encoding="utf-8")
    print("exported %d sessions, %.1f MB, failures=%d"
          % (len(manifest), total_bytes / 1048576, failures))
    print("manifest: %s" % (outdir / "manifest.json"))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
