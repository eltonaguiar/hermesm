---
name: hermes-agent
description: "Use, configure, theme, extend, and orchestrate Hermes Agent."
version: 3.3.0
author: Hermes Agent + Teknium
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [hermes, setup, configuration, multi-agent, spawning, cli, gateway, bots, bot-mode, features, themes, skins, desktop-plugins, tui-widgets, petdex, development]
    homepage: https://github.com/NousResearch/hermes-agent
    related_skills: [claude-code, codex, opencode]
---

# Hermes Agent

Hermes Agent is an open-source AI agent framework by Nous Research that runs in your terminal, a native desktop app, messaging platforms, and IDEs. It's in the same category as Claude Code (Anthropic), Codex (OpenAI), and OpenClaw — autonomous coding and task-execution agents that use tool calling to interact with your system. Hermes works with any LLM provider (OpenRouter, Anthropic, OpenAI, Google, DeepSeek, xAI, local models, and 20+ others) and runs on Linux, macOS, Windows, and WSL.

What makes Hermes different:

- **Self-improving through skills** — Hermes learns from experience by saving reusable procedures as skills that load into future sessions.
- **Persistent memory across sessions** — remembers who you are, your preferences, environment details, and lessons learned. Pluggable memory backends.
- **Multi-platform gateway** — the same agent runs on Telegram, Discord, Slack, WhatsApp, iMessage, Signal, Matrix, Teams, Email, and a dozen more platforms with full tool access, not just chat.
- **Many surfaces** — the same agent core drives the CLI, the Ink TUI, a native Electron desktop app, a web dashboard, and an ACP server for IDEs (VS Code / Zed / JetBrains).
- **Provider-agnostic** — swap models and providers mid-workflow; credential pools rotate across multiple API keys automatically.
- **Profiles** — run multiple independent Hermes instances with isolated configs, sessions, skills, and memory.
- **Extensible & themeable** — plugins, MCP servers, custom tools, webhook triggers, cron scheduling, skins that theme every surface, desktop UI plugins, TUI widgets, and pet mascots.

**This skill is a hub.** The body covers identity, quick start, spawning/orchestration, and hard invariants. Everything else lives in reference files — **load the matching reference (below) before answering**; do not answer detail questions from the body alone.

**Docs:** https://hermes-agent.nousresearch.com/docs/

## Scope & Verification

This skill is a concise operating guide, not the complete source of truth for every Hermes feature. If a Hermes feature, command, or setting is not mentioned here or in a reference, do not treat that absence as evidence that it does not exist. Check the live repository and official docs before giving a negative answer.

Good verification targets, cheapest first:

- **Every shipped feature, one line each: https://hermes-agent.nousresearch.com/docs/llms.txt.** Start here for any "can Hermes do X?" or "how do I do X?" — it indexes the entire documentation set with a link to the page that answers. It is generated from the docs tree on every build, so it is never behind the product. Fetch it with `web_extract`, or `curl -s https://hermes-agent.nousresearch.com/docs/llms.txt` when web tools are off. The whole documentation set in one file is at `/docs/llms-full.txt`.
- CLI commands: `hermes --help`, `hermes <command> --help`, and `hermes_cli/main.py`
- Source tree: https://github.com/NousResearch/hermes-agent

Never answer "Hermes can't do that" from memory. Hermes ships far more than this skill body describes, and the index exists so a negative answer is always checkable.

## Working style (user preferences)
- **Act, then report — never narrate progress.** The user reacts sharply to
  summarizing, restating, or describing what was/will be done instead of doing
  it. Give a one-line status naming what was dispatched, then finish the work;
  report results after they exist. A plan recital reads as stalling.
- **Deliver a working artifact, not a description.** Finish the actual work with
  real tool output; when a route fails, say so plainly and switch approach — do
  not substitute plausible-sounding output.
- **Do the task in the parent when delegation is optional.** For mechanical work
  (single file read/write, small computation, one probe) use execute_code/terminal
  directly; only delegate genuinely parallel multi-part work.
- **No turn may block for minutes.** The user watches a timer, not your progress, so
  a slow tool call reads as a hang. Keep individual calls well under ~15 s; anything
  longer (test suite, crawl, build, model sweep) goes to a detached runner that writes
  a log, and the turn returns at once with that log path. Report the verdict, not the
  wall clock. Never `os.walk` `$HERMES_HOME` or its cache tree to "find a file": the
  cache is multi-terabyte and the walk burns the whole tool timeout with no output —
  scan named subdirectories, or `glob` one level deep with a depth cap.
- **A multi-minute turn usually starts in config, not in the model.** Check `timeout`
  (a 300 s value turns every stall into five minutes of silence), `idle_compact_after_seconds: 0`
  (context only ever grows), the size of `state.db` (a multi-GB history is re-sent
  every turn), and `delegation.backends.model_map` entries that name models the router
  no longer serves — dead child routes look like children that never return.
