#!/usr/bin/env python3
"""Portable anchor-stamp CI gate (run on GitHub ubuntu runners, hub-only).

Reads only docs/strategies_hub.json and compares the four canonical anchor rows'
stored benchmark stamps against fixed constants within 0.10 pp (verdict exact).
Exits non-zero on any mismatch, so wiring this into the Pages workflow fails the
deploy when a hub was regenerated against a deflated/short SPY series.

Canonical values (from origin/main's FIXED generator):
  HERMES-N07: 8.6 LAGS_BENCHMARK
  PC-09:      11.9 LAGS_BENCHMARK
  BOND_TLT_TREND: 8.7 LAGS_BENCHMARK
  ETF-SWEEP-1: 9.0 BEATS_BENCHMARK

Usage: python3 ci_anchor_gate.py docs/strategies_hub.json
"""
import json
import sys

CANONICAL = {
    "HERMES-N07":       {"bench": 8.6, "verdict": "LAGS_BENCHMARK"},
    "PC-09":            {"bench": 11.9, "verdict": "LAGS_BENCHMARK"},
    "BOND_TLT_TREND":   {"bench": 8.7, "verdict": "LAGS_BENCHMARK"},
    "ETF-SWEEP-1":      {"bench": 9.0, "verdict": "BEATS_BENCHMARK"},
}
TOLERANCE = 0.10  # percentage points


def main():
    hub_path = sys.argv[1] if len(sys.argv) > 1 else "docs/strategies_hub.json"
    try:
        with open(hub_path, encoding="utf-8") as f:
            hub = json.load(f)
    except FileNotFoundError:
        print(f"HUB FILE MISSING: {hub_path}", file=sys.stderr)
        sys.exit(1)

    strategies = hub.get("strategies", [])
    rows = {s.get("id"): s for s in strategies}
    failures = []

    for aid, spec in CANONICAL.items():
        row = rows.get(aid)
        if row is None:
            failures.append((aid, "MISSING_ROW", "", "", spec["bench"], spec["verdict"], ""))
            continue
        bm = row.get("benchmark") if isinstance(row.get("benchmark"), dict) else {}
        bench_stored = bm.get("bench_ann_pct")
        verdict_stored = bm.get("verdict")
        bench_ok = False
        try:
            bench_ok = abs(float(bench_stored) - spec["bench"]) <= TOLERANCE
        except (TypeError, ValueError):
            bench_ok = False
        verdict_ok = (verdict_stored == spec["verdict"])
        if not bench_ok or not verdict_ok:
            diff = ""
            try:
                diff = f"{abs(float(bench_stored) - spec['bench']):.2f}"
            except (TypeError, ValueError):
                pass
            failures.append((aid, "MISMATCH", str(bench_stored), str(verdict_stored),
                            spec["bench"], spec["verdict"], diff))

    hdr = f"{'Anchor':<18}{'Status':<12}{'Stored':<10}{'StoredV':<18}{'Expected':<10}{'ExpV':<18}{'Diffpp'}"
    print(hdr)
    print("-" * len(hdr))
    if failures:
        for f in failures:
            print(f"{f[0]:<18}{f[1]:<12}{f[2]:<10}{f[3]:<18}{f[4]:<10}{f[5]:<18}{f[6]}")
        print(f"ANCHOR STAMP FAILURES DETECTED ({len(failures)}/{len(CANONICAL)})")
        sys.exit(1)
    for aid, spec in CANONICAL.items():
        print(f"{aid:<18}{'OK':<12}{spec['bench']:<10}{spec['verdict']:<18}{spec['bench']:<10}{spec['verdict']:<18}0.00")
    print("All anchor stamps verified: OK")
    sys.exit(0)


if __name__ == "__main__":
    main()
