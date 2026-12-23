#!/usr/bin/env python3
"""Anchor-parity guard for strategies_hub.json.

Verifies that a hub's stored benchmark stamps match what the FIXED origin/main
generator produces for the four anchor rows, given the FULL-history SPY cache.
Exits non-zero (fails CI) when the hub carries stale/deflated stamps (the A6
regression signature).

Usage:
    python3 verify_anchor_parity.py [path_to_strategies_hub.json]
       (default: docs/strategies_hub.json in the review repo CWD)

IMPORTANT (the ROOT pitfall): the generator resolves `ROOT` from
`__file__` (dirname(dirname(abspath(__file__)))). If this script loads the
generator from a tempfile, ROOT points at the temp dir, the full-history SPY
cache (data/cache/hub_scan/SPY_1d.csv) is missed, and `spy_series()` silently
falls back to yfinance (2016+, ~10y) — which DEFLATES long-window benchmark
stamps and makes stale hubs PASS. The generator is therefore staged INSIDE the
fte repo tree (tools/_verify_anchor_gen.py) so ROOT resolves to the repo and
the full cache loads.
"""
import json
import os
import subprocess
import sys

EXPECTED = {
    "HERMES-N07": (8.6, "LAGS_BENCHMARK"),
    "PC-09": (11.9, "LAGS_BENCHMARK"),
    "BOND_TLT_TREND": (8.7, "LAGS_BENCHMARK"),
    "ETF-SWEEP-1": (9.0, "BEATS_BENCHMARK"),
}

FTE_REPO = r"C:\Users\zerou\fte_repo"
GIT = r"C:\Program Files\Git\cmd\git.exe"


def load_fixed_generator():
    """Import origin/main's fixed strategy_hub.py as a module, staged in-tree."""
    src = subprocess.run(
        [GIT, "show", "origin/main:tools/strategy_hub.py"],
        cwd=FTE_REPO, capture_output=True, text=True,
    ).stdout
    stage = os.path.join(FTE_REPO, "tools", "_verify_anchor_gen.py")
    with open(stage, "w", encoding="utf-8") as f:
        f.write(src)
    import importlib.util
    sys.path.insert(0, FTE_REPO)
    sys.path.insert(0, os.path.join(FTE_REPO, "tools"))
    spec = importlib.util.spec_from_file_location("_verify_anchor_gen", stage)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod, stage


def main():
    hub_path = sys.argv[1] if len(sys.argv) > 1 else "docs/strategies_hub.json"
    hub = json.load(open(hub_path, encoding="utf-8"))
    rows = {s.get("id"): s for s in hub.get("strategies", [])}

    mod, stage = load_fixed_generator()
    try:
        old_cwd = os.getcwd()
        os.chdir(FTE_REPO)  # so full SPY cache resolves under ROOT
        failures = []
        for aid, (exp_bench, exp_verdict) in EXPECTED.items():
            s = rows.get(aid)
            if not s:
                failures.append((aid, "MISSING ROW", ""))
                continue
            live = mod.benchmark_vs_spy(s)
            bench = live.get("bench_ann_pct")
            verdict = live.get("verdict")
            stored = (s.get("benchmark") or {}).get("bench_ann_pct")
            stored_v = (s.get("benchmark") or {}).get("verdict")
            if abs((stored or 0) - bench) > 0.15 or stored_v != verdict:
                failures.append((aid, f"stored {stored} {stored_v}",
                                f"canonical {bench:.2f} {verdict}"))
        os.chdir(old_cwd)
    finally:
        if os.path.exists(stage):
            os.unlink(stage)

    if failures:
        print("ANCHOR PARITY FAIL:")
        for aid, stored, canon in failures:
            print(f"  {aid}: {stored} != {canon}")
        sys.exit(1)
    print("ANCHOR PARITY PASS: all 4 anchors match fixed-generator recompute.")
    sys.exit(0)


if __name__ == "__main__":
    main()
