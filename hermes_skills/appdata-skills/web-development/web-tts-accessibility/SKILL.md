---
name: web-tts-accessibility
description: Use when adding opt-in read-aloud (TTS) to static web pages.
version: 1.0.0
author: Hermes Agent
license: MIT
tags: [tts, accessibility, web-speech, javascript]
related_skills: []
metadata:
  hermes:
    tags: [tts, accessibility, web-speech, javascript]
    related_skills: []
---

# Web TTS Read-Aloud — Opt-In Pattern

Adds a Web Speech API read-aloud feature to static/Jekyll sites that is strictly opt-in: TTS starts OFF every visit, clicking page content only scrolls (never auto-speaks), and speaking begins only when the user clicks Play.

## When to Use
User wants text-to-speech on documentation or content pages, with voice/speed/volume controls, click-to-jump navigation, and an abort option — without auto-playing on load or on click.

## Core Rules (always-on)
1. TTS defaults to `enabled: false` on every page load — never persist `enabled` across visits.
2. Clicking a speakable paragraph/heading only scrolls to it (`scrollIntoView`) — never calls `speakFrom()` or auto-starts speech.
3. Speech starts only when the user explicitly clicks the Play button.
4. Persist only rate, voiceIndex, and volume in localStorage — never `enabled`.
5. Provide: Play/Pause, Stop, Abort, voice dropdown, speed slider, volume slider, section quick-nav dropdown, close button.
6. Make speakable blocks clickable for jump-to, but exclude links/buttons/inputs **and `summary`/`details`** from click-to-jump (see pitfall).

## Implementation Steps
1. Include `assets/js/tts.js` in `_layouts/default.html` (or base template) before `</body>`.
2. In `tts.js`:
   a. `loadState()`: set `state.enabled = DEFAULTS.enabled` (false); load rate/voiceIndex/volume from localStorage.
   b. `saveState()`: write rate, voiceIndex, volume only — omit `enabled`.
   c. `buildToggleButton()`: insert a toggle button (e.g., "🔊 Read" / "🔊 Off") into topbar controls; clicking calls `toggleEnabled()`.
   d. `toggleEnabled()`: flips `state.enabled`, saves, shows/hides panel, calls `stop()`.
   e. `buildPanel()`: render controls (Play/Pause, Stop, voice select, section select, rate, volume, abort hint, close button); wire all event listeners.
   f. `makeContentClickable()`: query speakable blocks (`h1-h6, p, li, pre, blockquote, td, th`); assign `data-tts-index`; add click listener that calls `jumpTo(i)` — but return early (before `preventDefault()`) if click target is inside `a, button, input, select, textarea` **or `summary, details`**.
   g. `jumpTo(index)`: set `state.currentIndex = index`; `scrollIntoView({behavior: 'smooth', block: 'center'})`; do NOT call `speakFrom()`.
   h. `speakFrom(startIndex)`: create `SpeechSynthesisUtterance` per block, queue via `synth.speak(u)`, handle onstart/onend/onerror, auto-advance on end.
   i. `stop()`: `synth.cancel()`, reset state, update play button, unhighlight all.
   j. `abort()`: `stop()` + hide panel.
   k. Voice population: `synth.getVoices()`; retry up to 10x @500ms if empty (Chrome loads async); provide manual "Refresh voices" button; never set `synth.onvoiceschanged = null`.
3. Add CSS for `.tts-panel`, `.tts-toggle`, `.tts-clickable`, `.tts-speaking`, `.tts-btn-play`, `.tts-btn-stop`, `.tts-select`, `.tts-hint`.
4. Test on deployed page: verify panel hidden by default, clicking paragraph scrolls without sound, clicking Play starts speech, abort stops and hides.

## Pitfalls
- Do not call `e.preventDefault()` on a click that lands inside `<summary>`/`<details>` — a click handler on a speakable parent block (e.g. a `<li class="tts-clickable">` wrapping a quiz answer) swallows the native `<details>` toggle, so accordions/quizzes/FAQs silently stop expanding. Guard with `if (e.target.closest('summary, details')) return;` BEFORE `preventDefault()`. Symptom: clicking the summary does nothing, but setting `details.open = true` in JS works.
- Version the `tts.js` `<script src>` with a build token (`?v={{ site.time | date: '%Y%m%d%H%M' }}`). A browser keeps running the cached old `tts.js` after a deploy, so a JS fix looks broken until cache clears; verify behavior with the browser cache disabled (Playwright CDP `Network.setCacheDisabled`) and confirm the served file via `curl`.
- Do not set `synth.onvoiceschanged = null` — it destroys the async voice-loading handler; voices will never populate.
- Do not persist `enabled` in localStorage — a returning user with muted speakers would have TTS auto-start on load.
- Do not call `speakFrom()` inside `jumpTo()` — clicking content must only scroll, not speak.
- Web Speech API exposes only OS-installed voices (e.g., 5 Microsoft voices on Windows) — no Azure/ElevenLabs without API key + backend proxy.
- `synth.cancel()` clears all queued utterances; use it in `stop()` and `abort()` to prevent stray speech.

## Repo Paths
- ServiceNow docs: eltonaguiar/ServiceNow_Learning_TSOM-_CSM_FSM_SalesCRM_HAM_ITSM
- JS: `assets/js/tts.js`
- Layout: `_layouts/default.html`
- CSS: `assets/css/style.scss`
- Live: https://eltonaguiar.github.io/ServiceNow_Learning_TSOM-_CSM_FSM_SalesCRM_HAM_ITSM/

## Verified State
- Deployed to main commit 0ad39ef; TTS starts OFF, click-to-jump scrolls only, Play starts speech, voice dropdown populated with 5 Microsoft voices.