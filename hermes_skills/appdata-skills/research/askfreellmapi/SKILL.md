---
name: askfreellmapi
description: "Use when asking the local FreeLLMAPI router a question."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [windows, linux]
metadata:
  hermes:
    tags: [ai, second-opinion, freellmapi, router]
    category: research
---

# /askfreellmapi — ask the local FreeLLMAPI router (:31415)

Quick, no-cost prompt to the FreeLLMAPI router. Use for second opinions, critiques, and
short Q&A without spending a frontier API.

## Run

```bash
askfreellmapi "your question"
# or directly:
python3 "C:/Users/zerou/AppData/Local/hermes/skills/autonomous-ai-agents/freellmapi/scripts/ask.py" --provider freellm "your question"
```

Options: `--model auto:fast` (default), `--model auto`, or a specific model id.

## Vision / image inputs (when the host vision tool 401s)

Send a local image as a data URL in a chat-completions content array:

```json
{"role": "user", "content": [
  {"type": "text", "text": "Describe this screenshot..."},
  {"type": "image_url", "image_url": {"url": "data:image/png;base64,<b64>"}}
]}
```

- Build the data URL in Python (`base64.b64encode(open(p,'rb').read())`) and POST to `http://127.0.0.1:31415/v1/chat/completions` with the router key.
- Pick vision-capable models explicitly; good observed order: `qwen3.8-27b` (best), `glm-5.3-flash`, `deepseek-v4.1-flash-1017`. Fall through the list; a 429 on one is not death.
- An HTTP 429 "All models exhausted ... rate-limited or on cooldown" means the whole vision pool is depleted (separate from the text pool). Wait for the reset (`retryAtMs` in the error body) and re-run; do not mark the model dead.

## Pitfall (already handled)

If `127.0.0.1:31415` returns `RemoteDisconnected`, something (usually VS Code / Remote-SSH)
is shadowing localhost on that port while FreeLLMAPI still listens on the LAN interface.
`ask.py` now tries `127.0.0.1` then the detected LAN IP automatically (e.g. `192.168.2.32:31415`).
Never prints or logs the key. The served model is printed as `served=` so you know what answered.

## NEW PITFAIL (session 2026-12-04)

Model token limit exhaustion: gpt-oss:20b and similar local models hit output-token budget on every continuation attempt. Reasoning consumes entire budget each time. **Fix**: `/reasoning low` or `/reasoning none` before deep multi-step prompts. Or raise max_tokens for the model.

If the router caps completion and truncates mid-sentence on a long ranked list:
- Ask for a bounded length ("under 900 words"), redirect output to a file and read it back
- Follow up with "continue from <last item>" in chunks — dedupe/merge in your own head before trusting the combined answer

## Output caps on long answers

The router caps completion length, so a request for a long ranked list comes back cut off
mid-sentence. For anything longer than a short paragraph:

- Ask for a bounded length ("under 900 words"), then redirect output to a file and read it
  back, rather than piping through `head` and losing the tail.
- If it still truncates, ask a follow-up to "continue from <last item>" in chunks of a few
  items at a time. Chunks commonly repeat earlier items and contradict themselves across
  calls, so dedupe/merge in your own head before trusting the combined answer.
- Treat the router as a fast first draft: cross-check load-bearing facts (versions, limits,
  "no API exists for X") against a real source before reporting them.
- A catalog `$0` row is not a second-opinion model. Probe the vendor `/v1/models` then one short
  completion: if the description is *base* / few-shot-only / "does not chat", or the reply ignores
  instruct and continues the prompt, keep it for completion experiments — do not add it as a
  double-checker. Gateway 401 with a dummy key is expected; a live key plus empty/rambling output
  is a *model* miss, not a routing miss.

For the underlying endpoint details and the g4f alternative, see the `freellmapi` skill.
