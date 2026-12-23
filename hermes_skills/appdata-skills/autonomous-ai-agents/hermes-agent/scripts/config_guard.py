#!/usr/bin/env python3
"""Snapshot and safely restore a Hermes config.yaml.

Why: restoring by filename/mtime picks whatever happens to look newest, and backup copies
preserve the source mtime, so a 12 KB config from weeks ago can beat the live 26 KB file.
Size and shape (provider count, delegation-option count) are what tell the two apart.

Commands
  snapshot [--reason TEXT]   append to state/config_snapshots.json + copy under state/config_history/
  verify FILE                print candidate vs newest snapshot; exit 1 with VERDICT: REFUSE when thinner
  restore FILE               refuse on the same rule; always snapshot the current file first

Exit codes: 0 ok, 1 refused, 2 unusable input. Uses $HERMES_HOME when set, else ~/.hermes
(or %LOCALAPPDATA%/hermes on Windows when ~/.hermes does not exist).
"""
import argparse
import hashlib
import json
import os
import shutil
import sys
import time


def hermes_home():
    env = os.environ.get("HERMES_HOME")
    if env:
        return env
    legacy = os.path.expanduser("~/.hermes")
    if os.path.isdir(legacy):
        return legacy
    local = os.environ.get("LOCALAPPDATA")
    if local:
        return os.path.join(local, "hermes")
    return legacy


HOME = hermes_home()
CONFIG = os.path.join(HOME, "config.yaml")
STATE = os.path.join(HOME, "state", "config_snapshots.json")
HISTORY = os.path.join(HOME, "state", "config_history")


def shape(path):
    try:
        raw = open(path, "rb").read()
    except Exception as exc:
        return {"path": path, "error": str(exc)}
    import yaml
    try:
        d = yaml.safe_load(raw.decode("utf-8", "replace")) or {}
    except Exception as exc:
        return {"path": path, "size": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
                "error": "yaml: %s" % exc}
    prov = d.get("providers") or {}
    opts = (((d.get("delegation") or {}).get("backends") or {}).get("model_map") or {}).get("options") or []
    return {"path": path, "size": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
            "mtime_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(os.path.getmtime(path))),
            "providers": len(prov), "options": len(opts), "yaml_ok": True}


def load_state():
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except Exception:
        return {"snapshots": []}


def save_state(st):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    tmp = STATE + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(st, f, indent=1)
    os.replace(tmp, STATE)


def snapshot(reason):
    sh = shape(CONFIG)
    if not sh.get("yaml_ok"):
        print("REFUSING to snapshot an unparsable config: %s" % sh.get("error"))
        return 2
    os.makedirs(HISTORY, exist_ok=True)
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    dest = os.path.join(HISTORY, "config-%s-%s.yaml" % (stamp, (reason or "manual").replace(" ", "-")[:40]))
    shutil.copy2(CONFIG, dest)
    st = load_state()
    sh["reason"] = reason or "manual"
    sh["copy"] = dest
    st.setdefault("snapshots", []).append(sh)
    st["snapshots"] = st["snapshots"][-200:]
    save_state(st)
    print("snapshot: size=%d providers=%d options=%d sha=%s -> %s"
          % (sh["size"], sh["providers"], sh["options"], sh["sha256"][:12], os.path.basename(dest)))
    return 0


def latest_snapshot():
    snaps = [s for s in load_state().get("snapshots", []) if s.get("yaml_ok")]
    return snaps[-1] if snaps else None


def compare(path, quiet=False):
    cand = shape(path)
    ref = latest_snapshot()
    if not quiet:
        print("candidate: size=%s providers=%s options=%s yaml_ok=%s mtime=%s"
              % (cand.get("size"), cand.get("providers"), cand.get("options"), cand.get("yaml_ok"), cand.get("mtime_utc")))
        if ref:
            print("snapshot : size=%s providers=%s options=%s at %s"
                  % (ref.get("size"), ref.get("providers"), ref.get("options"), ref.get("mtime_utc")))
    problems = []
    if not cand.get("yaml_ok"):
        problems.append("candidate does not parse as YAML")
    if ref:
        if (cand.get("providers") or 0) < (ref.get("providers") or 0):
            problems.append("candidate has fewer providers (%s < %s)" % (cand.get("providers"), ref.get("providers")))
        if (cand.get("options") or 0) < (ref.get("options") or 0):
            problems.append("candidate has fewer delegation options (%s < %s)" % (cand.get("options"), ref.get("options")))
        if ref.get("size") and (cand.get("size") or 0) < 0.8 * ref["size"]:
            problems.append("candidate is more than 20% smaller than the snapshot")
    if not quiet:
        print(("VERDICT: REFUSE - " + "; ".join(problems)) if problems else "VERDICT: OK to restore")
    return problems


def restore(path):
    problems = compare(path, quiet=True)
    if problems:
        print("REFUSED: " + "; ".join(problems))
        return 1
    if snapshot("pre-restore") != 0:
        return 1
    shutil.copy2(path, CONFIG)
    os.utime(CONFIG, None)
    after = shape(CONFIG)
    print("restored from %s -> size=%s providers=%s options=%s"
          % (path, after.get("size"), after.get("providers"), after.get("options")))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="snapshot/verify/restore a Hermes config.yaml safely")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("snapshot"); s.add_argument("--reason", default="manual")
    v = sub.add_parser("verify"); v.add_argument("file")
    r = sub.add_parser("restore"); r.add_argument("file")
    a = ap.parse_args(argv)
    if a.cmd == "snapshot":
        return snapshot(a.reason)
    if a.cmd == "verify":
        return 0 if not compare(a.file) else 1
    return restore(a.file)


if __name__ == "__main__":
    sys.exit(main())
