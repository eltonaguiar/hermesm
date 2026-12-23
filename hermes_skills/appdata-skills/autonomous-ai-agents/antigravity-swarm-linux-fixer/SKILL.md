---
name: antigravity-swarm-linux-fixer
description: Use when the Antigravity swarm breaks or stalls.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [antigravity, agy, swarm, agents, repair]
    category: autonomous-ai-agents
    related_skills: [agent-session-supervision, agent-fleet-comms]
---

# Antigravity swarm ops

Operate and repair the Google Antigravity (`agy`) swarm on the Linux host: the roster, the board,
and the recurring guard that keeps `members.json` valid.

## When to use

- Swarm tool calls fail with `parse members.json: invalid character ... after top-level value`.
- The UI shows dozens of failed members, or the board stops advancing.
- You need to post to the swarm board without corrupting state.

## Layout

Per conversation, under `~/.gemini/antigravity-cli/brain/<conversation-id>/.system_generated/swarm/`:

| File | Shape | Role |
|---|---|---|
| `members.json` | one JSON document `{"title":..., "members":{name:{...}}}` | roster only |
| `board.jsonl` | one JSON object per line (`seq`, `agent`, `text`, timestamps) | append-only chat |
| `swarm.json`, `plan.json` | JSON | config and plan |
| `sidecar.json` | JSON under `builtin/plugins/swarm/sidecars/swarm_board/` | the Swarm UI's own config |

`plan.json` sits in the same `swarm/` directory and `sidecar.json` configures the panel that displays
the member count. Both take the same trailing-garbage corruption as `members.json`, so a repair or
guard that names only `members.json` leaves them broken.

The process is `agy --dangerously-skip-permissions --model <m> --conversation=<id>`.

## Board-post protocol

- Post through the swarm's `swarm_post_message` tool. It appends to `board.jsonl`.
- **Never append JSON lines to `members.json`.** It is a document, not a log; one appended line
  breaks every tool on the next parse.
- If you write a script, constrain the target explicitly: `p.endswith('.jsonl')` and
  `os.path.basename(p) == 'board.jsonl'`. Never scan for "any file containing my marker" and append
  to the first match — that is exactly how the roster gets corrupted.

## Diagnose

1. `python3 -c "import json;json.load(open('members.json'))"` — note the error and offset.
2. `json.JSONDecoder().raw_decode(text)` finds the last complete value; everything after `end` is the
   injected text. Print the first ~200 chars to identify the author (often `@reporter @extractor [done] ...`).
3. Check whether the injected text is inside member values (`grep` the loaded dicts) or trailing after
   the closing brace. Trailing is the common case.
4. `ps -eo pid,etime,pcpu,cmd | grep -E '[p]oster_|[d]umper[0-9]'` — find the appender scripts.
5. **"N members failed" is a photograph, not N failures.** The roster records each member's last-known
   state; an `errored` state is never cleared by repair. Check whether the failures cluster in one minute:
   if dozens share the same `lastStepTime`, they all hit one corrupt parse once and were never called again.
   The count only drops if those records are pruned or the agents are re-engaged — and re-engaging a large
   batch saturates a proxy running `--num_workers 1`. Treat pruning/re-engagement as the owner's call and
   report the cluster plus the real health metrics instead of "N agents failed".

## Repair

1. Back up: `cp members.json members.json.bak-$(date +%Y%m%d%H%M%S)`.
2. Truncate to `text[:end]`; validate with `json.load`.
3. Kill the appender PIDs explicitly (from `ps`). Do not `pkill -f python` — it can kill the gateway
   or the agent itself and is blocked by safety guards.
4. Repair **every** invalid `members.json` under `~/.gemini` (there are many stale conversations).

## Recurring guard

`scripts/swarm_guard.py` runs over SSH and: validates/repairs **every `*/swarm/*.json`** (`members.json`,
`plan.json`, `swarm.json`, and the builtin `sidecar.json`), checks the `agy` process is alive, checks
`board.jsonl` is advancing (state in `/tmp/swarm_guard_state.json`), and kills `/tmp/poster_*` broad
appenders. It prints nothing when healthy, so run it as a 10-minute `no_agent` cron with `deliver: origin`;
failures surface as the only output. A silent guard is indistinguishable from a dead cron job — emit a
one-line heartbeat (`heartbeat <stamp> ok=N acted=0 bad=0`) so an empty log is not ambiguous and a rising
`acted` is the runaway signal.

```bash
python scripts/swarm_guard.py --verbose   # one-off check with an OK line
```

## When `agy` is absent (AGY DOWN)

An absent `agy --dangerously` process is an *outage*, not a corrupt roster. Diagnose the two blockers
before proposing any autostart, because both make a supervisor crash-loop:

1. **Signed out.** `agy -p "reply OK"` prints `Error: authentication required. Run 'agy' to log in,
then retry`, and `agy models` prints `Please sign in to view available models`. `agy conversations list`
still works (local read), so it does *not* prove auth. `agy` has no `login` subcommand — the only flow
is the interactive TUI's paste-code OAuth (`tmux new-session -d -s agy-login agy`, select Google OAuth,
`tmux capture-pane -p -J` gives the URL; a human pastes the code). The paste-code flow redirects to
`antigravity.google/oauth-callback`, so no SSH tunnel is needed.
2. **Gateway key drift.** `~/.config/agy-litellm/env` can still hold litellm's demo key `sk-1234`
while `:4000` runs a long master key from a drop-in; every agy request then gets
`401 Invalid proxy server token passed`. Compare lengths/sha256 only — never print keys — against
`/proc/$(pgrep -f litellm | head -1)/environ`, and rewrite the env line from that value with a timestamped
backup. Verify with `GET /v1/models` (expect 200 and the target model id).

Also check *why nothing restarts it*: `agy_hourly_compact.sh` exits 0 on `NO_AGY` **by design** (it
compacts, never starts), and the only agy unit, `antigravity-cli-daemon.service` (`agy remote-control
serve`), exits 3 with `not signed in` and is pinned by `RestartPreventExitStatus=3` — so it is not the
swarm session and will never bring it back. A staged supervisor should start
`~/agy_start_hourly.sh` **inside tmux session `agy-hourly`**, because that is the session name the
compactor looks for; starting `agy` as a plain `Type=simple` service makes the compactor's fallback path
spawn a second instance and corrupt the conversation.

## Alarm noise

The guard runs every 10 minutes; printing the same `AGY DOWN` line each tick is ~144 messages a day and
is what gets it muted. Keep detection and cut repetition: emit on a *changed* issue set, re-emit the same
set every few hours, print once on recovery, and always print with `--verbose`. A guard that goes
completely silent is indistinguishable from a dead cron job.

## Pitfalls

- `pkill -f python` is dangerous and blocked; kill explicit PIDs from `ps`.
- The "failed members" count can be stale or inflated by injected records; the roster is authoritative
  only after it parses.
- Two key-sets in `members.json` are normal (coordinator-added members carry `added_by`); do not "fix"
  the ones without it.
- A second repair racing the swarm is safe — parse failure blocks all tools anyway — but always back up.
- Board posts are free text; they belong in `board.jsonl`, never in the roster.
- A guard scoped to `members.json` alone reports "0 unrepairable" while `plan.json` and the Swarm UI's
  `sidecar.json` sit corrupt on disk. Cover every `*/swarm/*.json`, and mutation-test the widened pattern
  (append board text to a copy, confirm it is repaired) before trusting it.
