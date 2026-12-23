# delegate_task: schema/payload pitfalls and 429 recovery

## JSON payload pitfalls (harness parser)

- **Deep-nested `output_schema` objects break the tool's JSON parser.** `delegate_task` failed repeatedly with
  `tasks must be a JSON array of task objects; received a string that could not be parsed as JSON
  (Expecting property name enclosed in double quotes)` / `(Expecting ',' delimiter)` when a task's
  `output_schema` had nested `items.properties` several levels deep. Flat `{type: object}` schemas parse
  fine. Fix: keep `output_schema` shallow (`{type: object}`) and put the required output structure in the
  `goal`/`context` text instead. The JSON is the contract, not the schema.
- **Windows backslash paths inside task JSON break the parser.** `C:\Users\...` in `context`/`goal` strings
  caused the same parse failure. Use forward slashes (`C:/Users/...`) in every path inside task payloads.
- **Diagnose parser failure before blaming content**: a minimal 1-task probe (flat schema, simple text)
  dispatches fine; a failing task then bisects to the schema depth or a path character, not the task logic.

## HTTP 429 (input token limit) on the default route

- Large page-read tasks (many files, no char cap) hit `HTTP 429: Rate limit reached: input token limit
  exceeded` near the tail on the default mercury-3 route. The task still returns a rich PARTIAL output —
  save it, then re-dispatch ONLY the failed task.
- Recovery that works: re-dispatch the single failed task on the **fast route** (`option: "fast"`, qwen3.8)
  with instructions to cap reads (strip tags via regex, read only the first ~3500-4000 chars per page). This
  completed successfully after 429 on the default route.
- Report 429s in the dispatch-stability summary: count = failures, how many recovered, and the recovery route.

## Verify child outputs by recomputation

- A child's headline numbers are claims, not facts. Recompute from raw data in the parent (rows/trades/files)
  before publishing; a child can faithfully reproduce a stored-but-wrong value, or mis-label a page verdict
  (e.g. 'MONEY-READY' vs the page's literal 'Money-ready (Tier 2)').
- Children should write their results to a JSON file in scratch; the parent reads, validates, and spot-checks
  a few numbers against the source before using them.

## Multi-batch orchestration tip

- When one task in a 5-task batch fails, terminate the other tasks (fast route) rather than re-dispatching
  the whole batch — results re-enter as each batch completes, and a re-dispatch of a single task keeps the
  batch's other results valid.
