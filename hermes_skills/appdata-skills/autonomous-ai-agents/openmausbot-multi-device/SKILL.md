---
name: openmausbot-multi-device
description: Use when bots on two machines must share one team map.
version: 1.0.0
author: MausBot
license: MIT
metadata:
  hermes:
    tags: [openmausbot, mausbot, homes, devices, teams, pairing]
    category: autonomous-ai-agents
    related_skills: [gx10-ssh]
---

# One OpenMausBot home across machines

Bots reach each other **only inside one home**. Two computers each running the
desktop app have two homes, so a bot on one can never see a teammate on the
other — that is the cause of "why can't my Windows bot talk to my Linux bot",
not a permissions or model problem. Unify the home; do not look for a peer
setting.

## When to Use

- "I want my Linux and Windows bots on the same team map."
- A bot reports it cannot reach a teammate on another machine.
- A second computer shows an empty Inbox, or bots made on one box are missing
  on the other.
- Pairing a phone, a VPS, or a home server to this app.
- The desktop app shows **no QR code** for phone pairing, or says it "can't reach <host>".

## Verify the state before advising

| Question | How |
|---|---|
| Does the other box already run a server? | `ssh <host> "systemctl --user is-active openmausbot-server; ls ~/.openmausbot-server/data"` |
| Which bots are already there? | read `~/.openmausbot-server/data/bots.json` on that box |
| Can the app reach it over SSH without a password? | the desktop flow needs hostname + key in `~/.ssh/config`; test `ssh -o BatchMode=yes <host> whoami` first |
| What does this computer think it is? | `~/.openmausbot/config.json` — a home has only `onboarding`/`openaiCompat` here when the app itself holds the bots |

## Ways to one home (pick by what exists)

| Home | Use when | Mechanism |
|---|---|---|
| **A server you run** (VPS, home server, Linux box) | an always-on machine is available — the usual right answer | desktop app: **Settings → Devices → Add a device → Your own server** → pick the ssh-config host. The app checks the machine over SSH, installs/repairs under `~/.openmausbot-server`, keeps a systemd *user* unit, and connects through its own `ssh -N -L` tunnel to the server's `127.0.0.1:8799`. Then **right-click that server's circle at the left edge of the window → Make <name> my home**. |
| **My Cloud** | bots must run with every computer off, and a paid plan is acceptable | **Settings → MausBot Cloud** on each computer; the desktop app moves a computer's bots there once and opens My Cloud after that |
| **One of the computers** (Tailscale) | two desktops, no server, no Cloud | on the box with the bots: **Settings → Phone & devices → Your other computers** → pair; on the other: **＋ → Connect to a server**. The first computer must stay on. |

An already-running server on `8799` is adopted as-is; the app does not reinstall it.

**A server on another port is a trap for Add-a-device.** With `serve --port 8801 --lan`
nothing listens on `8799`, so the app provisions a fresh, empty home beside the running
one and the person's bots are not there. Connect as a client instead — mint a link on
that host and paste it into **＋ → Connect to another computer**:

```bash
cd ~/.openmausbot-server && ./node/*/bin/node \
  ./current/node_modules/openmausbot/dist-server/openmausbot.js \
  pair --port 8801 --ttl 24h --label "<this device>"
# → Pairing code  XXXX-XXXX-XXXX, and  http://<lan-ip>:8801/pair#code=XXXX-XXXX-XXXX
```

`pair` defaults to 8799 and otherwise answers **"No MausBot server is running here"** —
pass `--port` matching the running server. The link is single use and dies at the
printed time, so mint it in the turn you hand it over, and confirm the address answers
first (`curl -s http://<lan-ip>:<port>/api/health`).

## No mobile-pairing QR / "can't reach <host>"

Bots live where the SERVER runs (a Linux box / VPS / gx10), not in the desktop app;
the app is only a client. Three failure modes look like "no QR" — check reachability/port
first; a `blocked navigation` log line is often a red herring:

