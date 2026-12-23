# FreeLLMAPI in LiteLLM and OpenHands

Vendor note saved 2026-12-16 (from the FreeLLMAPI maintainers, via Elton).

Use this format:

- **Model:** `openai/<FreeLLMAPI model name>`
- **Base URL:** `http://localhost:3001/v1` (or your server address)
- **API key:** your FreeLLMAPI key

The `openai/` part only tells LiteLLM that FreeLLMAPI is an OpenAI-compatible
server. LiteLLM removes it before it sends the request. Everything after it goes
to FreeLLMAPI unchanged.

## Examples

- Fallback chain: `openai/auto:giant-context`. Use the exact profile name from
the Profiles page with `auto:` in front. Profile names cannot contain spaces, so
check how yours is saved.
- One model directly: `openai/qwen3.8-27b`. This is the unified ID from the model
page. FreeLLMAPI tries all 11 providers for that model; if one provider fails it
moves to the next.

You can ignore the "Provider model ids" list. Use those IDs only to lock a
request to one provider, with no failover.

To see every model name you can call right now, open (with your key):
`http://localhost:3001/v1/models?execution_status=ready`

## Local observation

The note says `localhost:3001`; on this Windows install the desktop router
listens on `127.0.0.1:31415`. `3001` is likely a different deployment (e.g. a
docker-compose or server install). Keep the port matching whichever instance you
are actually pointing LiteLLM/OpenHands at.
