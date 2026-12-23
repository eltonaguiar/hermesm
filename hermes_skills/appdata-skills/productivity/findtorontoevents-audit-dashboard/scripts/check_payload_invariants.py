#!/usr/bin/env python3
"""Check the /audit payload for numbers that contradict each other inside the same file.

Why this exists
---------------
The payload publishes the same quantity on several surfaces. Measured on one 28,950,071-byte
payload: summary.total_active_picks 16 vs sum(by_asset_class[*].active) 218; closed counts
15,808 / 8,917 / 3,500 / 5,511 across four fields; and per class by_asset_class.closed vs the row
count in recent_closed (ETF 3 vs 593, EQUITY 10 vs 801, BOND 1 vs 36 - and CRYPTO the other way at
5,440 vs 1,896). Every one of those figures is rendered somewhere on the page.

This tool does not decide which population is right; it reports every place the payload disagrees
with itself, so the disagreement is a known quantity instead of a discovery. HARD = two counts of
the same thing (fails). SOFT = population differences between surfaces (reported, exit 0), because
which population is canonical is the generator's decision.

Usage
    python3 check_payload_invariants.py --payload dashboard_data.json
    python3 check_payload_invariants.py --payload p.json --json
    python3 check_payload_invariants.py --self-test
"""
import argparse, json, sys


def check(payload):
    """Return (hard, soft): lists of (name, detail)."""
    hard, soft = [], []
    summary = payload.get("summary") or {}
    picks = payload.get("picks") or {}
    perf = payload.get("performance") or {}
    bac = perf.get("by_asset_class") or {}

    total_active = summary.get("total_active_picks")
    active_rows = len(picks.get("active") or [])
    if total_active is not None and total_active != active_rows:
        hard.append(("summary.vs.picks.active",
                     f"summary.total_active_picks={total_active} but len(picks.active)={active_rows}"))

    raw_total = summary.get("total_active_raw_picks")
    raw_rows = len(picks.get("active_raw") or [])
    if raw_total is not None and raw_total != raw_rows:
        hard.append(("summary.vs.picks.active_raw",
                     f"summary.total_active_raw_picks={raw_total} but len(picks.active_raw)={raw_rows}"))

    class_active = sum((v.get("active") or 0) for v in bac.values() if isinstance(v, dict))
    if bac and total_active is not None and class_active != total_active:
        hard.append(("by_asset_class.active vs summary",
                     f"sum(by_asset_class[*].active)={class_active} but summary.total_active_picks={total_active}"
                     f" (delta {class_active - total_active})"))

    closed_rows = len(picks.get("recent_closed") or [])
    valid_closed = summary.get("valid_closed_picks")
    if valid_closed is not None and closed_rows and closed_rows > valid_closed:
        hard.append(("recent_closed vs valid_closed_picks",
                     f"len(picks.recent_closed)={closed_rows} exceeds summary.valid_closed_picks={valid_closed}"))

    for cls, v in sorted(bac.items()):
        if not isinstance(v, dict):
            continue
        rows = [p for p in (picks.get("recent_closed") or []) if p.get("asset_class") == cls]
        n_rows, n_table = len(rows), v.get("closed")
        if n_rows and isinstance(n_table, int) and n_table != n_rows:
            ratio = n_rows / n_table if n_table else float("inf")
            soft.append((f"closed population: {cls}",
                         f"by_asset_class.closed={n_table} vs {n_rows} rows in recent_closed ({ratio:.1f}x)"))
        if isinstance(n_table, int) and isinstance(v.get("wins"), int) and isinstance(v.get("losses"), int):
            if v["wins"] + v["losses"] > n_table:
                hard.append((f"wins+losses vs closed: {cls}",
                             f"wins {v['wins']} + losses {v['losses']} > closed {n_table}"))
    return hard, soft


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--payload")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)

    if a.self_test:
        good = {"summary": {"total_active_picks": 2, "total_active_raw_picks": 3, "valid_closed_picks": 4},
                "picks": {"active": [{}, {}], "active_raw": [{}, {}, {}],
                          "recent_closed": [{"asset_class": "X"}, {"asset_class": "X"}]},
                "performance": {"by_asset_class": {"X": {"active": 2, "closed": 2, "wins": 1, "losses": 1}}}}
        h, s = check(good)
        if h:
            print("::error::self-test: a consistent payload failed: %r" % (h,)); return 1
        bad = json.loads(json.dumps(good))
        bad["performance"]["by_asset_class"]["X"]["active"] = 9
        h2, _ = check(bad)
        if not any("by_asset_class.active" in n for n, _ in h2):
            print("::error::self-test: a 2-vs-9 active mismatch was not flagged"); return 1
        bad2 = json.loads(json.dumps(good))
        bad2["picks"]["recent_closed"] = [{"asset_class": "X"}] * 50
        h3, s3 = check(bad2)
        if not any("closed population" in n for n, _ in s3):
            print("::error::self-test: a 2-vs-50 closed-population gap was not reported"); return 1
        print("self-test OK: consistent payload passes, active mismatch fails, population gap reported")
        return 0

    if not a.payload:
        print("::error::--payload is required (or --self-test)", file=sys.stderr); return 2
    with open(a.payload, encoding="utf-8") as fh:
        payload = json.load(fh)

    hard, soft = check(payload)
    if a.json:
        print(json.dumps({"hard": hard, "soft": soft}, indent=1))
    else:
        print("payload generated_at: %s" % (payload.get("generated_at"),))
        print("HARD violations: %d" % len(hard))
        for n, d in hard:
            print("  FAIL  %-34s %s" % (n, d))
        print("SOFT (population differences, generator's call): %d" % len(soft))
        for n, d in soft:
            print("  WARN  %-34s %s" % (n, d))
    if hard:
        print("\nFAILED: the payload contradicts itself in %d place(s)" % len(hard), file=sys.stderr)
        return 1
    print("\nOK: no hard self-contradictions")
    return 0


if __name__ == "__main__":
    sys.exit(main())
