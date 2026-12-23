# Parsing a chat-export JSON (OpenRouter / Claude-style .json dump)

The user frequently hands over a chat export as a .json file (e.g. an
OpenRouter chat dump, AskAnyModel/library export) expecting a review of the
conversation it contains. These files are NOT the raw transcript: the actual
text lives in a nested item store, and naïve reads return empty strings.

## Structure (verified on an OpenRouter export)

Top-level keys: `version`, `title`, `characters`, `messages`, `items`,
`artifacts`, ...

- `characters[<id>]` — model metadata (name, slug). The message's
  `characterId` references these.
- `messages[<id>]` — conversation turns. Each message has `type`
  (`user`/`assistant`), `characterId`, `createdAt`, and `items` — a list of
  references (either item ids or inline dicts `{id, outputIndex, type}`).
- `items[<id>]` — the actual payload store. Each item has `data.role` and
  `data.content` — a LIST of typed blocks. **This is where the text is.**

## Extracting the text

Content block types seen:
- `"type": "text"` / `"input_text"` (user turns)
- `"type": "output_text"` (assistant final answer — the main deliverable)
- `"type": "reasoning_text"` (thinking trace; usually noise for review)
- `"type": "refusal"` (message `.refusal` holds the refusal; no text)

Do NOT trust the message's `items` inline dicts for content — they are just
references. Resolve `message.items[].id` into `items[id]` and read
`items[id].data.content[]`. Render every block by its type: text blocks join;
refusals should be surfaced as such rather than silently dropped (a 400
invalid-model or rate-limit refusal is itself a finding — it tells you which
panel members actually answered).

A message with `type: user` whose content is empty may be a re-paste of an
earlier prompt (duplicate) — dedupe by text before analyzing.

## Pitfalls

- A dict key can be unhashable in `items.get()` if you pass the inline dict
  object instead of its string id — always extract `.get("id")` first.
- The message dict's `items` list may contain inline dicts AND ids; handle
  both, or you will silently skip panes.
- Model labels: an assistant message's `metadata.requestedModel` (or
  `variantSlug`) is what was REQUESTED; the actual model that answered may
  differ (router re-route). Record both if you need provenance.
- Write the extraction as a script (loop messages → resolve items → render
  blocks), save the prose conversation to a file, then review THAT — never
  review the raw JSON dump.
