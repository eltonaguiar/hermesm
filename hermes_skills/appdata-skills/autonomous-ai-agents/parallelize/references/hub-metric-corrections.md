# Strategy Hub Metric Correction Patterns

Reference for the corrected metrics computation used in parallel-dispatch rounds.

---

## 1. True NAV Max Drawdown (replaces additive percentage-points)

**Bug:** The hub page's `computeDrawdown()` adds per-trade `net_pct` as percentage points (`equity += net_pct`), treating returns as additive rather than compounding.

**Fix:** Build the NAV equity curve chronologically from the trade ledger:

```python
nav = 100.0
peak = 100.0
max_dd = 0.0
for trade in sorted(trades, key=lambda t: t['entry_ts']):
    net = trade['net_pct']
    if not isinstance(net, (int, float)):
        continue
    nav *= (1 + net / 100.0)
    if nav > peak:
        peak = nav
    dd = (peak - nav) / peak * 100.0
    if dd > max_dd:
        max_dd = dd
```

**Result:** Additive DD overstates true NAV DD by ~42.9 pp average (71% of strategies). Worst: FU-01 additive 1,203 pp → NAV 99.5%.

**Implemented (2026-12-05) in `docs/strategy_hub/strategies_enhanced.html` `computeDrawdown()`:** NAV equity curve `nav *= (1+net_pct/100)`, `dd = (peak-nav)/peak*100`; ulcer and avg_dd derived from NAV drawdown percentages (old `avg_dd` was a misleading "simplified" points sum). Validation hand-check: 4-trade ledger `[-1.1545, 0.7768, 1.5588, 0.0281]` → maxDD = 1.1545% (matches the plan's expected 1.155). Real ETF-SWEEP-1 ledger n=765: additive 165.98 pp → NAV 86.09%.

---

## 2. Vintage-Equal-Weight Annualisation (replaces naive sequential compounding)

**Bug:** `benchmark_vs_spy()` and leaderboard `row_ann_pct` sequentially compound ALL trades (including overlapping legs) as if non-overlapping, producing massive overstatement (ETF-SWEEP-1: 71% → true 20.69%).

**Fix:** Group trades by entry month (vintage), compute equal-weight per-period returns, then annualise over actual span:

```python
from collections import defaultdict
import datetime

vintages = defaultdict(list)
for trade in trades:
    if trade.get('tier') != 'BACKTEST':
        continue
    ts = trade.get('entry_ts')
    net = trade.get('net_pct')
    if isinstance(net, (int, float)) and ts:
        vintages[str(ts)[:7]].append(net / 100.0)

if vintages:
    months = sorted(vintages)
    cum = 1.0
    for m in months:
        rp = sum(vintages[m]) / len(vintages[m])
        cum *= (1 + rp)
    try:
        d0 = datetime.date.fromisoformat(trades[0]['entry_ts'])
        d1 = datetime.date.fromisoformat(trades[-1]['entry_ts'])
        yrs = (d1 - d0).days / 365.25
    except Exception:
        yrs = max(1.0, len(months) / 12.0)
    ann_pct = (cum ** (1.0 / yrs) - 1.0) * 100.0 if yrs > 0 else 0.0
```

**Result:** Overstatement >2× for 45% of strategies, >10× for 11%. Worst: HERMES-CRYPTO-FUNDING-CARRY 119×, FX-05 117×.

**This method is NOT the final word — it still overstates whenever legs overlap.**
Vintage-equal-weight fixes *sequential* compounding but still credits every overlapping
cohort with the **full portfolio**, so a rule holding N legs at once is given its capital
N times over. Measured on the two strongest surviving rows: published excess of +12.1%/yr
and +10.7%/yr fell to +1.9%/yr and +1.1%/yr once re-derived on a daily capital-scaled NAV,
and both went **negative against their own benchmark** after charging the realistic cost
gap at their turnover. Published excess was overstated 6–10×, with ~6 concurrent legs
(max 9) on each row.

Before quoting any `ann_pct` or `excess_ann_pct` as an edge, re-derive it:

```
per trade:  accrue  net_pct / hold_days  into every day between entry and exit
per day:    r = sum(accrued) / count_of_legs_active_that_day
            nav *= (1 + r/100)
annualised = nav ** (1/years) - 1
true_excess = capital_scaled_ann - benchmark_ann          # ignore the stored excess field
cost_drag  = trades_per_year * gap_bp / 100               # gap_bp = realistic - recorded
```

Always report `avg_concurrent_legs` and `max_concurrent_legs` beside the number, and
treat `ann_method` as provenance only — a row stamped `vintage-portfolio-compounded` with
more than one concurrent leg is an overstatement until re-derived. Full audit funnel in
`trading-strategy-audit` → `references/capital-scaled-edge-audit.md`.

**Implemented (2026-12-05) in `tools/strategy_hub.py` `benchmark_vs_spy()`:** group legs by ENTRY DATE cohort (rebalance vintage), equal-weight mean per cohort, compound cohorts — identical to sequential product for non-overlapping ledgers; window starts at first `entry_ts` and ends at last `exit_ts` (was first exit, shifting the SPY clamp later than capital deployment). Returning dict gains `"ann_method": "vintage-portfolio-compounded (cohort mean, entry-date vintages)"` so rows carry provenance. ETF-SWEEP-1: 71% → 21.2% (SPY 5.9%), window 2005-06-30→2026-11-12 matching row.window.

---

## 3. Corrected Labels for Hub Page

| Current Label | Corrected Label |
|---|---|
| `Max DD` | `Max DD (NAV %)` |
| `ann` / `Annualised` | `ann (vintage-equal-weight)` |

---

## 4. Gate Checklist (used in c11 forward test)

Pre-registered gates from T1 runbook:
- Minimum trades ≥ 30
- Win rate > 52%
- Net return > 0 bps
- ≥3/5 pairs sign-consistent with backtest
- Max DD < 15%

---

## 5. E14 Timing Inversion Fix (exit_ab_paper.py)

**Bug:** Entry fill = first bar ≥ stamp within tolerance; exit = last bar ≤ stamp+horizon → for gaps (weekends/holidays) exit_ts < entry_ts → sign-flipped returns.

**Fix (4 edits):**
1. `tol_eff = min(class_tol, horizon_ms)` — cap counterfactual entry tolerance by horizon
2. Core `_time_exit()` returns `(pnl|None, reason|None)`; require `exit_idx >= entry_idx`; equal → skip as `SKIP_ZERO_TIME_EXIT_HOLD`
3. `daily_vol_pct`: exclude same-day midnight-stamped bar for intraday entries
4. Missing `closed_at` → explicit `skipped['missing_closed_at']`

---

## 6. KYT Reconciliation Guards (hub_prereg_forward.py)

**Guards added in `load_defs()`:**
1. **Hub status ladder:** Load `strategies_hub.json` → `id → status` map + `banned_strategies.json`. Refuse any test whose `strategy_id` (or `id`) has status `ELIMINATED` or is banned.
2. **Gate status validation:** `gate_status` must be a real hub ladder value (`CANDIDATE`, `ACCUMULATING`, `OBSERVE`, `BLOCKED_ON_DATA`, `GATE`, `RETIRED`, `ELIMINATED`); reject manifest-only inventions like `GATED_ELIMINATED`.
3. **Canonical definition-hash:** `sha256(json.dumps({family, params, universe, asset_class}, sort_keys=True))` — reject duplicate definitions under different numeric IDs.

**MTM/mark_date:** Already present in live path (`kyt_open_positions`, `forward_state` emit `mark`, `mark_date`, `unrealized_pct`). No code change needed; legacy `forward_progress.json` backfill only.

---

## 7. Eliminated Strategy Variation Hunting

For 79 ELIMINATED strategies, group by falsifier reason, design variants for top plausible ones, quick-test on yfinance 2y daily with 5bps cost:

- **KEEP variants** (clear t≥1.5 falsifier):
  - COMMODITY-GOLD-SILVER-Z60-MR V1_z60_1.5_30d (t=1.86, net 3565 bps)
  - GOLD_SILVER_RATIO_MR V5_original_gs_mr (t=1.51, net 4180 bps)
- **OBSERVE variants** (positive but t<1.5): COMMODITY_GOLD_TREND V2, VIX_HIGH_SHORT V5, ET-06 HYG V4, VRP_VIX_SHORT V4
- **DROP confirmed:** FOREX_CONNORS_RSI2, FOREX_EURUSD_TREND, HERMES-CRYPTO-ETHBTC-RATIO-MR, HERMES-ETF-MOM63-T3

---

## 8. Data Audit Categories (279 strategies)

| Issue Type | Count | Action |
|---|---|---|
| missing_raw | 188 | verify |
| backtest_only_no_paper | 135 | mark_suspect |
| missing_signal_ts | 105 | verify |
| missing_trades_key | 73 | backfill |
| duplicate_id | 69 | verify |
| missing_entry/exit_ts | 30 each | verify |
| empty_trades | 18 | backfill |
| asset_class_symbol_mismatch | 17 | verify |
| zero_pl_leaderboard | 6 | mark_suspect |
| zero_net_pct | 2 | mark_suspect |

Fix distribution: verify 444, mark_suspect 143, backfill 91, drop 0.

Action lists and per-source-file mapping are deterministic parent artifacts (see `docs/strategy_hub/reconcile/` in fte_repo); CSV-derived exact counts are authoritative over the nominal md counts.

---

## 12. Variant Submission Ingestion — Never Fabricate Trade Arrays

A strategy-record/v1 submission whose evidence carries only aggregate stats (n, t, net_bps) but no `trades[]` **must not be ingested as-is**: the hub regen drops it to n=0 → OBSERVE, and a claimed ACCUMULATING with no backing ledger is exactly the questionable-data class the audit exists to remove. If the sweep engine cannot be re-run to produce real trade arrays that reproduce the hunt's n/t, stage the submission with `evidence.trades_present: false` + a note saying trades are pending engine regen, and do NOT place it in `submissions/`. Attempts to regenerate from GLD/SLV ETFs or GC=F/SI=F futures with reconstructed params did NOT reproduce the hunt's n/t (engine params are not fully captured in the aggregate CSV) — ship nothing invented.

---

## 13. Verification of Child "Canonical/Pushed" Claims

When a child reports a file is canonical on main (e.g. a bench page), verify by fetching the RAW main artifact and grepping for the claimed content/IDs, not by the child's prose: `curl -s https://raw.githubusercontent.com/<owner>/<repo>/main/<path> | grep -oiE '<claimed-id|table-name>'`. Read-only fetch works unauthenticated for public repos; do this even when the child says it already checked.

## 9. Per-Class Prediction Template

| Class | Stance | Best Live Candidate | 5-Day Prediction | Falsifier |
|---|---|---|---|---|
| CRYPTO | CANDIDATE | R6_crypto_rp_mom_top3 (n=803 t=3.0) | BTC +2-3% | BTC < 12/04 close |
| EQUITY | CANDIDATE | HERMES-N01 vol_squeeze (n=841 t=5.4) | SPY to TP 749.01 | SPY < 734.94 |
| ETF | CANDIDATE | ETF-SWEEP-1 (n=765 t=5.61) | Top-3 basket +1-2% | Net negative 5d |
| BOND | NEUTRAL | CH-C3 (n=232 t=2.13) | HYG rally persists | HYG 5d negative |
| FOREX | NEGATIVE | HERMES-02 zscore fade (n=86 t=2.74) | EURUSD range bound | >1.5σ z-score |
| COMMODITY | CANDIDATE | HERMES-N03 (n=637 t=3.59) | NG>3.30, CL>86 | NG<3.00, CL<78 |
| FUTURES | CANDIDATE | HERMES-N04 (n=625 t=2.94) | NG donchian holds | NG<3.30 |
| PENNY | WEAK | PC-11 (n=293 t=3.2) | 0-2 signals | 0 entries or net neg |
| OPTIONS | NEUTRAL | VXX contango (n=136 t=2.11) | VXX -3-5% | VIX backwardation |
| MEMECOIN | FRAGILE | HERMES-N05 (n=125 t=2.18) | DOGE > 0.0505 stop | DOGE < 0.0505 |

Core finding: **Direction null across all classes** (M-108 0/26 pass; forward 53/60 +8.34bp t=.32 DSR=.417). Only magnitude/vol shows signal (HYG/SPY/VTI .73-.78, range R² .49).

**Tracker discipline (2026-12-05):** when standing up the tracker, fetch LIVE yfinance baselines (10/10) and verify them with an independent parent probe — they matched the child's fetch digit-for-digit. Live levels differ from the outlook doc's reference levels (SPY 728.08 live vs 739.63 signal entry; BTC $43.5K live vs ~94K mom line; DOGE 0.0436 vs 0.0577). Record BOTH and annotate the discrepancy in the tracker; the verification rubric uses live T0 baselines, and a falsifier already true at T0 (e.g. SPY < 734.94 stop) means that class is FALSIFIED immediately — report it, do not bury it.

---

## 10. Live Trade Eligibility Scan

- 259 backtest-only strategies; 40 have live prices via yfinance
- ~12 non-eliminated actionable (crypto/FX/futures 24h; equity/ETF/bond Monday 14:30Z)
- Data gaps: `BNBUSDT` 404 (use `BNB-USD`), composite universe strings passed as single symbols (`BTC-USD,ETH-USD,SOL-USD`), placeholder universes (`mega-cap stock list`, `penny_universe_59_syms`)

---

## 11. Git Cherry-Pick Workflow for Conflicted Rebase

When `git pull --rebase` hits massive conflicts:
```bash
git rebase --abort
git fetch origin main
git checkout -B clean-branch origin/main
git cherry-pick <commit1> <commit2> ...
git push origin clean-branch
```
Avoids the "both added" conflicts from divergent dirty working trees.

---

## 14. Measurement ORDER: dedupe → drop curated tiers → reprice from gross → then any statistic

Any t-stat, DSR, hit-rate or class verdict computed before this order is contaminated. Run it first,
and state the surviving row count beside every number.

**Step 1 — dedupe on the ECONOMIC key, not on trade_id or a dict hash.**
Key = `(symbol, side, entry_date, exit_date, entry_px, exit_px, gross_pct)`. Measured on a 69,629-row
ledger: 5,295 duplicates (7.60%), leaving 64,334. Effect — pooled mean 1.1984% → 1.0494%, pooled median
**+0.0007% → −0.0016%** (flips negative), win rate 50.10% → 49.68%, pooled t 25.32 → 21.39. Per strategy:
ETF-SWEEP-2 t 6.49 → **1.11** (n 753 → 140, i.e. 81% of its rows were copies), KYT-04 4.13 → 1.69,
ET-08 2.31 → 0.75; CM-05 and BD-03 were 100% duplicated and vanish. The strongest apparent edge in the
ledger was mostly copy-paste, so dedupe BEFORE choosing candidates, not after.

**Step 2 — drop curated illustration tiers.** Ledgers mix real observations with demo rows. Measured:
a `pivot` tier of 156 rows at a 100% win rate (+7.56% mean) and a `loss` tier of 90 rows at 0% (−6.09%).
They are illustrations of the UI, not results, and any aggregate including them inherits their bias.
Filter tiers explicitly and report the count dropped.

**Step 3 — reprice from `gross_pct`, never from `net_pct`.**
`net_pct` already embeds the ledger's own round-trip cost (median 6.0 bps). Subtracting a class cost from
it charges the trade twice. Measured effect: ETF median after cost ran **+0.0253 (gross-based, correct)
vs −0.0547 (net-based)**, which is enough to flip the class from clearing to failing — a published
"1 of 8 classes clear" headline came from exactly this error. Use
`repriced = gross_pct − class_cost_bps/100` and say which column the repricing started from.

**Step 4 — state the Sharpe UNIT before quoting a survivor count.**
Per-trade Sharpe (mean/sd within the block) and annualised (`× sqrt(trades_per_year)`) are the same
returns divided by a constant. On one CPCV run the survivor count went **0 → 36** purely by switching
unit against an unchanged 0.5 threshold. Annualising cannot create evidence: a fixed threshold means a
different thing in each unit, so a mixed comparison is a threshold artefact. Publish the unit and the
threshold together, and never answer "how many survived" without them.

**Step 5 — concentration gate before any class verdict.**
Report each symbol's share of rows AND share of net PnL. Measured: one symbol was 14.9% of clean rows but
**49.1% of total net PnL**; dropping it moved the pooled mean 1.02% → 0.64% and the median −0.002% →
−0.023%. Dropping the top five symbols moved the median the other way (+0.046%), because four of them were
futures contracts with slightly negative means. A class ranking can be stable while the headline PnL is
one series; say which of the two you are quoting.

**Step 6 — count the rows your class map could not classify.**
Prefix/ symbol-based class maps leave a tail. Measured: 21,956 rows had no mapped class and silently took
the default cost, which makes the per-class numbers a proxy rather than a measurement. Report the unmapped
count and the default applied; pooled and symbol-level numbers are unaffected.

**Step 7 — reconcile measures before calling a discrepancy an error.**
A peer or child quoting "median +0.43%" against your "+0.36%" may be reporting gross where you computed net.
Put gross, net and repriced side by side for the same rows before retracting anything; a definition gap
typically equals the embedded cost, while a real error does not scale with cost.
