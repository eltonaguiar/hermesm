# Self-continuation: making an agent keep working without a prompt

When the user asks "can you work continuously / schedule a wakeup / keep going on your own", the answer is a
recurring cron job with a SELF-CONTAINED prompt — not a promise to keep working in this turn.

## Create it

```
cronjob_manage(action="create",
  name="<seat>-continuous",
  schedule="every 30m",           # or "every 2h", "weekdays at 9am", cron syntax
  deliver="origin",               # report back into the chat that asked for it
  continuity=True,                # each run sees its own previous output: dedupe + continue
  prompt="<the whole brief, see below>")
```

## The prompt must carry the job's memory

Each tick runs in a fresh session with no chat context. Anything the tick needs must be inside `prompt`:

1. Who/where it is (seat, host, platform) and that there is no human to ask.
2. The ordered procedure: list the task queue, claim ONE unit, follow the task body, verify with a real run
   and quote measured numbers, write the artifact, close the task.
3. A **standing backlog** of 3–5 concrete next actions to take when the queue is empty. Without it, quiet
   ticks degrade into "nothing to do" reports.
4. Hard rules: never push, never re-run workflows, never comment externally unless the task says so, never
   claim a task that is running/done, never invent numbers.
5. An exact reply shape (max N lines: what was done, numbers, artifact path, task id, next best action).

## Verify it is armed

```
hermes cron list          # find the job id + "Next run" + [active]
hermes gateway status     # Scheduled Task registered + gateway PID running
```

`cronjob_manage(create)` returns `job_id`, `next_run_at` and `gateway_running` — but confirm with the list
above, because a created job with a dead gateway never fires.

## Caveats to state up front

- It fires only while the machine is on and the gateway process runs; `catch_up` (default true for recurring)
  runs one missed slot on return.
- Every tick costs tokens. Offer a cadence change and an overnight pause in the same reply.
- Controls: `hermes cron pause <id>` / `resume` / `remove`; cadence via `cronjob_manage(action="update",
  job_id=..., schedule="every 2h")`.
- Don't pin a model unless the user asks (`pinned=True` freezes the current model onto the job).

## Pitfall: nested arguments on the deferred tool

`tool_call` takes `calls=[{"name": ..., "arguments": {...}}]` — the `action`/`schedule`/`prompt` keys go
INSIDE `arguments`. Putting `action` next to `name` fails with "missing required argument(s): action".

## Pitfall: keep the cron prompt compact

The deferred `tool_call` wrapper fails a `cronjob_manage(create)` when the `prompt` argument is long — it
returns `Expecting ',' delimiter` at a mid-input column even when the JSON is correct and reworded plain ASCII.
The failure is size-driven, not syntax-driven: a prompt over roughly ~500-600 chars fails and a short one
succeeds, and skipping the `skills` array / shortening the prompt fixes it. Keep the cron prompt to a compact
brief (a few lines) and put the full procedure inside the skills named in the job's `skills` array, which load
into the run session — do not paste a long multi-section prompt into the job.
