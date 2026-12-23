---
name: windows-image-ocr
description: "Use when images fail: read screenshots via Windows OCR."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [windows]
metadata:
  hermes:
    tags: [ocr, image, screenshot, dashboard, winrt, text-extraction]
    category: productivity
    related_skills: [pdf, browser-use]
---

# Reading images / screenshots when the model cannot see them

When the user sends a screenshot (dashboard, catalog, usage page) and the active model
returns "Image inputs are not supported", do NOT give up and do NOT describe it blind.
On this Windows host the reliable path is **delegating to a subagent that runs Windows'
built-in WinRT OCR (PowerShell 5.1 + `Windows.Media.Ocr`) plus PIL pixel analysis**.

## When to Use

- The user sends an image/screenshot (dashboard, model catalog, usage page, error screen)
  and asks "what do you see?" or "does this show X?".
- `vision_analyze` on the active model returns 400 "Image inputs are not supported".
- You need exact numbers/dates/IDs out of a UI screenshot — OCR is deterministic where
  guessing is not.

## Procedure

0. **For a small set of discrete values (a few API-key IDs, statuses, dates), ask the user
   to paste them instead of OCR — it is faster and exact.** OCR of a dashboard row is slow
   and mangles tokens; the user can copy the handful of strings from their own screen in
   seconds (measured: a 3-key Together dashboard was pasted by the user while OCR was still
   dispatching). Only go to OCR when the content is large/voluminous or the user cannot or
   will not paste it.
1. **Do not call `vision_analyze` on the main model if it 400s with "Image inputs are not
   supported"** — one probe is enough to learn the model has no vision; don't retry it.
2. Try `vision_analyze` ONCE. If it fails with value_error/invalid_request_error about
   image inputs, switch to the OCR path immediately.
3. **Dispatch a `delegate_task` subagent with the image path in `images` and explicit
   context**: tell it the vision model is unavailable and to use Windows OCR. Include the
   exact recipe below so it doesn't reinvent it.
4. The subagent should:
   - Load the PNG; note size + color layout via PIL.
   - Run WinRT OCR through PowerShell 5.1: `Add-Type -AssemblyName System.Runtime.WindowsRuntime`
     + `Windows.Media.Ocr`, reading the image, calling `RecognizeAsync`. **The proven
     reliable path is grayscale** — the original-color OCR path throws a WinRT `Wait` error;
     convert to grayscale first, then OCR.
   - Emit per-word JSON with bounding boxes, or a plain ordered text dump.
   - **Read every number and token exactly** — dashboards hinge on quotas, dates, points,
     and capacity percentages (e.g. "1M tokens", "created 4 Dec 2026", "Extend by 15 days").
5. Report back a structured description: what the screen is, all text, and layout
   (columns/cards/colors). If a value looks OCR-mangled (e.g. `0T` for `0%`), note the
   likely intended character.

## The working recipe (proven)

PowerShell 5.1 WinRT OCR, per the subagent runs that worked:

```powershell
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
# Load PNG -> convert grayscale -> OcrEngine::TryCreateFromUserProfileLanguages() ->
# RecognizeAsync -> collect lines/words.
```

The **grayscale path is the reliable default** — original-color sometimes throws a WinRT
`Wait` error on async, but it is not an absolute failure (it has succeeded on some runs;
when it fails, retry the grayscale variant). The first script `winocr_dashboard.ps1` fails
on PS 5.1 (`__ComObject` has no `GetAwaiter`); the `_2.ps1` variant that wraps `AsTask`
via reflection is the one that works. Both live in the scratch dir:
`C:\Users\zerou\AppData\Local\hermes\cache\scratch\winocr_dashboard*.ps1` — output
per-word JSON with bounding boxes; results land in `%TEMP%\ocr_result_*.json`.

**Bash quoting pitfall when invoking these scripts:** inside a double-quoted bash string,
`\$f` passes a literal `$f` to PowerShell (the backslash escapes the `$` for bash, but
PowerShell then sees a literal `$f` filename). Use forward slashes and avoid `\$` in the
invocation path.

## Pitfalls

- **The main model's vision failure is a model limitation, not a tool failure** — do not
  record "vision_analyze is broken"; just route around it with OCR.
- **Never guess image contents** — if no OCR path returns, say plainly the image couldn't
  be read rather than inventing numbers.
- **OCR mangles lookalikes** (`0T`/`0%`, `A3B`/`A38`) — cross-check against context
  (e.g. a known model catalog) when reporting.
- **The subagent must get the image path in `images` AND the "vision is unavailable, use
  OCR" instruction in `context`** — otherwise it tries vision_analyze and fails the same way.
- **Delegate, don't run OCR inline**: the OCR PowerShell + PIL work is heavy; a subagent
  keeps it out of the main conversation and reports a distilled result.
