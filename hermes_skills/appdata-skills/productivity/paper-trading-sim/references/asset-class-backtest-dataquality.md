# Asset-Class Backtest Aggregation & Dashboard Data-Quality Audit

## When to Use
- Aggregating per-asset-class performance from `strategies_hub.json` (284 strategies, `evidence.trades[]`)
- Auditing the regenerated dashboard HTML vs the JSON source

## Backtest per Asset Class

Source: `strategies_hub.json` — each strategy has `asset_class`, `evidence.trades[]` (list of dicts with `net_pct`, `gross_pct`, `cost_bps_rt`, `symbol`, `entry_ts`, `exit_ts`).

Algorithm:
```python
from collections import defaultdict
classes = defaultdict(lambda: {'trades':0, 'wins':0, 'net':0.0, 'gross':0.0, 'cost':0.0, 'strats':0})
for s in hub['strategies']:
    ac = s['asset_class']
    for t in s.get('evidence', {}).get('trades', []):
        net = t.get('net_pct')
        if net is not None:
            classes[ac]['trades'] += 1
            classes[ac]['net'] += net
            if net > 0: classes[ac]['wins'] += 1
        g = t.get('gross_pct')
        if g is not None: classes[ac]['gross'] += g
        cb = t.get('cost_bps_rt')
        if cb is not None: classes[ac]['cost'] += cb * 0.01
    classes[ac]['strats'] += 1
```

Output per class: `strategy_count`, `trade_count`, `win_rate_pct`, `mean_net_pct`, `gross_pnl_pct`, `net_pnl_pct`, `estimated_cost_pct`.

**Key signal (2026-12-05)**: Crypto/Equity/ETF/Memecoin positive after costs; Forex/Penny net-negative; Bond ≈ breakeven (costs eat edge).

## Dashboard Data-Quality Audit Checklist

Run after every `python tools/strategy_hub.py` regen:

| Check | Method | Pass Criteria |
|---|---|---|
| Row count | Count `<tr class='row' data-cls=` in HTML | == JSON `count` (284) |
| Status distro | Count `data-status='...'` in HTML | == JSON `status_counts` |
| Duplicate IDs | `Counter(s['id'] for s in hub['strategies'])` | All count == 1 |
| Required fields | Check `id,name,asset_class,side,status,agent,evidence,data_source,hold,required_n` | All present |
| Numerics | `isinstance(t.get('net_pct'), (int,float))` etc. | No non-numeric |
| Dates | `datetime.fromisoformat(s['last_marked_at'].replace('Z','+00:00'))` | All parse |
| UX: color coding | `num pos` / `num neg` / `ext` in HTML | Present |
| UX: freshness | `markets closed` text in HTML | Present |
| UX: as-of tooltip | `as of</abbr>` in HTML | Present |

**Known gap (2026-12-05)**: `hold` field missing in ~70 strategies — derive from `horizon.median_hold_days` / `horizon.label` / `evidence.window` / rule text / name text. Backfill map at `hold_backfill_map.json` (34/70 derived, 36 null).

## Generator Edits Only

All UX/dashboard changes MUST go in `tools/strategy_hub.py` (CSS block + panel builders like `live_signals_panel()`), NOT the generated HTML. Verify: regen prints `wrote docs/strategy_hub/strategies.html and strategies_hub.json`; grep for new markers AND absence of old strings; copy artifact to review repo (`antigravity_review_Nov192026/docs/strategies.html`).