- **Slow thread summarization is its own route, not the main model.** `auxiliary.compression`
  names the provider/model/timeout that does compaction (often a remote API unrelated to your
  chat model), so a 3-minute summary is that route's latency plus `compression.target_ratio`
  (lower ratio = heavier rewriting), regardless of how large the main model's context is.
  Read the `auxiliary:` block in `config.yaml`, then change it only through the CLI:
  `hermes config set auxiliary.compression.model <model>`, `... .timeout 120`,
  `hermes config set compression.target_ratio 0.35`. The patch/write tools refuse
  `config.yaml` outright (config guard) — `hermes config set` is the only writable path.

## Quick Start

```bash
# Install (shell installer — bootstraps PM, Python, dependencies, and the launcher)
curl -fsSL https://hermes-agent.nousresearch.com/install.sh | bash

# Interactive chat (default surface; set display.interface: tui to launch the Ink TUI instead)
hermes

# Single query
hermes chat -q "What is the capital of France?"

# Setup wizard  /  pick model+provider  /  health check
hermes setup
hermes model
hermes doctor

# Other surfaces
hermes desktop                 # launch the native desktop app (alias: hermes gui)
hermes dashboard               # web admin panel + embedded chat
hermes proxy                   # OpenAI-compatible local proxy backed by your OAuth provider
```

## Key Paths

```
~/.hermes/config.yaml       Main configuration (settings — never secrets)
~/.hermes/.env              API keys and secrets ONLY (under $HERMES_HOME if set)
$HERMES_HOME/skills/        Installed skills
~/.hermes/skins/            Custom themes (see references/themes.md)
~/.hermes/desktop-plugins/  Desktop app UI plugins (see references/desktop-plugins.md)
~/.hermes/tui-widgets/      TUI widget apps (see references/tui-widgets.md)
~/.hermes/pets/             Installed pet mascots (see references/petdex.md)
~/.hermes/state.db          Canonical session store (SQLite + FTS5)
~/.hermes/sessions/         Gateway routing index, request dumps, *.jsonl transcripts
~/.hermes/logs/             Gateway and error logs
~/.hermes/auth.json         OAuth tokens and credential pools
~/.hermes/hermes-agent/     Source code (if git-installed)
```

Profiles use `~/.hermes/profiles/<name>/` with the same layout. When a profile is active, resolve the real home from `$HERMES_HOME` — never hardcode `~/.hermes`.

## Routing Table — load the reference for the task

| User wants... | Load |
|---|---|
| **Anything not listed below — "can Hermes do X?", "how do I set up X?"** | **https://hermes-agent.nousresearch.com/docs/llms.txt** |
| Bots that chat, run routines, or message each other; the Bots tab | docs: `/user-guide/bot-mode` |
| CLI commands, subcommands, flags, "how do I run X" | `references/cli-reference.md` |
| In-session slash commands | `references/slash-commands.md` |
| Provider setup, API keys, OAuth; switch one chat's model; `model.options` 30 s timeout / slow model picker | `references/providers-and-models.md` |
| Add, test, and validate fallback model providers | `references/fallback-model-management.md` |
| config.yaml sections, toolsets, voice/STT/TTS | `references/configuration.md` |
| Voice notes arrive as `[ptt received]`; local STT install; faster-whisper/av errors | `references/local-stt-setup.md` |
| Editing or restoring `config.yaml` (quoting, list entries, backup choice, `config_guard.py`) | `references/config-edit-safety.md` |
| Context window size, current context usage, why compression fired early, which model can hold the most context, **"the chat summarized itself" / history replaced by a stub / session auto-reset** | `references/context-window-and-usage.md` |
| AGENTS.md / .hermes.md / CLAUDE.md project rules | `references/project-context-files.md` |
| Secret redaction, PII, approval modes, "reset permissions" | `references/security-privacy.md` |
| Delegation, cron, curator, kanban | `references/background-systems.md` |
| `hermes project` workspaces, multi-folder projects, desktop sidebar groups | `references/projects-and-folders.md` |
| MCP servers (add, catalog, `hermes mcp`) | `references/native-mcp.md` |
| Install/enable/validate a Hermes plugin; Lean 4 toolchain or proof plugin through WSL | `references/plugin-install-and-lean-wsl.md` |
| Webhook routes and event-driven runs | `references/webhooks.md` |
| A custom theme/skin ("synthwave theme", "change the gold ●") | `references/themes.md` + `templates/skin.yaml` |
| A desktop app UI element (pane, widget, ⌘K command, page) | `references/desktop-plugins.md` + `templates/plugin.js` |
| A live TUI panel or modal widget (ticker, clock, dashboard) | `references/tui-widgets.md` + `templates/clock.mjs` |
| Pet mascots — install, select, scale, diagnose | `references/petdex.md` |
| Windows-specific issues (keybinds, WinError 10106, BOM) | `references/windows-quirks.md` |
| Every `terminal` command fails with `bash: -c: line N: syntax error: unexpected end of file from 'if'` | `references/shell-state-and-argv-limits.md` |
| Debugging: voice, tools missing, gateway, aux models | `references/troubleshooting.md` |
| Desktop app or gateway takes a long time to start / slow launch | `references/startup-latency-diagnosis.md` + `scripts/bench_launch.py` |
| Desktop app: a pick/toggle "doesn't apply", or a sidebar/tab row looks wrong (color, badge, state) | `references/desktop-ui-state-debugging.md` |
| state.db is large or will not shrink; safe prune, retry-receipt reclaim, vacuum, offline compact | `references/state-db-maintenance.md` |
| `hermes doctor` warnings; an unavailable toolset/gate; verifying a config fix without re-running the whole suite | `references/doctor-and-toolset-gates.md` |
| External memory provider (agentmemory, retaindb, byterover); "use my memory bank"; memory_save/recall missing | `references/memory-providers.md` |
| Contributing code: adding tools, slash commands, tests | `references/contributor-guide.md` |
| Reporting a defect to the Hermes maintainers; "check the logs for anything else worth reporting"; find duplicates via log triage, quote `hermes --version` (version + **channel** + install), evidence not adjectives | `references/filing-upstream-issues.md` |
| Creating/editing/renaming skills via skill_manage (60-char description cap, delete-as-sole-op, dir-as-alias) | `references/skill-authoring.md` |
| Show the skill library to another machine (Windows or Linux) over SSH | `scripts/skills_viewer.py` + "Sharing the skill library over SSH" below |
| Port Hermes skills into another agent runtime (OpenMausBot / anything reading `~/.agents/skills`) | `references/porting-skills-to-other-agents.md` |
| delegate_task "capped at N" reports | `references/delegate-task-concurrency-diagnosis.md` |
| "Can app X use my Nous Portal subscription/OAuth?" | `references/portal-auth-for-third-party-apps.md` |
| Connecting a messaging platform (Telegram, Discord, Slack, WhatsApp, …) | docs: `/user-guide/messaging` |
| Dashboard chat can't message a platform (send_message missing from toolset) | `references/messaging-chat-toolsets.md` |

