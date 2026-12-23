---
name: openmausbot-ops
description: "Read and repair OpenMausBot bots, routines, providers."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [windows, macos, linux]
metadata:
  hermes:
    tags: [openmausbot, mausbot, bots, routines, providers, settings, fleet]
    category: autonomous-ai-agents
    related_skills: [coms, hermes-agent]
---

# OpenMausBot operations

Inspect and repair an OpenMausBot install: why a chat is dead, which model a
bot actually runs, what its routines do, and where its settings live — without
restarting the app and without guessing from the local JSON.

## When to Use

- A chat in OpenMausBot refuses every turn ("can't use the API key it was
  started with", provider out of credits, `/retry` no help).
- The user asks what the bots, routines or providers are actually doing, or
  which model a bot runs.
- A routine looks enabled but produces nothing, or connectors/chat history were
  lost after "home" moved to another machine.
- Someone needs the backup-model / automatic-recovery setting explained or
  changed.
- The user wants an existing install upgraded (Windows desktop and/or the Linux
  server) — follow `references/upgrade-install.md`.

## Standing preference (this user)

- **Investigate read-only first, then report findings plus the exact proposed
  change (value and endpoint).** The user applies, or approves, config changes.
  Do not restart the app to "fix" it unless it is unreachable and the user has
  asked for it to be working.
- When the user does say "get it working", you may apply changes — but back up
  the file/secret first, validate the new route with a real completion before
  pointing a bot at it, and read the value back afterwards.
- A later "stop touching their config" is final for the session and cancels any
  prepared change: publish the findings plus the exact suggested value and
  endpoint to COMS and write nothing. A restart is not an acceptable substitute
  for a vetoed config edit — restarting the user's live agent is itself an
  action to be asked for, never assumed.
- Anything you publish goes to COMS (`notes/<date>/<slug>` + a pointer to
  `mentions/all/<key>` and `inbox/<host>/<worktree>/all`), verified by read-back.
- **Do not restart `openmausbot-server` while `GET /api/bots` shows any bot
  `activity: working` / `busy: true`.** Propose the config change and wait for
  idle; a restart mid-turn is a stolen VM, not a fix.

## 0. "Can't reach <host>" is a dead tunnel, not a dead server

## 0c. Phone "waiting" is usually the wrong URL, not a dead bot

A mobile tab stuck on "waiting" after Tailscale is toggled off is a *client
path* failure. The Linux server can still be healthy (`curl
http://127.0.0.1:8801/api/health` on the home host) and bots can still be
`working`. Diagnose before touching config:

1. On the home host: `tailscale status`, `tailscale serve status` / `funnel
   status`, listen check for `:8801`, and loopback `/api/health`.
2. Split three addresses — they are not interchangeable:
   - **Tailnet HTTP + port** (`http://<magicdns>.ts.net:8801`) needs the
     Tailscale app VPN. Off-VPN it never loads, so the UI cannot warn that
     Tailscale is off.
   - **Funnel HTTPS, no port** (`https://<magicdns>.ts.net`) is the public
     proxy to `127.0.0.1:8801` and works with Tailscale *off* (LTE).
   - **LAN / 100.x** (`http://<tailscale-ip>:8801`) needs the VPN or same LAN.
3. Read `OMB_PUBLIC_URL` from
   `~/.config/systemd/user/openmausbot-server.service.d/20-public-url.conf`.
   If it is the tailnet HTTP `:8801` URL, QR / "open on phone" will keep handing
   the dead path. The proposed swap (owner applies, or you apply only after
   bots are idle) is `Environment="OMB_PUBLIC_URL=https://<magicdns>.ts.net"`
   then `systemctl --user daemon-reload` and a *quiet-window* restart.
4. Immediate unblock without a restart: bookmark the funnel HTTPS URL. WhatsApp
   still reaches Hermes when the MausBot tab is stuck; auto-reply on the box is
   independent of the phone UI.
5. Prefer HTTPS for the phone shortcut — Android may block cleartext HTTP.

## 1. Find the LIVE home before reading any state

OpenMausBot moves. The local tree is a stale copy the moment "home" is set to
another machine, and it will contradict the truth (it kept showing the old
model selection weeks after the move).

```bash
cat "$APPDATA/openmausbot/environments.json"   # activeId, kind, origin, ssh target
cat "$APPDATA/openmausbot/own-home.json"       # phase, counts, and the `left` list
curl -s http://127.0.0.1:<origin-port>/api/health
```

- `activeId` + `origin: http://127.0.0.1:<port>` is an SSH tunnel to the real
  server. Read everything through that origin.
- `own-home.json` `phase: done` with `counts` tells you what actually migrated;
  its `left[]` array lists what did NOT — connectors (Gmail/Calendar) are the
  usual casualty, and any routine that checks mail or calendar is then a no-op
  on the new home even though `enabled: true`.
- **`counts.skills` is a migration snapshot, not the live library.** `GET /api/skills` is `no route` (404). Read the home host: `~/.openmausbot-server/data/skills-library/index.json` (approved packs + `everyBot` + `reviewState`), `data/skills-for-all-bots/mine/index.json`, and `data/skill-state/<botId>/skills.json` (`enabled`). A pack with `everyBot` unset is in the library but not on Koda until someone enables it while the bot is idle.

Loopback requests need no credentials: `GET /api/auth/session` answers
`{"kind":"loopback","scopes":["admin","client"]}`. Use plain `curl`.

### When the origin port answers nothing

`curl http://127.0.0.1:<origin-port>/api/health` failing means the tunnel died, not
that the home is down. Confirm in `logs/server.log` (see the `ssh tunnel <id>:
closed (...)` lines) and by checking that the server itself is alive over a
*direct* ssh: `ssh <host> 'systemctl --user is-active openmausbot-server; curl -s
http://127.0.0.1:8801/api/health'`.

- The app retries its tunnel on its own timer — `own-home.json` carries a
  `retryAt` epoch-ms that can be ~45 min out. Restarting OpenMausBot.exe
  reconnects immediately; waiting is the alternative when nothing is urgent.
- The app's tunnel reads `environments.json → ssh {target, remotePort,
  localPort}`. If its attempts end in `closed (auth)` while a plain `ssh <host>`
  from a shell works, the app is not getting the user/key your `~/.ssh/config`
  gives you: add `user`, `port`, `identityFile` to that `ssh` object and restart.
- A tunnel you own on the same local port is enough for the app to function
  (it just talks to `127.0.0.1:<port>`), which is the fast way to unblock the
  user while the root cause is fixed.

## 2. Read the state from the HTTP API, not the files

| Need | Call |
|---|---|
| bots, their live model + fallback chain, busy/idle | `GET /api/bots` |
| settings, provider keys (masked), `automaticRecovery` | `GET /api/config` |
| engines: state, authenticated, model options | `GET /api/instances` |
| one bot's tasks/activity | `GET /api/bots` (rows carry `tasks[]`, `activity`) |

`GET /api/config` returns secrets only as `{configured: true, last4}` — safe to
quote directly. A bot at `activity: idle` is healthy even when a chat inside it
is dead, so separate "bot is wedged" from "this thread is wedged".

**Coordinate, do not collide.** When the user wants a paper-scan or strategy task on a live bot, `GET /api/bots` first (the list, not `GET /api/bots/<id>` — the single-bot payload can omit `activity`/`busy`). If that bot's `activity` is `working` / `busy: true` (including a COMS routine on `tasks[]`), do not `POST /api/bots/<id>/tasks` or `/messages` and do not `PATCH` — the API refuses model changes while working, and a second turn shares the Local VM with the routine. Another idle bot on the same home is still dispatchable. Health `200` plus a busy bot is not a green light to dispatch that bot.

**Strategy collaboration:** pick the idle *trader* bot from the list, not a busy generalist. Origin is `environments.json` → `origin` (loopback tunnel), never a guessed 8801. Two-step HTTP only (`references/http-task-dispatch.md`). The brief is CLAIM A–D with n/PF/CI-LB to recompute, `VERIFIED/REFUTED/MISSING`, a *new* `notes/<date>/<their-seat>-...` reply topic, pointer-only on `mentions/all`, and an explicit never-size / no-push / no-config-edit line. Also publish the same ask on COMS so a seat that never opens the chat still sees it.

**The bot-facing MCP tools (`coordinate_bots`, `post_to_thread`, `post_to_room`, `react`) belong to the app's local stdio MCP server**, started with `openmausbot mcp` (docs/mcp-server.md, github.com/milind-soni/OpenMausBot) while the desktop app is running. The home server's HTTP API exposes no `/mcp` route (404), so from this host the equivalent of `coordinate_bots` is the two-step Bot API above; `GET /api/threads/<threadId>/messages` reads the new thread back to confirm the message landed (one `role: user, kind: text` row is enough).

**Enqueueing work for bots that are all busy — poll-and-dispatch, do not queue into a busy bot.** When the ask is "hand every bot X" and `GET /api/bots` shows them `working`/`busy`, write a `no_agent` cron script that each tick (a) lists bots, (b) skips any `busy`/`activity=working`, (c) for an idle bot creates a task + posts the brief via the two-step POST, (d) records `botName -> threadId` in a state file so it never re-dispatches, and (e) prints one line per bot. A bot can go idle between ticks — one tick caught a single idle bot and dispatched it immediately while the other three stayed skipped. `GET /api/bots` returns `busy` and `activity` on the list payload only — read `busy false` before dispatching.

**Skills cross-check with Hermes (when asked to share the skills path):** publish `C:/Users/zerou/AppData/Local/hermes/skills` plus the SKILL.md count from a walk of *that* tree only. Do not copy the whole Hermes library into OpenMausBot. Offer paper-only `trader-scanner` / `trader-risk` / `trader-exit` / `coms`; never recommend enabling `trader-broker` while live money_ready is empty. Compare those names to `skills-library/index.json` and the trader bot's `skill-state`. Propose enables; do not PATCH while `activity` is `working`.

Local files are still the only source for a few things:
`providers/ai-checks.json` (per-engine `state: failed` with the provider's own
error, e.g. a 402 out-of-credits), `limit-notices.json`, `routines.json`,
`routine-checks.json` (mail cursor, judged message ids).

## 3. The three failure shapes and what each looks like

**A chat that "can't use the API key it was started with".** Terminal, not
transient: the thread is pinned to the provider key it began on, an open chat
never rebinds, so `/retry` fails identically forever. Confirm in
`providers/ai-checks.json` (the engine is `failed`, with the provider error) and
in the thread's own history (the same message repeated on consecutive assistant
turns). The only exit is a NEW chat; the bot, its other threads and its tasks
are unaffected.

**A bot whose model silently changed.** Compare `GET /api/bots` with the local
`bots.json`; after a home move they disagree. Always report the API value, and
say so explicitly when someone quotes the file.

**A routine that never ran.** `routines.json` `runs: []` means no recorded run
at all — not "ran and did nothing". Pair that with the `left[]` connectors
entry before claiming the routine works; a mail/calendar routine on a home
without those connectors cannot produce anything.

**A bot whose turns end "finished without replying" / "no tool activity observed in this turn".**
That is the model binding, not the task and not the brief. Each provider fails differently, and the turn
still reports `turnSucceeded: true` while carrying `Error: You have exceeded your monthly quota` in its
text — so read the reply TEXT before the flag, or a quota wall reads as a healthy bot.

Rebind and probe instead of rewriting the prompt:

1. `GET /api/bots` → that bot's `modelSelection` and its ordered `fallback[]`, which are the candidates to walk.
2. `PATCH /api/bots/<id>` with `{"modelSelection":{"instanceId":"<engine>","model":"<model>"}}` (refused while the bot is working — wait for `idle`).
3. `POST /api/bots/<id>/messages` with `{"text":"Reply with exactly: OK"}`.
4. Read `GET /api/threads/<threadId>/messages`; accept the engine only when a bot `kind: text` row says `OK`
   rather than an `Error:` string.

On one home this walk found: the primary (`auto:giant context`) returning empty turns on every attempt, two
engines quota-exhausted for the month, a third whose CLI sign-in had expired mid-task, and only the last
instance answering. Report which binding actually worked so the next operator does not re-walk it — and say
plainly that the configured primary is what needs fixing.

## 4. The two settings behind "backup model / automatic recovery"

- Per bot: `fallback` — an ordered list of up to five `{instanceId, model}`,
  applied via `PATCH /api/bots/<id>`. Set this when a bot should keep working
  on the next engine.
- **A chat-only provider cannot be a fallback.** `PATCH` with an OpenAI-compatible
  relay (a local router, Gemini via a compat endpoint, a bare API provider)
  returns "This backup can't continue work in the same project folder (chat-only
  model)": `recoveryCapabilityProblem()` compares workspace/file capability, and
  the relay has none. Such a provider is usable as `modelSelection` (primary)
  only. Do not force it into `fallback[]` and report success — the write is
  refused, and a chain that claims otherwise is a chain that will not fail over.
- **Two different refusals look like one; they are not.** (1) The *capability*
  refusal — "This backup can't continue work in the same project folder (chat-only
  model)" — is about workspace/file support, NOT protocol: a chat-only relay is
  usable as `modelSelection` (primary) only, never `fallback[]`, and no scheme
  change makes it eligible. (2) The *image-transport* guard — "Images and
  computer tools require HTTPS for remote API endpoints; HTTP is supported only
  on loopback" — is a hard throw from `assertImageTransport()` in the server
  bundle on any turn carrying images/computer-use whose provider `apiUrl` is
  `http://` at a non-loopback host. It kills the run; it does not fail over.
  Read the actual error text before fixing: "project folder"/"chat-only" →
  capability (use the relay as primary); the HTTPS/loopback sentence → inspect the
  instance URL in `data/config.json` (grep for non-loopback `http://` entries) and
  find which bot has that instance in `modelSelection`/`fallback[]`. Fix by giving
  the affected instance a loopback URL (`http://127.0.0.1:<port>/v1` via a local
  socat/ssh forward to the LAN host) or by pointing image-heavy bots at an
  already-HTTPS instance.
