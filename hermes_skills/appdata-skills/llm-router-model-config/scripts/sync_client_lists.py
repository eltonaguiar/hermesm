#!/usr/bin/env python3
"""Regenerate IDE-agent model lists from what the local router actually serves.

Why: a hand-maintained picker list drifts the moment the proxy config changes
(another agent re-adds or retires an alias), and the consumer then sends an id
that no longer exists -> HTTP 400 `Invalid model name`. GET /v1/models is the
single source of truth; every consumer list is generated from it.

Handles both Kilo provider shapes:
  flat    provider.<name>        {options:{baseURL}, models:{}}
  nested  provider.<ns>.<name>   {options:{baseURL}, models:{}}

Usage:
  python sync_client_lists.py --proxy http://localhost:4000 \
      --kilo ~/.config/kilo/kilo.jsonc \
      --vscode ~/.vscode-server/data/User/chatLanguageModels.json

Prints ONE line per run only when something changed, so it is safe as a silent
cron job. Always exits 0; a missing file is skipped, not fatal.
"""
import argparse, json, os, re, sys, urllib.request


def served(proxy):
    with urllib.request.urlopen(f"{proxy}/v1/models", timeout=15) as r:
        return sorted(m["id"] for m in json.load(r)["data"])


def load_jsonc(path):
    s = open(path, encoding="utf-8").read()
    q = re.sub(r"/\*.*?\*/", "", s, flags=re.S)
    q = re.sub(r"(^|\s)//[^\n]*", "", q)
    return json.loads(q)


def provider_cfgs(d, port):
    """Yield (label, cfg) for every provider whose baseURL points at the proxy."""
    for name, cfg in (d.get("provider") or {}).items():
        if not isinstance(cfg, dict):
            continue
        cands = [(name, cfg)] if ("options" in cfg or "models" in cfg) else []
        for sub, sc in cfg.items():
            if isinstance(sc, dict) and ("options" in sc or "models" in sc):
                cands.append((f"{name}.{sub}", sc))
        for label, sub in cands:
            base = (sub.get("options") or {}).get("baseURL", "") or ""
            if f":{port}" in base:
                yield label, sub


def rewrite_models_block(text, label, ids, indent="      "):
    """Replace the `models` object belonging to the provider named by `label`."""
    anchor = label.split(".")[-1]
    i = text.find(f'"{anchor}"')
    if i < 0:
        return None
    j = text.find('"models"', i)
    if j < 0:
        return None
    k = text.find("{", j)
    depth, end = 0, None
    for n in range(k, len(text)):
        if text[n] == "{":
            depth += 1
        elif text[n] == "}":
            depth -= 1
            if depth == 0:
                end = n
                break
    if end is None:
        return None
    body = ",\n".join(
        f'{indent}  "{m}": {{\n'
        f'{indent}    "name": "{m}",\n'
        f'{indent}    "tool_call": true,\n'
        f'{indent}    "cost": {{ "input": 0, "output": 0 }},\n'
        f'{indent}    "limit": {{ "context": 131072, "output": 8192 }}\n'
        f'{indent}  }}' for m in ids)
    return text[:k] + "{\n" + body + "\n" + indent + "}" + text[end + 1:]


def sync_kilo(path, ids, port):
    try:
        d = load_jsonc(path)
    except FileNotFoundError:
        return []
    except Exception as e:
        return [f"WARN {path}: unparseable ({str(e)[:60]})"]
    original = open(path, encoding="utf-8").read()
    text, changed = original, []
    for label, sub in provider_cfgs(d, port):
        old = sorted((sub.get("models") or {}).keys())
        if old == ids:
            continue
        new_text = rewrite_models_block(text, label, ids)
        if new_text is None:
            changed.append(f"WARN {path}: no models block for {label}")
            continue
        text = new_text
        changed.append(f"kilo:{label} {len(old)}->{len(ids)}")
    if text != original:
        open(path + ".bak-sync", "w", encoding="utf-8").write(original)
        open(path, "w", encoding="utf-8").write(text)
    return changed


def sync_vscode(path, ids, port):
    try:
        d = json.load(open(path, encoding="utf-8"))
    except FileNotFoundError:
        return []
    groups = d if isinstance(d, list) else [d]
    changed = []
    for g in groups:
        ms = g.get("models") or []
        if not ms or f":{port}" not in str(ms[0].get("url", "")):
            continue
        old = sorted(m["id"] for m in ms)
        if old == ids:
            continue
        g["models"] = [dict(ms[0], id=m, name=m) for m in ids]
        changed.append(f"vscode:{g.get('name')} {len(old)}->{len(ids)}")
    if changed:
        json.dump(d, open(path + ".bak-sync", "w", encoding="utf-8"), indent=2)
        json.dump(d, open(path, "w", encoding="utf-8"), indent=2)
    return changed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--proxy", default="http://localhost:4000")
    ap.add_argument("--kilo", action="append", default=[])
    ap.add_argument("--vscode", action="append", default=[])
    a = ap.parse_args()
    ids = served(a.proxy)
    port = a.proxy.rsplit(":", 1)[-1]
    out = []
    for p in a.kilo:
        out += sync_kilo(os.path.expanduser(p), ids, port)
    for p in a.vscode:
        out += sync_vscode(os.path.expanduser(p), ids, port)
    real = [o for o in out if not o.startswith("WARN")]
    warns = [o for o in out if o.startswith("WARN")]
    if real:
        print("resynced " + ", ".join(real) + f" | now {len(ids)} models")
    for w in warns:
        print(w)
    return 0


if __name__ == "__main__":
    sys.exit(main())
