#!/usr/bin/env python3
"""Free model availability for OpenCode Zen and KiloCode.

Answers "which free models work right now?" without trying random models by hand.

Three tools (each accepts provider opencode | kilocode | all, default all):

  list   free models from the provider's model catalogue (no completions, fast)
  probe  call every free model with a tiny prompt, 10 s cooldown between calls
  find   call free models with a 10 s cooldown and stop at the first one that works

Usage:
  python free_models.py list [opencode|kilocode|all]
  python free_models.py probe [opencode|kilocode|all] [--cooldown 10] [--timeout 30]
  python free_models.py find  [opencode|kilocode|all] [--cooldown 10] [--timeout 30]
  python free_models.py all   [opencode|kilocode|all] [--cooldown 10]

Status labels:
  AVAILABLE     a real completion came back (selected text / finish stop)
  EXHAUSTED     OpenCode FreeUsageLimitError (per model, not shared)
  RATE_LIMITED  HTTP 429 from the gateway (Retry-After when present)
  NEEDS_LOGIN   paid-model / account login required (401 PAID_MODEL_AUTH_REQUIRED, 402)
  AUTH_ERROR    API key rejected (401 INVALID_TOKEN)
  UNSUPPORTED   400 (e.g. toolcall-only model without tools)
  EMPTY         200 but no visible text (reasoning used the token budget)
  TIMEOUT       no answer within --timeout seconds
  UNKNOWN       any other status

How each provider is probed (measured 2026-12-30):
  - OpenCode: the free limit is PER MODEL. The direct HTTP endpoint from a
    script is blocked by Cloudflare (403 error code 1010) or answers 429 on the
    anonymous pool, so the probe uses the opencode CLI:
        opencode run --format json -m opencode/<model> --archived "reply with OK"
    with stdin=DEVNULL (no hang), cwd=%USERPROFILE%. An `error` event with
    `provider.free-limit` = EXHAUSTED; a `text` event = AVAILABLE.
  - KiloCode: chat completions want the `x-api-key` header (Bearer is rejected).
    The key comes from KILOCODE_API_KEY (never printed). List comes from
    GET /models (public). A probe is a 64-token completion; if the text is
    empty because a reasoning model used the tokens, one retry at 128 tokens.
    Note: results here reflect the gateway API-key path. The Kilo Code app can
    still show "Free model usage limit reached" (account_quota) when the Kilo
    account's own free usage is spent.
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
import uuid

OPENCODE_MODELS = "https://opencode.ai/inference/openai/v1/models"
KILO_MODELS = "https://api.kilo.ai/api/gateway/v1/models"
KILO_CHAT = "https://api.kilo.ai/api/gateway/v1/chat/completions"

PROBE_PROMPT = "reply with OK"
PROBE_MAX_TOKENS = 64
RETRY_MAX_TOKENS = 128
DEFAULT_COOLDOWN = 10.0
DEFAULT_TIMEOUT = 15.0
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)


def _get_json(url: str, timeout: float):
    req = urllib.request.Request(url, headers={"User-Agent": "hermesm-free-models"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8", "replace"))


def _post_json(url: str, headers: dict, body: dict, timeout: float):
    data = json.dumps(body).encode("utf-8")
    h = {"Content-Type": "application/json", "User-Agent": "hermesm-free-models"}
    h.update(headers)
    req = urllib.request.Request(url, data=data, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, dict(resp.headers), resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read().decode("utf-8", "replace")


# ------------------------------------------------------------------ enumerate

def _opencode_exe():
    """The real opencode CLI exe (the PATH entry on Windows is a .cmd shim)."""
    cands = [
        os.path.join(os.environ.get("APPDATA", ""), "npm", "node_modules", "@opencode",
                     "cli", "bin", "opencode.exe"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "opencode", "opencode-cli.exe"),
    ]
    for c in cands:
        if os.path.isfile(c):
            return c
    w = shutil.which("opencode")
    return w or "opencode"


PREFERRED_OPENCODE = ("iceman-free",)


def _sort_opencode(rows):
    """iceman-free first (known-good probe target for debugging), then alphabetical."""
    def key(r):
        mid = r["id"]
        return (PREFERRED_OPENCODE.index(mid) if mid in PREFERRED_OPENCODE
                else len(PREFERRED_OPENCODE), mid)
    return sorted(rows, key=key)


def list_opencode(timeout=DEFAULT_TIMEOUT):
    """Free chat models from `opencode models` (lines starting with opencode/)."""
    out = []
    try:
        r = subprocess.run([_opencode_exe(), "models"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout,
                           stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
        if r.returncode == 0:
            for line in (r.stdout or "").splitlines():
                line = line.strip()
                if line.startswith("opencode/"):
                    mid = line.split("/", 1)[1]
                    out.append({"id": mid, "name": mid})
            if out:
                return _sort_opencode(out)
    except Exception:
        pass
    # Fallback: the public catalogue (works when the CLI is missing).
    _st, data = _get_json(OPENCODE_MODELS, timeout)
    rows = data.get("data", []) if isinstance(data, dict) else data
    for m in rows:
        if m.get("type") != "chat":
            continue
        cost = (m.get("cost") or {}).get("text") or {}
        out_price = (cost.get("output") or {}).get("price", 1)
        in_price = (cost.get("input") or {}).get("price", 1)
        if out_price == 0 and in_price == 0:
            out.append({"id": m["id"], "name": m.get("name") or m["id"]})
    return _sort_opencode(out)


def list_kilocode(timeout=DEFAULT_TIMEOUT):
    """Free text models from the KiloCode /models endpoint (catalogue is public)."""
    _st, data = _get_json(KILO_MODELS, timeout)
    rows = data.get("data", []) if isinstance(data, dict) else data
    out = []
    for m in rows:
        p = m.get("pricing") or {}
        if str(p.get("prompt", "1")) != "0" or str(p.get("completion", "1")) != "0":
            continue
        if str(p.get("request", "0")) not in ("0", "None", ""):
            continue
        arch = m.get("architecture") or {}
        outs = arch.get("output_modalities") or []
        if outs and "text" not in outs:
            continue
        out.append({"id": m["id"], "name": m.get("name") or m["id"]})
    return sorted(out, key=lambda x: x["id"])


# ------------------------------------------------------------------ opencode probe (CLI)

def _kill_tree(p):
    """Stop a probe process and its children (the opencode CLI spawns helpers)."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)],
                           capture_output=True, timeout=10, creationflags=NO_WINDOW)
            return
    except Exception:
        pass
    try:
        p.kill()
    except Exception:
        pass


