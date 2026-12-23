# Provider chain repair and tunnel recovery

Depth behind "the bots are not answering". Two independent failures look identical
from the UI, so separate them first:

1. **Transport** — the app's ssh tunnel to the home host is gone (port answers
   nothing). Nothing about the bots is wrong.
2. **Chain** — the tunnel is fine but every link in the bot's chain is dead on
   the host that executes the turn.

## Step 1 — prove transport

```bash
curl -s -m 5 -w '%{http_code}' http://127.0.0.1:<origin-port>/api/health
ssh <host> 'systemctl --user is-active openmausbot-server; curl -s -m 6 http://127.0.0.1:8801/api/health'
```

Server healthy + local port dead = tunnel. Read the reason in
`%APPDATA%\openmausbot\logs\server.log` (`ssh tunnel <uuid>: closed (auth)` etc.).

## Step 2 — self-healing tunnel (the durable fix)

A loop that reconnects forever, registered at logon so it survives reboots:

```bat
@echo off
set SSH="C:\Windows\System32\OpenSSH\ssh.exe"
:loop
%SSH% -N -o BatchMode=yes -o ExitOnForwardFailure=yes -o ConnectTimeout=10 ^
  -o ServerAliveInterval=15 -o ServerAliveCountMax=3 -L 64072:127.0.0.1:8801 <host>
echo %DATE% %TIME% tunnel exited rc=%ERRORLEVEL% >> "%LOCALAPPDATA%\openmausbot\tunnel.log"
timeout /t 5 /nobreak >nul
goto loop
```

```bat
schtasks /create /tn "openmausbot-home-tunnel" /tr "<path>\omb_tunnel.cmd" /sc onlogon /rl highest /f
```

Start it detached (a session-bound background process dies with the session; a
process started with DETACHED|NEW_GROUP survives). `schtasks /run` can silently
do nothing when the task is registered Interactive-only — check for a listener on
the local port instead of trusting the return code.

## Step 3 — validate a provider before pointing a bot at it

A 200 on a health endpoint proves nothing. Send a real completion and print only
status, latency, served model and a fragment of the text — never the key:

```python
body={"model":m,"messages":[{"role":"user","content":"Reply with OK"}],"max_tokens":8,"temperature":0}
# Authorization: Bearer <key from the host's own config, read in-process>
```

Classification that holds up:

| Result | Meaning |
|---|---|
| 200 + served model | usable |
| 401/400 "incorrect API key" | dead key — rotate, do not retry |
| 429 | key authenticates; rate window only — do not call it dead |
| 400 "temperature must be 1" | endpoint constraint, not a failure |
| 404 model_not_found | wrong model id, re-list the catalogue |

Benchmark the candidates with a ~120-token completion (latency of an 8-token
reply tells you nothing about a real turn) and keep the fastest one that obeyed
the instruction.

## Step 4 — add a relay as an instance

`data/config.json` → `instances["<id>"] = {driver: "openai-compat", displayName,
access: "api", config: {url, key}}`, then restart the server so the instance is
loaded (a `PATCH` naming an unloaded instance answers "… is not available").

Relays are primary-only (see the chat-only rule in SKILL.md). Set them with
`PATCH /api/bots/<id>` `{"modelSelection":{...}}` and read `GET /api/bots` back to
confirm.

## Step 5 — confirm a turn actually completes

```bash
journalctl --user -u openmausbot-server -n 200 --no-pager | grep -E 'omb-turn|perf.*engine turn'
```

Success looks like `[perf] … turn <engineId> ok <duration>`; a chain that only
fails shows `[omb-turn] … failed: quota|unknown|auth`. A relay turn that takes
minutes is normal (large context) — judge by `ok`, not by wall clock.
