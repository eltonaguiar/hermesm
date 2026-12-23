#!/usr/bin/env python3
"""Portable budget ledger for a parallel model swarm.

Why: a swarm will happily fire N requests at one free key and burn the day's quota (or the card)
before any agent reports back. This enforces per-provider concurrency and daily caps, and tracks
per-model usage so you can see which model spent it.

Portability: uses an atomic lock file (os.open O_CREAT|O_EXCL), NOT fcntl, so it runs unchanged on
Windows, Linux and macOS.

CLI:
  python3 budget_ledger.py status
  python3 budget_ledger.py status ollama
  python3 budget_ledger.py reset
  python3 budget_ledger.py set ollama max_inflight=2 daily_calls=300 daily_tokens=500000
"""
from __future__ import annotations

import json
import os
import sys
import time
from contextlib import contextmanager
from datetime import date
from pathlib import Path

STATE = Path(os.environ.get("SWARM_STATE_DIR", Path(__file__).resolve().parent / "state"))
LEDGER = STATE / "budget_ledger.json"
LOCK = STATE / "budget.lock"
LOCK_STALE_S = 45
LOCK_WAIT_S = 120

DEFAULTS = {
    "ollama": {"max_inflight": 2, "daily_calls": 400, "daily_tokens": 600_000, "price_per_1k": 0.0},
    "openrouter": {"max_inflight": 1, "daily_calls": 40, "daily_tokens": 150_000, "price_per_1k": 0.0},
    "mistral": {"max_inflight": 1, "daily_calls": 40, "daily_tokens": 150_000, "price_per_1k": 0.0},
    "cerebras": {"max_inflight": 1, "daily_calls": 30, "daily_tokens": 150_000, "price_per_1k": 0.0},
    "deepseek": {"max_inflight": 2, "daily_calls": 200, "daily_tokens": 1_000_000, "price_per_1k": 0.00028},
}


def _ensure() -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    if not LEDGER.exists():
        LEDGER.write_text(json.dumps({"providers": {}}, indent=2), encoding="utf-8")


@contextmanager
def _locked(wait_s: int = LOCK_WAIT_S):
    _ensure()
    deadline = time.time() + wait_s
    fh = None
    while True:
        try:
            fd = os.open(str(LOCK), os.O_CREAT | os.O_EXCL | os.O_RDWR)
            fh = os.fdopen(fd, "w")
            fh.write(f"{os.getpid()} {time.time()}")
            fh.flush()
            break
        except FileExistsError:
            try:
                if time.time() - LOCK.stat().st_mtime > LOCK_STALE_S:
                    LOCK.unlink()
                    continue
            except FileNotFoundError:
                continue
            if time.time() > deadline:
                raise TimeoutError("budget lock wait timed out")
            time.sleep(0.15)
    try:
        yield
    finally:
        try:
            fh.close()
        finally:
            try:
                LOCK.unlink()
            except FileNotFoundError:
                pass


def _load() -> dict:
    try:
        return json.loads(LEDGER.read_text(encoding="utf-8"))
    except Exception:
        return {"providers": {}}


def _save(data: dict) -> None:
    tmp = LEDGER.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, LEDGER)


def _roll(entry: dict, provider: str) -> dict:
    today = date.today().isoformat()
    if entry.get("day") != today:
        entry.update(day=today, calls=0, tokens=0, cost_usd=0.0, models={})
    for k, v in DEFAULTS.get(provider, DEFAULTS["ollama"]).items():
        entry.setdefault(k, v)
    entry.setdefault("inflight", 0)
    entry.setdefault("models", {})
    return entry


def status(provider: str | None = None) -> dict:
    with _locked():
        data = _load()
        provs = data.setdefault("providers", {})
        if provider:
            provs[provider] = _roll(provs.setdefault(provider, {}), provider)
            _save(data)
            return provs[provider]
        for p in list(provs):
            provs[p] = _roll(provs[p], p)
        _save(data)
        return provs


def reset() -> None:
    with _locked():
        _save({"providers": {}})


def set_limits(provider: str, pairs: dict) -> dict:
    with _locked():
        data = _load()
        e = _roll(data.setdefault("providers", {}).setdefault(provider, {}), provider)
        for k, v in pairs.items():
            e[k] = int(v)
        _save(data)
        return e


@contextmanager
def acquire(provider: str, model: str = "", est_tokens: int = 4000, wait_s: int = 1800):
    """Block until a slot and quota exist, then reserve them."""
    deadline = time.time() + wait_s
    while True:
        with _locked():
            data = _load()
            e = _roll(data.setdefault("providers", {}).setdefault(provider, {}), provider)
            calls, tokens = e.get("calls", 0), e.get("tokens", 0)
            if calls + 1 > e.get("daily_calls", 10**9):
                _save(data)
                raise RuntimeError(f"BUDGET_EXHAUSTED provider={provider} calls={calls}/{e.get('daily_calls')}")
            if tokens + est_tokens > e.get("daily_tokens", 10**12):
                _save(data)
                raise RuntimeError(f"BUDGET_EXHAUSTED provider={provider} tokens={tokens}/{e.get('daily_tokens')}")
            if e.get("inflight", 0) < e.get("max_inflight", 1):
                e["inflight"] = e.get("inflight", 0) + 1
                e["calls"] = calls + 1
                m = e["models"].setdefault(model or "default", {"calls": 0, "tokens": 0})
                m["calls"] += 1
                _save(data)
                break
            _save(data)
        if time.time() > deadline:
            raise TimeoutError(f"BUDGET_TIMEOUT provider={provider}: no slot in {wait_s}s")
        time.sleep(1.0)
    try:
        yield
    finally:
        with _locked():
            data = _load()
            e = _roll(data.setdefault("providers", {}).setdefault(provider, {}), provider)
            e["inflight"] = max(0, e.get("inflight", 0) - 1)
            e["tokens"] = e.get("tokens", 0) + max(0, est_tokens)
            e["cost_usd"] = round(e.get("cost_usd", 0.0) + est_tokens / 1000 * e.get("price_per_1k", 0.0), 6)
            m = e["models"].setdefault(model or "default", {"calls": 0, "tokens": 0})
            m["tokens"] += max(0, est_tokens)
            _save(data)


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args or args[0] == "status":
        print(json.dumps(status(args[1] if len(args) > 1 else None), indent=2))
    elif args[0] == "reset":
        reset()
        print('{"reset": true}')
    elif args[0] == "set" and len(args) >= 3:
        pairs = {}
        for kv in args[2:]:
            k, _, v = kv.partition("=")
            pairs[k] = v
        print(json.dumps(set_limits(args[1], pairs), indent=2))
    else:
        print(__doc__)
