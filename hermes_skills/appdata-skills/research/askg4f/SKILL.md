---
name: askg4f
description: "Use when asking g4f.dev (free, model auto) a question."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [windows, linux]
metadata:
  hermes:
    tags: [ai, second-opinion, g4f]
    category: research
---

# /askg4f — ask g4f.dev (model "auto")

Cloud second opinion via the g4f.dev OpenAI-compatible endpoint. On the free tier only
`model: "auto"` works (serves e.g. `particle-ai/particle-1:free`); `gpt-4o-mini`/`gpt-4` return
HTTP 402 Paid.

## When to Use

- Use when the local FreeLLMAPI router is down/unavailable, or you want a different second-opinion backend, and
the ask is **short** (a single question).

## Run

```bash
askg4f "your question"
# or directly:
python3 "C:/Users/zerou/AppData/Local/hermes/skills/autonomous-ai-agents/freellmapi/scripts/ask.py" --provider g4f "your question"
```

Use this when the local FreeLLMAPI router is down. Key is resolved by label from `dbpasses.txt`
(`G4F.DEV_API_KEY`), cached under `C:/Users/zerou/diag/keys/g4f.key`, never printed. The served
model is printed as `served=`. See the `freellmapi` skill for endpoint details.

## Pitfall

- **Long / multi-part prompts return HTTP 400 Bad Request** on the free `auto` tier. Ask one short question, or
  route long asks to the local `freellmapi` (:31415). A 400 here is prompt-size, not a dead service — a one-line
  `Reply with exactly: OK` proves the endpoint is up (served `particle-ai/particle-1:free`).

## CPU use: CLI is remote, the g4f.dev browser page is not

`/askg4f` is a plain HTTPS POST from `ask.py` to `https://g4f.space/v1/chat/completions` (see `urls_for()` and `post()`). It runs no model locally: only TLS, JSON, and the remote provider's compute.

The g4f.dev **browser** page is different. `/chat/` and `/members.html` auto-load `dist/js/cake-baker.js` (84,674 B) and `challenge-client.js` (26,917 B) once the page is idle. `cake-baker.js` explicitly runs client-side proof-of-work: it spawns Web Workers that compute salted SHA-256 hashes until a difficulty target is met, earning cake credits. `challenge-client.js` solves small tasks with ChromeAI/Gemini Nano or the Bonsai WebGPU model. This happens because the page is open, not because you called the API. Close the tab, or call `window.G4FCakeBaker.stop()` before leaving it open.
