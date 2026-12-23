---
name: wedged-sessions
description: Detect and flag Hermes desktop/local sessions wedged by a lost (unknown) turn admission. Use whenever the user reports a chat that shows a timer/counter with no reply, messages that never run, "hello? youve gone idle", a session stuck after a gateway restart/crash, paused unknown_execution in logs, or asks to check for stuck/wedged/dead sessions, lost turns, or why queued messages never execute. Also run proactively after any gateway restart or unclean kill.
---

# Wedged sessions — detect, flag, and (only with owner OK) resurrect

## The failure mode

When the gateway dies or restarts mid-turn, the in-flight admission in
`state.db:session_admissions` is fenced **`unknown`** (its outcome is
unknowable). The gateway (`gateway/session_authority.py _claim_next`) then
**refuses every subsequent turn** for that session while any `unknown` row
exists. New messages queue behind it forever; the desktop shows only a bare
timer; Stop+resend does not help — the head of the queue never moves. Log
signature: `paused: unknown_execution`.

Key distinctions:

- `unknown` = **wedged**. Never clears itself. Needs explicit discard.
- `started` = a turn is **actively running**. Healthy — do not touch.
- `queued` behind an `unknown` = stranded user/cron messages (the data loss
  risk sits here, not in the lost turn itself).

The sanctioned remedy is `hermes sessions discard <session_id> --admission
<admission_id> --yes` (same RPC as in-chat `/discard`). Discarding
acknowledges the lost turn — **its input is NOT replayed** (by design) — and
queued followers then run in order. The wedge class is tracked upstream (see Filed upstream).

## Step 1 — Detect (always first, read-only)

Run the bundled detector (opens `state.db` with `mode=ro`; cannot modify
anything):

```
python "%LOCALAPPDATA%\hermes\skills\wedged-sessions\detect_wedged_sessions.py" --md "%USERPROFILE%\diag\wedged_flag_report.md"
```

- Exit code `0` = no wedged sessions. Exit `1` = wedged sessions found.
- `--json` for machine-readable output. `--db <path>` if `HERMES_HOME` differs.
- On Windows, the Hermes-bundled interpreter
  (`%LOCALAPPDATA%\hermes\tools\python-*\python.exe`) is the reliable choice.

## Step 2 — Flag and report (before any action)

Present every wedged session to the user with:

- session **title** and full **session_id**
- the lost turn: seq, generation, admission_id, and its text
- **what is queued behind it** — count, and split user vs automation/cron;
  quote the first few queued texts so the user can judge what would run if
  discarded (cron entries will fire on unblock; user entries like
  "abort now" may be stale)
- the exact remedy command per session

Then **stop and wait for the owner's decision per session**. Never discard
silently, never bulk-discard a queue you have not shown the user. The queued
items are the user's work product — unblocking runs them, possibly stale.

## Step 3 — Remediate (only after explicit owner confirmation)

```
hermes sessions discard <session_id> --admission <admission_id> --yes
```

Give the CLI a closed stdin when you spawn it from code (`stdin=subprocess.DEVNULL`, `creationflags=CREATE_NO_WINDOW`). With an inherited open pipe it waits forever even though `--yes` was passed (measured: killed after 180 s; same command finished in ~6 s with `/dev/null`). It is not slow, it is waiting on input.

One session, one admission at a time. Verify after each:

1. Re-run the detector — that session's `unknown` must be gone.
2. **Verify the queue is actually draining from `state.db` — cheaper and more decisive than tailing a log.**
   Read-only, no log parsing: `SELECT MAX(timestamp) FROM messages WHERE session_id=?` (a message under a
   minute old) and `SELECT status, COUNT(*) FROM session_admissions WHERE target_session_id=? GROUP BY
   status`. The healthy post-discard shape is `started 1 / queued N / terminal M`: the head turn is running
   and the rest drain serially. `started 0` with a full queue and no new message for minutes is a second
   wedge, not a drain — re-run the detector before assuming success.
3. **A long queued tail is normal after unblocking, not a failure.** 31 followers draining one turn at a
   time can take an hour; report the count and the expected wait instead of discarding again (each discard
   consumes a real admission).
4. If a queued user message is now stale (e.g. "abort now" from hours ago),
   tell the user it is about to run so they can stop it in-chat if unwanted.

Note: discarding an `unknown` whose queued followers include the *current*
conversation you are running in will unblock this very session next turn —
fine, but say so before doing it.

## Step 4 — Handoff (when the owner defers)

