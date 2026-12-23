---
name: session-history
description: Show what happened in recent past sessions on this project. Use when user asks "what did we do last time", "session history", "past sessions", or wants an overview of previous work.
user-invocable: true
---

Fetch recent session history using the `memory_sessions` MCP tool (provided by the agentmemory server that this plugin wires up automatically via `.mcp.json`). Pass `limit: 20` to get a meaningful window.

Present the returned sessions in reverse chronological order:
- Show the session ID (first 8 chars), project, start time, and status
- For each session with observations, show the key highlights (type + title)
- Note the total observation count per session
- If a session summary exists, surface the title and the key decisions

Format as a clean timeline. **Do NOT make up sessions** — only show what the MCP tool actually returned. If `memory_sessions` isn't available, the stdio MCP shim didn't start — tell the user to:
1. Run `/plugin list` in Claude Code and confirm `agentmemory` shows as enabled.
2. Restart Claude Code (the plugin's `.mcp.json` is only read on startup).
3. Check `/mcp` to see whether the `agentmemory` MCP server is connected.

## Recovering something the user pasted earlier

When the user asks "what was that thing I pasted / sent you" and no session tool has the text, the
pastes themselves are on disk: `%LOCALAPPDATA%\hermes\composer-pastes\` (files named
`pasted_content_<date>_<time>_<id>.txt`). Search that directory by keyword before web-searching -
the decisive evidence is usually in the paste, not on the web. Cross-check with `session_search`
over the same keywords when the paste alone does not name the source.

Large tool outputs (whole-file reads, broad content searches) come back pruned to a pointer file
under `hermes\cache\pruned\` instead of inline text. Narrow the search (a file glob, a `limit`, a
few lines of `context`) or read the file in slices with offset/limit; do not assume the tool is
broken because the body was summarized away.
