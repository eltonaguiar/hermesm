#!/usr/bin/env python3
"""detect_wedged_sessions.py — find Hermes sessions wedged by a lost (unknown) admission.

A session is WEDGED when state.db:session_admissions holds a row with
status='unknown' for it. The gateway's _claim_next refuses EVERY turn while
any unknown exists (paused: unknown_execution), so new messages queue forever
behind it and the desktop shows only a bare timer. Unlike a `started` row
(actively running turn), `unknown` never clears itself.

This script is READ-ONLY (opens state.db with mode=ro). It never discards,
never writes to the DB. With --json it emits machine-readable output;
with --md <path> it writes a Markdown flag report.

Usage:
  python detect_wedged_sessions.py [--db PATH] [--json] [--md PATH]
Default DB: %LOCALAPPDATA%\\hermes\\state.db

Remediation (do NOT run without owner confirmation):
  hermes sessions discard <session_id> --admission <admission_id> --yes
The lost turn is NOT replayed (by design); queued followers then run in order.

Skill ref: skills/wedged-sessions/SKILL.md  (Hermes issue #166246)
"""

import argparse
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone

TEXT_KEYS = ("text", "content", "message", "prompt")


def extract_texts(obj, out, depth=0):
    if depth > 4:
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, str) and v.strip() and any(s in k.lower() for s in TEXT_KEYS):
                out.append(v.strip())
            extract_texts(v, out, depth + 1)
    elif isinstance(obj, list):
        for v in obj[:5]:
            extract_texts(v, out, depth + 1)


def snippet(payload_json, limit=200):
    try:
        txt = []
        extract_texts(json.loads(payload_json or "{}"), txt)
    except Exception:
        return "<unparsable payload>"
    if not txt:
        return "<no text field>"
    s = txt[0][:limit].replace("\n", " ").replace("\r", " ")
    return s.encode("ascii", "replace").decode("ascii")