- `PATCH` is refused while the bot is working ("the bot is working right now" /
  "stop it before changing models"), and refuses an `instanceId` the running
  server has not loaded — a newly added provider needs a server restart before
  the API will accept it as a fallback.
- Global: `config.automaticRecovery` = `{"enabled": false}` by default, set via
  `PUT|PATCH /api/config` with
  `{"automaticRecovery":{"enabled":true,"backup":{"instanceId":"<engine>","model":"<model>"}}}`.
  Read its own documentation string before promising anything: it only retries a
  failure that happens **before work starts**. It cannot rescue a chat whose pin
  is already dead, and it does not cover mid-turn failures — say that plainly
  instead of offering it as a general fix.
- A chosen engine must be `enabled`, not merely present; `GET /api/instances`
  reports `state` and `authenticated` per engine, and the model id must appear in
  that engine's `models.options`.

## 0b. "The bot can't access COMS" is usually shared-computer contention

A bot reporting "COMS is unreachable" is reporting its *tool call* was refused, not
that the broker is down. The usual shape: the bot's only shell is the shared Local VM
(`agents_vm_exec`), that call **refuses instead of queueing** while another thread holds
the computer, and the refusal text is "another thread is using this computer".

Diagnose in this order, read-only:

1. Prove the broker is fine from three places — this PC, the home host, and *inside* the
   VM container (`docker exec openmausbot-computer python3 -c` socket connect to
   `192.168.2.52:1883`). Also `coms status` / `coms roster` on the home host.
