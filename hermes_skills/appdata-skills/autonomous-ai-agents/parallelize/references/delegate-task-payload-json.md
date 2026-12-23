# delegate_task payload JSON constraints

`delegate_task` takes `tasks` as a JSON array of task objects. The tool rejects payloads
that are almost-right JSON: the errors are raw parse failures
(`Expecting property name enclosed in double quotes` / `Expecting ',' delimiter`), not
validation of your fields. When you see those, the fix is to simplify the payload, not to
re-read your content.

## Rules that make dispatch parse reliably

- **One task per call when in doubt.** A single-element array parses where a long
  multi-task array fails. Dispatch 3 independent subtasks as 3 separate `delegate_task`
  calls in the same turn — they run concurrently and each result re-enters separately.
- **Plain ASCII only.** Unicode punctuation (em-dashes, curly quotes, arrows) inside a
  goal/context string has been the breaking ingredient. Replace with ASCII
  (`-`, `->`, straight quotes).
- **Keep strings short and single-line.** No literal newlines inside a goal/context
  string; long prose is where the parser trips. A terse goal plus a terse context is
  enough — the child does not need the full session narrative.
- **Drop `output_schema` from the payload or use only flat, simple schemas.** The schema
  object is the most common plus-one that turns a parseable payload into an unparseable
  one. If you need structured output, state the required fields in prose in the goal.
- **Test with a minimal smoke payload first** (e.g. one short task: "report the time and
  one file's first line"). If that dispatches and the full payload fails, the failure is
  the payload shape, not the tool — simplify and retry, do not conclude the tool is broken.

## Background-delegation shape is one task per call

A successful call returns `mode: background` and the result re-enters as a new message
after you end your turn. Never poll live transcripts; dispatch, do the work that does not
depend on the children, then end the turn.

## Escape-specific failure: Invalid escape

Beyond plain ASCII, `delegate_task` rejects any task string that carries a backslash-escaped
quote or a backslash-n sequence. The most common source is a jq format string written with
escaped quotes inside a goal, or a split expression that needs a backslash-n separator. The
error is "tasks must be a JSON array ... (Invalid escape)", the whole batch is dropped, and
retrying the same payload fails identically.

Fix: write every `--jq` output format in `@tsv` form so no escaped quotes are needed — for
example `--jq '.workflow_runs[] | [.id, .conclusion, .event, .created_at] | @tsv'` and
`--jq '.jobs[] | [.id, .conclusion, .name, .started_at, .completed_at] | @tsv'`.
A fallback like `(.cancelled_at // "")` still embeds a backslash-quote; restructure the jq
to drop it. Keep the child's instruction text in single quotes so the JSON string itself
carries no unescaped double quotes.
