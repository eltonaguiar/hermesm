# delegate_task payload pitfalls & 429 recovery

Rules learned the hard way when sending task arrays to `delegate_task`.

## Deep-nested `output_schema` breaks the harness JSON parser

A task whose `output_schema` nests `properties` inside `items` inside
`properties` (several levels) makes the tool-call parser reject the whole batch:

- `Expecting property name enclosed in double quotes`
- `Expecting ',' delimiter`

The failing shape is NOT invalid JSON — `json.loads` round-trips it fine; the
harness's own parser chokes on the depth, and the error appears before any child
is spawned. This bites on seemingly-obvious schemas (a list of objects with a
nested list of objects).

**Fix:** keep `output_schema` shallow — `{"type": "object"}` — and push all
shape requirements into `goal`/`context` prose. Children follow the prose and
write JSON to a scratch path; the parent validates the file. This has delivered
100% dispatch success after one shed schema failed three times.

## Backslashes in task text break the parser

Windows absolute paths in `context`/`goal` written with `\` (e.g.
`C:\Users\...`) break JSON parsing even when intended as literal text. Use
forward slashes (`C:/Users/...`) in every task string; the child resolves Windows
paths fine.

## HTTP 429 (input-token limit) mid-task — re-dispatch on the fast route with capped reads

The default route's child can hit `HTTP 429: Rate limit reached: input token
limit exceeded` partway through a task, usually after heavy reads, leaving a rich
partial output. Recovery pattern that worked 100%:

1. Keep the partial output — it is usually usable.
2. Re-dispatch the SAME task with `option: "fast"` and a token-conservation
   instruction in context: read each file once, strip tags with regex, and cap
   text extraction (e.g. first 3500-4000 chars per page, or a short summary).
3. The fast route completes these reliably.

No wall-clock timeouts were observed in extended use; failures were 429/422 or
provider-wide key pauses. 422 at spawn means model capability (vision/tools/
context) — pick a capable route, not a faster one.

## Verify child numbers in the parent

A child's headline numbers are claims until recomputed. Known flips: an additive
annualization computed as `mean * n / years` inflated by n (child 324.5% vs true
98.6%); stop fields living under different keys (`stop` vs `sl_px` vs
`stop_px`) so two passes disagreed. Recompute key figures from raw data before
publishing; don't rely on the child's agreement with a stored field.
