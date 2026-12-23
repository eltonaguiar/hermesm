# Task-level fallback evaluation ("which model for Windows-Hermes?")

Raw TPS + a code-repair bench does not tell you which local/cloud model can
actually run Hermes' day-to-day tasks. For "viable as a fallback / subagent"
decisions, run a small battery of representative tasks end-to-end and compare
per-task latency AND output validity against the primary model.

## Harness design

- Use 5 tasks that mirror the agent's real job (not toy generation): structured
  JSON extraction from messy text, summarization-to-action-items (JSON),
  repairing a broken diagram/code artifact with the real validator, severity
  triage classification, and generating a regex/tool-shaped answer.
- Each task: a fixed prompt, a max-token budget (≈400), temperature 0, and a
  Python validity check on the actual output (not eyeballing).
- Measure end-to-end wall seconds per task, plus completion-token TPS, and pass
  count out of 5. Save per-task raw output for diagnosing check failures.
- Same harness, same prompts, same token budget across every backend; the cloud
  primary (e.g. mercury-3) is the reference row.

## Warm-up before timing — cold start is not steady state

The first request to a local model loads weights from disk (can take minutes on
8B+ models and skew a task to 100s+). Send a trivial warm-up call to each model
and let it finish before timing tasks; report steady-state numbers. A timeout on
a cold first task is a measurement artifact, not a task failure.

## Correctness gotchas

- Reasoning models return output in `reasoning_content`/`reasoning`, empty
  `content` — extract content first, then reasoning fields. For Qwen3 on Ollama,
  send `"think": false`; for API models use `reasoning_effort: minimal` so
  comparable outputs are checkable.
- A model that narrates past the token cap and never emits the answer is a REAL
  failure (small models do this on summarize/JSON tasks) — record it as not
  passed, and note whether a higher budget would have let it answer.
- Accept either of the valid output shapes a task allows (e.g. a JSON array OR
  an object with an `action_items` key) — a too-strict check marks correct
  answers as failed.

## Reading the table

- Per-user recommendation: the local model passing 5/5 with the lowest per-task
  seconds is the fallback pick; the fastest token pump is only the pick when
  output structure is forgiving.
- Cloud primary will win latency (≈0.3 s/task). The question is which local
  option is closest without paying per-token cost — report the multiplier, not
  just who's fastest.