def main():
    ap = argparse.ArgumentParser(description="Detect Hermes sessions wedged by unknown admissions.")
    ap.add_argument("--db", default=os.path.expandvars(r"%LOCALAPPDATA%\hermes\state.db"),
                    help="path to Hermes state.db")
    ap.add_argument("--json", action="store_true", help="emit JSON instead of text")
    ap.add_argument("--md", metavar="PATH", help="also write a Markdown flag report to PATH")
    args = ap.parse_args()

    if not os.path.exists(args.db):
        print(f"ERROR: state.db not found at {args.db}", file=sys.stderr)
        return 2

    c = sqlite3.connect("file:" + args.db + "?mode=ro", uri=True)
    try:
        unknown_sessions = [r[0] for r in c.execute(
            "SELECT DISTINCT target_session_id FROM session_admissions "
            "WHERE status='unknown' ORDER BY target_session_id")]
    except sqlite3.Error as e:
        print(f"ERROR: cannot query session_admissions: {e}", file=sys.stderr)
        return 2

    report = {
        "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "db": args.db,
        "wedged_session_count": len(unknown_sessions),
        "total_queued_behind": 0,
        "sessions": [],
    }

    for sid in unknown_sessions:
        title = display = model = last_desc = None
        msgs = None
        try:
            row = c.execute(
                "SELECT display_name, title, message_count, model, last_activity_description "
                "FROM sessions WHERE id=?", (sid,)).fetchone()
            if row:
                display, title, msgs, model, last_desc = row
        except sqlite3.Error:
            pass

        admissions = []
        queued = 0
        for seq, aid, req, prin, intent, status, gen, payload in c.execute(
                "SELECT seq, admission_id, request_id, principal_id, intent, status, generation, payload_json "
                "FROM session_admissions WHERE target_session_id=? AND status!='terminal' ORDER BY seq",
                (sid,)):
            is_user = bool(prin) and str(prin).startswith("sid:")
            if status == "queued":
                queued += 1
            admissions.append({
                "seq": seq,
                "status": status,
                "generation": gen,
                "admission_id": aid,
                "intent": intent,
                "principal_kind": "user" if is_user else ("automation/cron" if prin else "none"),
                "text": snippet(payload),
            })

        report["total_queued_behind"] += queued
        report["sessions"].append({
            "session_id": sid,
            "display_name": display,
            "title": title,
            "message_count": msgs,
            "model": model,
            "last_activity_description": last_desc,
            "queued_behind": queued,
            "admissions": admissions,
        })
    c.close()

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print("=" * 72)
        print("HERMES WEDGED-SESSION DETECTOR  (read-only)")
        print(f"DB: {args.db}")
        print(f"Generated: {report['generated_utc']}")
        print(f"Wedged sessions: {report['wedged_session_count']}   "
              f"queued admissions behind lost turns: {report['total_queued_behind']}")
        print("=" * 72)
        if not report["sessions"]:
            print("\nNo wedged sessions. All sessions can claim turns normally.")
        for s in report["sessions"]:
            print(f"\n### WEDGED: {s['title'] or '(untitled)'}")
            print(f"    session_id : {s['session_id']}")
            print(f"    messages   : {s['message_count']}   model: {s['model']}   "
                  f"last_activity: {s['last_activity_description']}")
            print(f"    queued     : {s['queued_behind']} admission(s) stuck behind the lost turn")
            for a in s["admissions"]:
                mark = " <-- LOST TURN (unknown)" if a["status"] == "unknown" else ""
                print(f"    seq={a['seq']} [{a['status']}] gen={a['generation']} "
                      f"intent={a['intent']} via={a['principal_kind']}{mark}")
                print(f"        admission_id: {a['admission_id']}")
                print(f"        text: {a['text']!r}")
            for a in s["admissions"]:
                if a["status"] == "unknown":
                    print(f"    REMEDY (needs owner OK): hermes sessions discard {s['session_id']} "
                          f"--admission {a['admission_id']} --yes")
        print("\nNote: discarding acknowledges the lost turn (its input is NOT replayed). "
              "Queued followers then run in order. Never discard silently.")

    if args.md:
        lines = [
            "# Hermes wedged sessions — flag report",
            "",
            f"- Generated: {report['generated_utc']}",
            f"- state.db: `{args.db}`",
            f"- Wedged sessions: **{report['wedged_session_count']}**",
            f"- Queued admissions behind lost turns: **{report['total_queued_behind']}**",
            "",
            "> A session is wedged when it has an `unknown` admission (a turn lost in a "
            "gateway restart). The gateway refuses all turns for that session until the "
            "lost turn is discarded. `started` = running normally — not wedged.",
            "",
        ]
        for s in report["sessions"]:
            lines.append(f"## WEDGED: {s['title'] or '(untitled)'}")
            lines.append("")
            lines.append(f"- session_id: `{s['session_id']}`")
            lines.append(f"- messages: {s['message_count']} · model: {s['model']} · "
                         f"last_activity: {s['last_activity_description']}")
            lines.append(f"- queued behind lost turn: **{s['queued_behind']}**")
            lines.append("")
            lines.append("| seq | status | gen | via | text |")
            lines.append("|---|---|---|---|---|")
            for a in s["admissions"]:
                txt = a["text"].replace("|", "\\|")[:160]
                lines.append(f"| {a['seq']} | {a['status']} | {a['generation']} | "
                             f"{a['principal_kind']} | {txt} |")
            lines.append("")
            for a in s["admissions"]:
                if a["status"] == "unknown":
                    lines.append(f"- Remedy (owner confirmation required): "
                                 f"`hermes sessions discard {s['session_id']} --admission {a['admission_id']} --yes`")
            lines.append("")
        with open(args.md, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines))
        print(f"\nMarkdown report written: {args.md}")

    # Exit code: 0 = clean, 1 = wedged sessions found (script-friendly signal)
    return 1 if report["sessions"] else 0


if __name__ == "__main__":
    sys.exit(main())
