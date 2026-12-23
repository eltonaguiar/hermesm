# Browser input spaces, CDP, and AI-chat web apps

## When to use

When driving a browser you do not own — a logged-in SPA, a multi-model chat site, a rich-text
editor — and you need to know which input route actually lands, how to target the right window, or
how to extract a finished answer without OCR. Ordinary page automation through `browser_exec` needs
none of this.

## 1. Which input route lands on a browser

| Route | Chrome content area | Notes |
|---|---|---|
| `click(element=N)` | background, works | needs a real a11y tree |
| `set_value(element=N)` | background, works | UIA ValuePattern; no focus change; the best verb for plain edits |
| `click(coordinate=…)` | background, unreliable | see the two coordinate spaces below |
| `key` / `type` | **refused in background** | `code: background_unavailable`, `target_class: Chrome_WidgetWin_1`, `escalation.recommended: foreground` |
| `scroll` | **refused in background** | same refusal shape |

So on a browser the split is: **pointer and value are invisible; keyboard and wheel front the
window.** Budget the foreground calls and announce them; never put one in a per-poll loop.

Two coordinate spaces, and they are not interchangeable:

- element `bounds` → desktop-absolute pixels
- `coordinate=` argument → **window-relative**; the driver adds the window origin before injecting
- a value past the window's client rect is posted *outside* the window, silently

If you must use pixels: `point = bounds − window_origin`, then assert it is inside the client size.
On a mixed-DPI multi-monitor desktop, prefer a re-capture over any coordinate retry.

## 2. Target a window, never just an app

`app="chrome.exe"` stops being unambiguous as soon as a second window of that process exists — a
stray `--new-tab` window, a transient "Who's using Chrome?" profile picker, a popup. The capture then
resolves to the wrong window and returns that window's furniture (a profile picker yields ~15
elements) while looking like a successful capture.

- Discover first: `action="list_windows"` → note `pid` + `window_id` + title per window.
- Then capture `pid=<pid>, window_id=<id>` (both are required together).
- Element indices are meaningful **per window**; never reuse an index across windows or captures.

## 3. Navigation without synthetic keys

Synthetic ctrl+L + typing is the fragile route. Use the browser's own CLI instead:

```
chrome.exe --new-tab "https://example.com/"     # prints: Opening in existing browser session
```

That opens the tab in the RUNNING session (same profile, existing logins) with no focus change and no
key events. Verify with a capture, then click the tab you need by element index.

## 4. CDP for a profile that is signed in

Pixel and UIA routes both die on rich-text composers. A debug-port Chrome gives you the DOM, and
Playwright can attach to it:

```
chrome.exe --remote-debugging-port=9222 --user-data-dir=C:/Users/<user>/chrome-agent-profile
curl -s http://127.0.0.1:9222/json/version   # expect: Browser + Protocol-Version + User-Agent
curl -s http://127.0.0.1:9222/json/list      # expect: one entry per tab, with url + title
```

```python
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    ctx = b.contexts[0]
    page = next((x for x in ctx.pages if "arena.ai" in x.url), None) or ctx.new_page()
```

Key events dispatched over CDP go into the renderer and **do not depend on window focus** — that is
the whole reason this route beats foreground `type`.

Rules that keep it honest:

- `--user-data-dir` must be a profile you can create; Chrome ignores the port flag on a running
default profile.
- A fresh profile has no account session. Detect the login wall (`log in|sign in|continue with
google|enter your email`), report `NEEDS_HUMAN`, and stop. Never type a password or a 2FA code.
- One human sign-in per site persists; after that the whole loop is unattended and repeatable.

## 5. Discovery before automation

Dump the live DOM inventory first — editors, buttons, selects — and record it; never guess selectors:

```python
page.locator("textarea").count()
page.locator("div[contenteditable='true']").count()
page.eval_on_selector_all("select", "els=>els.map(s=>({value:s.value,opts:[...s.options].map(o=>o.text)}))")
page.eval_on_selector_all("button", "els=>els.slice(0,80).map(e=>(e.innerText||'').trim().slice(0,40))")
```

Traps this catches:

- The only `<textarea>` on a page can be `g-recaptcha-response` (invisible) — "first textarea is the
  composer" is a wrong assumption.
- A TipTap/ProseMirror composer (`div[contenteditable].tiptap.ProseMirror`) ignores `fill()`; it must
  be typed into. Check `contenteditable`, not `textarea`.
- What looks like a menu is often a native `<select>`: `select_option("select", "work")` is
  deterministic where four clicks on a styled popover are not.

## 6. Control maps — multi-model chat sites

**ChatPlayground (`web.chatplayground.ai`)** — full a11y tree, the friendliest of the three.

| Control | Label | Note |
|---|---|---|
| global composer | `Edit 'Message every model'` | present only BEFORE the first message; it leaves the tree once a chat exists |
| send | `Button 'Send to every model'` | absent until the composer has text |
| per-panel composer | `Edit 'Send to <model> only'` | survives after the first message |
| streaming | `Button 'Stop all models'`, per-panel `Stop` | the negative done signal |
| done | `Text '<model> finished responding'` | live region; authoritative, one poll is enough |
| metrics | `TTFT <n> ms`, `Total time`, `<in> → <out> tokens`, `<n> credit(s)` | evidence, NOT a trigger (TTFT appears while tokens still stream) |
| copy one | `Button 'Copy message'` | TWO per exchange: the row under the user bubble copies the prompt, the one under the `Assistant` marker copies the answer |
| copy all | `Button 'Copy all answers'` | exists ONLY while streaming |
| clear all | broom icon in the composer toolbar | use between prompt sets; verify the empty state before the next send |

**arena.ai** — opaque to UIA (the whole page is one `Group`).

- Mode switch is a native `<select>`: values `chat` ("Compare and test the latest models") and
  `work` ("Agent — Let agents get work done for you"). `select_option("select", "work")` = Agent mode.
- Composer is `div[contenteditable].tiptap.ProseMirror`; `fill()` is a no-op, type via CDP.
- Bottom-left control is the ACCOUNT menu, not a login button, when already signed in.

**1min.ai (`app.1min.ai`)** — sidebar and search box are exposed; the chat composer is not. Treat as
CDP-only, and note the send arrow at the bottom right of the composer bar.

## 7. Rebuilding a "paste all" transcript from an a11y tree

When the app's own copy-all is not available (it is often streaming-only), reconstruct it from the
capture rather than OCR or click-hunting:

1. Group panels by their header nodes matching `Model: <name>. Change model`; the header `x` gives
   each panel's left edge, the next panel's `x` is its right edge.
2. Inside a panel, find the `Assistant` marker, then read `Text` nodes downward in `y` order.
3. Stop at the telemetry strip, detected **by shape** (`TTFT \d`, `\d+ ?ms`, `\d+ → \d+ tokens`,
   `\d+ credits?`), not by label — the values sit one line ABOVE their labels, so a label-based cut
   leaks numbers into the answer body.
4. Drop app chrome that the real export omits: `Thought for \ds`, `Response stats`, `Send to … only`,
   `<model> finished responding`, and repeated duplicate nodes.
5. Verify by diffing your output against a paste the app produced. Byte-identical (after newline
   normalisation) is the acceptance test; "looks right" is not.

Long multi-paragraph answers split across many `Text` nodes whose paragraph boundaries need their own
rule — treat that case as unverified until diffed.
