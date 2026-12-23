# Merge conflict resolution decision table

| Condition | Resolution | Reason |
|---|---|---|
| Both sides identical textually | Keep ours (HEAD) | No information lost either way |
| One side empty, other has content | Keep non-empty side | Empty side drops intentional content |
| `actions/checkout@v7` vs `v6` | Keep v7 | v7 is current; v6 deprecated |
| `actions/setup-python@v7` vs `v6` | Keep v7 | v7 supports `cache: 'pip'`; v6 does not |
| `cancel-in-progress: false` + `queue: max` vs either alone | Keep combined | Writer concurrency guard + backlog handling |
| `fetch-depth: 0` vs `fetch-depth: 1` | Keep `fetch-depth: 1` | Shallow clone unless full history needed |
| `alpha_engine/data/` vs `data/` | Keep `alpha_engine/data/` | Namespaced path avoids collisions |
| Both sides have `KEY: value` env lines | Combine, deduplicate by key | Preserve all intended env vars |
| No rule applies | Keep ours (HEAD) | Default to current branch content |

## Nesting depth tracking

A `<<<<<<<` inside an unresolved conflict block increments depth;
`>>>>>>>` decrements. Only emit resolution when depth returns to 0.
Flattening all markers at once corrupts nested blocks.
