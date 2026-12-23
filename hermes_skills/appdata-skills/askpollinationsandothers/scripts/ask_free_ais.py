#!/usr/bin/env python3
"""ask_free_ais — keyless second opinions: local Ollama, Pollinations, and a JSON record.

A failed source is recorded as blocked with its status code. A failed round is still a result.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/157.0 Safari/537.36"}
OLLAMA = "http://127.0.0.1:11434"


def _post(url, payload, headers=None, timeout=180):
    h = dict(UA)
    h["Content-Type"] = "application/json"
    h.update(headers or {})
    body = json.dumps(payload).encode()
    t0 = time.time()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=body, headers=h), timeout=timeout) as r:
            return r.status, round(time.time() - t0, 2), r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, round(time.time() - t0, 2), e.read().decode("utf-8", "replace")[:400]
    except Exception as e:  # noqa: BLE001 - a dead source is data, not a crash
        return "ERR", round(time.time() - t0, 2), f"{type(e).__name__}: {str(e)[:200]}"


def _get(url, timeout=120):
    t0 = time.time()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
            return r.status, round(time.time() - t0, 2), r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, round(time.time() - t0, 2), e.read().decode("utf-8", "replace")[:400]
    except Exception as e:  # noqa: BLE001
        return "ERR", round(time.time() - t0, 2), f"{type(e).__name__}: {str(e)[:200]}"


def ollama_models():
    st, _, body = _get(f"{OLLAMA}/api/tags", timeout=10)
    if st != 200:
        return []
    try:
        return [m["name"] for m in json.loads(body).get("models", [])]
    except Exception:  # noqa: BLE001
        return []


def ask_ollama(prompt, model, timeout=300):
    st, dt, body = _post(
        f"{OLLAMA}/api/generate",
        {"model": model, "prompt": prompt, "stream": False, "options": {"temperature": 0.4}},
        timeout=timeout,
    )
    if st != 200:
        return {"source": f"ollama:{model}", "status": st, "latency_s": dt, "body": body, "chars": 0}
    try:
        text = json.loads(body).get("response", "")
    except Exception:  # noqa: BLE001
        text = body
    return {"source": f"ollama:{model}", "status": 200, "latency_s": dt, "body": text.strip(), "chars": len(text.strip())}


def ask_pollinations(prompt):
    url = "https://text.pollinations.ai/" + urllib.parse.quote(prompt) + "?model=openai"
    st, dt, body = _get(url)
    if st != 200:
        st2, dt2, body2 = _post(
            "https://text.pollinations.ai/openai",
            {"model": "openai", "messages": [{"role": "user", "content": prompt}]},
            headers={"Referer": "https://hermes.local/"},
        )
        if st2 == 200:
            try:
                body2 = json.loads(body2)["choices"][0]["message"].get("content", "")
            except Exception:  # noqa: BLE001
                pass
            return {"source": "pollinations", "status": 200, "latency_s": dt2, "body": body2.strip(), "chars": len(body2.strip()), "note": "POST+Referer"}
        return {"source": "pollinations", "status": st, "latency_s": dt, "body": body, "chars": 0, "note": "credit-gated: short prompts only"}
    return {"source": "pollinations", "status": 200, "latency_s": dt, "body": body.strip(), "chars": len(body.strip())}


def ask_openai(base, model, prompt, key_env="", timeout=300, max_tokens=800):
    """Any OpenAI-compatible server: router :4000, vLLM :8000, Kilo :53401."""
    headers = {}
    if key_env:
        tok = os.environ.get(key_env, "")
        if not tok:
            return {"source": f"{base} {model}", "status": "no-key", "latency_s": 0, "body": f"{key_env} not set", "chars": 0}
        headers["Authorization"] = f"Bearer {tok}"
    st, dt, body = _post(
        base.rstrip("/") + "/chat/completions",
        {"model": model, "messages": [{"role": "user", "content": prompt}], "max_tokens": max_tokens},
        headers=headers,
        timeout=timeout,
    )
    if st != 200:
        return {"source": f"{base} {model}", "status": st, "latency_s": dt, "body": body, "chars": 0}
    try:
        msg = json.loads(body)["choices"][0]["message"]
        text = msg.get("content") or ""
        if not text.strip() and msg.get("reasoning"):
            # reasoning models can spend the whole budget thinking: content null is NOT an empty answer
            text = "[reasoning-only, raise max_tokens]\n" + (msg.get("reasoning") or "")
    except Exception:  # noqa: BLE001
        text = body
    return {"source": f"{base} {model}", "status": 200, "latency_s": dt, "body": text.strip(), "chars": len(text.strip())}


def pick_text_model(avail):
    """Never default to a vision, embedding or code-completion model: they answer a text prompt with
    0 chars and burn minutes (measured: qwen3-vl:2b returned 0 chars after 179.7s)."""
    bad = ("-vl", "vision", "embed", "bge", "nomic", "sqlcoder", "starcoder", "coder")
    good = ("qwen3:8b", "llama3.1:8b", "hermes3:8b", "gemma3:12b", "qwen2.5:14b", "mistral-nemo")
    for g in good:
        for m in avail:
            if m == g or m.startswith(g):
                return m
    for m in avail:
        if not any(b in m.lower() for b in bad):
            return m
    return avail[0] if avail else ""


def main():
    ap = argparse.ArgumentParser(description="Keyless second opinions: Ollama and Pollinations.")
    ap.add_argument("prompt")
    ap.add_argument("--models", default="", help="comma-separated Ollama models (default: first available)")
    ap.add_argument("--ollama-only", action="store_true")
    ap.add_argument("--pollinations", action="store_true", help="also try Pollinations (short prompts only)")
    ap.add_argument("--json", dest="json_path", default="")
    ap.add_argument("--openai", action="append", default=[],
                    help="BASE|MODEL[|KEYENV] for any OpenAI-compatible server; repeatable, e.g. "
                         "http://127.0.0.1:4000/v1|ULTRA_FREE_CLOUD_LARGE or "
                         "http://192.168.2.52:11434/v1|qwen3.5:35b-a3b")
    a = ap.parse_args()

    rows = []
    if a.models:
        wanted = [m.strip() for m in a.models.split(",") if m.strip()]
    else:
        avail = ollama_models()
        wanted = [pick_text_model(avail)] if avail else []
    if not wanted:
        print("no ollama models reachable at", OLLAMA, file=sys.stderr)
    for m in wanted:
        rows.append(ask_ollama(a.prompt, m))
    if a.pollinations:
        rows.append(ask_pollinations(a.prompt))
    for spec in a.openai:
        parts = spec.split("|")
        base, model = parts[0], parts[1]
        keyenv = parts[2] if len(parts) > 2 else ""
        rows.append(ask_openai(base, model, a.prompt, keyenv))

    for r in rows:
        head = f"--- {r['source']} [{r['status']}] {r['latency_s']}s {r.get('chars', 0)} chars"
        if r.get("note"):
            head += f" ({r['note']})"
        print(head)
        print((r["body"] or "").strip()[:1200])
        print()

    if a.json_path:
        payload = {
            "asked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "prompt": a.prompt,
            "results": rows,
        }
        with open(a.json_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=1)
        print(f"wrote {a.json_path}")

    if not any(r["status"] == 200 for r in rows):
        print("every source failed - record this round as blocked, do not retry blindly", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
