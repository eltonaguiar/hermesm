# Full-population hub ledger reconciliation

Recipe for auditing EVERY hub row's published stats against the hub's own durable trade log (`docs/strategy_hub/trade_log.csv`). The hub regenerates every few minutes, so pin a snapshot first: copy `strategies_hub.json` and `trade_log.csv` once, record the `generated_at` + sha256[:16] of both, and quote that snapshot id with any number.

## Run
```bash
python3 tools/hub_ledger_export.py --csv /tmp/rec_log.csv --hub /tmp/rec_hub.json --top 12
```
Writes `reports/hub_ledger_reconcile/` (report + `latest.json`). The tool refuses to write if the sidecar `docs/strategy_hub/ledgers/` dir already exists non-empty; re-run with `--no-sidecars` to skip sidecars.

## Verdict classes (conservative order)
- **MATCH** — claimed n == ledger n and every published statistic re-derives within tolerance (0.005 abs / 1e-3 rel; n exact).
- **DRIFT** — same n, but ≥1 published statistic is not what the ledger produces.
- **NO_LEDGER** — hub publishes stats for n>0 trades but the durable log has ZERO rows for that `row_id` (claims with no evidence behind them).
- **SUBSET** — n disagreement (log covers a different window). Rare.
- **NO_CLAIM** — `evidence.n` zero/absent; nothing to reconcile.

## Reading the findings
- **win_rate is published in mixed units (fraction or percent) across rows.** Normalize to the ledger's derived `win_rate_pct` before comparing; most win_rate-only DRIFT rows are a unit bug, not a real stat change — the cheapest fix class.
- **Date-blind ledgers (`stamp_kind=unknown`) collapse clustering** to `n_clusters=1`, `design_effect=n`, so any published n_clusters/design_effect/clustered-t for those rows is unreproducible from the log — classify DRIFT (not MATCH) until trades are re-stamped. Only `stamp_kind=intraday` rows carry a real hour:minute.
- **MATCH proves arithmetic agreement with the hub's own log, not correctness.** The log may have been written by the same buggy code that computed the stats. MATCH is an upper bound on internal consistency, never correctness.
- Small-n big-number NO_LEDGER rows (e.g. n≈20-25, PF>8) are the highest-risk ungrounded claims.

## Quick grounding probe (a row is measured, not just embedded)
```python
import csv, json
from collections import Counter
cnt = Counter()
with open('docs/strategy_hub/trade_log.csv') as f:
    for r in csv.DictReader(f): cnt[r['row_id']] += 1
# compare cnt[row_id] to the published/embedded n for each row of interest
```
Equal counts prove the row is measured. A CANDIDATE (or any n>0) row with count 0 is an ungrounded claim.
