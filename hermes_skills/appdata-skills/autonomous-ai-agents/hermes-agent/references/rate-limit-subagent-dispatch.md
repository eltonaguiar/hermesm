# HTTP 429 rate-limit capping when dispatching subagents

## Observed behavior

Batched `delegate_task` dispatches (3–6 leaf agents) repeatedly failed with
`HTTP 429: Rate limit reached: input token limit exceeded`. The model's internal
token budget was exhausted before all children completed.

## distinction from Hermes internal caps

This is NOT the same as Hermes' `delegation.max_concurrent_children` cap (checked
via `hermes config get delegation.max_concurrent_children`). That cap controls task
*count*, not token volume. The rate-limit failure is a provider/model-side ceiling.

## Mitigation pattern

1. **Dispatch children individually** — one `delegate_task` call per agent instead of
   a single batch call. Avoids the token ceiling entirely.
2. **In-session execution** — run the verification/work in a single process rather
   than spawning subagents. Confirmed working in this session for all per-class
   verification and code-path mapping.
3. **Fallback provider** — add a backup provider with `hermes fallback add` before
   running batch dispatches, so if one provider rate-limits, the task can fall through.

## Prompt directive for future sessions

When the user asks to dispatch many subagents, include this directive in the prompt:

> "Dispatch agents individually (one `delegate_task` call per agent) to avoid
> HTTP 429 rate-limit ceilings. Do not batch more than 2–3 children at once."

## When batching is acceptable

Batching is acceptable when:
- The combined token count well under the provider's limit (e.g. 1–2 small tasks)
- A fallback provider is configured and the model explicitly chooses to batch
- The user explicitly requests batch dispatch and accepts the risk of 429 errors

## Gotchas
- Do NOT suggest reverting `delegation.max_concurrent_children` to fix this —
  the cap is task count, not tokens, and the user's config is intentional.
- Do not treat a 429 as a permanent failure — individual re-dispatch after a short
  pause usually succeeds.
- The cost-warning log line ("each child consumes API tokens independently") is
  informational only and does not actually cap anything (per
  `delegate-task-concurrency-diagnosis.md`).