If sessions stay wedged pending review, write a handoff MD (see
`%USERPROFILE%\diag\hermes_wedged_sessions_handoff_2026-12-08.md` for the
format): per session — title, full id, lost-turn details, full queued list
with admission ids, remedy command, and the detector invocation — so another
agent can resurrect without re-deriving anything. Mention the flag report
path from Step 1.

## Evidence pack for an upstream report

When the user asks you to raise an issue or attach more evidence, prove the wedge with these read-only
reads instead of describing it:

```sql
-- 1. per-session state: the wedge shape is unknown 1 / queued N / terminal M
SELECT status, COUNT(*) FROM session_admissions WHERE target_session_id=? GROUP BY status;
-- 2. the blocking row and the epoch that owned it
SELECT seq, admission_id, owner_epoch, generation FROM session_admissions WHERE status='unknown';
SELECT * FROM runtime_epoch;   -- owner_epoch < current epoch => a gateway restart fenced the row
-- 3. how stale the chat is (the UI shows nothing because no turn can start)
SELECT title, last_activity_at, last_activity_description FROM sessions WHERE id=?;
```

Then count the log signature (`grep -c "<session_id>.*paused: unknown_execution" logs/gateway.log`) and
quote 3-6 timestamped lines. State the ask explicitly: surface the `unknown` state with a Discard button,
a queued-count badge, bulk discard and/or auto-expiry, and show queued messages before dropping them.

Schema gotchas that cost time:

- `sessions` has `last_activity_at`, not `last_activity`.
- `conversation_generations` is keyed by `(source, session_key)`, not `session_id`.
- `session_admissions` has no timestamp column; use `seq` order and correlate with `messages.timestamp`.
- Queued text lives in `payload_json`: `$.text` for a user message, `$.local_automation_v1` for a cron one.

Post with `gh issue comment <n> --repo <owner>/<repo> --body-file <file.md>` (a file avoids quoting long
bodies), put the full evidence in ONE issue, and cross-reference it with a one-paragraph summary from the
related issues rather than duplicating the block.

- **State the exact version AND release channel in the first line of every upstream report — `hermes --version`
  prints both, and "v1.0.3, git install" is incomplete without the channel.** Quote its full self-report
  (`Hermes Agent v1.0.3 (2026.9.24) · stable · local <sha>`, plus install method and Python version). If a second
  build of the app is installed side by side (a packaged `WindowsApps\NousResearchInc.HermesAgent_<ver>_x64__<hash>`
  next to a git install), name it too and say which one the serving gateway runs — traceback paths quote the
  packaged payload path while the config's owner is the git install, and a maintainer who spots that mismatch
  without an explanation will triage the wrong build. `pyproject.toml` is a `0.0.0` placeholder in some installs,
  so never quote it as the version.
- **Comments are editable — when a reviewer says a required field is missing, PATCH the existing comment instead of
  posting a second one.** `gh api -X PATCH repos/<o>/<r>/issues/comments/<id> -F body=@<file>` keeps one clean record
  per issue; appending another comment for a field you forgot fragments the evidence across threads. Re-read the
  comments afterwards and confirm the added line is present in each.

## Adjacent failure: `/compact` refuses with `runtime_coordination_required`

Different lock, different remedy — do not confuse it with the `unknown` admission above. Here the session is
healthy and the turn runs fine; only compaction is refused, because the compactor wants **exclusive
coordination** on the session and another live runtime is holding it. The UI may surface it as
`revision_conflict`; the log carries the real token.

Diagnose in three cheap reads (no state.db writes):

1. `grep -n "runtime_coordination\|/compact" <hermes>/logs/agent.log | tail` — the exact refusal string.
2. Grep the same log for session ids: **two distinct `local-…` ids active within minutes** means a second
   chat/tab (or a `/loop` worker) is attached to the store. That is the holder.
3. Count live Hermes processes; a background loop that keeps re-spawning blocked work keeps re-attaching.

Remedy order — least destructive first:

1. Stop the running loop (`/loop` wakeups re-attach a runtime every cycle).
2. Close the other chat/tab.
3. Retry `/compact`.
4. If it still refuses, start a `/new` session rather than fighting the lock — but **preserve state first**:
   write a compact ledger of the session's open items to disk and attach it to a card, so nothing lives only
   in the transcript you are about to abandon.

Hard rules:

