#!/usr/bin/env python3
"""pi model-health: quick provider/model status check, live probe, dead-model archive.

The pi agent keeps its model catalogue in ~/.pi/agent/models-store.json. Every
model row carries a `status` ("live" / "archived" / absent = never probed),
`enabled`, and an `archiveReason`. `pi --list-models` prints the catalogue
INCLUDING archived rows, so it is not a health check - this script reads the
status fields and probes the ones that matter.

Rules (the methodology):
  1. NEVER archive on 429 / rate-limit. Free tiers reset; a rate-limited model
     is sleeping, not dead. The store's own reason string proves the point:
     "... (401 auth / 402 insufficient balance / rate limited 0 quota)" lumps
     three outcomes together, and only the first two are permanent.
  2. Archive only on auth/balance failures: HTTP 401, 402, 403 (incl. 403
     "Key limit exceeded"). Those do not heal without the user rotating a key.
  3. A model with NO status field was never probed - probe it before judging.
  4. Keys live in the environment (names below), never in this file or output.
  5. FreeLLMAPI is a local router with a 740-entry catalogue whose ids churn
     daily. Do NOT import its catalogue into pi. Wire only the stable aliases
     (auto, auto:fast) through models.json - see the note printed by --freellm.

Usage:
  python pi_model_health.py                      # status summary (read-only)
  python pi_model_health.py --probe              # + one 1-token call per provider
  python pi_model_health.py --probe --archive-dead --apply
  python pi_model_health.py --freellm            # print the FreeLLMAPI wiring
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

STORE = Path.home() / ".pi" / "agent" / "models-store.json"

# Anything key-shaped in provider error text: masked fragments (****bc03), bearer
# values, and long tokens. The key's own value is redacted by exact match too.
_MASKED_KEY_RE = re.compile(r"\*{2,}[A-Za-z0-9]{2,}")
_LONG_TOKEN_RE = re.compile(r"\b(?=[A-Za-z0-9_-]*\d)(?=[A-Za-z0-9_-]*[A-Za-z])[A-Za-z0-9_-]{24,}\b")
_BEARER_RE = re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/-]{8,}")


def redact(text: str, secret: str | None = None) -> str:
    """Strip key-shaped fragments from provider error text before it is printed."""
    if not text:
        return text
    if secret:
        text = text.replace(secret, "<redacted>")
    text = _BEARER_RE.sub(r"\1<redacted>", text)
    text = _MASKED_KEY_RE.sub("<masked>", text)
    text = _LONG_TOKEN_RE.sub("<redacted>", text)
    return text


# provider -> environment variables that may hold its key (first non-empty wins)
KEY_ENV = {
    "deepseek": ["DEEPSEEK_API_KEY"],
    "mistral": ["MISTRAL_API_KEY", "MISTRA_API_KEY_FREE"],
    "kimi-coding": ["KIMI_API_KEY"],
    "nvidia": ["NVIDIA_API_KEY"],
    "openrouter": ["OPENROUTER_API_KEY"],
    "apinex": ["APINEX_API_KEY"],
    "subq": ["SUBQ_API_KEY"],
    "inception": ["INCEPTION_AI_KEY"],
}

# api shapes this script can probe with a plain OpenAI-style chat call
PROBEABLE_API = {"openai-completions"}

# HTTP codes that mean "dead until the user rotates a key" (rule 2)
PERMANENT_DEAD = {401, 402, 403}
# HTTP codes that mean "sleeping, do not archive" (rule 1)
TRANSIENT = {408, 425, 429, 500, 502, 503, 504}

# provider -> (balance URL, dotted path to remaining budget). Only providers
# that publish a balance are listed; the rest report "unknown", never "zero".
BUDGET = {
    "openrouter": ("https://openrouter.ai/api/v1/key", "data.effective_budget.remaining_usd"),
    "deepseek": ("https://api.deepseek.com/user/balance", "balance_infos.0.total_balance"),
}


def _dig(obj, dotted):
    for part in dotted.split("."):
        if isinstance(obj, list):
            obj = obj[int(part)]
        else:
            obj = obj.get(part)
        if obj is None:
            return None
    return obj


def budget_for(provider: str, key: str) -> tuple[str, str]:
    """Return (verdict, detail). verdict: OK / EMPTY / DEAD_KEY / UNKNOWN."""
    spec = BUDGET.get(provider)
    if not spec:
        return "UNKNOWN", "no published balance endpoint"
    url, dotted = spec
    req = urllib.request.Request(url, headers={
        "Authorization": "Bearer " + key,
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0",
    })
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            payload = json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        if exc.code in PERMANENT_DEAD:
            return "DEAD_KEY", f"http={exc.code}"
        return "UNKNOWN", f"http={exc.code}"
    except Exception as exc:  # noqa: BLE001
        return "UNKNOWN", f"{type(exc).__name__}: {exc}"
    remaining = _dig(payload, dotted)
    if remaining is None:
        return "UNKNOWN", "balance field missing"
    try:
        value = float(remaining)
    except (TypeError, ValueError):
        return "UNKNOWN", f"non-numeric balance {remaining!r}"
    if value <= 0:
        return "EMPTY", f"remaining {value:g}"
    return "OK", f"remaining {value:g}"



def load_store() -> dict:
    return json.loads(STORE.read_text(encoding="utf-8"))


def key_for(provider: str) -> tuple[str | None, str | None]:
    for name in KEY_ENV.get(provider, []):
        val = os.environ.get(name)
        if val:
            return name, val
    return None, None


def summary(data: dict) -> int:
    print(f"store: {STORE}")
    worst = 0
    for prov, pd in sorted(data.items()):
        models = pd.get("models", [])
        counts: dict[str, int] = {}
        for m in models:
            counts[m.get("status", "never-probed")] = counts.get(m.get("status", "never-probed"), 0) + 1
        env_name, _ = key_for(prov)
        key = f"key={env_name}" if env_name else "NO_KEY"
        dead = counts.get("archived", 0)
        live = counts.get("live", 0)
        never = counts.get("never-probed", 0)
        flag = ""
        if dead and not live:
            flag = "  <-- all archived"
            worst = max(worst, 1)
        elif never:
            flag = "  <-- never probed"
        print(f"{prov:14s} total={len(models):4d} live={live:3d} archived={dead:3d} "
              f"never={never:3d}  {key}{flag}")
    return worst


def pick_model(pd: dict) -> dict | None:
    """First chat model that is live-or-unprobed and probeable; else any probeable chat."""
    models = [m for m in pd.get("models", [])
              if m.get("type", "chat") == "chat" and m.get("api") in PROBEABLE_API]
    for m in models:
        if m.get("status") != "archived":
            return m
    return models[0] if models else None


def probe(provider: str, pd: dict, timeout: float = 20) -> tuple[str, int | None, str]:
    """Return (verdict, http_code, detail). Verdict in LIVE/DEAD/RATE_LIMITED/SKIP/ERROR."""
    env_name, key = key_for(provider)
    if not key:
        return "SKIP", None, "no key in env"
    m = pick_model(pd)
    if not m:
        apis = {x.get("api") for x in pd.get("models", [])}
        return "SKIP", None, f"no probeable chat model (apis={sorted(a for a in apis if a)})"
    url = m["baseUrl"].rstrip("/") + "/chat/completions"
    body = json.dumps({
        "model": m["id"],
        "messages": [{"role": "user", "content": "hi"}],
        "max_tokens": 1,
    }).encode()
    req = urllib.request.Request(url, data=body, headers={
        "Authorization": "Bearer " + key,
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0",
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            resp.read()
        return "LIVE", 200, f"key={env_name} model={m['id']}"
    except urllib.error.HTTPError as exc:
        code = exc.code
        snippet = ""
        try:
            snippet = exc.read(300).decode("utf-8", "replace").replace("\n", " ")[:160]
            snippet = redact(snippet, key)
        except Exception:  # noqa: BLE001
            pass
        if code in PERMANENT_DEAD:
            verdict = "DEAD"
        elif code in TRANSIENT:
            verdict = "RATE_LIMITED" if code == 429 else "ERROR"
        else:
            verdict = "ERROR"
        return verdict, code, f"key={env_name} model={m['id']} http={code} {snippet}"
    except Exception as exc:  # noqa: BLE001
        return "ERROR", None, redact(f"key={env_name} model={m['id']} {type(exc).__name__}: {exc}", key)


def archive_provider(pd: dict, reason: str) -> int:
    """Mark every model of a provider archived+disabled. Returns rows changed."""
    changed = 0
    for m in pd.get("models", []):
        if m.get("status") != "archived" or m.get("enabled"):
            m["status"] = "archived"
            m["enabled"] = False
            m["archiveReason"] = reason
            changed += 1
    return changed


def freellm_wiring() -> None:
    print("""FreeLLMAPI (:31415) wiring for pi - import the router, not its catalogue.

