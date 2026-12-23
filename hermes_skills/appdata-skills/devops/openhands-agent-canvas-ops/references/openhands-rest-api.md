# OpenHands Agent Server REST API - notes that matter for driving a conversation

Base: `http://localhost:8000`. Spec: `/openapi.json` (OpenAPI 3.1), docs `/docs`.
Auth: `X-Session-API-Key: <key>` header (or workspace cookie `oh_workspace_session_key`).
The key is in the web UI's localStorage `openhands-agent-server-config` -> `sessionApiKey`.

## Conversation lifecycle
- `GET /api/conversations` / `GET /api/conversations/{id}` - list / one. `{id}` returns `execution_status` (`running`, `finished`, `paused`, ...), `workspace`, `stats`, `model`, `updated_at`.
- `GET /api/conversations/{id}/events/count` - integer count (cheap progress probe).
- `GET /api/conversations/{id}/events` - full event list. No query params are declared: `?limit=` -> 422.
- `GET /api/conversations/{id}/agent_final_response` - the agent's last answer as `{"response": "..."}`.

## Sending a message
`POST /api/conversations/{id}/events` with `SendMessageRequest`:
```json
{"role": "user", "content": [{"type": "text", "text": "..."}], "run": true}
```
- `run: true` = start the agent loop if it is not running (needed for a reply to actually be processed).
- `sender_conversation_id` exists for agent-to-agent messages; leave it out when acting as the user.
- Verify delivery by re-reading `events/count` and `execution_status`, not the POST status code.

## Related levers (same API)
- `POST .../interrupt`, `.../pause`, `.../run`, `.../goal`, `.../ask_agent`, `.../ask_user/answer`, `.../events/respond_to_confirmation`.
- `POST .../switch_llm`, `.../switch_acp_model`, `.../switch_reasoning_effort`, `GET|PATCH .../model_router`.
- `POST .../mcp` and `GET|PATCH /api/settings/mcp/{settings_key}` - MCP server config for the agent (OpenHands is the MCP host).
- `POST /v1/chat/completions`, `POST /v1/responses`, `GET /v1/models` - OpenAI-compatible endpoints on the same server.
- `GET /server_info` (version, uptime, usable_tools) works without auth; `/health`, `/alive`, `/ready` too.

## Keep-alive cron pattern
1. Persist the session key to `C:\Users\zerou\diag\keys\openhands_session_key.txt`.
2. `scripts/openhands_watch.py` prints one deterministic state line (ACTIVE / IDLE n=N last=agent|user / STALLED / UNREACHABLE).
3. Hermes cron (`cronjob_manage`) every ~20m with `monitor` = that script and `continuity: true`: the LLM wakes only when the line changes, sees the diff, and posts one reply when the thread is `IDLE ... last=agent`.
4. Rules in the cron prompt: one nudge per change, surface user-only decisions instead of answering, no fabricated tool results, never print the key.