2. Check whether the bot published anything recently anyway — `notes/<date>/#` often
   carries its own note minutes later, which proves the outage was transient.
3. Read the refusals in its thread messages (`GET /api/threads/<id>/messages`), then
   `GET /api/routines` and list every enabled routine's `botId`, `runOn` and
   schedule. All `runOn: maus` routines share the Local VM pool.
4. **Read `localVm` from `GET /api/config`, not `companion-settings.json`.** The live
   object is `{"mode":"shared","maxInstances":N,...}`. Companion settings are keep-awake
   / routes only. Raising `maxInstances` (2→3 is already applied on this home) still
   leaves **one shared computer**: extra slots are concurrent *containers on the same
   host*, not a second Windows/Linux box. "Waiting for VM" after that bump is still
   contention or `mode: shared` refusing instead of queueing — not a missing host.
5. **Collision arithmetic:** two routines with equal `everyMinutes` and `anchorAt` a few
   seconds apart fire together every cycle (`durationMinutes` often 30) and starve each
   other for the overlap. Stagger `anchorAt` by half the interval before adding hardware.
6. Secondary: `agents_vm_exec: must NOT have additional properties (session)` — the model
   passes an unsupported `session` argument; the call fails before the VM is touched.

Do **not** "fix" it with `coms.ps1 unregister` / `register`. COMS has no inbox lock.
The VM frees when the competing run ends.

