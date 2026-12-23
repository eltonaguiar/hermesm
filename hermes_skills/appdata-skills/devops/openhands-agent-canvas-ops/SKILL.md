---
name: openhands-agent-canvas-ops
description: Use when the OpenHands stack on :8000 is dead or degraded.
---

# OpenHands / Agent Canvas stack ops (Windows host)

Topology: ingress :8000 (node) -> static UI :3001, agent-server :18000 (uvx python), automation :18001.
Manager tool: `C:\Users\zerou\hermesm\tools\openhands_server_manager.py` (hermesm menu option 17).
`--start`, `--stop`, `--restart`, `--status --debug` (exit 0 = ingress AND backend healthy).

## Failure modes seen, and fixes

1. **Stack dies minutes after I report it running.** Cause: I launched it as a Popen child of a code-runner kernel; Windows kills the whole job tree when the kernel is recycled between turns. Fix: launch via WMI so it is owned by the WMI provider, not my process tree:
   `Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{CommandLine='cmd /c "...\agent-canvas.cmd"'}`
   The manager's `_launch_survivable()` does this. Never launch it with plain Popen.
2. **agent-server exits: `ImportError: cannot import name 'AcpMcpServer' from 'acp.schema'`.** Cause: `PYTHONPATH`/`VIRTUAL_ENV` from the caller shadows the uvx env's own `acp` with an older copy. Fix: strip `PYTHONPATH`, `VIRTUAL_ENV`, `PYTHONHOME` from the child env. (These are session-only here, not set in the registry.)
3. **`npm install -g` fails EBUSY.** The running stack locks its install dir: stop the stack first.
4. **Page loads but every action 502s (ECONNREFUSED 18000).** Ingress up, backend down - DEGRADED, not running. Restart the whole stack.

## Driving a conversation over the REST API (prefer over browser automation)
- The Agent Server on :8000 is a full REST API (168+ endpoints). Read `http://localhost:8000/openapi.json` for the live surface instead of guessing endpoint names; interactive docs at `/docs`.
- Auth is the header `X-Session-API-Key` (schemas: APIKeyHeader, HTTPBearer, or the `oh_workspace_session_key` cookie). The web UI's key sits in the page's localStorage under `openhands-agent-server-config` as JSON `{"sessionApiKey": ...}` - read it once via a browser evaluate, keep it out of chat/logs, and store it at `C:\Users\zerou\diag\keys\openhands_session_key.txt` immediately - execute-code kernels are evicted between calls, so an in-memory copy silently disappears and the next call must re-read the file (or the browser). Never print it.
- Reply into a conversation: `POST /api/conversations/{id}/events` with `{"role":"user","content":[{"type":"text","text":"..."}],"run":true}`. `run:true` makes the agent loop pick it up; verify by re-GETting the conversation (event count grows, `execution_status` flips to `running`), never by the POST status alone.
- Read state cheaply: `GET /api/conversations/{id}` (`execution_status`), `.../events/count`, `.../agent_final_response`. Do NOT pass query params to `GET .../events` - only the path parameter is declared and `?limit=` returns 422; the plain GET returns the whole list.
- OpenHands is an MCP HOST, not an MCP server: `/mcp` in the UI (and `/api/settings/mcp/...`, `/api/conversations/{id}/mcp`) manages the MCP servers the agent can call; `mcp_config` lives in `~/.openhands/settings.json`. You do not prompt OpenHands over MCP - you prompt it over this REST API.
- Keeping a thread moving unattended: a Hermes cron with `monitor` set to a deterministic state script (one line: `ACTIVE` / `IDLE n=<count> last=agent` / `STALLED`) so the LLM only wakes when that line changes. `scripts/openhands_watch.py` here is the reusable probe; see `references/openhands-rest-api.md` for the endpoint notes. Rate-limit nudges, and surface questions that belong to the user instead of answering them.

## Gotchas
- TWO installs exist: `%APPDATA%\npm\node_modules\@openhands\agent-canvas` and `...\hermes\tools\node-26.15.1-win32-x64\node_modules\@openhands\agent-canvas`. PATH launches the hermes-tools one - upgrade THAT, or you upgrade a copy that never runs.
- Slow first start (~1-2 min) is uvx installing ~200 packages; warm starts take seconds.
- Transient `ECONNREFUSED 18001` proxy lines and `MaxListenersExceededWarning` in the ingress log are harmless.
- The user wants the stack LEFT RUNNING when work is done.
