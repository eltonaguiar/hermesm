# External memory providers (agentmemory, retaindb, byterover, …)

Built-in memory (MEMORY.md / USER.md) is always on. `memory.provider` activates
**one** external provider plugin on top of it; the built-in store is not replaced.

## Where the plugin lives

- User install: `$HERMES_HOME/plugins/<name>/` containing `__init__.py` +
  `plugin.yaml`. That is the user plugin root — not `skills/`, and not the
  bundled `plugins/memory/` tree.
- Discovery order: bundled `plugins/memory/<name>/` wins, then user
  `$HERMES_HOME/plugins/<name>/`, then `./.hermes/plugins/<name>/` (gated by
  `HERMES_ENABLE_PROJECT_PLUGINS`), then `hermes_agent.memory_providers` entry
  points. A directory in the repo you happen to be standing in cannot shadow a
  shipped provider.
- Minimal contract: a `MemoryProvider` subclass plus a module-level
  `def register(ctx): ctx.register_memory_provider(<instance>)`. `plugin.yaml`
  carries `name`, `version`, `optional_env`, `requires_hermes`.

## Procedure (any provider)

1. Install the plugin directory (catalog: `hermes plugins install <name>`; else
   copy the provider directory into `$HERMES_HOME/plugins/<name>/`).
2. `hermes config set memory.provider <name>`.
3. `hermes memory status` — expect `Plugin: installed`, `Status: available`,
   and the entry marked `← active`. This proves config + import, not
   connectivity.
4. Prove connectivity end to end by loading the provider in the bundled
   interpreter and calling its own tools (see probe below) — a real save then a
   recall that returns that fact.
5. The `memory_save` / `memory_recall` / `memory_search` tools appear only in a
   **new** session; a chat that was already running when the provider was enabled
   never gets them and is not retroactively captured. Say so instead of debugging.

Probe that exercises the provider itself (not just REST):

```python
import importlib.util
spec = importlib.util.spec_from_file_location("amp", r"<HERMES_HOME>\plugins\agentmemory\__init__.py")
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
P = mod.AgentMemoryProvider(); P.initialize("smoke")
print(P.is_available())
print(P.handle_tool_call("memory_save", {"content": "…"}))
print(P.handle_tool_call("memory_recall", {"query": "…"}))
```

Run it with the bundled interpreter (`<app-payload>/tools/python-*/python.exe`,
`PYTHONPATH=<app-payload>/hermes-agent;<app-payload>/venv/Lib/site-packages`),
with `HERMES_HOME` (and the provider's URL/secret env) set.

## agentmemory specifics

Shape: npm global CLI (`@agentmemory/agentmemory`) + a local background engine.
REST `:3111`, viewer (web UI, not a desktop app) `:3113`, streams `:3112`,
engine `ws://localhost:49134`. Data in `~/.agentmemory`; 0.9.34+ runs a compose
layout under `%APPDATA%\agentmemory\compose-state`.

- **Windows has no automatic connect.** `agentmemory connect hermes` exits with
  "Windows: automated `connect` is not supported yet". Do it by hand: copy
  `integrations/hermes/__init__.py` + `plugin.yaml` from the repo into
  `$HERMES_HOME/plugins/agentmemory/`, copy the package's `plugin/skills/*` into
  `$HERMES_HOME/skills/agentmemory/`, then set `memory.provider`.
- **Keep the server at least as new as the provider.** A 0.9.34 provider against
  a 0.9.17 server produced `memory_recall` → 0 results while `smart-search`
  worked: the old server ignored `project` on save yet filtered on it in
  `/agentmemory/search`. Upgrade with the npm CLI, not the shim:
  `node "C:\Program Files\nodejs\node_modules\npm\bin\npm-cli.js" install -g @agentmemory/agentmemory@latest`.
  Then restart the engine; memories survive the restart.
- **0.9.34+ enforces bearer auth.** The token is generated into
  `~/.agentmemory/secret`. Hermes reads it as `AGENTMEMORY_SECRET` through
  `agent.secret_scope.get_secret`, which falls back to `os.environ` — so putting
  `AGENTMEMORY_SECRET` (and `AGENTMEMORY_URL`) in `$HERMES_HOME/.env` is enough.
  Without it `/agentmemory/health` answers 401 and recall fails.
- **Useful endpoints:** `GET /agentmemory/health`, `GET /agentmemory/memories`,
  `POST /agentmemory/remember`, `POST /agentmemory/search`,
  `POST /agentmemory/smart-search`, `POST /agentmemory/forget {"memoryId": "…"}`.
  `forget` takes a *singular* `memoryId`; an array under `memoryIds` is rejected
  with "sessionId or memoryId is required", and `DELETE /agentmemory/memories`
  is a 405.
- **`agentmemory status` is the health summary** — version, sessions, memory
  count, viewer URL, and `Provider: <x>` / `Embeddings: <x>`. `Provider: noop`
  means LLM extraction is off (rule-based capture only); that is a quality knob,
  not a failure.

### Boot start on Windows

Task Scheduler task `\AgentMemoryServer` runs
`~/.agentmemory/start-agentmemory.cmd` at logon (InteractiveToken,
single-instance). The shipped launcher calls bare `agentmemory`, whose npm
`.cmd` shim resolves bare `node` to the WindowsApps execution alias and dies
with `Access is denied.` — a silently dead memory server. Point the launcher at
the interpreter and the CLI file instead:

```bat
set "NODE_EXE=C:\Program Files\nodejs\node.exe"
if not exist "%NODE_EXE%" set "NODE_EXE=node"
set "AM_CLI=%APPDATA%\npm\node_modules\@agentmemory\agentmemory\dist\cli.mjs"
"%NODE_EXE%" "%AM_CLI%" < nul
```

Verify the boot path for real: stop the service (`agentmemory stop` / the CLI's
`stop`), then `schtasks /Run /TN \AgentMemoryServer`, then poll
`/agentmemory/health` with the bearer token and confirm the memory count is
unchanged. A launcher that only *looks* right is the exact failure mode here.
Do not start a second engine while one runs — the CLI refuses by design
("already running on port 3111 … would corrupt the running daemon"), which is
what makes a re-run of the logon task safe.
