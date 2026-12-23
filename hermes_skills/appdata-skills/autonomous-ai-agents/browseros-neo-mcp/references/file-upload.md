# File upload via BrowserOS neo (:9010)

## Pattern (verified 2026-12-19, Gmail attach)

1. Click the page's attach control in-page first — this makes a file chooser *pending*:
   `evaluate_in_page` → `document.querySelector('[aria-label="Attach files"]').click()`
   (Gmail's control is a `DIV[role=button][aria-label="Attach files"]`, not a `<button>`.)
2. Immediately call the top-level `upload` tool: `{page: <id>, files: ["<abs path>"]}`
   → `"Selected 1 file(s) on page <id>"`.
   Equivalent inside `run`: `__browserosBrowser.upload(pageId, {files:[...]})`.
3. Verify before sending: attachment chip `[aria-label*="<filename>"]` present in composer
   (Gmail clears the `<input type=file>` after selection, so chip presence is the proof).
4. Send: Gmail's Send is `DIV[role=button][aria-label="Send (Ctrl+Enter)"]` — click via evaluate_in_page.

## Gotchas

- `act` has NO file/setFiles kind — don't try `act kind=upload`.
- `run` code has no `document` — DOM work goes through `evaluate_in_page`.
- `upload` with no pending chooser and no `ref` → "No file chooser is pending; provide a file input or upload-button ref".
- Attachments >25MB in Gmail need Drive-link mode instead.
