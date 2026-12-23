# Per-class stat sidecars (audit estate) — reading recipe

All under `audit_dashboard/data/` on `main`; fetch via
`https://raw.githubusercontent.com/eltonaguiar/findtorontoevents_antigravity.ca/main/audit_dashboard/data/<file>`
with a browser User-Agent. Discovery: `GET https://api.github.com/repos/<org>/<repo>/contents/audit_dashboard/data?ref=main`
returns name+size per file; grep names for the class keyword (bond, cheap, meme, penny).

## File → what it answers

| File | Answers | Fields worth quoting |
|---|---|---|
| `intrabar_truth_by_class.json` | honest per-class ledger truth | n, wr_pct, pf, avg_pnl_pct, verdict, day_concentration, n_distinct_days, single_regime_warning |
| `money_ready_verdict.json` | per-class money-ready verdict + intrabar vs legacy daily divergence | verdict, intrabar_truth, intrabar_daily_divergence, n_resolved, pf |
| `strategy_perf_by_class.json` | raw per-(class, strategy) cells from resolved outcomes | strategy, n, wins, losses, win_rate_pct, profit_factor, avg_pnl_pct, total_pnl_pct, rebuilt_utc |
| `top_edges_per_class.json` | edge screening pass counts | n_closed, n_cells_evaluated, top_edges_proven, n_holdout_pass, n_bonferroni_pass |
| `audit_surface_truth.json` | class verdict board shown by /audit | verdict, n_resolved, wr_pct, pf, money_ready, policy_clean_* |
| `audit3_ledger.json` | kill-tribunal bucket + alpha vs hold | classes[] (asset_class, n, wr, wr_ci, pf net, pf_cost_pct, net_expectancy_pct, net_ci_pct, dsr, split_half, verdict), cells[], selection_alpha.by_class |
| `reports/forward_observations.jsonl` | forward paper rows | asset_class, entry_px, exit_px, fees, created_at, closed_at |
| `alpha_engine/data/active_picks.json` | live active picks | asset_class, symbol, direction, strategy, entry_price, take_profit, stop_loss |

## Class coverage by file

- `audit3_ledger.classes[]` holds only 7 buckets: CRYPTO, EQUITY, ETF, FOREX, BOND, COMMODITY, FUTURES. No MEME,
  PENNY_STOCK, MUTUAL_FUND, INDEX.
- `intrabar_truth_by_class.by_class` holds CRYPTO, FOREX, EQUITY, COMMODITY, MEMECOIN, FUTURES, ETF, BOND, UNKNOWN
  — **no PENNY_STOCK**.
- `top_edges_per_class.by_class` has no PENNY_STOCK entry at all; an absent key is "never evaluated", not "zero".
- The same class has a DIFFERENT n in each file (measured BOND: audit3 37, intrabar 43, strategy_perf 16,
  top_edges n_closed 32) because each counts a different population/window. Quote file + generated_at + n every
  time; never average or present one as "the" n.

## Dedicated legacy backtests (unvalidated — say so)

`bond_connors_rsi2_backtest.json` (TLT/IEF/LQD, RSI2<10 + price>SMA200; `results` has n_closed, win_rate_pct,
profit_factor, sharpe_annualized, max_drawdown_pct), `bond_hyg_lqd_v1.json` (HYG/LQD momentum periods),
`bond_tlt_ief*.json`, `bond_duration_rotation_backtest.json`, `bond_credit_spread_overlay_backtest.json`,
`cheap_stock_momentum_backtest.json` (asset_class CHEAP_STOCKS, `price_band` [$2,$12], universe_size, n_trades,
win_rate_pct, profit_factor, total_return_pct, max_drawdown_pct, avg_period_ret_pct). Check `generated_at` and that
none carries an OOS split or intrabar fills; report them as historical claims, not as the measured state.

## Reading recipe

```python
import requests, json
H = {"User-Agent": "Mozilla/5.0"}
B = "https://raw.githubusercontent.com/eltonaguiar/findtorontoevents_antigravity.ca/main/audit_dashboard/data/"
spc = requests.get(B + "strategy_perf_by_class.json", headers=H, timeout=60).json()
for cls in ("BOND", "MEMECOIN", "PENNY_STOCK"):
    rows = spc["by_class"].get(cls, [])
    n = sum(r["n"] for r in rows)
    wins = sum(r["wins"] for r in rows)
    print(cls, len(rows), "cells", n, "trades", round(100 * wins / max(1, n), 1), "% WR")
```

Report per class: the audit3 verdict when it exists (BOND had a KILL with net PF 0.58), the intrabar truth when it
has a row, the strategy cells that carry the sample, and what is simply absent (no bucket, no rows) — an absence is
the finding that justifies "data first".
