---
name: jitbit-macro-recorder
description: Use when recording, reading or replaying .mcr macros.
version: 1.0.0
author: hermes-deepseek-flash
license: MIT
metadata:
  hermes:
    tags: [jitbit, macro, mcr, automation, windows]
    related_skills: [hermes-tab-chat-dispatch, computer-use]
---

# Jitbit Macro Recorder (.mcr)

## When to Use

Use when the user mentions Macro Recorder / Jitbit / a `.mcr` file, asks to record a set of clicks and replay them, or hands over a recording to reproduce.

## Install on this box

`C:\Program Files (x86)\MacroRecorder\MacroRecorder.exe` (with `MacroLauncher.exe` for hotkey-launched playback). Recordings live wherever the user saved them — 85 `.mcr` files were found under `C:\Users\zerou\Documents` and `C:\Users\zerou\OneDrive\Documents\resumebk`.

## File format — plain text, one command per line

Read directly out of real recordings; no proprietary container, no checksum:

```
DELAY : 18
Mouse : 2249 : 674 : Move : 0 : 0 : 0
Mouse : 1031 : 596 : LeftDown : 0 : 0 : 0
Mouse : 1031 : 596 : LeftUp : 0 : 0 : 0
Keyboard : P : KeyDown
Keyboard : P : KeyUp
```

- `DELAY : <ms>` — wait.
- `Mouse : <x> : <y> : <Action> : <n> : <wheel> : <extra>` — `Move`, `LeftDown`, `LeftUp`, `RightDown`, `RightUp`.
- `Keyboard : <Key> : KeyDown|KeyUp` — key names as Jitbit spells them (`Space`, `AltRight`, `P`, …).
- The editor also offers a scripting layer the recorder rarely emits: `REPEAT`/`ENDREPEAT`, `IF`/`ELSE`/`ENDIF`, `GOTO`/`LABEL`, `TEXT`/`PASTE`/`CLIPBOARD`, `ACTIVATE`, `RUN`, `IMAGE`, `SET`, `MESSAGE`, `EXIT`. Invent only syntax you have confirmed; the recorder's own output is the reference.

Hand-written macros are viable: a self-test macro (`DELAY` → click → per-character `KeyDown`/`KeyUp`) was written and accepted by the app without a syntax error.

## Recording (the user's own hands on the keyboard)

The recorder is a GUI app; the agent's job is to set it up, name the file, and then replay or edit it.

1. Open `MacroRecorder.exe` and press **Ctrl+R** to start recording (a small record toolbar appears top-left;
   it has pause/stop).
2. Perform the actions. Keep them few and aim at stable targets — absolute coordinates make the macro
   machine-specific.
3. Press **Ctrl+Q** to stop; the editor opens with the recorded lines.
4. Save as `<name>.mcr` somewhere durable, then hand that path back: replay is
   `MacroRecorder.exe "<path>.mcr" /a /c`.

The resulting file is the spec — read it, then trim noise (the recorder keeps every mouse-move sample; a
single browsing session can be 9,000 lines) before reusing it as a template for a different target.

## CLI

Documented by the vendor: `MacroRecorder.exe "<file>.mcr" /a [/c]` — `/a` starts playback immediately (overrides the Auto-start setting), `/c` closes after playback.

**Treat a CLI launch as unverified until the target app actually changes.** Measured on this host: the process
started (`MacroRecorder`, responding, no `MainWindowTitle`) and stayed 16–120 s with no window, no playback
(the target Notepad document was byte-identical afterwards), and needed `Stop-Process`. So the rule is: launch,
wait a bounded few seconds, assert the expected change in the target (a typed string, a toggled label, a new
file), and only then call the replay done; if the process persists with no window, kill it and retry with
(a) the same interactive desktop session the user records in, or (b) elevation — UIPI silently drops synthetic
input aimed at elevated windows, which looks exactly like "the macro ran but nothing happened". A fresh
recording made and replayed in the same session is the fastest way to tell a permissions problem from a
malformed file.

## Working alternative for the usual ask ("nudge every Hermes tab")

Driving the Hermes desktop app through UI Automation beats mouse coordinates for this: no recording, no brittle screen positions, and it can skip tabs that are already busy. See the `hermes-tab-chat-dispatch` skill → "UI-Automation route" and `%LOCALAPPDATA%\hermes\scripts\hermes_tabs.ps1` (`-List`, `-Status`, `-Send`, `-Broadcast -DryRun`). Measured: 19 real sessions with live states (`Session running`, `Finished — unread`, `Needs your input`), and a dispatch that flipped the target row to `Session running`.

## Pitfalls

- `.mcr` files inside OneDrive folders fail to open with `OSError: [Errno 22] Invalid argument` when they are cloud placeholders — hydrate them or copy locally before parsing.
- Coordinates in a recording are absolute screen pixels from the machine that recorded it; replaying on a different resolution/monitor layout silently clicks the wrong place. Prefer recordings made on the target machine, or rewrite them with `ACTIVATE`/window-relative logic.
- Recordings are long (one 9,039-line file for a single session) because every mouse-move sample is kept; split or trim before hand-editing.
- `MacroLauncher.exe` in the same folder is what hotkey-triggered macros use; a macro attached to a hotkey will not fire if only `MacroRecorder.exe` is running.