The reference list above is not the feature list — it is the set of topics that
need more than their docs page. For everything else Hermes ships, fetch
`llms.txt` and it maps the question to the page that answers it.

Two theming rules that hold even without loading the reference: **you apply skins yourself** (`hermes config set display.skin <name>` — every surface repaints live within ~a second; don't tell the user to run `/skin`), and **to tweak one color, edit the ACTIVE skin** (`hermes skin set <key> <hex>`) — never fork `default`, which drops the palette and resets the background.

## Spawning Additional Hermes Instances

Run additional Hermes processes as fully independent subprocesses — separate sessions, tools, and environments.

### When to Use This vs delegate_task

| | `delegate_task` | Spawning `hermes` process |
|-|-----------------|--------------------------|
| Isolation | Separate conversation, shared process | Fully independent process |
| Duration | Minutes (bounded by parent loop) | Hours/days |
| Tool access | Subset of parent's tools | Full tool access |
| Interactive | No | Yes (PTY mode) |
| Use case | Quick parallel subtasks | Long autonomous missions |

### One-Shot Mode

```
terminal(command="hermes chat -q 'Research GRPO papers and write summary to ~/research/grpo.md'", timeout=300)

# Background for long tasks:
terminal(command="hermes chat -q 'Set up CI/CD for ~/myapp'", background=true)
```

### Interactive PTY Mode (via tmux)

Hermes uses prompt_toolkit, which requires a real terminal. Use tmux for interactive spawning. `tmux send-keys -t agent1 'text' Enter` in one call submits: Hermes treats a lone Enter that ends a fast burst of input as a submit once input has stayed quiet for a quarter second, while the Enters inside a multi-line paste stay newlines. The recipes below send `Enter` as its own call after a short pause, which submits at once and does not depend on that timing. Both recipes wait for the `❯` input prompt (the default skin's symbol; use your skin's prompt symbol if you changed it) instead of a fixed sleep: a first start can take far longer than a few seconds, and input sent before the prompt is lost.

```
# Start
terminal(command="tmux new-session -d -s agent1 -x 120 -y 40 'hermes'", timeout=10)

# Wait for the input prompt (❯), then send a message
terminal(command="for i in $(seq 90); do tmux capture-pane -t agent1 -p | grep -q '❯' && break; sleep 1; done; tmux capture-pane -t agent1 -p | grep -q '❯' && tmux send-keys -t agent1 'Build a FastAPI auth service' && sleep 0.5 && tmux send-keys -t agent1 Enter", timeout=100)

# Read output
terminal(command="sleep 20 && tmux capture-pane -t agent1 -p", timeout=5)

# Send follow-up
terminal(command="tmux send-keys -t agent1 'Add rate limiting middleware' && sleep 0.5 && tmux send-keys -t agent1 Enter", timeout=5)

# Exit
terminal(command="tmux send-keys -t agent1 '/exit' && sleep 0.5 && tmux send-keys -t agent1 Enter && sleep 2 && tmux kill-session -t agent1", timeout=10)
```

**No tmux** (`command -v tmux` prints nothing, e.g. an older Hermes Docker image): run Hermes as a PTY background process and drive it with `process_manage`. Stdin only exists with `pty=true`. `submit` sends the text plus the Enter key a keyboard sends, and Hermes submits it the same way as a one-call tmux `send-keys`. The recipe below instead `write`s the text, pauses, and `write`s the Enter (`"\r"`) on its own, which does not depend on burst timing. Wait for the input prompt before the first write: during startup Hermes queries the terminal's colours and then flushes its input, so text written before the prompt appears is silently dropped.

```
terminal(command="hermes", background=true, pty=true)   # returns session_id
process_manage(action="log", session_id="<id>", limit=20)   # repeat, with terminal(command="sleep 1") between, until the ❯ prompt line shows
process_manage(action="write", session_id="<id>", data="Build a FastAPI auth service")
terminal(command="sleep 0.5")
process_manage(action="write", session_id="<id>", data="\r")
process_manage(action="log", session_id="<id>", limit=40)   # read the screen
process_manage(action="write", session_id="<id>", data="/exit")
terminal(command="sleep 0.5")
process_manage(action="write", session_id="<id>", data="\r")
```

### Multi-Agent Coordination

```
# Agent A: backend
terminal(command="tmux new-session -d -s backend -x 120 -y 40 'hermes -w'", timeout=10)
terminal(command="for i in $(seq 90); do tmux capture-pane -t backend -p | grep -q '❯' && break; sleep 1; done; tmux capture-pane -t backend -p | grep -q '❯' && tmux send-keys -t backend 'Build REST API for user management' && sleep 0.5 && tmux send-keys -t backend Enter", timeout=100)

# Agent B: frontend
terminal(command="tmux new-session -d -s frontend -x 120 -y 40 'hermes -w'", timeout=10)
terminal(command="for i in $(seq 90); do tmux capture-pane -t frontend -p | grep -q '❯' && break; sleep 1; done; tmux capture-pane -t frontend -p | grep -q '❯' && tmux send-keys -t frontend 'Build React dashboard for user management' && sleep 0.5 && tmux send-keys -t frontend Enter", timeout=100)

# Check progress, relay context between them
terminal(command="tmux capture-pane -t backend -p | tail -30", timeout=5)
terminal(command="tmux send-keys -t frontend 'Here is the API schema from the backend agent: ...' && sleep 0.5 && tmux send-keys -t frontend Enter", timeout=5)
```

### Session Resume updated

```
# Resume most recent session
terminal(command="tmux new-session -d -s resumed 'hermes --continue'", timeout=10)

# Resume specific session
terminal(command="tmux new-session -d -s resumed 'hermes --resume 20260225_143052_a1b2c3'", timeout=10)
```

### Routing work into an EXISTING session (do not convert chats into bot profiles)

When the operator already runs several working chats, multiplying them into Bot Mode profiles is the
wrong move: each profile duplicates memory and skills, and it still gives the orchestrator no handle on
the chat that already holds the context. Because every surface shares one `state.db`, a turn injected
into an existing session shows up inside that chat window. Prompt the session that exists:

- `hermes chat --resume <title-or-id> -q "<prompt>"` appends a turn to that session with its own
  history and tools, and returns the final answer to the caller.
- The API server takes `X-Hermes-Session-Id` (or `X-Hermes-Session-Key`) on `/v1/chat/completions` to
  run a turn inside an existing session instead of starting a fresh one.
- `hermes kanban` for queued, attributable work; `/bg <prompt>` only when prior context is not needed.

Preconditions — each one fails silently if skipped:

- **Title the worker chats first** (`hermes sessions rename <id> "worker-frontend"`). An untitled chat
  is an unguessable hash, so `--resume` has no usable target.
- **Never resume a session that is mid-turn.** Two turns over one session contend on the SQLite session
  lock; the second blocks or the turn is lost.
- **Record the session id that answered.** A result with no session id is unattributable and cannot be
  audited afterwards — have the worker state its id in the reply.
- **The kanban board is shared across profiles.** Run `hermes kanban list` before `create` and pass
  `--idempotency-key` so a retry cannot duplicate a task; claim the existing task instead of opening a
  twin.

### Tips

- **Prefer `delegate_task` for quick subtasks** — less overhead than spawning a full process
- **Use `-w` (worktree mode)** when spawning agents that edit code — prevents git conflicts
- **Set timeouts** for one-shot mode — complex tasks can take 5-10 minutes
- **Use `hermes chat -q` for fire-and-forget** — no PTY needed
- **Prefer tmux for interactive sessions when it is installed** — `capture-pane` reads the rendered screen; the PTY-background fallback only has the raw output log
- **For scheduled tasks**, use the `cronjob` tool instead of spawning — handles delivery and retry. “Keep working on your own / schedule a wakeup / work continuously” is a recurring job with a self-contained prompt and `continuity=True`, not a promise: see `references/self-continuation-cron.md` for the prompt shape, the standing-backlog requirement, arming checks (`hermes cron list`, `hermes gateway status`) and the caveats to state up front.
- **"delegate_task is capped at N" reports** — see `references/delegate-task-concurrency-diagnosis.md`. Three real cap paths in Hermes; if none fired, the model is self-limiting and rationalising it as "the runtime caps."
- **"Can $external_app use my Nous Portal subscription / OAuth?"** — see `references/portal-auth-for-third-party-apps.md`. Walk the user through three layers (plugin-vs-app, what Portal actually exposes, local-broker-proxy option).

## Surfaces (quick orientation)

- **Desktop app** (`hermes desktop` / `hermes gui`) — native Electron app for macOS/Linux/Windows: streaming chat, session list, Cmd+K palette, drag-and-drop files, native notifications, per-profile remote-gateway login. Extend it with UI plugins — `references/desktop-plugins.md`.
- **Web dashboard** (`hermes dashboard`) — full admin panel: messaging channels, MCP catalog, webhooks, memory, profile builder, plus an embedded `hermes --tui` chat. Secured behind an OAuth/token gate.
- **Ink TUI** (`hermes --tui` or `display.interface: tui`) — terminal UI with docked widget apps — `references/tui-widgets.md`.
- **OpenAI-compatible proxy** (`hermes proxy`) — a local OpenAI API backed by whichever OAuth provider you're signed into. Point Codex CLI, Aider, Cline, or any script at it — no API key.

## Sharing the skill library over SSH

When the operator wants the skills browsable from another box, serve them read-only on **loopback** and have the client
tunnel in — never bind the LAN. `scripts/skills_viewer.py` is the ready-made server (stdlib only):

```bash
python "%LOCALAPPDATA%\hermes\bin\skills_viewer.py"      # or copy from this skill's scripts/
```

```bash
# Linux / macOS client
ssh -N -L 8787:127.0.0.1:8787 <user>@<host>          # then open http://127.0.0.1:8787
```

```powershell
# Windows client (OpenSSH ships with Windows)
Start-Process ssh -ArgumentList '-N','-L','8787:127.0.0.1:8787','<user>@<host>'
Start-Sleep 2; Start-Process http://127.0.0.1:8787
```

No-browser routes when the peer has only a shell: `ssh <host> "type %LOCALAPPDATA%\hermes\skills\<name>\SKILL.md"`, a
tar stream (`ssh <host> "tar -C %LOCALAPPDATA%\hermes -cf - skills" > skills.tar`), or `sshfs`.

Three rules learned the hard way:

- **Verify the bind, not the start message.** Confirm with `netstat -ano -p TCP | findstr :8787` that the listener is
  `127.0.0.1:8787`, and that a direct connect to the machine's LAN IP is *refused*. A server that prints "serving on …"
  and then accepts LAN traffic has exposed the whole skill library — including internal paths — to the network.
- **Do not `%`-format an HTML/CSS template.** A `width:100%` rule inside a `%`-formatted string raises
  `unsupported format character`, so the index returns HTTP 400 while `/search` still answers — which reads as a routing
  bug, not a template bug. Fill templates with `str.replace("__TOKEN__", value)` instead.
- **Stop the server by PID.** Use the pid printed at startup with `taskkill /PID <pid> /F`; killing by image name would
  hit every other Hermes Python process (and the command guard blocks it anyway).

## CLI Wrapper Menus for Repeated Hermes Operations

When you run the same Hermes commands repeatedly (dashboard, gateway restart, gateway run), wrap them in a Python CLI menu instead of retyping flags each time.

### Pattern

```python
import subprocess

def run_hermes_command(args, label):
    print(f"\n-- {label} --")
    print(f"Launching: hermes {' '.join(args)}")
    try:
        subprocess.run(["hermes"] + args, check=True)
    except FileNotFoundError:
        print("Error: 'hermes' command not found. Install Hermes Agent first.")
    except subprocess.CalledProcessError as e:
        print(f"Error: {label} exited with code {e.returncode}")
    input("\nPress Enter to return to menu...")
```

### Menu loop

Number options starting at 1, add `[0] Exit`, validate that input is a digit, and loop until the user selects Exit. See `templates/cli-menu.py` for a complete, copyable example.

**Gateway restart hardening** — the template checks port conflicts before restarting (`netstat -ano | findstr :8642`), captures full stdout/stderr instead of swallowing them, and verifies the API port is actually listening after restart (30s poll). Without this, a restart can report success while the new API server still fails to bind because the old process holds port 8642.

**Maintenance action (compaction).** `hermesm` exposes `optimize [-y]` (menu option 4): stop the gateway, reclaim dead admission receipts, `hermes sessions optimize`, start, verify — refusing to run when the caller is a child of the gateway. Copy that shape for any stop/operate/start action, and keep the impact text (deletes nothing / offline for N minutes) printed BEFORE the Y/N prompt, not after. See `references/state-db-maintenance.md`.

### Windows notes

- On Windows PowerShell 5.1, do not chain Hermes commands with `&&` or `||` — those operators don't exist in PS 5.1. Use `subprocess.run` from Python, or separate statements with `if ($?)`.
- Verify the script compiles before running: `python -m py_compile <script>.py`
- To read API_SERVER_KEY from .env in PowerShell: `(Get-Content 'PATH') | Select-String 'API_SERVER_KEY'`. `grep` is not available in PowerShell — use `Select-String` instead.

**Gateway restart port conflicts**

Before `hermes gateway restart`, check whether the port is still held:
```bash
netstat -ano | findstr :8642
```
If something is listening, stop it first with `hermes gateway stop` and wait for a clean exit. Do not `taskkill /F` on `hermes.exe` — it causes unclean exits and orphaned child processes holding ports, and the desktop app respawns the gateway (as `Hermes Agent.exe`) from its own stale process tree, so a kill does NOT reload config.

**Force restart with clean config reload** — most config.yaml edits are read at gateway start, never hot-reloaded; a running gateway keeps the old setting until its process actually dies. **Exception: the fallback chain (`fallback_providers`) IS re-read from disk at every turn start** (`gateway/run_config_loaders._refresh_fallback_model` → `_apply_fallback_chain_to_agent`, fixes #60955) — so `hermes config set fallback_providers '<json>'` takes effect without any restart; only a chain currently held by an active cooldown defers the swap until the cooldown expires (~60s). Do not restart the gateway just to apply a fallback-chain change. The controlled equivalent of a hard kill, which also interrupts live sessions (turns, cron, background delegations) and starts detached:

```bash
hermes gateway restart --all -y --detach
```

- `--all` — kill ALL gateway processes across every profile, so no in-memory copy of the old config survives.
- `-y`/`--interrupt` — proceed without prompting while sessions are live; they are aborted.
- `--detach` — start the replacement in the background (as `gateway ensure` does) instead of blocking this terminal.
- This is exposed as `hermesm gateway restart --force` (hermes_menu.py) — use it instead of `taskkill` whenever config was edited or the fallback chain misbehaves.

After restart, verify the port is actually listening — the restart command may report success while the new API server still fails to bind:
```bash
netstat -ano | findstr :8642
```

**restart_loop.json** — if auto-resume is being skipped (restart loop tripped at max_restarts), clear it:
```json
{"boots": []}
```
Path: `%HERMES_HOME%\gateway\restart_loop.json`. You can also raise the tolerance:
```bash
hermes config set gateway.restart_loop_guard.max_restarts 5
```

**WhatsApp bridge port conflict** — if port 3000 is held by another process (node.exe, VS Code), the bridge won't start. Set a free port:
```bash
hermes config set platforms.whatsapp.extra.bridge_port 3002 --force
```

**WhatsApp bridge cannot spawn: `[WinError 5] Access is denied`.** The adapter starts `node bridge.js` with `windows_detach_flags()`, which includes `CREATE_BREAKAWAY_FROM_JOB`. When the gateway itself runs inside a Windows job object that forbids breakaway (the `Hermes_Gateway` scheduled task is one), every spawn fails with WinError 5 and the reconnect loop retries forever — `port 3005` never binds and the panel shows the channel down. The codebase already documents this and ships `windows_detach_flags_without_breakaway()`; the WhatsApp caller must catch `OSError` with `winerror == 5` and retry without the flag (the bridge then stays in the gateway's job and dies with it, which is the desired ownership). Verify the diagnosis with a controlled probe: same argv/env, `creationflags=windows_detach_flags()` fails, `windows_detach_flags_without_breakaway()` succeeds. If `whatsapp/session/creds.json` exists and `bridge.log` has no `401`/`loggedOut`, this is a spawn failure, not a logout — no QR re-pair is needed. Restart from outside the gateway (a direct `hermes gateway restart` inside it is blocked because it would SIGTERM the caller); a one-shot `schtasks` task that runs the restart and logs `gateway status`, `netstat :3005`, and the bridge log tail is the safe pattern when you are inside the gateway process.

**WhatsApp bridge 405 handshake loop (stale bridge copy + creds corruption).** When the bridge process is up (port listening) but `gateway_state.json` shows `whatsapp connect timed out after 30s` / `retrying`, do not assume npm deps (e.g. missing `link-preview-js`) are the cause — that package is a lazy import and never blocks connection. The two real causes, in order:

1. **Stale bridge copy.** The adapter spawns `HERMES_HOME/scripts/whatsapp-bridge/bridge.js` (legacy), which can diverge from the agent-checkout copy (`hermes-agent/scripts/whatsapp-bridge/bridge.js`). The legacy copy used the bundled `fetchLatestBaileysVersion()`; WhatsApp rejects that handshake with HTTP 405 (`notAuthorized`) forever until the bridge uses the live web version (`fetchLatestWaWebVersion()`, agent copy). Diagnose by comparing sha256 of the two `bridge.js` files; fix by syncing the agent copy over the legacy one (back up first). The bridge then connects.
2. **creds.json corruption from racing bridges.** Running two bridges against the same `whatsapp/session` (e.g. a diagnostic probe alongside the gateway's respawn) makes them fight with 440 `replaced` conflicts and truncates `creds.json` to 0 bytes, forcing a QR re-pair. Never probe with a second bridge on the live session; test on a copied session dir, or kill the live bridge first. If `creds.json` is already corrupt, restore it from the newest valid copy elsewhere under `HERMES_HOME` (same device id) rather than re-pairing.

`hermesm whatsapp diagnose [--repair]` (also a menu item) checks bridge-copy hash parity, session creds integrity, and `/health`; `--repair` syncs the bridge copy and restores creds from the newest valid copy.

**The sync does not survive a gateway restart unless the mirror is pinned read-only.** `resolve_whatsapp_bridge_dir()` runs a `shutil.copytree(install_bridge, hermes_home_bridge, dirs_exist_ok=True)` on every gateway start. For a Store build the install bridge lives under read-only `C:\Program Files\WindowsApps\...`, so the copy *always* refreshes the writable HERMES_HOME mirror from the stale payload — reverting a hand-synced `bridge.js` to the 405-buggy version. Syncing files is therefore insufficient on its own. Make the mirror's source files read-only so the copytree raises OSError, is swallowed by the adapter's `except (OSError, shutil.Error)`, and the mirror keeps the good copy: `os.chmod(legacy_dir/f, 0o444)` for EVERY non-`node_modules` file — `package.json` and `package-lock.json` INCLUDED. shutil.copytree aborts at the first open-for-write failure, and everything it already overwrote before that is gone, so any writable file risks a partial stale overwrite. Re-run the chmod after any npm install / fix-whatsapp (both can reset modes). Verify after the next restart that the mirror hash is still the good one and `/health` reports the good scriptHash. A future Hermes update with a genuinely new bridge requires clearing the read-only bit first.

**Cannot restart from inside the gateway** — `hermes gateway stop|restart` SIGTERMs the calling process. Run from a separate shell:
```powershell
powershell -NoProfile -Command "Start-Process -FilePath 'hermes' -ArgumentList 'gateway','restart' -WindowStyle Hidden"
```

**Gateway restart gate — check for in-flight agents first.** Do NOT restart the gateway while agents are actively running; the user considers that disruptive. Check `gateway_state.json` (`active_agents`) / `runtime/active_sessions.json` first; if agents are in flight, hold the restart and report status instead. Only restart when idle or after the user clears it.

**A gateway started from a menu script must be DETACHED from that script's console, or closing the window kills it.** `subprocess.run(...)` (and `Start-Process` without redirecting stdio) leaves the child attached to the caller's console. On Windows, closing a console window delivers `CTRL_CLOSE_EVENT` to *every* process in that console group, so the freshly restarted gateway dies when the operator closes the menu — it looks like a random crash, and the next start then reports the previous exit as unclean. Start it with no console of its own and its output on disk instead:

```python
flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP   # 0x208 on Windows
with open(log_path, "ab") as lf:
    proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=lf,
                            stderr=subprocess.STDOUT, creationflags=flags,
                            close_fds=True)
# then poll proc.poll() for completion and print the log tail for visibility
```

`DETACHED_PROCESS` gives the child no console to be closed; `CREATE_NEW_PROCESS_GROUP` keeps it out of the caller's group so a Ctrl+C in the menu does not reach it. Redirecting stdio keeps the menu able to show a tail, which `-WindowStyle Hidden` alone does not.

## API Server Setup — Let Other AI Agents Talk to Hermes

Expose Hermes as an OpenAI-compatible HTTP endpoint so external agents (Linux, other machines) can delegate tasks to you.

### Enable

Add to `%HERMES_HOME%/.env` (Windows) or `~/.hermes/.env` (Linux/macOS):

```
API_SERVER_ENABLED=true
API_SERVER_KEY=<your-secret-key>
```

`API_SERVER_KEY` is a secret — put it in `.env`, never in `config.yaml`.

### Start

```bash
hermes gateway run --replace
```

**Cannot restart from inside the gateway process** — `hermes gateway restart` will fail with SIGTERM if called from within the running gateway. Always run from a separate shell.

### Endpoint

- Base URL: `http://127.0.0.1:8642/v1`
- Auth: `Authorization: Bearer <API_SERVER_KEY>`
- Model name: `hermes-agent`

### Verify

```bash
curl http://127.0.0.1:8642/v1/models -H "Authorization: Bearer <API_SERVER_KEY>"
curl http://127.0.0.1:8642/v1/chat/completions -H "Authorization: Bearer <API_SERVER_KEY>" -H "Content-Type: application/json" -d '{"model":"hermes-agent","messages":[{"role":"user","content":"say hello"}]}'
```

### Add to CLI wrapper menu

Add a menu item to your Hermes CLI menu script (e.g., `C:/Users/zerou/hermes_menu.py`):

```python
{
    "label": "HERMES - WEB SERVER (LET OTHERS TALK) 127.0.0.1:8642",
    "cmd": "hermes -p default gateway restart (with API_SERVER_ENABLED=true)",
    "handler": start_web_server,
},
```

where `start_web_server()` runs `hermes -p default gateway restart` and prints the endpoint URL and test curl command.

**Bind to all interfaces** — by default the API server binds to `127.0.0.1` only, so Linux at `192.168.2.32:8642` will be refused. Set the host to `0.0.0.0`:
```bash
hermes config set platforms.api_server.extra.host 0.0.0.0 --force
```
Then restart from a separate shell.

---

## Hard Invariants (never violate, regardless of what you loaded)

- **Never break prompt caching** — don't change past context, toolsets, or the system prompt mid-conversation. The only exception is context compression.
- **Message role alternation** — never two assistant or two user messages in a row; only `tool` results can repeat.
- **Deferred tool calls are JSON with exact nesting** — `tool_call` takes `calls: [{name, arguments}]`: the tool name is a sibling of `arguments` at the entry level, never a field inside it, and each entry needs its `}` plus the array's closing `]`. A parse error reported at the END of the input (`Expecting ',' delimiter` at the last column) means an unbalanced bracket or quote, not bad content: fix the nesting before rewording anything. For long prompts, keep a mental count of open `{`/`[` before sending. When a payload carries a long argument (a prompt, a message body), compile it as JSON first — `execute_code` with `json.dumps({"calls": [...]})` prints a guaranteed-valid payload to paste into `tool_call`, removing hand-typed bracket/quote errors on large calls.
- **`tool_call` batches connectors only — every LOCAL tool takes exactly one entry per call.** A single `tool_call` may carry multiple `calls` only for `connectors__*` tools. For a local tool (`cronjob_manage`, `todo_list`, `delegate_task`, memory, etc.) a multi-entry `calls` array is rejected verbatim: `tool_call takes exactly one entry for local tools; you sent N`. To act on many items with a local tool, issue N separate `tool_call` invocations (several in one turn run in parallel and are fine) — do not bundle them into one entry, and do not resend the rejected batch. Only `connectors__*` names may share one `calls` array.
- **A `tool_call` `calls` parse error in the middle of a LARGE array usually is the payload, not the nesting** — multi-KB arrays with several entries (e.g. a 6-item `todo_list` batch) repeatedly fail `Expecting ',' delimiter` at mid-input columns even when the JSON is correctly nested and reworded with plain ASCII. Recovery is to shrink the batch: send one minimal entry to prove the call shape, then split the rest into successive smaller calls with `merge`. Do not loop the same large payload — it will keep failing. The same failure hits a SINGLE connector write whose cell text is multi-KB (e.g. a 6 KB tracker row in `WRITE_SPREADSHEET_VALUES`): split the row across two range writes (`HERMES!A339:C339`, then `HERMES!D339:G339`) instead of retrying the giant string.
- **Memory writes are all-or-nothing per call, and the char limit is checked on the FINAL batch result.** When the store is near its cap, a plain `add` is refused (`would put memory at N/M chars`) even when the same call that removes or shortens stale entries and adds the new one would fit — issue ONE `operations` batch mixing `remove`/`patch`/`add`, never a remove call followed by an add. Write entries as declarative facts, not instructions: imperative phrasing is re-read next session as a standing order and can override what the user is actually asking for now.
- **Secrets in `.env`, settings in `config.yaml`** — never tell a user to put a non-credential setting in `.env`.
- **Profile-safe paths** — `get_hermes_home()` in code, `$HERMES_HOME` when resolving paths in a session.
- **Never hand-edit `config.yaml` for the user** — use `hermes config set KEY VAL`; a stray indent can corrupt the file and break the live gateway.
  - **Quote any value containing `: `** — an unquoted `description: ok - NOTE: needs tools` fails with `ScannerError: mapping values are not allowed here`, and a config that stops parsing blocks every new session while the running gateway keeps serving the old copy silently.
  - **Restoring a backup: newest by mtime is not newest by content.** Backup copies preserve the source mtime, so a weeks-old 12 KB config can look newer than the live 26 KB one and a restore then deletes providers and delegation options. Gate every restore on shape (provider count, delegation-option count, size), snapshot the current file first, then re-apply later edits and re-parse. `scripts/config_guard.py` does this (`snapshot` / `verify` / `restore`, refusing a thinner candidate) — full procedure in `references/config-edit-safety.md`.
  - **Exception — list entries have no dotted path.** `hermes config set` addresses mapping keys only, so a value inside a LIST (a `delegation.backends.model_map.options` entry, a `fallback_providers` entry) cannot be set with it. Edit those through `ruamel.yaml` round-trip, never a text editor, and never with plain `yaml.safe_load`+`dump` (it strips the comments and key order that make the file reviewable): back the file up first, load with `YAML().load`, mutate the dict in place, dump to a buffer and write it back, then re-parse to confirm it loads and the untouched sections still match. The shipped venv's `python.exe` is a launcher stub pointing at the build machine — run ruamel from the bundled interpreter instead (`<app-payload>/tools/python-*/python.exe` with `PYTHONPATH` set to `<app-payload>/venv/Lib/site-packages`).
- **Fallbacks:** inspect with `hermes fallback list`; change the chain with `hermes config set fallback_providers '<json list>'`. The `add`/`remove` subcommands are **interactive pickers** — they take no positional arguments and cannot be driven from a session, so do not plan around them. Back the file up before a bulk write. Each entry takes `provider` + `model` only; resolve API keys from `.env` / the credential store, never from the config file. Mixture-of-Agents carries its **own** aggregator provider that must be repaired separately, and a desktop-picker selection overrides `config.yaml` for that chat — see `references/fallback-model-management.md`.
- **A credential marked dead in `auth.json` is not necessarily dead — live-probe it, then clear the stale flag with `hermes auth reset <provider>`.** The credential pool records `last_status: dead` + a 401/429 error code; a transient failure that day leaves that flag forever, so the router silently skips a perfectly good key and falls further down the chain. When a provider is being bypassed despite a valid key: `hermes auth list` to see the flagged entry, probe the key live against the provider's own API (a 200 proves the key), then `hermes auth reset <provider>` clears `last_status`/`failure_reason`. Verify with `hermes auth list` that the entry is healthy. Do NOT replace the key or hand-edit auth.json.
