#!/usr/bin/env python3
"""Dispatch pi / mini / WSL a0 as isolated, monitorable, killable background runs.

Every run gets:
  - a unique run id (also embedded in the prompt, so it appears in the
    child's own command line / conversation),
  - a log file and a trajectory/output file under ~/.hermes/dispatch/,
  - a registry entry (<runid>.json) holding the exact PID(s) that belong to it.

Kill is by recorded PID (Windows: taskkill /PID <pid> /T) or by run-id marker
(WSL: pgrep -f <runid>), NEVER by image name - so the user's own pi / mini / a0
instances are never touched.

CLI:
  python agent_dispatch.py start  --kind pi|mini|a0 --prompt "..." [--prompt-file F]
  python agent_dispatch.py status --runid <id> [--tail 30]
  python agent_dispatch.py list
  python agent_dispatch.py kill   --runid <id>
"""
import argparse
import json
import os
import subprocess
import sys
import time
import uuid

FLAGS = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
REG = os.path.expanduser(r"~\.hermes\dispatch")

BIN = {
    "pi": r"C:\Users\zerou\.pi\agent\bin\pi.CMD",
    "mini": r"C:\Users\zerou\AppData\Local\Programs\Python\Python314\Scripts\mini.EXE",
}


def _paths(runid):
    return {
        "log": os.path.join(REG, runid + ".log"),
        "work": os.path.join(REG, runid + ".work"),
        "reg": os.path.join(REG, runid + ".json"),
        "out": os.path.join(REG, runid + ".traj.json"),
        "sh": "/tmp/" + runid + ".sh",
    }


def _new_runid(kind):
    return f"hx-{kind}-{time.strftime('%Y%m%dT%H%M%S')}-{uuid.uuid4().hex[:6]}"


def start(kind, prompt):
    os.makedirs(REG, exist_ok=True)
    runid = _new_runid(kind)
    p = _paths(runid)
    os.makedirs(p["work"], exist_ok=True)
    tagged = f"[{runid}] {prompt}"
    log = open(p["log"], "w", encoding="utf-8", errors="replace")

    if kind == "pi":
        cmd = [BIN["pi"], "-p", tagged]
        proc = subprocess.Popen(cmd, cwd=p["work"], stdout=log, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL,
                                creationflags=FLAGS | subprocess.CREATE_NEW_PROCESS_GROUP)
        pid = proc.pid
    elif kind == "mini":
        cmd = [BIN["mini"], "-y", "--agent-class", "default", "-o", p["out"], "-t", tagged]
        proc = subprocess.Popen(cmd, cwd=p["work"], stdout=log, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL,
                                creationflags=FLAGS | subprocess.CREATE_NEW_PROCESS_GROUP)
        pid = proc.pid
    elif kind == "a0":
        # Unique script file per run: kill matches this path, so only our
        # a0 gets terminated, never one the user is running interactively.
        inner = (
            f"cd /tmp && printf '%s\\n/exit\\n' {_sh_quote(tagged)} | a0"
        )
        with open(p["work"] + "\\a0-run.sh", "w", encoding="utf-8", newline="\n") as f:
            f.write("#!/bin/bash\n" + inner + "\n")
        win_sh = p["work"] + "\\a0-run.sh"
        wsl_path = _to_wsl(win_sh)
        cmd = ["wsl", "bash", "-lc",
               f"cp {_sh_quote(wsl_path)} {p['sh']} && chmod +x {p['sh']} && bash {p['sh']}"]
        proc = subprocess.Popen(cmd, cwd=p["work"], stdout=log, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL,
                                creationflags=FLAGS | subprocess.CREATE_NEW_PROCESS_GROUP)
        pid = proc.pid
    else:
        raise SystemExit(f"unknown kind {kind}")

    json.dump({"runid": runid, "kind": kind, "pid": pid, "started": time.time(),
               "prompt": tagged[:400], "paths": p},
              open(p["reg"], "w"), indent=1)
    print(runid)
    return runid


def _sh_quote(s):
    return "'" + s.replace("'", "'\"'\"'") + "'"


def _to_wsl(win_path):
    d, rest = os.path.splitdrive(win_path)
    return "/mnt/" + d[0].lower() + rest.replace("\\", "/")


def _pid_alive(pid):
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"],
                         capture_output=True, text=True, creationflags=FLAGS).stdout
    return str(pid) in out


def status(runid, tail=30):
    p = _paths(runid)
    meta = json.load(open(p["reg"]))
    alive = _pid_alive(meta["pid"])
    txt = ""
    if os.path.isfile(p["log"]):
        lines = open(p["log"], encoding="utf-8", errors="replace").read().splitlines()
        txt = "\n".join(lines[-tail:])
    print(f"runid={runid} kind={meta['kind']} pid={meta['pid']} "
          f"state={'RUNNING' if alive else 'exited'} log={p['log']}")
    if txt:
        print("--- tail ---")
        print(txt)
    return alive


def kill(runid):
    p = _paths(runid)
    meta = json.load(open(p["reg"]))
    pid = meta["pid"]
    killed = []
    if os.name == "nt":
        if _pid_alive(pid):
            r = subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                               capture_output=True, text=True, creationflags=FLAGS)
            killed.append(f"taskkill pid={pid} rc={r.returncode}")
    else:
        subprocess.run(["kill", "-TERM", str(pid)])
        killed.append(f"kill pid={pid}")
    # WSL: kill only the Linux process whose cmdline carries this run id.
    if meta["kind"] == "a0":
        r = subprocess.run(["wsl", "bash", "-lc",
                            f"pkill -f {_sh_quote(p['sh'])}; pgrep -af {_sh_quote(runid)} | head"],
                           capture_output=True, text=True, timeout=60, creationflags=FLAGS)
        killed.append("wsl pkill script rc=%s remaining=%s" % (r.returncode, r.stdout.strip() or "none"))
    print("; ".join(killed))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("start"); s.add_argument("--kind", required=True, choices=["pi", "mini", "a0"])
    s.add_argument("--prompt", default=""); s.add_argument("--prompt-file")
    st = sub.add_parser("status"); st.add_argument("--runid", required=True); st.add_argument("--tail", type=int, default=30)
    ap.add_argument("--x")  # placeholder to keep argparse happy
    k = sub.add_parser("kill"); k.add_argument("--runid", required=True)
    l = sub.add_parser("list")
    a = ap.parse_args()
    if a.cmd == "start":
        prompt = a.prompt or open(a.prompt_file, encoding="utf-8").read()
        start(a.kind, prompt)
    elif a.cmd == "status":
        sys.exit(0 if status(a.runid, a.tail) else 1)
    elif a.cmd == "kill":
        kill(a.runid)
    elif a.cmd == "list":
        for f in sorted(os.listdir(REG)):
            if f.endswith(".json") and not f.endswith(".traj.json"):
                m = json.load(open(os.path.join(REG, f)))
                print(m["runid"], m["kind"], "pid", m["pid"],
                      "RUNNING" if _pid_alive(m["pid"]) else "exited")


if __name__ == "__main__":
    main()