- **Never kill Hermes processes to free the lock.** The agent's own process ancestry runs through the gateway,
  so `taskkill`/`kill` on the app takes the running session down mid-turn and can leave the store worse.
  Check image names before any such command and never let one ride along in a verification cell: the desktop runs
  **`Hermes Agent.exe`**, so `taskkill /IM hermes.exe` (the CLI's image name) matches nothing and proves nothing
  about whether anything was hit — verify liveness afterwards from process start times plus fresh `gateway.log`
  lines, not from the kill command's exit status.
- **A multi-GB `state.db` (plus a large `-wal`) makes any rewrite slow and a compaction more likely to fail.**
  Reclaiming it needs the gateway *stopped* (`hermes sessions optimize`) — running that from inside a session
  aborts the VACUUM when the agent's own process dies. The safe offline win is deleting dead admission
  receipts (rows in `state_meta` for sessions that ended via `startup_orphan_reap` / `ws_orphan_reap`), which
  is hundreds of MB on a store that size. Schedule it as a separate offline job, not mid-conversation.

## Compressing an idle chat (not a wedge — the opposite problem)

A chat that is huge but healthy shows the same symptom the user calls "jammed": a long transcript, slow turns,
no obvious progress. The difference is measurable before you touch anything — if `MAX(messages.timestamp)` for
that session is under ~10 minutes old, the session is **running turns**, not wedged. Check that first; do not
compact a live session.

The only per-session compression path is the CLI resume with the slash command (there is no
`hermes sessions compact`):

```
hermes chat --resume <session_id> -q "/compact"
```

It prints the only numbers that matter:

```
🗜️ Compressed: 179 → 27 messages
Approx request size: ~135,496 → ~35,866 tokens
```

Rules that decide whether this works:

- **Measure tokens, not message rows.** Compaction *appends* a summary, so `COUNT(*) FROM messages` **grows**
  (+20-30) while the request shrinks 40-75%. Reporting the row delta reads as "nothing happened" when the
  chat actually dropped from 135k to 36k tokens.
- **Only idle sessions.** On a session with a draining queue the call blocks until the turn finishes and hits
  your subprocess timeout (~230 s measured). That timeout is *not* a failure: the session had 0.3 min-old
  activity and 29 existing compaction markers — it was busy, so leave it and let
  `compression.idle_compact_after_seconds` compact it once it idles.
- **Pick the biggest idle chats first** — query `GROUP BY session_id HAVING last < now-15min AND n > 250` — and
  skip anything the gateway is actively serving unless it has been quiet for a while.
- **An already-compact chat compresses almost nothing** (128 → 126). If the ratio is under ~10%, it was
  maintained already; say so instead of implying a win.
- One target per tool call with its own timeout: a batch of three can exceed a single call's budget and lose
  the results of the ones that finished.

## Adjacent symptom: "I can't paste / queue up work while a turn is running"

Distinct from a wedge — this is the NORMAL serialized admission path, not a jam. The desktop and CLI
process one turn per session at a time; a message pasted/submitted while a turn is running is admitted and
held as status=`queued` in `session_admissions`, and runs after the active turn's lease ends. There is no
data loss, but there is often NO visible "queued" affordance, so a paste during a long turn reads as
"ignored."

Diagnose before concluding anything is broken:

1. Run the detector (Step 1) — `wedged_session_count: 0` rules out the `unknown`-admission wedge entirely.
2. Query the admission table directly: `SELECT seq, status, target_session_id FROM session_admissions ORDER
   BY seq DESC LIMIT 8`. A `queued` row for the session you are testing, alongside `started` rows for the
   running turns, confirms the paste was captured and will run. `terminal` rows are finished turns.
3. If the user's paste is `queued` and `started` turns are draining, the system is healthy — the gap is
   purely observability (no badge/count on the input, no confirmation the paste is queued).

Disposition: do NOT treat this as a wedge, do NOT discard admissions, do NOT restart the gateway. This is
by-design serialization. Report that the message IS queued and will run after the current turn; if the user
wants it sooner, they may Stop (resend) — noting each discard consumes a real admission. This UX gap
(desktop/CLI hiding the queued state) is an upstream issue, not a session fault.

## Adjacent symptom: replies vanish from the transcript while the user is typing

The user says "when I type, your last responses disappear". This is neither a wedge nor compaction, and the three are
distinguishable in about a minute. Do not restart the app before running these checks — the messages are on disk.

1. **Rule out a wedge**: run the detector (Step 1) and check `MAX(messages.timestamp)` for the session. Fresh
   activity means turns are running; a wedge has no progress at all.
2. **Rule out compaction**: `SELECT COUNT(*) FROM messages WHERE session_id=? AND timestamp>? AND compacted=1`
   over the last hour. A session can carry tens of thousands of historical `compacted=1` rows while compacting
   **zero** messages during the incident — that rules compaction out cleanly.
3. **Look for the supersede signature** in `logs/agent.log`:
   `Interrupt requested (hard): background review superseded`, followed by
   `Turn ended: reason=interrupted_during_api_call(background_review_superseded)`. Sending a message while a
   long tool chain is in flight is what triggers it: the new live turn hard-interrupts the old stream, and the
   partial assistant output stops being rendered.
4. **Measure whether the content was persisted AT ALL — never assume it was.** The decisive check is content LENGTH, not
   the flag:

   ```sql
   select sum(length(coalesce(content,''))=0) empty,
          sum(length(coalesce(content,''))>0) nonempty, count(*)
   from messages where session_id=? and display_kind='hidden' and role='assistant';
   ```

   Measured on one session: **125 hidden assistant rows, 125 of them length 0 (100%)**, and **123 of the 125 sit
   immediately before a `user` row** (`on u.id = m.id + 1`) — that is the operator's "I typed and it vanished",
   row for row. The streamed partial text never reached the database. The grouping query alone (`NULL` or
   `interrupted` `finish_reason` plus `display_kind='hidden'`) proves a turn was cut; it does NOT prove text survived.
   Two hypotheses this rules out cheaply: `display_identity` / `display_order` / `message_uid` are all populated and
   equal the row id on these rows (so not the identity-skew class), and a session can carry 10k+ historical
   `compacted=1` rows while compacting zero during the incident (so not compaction).

Disposition: **this is real loss of the partial reply, not a render gap.** A zero-length `hidden` row *replaces* the
in-flight assistant message, so switching chats, restarting, or waiting re-syncs a view that has nothing to show.
The only real mitigations are behavioural — let a turn finish before sending (the send is the trigger) and keep very
long sessions smaller with `/new` so a cut turn costs less. Report upstream as data loss with the empty-row evidence,
not as a render bug, and state the ask precisely: on `interrupted_during_api_call(...)` flush the already-streamed
text into the assistant row with `finish_reason='interrupted'` instead of writing an empty `display_kind='hidden'`
placeholder. For contrast, `display_kind='failed_turn'` rows ARE surfaced to the user and are never reported as a bug
— the hidden+empty combination is what makes interrupted turns read as disappearances.

## Adjacent symptom: the answer IS on disk and complete, yet the user saw nothing

The **opposite** shape from the empty-hidden-row case above. Here the assistant row is full (measured: a 2,772-char
row persisted while the transcript rendered nothing and the user reported the reply as vanished), so nothing was
lost — it was never re-sent. Two lines in `logs/gateway.log` decide the diagnosis:

```
INFO gateway.run: Suppressing normal final send for session <s>: final delivery already
confirmed (streamed=True previewed=False content_delivered=True).
WARNING gateway.run: Normal final-send NOT suppressed despite active stream consumer for
session <s>: streamed=False previewed=False content_delivered=False ... — possible duplicate send
```

The first means the gateway counted the stream as delivered **with no client ack** and skipped the redundant full
send — so a desktop that drops the stream mid-turn leaves the only painting path suppressed. The second, minutes
apart on another session, shows the same flag wrong in the reverse direction; treat `streamed` /
`content_delivered` as unreliable bookkeeping, never as proof the user saw the text.

Procedure:

1. `select role, length(content), timestamp from messages where session_id=? order by rowid desc limit 6` — a
   NON-empty assistant row at the reported time means generated and persisted: this is a render/suppression bug,
   not a model or provider failure. Do not chase an `APIConnectionError` sitting in `errors.log` in the same minute;
   it usually belongs to a different session (check the `provider=`/`base_url=` triple before believing it).
2. Re-deliver the text — it is intact on disk. Nothing needs recovering; say plainly that it exists rather than
   apologising for a loss that did not happen.
3. The same session can show a second shape: the turn is cut **between its last tool call and the assistant
   text**, so the transcript keeps the reply truncated after its first paragraph plus an orphan-recovery notice
   reporting the tool effect as UNKNOWN. Same evidence, same disposition.
4. Report upstream quoting the suppression line, with the ask: gate final-send suppression on a client ack, or
   re-send when `previewed=False` has no ack, so the failure self-heals instead of going silent.

Do NOT discard admissions and do NOT restart the gateway — the session is healthy and the answer already exists.

## Adjacent symptom: every turn refuses with "this chat can't use the API key it was started with"

A fourth shape that looks like a jam and is NOT one: each turn in the chat immediately returns an assistant
message saying the chat can't use the API key it was started with any more, that an open chat never switches
keys on its own, and that `/retry` fails the same way. The session is **healthy** — it is the chat's provider
binding that is dead — so the detector reports zero wedged sessions and the admissions table shows no queue.

Read it as: **the chat is unrecoverable in place.** The binding is per-chat and immutable, so Stop/resend,
`/retry`, and relaunching the app are all dead ends; only a NEW chat (`/new`) runs again, and it costs nothing
because the transcript stays readable. Three checks to say that with evidence rather than opinion:

1. Run the detector — `wedged_session_count: 0` rules out the `unknown` admission.
2. The refusal lines are *assistant* rows in the transcript, repeated, with no tool calls between them — not a
   timer, not a queued user message. That is a refusal being returned, not a turn being blocked.
3. Find the refusing provider in the backing app's own health record rather than guessing (for an
   OpenMausBot-backed bot: `providers/ai-checks.json` → `state:"failed"` plus the provider's message, e.g. an
   out-of-credits 402). A 401/402 there is a standing condition, not a transient.

