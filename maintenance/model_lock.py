#!/usr/bin/env python3
"""Call a local model on the Linux box (gx10) under its model-lock lease.

WHY THIS EXISTS
  Several agents share gx10's GPU and its endpoints. Without a lease, two callers asking the
  same model queue behind OLLAMA_NUM_PARALLEL and it looks like a hang. This client takes the
  same flock that `~/bin/model-lock` uses, runs the request ON gx10 (so the lock covers the
  whole request, not just the setup), and releases automatically when the process exits.

  Windows side is deliberately conservative: it FAILS FAST by default instead of waiting in
  a queue, because this machine runs a lot of local AI work that must not be stalled behind
  someone else's long generation. Pass --wait N only when you mean to queue.

USAGE
  python maintenance/model_lock.py status
  python maintenance/model_lock.py call arith   "explain what a funding rate is"
  python maintenance/model_lock.py call draft   "2+2" --max-tokens 16
  python maintenance/model_lock.py call qwen3:4b-instruct-2507-q4_K_M "hello"
  python maintenance/model_lock.py run  arith -- nvidia-smi -L        # any command, same lease

MODEL NAMES
  arith   -> gx10:8081  qwen3-4b-instruct-q4km + 2 arithmetic LoRAs (32768 ctx)
  draft   -> gx10:8082  qwen3-4b-q4_k_m + 0.6b speculative draft (4096 ctx)
  <tag>   -> gx10:11434 Ollama, tag used verbatim, e.g. granite4:micro, qwen3-coder:30b-top6

EXIT CODES
  0  success
  75 EX_TEMPFAIL - the model is already held by another writer (nothing was sent)
  2  bad usage / unknown model
  1  the remote call itself failed
"""
import argparse
import base64
import json
import os
import shutil
import subprocess
import sys

REMOTE_HOST = os.environ.get("GX10_HOST", "eaguiar2015@gx10-c9b9.local")
REMOTE_KEY = os.path.expanduser(os.environ.get("GX10_KEY", "~/.ssh/id_ed25519"))
SEAT = os.environ.get("MODEL_LOCK_SEAT", "windows/hermes")

LLAMA = {
    "arith": (8081, "/home/eaguiar2015/build/gguf/qwen3-4b-instruct-q4km.gguf"),
    "draft": (8082, "/home/eaguiar2015/build/gguf/qt/qwen3-4b-q4_k_m.gguf"),
}
OLLAMA_PORT = 11434


def ssh_argv() -> list:
    cmd = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-o", "StrictHostKeyChecking=no"]
    if os.path.exists(REMOTE_KEY):
        cmd += ["-i", REMOTE_KEY]
    return cmd + [REMOTE_HOST]


def run_remote(script: str, timeout: int = 320):
    r = subprocess.run(ssh_argv() + [script], capture_output=True, text=True, timeout=timeout)
    return r.returncode, r.stdout, r.stderr


def resolve(model: str):
    """model alias -> (port, model_id_to_send)"""
    if model in LLAMA:
        return LLAMA[model]
    if ":" in model:
        return OLLAMA_PORT, model
    raise SystemExit("unknown model %r: use arith, draft, or an Ollama tag like granite4:micro" % model)


def cmd_status(_a) -> int:
    rc, out, err = run_remote('~/bin/model-lock status 2>&1 || echo "model-lock not installed"')
    sys.stdout.write(out or err)
    return rc


