---
name: worthlesspieceofshitbrowser_opencode
description: opencode browse to drive agent browser; never the user's.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [opencode, browse, mcp, browser, agent-profile, pairing, cdp-9240]
    category: autonomous-ai-agents
---

# worthlesspieceofshitbrowser_opencode — drive the AGENT browser with opencode browse

Use when the task needs the agent browser (`C:/Users/zerou/chrome-agent-profile`,
CDP 9240) — never the user's everyday Chrome — and the user wants opencode browse
as the driver. The CLI is `browse` (npm `@opencode/browse`, v0.3+).

## When to Use

- User asks to drive the agent browser (or `/worthlesspieceofshitbrowser`) with
  opencode browse / MCP instead of raw CDP.
- A task needs browser automation on the agent profile but should not touch or
  open tabs in the user's everyday Chrome.
- Re-pairing after `browse pair --list` shows only `chrome-this-computer`.

## Pair the agent browser (one-time)

1. Run `browse pair --wait-seconds 300` (background). It prints a one-time code.
2. Give the code to the user to paste into the browse extension on the agent
   browser: Extensions → browse → Options → advanced → "Pair with a code".
3. Confirm with `browse pair --list` — the agent browser appears as
   `chrome-this-computer-2` (profile ebb5e2f2-…). `chrome-this-computer` is the
   USER's Chrome: do NOT send agent work there unless explicitly asked.

## Core commands (always target the agent browser)

- `browse navigate --browser chrome-this-computer-2 <url>` → returns `tab` id.
- `browse snapshot --tab <id>` → accessibility outline with element refs (eZ).
- `browse tabs`, `browse tabs close --tab <id>`.
- `browse eval --tab <id> --expression 'JSON.stringify(...)'` → JS read; the
  expression must return JSON. `--code` is NOT an eval option (it belongs to
  `execute`). Refs from `snapshot` drive the interaction tools.
- `browse fill <ref> 'text' --tab <id>`, `browse type <ref> 'text' --tab <id>`,
  `browse press Enter --tab <id>`, `browse click <ref> --tab <id>`.
- `browse execute --tab <id> --code '...'` is an ISOLATED sandbox: no Node
  modules (require/fs/Buffer undefined), no `document`, and NO `page.evaluate`
  either — do not build DOM work on it. Reads via `eval`, interactions via refs.

## Extension popups (LastPass-style) are invisible to CDP/DOM

WebAuthn/passkey flows and password-manager dialogs render in a browser-level
extension surface the page DOM and `browse snapshot` never see. To click them:

1. Drive the page to the challenge (e.g. Yahoo `web-authn` screen); the extension
   popup appears inside the Chrome window and shows up in
   `computer_use list_windows` under the same chrome.exe window title.
2. `computer_use capture(mode='som', pid=…, window_id=…)` exposes the popup as a
   `chrome-extension://…` iframe group with Button elements (account row, "Use a
   different passkey", "More options…").
3. Click by ELEMENT INDEX with `delivery_mode='foreground'` — background/synthetic
   clicks are ignored by extension UIs. Verify by re-capture: a successful passkey
   login navigates the window to the signed-in destination (title changes).

Full recipe and coordinate-mapping notes: `references/extension-popup-login.md`.

## Reading SPA webmail / client-side search (Yahoo Mail pattern)

- Snapshot refs (`eN`) are only valid for the moment you took them. After any
  navigation, search or state change, re-snapshot for fresh refs before `fill`/
  `click` — a stale ref errors with "Unknown snapshot ref".
- Client-side search does not engage from a direct URL (`/n/search/keyword=…` stayed on
  the inbox). Instead `browse fill <ref> "query" --tab <id>`, then synthesize Enter by
  dispatching `keydown`/`keyup` on the focused input via `browse eval`.
- Message bodies are not reliably in the a11y outline; read them with `eval` on the
  reading-pane container. Yahoo Mail: `document.querySelector("[data-test-id=\"message-view-body-content\"]").innerText`.
- Threads collapse earlier messages behind an expand control — click the "Expand
  previously seen" button first, then scrape the full conversation.
- Search results show only sender/subject previews; the full sender address, Cc and
  body exist only inside the opened message.

## Pitfalls

- Always pass `--browser chrome-this-computer-2` to `navigate`; otherwise the tab
  opens in the user's Chrome.
- **Bound every `browse navigate` with an external timeout** (`timeout 60 browse
  navigate ...`, or `subprocess.run(..., timeout=60)`). On heavy SPAs (Yahoo Mail)
  it can block well past a minute waiting for load, and an unbounded call stalls
  the whole turn - a 90 s subprocess timeout still let the cell burn 300 s when
  the CLI left child pipes open. If it times out, do not retry the same URL
  through `browse`: drive that tab over CDP 9240 instead
  (`/json/list` → `webSocketDebuggerUrl` → `Runtime.evaluate`).
- `browse pair --list` is the readiness check: two entries mean both browsers are
  paired, and the agent one is `chrome-this-computer-2`. Run it before assuming a
  pairing problem; a fresh pair ("paired N h ago") is normal, not a fault.
- `execute` is not DOM-visible: for reading page content use `eval` with
  `--expression 'JSON.stringify(document.body.innerText.slice(...))'`.
- For long text into a composer, `fill`/`type` with a ref from `snapshot` is
  more reliable than `execute`; after filling use `press Enter`.
- If `browse pair --list` shows only `chrome-this-computer`, the agent browser is
  not paired yet — repeat the pair step.
