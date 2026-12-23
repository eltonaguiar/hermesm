# Extension popups (password manager / WebAuthn) — click by element index

Browser-level extension surfaces (LastPass passkey dialogs, WebAuthn prompts) are
NOT part of the page DOM and never appear in `browse snapshot` or page `eval`.
Validate a login flow by driving the desktop with `computer_use`, not the page.

## Why the page view shows nothing

- The popup is a `chrome-extension://…` frame; `document.body.innerText` on the
  page contains only the site's own challenge page (e.g. Yahoo "Sign in using
  passkey" + ad iframes). Snapshot scoping to `<main>` hides it too.
- So: keep the page at the challenge URL, then switch to desktop control.

## Steps (verified on Yahoo passkey + LastPass)

1. `computer_use(action='list_windows')` — find the chrome.exe window whose title
   contains the challenge (e.g. "Use passkey | Sign in | Yahoo"). Record pid +
   window_id.
2. `computer_use(action='capture', mode='som', pid=…, window_id=…)` — the popup
   appears as a `chrome-extension://…` Document/Group containing Buttons: the
   account row (label e.g. "login.yahoo.com Log in eaguiar2015@yahoo.ca"),
   "Use a different passkey", "More options…".
3. Click the account-row button by its ELEMENT INDEX from that capture (do not
   hardcode the index — a re-capture can renumber). Always pass `pid` and
   `window_id` with the click.
4. Use `delivery_mode='foreground'` for the click. Background/synthetic events
   are ignored by extension UIs: a background click returns ok=true with zero
   visible effect (popup still open, no prompt, no navigation).
5. Verify by re-capture or `list_wwindows`: a successful passkey login changes the
   window title/page to the signed-in destination (e.g. Yahoo home with the
   account avatar). Do not click "different passkey" or "More options…" — they
   open chooser/alternative paths, not the passkey auth.

## Coordinate mapping — prefer element indices over pixels

- SOM element `bounds` are NATIVE desktop coordinates (they can extend across
  monitors, e.g. x≈1920–3280); the saved screenshot is smaller and the scale
  varies per capture (≈2.42x, ≈8x…). Converting screenshot px → native via a raw
  scale is unreliable across windows/monitors.
- OCR (Windows OCR) is good for READING popup text (to know what to click) but
  do not translate its pixel boxes into click coordinates. If you must click by
  coordinate, anchor it to known element bounds from the SOM capture instead of
  the screenshot scale.
- A window capture that returns only toolbar/tab chrome (no page or popup
  elements) is a retry signal: capture again — the second capture exposes the
  full tree.

## Rule

Never complete a passkey/security step for the user without the popup being
visible to a desktop-level capture; if the extension surface cannot be reached,
hand that one click to the user rather than faking success.
