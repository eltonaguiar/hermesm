#!/usr/bin/env python3
"""Diff a local LLM router's served ids against consumer configs and session pins.

Usage:
  python3 model_drift_audit.py --router http://localhost:4000 \
      --json ~/.vscode-server/data/User/chatLanguageModels.json \
      --json ~/.config/kilo/kilo.jsonc \
      --db ~/.local/share/kilo/kilo.db

Exit 1 when any stale id is found, so it can gate a fix. Stdlib only.
"""
import argparse, json, os, re, sqlite3, sys, urllib.request


def served(base):
    with urllib.request.urlopen(base.rstrip("/") + "/v1/models", timeout=15) as r:
        return sorted(m["id"] for m in json.load(r)["data"])


def load_any(path):
    s = open(os.path.expanduser(path), encoding="utf-8", errors="replace").read()
    s = re.sub(r"/\*.*?\*/", "", s, flags=re.S)
    s = re.sub(r"(^|\s)//[^\n]*", "", s)
    return json.loads(s)


def ids_in(doc):
    out = set()
    for g in (doc if isinstance(doc, list) else [doc]):
        if not isinstance(g, dict):
            continue
        for m in g.get("models") or []:
            if isinstance(m, dict) and m.get("id"):
                out.add(m["id"])
            elif isinstance(m, str):
                out.add(m)
        for prov in (g.get("provider") or {}).values():
            out.update((prov or {}).get("models") or {})
    return out


def pinned(db):
    if not os.path.exists(db):
        return []
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    c.execute("PRAGMA busy_timeout=30000")
    try:
        rows = c.execute("SELECT id, model FROM session").fetchall()
    except sqlite3.Error:
        return []
    finally:
        c.close()
    out = []
    for sid, m in rows:
        try:
            out.append((sid, json.loads(m).get("id")))
        except Exception:
            out.append((sid, m))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--router", default="http://localhost:4000")
    ap.add_argument("--json", action="append", default=[])
    ap.add_argument("--db", action="append", default=[])
    a = ap.parse_args()

    live = served(a.router)
    live_set = set(live)
    print(f"served: {len(live)} ids")
    bad = 0

    for p in a.json:
        p = os.path.expanduser(p)
        if not os.path.exists(p):
            print(f"  missing  {p}")
            continue
        try:
            stale = sorted(ids_in(load_any(p)) - live_set)
        except Exception as e:
            print(f"  unparsed {p}: {type(e).__name__}")
            continue
        bad += len(stale)
        print(f"  {'OK   ' if not stale else 'STALE'} {p}  stale={len(stale)}")
        for s in stale[:12]:
            print(f"        {s}")

    for db in a.db:
        db = os.path.expanduser(db)
        rows = pinned(db)
        stale = [(sid, mid) for sid, mid in rows if mid not in live_set]
        bad += len(stale)
        print(f"  {'OK   ' if not stale else 'STALE'} {db}  sessions={len(rows)} stale={len(stale)}")
        for sid, mid in stale[:12]:
            print(f"        {sid[:22]} -> {mid}")

    print("RESULT:", "clean" if bad == 0 else f"{bad} stale references")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