REFERENCE = {
    "what": ("One lease per local model on gx10, so two agents never queue behind each other on the "
             "same model (Ollama serialises per model and it looks like a hang)."),
    "mechanism": ("flock(2) on <model>.lock, held for the life of the command and released when the "
                  "process exits (even if killed). <model>.holder is a label for humans and is NEVER "
                  "the lock: `status` asks the kernel, so a stale label still reads FREE. "
                  "Never delete lock files by hand; do not invent a second locking scheme."),
    "storage": {
        "host": "gx10 (eaguiar2015@gx10-c9b9.local)",
        "lock_dir": "/tmp/model-locks (override: MODEL_LOCK_DIR)",
        "per_model": "<model>.lock (the flock) + <model>.holder (seat|pid|utc|command)",
        "tool": "~/bin/model-lock",
        "windows": "nothing is stored on Windows; this client leases remotely",
    },
    "linux_commands": [
        "model-lock status",
        "model-lock try  <model> -- <cmd>    # non-blocking, exit 75 if held",
        "model-lock run  <model> [-w N] -- <cmd>",
    ],
    "windows_commands": [
        "python maintenance/model_lock.py status",
        "python maintenance/model_lock.py call <model> \"prompt\" [--max-tokens N] [--wait N]",
        "python maintenance/model_lock.py run  <model> -- <remote command>",
        "python maintenance/model_lock.py reference [--json] [--no-live]",
    ],
    "models": {
        "arith": "127.0.0.1:8081 - qwen3-4b-instruct-q4km + 2 arithmetic LoRAs, 32768 ctx",
        "draft": "127.0.0.1:8082 - qwen3-4b-q4_k_m + 0.6b speculative draft, 4096 ctx only",
        "<ollama tag>": "192.168.2.52:11434 - tag must match exactly (e.g. granite4:micro)",
    },
    "reachability": ("8081/8082 are loopback-only on gx10: tunnel with "
                     "ssh -L 8081:127.0.0.1:8081 eaguiar2015@gx10-c9b9.local before calling from elsewhere"),
    "exit_codes": {"0": "success", "75": "model already held - nothing was sent (retry another model or --wait)",
                   "1": "the remote call itself failed", "2": "bad usage / unknown model"},
    "docs": "docs/local-ai/ in eltonaguiar/hermesm",
    "windows_ollama": {
        "endpoint": "127.0.0.1:11434 (this machine)",
        "lease": "NONE - model-lock only covers gx10. On Windows the signal is /api/ps (loaded models, size_vram, expires_at) plus netstat: which PIDs hold connections to :11434 right now.",
        "rules": [
            "Check `model_lock.py loaded` before pulling a model into memory - do not load a second big model while one is resident (VRAM is the limit).",
            "expires_at is when Ollama unloads it (keep_alive, default 5 min). A model listed there IS warm; an empty list means nothing is resident.",
            "Do NOT run `ollama stop` on a model you did not load: it evicts someone's warm model mid-task.",
            "If a model you need is loaded and in use by another process, wait for expires_at or use a smaller tag - there is no lease to queue on.",
            "OLLAMA_MAX_LOADED_MODELS / OLLAMA_NUM_PARALLEL are server settings: changing them restarts behaviour for everyone, so they are a person decision.",
        ],
    },
    "provenance": {
        "source_copy": "~/wt-vintage-generalise/tools/model_lock.sh (worktree copy; not in the main tree)",
        "tests": "~/wt-vintage-generalise/tests/test_model_lock.py (5 passing on gx10)",
        "write_up": "~/wt-vintage-generalise/updates/2026-12-22-ai-menu-local-bridge-and-sharing.md",
        "deployed_from": "eltonaguiar/AI_MENU commit 8b9e90c -> ~/bin/model-lock",
        "note": "source copy vs deployed differs only in the tool-name comments (verified 2026-12-27)",
    },
    "bypass_risks": [
        "The lease is cooperative: the LAN bridge :8000 -> :8081 does not check it, and neither does",
        "a caller pointed straight at :11434. Skipping model-lock 'because it works anyway' is the bypass.",
        "Older, narrower guards still exist: swarm_runs/.model_grill.lock (tools/model_grill_sequential.py,",
        "one model at a time, ollama stop, hard timeouts) and keep_alive=0 sequential loading in",
        "tools/local_model_fanout.py / tools/local_swarm_review.py. The job-level convention is",
        "flock -n /tmp/<resource>.lock <command>.",
    ],
    "agent_prompt": [
        "A gx10 local model is reached ONLY through the model-lock lease when it is available",
        "(check: ssh <gx10> 'test -x ~/bin/model-lock && echo yes').",
        "Before calling a model, take the lease: model-lock try <model> -- <cmd>  (non-blocking).",
        "Exit 75 means someone else is generating on that model: pick another model or report the",
        "conflict. Do NOT retry in a loop and do NOT start the same request twice.",
        "If waiting is genuinely right: model-lock run <model> [-w N] -- <cmd>.",
        "From Windows: python maintenance/model_lock.py call <model> \"prompt\"  (fails fast on 75)",
        "or run <model> -- <remote command>. The request runs on gx10 inside the lease, so the lock",
        "covers generation, not just setup.",
        "Read model-lock status before retrying. Never delete /tmp/model-locks/*, never lock under",
        "another model's name, and do not bypass the lease by calling :11434 directly while it exists.",
        "If model-lock is NOT installed on the host, proceed without it and say so - do not invent",
        "a second locking scheme.",
        "Windows Ollama (127.0.0.1:11434) has NO lease: run `model_lock.py loaded` first. Never load a",
        "second large model while one is resident, never `ollama stop` a model you did not load, and",
        "treat expires_at as the free-again time when a loaded model is in use by another process.",
    ],
}