def probe_opencode(model_id: str, timeout=DEFAULT_TIMEOUT):
    exe = _opencode_exe()
    cmd = [exe, "run", "--format", "json", "--archived",
           "-m", "opencode/" + model_id, PROBE_PROMPT]
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    env.pop("PYTHONHOME", None)
    timed_out = False
    try:
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, text=True, encoding="utf-8",
                             errors="replace", cwd=os.path.expanduser("~"), env=env,
                             creationflags=NO_WINDOW)
        try:
            out, _ = p.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            _kill_tree(p)
            try:
                out, _ = p.communicate(timeout=10)
            except Exception:
                out = ""
            timed_out = True
    except Exception as exc:
        return "UNKNOWN", str(exc)[:160], None

    texts, free_limit, other_err, retry_info = [], None, None, None
    for line in (out or "").splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        etype = ev.get("type")
        if etype == "text":
            t = ((ev.get("part") or {}).get("text") or "").strip()
            if t:
                texts.append(t)
        elif etype == "retry":
            err = ev.get("error") or {}
            kind = str(err.get("type") or "")
            msg = str(err.get("message") or "")
            ra_ms = err.get("retryAfterMs")
            retry_info = (kind, msg, ra_ms)
            if "free-limit" in kind or "Free usage limit" in msg:
                free_limit = msg or kind
        elif etype == "error":
            err = ev.get("error") or {}
            data = err.get("data") if isinstance(err.get("data"), dict) else {}
            kind = str(err.get("type") or "")
            msg = str(err.get("message") or data.get("message") or "")
            if "free-limit" in kind or "FreeUsageLimit" in msg or "Free usage limit" in msg:
                free_limit = msg or kind
            else:
                other_err = (kind + " " + msg).strip()[:160]
    if texts:
        return "AVAILABLE", texts[0][:80].replace("\n", " "), None
    if free_limit:
        return "EXHAUSTED", "FreeUsageLimitError", None
    if other_err:
        low = other_err.lower()
        if "rate-limit" in low or "overloaded" in low or "429" in low:
            return "RATE_LIMITED", other_err, None
        if "auth" in low or "expired" in low:
            return "AUTH_ERROR", other_err, None
        return "UNKNOWN", other_err, None
    if timed_out:
        if retry_info:
            kind, msg, ra_ms = retry_info
            retry = str(round(ra_ms / 1000.0)) if isinstance(ra_ms, (int, float)) else None
            detail = ("retrying: " + msg)[:120] if msg else "retrying"
            return "RATE_LIMITED", detail, retry
        return "TIMEOUT", "no answer in %gs" % timeout, None
    return "UNKNOWN", "no text event (rc=%s)" % p.returncode, None


# ------------------------------------------------------------------ kilocode probe

