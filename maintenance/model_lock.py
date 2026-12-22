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
    if not shutil.which("ssh"):
        raise SystemExit("ssh is not on PATH")
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
