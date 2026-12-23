---
name: signalrgb-control
description: Use when user says lights off/on or pause/resume SignalRGB.
version: 1.0.0
author: hermes-deepseek-flash
license: MIT
metadata:
  hermes:
    tags: [signalrgb, windows, ui-automation, tray-menu, rgb]
    related_skills: [computer-use]
---

# SignalRGB pause / resume

## When to Use

Treat ANY of these as a command to this skill — they are aliases, not questions. Match singular **and** plural, with or without "the"/"my"/"computer":

| The user says (case-insensitive, any punctuation) | Action |
|---|---|
| `light(s) off`, `light(s) out`, `computer light(s) off`, `rgb off`, `led(s) off`, `kill the light(s)`, `kill the rgb`, `turn off the light(s)`, `pause effect`, `pause light(s)`, `pause signalrgb` | `-Action pause` (or `off`) |
| `light(s) on`, `light(s) back on`, `computer light(s) on`, `rgb on`, `led(s) on`, `turn the light(s) back on`, `resume effect`, `resume light(s)`, `play effect` | `-Action resume` (or `on`) |
| `toggle light(s)`, `flip the light(s)` | `-Action toggle` |
| `turn on and off`, `blink once`, `cycle the light(s)` | `resume` then `pause` back-to-back, verifying each read-back |
| `light(s) status`, `are the light(s) paused/on`, `is signalrgb paused` | `-Action status` |

Rule of thumb: a phrase mentioning light(s)/led(s)/rgb plus off/out/down → pause; plus on/back/up → resume. "lights off"/"light off" is the user's shorthand for this exact control — never ask which lights, never substitute another app, and don't treat it as a confirmation step: run the script and report the verified state.

SignalRGB's canvas pause is what turns the LEDs off; "resume" turns them back on. Trigger this when the user says anything like *pause effect*, *pause my lights*, *kill the RGB*, *resume effect*, *lights back on*, *is SignalRGB paused*.

## The one command

```bash
powershell -NoProfile -ExecutionPolicy Bypass \
  -File "C:\Users\zerou\AppData\Local\hermes\scripts\signalrgb_pause.ps1" -Action toggle
```

`-Action` accepts `toggle` (default), `pause`, `resume`, `status` and the natural-language aliases `off` / `lightsoff` (= pause) and `on` / `lightson` (= resume).

The script is **self-healing**: if `SignalRgb.exe` is not running it starts `SignalRgbLauncher.exe`, waits up to ~60 s for the app and its tray icon, then proceeds. This matters because the launcher-supervised app exits on its own every so often (observed twice in one session, with no crash event in the Application log); a plain status check will relaunch it and report the real state instead of failing.

Output contract (verify the state, never assume):

- `STATE=playing MENU_LABEL='Pause Effect'` then `RESULT=OK PAUSED (lights off) | menu now 'Resume Effect'` → rc 0
- `RESULT=NOOP already paused|playing` → rc 2 (nothing to do, not a failure)
- `RESULT=ERROR ...` → rc 1 (app not running, tray icon missing, menu never appeared)

## How it works, and why this way

1. Finds the SignalRGB icon through UI Automation — first the **tray icon** (`SystemTray.NormalButton` named `SignalRgb` under `Shell_TrayWnd`), and if that is absent the **taskbar button** (`TaskListButton` whose name matches `SignalRGB`); right-clicks it and waits up to **10 s** for the popup to load before reading it.
2. The menu item is literally `Pause Effect` / `Resume Effect` — the label **is** the current state. Click `Pause Effect` to black the LEDs out, `Resume Effect` to restore.
3. Re-opens the menu after clicking and asserts the label flipped; that read-back is the proof, not the click.
4. Activates the item with **UIA InvokePattern**, not a coordinate click. Raw coordinate clicks on the popup were racy (menu closed mid-click → `RESULT=FAILED menu still 'Resume Effect' after click`); `GetCurrentPattern([InvokePattern]::Pattern).Invoke()` is reliable and repeatable (measured: pause and resume each verified in 4–9 s).

## Pitfalls (measured on v2.5.86)

- **The app window is Qt/QML — the UIA tree under it is empty.** Element clicks by name are impossible; that is exactly why the tray menu is used instead of the in-app Pause button.
- **The REST API is gated.** `PATCH http://127.0.0.1:16038/api/v1/lighting/enabled {"enabled":false}` returns **403** (needs SignalRGB Pro/Developer); `/api/v1/app` answers `authorized:false`. Don't burn time on it.
- **MCP is enabled but has no pause tool.** `http://localhost:16037/mcp` answers `initialize`/`tools/list` (60 tools, `SignalRgb Core 2.5`) but the list contains no lighting-enable/pause action; only `effect_setproperties` (speed=0 freezes some effects) and `read_status`. Enabling MCP requires Settings → Application → AI Integration → toggle on → **restart the app**.
- **The app can restart itself** (launcher supervises it). After a restart the tray icon takes ~15–20 s to reappear; the script's retry loop rides that out. If it still fails, check `Get-Process SignalRgb` and relaunch `C:\Users\zerou\AppData\Local\VortxEngine\app-2.5.86\SignalRgbLauncher.exe`.
- **Leftover popups block the next read.** Always dismiss (a click at 10,10) between attempts — the script does this per retry; a hand-rolled variant that skips it reports "menu did not expose an effect item".
- **Call `SetProcessDPIAware()` before using UIA rectangles as click coordinates**, or the click lands off-target on scaled displays.
- Pausing blacks the LEDs out; it does not freeze an animation frame. To freeze motion, set the effect's speed property to 0 instead (some effects clamp at 1).
- **One LED still glowing after a verified `RESULT=OK PAUSED` is a stale frame, not proof of a second RGB controller.** Run one `resume` → `pause` cycle before investigating Aura/Armoury/iCUE and before telling the user something else owns that light: a fresh cycle redraws the whole canvas, and the residual LED goes out (verified twice). Only escalate to another controller if the LED survives the cycle — and then check whether ArmouryCrate/ArmouryCrate.Service are running, since those own motherboard/DIMM channels that a canvas pause cannot touch.

## Alternative considered

`Teylersf/WindowsJev` (MCP Windows-automation server) could drive the same menu, but it needs a `TYPESAFE_API_KEY` for most actions and adds a server; the 6 KB PowerShell script needs nothing.