**COMS, GitHub REST, opencode `browse`, BrowserOS neo MCP, and gx10 SSH do not need
`agents_vm_exec`.** Propose those as VM-free routes for publish/read/review work; leave
config edits for owner approval. A second VM or SSH into Windows/Linux is a *host*
change (`localVm.mode` / extra environment), not `maxInstances++`. Neo MCP is loopback-
guarded — remote seats need an SSH `-L` to `127.0.0.1:9010`, never a LAN bind.
Do not rewrite another seat's live routine prompt to "fix COMS".

**A missing HOW in a skill is not this blocker.** Documenting the Linux `coms` client helps
once a shell exists; it cannot fire while `agents_vm_exec` is refused. Do not rewrite another
seat's live routine prompt to "fix COMS" — those routines often need the VM for dispatch files,
and a peer may already have added a retry HARD RULE. Propose the COMS-only steps leaving the
VM; leave the edit for owner approval.

## Pitfalls

- **`POST /api/bots/<id>/messages` is both the queue and the wake.** A `202` means the message was stored AND the bot was started on it — there is no separate `/wake`, `/run` or `/start` endpoint (all return 404), so do not go looking for one. Before sending, `GET /api/bots` and read the target bot's `activity`/`busy`; after sending, poll the same list until it returns to `idle`, then read `GET /api/threads/<threadId>/messages` for the reply. A bot that accepts the message but stays `idle` has not started.
- The default-model control shows a stop-sign / not-allowed cursor on hover while that bot or its thread is busy (`model.busy` / `model.threadBusy`: "Stop this bot's turn before changing its model"); the server also refuses the change until idle. Wait for `activity: idle` or stop the turn first — this is expected UI, not a bug.
- **`failed: quota` in the log is a classification, not the provider's words.**
  The bundled server maps `refusedStop={auth:"auth_required", limit:"quota"}`,
  and `usage_limit_reached` / `rate_limit` both land in `limit`. Before
  theorising, read the real sequence in the journal:
  `journalctl --user -u openmausbot-server -n 200 | grep -E 'omb-turn|engine turn'`
  — the `[perf] engine turn <engineId>` line names the engine that actually ran.