def _classify_kilo(status, headers, body):
    retry = headers.get("Retry-After") or headers.get("retry-after")
    text = body[:200].replace("\n", " ")
    try:
        parsed = json.loads(body)
        err = parsed.get("error") or {}
    except Exception:
        parsed, err = {}, {}
    code = str(err.get("code") or "")
    if status == 200:
        try:
            d = parsed
            ch = (d.get("choices") or [{}])[0]
            msg = ch.get("message") or {}
            content = (msg.get("content") or "").strip()
            if content:
                return "AVAILABLE", content[:60].replace("\n", " "), retry
            if ch.get("finish_reason") == "length":
                return "EMPTY", "no text in token budget", retry
            return "UNKNOWN", "200 without content", retry
        except Exception:
            return "UNKNOWN", text, retry
    if status == 429:
        if "account_quota" in body or "Free model usage limit" in body:
            return "RATE_LIMITED", "account free quota: " + text, retry
        return "RATE_LIMITED", text, retry
    if status == 401:
        if "PAID_MODEL_AUTH_REQUIRED" in code or "paid_model_auth_required" in body:
            return "NEEDS_LOGIN", "needs Kilo login", retry
        if "INVALID_TOKEN" in code or "authentication" in body.lower():
            return "AUTH_ERROR", "key rejected (INVALID_TOKEN)", retry
        return "NEEDS_LOGIN", text, retry
    if status == 402:
        return "NEEDS_LOGIN", "credits/usage limit: " + text, retry
    if status == 400:
        return "UNSUPPORTED", text, retry
    return "UNKNOWN", "HTTP %s %s" % (status, text), retry


def probe_kilo(model_id: str, key: str, timeout=DEFAULT_TIMEOUT):
    if not key:
        return "AUTH_ERROR", "KILOCODE_API_KEY is not set", None
    body = {"model": model_id,
            "messages": [{"role": "user", "content": PROBE_PROMPT}],
            "max_tokens": PROBE_MAX_TOKENS}
    try:
        status, headers, text = _post_json(KILO_CHAT, {"x-api-key": key}, body, timeout)
        kind, detail, retry = _classify_kilo(status, headers, text)
        # A reasoning model can eat the token budget and return finish_reason=length
        # with empty text; retry once with a larger budget before calling it EMPTY.
        if kind == "EMPTY":
            body["max_tokens"] = RETRY_MAX_TOKENS
            status, headers, text = _post_json(KILO_CHAT, {"x-api-key": key}, body, timeout)
            kind, detail, retry = _classify_kilo(status, headers, text)
        return kind, detail, retry
    except Exception as exc:
        kind = "TIMEOUT" if "timed out" in str(exc).lower() else "UNKNOWN"
        return kind, str(exc)[:200], None


def _fmt_retry(retry):
    if not retry:
        return ""
    try:
        secs = int(float(retry))
    except ValueError:
        return "retry-after=%s" % retry
    if secs >= 90:
        return "retry-after~%dm" % max(1, round(secs / 60))
    return "retry-after~%ds" % secs


# ------------------------------------------------------------------ runners

def cmd_list(provider, timeout):
    result = {"opencode": [], "kilocode": []}
    if provider in ("opencode", "all"):
        try:
            result["opencode"] = list_opencode(timeout)
        except Exception as exc:
            print("opencode list failed: %s" % exc)
    if provider in ("kilocode", "all"):
        try:
            result["kilocode"] = list_kilocode(timeout)
        except Exception as exc:
            print("kilocode /models failed: %s" % exc)
    return result


def _wait_cooldown(seconds):
    """Show a live cooldown bar so a long wait does not look like a hang."""
    if seconds <= 0:
        return
    if not sys.stdout.isatty():
        print("  (cooldown %gs)" % seconds, flush=True)
        time.sleep(seconds)
        return
    t0 = time.time()
    width = 20
    while True:
        left = seconds - (time.time() - t0)
        if left <= 0:
            break
        done = int((seconds - left) / seconds * width)
        bar = "#" * done + "-" * (width - done)
        sys.stdout.write("\r  waiting [%s] %4.1fs " % (bar, max(0.0, left)))
        sys.stdout.flush()
        time.sleep(0.2)
    sys.stdout.write("\r" + " " * 44 + "\r")
    sys.stdout.flush()


def _probe_line(i, n, mid, timeout, fn):
    """Run one probe with a visible 'probing' line (TTY: overwritten on result)."""
    label = "  [%d/%d] %-46s" % (i + 1, n, mid)
    if sys.stdout.isatty():
        sys.stdout.write(label + " probing (<=%gs)..." % timeout)
        sys.stdout.flush()
        try:
            res = fn()
        except Exception as exc:
            res = ("UNKNOWN", str(exc)[:160], None)
        sys.stdout.write("\r" + " " * 84 + "\r")
        sys.stdout.flush()
        return res
    print(label + " probing (<=%gs)..." % timeout, flush=True)
    return fn()


