#!/usr/bin/env python3
"""Exit-geometry and statistical-power probe for a bracket strategy. stdlib only.

Answers four questions that decide whether a bracket result means anything:
  1. Is the bracket reachable inside the holding period?
  2. What fraction of trades can possibly end at the take-profit?
  3. What win-rate edge must the ENTRY supply to make it pay?
  4. Does the observed exit mix match the geometry (binomial), or is the
     driftless assumption itself violated?

Plus required_n for a measured per-trade effect, which is the number that
replaces a fixed 'n >= 100' promotion gate.

The identity this rests on: for a driftless walk p_TP = sl/(tp+sl), so
    E[R] = p_TP*(tp/sl) - p_SL = 0   for EVERY bracket.
Run with --verify-identity to confirm it numerically before trusting output.

Usage
    python bracket_geometry.py --price 59700 --atr 426 --hold-bars 1 \
        --tp-atr 0.9 --sl-atr 0.55 --cost-bps 26
    python bracket_geometry.py --price 100 --atr 1 --hold-bars 30 \
        --tp-atr 1 --sl-atr 1 --exit-mix 0/27
    python bracket_geometry.py --required-n --mean-bps -31.68 --sd-bps 19.56
    python bracket_geometry.py --verify-identity
"""
from __future__ import annotations

import argparse
import math

Z2 = (1.959964 + 0.841621) ** 2          # (z_a + z_b)^2 at alpha=.05, power=.80 -> 7.849
MIN_TOUCH = 0.50
MIN_TP_EXIT = 0.20


