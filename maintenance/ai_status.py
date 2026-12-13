#!/usr/bin/env python3
"""Local AI status across Windows and the Linux box (gx10), in one command.

Answers: what local AI is up, on which port / base URL / provider, what model is
loaded, whether something is running on it right now, and when it last ran.

    python ai_status.py              # both hosts, human readable
    python ai_status.py --json       # machine readable
    python ai_status.py --no-remote  # windows only
    python ai_status.py --watch 8    # GPU sample window (seconds, 0.25s samples)

"Last used" comes from three places, in order of directness:
  1. a live busy observation (GPU util/power above idle) -> recorded in the state file
  2. Ollama `/api/ps` expires_at minus the keep-alive (a request resets the timer)
  3. Basalt process start time + any state-file record from an earlier run
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

BASALT = os.environ.get("BASALT_URL", "http://127.0.0.1:8080")
OLLAMA = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
LMSTUDIO = os.environ.get("LMSTUDIO_URL", "http://127.0.0.1:1234")
VLLM = os.environ.get("VLLM_URL", "http://127.0.0.1:8000")
LLAMACPP = os.environ.get("LLAMACPP_URL", "http://127.0.0.1:8081")
REMOTE_HOST = os.environ.get("HERMESM_REMOTE", "eaguiar2015@192.168.2.52")
REMOTE_KEY = os.environ.get(
    "HERMESM_REMOTE_KEY",
    r"C:/Users/zerou/AppData/Local/NVIDIA Corporation/Sync/config/nvsync.key")
STATE = os.path.join(os.environ.get("LOCALAPPDATA", r"C:\Users\zerou\AppData\Local"),
                     "hermesm", "ai_status_state.json")
TIMEOUT = 3.0
IDLE_POWER = 45.0     # W; this box idles near 25 W
IDLE_UTIL = 20.0      # %


# ---------------------------------------------------------------- helpers
def _get(url: str, timeout: float = TIMEOUT):
    req = urllib.request.Request(url, headers={"User-Agent": "hermesm-ai-status"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = r.read().decode("utf-8", "replace")
    try:
        return json.loads(body)
    except Exception:
        return body


def probe(url: str, path: str):
    try:
        return True, _get(url.rstrip("/") + path)
    except urllib.error.HTTPError as e:
        return e.code not in (404,), {"_http": e.code}
    except Exception:
        return False, None


def load_state() -> dict:
    try:
        return json.load(open(STATE, encoding="utf-8"))
    except Exception:
        return {}


def save_state(st: dict) -> None:
    try:
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        json.dump(st, open(STATE, "w", encoding="utf-8"), indent=1)
    except Exception:
        pass


def _nvidia(exe_candidates=("nvidia-smi", r"C:\Windows\System32\nvidia-smi.exe")):
    for c in exe_candidates:
        p = shutil.which(c) or (c if os.path.exists(c) else None)
        if p:
            return p
    return None


def gpu(samples: int = 4) -> dict:
    exe = _nvidia()
    if not exe:
        return {"available": False}
    q = ["--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw",
         "--format=csv,noheader,nounits"]
    series = []
    for i in range(max(1, samples)):
        try:
            r = subprocess.run([exe] + q, capture_output=True, text=True, timeout=8)
            row = []
            for line in r.stdout.strip().splitlines():
                p = [x.strip() for x in line.split(",")]
                if len(p) >= 6:
                    row.append({"name": p[0], "util_pct": float(p[1]), "mem_used_mb": float(p[2]),
                                "mem_total_mb": float(p[3]), "temp_c": float(p[4]), "power_w": float(p[5])})
            series.append(row)
        except Exception:
            series.append([])
        if i + 1 < samples:
            time.sleep(0.25)
    utils = [s[0]["util_pct"] for s in series if s]
    powers = [s[0]["power_w"] for s in series if s]
    procs = []
    try:
        r = subprocess.run([exe, "--query-compute-apps=pid,process_name,used_memory",
                            "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=8)
        for line in r.stdout.strip().splitlines():
            p = [x.strip() for x in line.split(",")]
            if len(p) == 3:
                procs.append({"pid": p[0], "process": os.path.basename(p[1]), "mem_mb": float(p[2])})
    except Exception:
        pass
    return {"available": True, "first": (series[0][0] if series and series[0] else {}),
            "util_max": max(utils) if utils else None, "power_max": max(powers) if powers else None,
            "compute_apps": procs}


def busy_from_gpu(g: dict) -> bool:
    if not g.get("available"):
        return False
    if (g.get("util_max") or 0) >= IDLE_UTIL:
        return True
    return (g.get("power_max") or 0) >= IDLE_POWER


# ---------------------------------------------------------------- windows
def windows_report(watch: int) -> dict:
    out = {"host": "windows", "probes": [], "gpu": gpu(watch)}

    def add(name, base, kind, path, detail):
        up, body = probe(base, path)
        out["probes"].append({"name": name, "provider": kind, "base_url": base.rstrip("/"),
                              "endpoint": path, "up": up, "detail": detail(body) if up else None})

    add("basalt", BASALT, "basalt", "/health", lambda b: {
        "model": b.get("model") if isinstance(b, dict) else None,
        "loaded": b.get("loaded") if isinstance(b, dict) else None,
        "loading": b.get("loading") if isinstance(b, dict) else None,
        "ctx": b.get("max_context") if isinstance(b, dict) else None,
        "api_key": b.get("api_key") if isinstance(b, dict) else None,
        "openai_base": BASALT.rstrip("/") + "/v1"})
    add("ollama", OLLAMA, "ollama", "/api/ps", lambda b: {
        "loaded": [{"name": m.get("name") or m.get("model"),
                    "size_gb": round((m.get("size") or 0) / 1e9, 2),
                    "vram_gb": round((m.get("size_vram") or 0) / 1e9, 2),
                    "expires_at": m.get("expires_at")} for m in ((b or {}).get("models") or [])],
        "openai_base": OLLAMA.rstrip("/") + "/v1"})
    add("lmstudio", LMSTUDIO, "lmstudio", "/v1/models",
        lambda b: {"models": [m.get("id") for m in ((b or {}).get("data") or [])][:10]})
    add("vllm", VLLM, "vllm", "/v1/models",
        lambda b: {"models": [m.get("id") for m in ((b or {}).get("data") or [])][:10]})
    add("llama.cpp", LLAMACPP, "llama.cpp", "/v1/models",
        lambda b: {"models": [m.get("id") for m in ((b or {}).get("data") or [])][:10]})

    g = out["gpu"]
    out["busy"] = busy_from_gpu(g) or any(
        p["up"] and p["name"] == "basalt" and (p["detail"] or {}).get("loading") for p in out["probes"])
    # last-used hints
    hints = {}
    for p in out["probes"]:
        if p["name"] == "ollama" and p["up"]:
            for m in (p["detail"] or {}).get("loaded") or []:
                exp = m.get("expires_at")
                if exp:
                    hints[f"ollama:{m['name']}"] = _minus_keepalive(exp)
    out["last_used_hints"] = hints
    return out


def _minus_keepalive(expires_iso: str, keep_alive_s: int = 300):
    """Ollama resets an expires_at = now + keep_alive on each request."""
    try:
        from datetime import datetime, timedelta
        s = expires_iso.replace("Z", "+00:00")
        dt = datetime.fromisoformat(s)
        return (dt - timedelta(seconds=keep_alive_s)).astimezone().isoformat(timespec="seconds")
    except Exception:
        return None


# ---------------------------------------------------------------- linux
REMOTE_PS = r"""
echo "HOST=$(hostname)"
echo "UPTIME=$(awk '{print $1" "$2" "$3}' /proc/uptime)"
echo "LOAD=$(cut -d' ' -f1-3 /proc/loadavg)"
for p in 11434 8801 8080 8101 8000 1234; do
  code=$(curl -s -o /dev/null -m 2 -w '%{http_code}' http://127.0.0.1:$p/ 2>/dev/null) || true
  if [ -z "$code" ]; then code=000; fi
  echo "PORT $p=$code"
done
echo "OLLAMA_PS=$(curl -s -m 3 http://127.0.0.1:11434/api/ps 2>/dev/null | tr -d '\n' | head -c 1200)"
if command -v nvidia-smi >/dev/null 2>&1; then
  echo "GPU=$(nvidia-smi --query-gpu=name,utilization.gpu,power.draw,memory.used,memory.total --format=csv,noheader,nounits | head -1)"
  echo "PROCS=$(nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader,nounits | tr '\n' ';' | head -c 300)"
fi
"""


def linux_report() -> dict:
    if not shutil.which("ssh"):
        return {"host": REMOTE_HOST, "reachable": False, "error": "ssh not on PATH"}
    cmd = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "-o", "StrictHostKeyChecking=no"]
    if os.path.exists(REMOTE_KEY):
        cmd += ["-i", REMOTE_KEY]
    cmd += [REMOTE_HOST, REMOTE_PS]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=25)
    except Exception as e:
        return {"host": REMOTE_HOST, "reachable": False, "error": repr(e)[:120]}
    if r.returncode != 0:
        return {"host": REMOTE_HOST, "reachable": False, "error": (r.stderr or "")[:200]}
    kv, ports = {}, []
    for line in r.stdout.splitlines():
        if line.startswith("PORT "):
            name, _, val = line[5:].partition("=")
            ports.append({"port": int(name), "http": val})
        elif "=" in line:
            k, _, v = line.partition("=")
            kv[k] = v.strip()
    gpu_line = kv.get("GPU", "")
    util = power = None
    if gpu_line:
        parts = [x.strip() for x in gpu_line.split(",")]
        if len(parts) >= 5:
            util, power = float(parts[1]), float(parts[2])
    models = []
    try:
        ps = json.loads(kv.get("OLLAMA_PS") or "{}")
        for m in ps.get("models") or []:
            models.append({"name": m.get("name") or m.get("model"),
                           "size_gb": round((m.get("size") or 0) / 1e9, 2),
                           "vram_gb": round((m.get("size_vram") or 0) / 1e9, 2),
                           "expires_at": m.get("expires_at")})
    except Exception:
        pass
    busy = bool((util or 0) >= IDLE_UTIL or (power or 0) >= 120)
    return {"host": kv.get("HOST", REMOTE_HOST), "reachable": True, "load": kv.get("LOAD"),
            "gpu": {"name": gpu_line.split(",")[0] if gpu_line else None, "util_pct": util,
                    "power_w": power, "compute_apps": kv.get("PROCS", "")},
            "ports": ports, "ollama_loaded": models, "busy": busy,
            "last_used_hints": {("ollama:" + m["name"]): _minus_keepalive(m["expires_at"])
                                for m in models if m.get("expires_at")}}


# ---------------------------------------------------------------- main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Local AI status: hosts, ports, models, busy, last used")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--watch", type=int, default=4, help="GPU samples (0.25s apart)")
    ap.add_argument("--no-remote", action="store_true", help="skip the Linux host")
    a = ap.parse_args(argv)

    st = load_state()
    now = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    win = windows_report(a.watch)
    lin = None if a.no_remote else linux_report()

    for tag, rep in (("windows", win), ("linux", lin)):
        if rep and rep.get("reachable", True):
            if rep.get("busy"):
                st.setdefault(tag, {})["last_busy"] = now
            st.setdefault(tag, {})["last_check"] = now
            st.setdefault(tag, {})["busy"] = bool(rep.get("busy"))
    save_state(st)

    data = {"checked_at": now, "windows": win, "linux": lin, "state": st}
    if a.json:
        print(json.dumps(data, indent=1, default=str))
        return 0

    print("LOCAL AI STATUS  " + now)

    def block(rep, title):
        print(f"\n{title}")
        if rep is None:
            print("  (skipped)"); return
        if not rep.get("reachable", True):
            print(f"  unreachable: {rep.get('error')}"); return
        if title.startswith("WINDOWS"):
            for p in rep["probes"]:
                if not p["up"]:
                    print(f"  {p['name']:<9} down      {p['base_url']}")
                    continue
                d = p["detail"] or {}
                extra = ""
                if p["name"] == "basalt":
                    extra = f"model={d.get('model')} loaded={d.get('loaded')} ctx={d.get('ctx')}"
                elif p["name"] == "ollama":
                    nm = ", ".join(m["name"] for m in d.get("loaded") or []) or "none"
                    extra = f"loaded: {nm}"
                else:
                    extra = "models: " + (", ".join(d.get("models") or []) or "n/a")
                print(f"  {p['name']:<9} up        {p['base_url']:<28} {extra}")
            g = rep.get("gpu") or {}
            if g.get("available"):
                f0 = g.get("first") or {}
                print(f"  gpu       {f0.get('name')}  util {g.get('util_max')}%  power {g.get('power_max')}W  "
                      f"mem {f0.get('mem_used_mb')}/{f0.get('mem_total_mb')} MB")
                for pr in g.get("compute_apps") or []:
                    print(f"            pid {pr['pid']} {pr['process']}  {pr['mem_mb']} MB")
        else:
            print(f"  host {rep.get('host')}  load {rep.get('load')}")
            for p in rep.get("ports") or []:
                if p["http"] != "000":
                    print(f"  port {p['port']:<6} http {p['http']}")
            g = rep.get("gpu") or {}
            if g.get("name"):
                print(f"  gpu       {g.get('name')}  util {g.get('util_pct')}%  power {g.get('power_w')}W")
            for m in rep.get("ollama_loaded") or []:
                print(f"  ollama    {m['name']}  {m['size_gb']}GB ({m['vram_gb']}GB VRAM) until {m['expires_at']}")
        print(f"  VERDICT   {'BUSY - something is running' if rep.get('busy') else 'IDLE'}")

    block(win, "WINDOWS (this box)")
    block(lin, f"LINUX ({REMOTE_HOST.split('@')[-1]})")

    print("\nLAST SEEN")
    for tag in ("windows", "linux"):
        s = st.get(tag) or {}
        if s.get("last_busy"):
            print(f"  {tag:<8} busy at {s['last_busy']}   (checked {s.get('last_check')})")
        elif s.get("last_check"):
            print(f"  {tag:<8} no busy observation yet   (checked {s.get('last_check')})")
    hints = {}
    for rep in (win, lin):
        if rep and rep.get("reachable", True):
            hints.update(rep.get("last_used_hints") or {})
    for k, v in hints.items():
        if v:
            print(f"  {k}  last request ~{v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