Its /v1/models lists ~740 ids that churn daily and a measured ~21% answer.
Importing them all means pi is full of dead pins. Instead add the stable
aliases once, in ~/.pi/agent/models.json:

{
  "providers": {
    "freellmapi": {
      "baseUrl": "http://127.0.0.1:31415/v1",
      "api": "openai-completions",
      "apiKey": "$FREEELLMAPI_UNIFIED_KEY",
      "models": [
        { "id": "auto",      "name": "FreeLLMAPI auto (active profile)" },
        { "id": "auto:fast", "name": "FreeLLMAPI auto:fast (speed-first)" }
      ]
    }
  }
}

Notes:
  - Keep ONLY router-level aliases. auto / auto:fast fail over across the whole
    chain; a pinned concrete id gets no failover and dies with its backend.
  - auto:fast is not listed in /v1/models but is a valid request value.
  - If pi ever needs giant context: auto:giant context (profile name is
    case- and space-sensitive).
  - Health of the router itself: GET /livez (no auth), GET /v1/models?execution_status=ready
    (with key). A 401 means the router is UP and the key is missing - not down.""")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--probe", action="store_true", help="live-probe one model per provider")
    ap.add_argument("--archive-dead", action="store_true", help="archive providers whose probe is DEAD (401/402/403)")
    ap.add_argument("--apply", action="store_true", help="write changes (default is a dry run)")
    ap.add_argument("--freellm", action="store_true", help="print the FreeLLMAPI wiring and exit")
    ap.add_argument("--provider", action="append", help="limit to these providers (repeatable)")
    args = ap.parse_args()

    if args.freellm:
        freellm_wiring()
        return 0
    if not STORE.is_file():
        print(f"ERROR: store not found: {STORE}", file=sys.stderr)
        return 1

    data = load_store()
    if args.provider:
        data = {k: v for k, v in data.items() if k in args.provider}

    summary(data)
    if not args.probe:
        return 0

    print("\n-- live probe (1 token per provider) --")
    verdicts: dict[str, tuple[str, int | None]] = {}
    for prov, pd in sorted(data.items()):
        verdict, code, detail = probe(prov, pd)
        verdicts[prov] = (verdict, code)
        print(f"{prov:14s} {verdict:12s} {detail}")

    print("\n-- budget (only where the provider publishes one) --")
    no_budget: dict[str, str] = {}
    for prov in sorted(data):
        env_name, key = key_for(prov)
        if not key:
            print(f"{prov:14s} UNKNOWN      no key in env")
            continue
        b_verdict, b_detail = budget_for(prov, key)
        print(f"{prov:14s} {b_verdict:12s} {b_detail}")
        if b_verdict == "EMPTY":
            no_budget[prov] = b_detail

    if not args.archive_dead:
        return 0

    reasons: dict[str, str] = {}
    for p, (_v, c) in verdicts.items():
        if _v == "DEAD":
            reasons[p] = f"live probe failed http={c} (auth/balance, permanent)"
    for p, detail in no_budget.items():
        reasons.setdefault(p, f"no budget remaining ({detail})")
        print(f"  {p}: no budget left ({detail}) - excluded even if the probe was ambiguous")

    print(f"\n-- archive-dead: {len(reasons)} provider(s) to archive --")
    if not reasons:
        print("nothing to archive")
        return 0
    for p, why in sorted(reasons.items()):
        print(f"  {p}: {why}")
    if not args.apply:
        print("\n[dry-run] re-run with --apply to write (a timestamped .bak is kept)")
        return 0

    stamp = time.strftime("%Y%m%d-%H%M%S")
    backup = STORE.with_name(f"{STORE.name}.bak-pihealth-{stamp}")
    shutil.copy2(STORE, backup)
    full = load_store()
    total = 0
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    for p, why in reasons.items():
        if p in full:
            total += archive_provider(full[p], f"pi_model_health: {why} {now}")
    tmp = STORE.with_suffix(".tmp")
    tmp.write_text(json.dumps(full, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, STORE)
    print(f"\narchived {total} model row(s); backup: {backup}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
