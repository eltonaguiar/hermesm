# Grok bot chat — posting via CDP (verified 2026-12-03)

How to drop a message into an authenticated Grok bot chat
(`https://grok.com/bot/<bot-id>`) from the agent Chrome (CDP 9240).
Used by the mail watch as a third notification channel after forwarding.

## Composer

- The message input is a ProseMirror `contenteditable` div: `div[contenteditable="true"].tiptap`.
- There is NO send button — sending is Enter on that composer. Do not hunt for a button.

## Steps

1. `find_page("grok.com/bot/")` — reuses the already-open authenticated tab; opens one if absent.
2. Attach websocket, navigate to the bot URL.
3. Focus the composer, insert the text via `document.execCommand("insertText", false, text)` (works with ProseMirror), then dispatch `keydown`/`keyup` with `key:"Enter", keyCode:13, which:13, bubbles:true`.
4. Best-effort: failure must not abort the run — return (ok, detail) and let the caller log it.

## Pitfalls

- `el.value = ...` does NOT work on contenteditable composers — use `execCommand("insertText", false, ...)` after focusing.
- Only the FIRST `div[contenteditable="true"].tiptap` is the active composer; pick it by class, not by index in the whole DOM.
- Do not send test messages during probing — Enter really sends. Verify selectors read-only first.
