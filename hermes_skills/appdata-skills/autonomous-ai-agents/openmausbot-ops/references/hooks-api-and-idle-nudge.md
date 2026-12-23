# OpenMausBot hooks API and the idle-nudge loop

## Hooks API (home host loopback :8802)

On the home host (`gx10`) OpenMausBot exposes a second webhook server on `http://127.0.0.1:8802`. It is not reachable from the Windows box on localhost — call it over SSH:

```bash
ssh -i <key> eaguiar2015@192.168.2.52 "curl -s -m 45 -X POST 'http://127.0.0.1:8802/hooks/api/bots/<botId>/messages' -H 'Authorization: Bearer <key>' -H 'Content-Type: application/json' --data-binary @-"
# body: {"message": "..."}
```

- **The POST blocks while the bot answers** — `curl -m 20` often exits 28 with empty stdout; the message is still delivered. Verify by `GET /api/bots` on the tunnel: the bot's `tasks[]` gains a new task and `activity` becomes working.
- **Hooks keys are per-bot.** One bot's Bearer key returns `{"error":"Invalid key"}` for any other bot id (observed: the MausBot-EltonsDesktop key accepted for its own id, rejected for Koda-Trader, MausBot-GX10 and Zephyr-GX10). With only one key, use the Bot API two-step (`references/http-task-dispatch.md`) for the other bots.
- A hooks POST while the bot was `working` still created a new task; the two-step Bot API also returned 201 for a busy bot. Prefer the two-step on idle bots, but a busy bot is not a hard refusal.

## Idle-nudge loop (`omb_continue.py`)

Keep a team active without an LLM cron: a `no_agent` script every ~10 min:

1. `GET /api/bots`; skip any bot with `busy: true` or `activity == "working"`.
2. For an idle bot, `POST /api/bots/<id>/messages` with `{"threadId": bot["threadId"], "text": "<continue prompt>"}` (202; wakes the bot in its current thread).
3. State file `_omb_continue_state.json` with a per-bot last-nudge epoch; minimum gap just under the cron interval (e.g. 9 min for a 10-min cron) so an idle bot is caught on the next tick but not spammed.
4. Print one line per nudged bot; print nothing when all are busy (silent tick).

Give the coordinator bot (`MausBot-GX10`, Chief of Staff) its own text — "Chief of Staff check-in: keep Elton's Team active — Koda-Trader, MausBot-EltonsDesktop, Zephyr-GX10 and yourself; assign idle bots the next task from the board; reply who you assigned what" — and the generic continue prompt for the others.

Related: `omb_picks_dispatch.py` (poll-and-dispatch when every bot is busy: create task + post a one-off brief via the two-step, record `bot -> threadId` state so it never re-dispatches).