Disposition: report the cause, tell the user the only exit is a new chat, and do NOT discard admissions (each
discard consumes a real one) and do NOT restart anything. When the user has moved the work into a fresh
session, the takeover task becomes reporting state, not repairing it — see `openmausbot-multi-device` for the
live-state reads when the dead thread belongs to a bot.

## Adjacent symptom: a recovery loop hammering one retired session (`receipt refused: storage_unavailable`)

A fifth signature, found by log triage rather than by a user complaint, and easy to mistake for a wedge:

```
WARNING gateway.session_local_recovery: Local session local-<id> receipt refused:
storage_unavailable at local_receipt:133
```

Repeated for ONE session, potentially for hours (measured: 1,505 lines on a single session across 13 h, while
that session also received real `loop wakeup` injections). Quantify before interpreting — the count, the first
and last timestamps, and whether it is one session or many:

```python
ms = re.findall(r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d+ WARNING gateway\.session_local_recovery: .*$",
                open(logs/"gateway.log", encoding="utf-8", errors="replace").read(), re.M)
len(ms), ms[0][:10], ms[-1][:10], collections.Counter(m.split("session ")[1][:40] for m in ms)
```

Disposition:

- **This is an upstream defect, not something to repair from a session.** It is tracked (see Filed upstream);
  the useful contribution is a measured evidence comment, not a local workaround.
