# OOS-hunt acceptance gates (candidate review) — hermes standard

Definitive gate battery for deciding whether a backtested candidate may be considered
at all. Built/validated on the 2026-12-04 hunt; reuse verbatim for every future candidate.

## Class cost floors (bps round-trip)

| Class | bps RT | net-edge threshold (1.5x floor) |
|---|---|---|
| EQUITY / ETF / COMMODITY / BOND / FUTURES | 30 | 0.45% |
| CRYPTO / MEMECOIN | 40 | 0.60% |
| FOREX | 25 | 0.375% |

## accept_candidate(stats, cls) — PASS iff ALL:

1. **net_edge**: mean_net >= 1.5x class cost floor (table above).
2. **tail**: mean net % after dropping the top-5% trades remains > 0.
3. **is_coverage**: pre-2019 IS n >= 30. Zero pre-2019 trades => UNVERIFIABLE_IS
   (status UNVERIFIABLE if every other gate passes) — never "PASS" with no IS data.
4. **wr_skew**: CRYPTO/MEMECOIN WR >= 35% OR |skew| < 2; other classes WR >= 50% OR |skew| < 2.
5. **oos_n**: OOS n >= 30.

Rank survivors by OOS t-stat, then PF.

## Non-negotiable conventions

- Signals computed on CLOSED bars only; entries/exits at NEXT bar open. No same-bar fills.
- Net = gross − cost_bps_rt/10000 per round trip (per-class floor).
- Split: IS < 2019-01-01; OOS >= 2019-01-01. OOS n>=30 required for any promotion.
- BACKTEST evidence can never earn FORWARD/PROVEN status — it caps at CANDIDATE.

## Winner-variant discipline (how to fix a near-miss honestly)

- **Never lower the gate thresholds to make a variant pass.** The fix must be structural.
- **Distinguish coherent cluster from razor-edge fit.** A coherent fix preserves the same
  economic edge and tightens selection (e.g. weekly top-3 of 4 crypto names flips the
  tail from −0.019% to +0.067%: structural). A parameter tuned to just cross a boundary
  is overfitting.
- **State how many variants were tested.** Passers that survive across a family of
  siblings (same edge, different selection) are believable; a lone passer is not.
- **Canonical-window principle:** only a window with strong independent in-sample support
  (high IS n AND high IS t) plus OOS support is defensible standalone. Sibling seasonal
  windows with high OOS PF but OOS t ≈ 0.8–1.0 are thin cyclical luck — do not trade them.
- **Stop-loss / take-profit variants usually cut winners and drop net PF below 1.5 —
  rarely the fix.** Crypto tail failures respond to name-selection strength (top-K or a
  momentum floor, e.g. 90d momentum >= 10%), not to stops.
- **Decompose composite rules** (e.g. seasonality + trend overlay) into pure components;
  the component that breaks the gates (rare flips → tiny OOS n, WR collapse) identifies
  which piece to drop.

## Independent verifier rule (forward marks)

Before claiming a LIVE mark or entry price: spawn a leaf subagent to independently
recompute from the RAW cached CSVs — match recorded entry prices on the exact entry
date (within 0.5%), recompute unrealized % from last closes, check freshness (last bar
within 3 days) and no frozen/synthetic closes. Only after the verifier agrees do you
publish the dashboard or COMS mark.
