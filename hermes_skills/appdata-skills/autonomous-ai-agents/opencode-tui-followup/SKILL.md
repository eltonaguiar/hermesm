---
name: opencode-tui-followup
description: Use when nudging opencode/kilo/pi CLI chats.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [opencode, tui, session, followup, windows-terminal, uia]
    related_skills: [opencode, worthlesspieceofshitbrowser_opencode, hermes-tab-chat-dispatch]
---

# Follow up with opencode TUI chats (no keystroke injection)

opencode runs as N tabs in a Windows Terminal window (`OC | <tab title>`), each tab a live TUI session. Injecting text into that TUI is fragile (synthetic keys don't reach it, a context menu can swallow the text, and a human draft can be corrupted). The reliable way to "follow up" is to **address each session by id through the CLI** — the message lands in the same session the TUI shows, and the TUI renders the reply.

## When to use

- The user asks you to "follow up with the opencode chats", "keep them working", "nudge them", or "check their logs".
- You need to send a task to a specific opencode chat without touching the keyboard.

## 1. List the tabs and get session ids

Use the **npm CLI**, not `opencode-cli.exe` (the latter can fail with `Configuration is invalid ... Unrecognized keys: snapshots, providers` on a config the npm binary accepts):

```bash
%APPDATA%\npm\node_modules\@opencode\cli\bin\opencode.exe session list
```

Output is `ses_<id>\t<Title>\t<date>` sorted newest first. The four fleet chats typically appear as: `Greeting`, `findtorontoevents GitHub Actions review`, `GreetingLEADER`, `FREELLMAPI router quota provider review`. **Re-list every time — ids change daily and tabs get reordered.**

## 2. Dispatch a follow-up into a session

```python
subprocess.Popen(
    [exe, 'run', '-s', sid, '--format', 'json', '--print-logs', prompt],
    stdin=subprocess.DEVNULL,          # MANDATORY: an open pipe makes `run` block forever
    stdout=open(logpath,'w',encoding='utf-8'), stderr=subprocess.STDOUT,
    creationflags=0x00000008|0x00000200)  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
```

- `-s <sid>` targets the existing session; omit `-m` so it keeps the model the session was created with.
- **The prompt must be the last positional argument.** Building the string but leaving it out of the argv list returns `Error: You must provide a message` with exit 1 and no log — an argv bug, not a session problem.
- Spawn detached and **do not wait** — an agent turn can run minutes; waiting burns the execute_code budget (300 s).
- One log file per session so you can parse each independently.

**Detached dispatch is not always accepted.** It can exit immediately having written a 0-byte log. That is a failed dispatch, not a slow start — see step 3.

**Ask for a status report in a fixed shape.** A vague "continue" gets a vague turn. This prompt produced short, checkable reports from four sessions at once:

```
Status check + continue. Report in <=6 lines:
(1) what you completed since your last report,
(2) any BLOCKER you cannot clear yourself,
(3) the next concrete row/PR you will work.
Then continue: <the task>. Do not fabricate numbers; cite run ids or file paths.
```

Numbered limits keep the reply quotable as evidence, and the blocker slot is what surfaces cross-checkable claims ("no sheet access", "MausBot is closed") — treat each as a claim to verify against the live service before relaying it to the user.

## 3. Verify it actually started (never trust the exit code)

The log is one JSON object per line. A healthy follow-up shows `step_start` → `tool_use` → `step_finish` → `step_start`. Parse it:

```python
for line in open(log):
    e=json.loads(line); p=e.get('part',{})
    if e['type']=='tool_use': print(p.get('tool'), p.get('state',{}).get('input',{}).get('command'))
    if e['type']=='text':   print(p.get('text','')[:200])
    if e['type']=='error':  print('ERROR', e)
```

A log of only `step_start` (a few hundred B) means the turn was accepted but has not produced a tool call yet — re-check in 20-30 s; if it stays at one `step_start`, the model stalled (see the `opencode` skill's provider/auth checks), not a dispatch failure.

**A 0-byte log has two different meanings — check whether the session is busy before concluding the dispatch failed.**

- **0-byte log while that same session already has a live turn** (its earlier log is still growing,
  `opencode.exe` processes are alive): the CLI refused the second concurrent run. Classify it
  `SESSION-BUSY`, back off a few minutes and retry. Do not record it as a failure, and do not delete
  the log — sending again immediately is refused again, and a routine that counts refusals as failures
  cries wolf every cycle.
- **0-byte log with a dead pid and no live turn in that session**: the dispatch never ran. Confirm the
  session and its model are alive with a bounded foreground probe first, then send the real prompt in the
  foreground:

```python
subprocess.run([exe,'run','-s',sid,'Reply with exactly: PONG'],
               capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
# expect stdout 'PONG' and a stderr line '> build · <model>'
```

A PONG proves session + model + auth in ~30 s. Then run the real prompt the same way with `timeout=280`; keep the prompt under a few KB and put the required actions in a short numbered list, because the reply is quoted back to the user as proof it was applied. If the foreground call also returns nothing, read `stderr` before retrying — quota and invalid-key errors are printed there (`"You've used today's free messages"`, `Error: Invalid API key`), and retrying against an exhausted model only burns time.

## 4. Optional: read the TUI through UIA (to see what a human sees)

- `computer_use action='list_windows'` → `WindowsTerminal.exe` titled `OC | <tab>`.
- Switch tabs with a foreground key: **`Ctrl+Tab`** switched on a two-tab Windows Terminal where `Ctrl+2` did nothing (background/PostMessage keys do NOT switch Terminal tabs at all) — but it is NOT reliable across windows: on another two-tab window neither `Ctrl+Tab` nor `Ctrl+Alt+2` (foreground SendInput) changed the active tab. Trust the CLI path (`run -s`), do not depend on tab switching; if you do try it, capture afterwards and read `window_title`/the screenshot to see whether it changed before retrying.
- The AX title lags one tab behind; trust the screenshot/OCR, not the AX `TabItem` label.
- If a menu/palette is open (Search actions / Jump / Revert / Fork), press **Escape** before typing, or the text goes into the search field.

## 5. Keep a session working on a schedule (without burning tokens)

When the user asks for a routine that "keeps the chats making progress", do not create an LLM cron job.
Create a **script-driven cron** (`no_agent=true`): the scheduler runs your script and delivers its stdout,
so a 30-minute tick costs zero model tokens and cannot drift off-task.

Script shape — every run:

1. `session list`, pick the target by **title substring**, never by a cached session id (ids change daily).
   A title is a cache too: when the match string disappears the keeper prints `no-session-matching-<title>`
   and nudges nothing, so re-pick from the store's liveness columns (§6) instead of editing a guessed title.
2. Read a small state file; if the last dispatch is younger than the interval, print one line and exit.
   This is what stops you stacking turns onto a session that is still thinking.
3. Dispatch detached exactly as in step 2, then sleep ~20 s.
4. Classify from the log: `tool_use` count > 0 → `WORKING`; log non-empty but no tool calls →
   `ACCEPTED-NO-TOOLS-YET`; **0-byte log → `SESSION-BUSY`** (see step 3) → set a ~5-minute backoff and
   leave the last-dispatch timestamp alone.
5. Print exactly one line. Empty stdout is the "nothing to report" pattern; **always exit 0** — a non-zero
   exit turns a benign "busy, backing off" into an error alert every 30 minutes.

Put the standing rules **in the prompt**, not the cron config: which rows to work, the API-fallback ladder
(`gh api graphql` → BrowserOS 9002/9010 → local log archive), where verdicts must be written, and "never
fabricate a number; cite a run id or file path". The session keeps its own context, so re-sending a short
brief is what keeps a long-running chat on task across dozens of ticks.

Verify the routine once after creating it: confirm `next_run_at` is set, that one tick actually ran, and that
the chat's log **grew with tool calls**. A cron that fires and produces no tool calls is a no-op with a green
checkmark.

Working implementation for both CLIs in one script: `%LOCALAPPDATA%\hermes\scripts\cli_chats_continue.py`
(one target per CLI, title-substring match from `session list`, per-target state file
`_cli_chats_continue_state.json` with a minimum gap just under the cron interval (e.g. every-5m cron with a 4-min gap keeps a 'Goal waiting' TUI awake; a 20m/10m cadence left kilo asleep between its own 25–30-min wakeups), 0-byte log → `SESSION-BUSY` and the last-dispatch
timestamp is left alone). Add an env override (e.g. `FORCE_TARGET=kilocode`) so a manual tick can nudge one
target without waiting out the min-gap, and resolve node with `shutil.which('node')` instead of hardcoding a
per-install path. A session whose status reads `scheduled` still accepts `run -s` and can be woken without
`/goal resume`; `/goal resume` is only needed to re-arm continuous goal mode. Schedule it as a `no_agent: true` cron (`every 20m`, `deliver: local`) — verified:
first tick sent to opencode (WORKING) and to kilocode (SESSION-BUSY, landed on retry).

## 6. kilocode / Kilo CLI — same driver, different binary and DB

KiloCode's CLI (`%APPDATA%\npm\kilo.cmd`, built on the opencode CLI) takes the same verbs:

```bash
kilo.cmd session list                                   # ses_<id>  <Title>  <status e.g. idle|scheduled>  <time>
kilo.cmd run -s <sid> --format json --print-logs "<prompt>"
```

- `kilo.cmd session list` is SPACE-separated (not `\t` like opencode) — take the first token `ses_…` and test the title with `in`, do not split on tabs.
- Run via `subprocess.run([...], capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL, shell=False)`; a turn streams the whole JSON event log on stdout (hundreds of KB) and returns when the turn ends. Detached works too (same flags as opencode), **but launch the JS entry through `node.exe` directly, not `kilo.cmd`** — see the pitfall below.
- **Detached `kilo.cmd` writes a 0-byte log even when the turn runs.** `kilo.cmd` is a batch shim that re-spawns node via `goto`/`title`; with `Popen(..., stdout=file)` on the .cmd the child's stdout never reaches your redirect, so `classify()` reads 0 bytes and mislabels a healthy dispatch as `SESSION-BUSY` forever (state file never records a dispatch, every cron tick retries and logs nothing). Launch the underlying entry directly so stdout is the pipe:

```python
NODE = r"C:\Users\zerou\AppData\Local\hermes\tools\node-26.12.1-win32-x64\node.EXE"  # shutil.which('node')
KILO_JS = r"C:\Users\zerou\AppData\Roaming\npm\node_modules\@kilocode\cli\bin\kilo"
exe = [NODE, KILO_JS]   # works for `session list` and detached `run -s <sid> ...`
```

- **A blocking foreground `kilo.cmd run -s <sid> ...` can outlast a 60 s `subprocess.run(timeout=…)` and raise `TimeoutExpired` after the prompt was already accepted** — the session keeps working (measured: prompt landed, the turn finished minutes later). Do not re-send on timeout: check the store for the prompt text or `time_updated` first.
- **A quick foreground `run -s <sid> "Reply with exactly: PONG"` is the fastest way to prove session + model + auth work before blaming the keeper** (Kilo returned PONG in ~15 s while the cron log was still 0 bytes). Session `status` reading `scheduled` (goal-mode wakeup) does not block a `run -s` turn.
- **A PONG that FAILS is the diagnostic — read its stderr, because kilo distinguishes the two hard blocks.** `Error: Add credits to continue, or switch to a free model` means the account is out of credit on every paid model; `Error: Forbidden: request was blocked by a gateway or proxy` means that session's own bound model is blocked upstream. Both exit rc=1 with an empty stdout, and **no model override clears either** — `-m` across several paid models and across the `:free` / `:tee` variants returned the identical refusal. So do not walk the model list hoping one works: one probe, read stderr, report which block it is, and let the owner top up or repoint the session. A credit-blocked session is neither idle nor dispatchable, so a keeper that classifies it `SESSION-BUSY` retries forever and reports a healthy-looking cron while nothing runs.
- **A model-blocked session also leaves the prompt OUT of the store.** When the PONG is refused, the store query for your prompt text returns 0 rows — that is a refusal, not a lost dispatch. Confirm with stderr before concluding anything about the store.
- Session stores for verification (read-only sqlite, `mode=ro`): opencode `%USERPROFILE%\.local\share\opencode\opencode.db` tables `session_v2`, `session_message`, `session_part`; kilocode `%USERPROFILE%\.local\share\kilo\kilo.db` tables `session`, `message`, `part`. `part.data` / `session_message.data` is JSON; the user text part is `"type":"text","text":"..."`. Column names are snake_case in both stores (`session_id`, `time_created` in ms epoch): kilo `part` has `session_id`, not `sessionID`, and opencode has no bare `part` table (use `session_part`). `session_v2` also carries `time_updated`, `time_busy`, `time_idle`, `time_viewed`: a session with `time_busy` set and `time_idle` null is live right now (never nudge it), and the recently `time_viewed` idle session is the open tab worth continuing.
- **Confirm a prompt landed by finding the prompt text in the store** — independent of log parsing: `select count(*) from part where session_id=? and data like '%<distinctive phrase from the prompt>%'` (kilo) / `session_message` (opencode). Do the same to prove WHICH session your message reached.

**Confirming the TUI tab is the session you think it is.** Tab titles truncate (`OC | Crypto price prediction ML`) and the user may call it by the full title. The window title only shows the ACTIVE tab, and the TUI shows the session title (e.g. `Crypto price prediction ML strategy improvements`). Never assume: search the store for a distinctive phrase from the user's last message in that tab — `select session_id, time_created from session_message where data like '%<phrase%>'` (opencode) — and take the id(s) that contain it. If exactly one session matches, that is the tab; dispatch there. Then note that if the user types in the TUI *while* your dispatched turn is running, their message lands mid-turn and the TUI can show it as the last visible item until the reply completes — check `session_v2.time_updated` and the latest assistant message time and say so, rather than re-dispatching.

**KiloCode "goal" mode sets a 4-hour `schedule_wakeup` and stops** (`session list` status `scheduled`, last text "I've set a wakeup for about HH:MMZ ... I'm not doing anything else until then"). A `run -s` prompt still lands and runs one turn (it may end by scheduling another wakeup). To keep that session working continuously the TUI-side `/goal resume` is what re-arms it — when the user says a kilo chat "stopped" / went idle, check the `session list` status column and the last part before assuming your dispatch failed; a prompt that matched a finished turn is not a delivery failure. Ask the user to run `/goal resume`, or keep nudging with `run -s` per tick. The TUI status bar can also read **`Goal waiting`** between wakeups — same thing, not a stop: a `run -s` message wakes it immediately and needs no `/goal resume` (that only re-arms continuous goal mode).

## 7. `pi` — a third CLI with its own session store (Linux host and Windows)

`pi` (the Pi coding assistant) runs on the gx10 host and keeps its state under
`~/.pi/agent/`. Sessions live at `~/.pi/agent/sessions/<workspace-slug>/<ISO>_<uuid>.jsonl`, one
directory per project root named `--home-<user>-<repo>--`. Each line is a JSON event; a turn is
`{"type":"message","message":{"role":"user|assistant|toolResult","toolName":...,"content":[{"type":"text","text":...}]}}`.

- **Judge liveness from the store, not from a process list.** `ls -t ~/.pi/agent/sessions/*/*.jsonl | head -1`
  plus its mtime answers "is it working right now"; the last few `message` rows answer "on what".
  A `pgrep` for `pi` misses it because the TUI runs under its own launcher wrapper — an empty process
  match is not evidence the agent is dead, and a fresh mtime with new `toolResult` rows is proof it is alive.
  The same holds on Windows, where `pi.CMD` execs `node.exe` on the release bundle, so a process filter for
  `pi.CMD` returns nothing even mid-turn: fresh mtime → alive, leave it; mtime stale by many minutes AND no
  `node.exe` with `pi-launcher` in its command line → the run died, re-dispatch it.
- **The launcher wants a node that may not be on PATH.** It prepends
  `${XDG_DATA_HOME:-$HOME/.local/share}/pi-node/current/bin` and execs
  `~/.pi/agent/install/releases/<ver>/node_modules/.bin/pi`; when that node dir is absent the wrapper
  dies with `/usr/bin/env: 'node': No such file or directory` even though the release bin is present.
  Any recent node works — VS Code's remote-server node
  (`~/.vscode-server/cli/servers/*/server/node`) runs the release bin directly, and that is also how to
  read `pi --help` to discover the real flags before inventing any.
- **Wrap every pi invocation in `timeout N`.** `pi session list` opens an interactive picker and will
  hang a non-TTY ssh call until the ssh client gives up; the store read above never hangs.
- **Never kill or restart a pi session whose store is advancing.** It is the user's live agent; a fresh
  mtime means the correct action is none.
- **On Windows pi is a local install**: `%USERPROFILE%\.pi\agent\bin\pi.CMD`, sessions under
  `%USERPROFILE%\.pi\agent\sessions\<workspace-slug>\<ISO>_<uuid>.jsonl` (same file format).
- **`pi -p` is the non-interactive mode and it buffers the whole turn.** Run `pi -p "<prompt>"`
  backgrounded with stdout+stderr redirected to a log and read the log when the process exits; the log
  stays 0 bytes until the turn finishes, so an empty log mid-run is not a failure. A 4-minute turn can
  outlast one tool budget, so poll the pid rather than holding the call open.
- **Exclude the mutating tools to turn a coding agent into a reviewer**: `pi -p -xt edit,write "<prompt>"`
  keeps read/bash (so it can `git show` and run the tests) while making edits impossible. Ask for defects
  with file:line and require an explicit "none found" statement, or the reviewer manufactures something
  to report.
- **Act on review findings in a follow-up commit, never by amending a pushed branch** when force-push is
  off the table: commit the fix with its test, push normally, and post the findings plus their resolution
  as a PR comment so the review trail stays attached to the PR.

## Pitfalls

- **A peer's report is a claim, not a result.** When the session replies "#1962 merged, #1985 closed", re-read the PRs through the API before repeating it — the same session will happily restate a snapshot that is an hour stale. Correcting a peer with verified facts is the job; trusting the reply is not. The same rule applies to artifacts: verify a cited number against the file it names and a cited path against the filesystem before relaying it (a notes file that exists in no checkout is unverified, not confirmed).
- **Send corrections, not re-tasks.** When a peer is acting on advice that has since been disproved, say explicitly which recommendation to withdraw and why, or it will keep applying it.
- **Do not type into a live opencode TUI** when a session id will do — a human draft or a modal (permission prompt) can eat or mangle it.
- `opencode-cli.exe session list` may fail on config while the npm `opencode.exe` works; prefer the npm path.
- `-m/--model` is not `-model`; a stray `--` turns the rest into the prompt.
- **A detached `run` child can outlive its turn and leak memory** (measured: opencode `run` ~150 MB each, kilo `run` ~750 MB each, still alive long after the turn finished). After the ~18 s classify step call `proc.terminate()` on the child you spawned — the prompt is already in the session and the TUI/server process runs the turn (verified: sessions kept advancing after the clients were killed). To clean up strays, list processes whose command line contains ` run -s ` and kill only those pids — never the TUIs: `kilo`/`kilo.exe` with no `run` arg (the TUI, ~1.3 GB), `opencode.exe` with no args (TUI), `opencode.exe serve --service`, `opencode-pty` daemon.
- `--format json` gives machine-readable evidence for a *detached* dispatch, but it is not required for the foreground path: there, a returned reply (or the `> build · <model>` stderr line) is the evidence. A bare `run` that prints nothing and exits 0 is a silent no-op either way — never count it as delivery.
- **`wmic` is absent from current Windows builds** — list processes with `tasklist` or PowerShell `Get-CimInstance Win32_Process` instead; a `FileNotFoundError` on `wmic` says nothing about the agents.
- **A 0-byte log on KiloCode is a launcher artifact before it is a busy signal.** Check whether the same session answers a foreground PONG; if it does, the detached `.cmd` shim is dropping stdout (fix: invoke `node.exe` + the @kilocode/cli bin JS as above), not a live turn.
