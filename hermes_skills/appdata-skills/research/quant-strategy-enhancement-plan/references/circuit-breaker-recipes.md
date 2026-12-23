# CUSUM and max-DD circuit breaker recipes

## CUSUM regime filter
- k = 0.5σ (reference drift threshold)
- h = 2.5σ (control limit)
- halt-frac < 0.35 gate
- Recurrence: CUSUM_pos = max(0, CUSUM_pos + standardized − k), CUSUM_neg = max(0, CUSUM_neg − standardized − k)
- standardized = (r − mean_r) / sigma per return
- halt_flag = halt_count / len(returns) ≥ 0.35

## Max-DD breaker
- threshold = 1.5 × historical median rolling-20 DD
- max_drawdown ≥ threshold → permanent termination
- Compute from cumulative PnL path: peak = max(peak, cum), max_dd = max(max_dd, peak − cum)

## Asset-class templates

| Asset class | Historical median DD | DD threshold (1.5×) | CUSUM halt-frac |
|-------------|---------------------|---------------------|------------------|
| CRYPTO | 0.15 | 0.225 | 0.35 |
| EQUITY | 0.10 | 0.15 | 0.35 |
| ETF | 0.08 | 0.12 | 0.35 |
| FOREX | 0.05 | 0.075 | 0.35 |
| COMMODITY | 0.12 | 0.18 | 0.35 |
| BOND | 0.06 | 0.09 | 0.35 |
| FUTURES | 0.14 | 0.21 | 0.35 |
| PENNY | 0.20 | 0.30 | 0.35 |
| MEMECOIN | 0.25 | 0.375 | 0.35 |
| OPTIONS | 0.18 | 0.27 | 0.35 |

If no historical median DD exists, use 0.10 (10%) as the default and flag as estimated.