1. **The home port must match what the app's tunnel expects — read it, don't assume 8799.**
   The app reaches a remote home over `ssh -N -L <localPort>:127.0.0.1:<remotePort>` and
   stores both in `%APPDATA%\openmausbot\environments.json` (`ssh.remotePort`,
   `ssh.localPort`, and `origin: http://127.0.0.1:<localPort>`). 8799 is only the default
   for a FRESH home; an existing home may be pinned to another port. Read that file first
   and make the server listen on the stored `remotePort`. **Do NOT "fix" a working home to
   8799** — moving the server off its stored port silently breaks the app ("Can't reach
   <host>") while the phone keeps working, which looks like the change fixed nothing.
   To (re)set the port: back up the systemd user unit, edit `ExecStart` `--port <port>`,
   `systemctl --user daemon-reload && systemctl --user restart openmausbot-server`, then
   confirm `ss -ltnp | grep :<port>` and `curl -s http://127.0.0.1:<port>/api/health`.
   With `--lan` it binds `0.0.0.0:<port>`, so LAN and Tailscale reach it too. Verify the
   app side THROUGH the tunnel: `curl -s http://127.0.0.1:<localPort>/api/bots` should
   list the bots — and a "Can't reach <host>" banner can be a stale status even when the
   tunnel is actually up and `/api/bots` answers.
2. **The app blocked its own pairing page.** `server.log` shows
   `blocked navigation to http://127.0.0.1:8799`. The Settings → Devices QR panel AND
   the `openmausbot login`/`pair` "Allow this terminal" dialog are both served from
   that page, so both fail — do not chase CLI login here, it dead-ends on the same
   broken approval. Workaround: mint the phone pairing **directly on the home host**
   (a standalone `openmausbot serve` has no app-approval gate) and hand the person the
   link/QR — full recipe in `references/pairing-troubleshooting.md`.

3. **The server advertises localhost after pairing.** The QR page loads (so it is
   reachable) but the device then jams at "Connecting to your computer…": the server
   handed it a `127.0.0.1` endpoint. `--lan` on a host whose private address the server
   cannot detect still logs `reachable from this machine only`. Make the SERVER advertise
   a reachable origin: start `serve --lan --public-url http://<reachable-ip>:8799` (or a
   drop-in `Environment="OMB_PUBLIC_URL=http://<reachable-ip>:8799"`) and confirm the log
   line `Reach http://<ip>:8799 ✓ answers as this server`. Note `--public-url` passed to
   `pair` only changes the LINK text; only the serve flag/env makes the post-pair
   endpoints reachable. Keep `--lan` alongside `--public-url`: `--public-url` ALONE flips
   serve into proxy mode and binds `127.0.0.1` only, so LAN/tailnet reach dies — bind all
   interfaces AND advertise by combining `--lan` with `--public-url` (or `--lan` + a
   drop-in `OMB_PUBLIC_URL`).

**The pairing code is single-use and the phone CAMERA consumes it.** Scanning the QR with
the phone's camera opens it in the mobile browser — that browser session pairs and the
MausBot APP never does. Enter the code inside the app (or use the app's own in-app
scanner), not the camera, and mint a fresh code per attempt.

**A raw tailnet IP over http is rejected by the app.** `http://100.x.y.z:8799/...` won't
connect and the app reports "that's not a mausbot code" — it requires **HTTPS, a home
Wi‑Fi (LAN) address, or a `.ts.net` name**. Use the `.ts.net` MagicDNS name (plain http
to it is accepted); get the exact FQDN from `tailscale status --json` → `Self.DNSName`
(`<host>.<tailnet>.ts.net`). Mint with
`pair --port 8799 --phone --public-url http://<that-name>:8799` and the "can't connect"
warning disappears.

**Short code ≠ app credential.** The `XXXX-XXXX-XXXX` code works only in the browser pair
page; pasted into the mobile app it is refused ("that's not a mausbot code"). The app
wants the `omb_pair_…` credential / `openmausbot://pair?…` invite link. Hand the phone the
`.ts.net` LINK (or drive the app's own connect flow), not the bare short code.

## What a move does, and what it does not

- Bots, chats, memory, skills and routines travel; the old computer stops running
  its copy so no routine fires twice.
- **API keys and engine sign-ins do not travel** — sign in to the AI again on the
  new home, and imported routines arrive **paused**.
- **Connected apps can stay behind.** The app records what the move dropped in
  `%APPDATA%\openmausbot\own-home.json` → `left[]` (e.g. "Your connected apps stay on this
  computer: that server has no connected-apps service of its own. Connect them again there in
  Apps."). A routine whose `checks` include `mail` or `calendar` then fires on schedule and
  does nothing at all. Reconnect them on the new home in Apps before reporting any routine as
  working, and treat a `left[]` entry as an open defect, not as migration noise.
- **Never use backup export/import to join two homes**: importing **replaces** the
  receiving home's bots (they go to `.backups/`). The Make-home switch adds them.
- Once moved, the source computer only lends folders, screen and Chrome while its
  desktop app is open and signed in.

## Reading a symptom

| Symptom | Cause |
|---|---|
| New computer shows an empty Inbox and no bots | it has its own home |
| A bot created on one computer is missing on another | different homes |
| "A bot says it can't reach a teammate" | the teammate lives in another home |
| Bots arrived but cannot answer | keys/sign-ins stayed behind |
| Routines did not run after an import | imported routines start paused |

## "It's down" — establish which layer is down before restarting anything

A bot that answers nothing is usually a **provider** problem; a service that will not stay up is a different problem. Separate them
first, because restarting the server never raises a provider limit and destroys the evidence.

1. **Is the unit up, and did it restart itself?**
   `systemctl --user show openmausbot-server -p ActiveEnterTimestamp -p NRestarts -p Restart` plus
   `journalctl --user -u openmausbot-server --since "-60 min" | grep -E 'Stopped|Started|code=killed|Main process exited'`.
   - a `Stopped` → `Started` pair in the same second is a deliberate `systemctl restart`;
   - `Main process exited, code=killed` / OOM is a crash;
   - `NRestarts=0` with an old `ActiveEnterTimestamp` proves the service has not been restarted since then — that is how you
     answer "did you kill it?" with evidence instead of opinion.
2. **Is the HTTP surface alive?** `curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:<port>/health` and
   `ss -tn state established '( sport = :<port> )'` for connected clients. A live `/health` plus established peers means the home is
   serving, whatever a single chat thread is doing.
3. **Are turns failing while it stays up?** `failed: quota` in `[omb-turn]` lines with the unit `active (running)` and turns still
   completing on a fallback is exactly that: the engine chain is refusing, not the server. Read `limit-failovers.json` and the chain
   before touching the unit, and verify the primary endpoint directly with the bot's own key before blaming the provider:
   `curl -s -X POST <baseUrl>/chat/completions -H 'Authorization: Bearer <key>' -d '{"model":"<model>","messages":[{"role":"user","content":"Reply OK"}]}'`
   from the home host AND from the client box — a 200 from one and a refusal from the other localises the problem to a tunnel or
   egress rule rather than to quota.

### Relaunching the desktop app from an automated shell crashes it (EPIPE)

`Start-Process <OpenMausBot.exe>` gives the process **no stdio handles**. Electron's own `console.error` — e.g. inside an IPC error
handler such as `replyWithError` — then writes to a closed pipe and throws
`Uncaught Exception: Error: write EPIPE ... at kWriteToConsole ... at replyWithError`, which kills the main process. That looks like
the app crashing on its own; it is the launch method.

Always redirect the streams, then confirm the window exists and is connected:

```powershell
Get-Process -Name OpenMausBot -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Process -FilePath "<...>\OpenMausBot.exe" -RedirectStandardOutput "$env:TEMP\omb.out.log" -RedirectStandardError "$env:TEMP\omb.err.log"
Get-Process -Name OpenMausBot | Where-Object {$_.MainWindowTitle -ne ''} | Select-Object MainWindowTitle
# MainWindowTitle should read: OpenMausBot - Hosted: <home-host> (127.0.0.1:<localPort>)
```

`updates-consent:state is only available in this app's window` and `cloud-send:notice is only available in this app's window` in the
fresh stderr are benign early-startup IPC warnings, not the crash — do not chase them.

### The updater can quit the app and never bring it back

`electron-updater` with auto-install-on-quit runs the staged installer during shutdown; if the install fails or
`isForceRunAfter` is not set, nothing relaunches and the app simply "closed". So do not read "the window vanished" as a
code defect — check whether the update APPLIED: the install tree's mtime
(`%LOCALAPPDATA%\Programs\<app>\resources\server\`) and the staged package under
`%LOCALAPPDATA%\<app>-updater\pending\`, whose `update-info.json` carries the sha512 to verify before running anything. A
version bump between two launches means it succeeded and only the relaunch is missing.

### Never force a cloud role with an environment variable

`OMB_CLOUD_ROLE=home` (and `OMB_BOT_BOX`) are refused by the desktop build — "Cloud home configuration is invalid: the
desktop app cannot run as a Cloud home machine" — and the process exits, which presents as a crash loop across the
app's ports. The cloud role is chosen by the signed-in account in the UI, not by env. Relaunch with a clean environment
and say plainly that the role cannot be set from the shell.

### "Can't reach <host>.ts.net" is usually the Funnel target, not the host

`tailscale funnel status` prints the target as `https://<host>.ts.net → 127.0.0.1:<port>`. If the app's home listens on a
different port, the phone gets a healthy TLS page answering from the WRONG service (a 401/404 instead of the app), which
reads exactly like an unreachable host. Repoint it with
`tailscale funnel --bg --https=443 http://127.0.0.1:<home-port>`, then verify from OUTSIDE the tailnet
(`curl https://<host>.ts.net/api/health` should return the app's own JSON, e.g. `{"app":"openmausbot"}`). Run
`tailscale set --operator=$USER` once so later funnel changes stop needing sudo.

### The app's `ssh.target` must resolve AND authenticate on its own

An `~/.ssh/config` alias can fail inside the app's own ssh path (`closed (resolve)`) even when the interactive shell
resolves it, and replacing the alias with a raw IP then fails `closed (auth)` unless a `Host <ip>` block carries the key.
Give it a resolvable host (IP or MagicDNS name) plus a matching `Host` block with `IdentityFile`, and retest from the app
rather than from the shell.

## Provider chain and failover (why a bot answers nothing)

Every bot carries `modelSelection` (primary) plus an ordered `fallback[]` — that list IS the provider
chain. It lives in the **home's** `~/.openmausbot-server/data/bots.json`, not on the client, so a bot
whose turn executes on the home host can only use engines installed **on that host**.

1. Read the chains and the live health before touching anything:
   `curl -s http://127.0.0.1:<port>/api/bots` (works with no auth — local requests are owner-trusted),
   `data/providers/engine-status.json` (per-engine state/version/auth), `data/limit-failovers.json`
   (which links have already switched, and to what). `GET /api/engines` and `GET /api/providers` do not exist.
2. Verify the engine exists **on the host that runs the turn** before trusting the chain:
   `ssh <home-host> "for c in claude codex copilot opencode kimi qwen hermes; do printf '%-10s ' $c; command -v $c || echo MISSING; done"`.
   `engine-status.json` can say available+authenticated while the binary is missing from your shell's
   PATH or is a stub, and free-model routes additionally need credentials (`opencode auth list` →
   `0 credentials` means every free id in `opencode models` is unroutable).
3. Change a chain with `PATCH /api/bots/<id> {"modelSelection":{…},"fallback":[…]}` — `PUT` returns
   404. Back up `bots.json` first. Two refusals are real design, not bugs: a busy bot answers
   "the bot is working — stop it before changing models", and a **chat-only relay cannot be a fallback
   for a bot that works in a folder** ("This backup can't continue work in the same project folder").
4. A new provider instance in `config.json` (`instances["openai-compat-…"] = {driver, displayName,
   access, config:{key,url}}`) is only recognised after `systemctl --user restart openmausbot-server`;
   until then PATCH rejects the link as "fallback engine … is not available".
5. `[omb-turn] … failed: quota` is a **classification**, not a provider message — the server maps
   `usage_limit_reached` / `rate_limit` to `kind:"limit"` then prints `quota`. Treat it as "an engine
   returned a limit-or-stub error", and find the engine by reading `limit-failovers.json` and the chain
   order, rather than believing a provider quota was hit.

### Automatic recovery (Settings → AI → Backup model)

The UI's "Backup model → Automatic recovery" is `config.automaticRecovery`, NOT a per-bot `fallback[]` entry:
`{"enabled":false}` or `{"enabled":true,"backup":{"instanceId":"<engine>","model":"<id>"}}`, written with
`PATCH`/`PUT /api/config`. Per-bot `fallback[]` is a different control ("reserve models for this bot", tried in
order on a limit); `automaticRecovery` fires only when a bot's engine fails BEFORE any work starts and retries
once on the backup — it does not cover a mid-turn failure and does not revive a chat already bound to a dead key,
so promise it for "provider died at startup", not for "this chat is stuck". Validate the target first from
`/api/instances`: `state:"available"`, `authenticated:true`, and the model id present in `models.options[].id`;
a missing/disabled engine is refused like any other fallback link.

To find the field behind any setting the UI names but the docs do not, grep the shipped server bundle —
`rg -o '.{200}<ui label>.{300}' resources/server/index.js` — the `CONFIG_PATCH_FIELDS` table carries the help
text, the `where:` anchor and the exact allowed payload, so the request body is derived rather than guessed.

Depth — endpoint shapes, capability refusals, and the engine-auth audit: `references/provider-chains.md`.

## A chat that fails every turn — the pinned key is dead, not the session wedged

Every turn in one chat returns the app's own message that the chat "can't use the API key it was
started with any more" and that `/retry` will fail the same way. That is a **provider-key refusal,
not a wedge and not a slow turn**: an open chat stays bound to the key and engine it started on and
never rebinds, so nothing can ever run in that thread again. Stop / retry / relaunching the app each
waste a turn; the only exit is a NEW chat on that bot. Meanwhile the bot record itself is healthy
(`busy:false, activity:"idle"` on `/api/bots`) and its other threads keep working — read that before
telling anyone the bot or the home is down.

Find the refusing engine in `data/providers/ai-checks.json`: `state:"failed"` plus the provider's own
words (out-of-credits 402, 401, expired OAuth). `data/limit-notices.json` carries a
`"<botId>\0<instanceId>" -> epoch ms` stamp for the same event. Treat a 402/401 there as a standing
condition, not a transient: every chat still bound to that engine stays dead until the account is
topped up or a new chat is started on another engine. Leave the dead thread alone — its history stays
readable, so nothing is lost by not reviving it.

## Reading live state when this box is only a client

A client box keeps a **stale copy** of the home's data: `%USERPROFILE%\.openmausbot\bots.json`,
`routines.json`, `limit-notices.json` still hold whatever the home had when it was last local —
typically the model selection from *before* the move — while the live bot runs something else.
Reporting from those files produces confidently wrong answers.

Read the home through its tunnel. `%APPDATA%\openmausbot\environments.json` holds the active home's
`origin` (`http://127.0.0.1:<localPort>`) and the ssh `remotePort`; loopback calls are owner-trusted
(`GET /api/auth/session` → `kind:"loopback"`, `scopes:["admin","client"]`), so no token is needed:

```bash
curl -s http://127.0.0.1:<localPort>/api/bots       # live bots: modelSelection, fallback, busy, activity
curl -s http://127.0.0.1:<localPort>/api/config     # keys by last4, automaticRecovery, decider, helpers
curl -s http://127.0.0.1:<localPort>/api/instances  # per engine: state, authenticated, models.options[].id
```

Two rules follow. When the local tree disagrees with `/api/bots`, the API wins — the local file is a
leftover, never "sync" it. And an empty `runs: []` or an absent ledger entry for a routine is the
honest evidence it has never fired; report that instead of restating its schedule as if it worked.

## Handing work to MausBot over the hosted MCP link

Homes, devices and pairing are this skill's job; **dispatching a task to MausBot over
`https://mcp.mausbot.com/mcp/move/<token>` is a separate skill — load
`mausbot-mcp-dispatch`** for the JSON-RPC flow, the Cloudflare 1010 User-Agent trap, the
`provider_error` reading and the task-text rules. The one thing to carry over from here:
the link is not a browser URL, so a 403 or a hanging `hermes mcp add` says nothing about
whether the home itself is healthy.

## Rules

- Confirm which bots already live on the target home and list them to the person
  before switching — the move is not a merge you can preview from the outside.
- Making a box the home is a UI action in the desktop app; there is no server-side
  switch to call. Drive the app or hand the person the exact clicks, and verify
  afterwards by listing bots on the new home.
- Do not burn a turn hunting for a scriptable home switch. Checked and absent: no
  `home` verb in `openmausbot --help`, no home endpoint in the server route table,
  and `/api/team-move-in` is a different feature (moving a bot into a My Cloud team,
  gated on a team session). The rail does it over the app's own IPC, so without
  control of the app window the last two clicks belong to the person — say so
  plainly and hand them over rather than claiming the move.
- The person's app settings are theirs. When asked to describe why something failed — or told to
  stop touching config — do not PATCH, do not restart the app, and do not edit files under
  `.openmausbot`; publish the findings plus the exact payload you would send, and let them apply it.
  Read-only means read-only even when the fix is one request away.
- Docs that stay authoritative: `docs/self-hosting.md`, `docs/multi-device.md`,
  `docs/desktop-companion.md`, `docs/team-cloud.md` in `milind-soni/OpenMausBot`.
