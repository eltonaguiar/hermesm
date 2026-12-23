# Worker quality: dispatching, verifying and killing parallel subagents

Applies to any fan-out with `delegate_task` where the workers must touch files
and report numbers. The failure modes below are the ones that quietly waste a
whole batch.

## Pace the spawn, do not burst

- Leave at least ~10 seconds between spawns. Bursts exhaust every route at once
  and the whole batch dies before its first tool call, which looks like a
  provider outage but is self-inflicted.
- Redundancy (two workers, same task, different routes) pays only when the
  routes are genuinely different. Check the failure class before re-dispatching:
  a `model_not_found` (404) repeats forever on that route, while a 429 may clear
  in a minute. Change model class rather than retrying the same pair.

## Every brief must specify HOW to read and write

A worker that cannot read the repo will not say so honestly — it will return a
polite refusal marked `completed`. Put this in every brief:

- "Use `execute_code` with Python `open()` for every read and write; do not use
  file-inspection tools. If a tool returns an environment/sandbox error, switch
  tools and continue — do not stop and do not ask for files to be copied."
- "Write the result to <absolute path> and reply with the row count you wrote."

Workers on a local/ollama route may be sandboxed away from the host filesystem
entirely: they can reason but cannot read `C:\Users\...`. Give those routes
reasoning-only tasks, never filesystem tasks.

## Verify the artifact, not the status

- `status=completed` is a self-report. Before accepting a batch, confirm each
  declared output file exists and parses, and that the count matches what was
  asked for. A worker can "complete" with a refusal, a partial file, or a file
  written to the wrong path.
- Read the transcript tail for the real terminal state; the consolidated
  results summary can arrive long after a worker died at second 9.

## Kill stalled workers, keep active ones

- A worker idle for more than ~2-3 minutes after its prompt, with no new tool
  calls in its live transcript, is stalled: stop it. Keep the ones whose
  transcript is still growing.
- Judge progress by transcript size and mtime, not by polling output artifacts
  (the artifact only appears at the end).

## Design tasks so the parent can absorb a total loss

- Assume most workers will fail and plan the parent's own recomputation for the
  highest-value checks. The reliable pattern is: dispatch for breadth, then do
  the decisive arithmetic in the parent.
- Keep each task's output path unique and its schema explicit (list of objects
  with named keys), so a surviving worker's file can be merged without
  interpretation.
- When a worker's finding contradicts the parent's, treat it as a bug report
  about one of the two and resolve it with a third computation — do not average
  or pick by confidence.
