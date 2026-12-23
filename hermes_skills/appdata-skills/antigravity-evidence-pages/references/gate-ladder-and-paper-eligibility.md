# Per-asset-class gate ladder and paper-trading eligibility (verified 2026-12-10)

Sources: `tools/pbo_dsr_policy.py`, `config/hc_gate_params.json`, `docs/gate_thresholds.json`, `docs/action_status.json`, `docs/forward_progress.json`. Re-read the JSON before quoting — these are the values as of the date above.

## The three rungs (all 10 asset classes)

- **CANDIDATE** — DSR >= 0.95 at N=110 AND N=296 (from `pbo_dsr_policy.py`), PBO <= 0.05 from a validated CSCV artifact, non-overlapping trades N >= 200, and a per-class score floor. PBO requires `docs/pbo_cscv.json`; **no such matrix is retained estate-wide, so PBO is UNAVAILABLE and every strategy is capped at OBSERVE** — a 1-DSR is never accepted as PBO.
- **FORWARD / paper-trade eligible** — forward closed trades >= 5, a per-class minimum forward WR, and passing both T4 (ledger convention fit >= 80% within 25 bps) and T4T (tradeable fill reconciliation >= 80% within 25 bps). T4T currently FAILS at 29.51% of 67,317 priced rows (80 required): 154/196 engines fill at the close of the signal bar, which is non-executable. This is the hard blocker for any paper registration — fixing the emitter to next-bar-open fills is the unblocker.
- **PROVEN** — forward n >= 300, clustered t >= 3.0, PF >= 1.3, independent signal groups >= 3, regime permutation p < 0.05. NOTE the contract mismatch: the forward-tracker promotion logic (`alpha_engine/forward_observations.py` in the fte repo) requires n >= 100 & PF CI-LB > 1.0 (or IR >= 0.5), while the gate documents n >= 300 / PF >= 1.3 / t >= 3 — align or document before claiming anything can reach PROVEN.

## Per-class thresholds (score floor → min forward WR → round-trip cost bps → benchmark)

| Class | Score floor | Min fwd WR | Cost bps | Benchmark |
|---|---|---|---|---|
| BOND | 40 | 40% | 0.6144 | TLT |
| COMMODITY | 50 | 50% | 20.0 | GLD |
| CRYPTO | 55 | 60% | 40.0–52.0 | BTC-USD |
| EQUITY | 50 | 55% | 4.0124 | SPY |
| ETF | 50 | 45% | 6.7122 | SPY |
| FOREX | 50 | 45% (40% relaxed) | 7.533 | EURUSD=X |
| FUTURES | 40 | 35% | 20.0 (est) | ES=F |
| MEMECOIN | 55 | 60% | 40.0–52.0 | BTC-USD |
| OPTIONS | 50 | 55% | 26.0 | none (no B&H) |
| PENNY | 50 | 55% | 26.0 | IWC |

Cash hurdle: T-bill 4.32% — net excess must clear it with a 95% CI excluding zero.

## Paper-trading eligibility verdict

No pick registered today survives 90 days of paper shadowing under current rules: T4T fill gate fails (29.51% vs 80%) AND PBO is UNAVAILABLE. Both are infrastructure blockers, not threshold arguments. A proposed pick set is pre-registration (status PROPOSED) only, never a PROVEN claim, and must carry benchmark legs, documented costs, and forward-shadow-only language.

## Gate/paper-registration blockers to fix (in order)
1. Emitter fill remint to next-bar open (clears T4T — PR in the fte repo).
2. Restore/regenerate `docs/pbo_cscv.json` (clears PBO unavailable).
3. Point-in-time delisting-aware universe (Gate-1 GREEN) before re-testing anything — the programme itself documents every historical number is survivor-conditioned.
4. Reorder forward-tracker gates so forward_start runs before the regression gate (regression-before-forward_start is what blocks FORWARD registration).
5. Align PROVEN thresholds (contract vs gate).
