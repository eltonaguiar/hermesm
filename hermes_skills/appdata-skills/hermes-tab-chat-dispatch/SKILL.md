---
name: hermes-tab-chat-dispatch
description: "Use when driving Hermes desktop tab chats from outside."
version: 1.1.0
metadata:
  hermes:
    tags: [hermes, dispatch, acp, sessions]
    category: autonomous-ai-agents
---

# Dispatching into Hermes desktop tab chats

Injecting a prompt into an existing chat, proving it landed, proving the chat is working, and keeping several chats busy continuously.

## When to Use

- An operator says messages to another chat were "ignored" and you need to prove delivery vs. execution.
- You must drive several named desktop tabs (a fleet) from one orchestrator session.
- A tab looks idle and you need a signal that cannot lie.

## Operator-facing rules (these govern every dispatch turn)

- Put the answer in the SAME turn as the work. A chain of tool calls that returns no sentence reads as a hang, however correct the calls were.
- Lead with the measured number (rows before → after, rc, seconds), then the method. Never lead with a plan.
- Never retry a timed-out dispatch inside the same turn. A timeout means "target busy", report it and move on.
- When the operator reports a state that contradicts your measurement, believe the operator first and go find the flaw in the measurement. In this class of task the measurement has been wrong more often than the operator.

## Channel chat as the control plane, worker tabs as the engine

**A cron job is itself a working injector.** `deliver` pointed at a session puts the job's output into that chat as a normal turn — observed in-chat as the picked-tracker digest arriving unprompted. For "have another agent put an instruction in this chat", a `no_agent` cron whose stdout is the instruction is the cheapest channel that needs no session writer, no API key and no input control; `hermes cron run <job_id>` fires it immediately instead of waiting for the next tick. Prefer it (or a kanban card) over scraping a tab composer.

A messaging-channel session (WhatsApp/similar) is the chat the operator opens on a phone and expects to
answer in seconds. Long tool chains there are the failure: a backtest, a CI wait or a multi-repo audit
blocks the channel for the whole run. Keep that chat for questions, answers and short dispatches, and
push anything that will take more than a couple of minutes into a worker tab.

- The operator can name the target ("dispatch this to that chat"), or you pick the longest-idle tab whose
  title matches the domain. Confirm with `hermes_tabs.ps1 -Tabs`, resolve title → full session id, then
  dispatch with `acp_checkin.py` exactly as below.
- Write the prompt so the worker produces the answer *in its own chat* (artifact path + ≤5-line reply) and forbid pushing/PRs unless asked. Cross-chat state changes are invisible to the operator until they report back, so the originating chat should end with the measured delivery evidence (prompt row count + turn lease), not with "I told it to".
- **A "do NOT push" line in the prompt is a request, not a control.** Measured: a worker pushed a docs note to `main` while running a prompt that forbade pushing in its last line. Two consequences: put those constraints where they are enforceable (a repo/branch with no write access, or a target whose push rights you accept), and after the worker reports, list what actually changed (`gh api repos/<r>/commits?since=<dispatch time>`) instead of trusting the summary. When it did push anyway, say so in the report — the operator needs to know the tree moved.
- A channel session's title is the channel name, locked (`title_source=user`), so every thread eventually
  reads `WHATSAPP`. Rename it deliberately and keep the platform token as a prefix —
  `hermes sessions rename <full-session-id> "WHATSAPP — <topic>"` (positional: id then title). Verify by
  re-reading `sessions.title` for that id; the rename does not touch the tab label.

## The channel that works — with a 2026-12-13 correction

**UIA `-Send` title matching fails on unicode / em-dash titles (verified 2026-12-19):** `hermes_tabs.ps1 -Send -Session "WHATSAPP — antigravity ops"` (and similarly titled tabs) returned `RESULT=ERROR no session named '<title>'` for 3 of 3 idle tabs, while `-Tabs` listed them correctly — the script's internal name-matching breaks on the em-dash where the tab-strip enumeration does not. The `-Tabs` output also omits the state column on this build. **Do not retry -Send by title when it errors this way; fall back immediately to the `--resume` one-shot by FULL session id from state.db** (resolve title → id via `sessions.title`, keep the full id in every query). That route is immune to title encoding and does not depend on the UIA tree at all. Verify by message-row growth (before/after `count(*)`) rather than trusting the tool summary, and report rc + row delta + output tail per tab.

