---
name: hermes-memory-providers
description: "Use when wiring an external memory provider into Hermes."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [windows, linux, darwin]
metadata:
  hermes:
    tags: [hermes, memory, plugins, agentmemory, mcp]
    category: autonomous-ai-agents
    related_skills: [hermes-agent, cli-menu-app]
---

# External memory providers for Hermes

## When to Use

Use when the user asks to connect a memory bank to Hermes (agentmemory, retaindb, byterover,
honcho, mem0, an MCP memory server), reports that an installed memory provider "isn't working",
or asks whether a memory service needs to keep running. Also use before hand-rolling MCP wiring
for a memory product that ships a native Hermes plugin.

Hermes ships a built-in store (MEMORY.md / USER.md). An external provider is a plugin that
implements `agent.memory_provider.MemoryProvider`; exactly one is active at a time via
`memory.provider`, and the built-in store keeps working alongside it.

## Procedure

1. **Decide the integration shape.** Native provider plugin (turn capture, recall injection,
   memory tools) beats an MCP shim. MCP only exposes tools; it does not capture turns.
   Check the upstream repo for an `integrations/<agent>/` directory before settling for MCP.
2. **Install the plugin where Hermes discovers it.** A user provider lives at
   `$HERMES_HOME/plugins/<name>/` with `__init__.py` (calling `register(ctx)` →
   `ctx.register_memory_provider(...)`) and `plugin.yaml` (name, version, `requires_hermes`,
   optional_env). Bundled providers live under `<app>/plugins/memory/`; a project-local
   `.hermes/plugins/` only loads with `HERMES_ENABLE_PROJECT_PLUGINS`. Copy the provider's
   bundled skills into `$HERMES_HOME/skills/<name>/` if it ships them.
3. **Activate and point it at the server.**
   ```bash
   hermes config set memory.provider <name>
   # endpoint + bearer go in $HERMES_HOME/.env, because get_secret() falls back to os.environ
   ```
   Do not put credentials in the provider's own `.env`/`secret` files and assume Hermes reads
   them — it reads through `agent.secret_scope.get_secret`, which consults the profile scope
   and then the process environment.
4. **Verify in three layers, not one.**
   - `hermes memory status` → provider active, plugin installed, status available.
   - Instantiate the provider in a probe (`spec_from_file_location` on its `__init__.py` with the
     app's `hermes-agent` dir on `PYTHONPATH`) and call `is_available()`, `initialize(session_id)`,
     then `handle_tool_call('memory_save', ...)` and a recall. A real save → recall round-trip is
     the only proof the wiring works end to end.
   - Hit the server's own REST health/memory endpoints with the bearer.
5. **Expect a new session to pick it up.** Providers initialize at session start; a chat that was
   already open when you installed it never gains the tools. Say so instead of debugging it.

## Pitfalls

- **Version parity between provider and server is a hard requirement.** A provider newer than the
  running server can write memories the server stores unscoped, then filter recalls by a scope the
  server never recorded — recall returns zero results while the memories plainly exist. Upgrade the
  server to the provider's version before touching any config.
- **A version bump can add auth.** A server that answered anonymously may start returning 401 and
  generate a bearer secret on disk; wire that secret into `$HERMES_HOME/.env` or every recall fails.
- **On Windows the npm shims resolve bare `node` through the WindowsApps alias and fail with
  `Access is denied` in a non-interactive shell.** Call the interpreter and entry point directly:
  `"C:\Program Files\nodejs\node.exe" "%APPDATA%\npm\node_modules\<pkg>\dist\cli.mjs"`, and
  `node "C:\Program Files\nodejs\node_modules\npm\bin\npm-cli.js"` for npm. Upstream CLIs that
  refuse automated install on Windows (`connect hermes` → "manual install required") mean: copy the
  plugin files yourself, then run the verification in step 4.
- **A logon task is not verified by existing.** Stop the service, run the actual task
  (`schtasks /Run /TN <name>`), and confirm health returns and data survived. Rewrite the launcher
  to an absolute interpreter path when its bare-command form fails.
- **Clean up smoke-test rows** after verification (the provider's delete/forget route, one id per
  call in most APIs) — a fresh store polluted with probes makes later "is anything stored?"
  questions unanswerable.

Canonical worked example — agentmemory paths, ports, endpoints, boot launcher and the
version-parity/auth failure modes — lives in the Hermes umbrella skill `hermes-agent`, in its
memory-providers reference. Read that before hand-rolling any provider wiring; this skill is the
decision-and-verification checklist.
