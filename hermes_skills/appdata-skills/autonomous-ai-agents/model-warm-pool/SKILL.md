---
name: model-warm-pool
description: Probe router models warm before dispatch; blacklist dead.
---

# Model Warm Pool (pre-flight routing for parallel dispatch)

## When
Before any `delegate_task` fan-out that pins specific models (route probes, /parallel-dispatch, fleet runs). Prevents dispatching to rate-limited/cooldown/dead routes.

## The probe (must be exact)
```python
PROBE = "what is 1+1, respond only with a number and no pre-cursor response"
TIMEOUT = 10   # seconds, per model
# WARM only if stripped reply == "2" within timeout
```
- WARM: reply stripped == `2`, within timeout.
- DEAD (do not retry): any error, empty reply, non-"2" verbose reply, 429/404/502, timeout.
- Deduplicate by **resolved served model** from response metadata (`metadata.served` or `model`), not the requested alias (aliases auto/auto:fast/etc. resolve to same served model).

## Cache & share
- Write results to `C:/Users/zerou/diag/model_warm_cache.json` (fields: probe, timeout_s, ts, results{model: {status, served, latency_s, detail}}).
- Publish a COMS note with the warm list + cache path so sibling agents reference it instead of re-probing.
- Warm cache is volatile: re-probe before each big dispatch; treat stale entries (>15 min) as unverified.

## Dispatch instruction template (include verbatim in every child goal)
```
Task: [TASK]
Candidates: [MODEL LIST]
Timeout: [SECONDS]

For each candidate, send exactly this probe:
what is 1+1, respond only with a number and no pre-cursor response

Mark it warm only if it returns exactly `2` within the timeout. Mark errors,
empty replies, and rate-limit/quota errors dead. Do not retry dead candidates.

Dispatch the task once to each warm provider-model pair, in parallel.
Do not retry or duplicate a task.

Tool-use limits:
- Do not inspect the filesystem unless the task requires it.
- If files are needed, inspect only the specific files or paths named in the task.
- Do not recursively list directories, search the whole workspace, or read unrelated files.
- If a required path is missing or the task is ambiguous, state that briefly instead of broadening the search.

Return a table with model, probe result (warm/dead), reason, and task result.
For better task speed, name the relevant file or directory up front, and say whether the model may edit files or should only report findings.
```

## Dispatch rules
- One task per unique warm served model. Never two tasks on the same served model in one wave.
- Do NOT assign a task to a DEAD model (incl. empty/verbose responders — they ignore strict instructions).
- If a child fails with HTTP 429 after warm probe: stop, re-probe, redispatch on another warm unique model; never hammer the failed one.
- **Purge-and-swap** (faster than re-probing the whole pool): on a 429/cooldown failure, immediately drop that model from the active pool, pick the next warm model not in flight (from cache, re-probed if >15 min stale), and swap it in for the failed task. Do NOT wait for the cooldown to reset.
- After purge-and-swap, re-probe only the swap-in model, not the whole pool.
- **Single-router contention**: when the whole FreeLLMAPI router (:31415) is in deep cooldown (many routes 429 at once), a swap often lands on another model that is also 429 at run time — probe latency between probe and run. Purge-and-swap still converges (retry-with-different-model) but can need 2–4 attempts (this session: node 8 took 4). The robust fix is a second provider backend (OpenRouter / local Ollama) so swaps cross providers, not just models on the same rate-limited router.
- **False-positive completion**: a child can report status=completed without writing its artifact (observed: command-a "completed" node 8, no file on disk). Only accept artifacts verified on disk with the expected name/content — never trust self-reports.
- **Health-check immediately after dispatch** (user-mandated): right after any fan-out, inspect each child's live transcript (`tail -c 700 <live_transcript>`). A child with zero new tool calls ~30-60s in while siblings stream results is stalled - terminate it and swap to another warm model immediately; do not wait for the batch completion message.
- Direct-provider fallbacks (bypass router 429 cooldowns): see `references/direct-providers.md`.
- **When a whole batch fails at spawn with 429, stop farming out.** If every child in a wave dies on
  `HTTP 429 / usage limit` before it makes a single tool call, the pool is exhausted, not the task: a
  second re-dispatch on another free route burns the same minutes and returns the same wall. Either probe
  a concrete model id that answers right now, or do the work in-house and deliver a real artifact — a
  design or analysis you produce yourself beats a fan-out that never ran, and the user is waiting on the
  result, not on the delegation.
- **Local (self-hosted) models have their own contention rules** — advisory locks, Ollama queue/eviction
  defaults, and swapping proxies: see `references/local-inference-concurrency.md`.
- Report a table: model | warm/dead | reason | task result.
- Name required files up front and state edit-vs-report in the goal, so children don't wander the filesystem.

## Concurrency
- Raise `delegation.max_concurrent_children` in config.yaml (EDITOR-path) before >10-child waves so they run in background rather than synchronously.
- Keep parent-side heavy JSON analysis in parent; children only read named digest/small files.