def _live_status():
    if not shutil.which("ssh"):
        return {"ok": False, "error": "ssh not on PATH"}
    try:
        rc, out, err = run_remote('~/bin/model-lock status 2>&1 || echo "model-lock not installed"', timeout=25)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "gx10 did not answer within 25s"}
    return {"ok": rc == 0, "rc": rc, "output": (out or err or "").strip().splitlines()}


def _http_json(url: str, timeout: int = 5):
    import urllib.request
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace")), None
    except Exception as exc:
        return None, "%s: %s" % (type(exc).__name__, exc)


def _windows_ollama():
    """Loaded models on this machine's Ollama + who holds connections to it."""
    body, err = _http_json("http://127.0.0.1:11434/api/ps")
    out = {"endpoint": "127.0.0.1:11434", "reachable": body is not None, "error": err,
           "models": [], "clients": []}
    if body is None:
        return out
    for m in body.get("models") or []:
        out["models"].append({
            "name": m.get("name"), "size_vram_gb": round((m.get("size_vram") or 0) / 1e9, 2),
            "context_length": m.get("context_length"), "expires_at": m.get("expires_at"),
            "runner": m.get("runner")})
    # who is connected right now: netstat rows whose REMOTE end is :11434 are callers
    try:
        ns = subprocess.run(["netstat", "-ano"], capture_output=True, text=True, timeout=20).stdout
    except Exception:
        ns = ""
    server_pids, peer = set(), {}
    for line in ns.splitlines():
        parts = line.split()
        if len(parts) < 5 or ":11434" not in line or parts[3] != "ESTABLISHED":
            continue
        local, remote, pid = parts[1], parts[2], parts[4]
        if remote.endswith(":11434"):
            peer[pid] = peer.get(pid, 0) + 1
        elif local.endswith(":11434"):
            server_pids.add(pid)
    for pid, n in sorted(peer.items(), key=lambda kv: -kv[1]):
        name = "?"
        try:
            tl = subprocess.run(["tasklist", "/FI", "PID eq %s" % pid, "/FO", "CSV", "/NH"],
                                capture_output=True, text=True, timeout=15).stdout.strip()
            if tl.startswith('"'):
                name = tl.split('","')[0].strip('"')
        except Exception:
            pass
        out["clients"].append({"pid": int(pid), "process": name, "connections": n})
    out["server_pids"] = sorted(server_pids)
    return out


def _gx10_ollama():
    if not shutil.which("ssh"):
        return {"ok": False, "error": "ssh not on PATH"}
    try:
        rc, out, err = run_remote('curl -s -m 5 http://127.0.0.1:11434/api/ps 2>/dev/null || echo "{}"', timeout=20)
    except Exception as exc:
        return {"ok": False, "error": "%s: %s" % (type(exc).__name__, exc)}
    try:
        body = json.loads((out or "{}").strip() or "{}")
    except Exception:
        return {"ok": False, "error": "unparsable ps output"}
    return {"ok": True, "models": [{"name": m.get("name"), "size_vram_gb": round((m.get("size_vram") or 0) / 1e9, 2),
                                     "expires_at": m.get("expires_at")} for m in body.get("models") or []]}


