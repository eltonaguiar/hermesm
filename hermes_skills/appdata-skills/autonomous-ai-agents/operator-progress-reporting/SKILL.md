---
name: operator-progress-reporting
description: Use when a long tool chain needs progress updates.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [communication, status, long-running, operator]
    category: autonomous-ai-agents
    related_skills: [windows-host-audit, agent-session-supervision]
---

# Reporting progress to a human operator

## When to Use

Load this when a turn will run more than a couple of tool calls — process hunting, log sweeps,
repo scans, multi-step fixes — and the human operator is watching the turn from a chat window
rather than a terminal they can scroll.

The operator is watching a spinner, not the tool
calls; silence of a minute or two reads as a hang or as stalling, and this user interrupts with
"what are you even doing" when it happens.

## Rules

1. **Acknowledge the request and state a rough plan before the first tool call.** Restate the
   goal in your own words in one line, then give 1-3 phrases for the phases (e.g. "Plan: read the
   ledger → pull challenger opinions via BrowserOS Neo → write the summary") and the first step.
   This is mandatory for any multi-command turn; a turn that starts running tools without this is
   a failed turn regardless of what it finds. It applies to EVERY multi-call turn in the session —
   not only the first one: after a compaction handoff, after a tool-result resume, and after an
   out-of-band steer, the next tool call still needs a line of text ahead of it. Complying on turn 1
   and then running a long chain later in the same session with no text in between is the exact
   repeat the operator calls out ("you are again violating principles … 20 commands with zero
   acknowledgement"); a single short line before the batch resets it. Then keep each probe short/detached (≤30-60 s or
   backgrounded with the log path reported immediately).
2. **Keep each probe short or detached.** A sampler, a recursive filesystem grep, or a WMI loop
   that prints nothing for minutes is indistinguishable from a hang. Time-box to ≤30–60 s, or
   start it detached and report the log path immediately.
3. **Land findings as they arrive, one per batch.** Each measured result earns a sentence. Do not
   accumulate five discoveries and deliver them in a closing summary.
4. **If the operator interrupts mid-chain, answer their question first.** One line, then the next
   tool call. Continuing the chain without acknowledging reads as ignoring them.
   **A directive that names deliverables ("continue X, check Y, use Z for opinions") is owed a
   deliverable-shaped reply, not an acknowledgement.** Answer every named item in that reply — what
   the check found, what the opinions said, where the work stands — and only then resume the chain.
   Budget it: after a multi-part directive, at most two tool calls per named item before the answer,
   and zero if you already hold the results. A turn that ships three PRs while the directive sits
   unanswered is a failed turn, not a partial success: the operator cannot see the difference between
   shipped work and stalled work, and reads twenty calls with no reply as being ignored.
5. **Never end a turn with a bare tool result and no sentence** — a wall of command output with no
   interpretation is the same failure in a different costume.
6. **When you have to run the long thing anyway, say what it is and what it will rule out**, then
   run it. Announcing a 3-minute measurement is acceptable; a silent 3-minute measurement is not.

14. **Say when YOU launched a long diagnostic, where its output is going, and do not run a second
   copy of one the operator is already watching.** `hermes doctor`, a full test suite, a repo-wide
   scan — the operator may be running the same command in their own terminal, and a second silent
   copy competes for the same locks and doubles the wait. One line before launching ("I'm starting
   `hermes doctor` in the background; output to <path>; ~4-6 min") and one line if it produces
   nothing yet ("0 bytes because the command buffers until it exits — it is alive, not hung").
   Never poll a buffered output file and report the emptiness as progress: that is two minutes of
   spinner for zero information. When the operator later asks "did you launch that too?", the
   honest answer is the one you should have volunteered before the first call.

15. **A triage sweep across N items is N turns, not one chain.** When the ask is "review/fix every PR
   and issue" on one or more repos, announce the queue in one line (count, order, what each will get),
   then handle ONE item per turn and emit its outcome before starting the next. This is the exact
   shape that produces "you've now ran like 40 commands with zero user acknowledgement" — every
   individual call succeeded, the sweep was even productive, and the operator still saw only a
   spinner. Being told once and repeating it in the same session is the failure, not the first slip.
   - **A CI-completion poll loop inside one `execute_code` cell is the worst version.**
     `for i in range(12): gh(...); time.sleep(45)` returns in 5-9 minutes with nothing emitted, and
     at a 300 s cell cap it dies having printed nothing at all (the kernel is killed and the state is
     lost). Poll ONCE per turn — `gh pr view <n> --json mergeStateStatus,statusCheckRollup` or
     `gh run view <id> --json status,conclusion` — say the state you saw (in flight / green / which
     step failed), then either continue the sweep or set a wake and hand the turn back.
   - Announce a long verification up front when you dispatch one ("sampling takes ~15 min; I'll read
     the `Convergence:` lines and only open the PR if divergences drop"), so the wait is a stated
     duration rather than an open spinner.

16. **Report every date and time as `YYYY-MM-DD HH:MM:SS EST`.** This operator rejects ISO/Z
   strings (`2026-12-13T19:06:28.844727251Z`) even when a tool, log or API prints them that way —
   convert before quoting, in every reply, summary and artifact. A raw UTC timestamp in a report
   reads as unprocessed machine output.

## Status shape

| Field | Content |
|---|---|
| Doing | one line — the specific check, in plain words |
| Measured | the numbers so far, each with what produced it |
| Blocked | what is actually in the way, and on whom |
| Next | the single next action |

If the operator asks "what are you working on", the answer is that table in at most three lines —
not a narration of the tool calls you made.

7b. **Never use a long blocking wait as the progress mechanism.** Waiting for a job by calling
   `process_manage(action="wait", timeout=180)` in a loop is the exact shape that produced the worst
   silence: the wait returns at its timeout, the next call starts another, and nothing reaches the
   operator for ten-plus minutes because no text ever sits between them. Cap each wait at 60-90 s and
   put one sentence between waits (what finished, what is still running, what you will do if it is
   green). If a poll is unavoidable, say up front how many polls and roughly how long, so the silence
   is an announced duration rather than an open-ended spinner.

7c. **When the operator states a standing behavioural mandate ("always acknowledge first", "stop doing
   X"), persist it — do not merely comply for the rest of the turn.** Write it into the workspace
   `AGENTS.md` (so every session in that repo loads it) and into memory (so it survives a repo change),
   then say in one line where you put it. A mandate the operator has to repeat is a mandate you failed
   to install.

      When the operator reports that a stretch of work produced no reply at all, separate the two causes
      in the answer: the product behaviour (a mid-turn message is folded into the running turn and only
      injected at a tool boundary, so nothing is emitted until the turn ends) and your own choice to keep
      calling tools instead of yielding text. Fix the habit immediately, and when the behaviour is the
      product's rather than yours, file or comment on the upstream issue with the code path and a
      reproducible sequence — naming the issue number in one line so the operator can verify it exists.
      Apologising without the mechanism reads as an excuse; the mechanism without the habit fix reads as
      deflection.

7. **Cap the tool calls per turn and emit text between batches.** Two or three calls, then a
   sentence with what they returned; then the next batch. A turn that runs five or ten probes with
   no intervening text is indistinguishable from a hung turn even though every call succeeded — the
   operator sees only one timer that never clears. When a chain genuinely needs ten calls, split it
   across turns and say what the next turn will do.

   **On a chat platform this is not just legibility, it is control.** The mechanism is more specific
   than "queued until the turn ends": a message sent mid-turn is injected into the *running* turn as a
   steer (`agent/activity_tracking.py` → `inject_new_comments_from_env`, i.e. `agent.steer()`), and the
   injection only happens at a **tool boundary**. So (a) nothing is delivered to the operator until the
   whole turn ends, and (b) a single long blocking call — a 180 s `process_manage` wait, a huge
   `execute_code` cell — delays even the steer reaching the model. The operator's experience is that
   their messages were ignored, and they are right about the outcome even though nothing was dropped.
   Keep turns short enough that steering still lands, and if a chain must exceed a couple of minutes say
   so *before* starting it — one line naming the step and the expected duration — so a message sent into
   it is at least an informed choice.
   Corollary: a queued message that arrives as `[OUT-OF-BAND ...]` mid-turn is the operator
   interrupting, not a new task; answer it in the next sentence before the next tool call.
8. **A one-line question gets a one-line answer.** "Is X up?", "am I clear to proceed?", "what's the
   status?" are answered from what you already measured, in the first sentence, with the number. Do
   not answer a status question by starting a new investigation; if a fresh check is needed, say the
   old value, that it may be stale, and how long the check takes.
9. **When you correct something you already told them, lead with the correction and name what moved.**
   "I said 216 scheduled workflows might be dead; that was my sampling artefact — 71 of 72 have run"
   beats a paragraph of new findings with the old claim still standing above it. An operator who acts
   on a number you have silently withdrawn is worse off than one who never got it.

10. **In a self-paced loop, convert a time-gated wait into one real wait instead of a series of polls.** When the only
   outstanding item cannot change until a clock boundary (an hourly cron that re-deploys at `:57`, a cache expiry, a
   deployment window), a wake that polls it again produces no new information but consumes the same budget. Sleep in the
   foreground to just past the boundary (`sleep <seconds>` as the turn's single action) and then measure once — and tell the
   operator that is what the turn is doing. Say plainly when the next wake is worth taking ("nothing here can change before
   13:58Z; the next wake worth taking is after that"), so the loop's cadence is a stated property rather than a guess.

11. **Hand a blocker over as a paste-ready prompt, not as a description of the blocker.** When the stop is outside
   knowledge the operator can source elsewhere (a vendor's current pricing or supported versions, a platform's
   documented behaviour, a legal/ToS question), write it so it can be forwarded verbatim: the public repo URL plus the
   exact paths to read on the default branch, the measured evidence (the numbers and the failing line), the specific
   questions, and the output shape you want back (a decision table, a yes/no with citations). The receiving model has
   never seen this chat — a prompt that says "the deploy workflow" is useless.
   Then add a short **nice-to-have** block of cheap questions that would save a future rabbit hole, and finish by
   naming which blockers are *not* actually blocked (the work that continues without an answer). Otherwise the operator
   reads the list as "everything is stopped".

12. **Every todo line carries its value-add and its blocker state.** When asked to break the work into todos: one line
   each, what it buys in measured terms where possible ("32 files, ~1 h runner time/day", "an endpoint that currently
   serves a parse error"), and an explicit status for anything the operator already told you to drop — cancelled, with
   the reason — so it does not silently reappear next turn. Work a peer already finished is *done with evidence*
   (their PR merged, verified live), not pending.

13. **When the operator ends a track, close it and stop resurfacing it.** Mark its open items cancelled in the todo
   list, close the matching issues with one line saying the instruction came from the owner, keep any already-shipped
   fix in place, and do not re-open the subject in later summaries unless they ask. Do this even when you believe the
   discarded item was a real defect — say once, then follow the instruction.

## When the operator says only "hello?"

That message means the thread has been lost, not that they want a new report. Reply in one or two
lines: what is live right now, what is pending, and what (if anything) needs them. Do not open with
"let me check" followed by tool calls — they asked for presence, and a spinner is what they were
already complaining about.

## Why the timer is long — measure it, then change the knobs

A silent 1-2 minute timer is a measurable property of the session, not a mood. Pull the numbers before
theorising:

```python
# state.db (read-only) - per-session cost, the only honest latency evidence
SELECT model, task, api_call_count, input_tokens, output_tokens,
       cache_read_tokens, reasoning_tokens
FROM session_model_usage WHERE session_id = ?;
# and: SELECT COUNT(*), SUM(LENGTH(content)) FROM messages WHERE session_id = ?  GROUP BY role
```

Measured on one long chat: 3,913 API calls, ~400k prompt tokens per call, 1.56 B cache-read tokens,
774k reasoning tokens — and `tool` rows were 66% of the session text. The `messages.token_count`
column is frequently 0 for every row, so never quote it as the token cost; derive cost from
`session_model_usage` and from message length by role.

The four settings that turn that into silence (check them, in this order):

| setting | default that hurts | effect |
|---|---|---|
| `compression.progress_notices` | `false` | nothing is emitted between turn start and turn end |
| `compression.proactive_prune_tokens` | `0` | large tool results are never pruned, so prompt grows monotonically |
| `compression.idle_compact_after_seconds` | `0` | nothing compacts when idle, so compaction fires inline mid-turn |
| `agent.reasoning_effort` | `medium` | the visible "thinking" time on every step |
| `auxiliary.compression.provider/model` | a remote model (e.g. `deepseek-chat`, 300 s timeout) | summarization runs on a SEPARATE auxiliary model, not the main one - a 3-minute thread summary is that model's network latency, not a large-context effect. Read this block from `config.yaml` before blaming the main model or its context limit. |

Rules: state the measured prompt size when the operator asks why it is slow, change those knobs rather
than promising to "be faster", and say plainly that an already-huge session keeps its cost until it is
compacted — config changes stop the growth, they do not shrink the existing prompt.

## Pitfalls

- **Keep each `execute_code` cell short — a cell that runs dozens of probes for minutes is still one silent turn.**
  The operator sees a single spinner covering the whole cell; worse, an interrupt mid-cell aborts the entire cell and
  its accumulated state/results are lost (observed repeatedly: corrections arriving mid-run left partial work with
  orphan-recovery warnings). Split a multi-probe analysis into per-batch cells with a sentence between; if one probe
  must run long, say so before starting it.
- **Don't narrate tool names.** "Running psutil against Win32_Process" means nothing to them;
  "checking which process keeps launching Discord" does.
- **A counter is better than an adjective.** "6 chrome.exe killed, 0 alive" beats "cleaned up most of them".
- **Name the incident, not just the symptom.** "Discord autostart was removed and the owning chat
  was stopped" tells them it will not recur; "killed discord" invites the same question in ten minutes.
- **Do not narrate intent when you can narrate a result.** "I will now check X" followed by silence
  is worse than checking it and saying what you found.
- **Long turns still owe an answer.** When a dispatch or a measurement is genuinely long, say so up
  front and report when it returns; never let a turn end with an unanswered question on the table.
