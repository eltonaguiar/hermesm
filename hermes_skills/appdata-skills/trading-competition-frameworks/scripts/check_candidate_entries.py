#!/usr/bin/env python3
"""Check candidate TCF entries against a TradingCompetitionFrameworks checkout.

Usage:
  python scripts/check_candidate_entries.py --repo C:/path/to/tcf-checkout --candidates candidates.json

candidates.json is a JSON list of entry objects; each must carry a "season" key
(OMS-1 / XM-1 / FUT-1) in addition to the normal entry fields.

Gates per candidate:
  1. schema/universe/bars  engine.validate_entry(e, universe=..., bars=...)
                             (engine.is_warning lines are notices, NOT errors)
  2. uniqueness              entry_id and engine.rule_hash(e) vs entries/<season>/**/*.json
  3. activation              engine.replay at 1x/2x class cost, signal-bar count,
                             mean/median/exits, excess over engine bh_pct
  4. mechanism novelty       existing count of (class, signal.type, side) and
                             (symbol, signal.type, side)

Reads only; writes nothing to the repo.
"""
import argparse
import collections
import glob
import json
import os
import sys


def load_repo(repo):
    repo = os.path.abspath(repo)
    if repo not in sys.path:
        sys.path.insert(0, repo)
    os.chdir(repo)  # scoring.load_scored_bars reads the relative "data" dir
    from harness import engine, scoring
    return engine, scoring


def existing_entries(entries_root="entries"):
    out = []
    for p in glob.glob(os.path.join(entries_root, "*", "**", "*.json"), recursive=True):
        p = p.replace("\\", "/")  # Windows glob returns backslashes
        try:
            e = json.load(open(p, encoding="utf-8"))
        except Exception:
            continue
        if isinstance(e, dict) and e.get("agent_id") and e.get("entry_id"):
            out.append((p, e))
    return out


def season_of(path):
    parts = path.split("/")
    for i, part in enumerate(parts):
        if part == "entries" and i + 1 < len(parts):
            return parts[i + 1]
    return parts[-3] if len(parts) >= 3 else "?"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--candidates", required=True)
    ap.add_argument("--entries-root", default="entries")
    args = ap.parse_args()

    engine, scoring = load_repo(args.repo)
    cands = json.load(open(args.candidates, encoding="utf-8"))
    ex = existing_entries(args.entries_root)

    entry_ids = collections.defaultdict(list)
    rule_hashes = collections.defaultdict(list)
    fam = collections.Counter()
    fam_sym = collections.Counter()
    for p, e in ex:
        season = season_of(p)
        sig = e.get("signal") if isinstance(e.get("signal"), dict) else {}
        stype = sig.get("type")
        entry_ids[e["entry_id"]].append(p)
        try:
            rule_hashes[(season, engine.rule_hash(e))].append((e.get("agent_id"), e.get("entry_id")))
        except Exception:
            pass
        fam[(season, e.get("asset_class"), stype, e.get("side"))] += 1
        fam_sym[(season, e.get("symbol"), stype, e.get("side"))] += 1

    print("existing entries: %d" % len(ex))
    bars_cache = {}
    for e in cands:
        season = e.get("season")
        if not season:
            print("\n## candidate without season key: %s" % e.get("entry_id"))
            continue
        if season not in bars_cache:
            bars_cache[season] = scoring.load_scored_bars("data", season)
        bars = bars_cache[season]
        with open("data/season-%s/SNAPSHOT_MANIFEST.json" % season, encoding="utf-8") as fh:
            universe = set(json.load(fh)["universe"])
        sym = e.get("symbol")
        b = bars.get(sym)
        sig = e.get("signal") if isinstance(e.get("signal"), dict) else {}

        print("\n## %s | %s | %s %s %s" % (season, e.get("entry_id"), sym, e.get("side"), json.dumps(sig)))
        errs = engine.validate_entry(e, universe=universe, bars=b)
        hard = [x for x in errs if not engine.is_warning(x)]
        warns = [x for x in errs if engine.is_warning(x)]
        print("  validate: %s" % ("PASS" if not hard else "FAIL " + json.dumps(hard)))
        for w in warns:
            print("  %s" % w)
        print("  entry_id collisions: %s" % (entry_ids.get(e.get("entry_id")) or "none"))
        try:
            print("  rule_hash collisions in season: %s" % (rule_hashes.get((season, engine.rule_hash(e))) or "none"))
        except Exception as exc:
            print("  rule_hash error: %s" % exc)
        print("  existing same family (class,type,side): %d | same symbol+type+side: %d" % (
            fam.get((season, e.get("asset_class"), sig.get("type"), e.get("side")), 0),
            fam_sym.get((season, sym, sig.get("type"), e.get("side")), 0)))
        if hard or b is None:
            continue
        try:
            fired = sum(1 for i in range(len(b)) if engine._signal_fires(sig, b, i, side=e.get("side")))
        except Exception as exc:
            fired = "ERR %s" % exc
        cost = scoring.cost_for(e["asset_class"])
        tr = engine.replay(e, b, 0, cost_bps=cost)
        tr2 = engine.replay(e, b, 0, cost_bps=2 * cost)
        if not tr:
            print("  fires: %s/%d bars | n=0 (NEVER FIRES)" % (fired, len(b)))
            continue
        nets = [t["net_pct"] for t in tr]
        bhs = [t["bh_pct"] for t in tr if t.get("bh_pct") is not None]
        exits = collections.Counter(t.get("exit_reason") for t in tr)
        mean = sum(nets) / len(nets)
        mean2 = sum(t["net_pct"] for t in tr2) / len(tr2)
        print("  fires: %s/%d bars | cost=%.3f bp | n=%d | mean=%.3f%% | median=%.3f%% | 2x mean=%.3f%% | exits=%s" % (
            fired, len(b), cost, len(tr), mean, sorted(nets)[len(nets) // 2], mean2, dict(exits)))
        if bhs:
            print("  passive hold mean=%.3f%% | excess=%.3f%%" % (sum(bhs) / len(bhs), mean - sum(bhs) / len(bhs)))
        print("  trades: %s" % [(t.get("entry_idx"), t.get("exit_idx"), round(t["net_pct"], 2), t.get("exit_reason")) for t in tr])


if __name__ == "__main__":
    main()