def cmd_loaded(a) -> int:
    win = _windows_ollama()
    gx = None if a.no_remote else _gx10_ollama()
    if a.json:
        print(json.dumps({"windows_ollama": win, "gx10_ollama": gx}, indent=1))
        return 0
    print("WINDOWS OLLAMA  %s  %s" % (win["endpoint"], "reachable" if win["reachable"] else "NOT reachable (%s)" % win["error"]))
    if not win["models"]:
        print("  loaded: (none resident)")
    for m in win["models"]:
        print("  loaded: %-18s %.2f GB in VRAM  ctx=%s  runner=%s  expires=%s"
              % (m["name"], m["size_vram_gb"], m["context_length"], m["runner"], m["expires_at"]))
    if win.get("server_pids"):
        print("  server pid(s): %s" % ", ".join(win["server_pids"]))
    if win["clients"]:
        for c in win["clients"]:
            print("  in use by : %-14s pid=%-6s %d connection(s)" % (c["process"], c["pid"], c["connections"]))
    elif win["reachable"]:
        print("  in use by : (nobody connected right now)")
    if gx is not None:
        print("\nGX10 OLLAMA  192.168.2.52:11434")
        if not gx.get("ok"):
            print("  unreachable: %s" % gx.get("error"))
        elif not gx.get("models"):
            print("  loaded: (none resident)")
        for m in gx.get("models") or []:
            print("  loaded: %-18s %.2f GB in VRAM  expires=%s" % (m["name"], m["size_vram_gb"], m["expires_at"]))
    print("\nNOTE  the model-lock lease covers the gx10 llama.cpp/Ollama endpoints. The Windows Ollama")
    print("      has no lease: coordinate by checking this output first (see `reference`).")
    return 0


def cmd_reference(a) -> int:
    live = None if a.no_live else _live_status()
    if a.json:
        body = dict(REFERENCE)
        body["live_status"] = live
        print(json.dumps(body, indent=1))
        return 0
    print("MODEL-LOCK - one lease per local model on gx10\n")
    print("WHAT  " + REFERENCE["what"])
    print("HOW   " + REFERENCE["mechanism"] + "\n")
    st = REFERENCE["storage"]
    print("WHERE STORED")
    print("  host      %s" % st["host"])
    print("  lock dir  %s" % st["lock_dir"])
    print("  per model %s" % st["per_model"])
    print("  tool      %s" % st["tool"])
    print("  windows   %s\n" % st["windows"])
    print("LINUX COMMANDS (on gx10)")
    for c in REFERENCE["linux_commands"]:
        print("  " + c)
    print("\nWINDOWS / THIS CLIENT")
    for c in REFERENCE["windows_commands"]:
        print("  " + c)
    print("\nMODELS AND ENDPOINTS")
    for m, d in REFERENCE["models"].items():
        print("  %-12s %s" % (m, d))
    print("  note: " + REFERENCE["reachability"])
    print("\nEXIT CODES")
    for k, v in REFERENCE["exit_codes"].items():
        print("  %-3s %s" % (k, v))
    print("\nDOCS  " + REFERENCE["docs"])
    print("\nWINDOWS OLLAMA (no lease - check before loading)")
    wo = REFERENCE["windows_ollama"]
    print("  endpoint  %s" % wo["endpoint"])
    print("  lease     %s" % wo["lease"])
    for ln in wo["rules"]:
        print("  - " + ln)
    pv = REFERENCE["provenance"]
    print("\nPROVENANCE (verified 2026-12-27)")
    print("  deployed  %s" % pv["deployed_from"])
    print("  source    %s" % pv["source_copy"])
    print("  tests     %s" % pv["tests"])
    print("  write-up  %s" % pv["write_up"])
    print("  note      %s" % pv["note"])
    print("\nBYPASS RISKS")
    for ln in REFERENCE["bypass_risks"]:
        print("  " + ln)
    print("\nFOR AI AGENTS (paste into a task when an agent may call a local model)")
    for ln in REFERENCE["agent_prompt"]:
        print("  " + ln)
    if live is not None:
        print("\nLIVE STATUS (right now, from gx10)")
        if live.get("ok"):
            for ln in live.get("output", []):
                print("  " + ln)
        else:
            print("  unavailable: %s" % live.get("error", "rc=%s" % live.get("rc")))
            for ln in live.get("output", [])[:4]:
                print("  " + ln)
    return 0