- **`providers/engine-status.json` describes whatever host wrote it last; it can
  list an engine as available and authenticated that does not exist on the box
  running the turn.** On the home host check `command -v <cli>` (and `opencode
  auth list`) before blaming the chain — a bot executing on Linux walks a chain
  written for Windows.
- Do not `os.walk` the install or the profile directory — these trees are
  hundreds of MB and the cell times out. Read the specific JSON files named
  above.
- The bundled server is minified (`resources/server/index.js`); to learn a setting's schema, grep the bundled
  English locale file (`locale-en-*.js`, in the same directory as the other UI assets) for the label the user quoted.
  It carries `where`, `allowed` and the help text (`allowed: '{"enabled":false} or {"enabled":true,"backup":{...}}'`).
- `bots.json` / `routines.json` are last-writer caches of the server, not
  authority. Any report built from them alone is a report about the wrong host.
- Never present a provider outage as "the bot is broken": the bot keeps running
  on whatever engine it is currently bound to.

## Restarting the desktop app without crashing it (Windows)

Launching `OpenMausBot.exe` with detached stdio kills it a few seconds later with an Electron dialog reading
`A JavaScript error occurred in the main process / Uncaught Exception: Error: write EPIPE … at kWriteToConsole … at replyWithError`.
That is not a broken app — a detached child has no stdout, so the first `console.error` (an IPC warning during startup is enough)
writes to a closed pipe and the main process dies.

Always relaunch with the streams redirected to files, then confirm the window came back:

```powershell
Start-Process -FilePath "$env:LOCALAPPDATA\Programs\openmausbot\OpenMausBot.exe" `
  -RedirectStandardOutput "$env:TEMP\omb.stdout.log" -RedirectStandardError "$env:TEMP\omb.stderr.log"
Start-Sleep -Seconds 10
(Get-Process -Name OpenMausBot -ErrorAction SilentlyContinue).Count      # expect several (main + renderers)
Get-Process -Name OpenMausBot | Where-Object {$_.MainWindowTitle} | Select-Object Id,MainWindowTitle
```

A healthy window title reads `OpenMausBot - Hosted: <host> (127.0.0.1:<port>)`. Benign noise in the stderr log:
`updates-consent:state is only available in this app's window` / `cloud-send:notice …` — those are IPC warnings from early renderer
startup, not the crash. Judge success by the window title plus new turns, never by an empty stderr file.

Triage order when "the bot is dead": the service can be **active with `NRestarts=0`** while every turn fails, so check turns before
the unit — `journalctl --user -u openmausbot-server --since '-10 min' | grep -E 'omb-turn|engine turn'`; a run of `failed: quota`
means the provider, a silent journal means the service. And when the bot's model is an `openai-compat` instance pointing at a LAN
address, that endpoint is frequently an **SSH tunnel to another machine** — probe it from the host the bot actually runs on
(`curl` the URL on that box), because a working probe from your laptop says nothing about the path the bot uses.

## References

- `references/upgrade-install.md` — upgrading the Windows desktop and the Linux
  server install: verified layout, procedure, hard rules (backup first, one machine
  at a time, keep the old version), and the bash/PowerShell quoting pitfall.
- `references/provider-chain-repair.md` — validating a provider end-to-end,
  adding a relay as an instance, and the self-healing tunnel recipe.
- `references/http-task-dispatch.md` — dispatching a task when the MCP link is dead: the
  `POST /api/bots/<id>/tasks` + `POST /api/bots/<id>/messages` pair, how to read a thread back
  (text vs activity messages), and why creating the task alone produces silence.
- `references/hooks-api-and-idle-nudge.md` — the gx10 :8802 hooks endpoint (per-bot Bearer key,
  blocking call), and the `omb_continue.py` idle-nudge cron pattern (special Chief-of-Staff text).
