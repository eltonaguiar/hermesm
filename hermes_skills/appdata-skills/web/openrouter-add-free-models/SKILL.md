---
name: openrouter-add-free-models
description: Use when adding free models to an OpenRouter chat tab.
version: 1.0.0
metadata:
  hermes:
    tags: [openrouter, chat, models, free, research]
    category: web
---

# OpenRouter — add free models to a chat

When a user points you at an OpenRouter chat room URL (e.g. `https://openrouter.ai/chat?room=orc-<id>`), that tab is a multi-model chat. To add free models for future research:

1. Open the model selector in that tab (button/top bar that lists current models).
2. Filter the list to **free** models (filter control inside the selector).
3. Add the wanted models **one by one** (click each entry to append it to the chat's model set).
4. Then prompt the chat; responses come back per model, which you can harvest per tab.

Pitfalls:
- Chat UIs re-render; after adding models, wait for the model chips to appear before sending.
- Do not assume a model is added if it is not shown as a chip/active in the compose bar — verify visually (DOM) before relying on it.
- Free-tier providers are subject to rate limits; keep prompts compact and batch harvesting.
