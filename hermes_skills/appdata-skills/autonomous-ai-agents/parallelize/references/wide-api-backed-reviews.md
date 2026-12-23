# Wide reviews of an API-backed estate (N items, rate-limited source)

Splitting a 400-item estate across six children that each query the API per item is the shape that
fails. Two independent budgets get spent: the provider context cap and the API quota.

## 1. Bulk-inventory once in the parent, hand children a local cache

One paginated inventory call plus one recent-runs pull, written to `inventory.json`, is enough for
every child. Each child reads the file; none of them call the API for facts already in it.

Measured: six children x 3 calls x 421 items exhausted a 5,000-call hourly quota, and every child
dispatched afterwards started with zero budget (`HTTP 403: API rate limit exceeded`). That surfaces
as a task failure, not as a quota problem, so the next session re-dispatches and fails the same way.

## 2. Read the quota before sizing the wave

`gh api rate_limit` is free and instant. Size the wave by REMAINING budget, not by item count: if
`remaining < items x calls_per_item`, either cut the wave or move the work to the parent. A child
reviewing 70 items cannot be told "cap at 4 API calls each" and stay honest - 70 x 1 already exceeds
what a shared quota will take.

## 3. When the quota is gone, schedule past the reset

Write a detached script that sleeps until `reset + 90s`, then finishes the work; log its PID and log
path and report that instead of polling. Polling burns turns, and the quota stays zero either way.

## 4. Never trust a delegate's categorical verdict column

Re-derive the verdict from the authoritative field in the parent. One 421-item review produced two
false-positive classes:

| claimed | real | mechanism |
|---|---|---|
| DISABLE 20 | 11 | inferred from an absent `state` key; authority is the workflows API's own `state` |
| BROKEN_CRON 36 | 0 | semicolon-joined multi-schedule `14 22 * * 1-5; 14 5 * * 0` validated as one string |

Rules: read the owning API's field for the verdict, and validate a joined value segment-wise.
A delegated verdict is a claim about the item, not a measurement of it.

## 5. Dedupe by stable key and report both counts

429 rows for 421 items - children overlap when batch boundaries are computed independently.
Group by path or id, keep one row, and report raw plus unique ("429 raw, 421 unique, 8 duplicated").

## 6. Repo-wide run lists cannot answer per-item freshness

On a repo that produces hundreds of runs a day, `actions/runs?per_page=100` covers roughly ONE day.
"No run in the last 400 runs" therefore means "did not run today", which weekly and monthly crons
are supposed to do. Compare a last-run timestamp against the item's OWN schedule period (suspect at
2-3x the period), never against a run-page index.

## 7. Address a workflow by ID, not by file path

`gh run list --workflow some-workflow.yml` can return `[]` silently while
`gh run list --workflow 281986383` returns the runs. Resolve file -> id from the workflows API once
and key every later query by id. Silent empty results read as "never ran".
