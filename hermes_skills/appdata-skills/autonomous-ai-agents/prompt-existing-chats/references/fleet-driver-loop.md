# The fleet-driver loop: keep several chats working off a task board

Shape that works when the ask is "keep these N chats busy on their next best action, indefinitely".
All of it is a script — no LLM decides whether to spend an LLM.

## Loop

1. `hermes kanban list` → take only rows containing `ready` and `(unassigned)`.
2. Read `sessions(id, title, message_count, last_activity_at)` read-only for the allowlisted chats.
3. A chat is a candidate when `idle_min >= threshold` **and** its `message_count` did not grow since the
   previous run. On the very first run there is no baseline: store it and treat the chat as NOT grown,
   otherwise every chat looks busy forever.
4. Sort candidates **longest idle first**, so one chat cannot absorb consecutive dispatches.
5. For each candidate, claim the task atomically (`hermes kanban claim <id>` — it fails when another seat
   won the race), then dispatch with `acp_checkin.py --timeout 240`.
6. Append `{at, chat, session, task, rc, out}` to a JSONL log; keep `{session_id: {turns, last_task}}` as
   state. Print one line per chat so a cron tick is legible.

## Standing goals per chat

Give every worker a `GOALS` entry keyed by a title fragment, and paste it into each work order. Without it a
worker drifts to whatever it feels like; with it, the same five chats keep serving the same five priorities
(a bug is fixed by the chat that owns correctness, not by whichever one happens to be free).

## Work order template

```
Fleet dispatch (automated). Standing goal for this chat: {goal}

Next best action, take ONE task only:
  hermes kanban show {tid} && hermes kanban claim {tid}
  <the task body is the specification - follow it exactly>

Rules: do the work, verify it (run the checker/test, quote the numbers), write the artifact under docs/
if the repo is involved. Do NOT push. Finish with `hermes kanban complete {tid} --result "<one line>"`
and reply in AT MOST 3 lines: what changed, how you verified it, task id.
If you are blocked, say what you need in one line instead.
```

`Do NOT push` + `complete with a result line` is what makes the dispatch attributable: the reviewer sees the
board transition and one sentence, not a wall of tool calls.

## Hard limits

- `--max-per-run` (2-4): a tick must not be able to fan out unbounded LLM cost.
- 240 s per dispatch: a busy chat blocks, and a timeout is a normal answer — never retried in the same run.
- Exclude the orchestrator's own session id, or the loop injects into itself.
- Run it detached and hidden (`CREATE_NO_WINDOW`), with `-u`, logging to a file; then read the file next turn.
  Running it inline means a hung dispatch eats the operator's reply.

## Reading a dispatch result

`rc` from `acp_checkin.py` is about the REPLY, not the DELIVERY:

- `rc=0` — the turn finished inside the timeout and the reply was captured. Quote it.
- `rc=2` timeout — the prompt WAS delivered and the worker is still running; the check-in simply stopped
  waiting. Never retry it in the same run (that double-prompts a busy chat), and never report it as a
  failure. Confirm delivery by growth: `SELECT count(*) FROM messages WHERE session_id=?` before and after.
- No growth at all after a dispatch — check the session id is the full string from `sessions.id` and that
  the chat was not mid-turn before calling it a failure.

A dispatch into a long chat can take 60-100 s of wall clock and add 20+ rows; that is normal, so a run
that occupies several minutes is working, not hung.

## Feeding the loop

A driven fleet drains a board in minutes and then reports `nothing to do`. Keep a queue of tasks written
from the operator's stated priorities, each with an explicit acceptance test ("done when the file parses and
the summary is recomputed"), otherwise idle workers invent work or sit still.

Before creating a task, read the board: other seats file overlapping tasks constantly, and a duplicate costs
two workers doing the same audit. Comment on the existing task instead of opening a second one.
