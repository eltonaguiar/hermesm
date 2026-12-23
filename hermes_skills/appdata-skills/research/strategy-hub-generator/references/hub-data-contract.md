# Hub data contract (what the generator's gates read)

## Hold backfill map (`hold_backfill_map.json`, in workspace scratch dir)

```json
{
  "missing_total": 70,
  "backfilled": 70,
  "stayed_null": [],
  "mappings": {"STRATEGY_ID": "hold-string", "...": "..."},
  "generated_at": "ISO8601-Z"
}
```

- `mappings` maps strategy id → hold string; the generator applies a mapping only
  to rows whose `hold` is falsy.
- Ground-truth sources often land as a flat dict plus a `"cannot_source"` key —
  strip that key before merging.
- After merging ground truth, regenerate and assert `missing hold == 0` in
  `strategies_hub.json`.

## Falsifier state vocabulary

| state | meaning |
|---|---|
| `TRIGGERED` | falsifier fired; consistent with status ELIMINATED |
| `evaluated - not triggered` | falsifier parsed and checked, did not fire |
| `evaluated - eliminated via <source>` | row eliminated by ladder/OOS split; use this exact `evaluated -` prefix so the `--check` gate does not flag it as unfalsifiable |
| `unparsed - ...` | falsifier prose the parser cannot evaluate |
| `excess clause not evaluable ...` | no class baseline for excess clause |

Rules:
- ELIMINATED is consistent with TRIGGERED; only `evaluated - not triggered`/
  `unparsed`/`excess not evaluable` under ELIMINATED are true inconsistencies.
- Normalization belongs inside `apply_falsifiers()` (render re-runs it after the
  main pipeline, overwriting labels set in main()).

## Benchmark field

`benchmark_vs_spy(s)` returns `None` (no data) or a dict with `verdict:
IS_BENCHMARK | BEATS_BENCHMARK | LAGS_BENCHMARK`. When adding an explicit
`NO_DATA` verdict, keep the dict in the JSON payload but collapse to `None` at the
render entry point — page rendering indexes `_bench["strat_ann_pct"]` unguarded.
