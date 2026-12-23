# Surface matrix — perceiving and acting on any app class

Companion to the perception ladder in SKILL.md. Probe cheaply (one capture + one tree walk),
record the rung that answered, and cache it per `(process, window class, dpi)`.

## App classes

| Surface class | Best channel | Fallback | Sharp edges |
|---|---|---|---|
| Native Win32 / WinForms / WPF | UIA Control view: `InvokePattern`, `ValuePattern`, `SelectionPattern`, `TextPattern` | OCR the owner-drawn region → grounding model | owner-drawn controls expose no children; deep trees are slow (scope `FindFirst`, use a `CacheRequest`); some controls report wrong bounds |
| Electron / Chromium apps (VS Code, Slack, Teams, Discord, Obsidian) | force a11y on → full DOM-like tree; Electron also accepts `--remote-debugging-port`, after which CDP drives the renderer | screenshot + OCR (prose/buttons) → grounding for dense UI | **a11y off by default = bitmap**; relaunch required; some builds expose the flag only in dev |
| Terminals / consoles (Windows Terminal, conhost, mintty, WSL) | own the process (stdout + exit code), or `tmux send-keys` / `tmux capture-pane -p` | UIA `TextPattern` on the buffer; OCR for mintty | typing into someone else's prompt is a race; ANSI repaint destroys OCR — capture the stream |
| Browsers (Chromium, Firefox) | CDP (DOM/JS/frames); Firefox via Marionette or a WebExtension | forced-a11y UIA tree inside Chromium; OCR of the rendered page | native file pickers are OS dialogs, not DOM; cross-origin iframes need frame targeting |
| Java / Swing / AWT (JetBrains IDEs) | Java Access Bridge (`jabswitch -enable`) → surfaces through UIA; IDE remote-dev backend / CLI | OCR + grounding | without JAB the window is a bitmap |
| Remote desktop viewers (RustDesk, AnyDesk, TeamViewer, RDP, VNC) | treat as pixels inside a local window; use clipboard and file transfer/redirect as a non-pixel data channel | grounding on a crop; OCR for read-back | map local→remote coordinates (never "fit window"); 100 % scale only; compression ruins small text → crop + 2× upscale; latency needs a longer settle; never inject while the remote is busy |
| Games / DirectX / canvas / CAD viewports | none — vision only, foreground input only | grounded coordinates on a proven-static layout | anti-cheat rejects synthetic input; no text layer |
| Phones (scrcpy) | `adb shell input tap/swipe` + `uiautomator dump` | mirror window + vision | `dump` is slow on dense screens |
| VMs / hypervisor consoles | guest agent / SSH / RDP into the guest | console framebuffer pixels | keyboard capture quirks; guest tools matter |
| Multi-monitor / DPI | per-monitor-v2 DPI awareness; window-relative math | — | 125/150 % scaling silently offsets every coordinate; always scope capture to a window, not "the screen" |

## Resolver

```
resolve(window) -> Surface
  1. native channel?   app CLI/COM/extension API/CDP endpoint/adb/tmux  -> api
  2. a11y probe?       walk Control view; count nodes with (label,bounds) > N -> selector
  3. text layer?       UIA TextPattern, else OCR on a crop              -> text
  4. element detect?   OmniParser/ShowUI/UI-TARS over the frame         -> marks
  5. coordinates       only for surfaces proven static                  -> pixels
```

Invalidate the cache on resize, theme change, app update, or two failed verifications in a row.

## Action grammar

`activate(element)` · `set_value(element,text)` · `click(point)` · `type(text)` · `key(combo)` ·
`scroll(dir,n,at)` · `drag(a→b)` · `focus(window)` · `read_text(region|element)` ·
`clipboard_get/set` · `window(op)` · `wait_for(predicate)`

Map each verb to the best available mechanism (a11y pattern → SendInput → CDP → pixel) and
verify by re-reading the smallest region that should have changed: element value, crop hash, or
a text diff. Verify → escalate → re-verify; never retry blindly.

## Coordinate hygiene

Windows has three coordinate spaces and a mismatch between them is the most common cause of a
click landing on the neighbouring control:

| Space | What it is | Who produces it |
|---|---|---|
| physical px | the framebuffer, and a per-monitor-v2-aware capture | DPI-aware capture, SendInput |
| logical px | physical / scale, what a DPI-unaware process believes | UIA bounds from an unaware process, legacy screenshots |
| client px | relative to a window's client area | many control libraries' `Location` |

- **Set per-monitor-v2 awareness before anything else** (`SetProcessDpiAwarenessContext(-4)`, then
  the `SetProcessDpiAwareness(2)` fallback on 8.1). Once set, UIA bounds, capture pixels and input
  coordinates all agree in physical px and the conversions above collapse to identity — that is the
  point of doing it first. Skip it and every coordinate on a 125 % display is off by 25 %.
- Compute screen→window→client from the live window rect, never from a stale screenshot.
- **Carry the transform with the pixels.** A capture should return `{png, width, height, origin,
  px_per_point}`; `origin` + `px_per_point` let a consumer map a client box to a screen point and
  detect a scale change instead of guessing. Read `px_per_point` from the capture, never assume 1.0.
- Capture a **window-scoped rect**, never the whole screen: a second monitor or the taskbar moving
  the origin is invisible in the output and shifts every subsequent click.
- **Crop before OCR, and crop from an existing frame** rather than grabbing again: a full
  1456×818 frame is ~19 s with RapidOCR, a panel crop is a fraction of that. Keep the crop helper
  on bytes so a verification never pays for a second screen grab.
- Hit-test with a one-or-two-pixel margin so rounding does not read as a miss; report a miss only
  when the point is outside the box *and* outside the margin.
- After a DPI or zoom change, re-capture before the next click.
- For remote sessions, anchor to the remote resolution advertised by the stream, not to the
  viewer window size.
- **Unit-test the transform, not the machine.** Two assertions catch the whole class of bug: a box
  round-trips logical→physical→logical within 1 px at 1.0/1.25/1.5/2.0, and the same logical box
  maps to *different* physical points at 1.0 versus 1.5. The second one fails loudly if a future
  change quietly drops the awareness call.