def _lease_wrap(model: str, wait: int, command: str) -> str:
    return ('MODEL_LOCK_SEAT=%s ~/bin/model-lock run %s %s -- %s'
            % (SEAT, model.replace("/", "_"), ("-w %d" % wait) if wait > 0 else "-w 0", command))


def cmd_call(a) -> int:
    port, model_id = resolve(a.model)
    payload = {
        "model": model_id,
        "messages": [{"role": "user", "content": a.prompt}],
        "max_tokens": a.max_tokens,
        "temperature": a.temperature,
        "stream": False,
    }
    b64 = base64.b64encode(json.dumps(payload).encode()).decode()

    # The payload travels base64-encoded and is decoded remotely, so no quoting layer
    # (Python -> ssh -> bash -> curl) can mangle the JSON.
    script = """set -u
P=$(mktemp) || exit 1
trap 'rm -f "$P"' EXIT
printf '%s' '{b64}' | base64 -d > "$P" || exit 1
{lease}""" .format(
        b64=b64,
        lease=_lease_wrap(a.model, a.wait,
                          'curl -s -m 300 -H "Content-Type: application/json" '
                          '--data-binary @"$P" http://127.0.0.1:%d/v1/chat/completions' % port),
    )
    rc, out, err = run_remote(script, timeout=a.timeout)
    if rc != 0:
        sys.stderr.write((err or out or "").strip() + "\n")
        return rc
    try:
        body = json.loads(out)
        msg = body["choices"][0]["message"]["content"]
    except Exception:
        sys.stdout.write(out)
        return 0
    usage = body.get("usage") or {}
    if a.json:
        print(json.dumps(body, indent=1))
    else:
        print(msg.strip())
        print("[model=%s port=%d prompt_tokens=%s completion_tokens=%s]"
              % (body.get("model", "?"), port, usage.get("prompt_tokens"), usage.get("completion_tokens")),
              file=sys.stderr)
    return 0


def cmd_run(a) -> int:
    if not a.command:
        raise SystemExit("run needs: -- <command ...>")
    script = "set -u\n" + _lease_wrap(a.model, a.wait, " ".join(a.command))
    rc, out, err = run_remote(script, timeout=a.timeout)
    sys.stdout.write(out)
    sys.stderr.write(err)
    return rc


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Call a gx10 local model under its model-lock lease")
    sub = p.add_subparsers(dest="verb", required=True)

    s = sub.add_parser("status", help="who holds which model right now")
    s.set_defaults(func=cmd_status)

    f = sub.add_parser("reference", help="the model-lock reference: storage, commands, endpoints, live status")
    f.add_argument("--json", action="store_true", help="machine-readable output")
    f.add_argument("--no-live", action="store_true", help="skip the live status query")
    f.set_defaults(func=cmd_reference)

    l = sub.add_parser("loaded", help="which models are loaded and who is using them (Windows Ollama + gx10)")
    l.add_argument("--json", action="store_true")
    l.add_argument("--no-remote", action="store_true", help="this machine only")
    l.set_defaults(func=cmd_loaded)

    c = sub.add_parser("call", help="one chat completion, under the lease")
    c.add_argument("model")
    c.add_argument("prompt")
    c.add_argument("--max-tokens", type=int, default=256)
    c.add_argument("--temperature", type=float, default=0.2)
    c.add_argument("--wait", type=int, default=0, help="seconds to wait for the lease (0 = fail fast)")
    c.add_argument("--timeout", type=int, default=320, help="ssh/curl budget in seconds")
    c.add_argument("--json", action="store_true", help="print the raw response body")
    c.set_defaults(func=cmd_call)

    r = sub.add_parser("run", help="any remote command, under the lease")
    r.add_argument("model")
    r.add_argument("--wait", type=int, default=0)
    r.add_argument("--timeout", type=int, default=320)
    r.add_argument("command", nargs=argparse.REMAINDER)
    r.set_defaults(func=cmd_run)

    a = p.parse_args(argv)
    if a.verb not in ("reference", "loaded") and not shutil.which("ssh"):
        raise SystemExit("ssh is not on PATH")
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