- **Do not claim causation between this loop and blank replies.** They co-occur, but the receipt path and the
  delivery path are different code; state it as a triage question (missing stamp vs the store refusing the
  write under lock contention) and hand over the tie-breaker data you do hold — `state.db` size, `-wal` size,
  and whether `auto-maintenance` / `fts_rebuild` / `quarantine` lock files are present.
- The same window often carries `ERROR gateway.session_authority: Admitted turn <id> failed`
  (`session_authority.py` → `session_finite.py`); quote it as supporting detail in the same report, not as a
  separate issue.
- Asking for a clean restart does not clear it (the retry is keyed to a session that storage no longer serves),
  so do not propose one as the fix.

## Triggers / when to run this unprompted

- User: "timer with no reply", "message sent, nothing happens", "Stop then
  resend works", "hello? youve gone idle", any session that looks dead.
- User: "I can't paste/queue work while it's running" — verify serialized `queued` admission before any fix.
- User: "my last messages disappeared when I typed" — see the vanish section: superseded turn, not a wedge.
- User: "your response disappeared!", or a reply visibly stops mid-paragraph — run the persisted-row check first:
  a full row on disk plus a `Suppressing normal final send ... content_delivered=True` line means a delivery bug,
  not a wedge and not a lost answer.
- User: "this chat kept getting an error", "can't use the API key it was started with", "/retry fails too" —
  see the key-refusal section: dead provider binding, not a wedge; only `/new` recovers.
- After any gateway restart, crash, SIGKILL, or app update.
- Before declaring a session "just slow" — wedged ≠ slow; wedged never runs.
- `/compact` refusing to run (`runtime_coordination_required` / `revision_conflict`) — see the adjacent section:
  the turn is fine, the lock is held by another runtime.
- A `state.db` in the multi-GB range when turns feel slow or compaction fails.

## Filed upstream

NousResearch/hermes-agent: the canonical wedge bug is **#139532** (open).
**#166246** (desktop banner + Discard button) was closed as a duplicate of it,
and **#169377** (queue visibility + bulk discard) is open separately. The
receipt-refusal recovery loop above is **#155582** (open); the delivery-suppression
shape is **#155871** with the orphan-reap variant cross-linked at **#122507**. Until a
fix lands, this skill + `hermesm` diagnose (option 9) are the detection path,
and the CLI discard above is the repair path.
