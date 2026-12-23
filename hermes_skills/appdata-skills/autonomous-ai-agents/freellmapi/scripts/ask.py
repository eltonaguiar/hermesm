#!/usr/bin/env python3
"""ask.py — quick second-opinion call to FreeLLMAPI (:31415) or g4f.dev.

Keys are resolved by LABEL from dbpasses.txt (line numbers drift), cached under
C:/Users/zerou/diag/keys/. Never prints the key.

Pitfall handled automatically: VS Code / Remote-SSH can grab 127.0.0.1:31415 and
shadow FreeLLMAPI's 0.0.0.0 bind, so localhost returns RemoteDisconnected while the
machine's LAN IP still works. We try 127.0.0.1 first, then the detected LAN IP.

Usage:
  python ask.py "your prompt"                 # auto: g4f then :31415
  python ask.py "your prompt" --provider g4f
  python ask.py "your prompt" --provider freellm --model auto:fast
"""
import argparse, json, os, socket, subprocess, sys, urllib.request

# Paths are resolved for BOTH Windows Python and WSL python3: a native Windows
# interpreter needs C:/..., WSL needs /mnt/c/....
def _winpath(p):
    return p.replace("\\", "/")

KEYS = {"freellm": "C:/Users/zerou/diag/keys/freellm.key",
        "g4f": "C:/Users/zerou/diag/keys/g4f.key"}
# WSL copies of the same key files (the Windows paths above do not exist there).
KEYS_WSL = {"freellm": "/mnt/c/Users/zerou/diag/keys/freellm.key",
            "g4f": "/mnt/c/Users/zerou/diag/keys/g4f.key"}
# Hermes .env is the authoritative source when the key files are stale/absent.
ENV_FILE = "C:/Users/zerou/AppData/Local/hermes/.env"
ENV_FILE_WSL = "/mnt/c/Users/zerou/AppData/Local/hermes/.env"
ENV_NAMES = {"freellm": "FREEELLMAPI_UNIFIED_KEY", "g4f": "G4F_API_KEY"}
LABELS = {"freellm": "freellmapi_UNIFIED", "g4f": "G4F.DEV_API_KEY"}
DEFAULT_MODEL = {"freellm": "auto:fast", "g4f": "auto"}


def _lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return None


def _default_gateway():
    # Under WSL2 the Windows host (where FreeLLMAPI runs) is the default gateway;
    # WSL's own eth0 IP is NOT it. Read it from the routing table.
    try:
        with open("/proc/net/route", encoding="utf-8") as f:
            for line in f.readlines()[1:]:
                parts = line.split()
                if len(parts) > 2 and parts[1] == "00000000" and parts[2] != "00000000":
                    gw = int(parts[2], 16)
                    return "%d.%d.%d.%d" % (gw & 255, (gw >> 8) & 255,
                                           (gw >> 16) & 255, (gw >> 24) & 255)
    except OSError:
        pass
    return None


def urls_for(provider):
    if provider == "g4f":
        return ["https://g4f.space/v1/chat/completions"]
    cand = ["127.0.0.1"]
    if os.path.exists("/proc/net/route"):          # WSL/Linux: host is the gateway
        gw = _default_gateway()
        if gw:
            cand.append(gw)
    ip = _lan_ip()                                # Windows: own LAN IP
    if ip and ip not in cand:
        cand.append(ip)
    return ["http://%s:31415/v1/chat/completions" % h for h in cand]


def _read_env(name):
    for path in (ENV_FILE, ENV_FILE_WSL):
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                for line in f:
                    if line.startswith(name + "="):
                        return line.split("=", 1)[1].strip().strip('"').strip("'")
        except OSError:
            continue
    return ""


def get_key(name):
    for p in (KEYS[name], KEYS_WSL[name]):
        if os.path.exists(p):
            v = open(p, encoding="utf-8", errors="replace").read().strip()
            if v:
                return v
    v = _read_env(ENV_NAMES[name])
    if v:
        return v
    lab = LABELS[name]
    cmd = ("ssh -o ConnectTimeout=8 eaguiar2015@gx10-c9b9.local "
           "\"awk 'p~/%s/{print;exit}{p=$0}' ~/dbpasses.txt\"" % lab)
    v = subprocess.check_output(cmd, shell=True, text=True).strip()
    p = KEYS_WSL[name] if os.path.isdir(os.path.dirname(KEYS_WSL[name])) else KEYS[name]
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w", encoding="utf-8").write(v)
    try:
        os.chmod(p, 0o600)
    except Exception:
        pass
    return v


def post(provider, model, prompt, max_tokens=512, timeout=90):
    key = get_key(provider)
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": prompt}],
                       "max_tokens": max_tokens, "temperature": 0.2}).encode()
    last = None
    for url in urls_for(provider):
        req = urllib.request.Request(url, data=body,
                                     headers={"Authorization": "Bearer " + key,
                                              "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                d = json.loads(r.read())
            return d["choices"][0]["message"]["content"], d.get("model"), url
        except Exception as e:
            last = "%s -> %s: %s" % (url, type(e).__name__, str(e)[:80])
    raise RuntimeError(last)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("prompt")
    ap.add_argument("--provider", choices=["auto", "freellm", "g4f"], default="auto")
    ap.add_argument("--model", default=None)
    ap.add_argument("--max-tokens", type=int, default=512)
    a = ap.parse_args()
    order = [a.provider] if a.provider != "auto" else ["g4f", "freellm"]
    last = None
    for prov in order:
        try:
            txt, served, url = post(prov, a.model or DEFAULT_MODEL[prov], a.prompt,
                                    max_tokens=a.max_tokens)
            print("[%s] %s served=%s\n%s" % (prov, url, served, txt))
            return 0
        except Exception as e:
            last = "%s: %s" % (prov, e)
            print("[%s] FAIL %s" % (prov, last), file=sys.stderr)
    print("all providers failed: " + str(last), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