**On build `v1.0.3 (2026.9.24) stable`, `acp_checkin.py` FAILED for desktop sessions**: `session/resume` returned
`-32603 not_found` for two real desktop ids, and ACP's own `session/list` (JSON-RPC method `session/list`, not
`sessions/list`) listed only **1** session because it is cwd-scoped — the helper hard-codes `--cwd C:\Users\zerou`,
while resume needs the session's original cwd. Do not read that failure as "the chat is gone".

The route that DID work in the same session:

```
hermes chat -q "<message>" --resume <FULL_SESSION_ID> --oneshot --format text
```

Measured: exit 0, 12.5 s, model reply printed on stdout, session grew by exactly 2 rows (`user` + `assistant`).
Same queueing rule applies — a busy chat holds `session_turn_leases`, and a resume into it timed out at 180 s with
0 rows while `platform=kanban` owned the turn. Poll the lease and retry; a timeout is "target busy", never
non-delivery.

**Launch the CLI executable, not a Python module.** `python -m hermes chat …` dies instantly with
`No module named hermes` — the console script is a separate entry point, not an importable package. Resolve
it once (`shutil.which("hermes")`, or the install's `.hermes\bin\hermes.exe`) and hand THAT path to
`subprocess.Popen(..., creationflags=0x08000000 | 0x00000200)` with stdout redirected to a log; then read the
log tail after the first launch. The failure mode is quiet: the process exits in under a second, nothing is
written to the session, and a `poll()` of `None` read too early looks like "still working". A log line showing
`No module named …` or a usage block means the invocation was wrong, not that the target chat refused.

Two failure modes of the `--resume` one-shot, both cheap to hit when dispatching into a fleet:

- **Active session limit.** `Error: Hermes is at the active session limit (5/5). Held by: cli x3, gateway:api_server, gateway:local`
  means the resume was refused before the turn started (exit 1, nothing written). It is a capacity error, not a
  delivery problem: retry later. The retry pattern that works unattended is one background wrapper
  (`sleep <N> && hermes chat ... --oneshot -Q`) rather than re-issuing the call by hand each time.
- **The session's stored model may be dead.** `--resume` restores the model the session last used
  (`Model restored from session: <model>`), which can be a route that no longer answers. Override it on the
  resume command with `-m <live-model> --provider <provider>` instead of abandoning the chat.

Also expect a `hermes: a source update is unfinished; run 'hermes update'` warning on every launch when the install
has a pending source update. It does not block the turn; finish it with `hermes update` when no session is running
(see `hermes-update-repair`), not mid-dispatch. Full measured runbook, log paths, the other non-working routes and the `0.0.0.0:8642` exposure note:
`references/verified-dispatch-2026-12-13.md`.

```
python %LOCALAPPDATA%\hermes\scripts\acp_checkin.py \
  --session <full-session-id> --prompt "<text>" --timeout 180 --json
```

- Session ids are the FULL id from `state.db` (`local-<64 hex>` or `YYYYMMDD_HHMMSS_<8hex>`). A truncated id does not resolve.
- **Truncate ids only at print time.** A display table built with `row['id'][:34]` and then reused as a dict key or a query parameter returns zero rows for every session — `max(timestamp)` comes back `None` and the very next `strftime`/format raises on `NoneType`. Keep the full id in every structure you will query, shorten it only inside the string you print, and resolve title → id once with a prefix map (`[k for k in ids if k.startswith(prefix)]`) instead of storing short forms.
- The write lands in the exact session the tab renders — no fork, no child session. Confirm with the row count for that session id before/after.
- Clean the child environment first: pop `PYTHONPATH`/`PYTHONHOME` or it can import the wrong venv.
- `rc=0` + rows grew + a `reply` in the JSON = delivered and answered. `rc=2` is usually the timeout expiring while the chat is still working; the prompt still landed.

## Prompt shape that actually starts work

A single ACP prompt is ONE turn: it ends when the assistant answers. So never ask for a first-line acknowledgement before the work — "FIRST reply with exactly one line: ACK <id>, then take the task" produces the ACK and ends the turn. The chat replies, the card stays `ready (unassigned)`, and the operator sees an agent that acknowledged and did nothing.

```
START WORKING THIS TURN, no preamble. <the task, or its id and one-line goal>.
First tool call must be `hermes kanban claim <id>`. Then every step of the task body,
write the artifact under docs/, verify it parses or passes.
Reply in at most 3 lines with the numbers. Do not ask questions, do not end after one sentence. Do NOT push.
```

- Name the first tool call explicitly. A prompt that describes work without naming the opening command gets a plan instead of execution.
- Keep operative instruction under ~400 characters; long pastes can arrive truncated mid-sentence.
- If a chat returns one line and stops, re-dispatch with the work-in-this-turn framing above. Do not repeat the same prompt.

## Detecting whether a chat is REALLY working

Three signals, in order. The first two are cheap; the third is the guard the operator can see.

1. **Dispatch process liveness, per chat** — an `acp_checkin` process holding that session id means a turn is in flight:

   ```
   Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
     Where-Object { $_.CommandLine -like '*acp_checkin*' } |
     ForEach-Object { $_.ProcessId.ToString() + '|' + ($_.CommandLine -replace '.*--session ([^ ]+).*','$1') }
   ```

2. **Minutes since the last `assistant`/`tool` message** for that session:

   ```sql
   SELECT max(timestamp) FROM messages WHERE session_id=? AND role IN ('assistant','tool');
   ```

3. **UI capture** (`computer_use` → `capture`, then read the sidebar) — the reliable screen signal is the per-session relative clock (`now`, `2m`, `5m`), not a spinner. A spinner only ever renders on the tab currently being driven, so **the absence of a spinner is not evidence of idleness**, and a screenshot of one tab says nothing about the other four. A background click on a sidebar row does not reliably switch the main pane; verify with a fresh capture before concluding a tab is idle, and prefer stating the sidebar clock you actually read over claiming the app agrees with you.

   **Capture cost is the reason to do this once, not per tab.** A `mode="som"` capture of the Hermes window returns the entire element tree (165+ elements, each with bounds and labels) plus a vision block, so walking five tabs with som captures burns more context than the dispatch itself. Take ONE `mode="vision"` screenshot and pass its `screenshot_path` to `vision_analyze` with a question that asks for every sidebar row plus its clock; use `mode="ax"` only when you need element indices to click something.

**Row growth and `message_count` are NOT liveness.** Cron deliveries and other seats write `role='user'` rows into a session, so a chat with no running turn still shows fresh rows. Filter to `assistant`/`tool` or you will report "busy" for idle chats — the exact error that makes an operator distrust every later claim.

**A chat is active only while a dispatch runs.** When its turn ends the tab goes idle again. "All chats busy" is not a state you reach and keep; it is a cadence you maintain.

## Inspecting a fleet before you nudge

"Get the other chats working — inspect them and see when they were last active" is two questions: which tabs are idle, and how long each has been idle. Answer both with one pass, before sending anything.

1. **Tab strip, not sidebar.** `hermes_tabs.ps1 -Tabs` gives the `TabItem` list plus its `StatusBar` state. `Bot Chat` reads blank by design — it is a surface, not a session, and it still accepts a dispatch.
2. **Title → full session id** by prefix against `sessions.id` (never reuse a truncated id, above).
3. **Idle metric = minutes since last `assistant`/`tool` row**, plus the newest assistant sentence as *what it is doing*. Both are one query per session.
4. **Report one line per tab in the operator's terms**: `title — state — X min since last turn — what it is working on`. Lead with the minutes: the question asked is "when were they last active", so a table of state words alone does not answer it.
5. **Then `-DryRun`, then send.** Quote the send/skip split, and after sending verify by prompt-row count rather than by the tool's summary line.

`state.db` timestamps (`sessions.last_activity_at`, `messages.timestamp`) are **epoch floats**, not ISO strings — `datetime.fromtimestamp(ts, timezone.utc)` and convert to local for the report. Ready-made query and report shape: `references/fleet-inspection.md`.

## Fire-and-forget: never block the orchestrator turn

Waiting on parallel ACP calls blocks for the whole duration of every peer's turn (measured: 238 s for four chats), and the operator watches a timer with no output. Launch detached, verify afterwards:

```
subprocess.Popen([sys.executable, "-u", helper, "--session", sid, "--prompt", text,
                  "--timeout", "600", "--json"],
                 stdout=open(log, "w"), stderr=subprocess.STDOUT,
                 stdin=subprocess.DEVNULL, close_fds=True, env=env,
                 creationflags=0x08000000 | 0x00000200)
```

- `0x08000000` (CREATE_NO_WINDOW): without it a blank console window pops on the operator's desktop and looks like a stray process.
- `-u`: without it the redirected log stays empty and the run looks like it did nothing.
- Verify acceptance 10–40 s later by the **prompt row**, not the assistant row: `SELECT role, timestamp FROM messages WHERE session_id=? AND role='user' AND content LIKE ? ORDER BY timestamp DESC LIMIT 1`. A prompt row carrying the exact text is delivery; `assistant`/`tool` rows are execution. Behind a live `session_turn_leases` holder the prompt queues immediately while assistant rows and the detached log stay empty for minutes, so an empty log at 35 s is not evidence of failure while the process is alive.
- Check the lease before calling a target idle: `SELECT holder FROM session_turn_leases WHERE conversation_id=?`. A live `holder` containing `pid=<N>` means the dispatch will queue behind that turn, not fail.
- **Behind a live lease, the prompt row itself may be missing for minutes — do not read `rows=0` as non-delivery.** Measured: a dispatch into a target mid-turn showed 0 prompt rows at 30 s while the lease was held, and the row appeared once that turn ended. The detached process being alive plus a held lease is the delivery evidence at that point; re-dispatching then is how a chat receives the same task twice. Re-check the prompt row after the lease clears, and report it as queued-then-landed rather than failed.
- Ready-made launcher: `scripts/dispatch_async.py`.

**A detached child is good for one turn's work, not for a watcher that must outlive the turn.** A poller launched with `Popen(... DETACHED_PROCESS ...)` can stop silently when the launching context's job object closes: measured, a quota watcher polled 6 times over ~4 minutes and then logged nothing further — no traceback, no exit line — while the condition it waited for arrived 40 minutes later and nothing consumed it. Launch-time liveness (`tasklist` right after `Popen`) proves nothing about that; only the **age of the last line in its log** does. For anything that must survive minutes-to-hours use a scheduled task or `terminal(background=True, persist_on_release=True)`, and before relying on a detached watcher, read its log tail and check the timestamp: if the last line is older than its own poll interval, it died and you must redo the work yourself rather than report it as queued.

## Keeping a fleet continuously busy

- Cadence shorter than the operator's patience. The gap that reads as "idle" is turn-end → next dispatch, so a 10–15 min loop looks broken; ~3 min looks alive.
- **An empty board is not "nothing to do".** Dispatch a goal-driven prompt (the chat's standing goal, work-this-turn framing) and have the chat record what it did with `hermes kanban create`. This keeps a fleet moving when the board drains.
- Give each chat a distinguishable standing goal (one domain per chat) so self-directed work does not collide or duplicate, and the operator can tell which lane broke.
- **The operator's own `/loop` outranks your cron.** `/loop keep working on your next best actions` (or a chat creating its own scheduled job that delivers back into its session) is the better engine: it runs with that chat's context instead of a fresh session per tick. When loops are live, drop your driver to a slow safety net (~10 min) rather than competing at 3 min, and leave the operator's loop in place — do not silently delete another seat's cron; report it and let them decide.
- Claim cards atomically (`hermes kanban claim`) before dispatch so two chats can never take the same card.
- Exclude the orchestrator's own session from the target list so a turn cannot nest into the caller.
- **Load-balance, and route overflow to the board instead of into a queue.** When one chat already carries a long queue, stop adding to it: convert its themes into one kanban card each (any free seat can claim), move one theme to a lightly-loaded chat, and take one yourself. A queue you cannot read is not a queue you can drain — the per-chat pending count lives in the desktop process, not `state.db`, so never promise to "cancel some queued items"; say what you converted and what you did instead.
- **One lane per chat, recorded.** Two chats told the same thing duplicate work and quote the same numbers back. Name the owner of each lane (CI/PR patrol, hub entry audit, COMS review sweep, kanban hygiene, strategy candidates) in the dispatch text, and log the assignment so the next nudge does not re-send it.
- **Unattended nudging is a `no_agent` cron, not an LLM job.** Create it with `cronjob_manage`
  (`schedule: "every 15m"`, `no_agent: true`, `script: hermes_tabs_nudge.py`, `deliver: origin`): the script
  shells out to `hermes_tabs.ps1 -Broadcast -Tabs` and the scheduler delivers its stdout verbatim. Keep it
  under `%LOCALAPPDATA%\hermes\scripts\` — a `script` path that is not there fails with
  `Script file not found` before the first tick. The wrapper must print **nothing** when no tab was nudged
  (empty stdout sends nothing — the watchdog pattern) and one line when it did
  (`tabs nudge: sent 2 to <tab>, <tab>; skipped 3 busy`), so the operator only hears about real dispatches.
  Because it runs unattended, never pass `-IncludeRunning` here: queuing into mid-turn chats doubles work.
  Verify with `hermes cron list`, which shows the `Script:` and `Mode: no-agent` lines plus `Next run:`.
  A nudge can hand a chat a card within seconds, so a later "claim that card" dispatch may find it
  `running` — that is the loop working, not a conflict (see `kanban-board-ops` on live-worker locks).
- **A `no_agent` job cannot deliver to `inbox`.** `cronjob_manage` rejects it at create time — "deliver
  'inbox' needs an agent run: a no_agent (script-only) job writes no run session for the Inbox to file".
  Use `local`, `origin`, `all`, or a `platform:chat:thread` target for script-only watchdogs, and pass the
  right target on the first call rather than re-discovering the rejection each session.
- **Watchdog logic: separate the two kinds of "stuck" per session.** `stalled` = newest `user` row is newer
  than the newest `assistant` row AND no `session_turn_leases` holder → nobody will answer it, so alert with
  the exact resume command. `queued` = the same ordering WITH a live holder → the turn is behind a running
  one, and alerting is noise. A session with **0 rows** is neither: it needs a first message, because
  `session/resume` answers `not_found` on an empty session and a nudge there only produces a confusing error.
  Print nothing when every target is healthy — empty stdout sends nothing, which is the point of a
  script-only watchdog. Keep the script under `%LOCALAPPDATA%\hermes\scripts\` (absolute `script` paths are
  rejected) and run it once by hand before scheduling, so a syntax error surfaces in your turn, not at tick 1.

## Why `/loop` agents stop early — and the two-part fix

A fleet that keeps "finishing" is usually not lazy: the loop's own wakeup prompt invites it to stop. The stock template ends every wakeup with *"If the task is now complete … end your reply with `LOOP_COMPLETE` on its own line — that stops the loop."* Any model takes the cheapest exit the first iteration that FEELS quiet, without consulting the board, its history, COMS or sibling artifacts. A loop whose prompt advertises its own kill switch gets killed.

Check the state before theorising. Loops persist in `state.db` → `state_meta`, key `loop:<session_id>`:

```sql
SELECT key, value FROM state_meta WHERE key LIKE 'loop:%';
```

`status=active` with `last_stop_reason=NULL` and `paused_reason=NULL` means nothing expired and nobody paused it — the agent ended its own reply, which the prompt told it was a legitimate way to end the loop.

Fix both layers, or the loop still dies:

1. **Prompt layer** — guard the sentinel: `LOOP_COMPLETE` only on an explicit operator instruction or a verified stop condition, and a quiet iteration must run the five checks below before standing down. The templates live in `hermes_cli/loops.py` (`WAKEUP_PROMPT_TEMPLATE`, `WAKEUP_PROMPT_WITH_UNTIL_TEMPLATE`); back the file up, patch, `py_compile`, and record it in the local-patches doc so an upgrade that regenerates the file does not silently restore the defect.
2. **Budget layer** — `loops.max_ticks` defaults to a finite backstop (100), which pauses any long-running loop regardless of prompt. `hermes config set loops.max_ticks 0` makes it unlimited.

**A config change alone does not reach loops that already exist.** Each loop snapshots its own `max_ticks` into its stored state at creation, so a running loop keeps its old budget. Migrate the stored states too (`state_meta`, set `max_ticks` to 0 in each `loop:` value) and re-read them to confirm.

## "No more tasks" is not a result — check the five sources first

Seats end their loops claiming there is nothing left while their own logs, peer artifacts, COMS and the board all contain open work. Treat that conclusion as a failure to look, and require all five checks before a chat may stand down:

1. `hermes kanban list` — anything `ready` and unassigned is its work.
2. Its own chat history — unfinished threads, promised artifacts, half-run checks.
3. COMS notes/mentions addressed to that seat.
4. Sibling artifacts for open `TODO` / `FAIL` / `blocked` markers.
5. The last few **untested claims** in the newest artifacts — a number nobody recomputed is work.

Most "empty board" situations are your own doing: findings produced in the last hour were never turned into cards. Before concluding a fleet has run dry, convert the open findings into cards (one per actionable defect), then dispatch. A board with at least one ready card per idle chat is what keeps a fleet honest.

**Verify every card you create.** `hermes kanban create` can print a usage block and still let a batch look like it ran, so a batch of four creates can silently produce nothing. Shape: title positional and FIRST, then the body. For anything longer than a sentence use `--body-file <path>` — long bodies passed inline through `--body` have come back as the top-level `hermes` usage block (nothing created) while the identical text via `--body-file` created the card immediately. Always require a `Created t_…` line before counting the card, and re-run `kanban list` if you batched. Cards created for a probe or a debug test stay on the board — archiving is not always permitted — so do not create throwaway cards, or fold them into real work. A card a peer already finished also refuses `hermes kanban complete <id>` with `cannot complete … unknown id or terminal state`; `hermes kanban show <id>` before assuming the id is wrong, then report the existing state instead of re-running the work.

## Why tabs look idle when work is happening

ACP writes straight into `state.db`; the tab renders from the gateway event stream, so it shows the new turn when it polls or is re-read (tab switch / Ctrl+R).

**Unproven:** whether a fast turn repaints on its own without the operator switching tabs. A fast-turn observation was confounded by a tab switch in the same interval. Do not state a turn-duration rule as cause — the tab switch is the live hypothesis, and the honest description is "it appears when the tab re-reads the session".

## UI-Automation route (verified on desktop app v0.23.5)

When you need to act on the tab the operator is LOOKING at, or you have no session id, drive the Electron UI through Chromium's accessibility tree (`Hermes`, class `Chrome_WidgetWin_1`, ~620 UIA descendants). Script: `%LOCALAPPDATA%\hermes\scripts\hermes_tabs.ps1`.

**Find the process by shape, not by a hard-coded name.** The desktop binary was renamed (`Hermes Agent` → `Hermes`), and the script's `Get-Process -Name "Hermes Agent"` then returned nothing while five `Hermes.exe` processes were alive — every call failed with `RESULT=ERROR Hermes desktop app is not running`, which reads like the app is closed and sends you chasing a restart. Look up `-Name "Hermes Agent","Hermes"` filtered on `MainWindowHandle -ne 0`, then fall back to any process whose `Path -like "*\Hermes.exe"` owns a window. When a UIA helper reports the target app missing, verify with `Get-Process | Where-Object { $_.MainWindowHandle -ne 0 }` before believing it.

**Two different target sets — get this right before promising anything:**

| What the operator means | Where it comes from | Mode |
|---|---|---|
| "the tabs I see at the top" | `TabItem` elements in the tab strip (`Bot Chat`, `WHATSAPP`, `Hello response`, …) | `-Tabs` / `-Broadcast -Tabs` |
| All sessions in the sidebar, incl. ones not open as tabs | session rows (a Button preceded by a `Reorder <title>` handle) | `-List` / `-Broadcast` |

A sidebar listing and the open tab strip are NOT the same list (measured: 30 sidebar sessions vs 6 open tabs), so answering "yes I can nudge your tabs" off `-List` is wrong. Enumerate `TabItem`s for the tab strip; exclude the non-chat tabs `Sessions`, `Bots`, `Terminal`, `Files`.

```
-List                       # sidebar sessions + state
-Tabs                       # the open tab strip + state (no send)
-Status -Session "<title>"
-Send   -Session "<title>" -Message "<text>"
-Broadcast -Tabs -Message "<goal>" [-DryRun] [-IncludeRunning]
-Broadcast        -Message "<goal>" [-DryRun] [-Max 3]
```

- **Session/tab state** is a `StatusBar` element aligned to the row. Vocabulary observed: `Session running`, `Finished — unread`, `Needs your input`, `Hermes is loading a response`, blank (idle). `Bot Chat` is always blank — it is the Bots surface, not a session, and it still accepts a dispatch.
- **Composer** is an `Edit` named `Message`. `ValuePattern.SetValue` **appends**, it does not replace — always `SetFocus` → `Ctrl+A` → `Del` → `SetValue` → `SetFocus` → `{ENTER}`. Skipping the clear produced `"What's next?\nReply with exactly: UIA-OK"` on the first attempt.
- **Send = Enter**; there is no Send button while idle (voice buttons sit beside the composer, plus `Stop` while a turn is in flight).
- **Switching tabs** is `SelectionItemPattern.Select()` on the `TabItem` (fall back to InvokePattern), then wait ~1.2 s before touching the composer.
- **Verify by state flip**, not by the absence of text: after Enter the row must read `Session running` / `Hermes is loading a response`. `-Send` returns `RESULT=OK dispatched to '<title>' | state now 'Session running'` in the measured run; a leftover draft returns `RESULT=UNVERIFIED`. A state flip is necessary but **not** sufficient: it also renders when the UI merely queued the prompt behind a lost turn (see "A tab that says Session running may be paused" below), so confirm with a prompt-row count.
- **`ValuePattern` is NOT a reliable post-send check** (measured 2026-12-07): after a successful submit the composer still reported the sent text, and later reported the UI hint `Adjust or continue`, so a text-based success test declared `FAILED … draft left` on 6/6 tabs while every one of them had in fact received the message (confirmed in `state.db`: 7 `role='user'` rows carrying the exact prompt across 5 local sessions plus the WhatsApp session). Trust the session-state flip; a second pass built on the text check re-sent the prompt and gave two chats a duplicate. Always read the state, and run `-DryRun` before a broadcast so a mis-detection cannot double-send — but a dry run is **not** argument-free: without `-Message` it returns `RESULT=ERROR empty -Message` and the send/skip split never prints, so pass the real message text with `-DryRun`.
- **A per-target `UNCERTAIN` poisons the aggregate line, so `failed=` is not delivery truth.** Measured: a broadcast returned `RESULT=TABS_BROADCAST sent=2 skipped=3 failed=1` with `UNCERTAIN <tab>: state did not flip and composer still holds text` — and all three targets had in fact received it (one `role='user'` row carrying the prompt each, plus 69 / 15 / 12 fresh `assistant`+`tool` rows in the following minute). Reconcile before reporting: count prompt rows per session, and say "sent to 3, summary under-counted because the composer check lied" rather than "1 failed" or a re-send.
- **`no composer` means "that tab is not the active pane", not "that tab is broken".** A broadcast across tabs can return `FAILED <tab>: no composer` for targets that were never selected — the composer element only materialises once the tab is active. Measured: a 6-tab broadcast ended `sent=1 skipped=3 failed=2` with two `no composer` rows; re-running `-Send -Session "<exact title>"` for each of those two selected the tab first and returned `RESULT=OK dispatched … state now 'Session running'`. Retry the failing targets one at a time and still confirm by prompt-row count — do not re-broadcast, which would double-send the target that already worked.
- **Skip-busy is the default** so a broadcast cannot interrupt a live turn; `-IncludeRunning` deliberately queues into busy tabs too. Budget ~1.2–2 s per target (six tabs ≈ 10 s) and cap fan-out with `-Max` — every send starts a real LLM turn.
- **Never answer "can you do X?" from memory** — run `-Tabs` (and `-Broadcast -Tabs -DryRun` for the send/skip split) and quote the measured list, because the tab strip changes between turns.

**PowerShell gotcha that cost a run:** a `[switch]$Tabs` parameter and a local `$tabs = ...` are the same variable (parameter names are case-insensitive), producing `Cannot convert value "System.Object[]" to type SwitchParameter`. Name locals differently (`$openTabs`).

Use this route to reach the operator's visible tabs; keep `acp_checkin.py` for headless fan-out where you know the session id and want transcript rows.

## Spawn hygiene for anything you kick off in a tab

A tab agent inherits the gateway environment, including `PYTHONPATH` pointing at Hermes's own venv, so a child that launches a bare `python` can die in the Windows loader (`0xc0000142`) before Python starts — no traceback, no log entry, no way to attribute it afterwards. Put the three rules in the nudge prompt itself so the child inherits them: **absolute interpreter path**, **pop `PYTHONPATH`/`PYTHONHOME`**, **never run from a DLL-heavy cwd**. Mechanism, diagnosis order and the measured nuance (the env var alone did not reproduce it; the cwd/stub path did) live in `windows-native-path-mangling`; do not restate the finding as "the env broke python".

## A tab that says "Session running" may be paused on a lost turn

Symptoms: a tab reads `Session running` or `Needs your input` for hours, `-Send` reports `RESULT=OK dispatched … state now 'Session running'`, yet the session has zero rows carrying the prompt and its last `assistant`/`tool` row is hours old.

Cause: the turn was lost across a gateway restart, and the **dead gateway pid still holds its `session_turn_leases` row**, so every queued prompt sits behind a turn that will never finish. `hermes chat --resume <id> -q … --oneshot` says so and refuses: *"Hermes won't re-run it by itself … To drop it and continue, type: /discard <admission_id>"* — and a one-shot cannot type a slash command, so passing `/discard …` as the query changes nothing. (The same command also rejects `--run-budget` on resume: `Resume retains gateway session policy`.)

```sql
SELECT conversation_id, holder, acquired_at, expires_at FROM session_turn_leases;
```

`holder` embeds `pid=<N>`; `tasklist /FI "PID eq <N>"` answering "No tasks are running" means the holder is dead. Delete only those rows — open `state.db` writable with `PRAGMA busy_timeout=15000` — then re-dispatch. **Sweep the whole table, not the one session**: on one box 57 of 69 leases had dead holders, and several chats were stuck at once.

Two corollaries:
- `Bot Chat` is the Bots surface, not a session: `-Send -Session "Bot Chat"` fails with `RESULT=ERROR no session named 'Bot Chat'`. Put work meant for it on the kanban board instead of retrying the send.
- "Agent X has N queued messages" cannot be verified from `state.db`: `session_admissions` rows are terminal for completed/interrupted/cancelled, and the live per-chat queue belongs to the desktop process. Say that plainly, and cut load by converting work into kanban cards — never claim to have cancelled queue items you cannot address.

## What does NOT work (tested, do not retry)

| channel | result |
|---|---|
| `hermes mcp-serve` → `messages_send` to `local:<session-id>` | `Could not resolve '<id>' on local` — the tool speaks platform channels, not local sessions. `channels_list` exposes only real platforms (whatsapp, a2a). Reading via `conversations_list` / `messages_read` DOES work. |
| API server `X-Hermes-Session-Id` | HTTP 409 permission_denied, session rows unchanged |
| API server `POST /api/sessions/{id}/chat` | Returns a real reply (measured: 200 in 4.5 s, assistant content `DM_OK`) but the API server keeps its OWN session store: `GET /api/sessions` listed **0** sessions while a desktop chat held 5,725 rows. It can only address sessions the API server created (`api_<epoch>_<hex>` / `api-<hex>`), never a `local-<64 hex>` tab. |
| API server `POST /v1/chat/completions` | Works (200 in 2.5 s) but opens a NEW server-side session — it does not append to an existing chat. Use it to ask the agent something, not to instruct this chat. |
| A2A `message/send` | works and repaints, but creates its own `[A2A inbound …]` session (`source=a2a`, transcript in `%LOCALAPPDATA%\hermes\a2a_conversations\ctx-*.jsonl`), not the named tab |
| GUI typing into a tab composer | works through UIA (`hermes_tabs.ps1`) and is the right tool when there is no session id or the operator means the visible tab strip — see "UI-Automation route"; ACP remains cheaper for headless fan-out |

## Fleet driver

`tools/fleet_driver.py` (copy in `%LOCALAPPDATA%\hermes\scripts\`) is the cron-safe wrapper: reads the board for unclaimed ready cards, reads `state.db` for tab sessions, gates on real idleness, claims atomically, dispatches detached, and falls back to a goal-driven prompt when the board is empty.

Pitfalls encoded there, all learned the hard way:
- Idle = minutes since last `assistant`/`tool` message, never row growth (cron rows fake "busy").
- Launch hidden (`0x08000000`) and run `python -u`, or the console pops and the log stays empty.
- Baseline each session's turn count on first sighting, or every chat reads as "busy" forever.
- Sort candidates longest-idle-first, or the same chat is picked every run.
- Cap dispatches per run as the DEFAULT — an uncapped tick fans out unbounded LLM cost. When the operator explicitly asks for an unlimited backstop, honour it (`--max-per-run 0` plus a tighter idle gate) instead of silently restoring the cap.
- Cadence changes go through the `cronjob_manage` tool (action `update`, `job_id` + `schedule`). The `hermes cron` CLI has no `update` subcommand — `hermes cron update <id> --schedule …` returns a usage error and changes nothing, so verify the new `schedule` and `next_run_at` in the tool's reply rather than assuming the edit landed.
- **A `no_agent` cron `script` is a bare FILENAME, resolved from `%LOCALAPPDATA%\hermes\scripts\`.** An absolute path is
  rejected outright (`Script path must be relative to …scripts/. Got absolute or home-relative path`), so pass `foo.py`, not
  `C:/…/foo.py`. Create also fails with `Script file not found: …\hermes\scripts\<name>.py` until the file is copied there. Once copied, a wrapper that located the repo as `dirname(dirname(__file__))` now points at `hermes/` and silently finds no `tools/`; resolve the repo explicitly (env var with an absolute fallback, plus an `isdir(ROOT/'tools')` check) before running anything.
- **Print one line and let the exit code carry the verdict.** A cron wrapper that returns 0 on ALERT passes silently; return non-zero for the alert/withdrawn states so the scheduler notifies, and name the checks that passed in the delivered line (`anchor OK | lock OK | <verdict> | …`).