def phi(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def evaluate(price, atr, tp_atr, sl_atr, hold_bars, cost_bps=26.0):
    """Judge a bracket before it is opened. atr is per-bar true range in PRICE units."""
    if price <= 0 or atr <= 0 or hold_bars < 1:
        raise ValueError("price, atr and hold_bars must be positive")

    tp_dist, sl_dist = tp_atr * atr, sl_atr * atr
    ratio = tp_atr / sl_atr
    horizon_sd = atr * math.sqrt(hold_bars)      # already price units: do NOT multiply by price

    def p_touch(d):
        z = d / horizon_sd
        return min(1.0, 2.0 * (1.0 - phi(z))) if z > 0 else 1.0

    p_any = 1.0 - (1.0 - p_touch(tp_dist)) * (1.0 - p_touch(sl_dist))
    p_tp_first = sl_dist / (tp_dist + sl_dist)   # exact for a driftless walk
    p_tp_exit = p_tp_first * p_any
    p_timeout = 1.0 - p_any

    cost = cost_bps / 1e4
    required_wr = (1.0 + cost) / (1.0 + ratio)
    required_edge_pp = (required_wr - p_tp_first) * 100.0
    # expectancy at geometry collapses to -p_any*cost; stated explicitly so a caller sees it
    exp_net = (p_tp_exit * ratio - (p_any - p_tp_exit)) - p_any * cost

    fails = []
    if p_any < MIN_TOUCH:
        fails.append(f"unreachable: {p_any:.0%} chance of touching either barrier "
                     f"(barriers {tp_dist/price*1e4:.0f}/{sl_dist/price*1e4:.0f} bps, "
                     f"expected travel {horizon_sd/price*1e4:.0f} bps over {hold_bars} bars)")
    if p_tp_exit < MIN_TP_EXIT:
        fails.append(f"unbalanced: TP is first only {p_tp_first:.0%} of the time, "
                     f"P(TP exit)={p_tp_exit:.1%}")
    if exp_net <= 0:
        fails.append(f"negative-EV at geometry: {exp_net:+.4f}R after {cost_bps:g} bps. "
                     f"The entry must beat {p_tp_first:.1%} by {required_edge_pp:+.2f}pp to pay")

    return {
        "price": price, "atr": atr, "hold_bars": hold_bars,
        "tp_bps": round(tp_dist / price * 1e4, 1), "sl_bps": round(sl_dist / price * 1e4, 1),
        "expected_travel_bps": round(horizon_sd / price * 1e4, 1),
        "p_touch_any": round(p_any, 4), "p_tp_exit": round(p_tp_exit, 4),
        "p_timeout": round(p_timeout, 4),
        "required_win_rate": round(required_wr, 4),
        "geometry_win_rate": round(p_tp_first, 4),
        "required_edge_pp": round(required_edge_pp, 2),
        "exp_net_at_geometry_r": round(exp_net, 4),
        "ok": not fails, "reasons": fails,
    }


def required_n(mean_bps: float, sd_bps: float) -> int | None:
    """Trades needed to detect this per-trade mean at 80% power, two-sided alpha .05."""
    if not mean_bps or sd_bps <= 0:
        return None
    n = Z2 * (sd_bps / abs(mean_bps)) ** 2
    return int(math.ceil(n)) if n < 1e12 else None


def edge_for_target(target_bps, tp_bps, sl_bps, cost_bps=26.0):
    """Win rate and win-rate edge over geometry needed to net target_bps per trade."""
    p_needed = (target_bps + sl_bps + cost_bps / 1e4 * (tp_bps + sl_bps)) / (tp_bps + sl_bps)
    geo = sl_bps / (tp_bps + sl_bps)
    return {"target_bps": target_bps, "win_rate_needed": round(p_needed, 4),
            "geometry_win_rate": round(geo, 4),
            "edge_pp": round((p_needed - geo) * 100, 2)}


def exit_mix_test(predicted_p_tp, n_tp, n_total):
    """Two-sided exact binomial: is the observed TP count consistent with the geometry?"""
    from math import comb
    if n_total <= 0:
        raise ValueError("n_total must be positive")
    p = min(1 - 1e-9, max(1e-9, predicted_p_tp))
    probs = [comb(n_total, k) * p ** k * (1 - p) ** (n_total - k) for k in range(n_total + 1)]
    obs = probs[n_tp]
    pval = sum(pr for pr in probs if pr <= obs + 1e-15)
    return {
        "predicted_p_tp": round(predicted_p_tp, 4),
        "expected_tp_count": round(predicted_p_tp * n_total, 2),
        "observed_tp_count": n_tp, "n_total": n_total,
        "p_value_two_sided": round(pval, 8),
        "verdict": ("CONSISTENT with the bracket geometry" if pval > 0.05 else
                    "INCONSISTENT - driftless assumption violated; the DIRECTION is wrong, "
                    "not the bracket"),
    }


def verify_identity() -> bool:
    """Gross EV must be 0 for every bracket on a driftless walk."""
    worst = 0.0
    for tp in (0.5, 1.0, 2.0, 3.0):
        for sl in (0.5, 1.0, 2.0, 3.0):
            v = evaluate(100.0, 1.0, tp, sl, 50, cost_bps=0.0)
            gross = v["p_tp_exit"] * (tp / sl) - (v["p_touch_any"] - v["p_tp_exit"])
            worst = max(worst, abs(gross))
            print(f"  tp{tp:<4g} sl{sl:<4g} p_tp={v['p_tp_exit']:.4f} gross_EV={gross:+.6f}R")
    print(f"\nworst |gross EV| = {worst:.6f}  -> {'IDENTITY HOLDS' if worst < 0.02 else 'FAILS'}")
    return worst < 0.02


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--price", type=float)
    ap.add_argument("--atr", type=float)
    ap.add_argument("--hold-bars", type=int, default=1)
    ap.add_argument("--tp-atr", type=float, default=2.0)
    ap.add_argument("--sl-atr", type=float, default=1.0)
    ap.add_argument("--cost-bps", type=float, default=26.0)
    ap.add_argument("--exit-mix", help="observed_tp/total, e.g. 0/27")
    ap.add_argument("--required-n", action="store_true")
    ap.add_argument("--mean-bps", type=float)
    ap.add_argument("--sd-bps", type=float)
    ap.add_argument("--verify-identity", action="store_true")
    a = ap.parse_args()

    if a.verify_identity:
        return 0 if verify_identity() else 1

    if a.required_n:
        if a.mean_bps is None or a.sd_bps is None:
            ap.error("--required-n needs --mean-bps and --sd-bps")
        n = required_n(a.mean_bps, a.sd_bps)
        print(f"mean {a.mean_bps:+.2f} bps, sd {a.sd_bps:.2f} bps")
        print(f"required n at 80% power: {n if n else 'unreachable'}")
        return 0

    if a.price is None or a.atr is None:
        ap.error("need --price and --atr (or --required-n / --verify-identity)")

    v = evaluate(a.price, a.atr, a.tp_atr, a.sl_atr, a.hold_bars, a.cost_bps)
    for k, val in v.items():
        print(f"  {k}: {val}")

    print("\n  edge required for a useful result on this bracket:")
    for target in (0, 5, 10, 20):
        e = edge_for_target(target, v["tp_bps"], v["sl_bps"], a.cost_bps)
        print(f"    {target:>3} bps -> win rate {e['win_rate_needed']:.2%} "
              f"({e['edge_pp']:+.2f}pp over geometry)")

    if a.exit_mix:
        try:
            n_tp, n_tot = (int(x) for x in a.exit_mix.split("/"))
        except ValueError:
            ap.error("--exit-mix must look like 0/27")
        print()
        for k, val in exit_mix_test(v["p_tp_exit"], n_tp, n_tot).items():
            print(f"  {k}: {val}")

    return 0 if v["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