def cmd_probe(provider, cooldown, timeout):
    rows = []
    for prov in (["opencode", "kilocode"] if provider == "all" else [provider]):
        try:
            models = list_opencode(timeout) if prov == "opencode" else list_kilocode(timeout)
        except Exception as exc:
            print("%s list failed: %s" % (prov, exc))
            continue
        print("\n== %s free models (%d) ==" % (prov, len(models)))
        if prov == "kilocode":
            if not os.environ.get("KILOCODE_API_KEY"):
                print("  [!] KILOCODE_API_KEY is not set -- probes will report AUTH_ERROR.")
            else:
                print("  (API-key gateway path; the Kilo Code app account can still")
                print("   show 'Free model usage limit reached' when its free quota is spent)")
        key = os.environ.get("KILOCODE_API_KEY", "")
        n = len(models)
        for i, m in enumerate(models):
            if i > 0 and cooldown > 0:
                _wait_cooldown(cooldown)
            if prov == "opencode":
                fn = lambda mid=m["id"]: probe_opencode(mid, timeout)
            else:
                fn = lambda mid=m["id"]: probe_kilo(mid, key, timeout)
            status, detail, retry = _probe_line(i, n, m["id"], timeout, fn)
            rows.append({"provider": prov, "model": m["id"], "status": status,
                         "detail": detail, "retry": retry})
            tail = ("  " + _fmt_retry(retry)) if retry else ""
            msg = ("  [%d/%d] %-46s %-12s %s" % (i + 1, n, m["id"], status, detail[:60])).rstrip()
            print(msg + tail, flush=True)
    return rows


def cmd_find(provider, cooldown, timeout):
    """Probe free models with a cooldown; stop at the first that works."""
    order = ["opencode", "kilocode"] if provider == "all" else [provider]
    key = os.environ.get("KILOCODE_API_KEY", "")
    calls = 0
    for prov in order:
        try:
            models = list_opencode(timeout) if prov == "opencode" else list_kilocode(timeout)
        except Exception as exc:
            print("%s list failed: %s" % (prov, exc))
            continue
        n = len(models)
        print("\n== %s: looking for a working free model (%d candidates) ==" % (prov, n))
        for i, m in enumerate(models):
            if calls > 0 and cooldown > 0:
                _wait_cooldown(cooldown)
            calls += 1
            if prov == "opencode":
                fn = lambda mid=m["id"]: probe_opencode(mid, timeout)
            else:
                fn = lambda mid=m["id"]: probe_kilo(mid, key, timeout)
            status, detail, retry = _probe_line(i, n, m["id"], timeout, fn)
            tail = ("  " + _fmt_retry(retry)) if retry else ""
            msg = ("  [%d/%d] %-46s %-12s %s" % (i + 1, n, m["id"], status, detail[:60])).rstrip()
            print(msg + tail, flush=True)
            if status == "AVAILABLE":
                print("\n[OK] first working free model: %s/%s" % (prov, m["id"]))
                return {"provider": prov, "model": m["id"], "status": "AVAILABLE"}
    print("\n[none] no working free model found in this pass.")
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="free_models.py",
        description="Free model availability: OpenCode Zen and KiloCode")
    ap.add_argument("tool", nargs="?", default="all",
                    choices=["list", "probe", "find", "all"],
                    help="list = catalogue only; probe = call each; find = first working; all = all three")
    ap.add_argument("provider", nargs="?", default="all",
                    choices=["opencode", "kilocode", "all"])
    ap.add_argument("--cooldown", type=float, default=DEFAULT_COOLDOWN,
                    help="seconds between model calls (default 10)")
    ap.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT,
                    help="per-request timeout seconds (default %g)" % DEFAULT_TIMEOUT)
    ap.add_argument("--json", action="store_true", help="print JSON")
    if argv is None:
        argv = sys.argv[1:]
    a = ap.parse_args(argv)
    tool, provider = a.tool, a.provider
    if tool in ("opencode", "kilocode") and provider == "all":
        tool, provider = "all", tool

    out = {"tool": tool, "provider": provider}
    if tool in ("list", "all"):
        out["models"] = cmd_list(provider, a.timeout)
        if not a.json:
            for prov, models in out["models"].items():
                print("\n== %s free models (%d) ==" % (prov, len(models)))
                for m in models:
                    print("  %-46s %s" % (m["id"], m["name"]))
    if tool in ("probe", "all"):
        rows = cmd_probe(provider, a.cooldown, a.timeout)
        out["probes"] = rows
        if not a.json:
            avail = [r for r in rows if r["status"] == "AVAILABLE"]
            print("\n[summary] %d available of %d probed" % (len(avail), len(rows)))
            for r in avail:
                print("  AVAILABLE %s/%s" % (r["provider"], r["model"]))
    if tool in ("find", "all"):
        out["first_working"] = cmd_find(provider, a.cooldown, a.timeout)
    if a.json:
        print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
