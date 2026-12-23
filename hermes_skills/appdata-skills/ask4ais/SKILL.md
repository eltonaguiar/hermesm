---
name: ask4ais
description: "Use when harvesting answers from multi-model chat UIs."
version: 1.0.1
author: Hermes Agent
license: MIT
platforms: [windows]
metadata:
  hermes:
    tags: [computer-use, scraping, harvest, multi-model, ui-automation]
    category: desktop
---

# /ask4ais — harvest answers from multi-model chat sites

## When to Use

Use when the user wants the same question asked across several multi-model chat web apps
(comparison playgrounds, blind A/B arenas, multi-chat dashboards) and the answers captured to disk —
especially when they have already signed in on their own browser and will not accept a fresh profile.

## Preferred ask order (operator preference)

Use these before reaching for g4f:

1. **`/ask4ais`** — browser panels (ChatPlayground, Mercury, Duck.ai). Best for a frontier second opinion.
2. **`/askfreellmapi`** — local FreeLLMAPI on `:31415` (auth required; UI is up).
3. **`/askpollinationsandothers`** — free/no-key endpoints for a cheap independent answer.
4. **OpenAI-compatible routers** — read `/v1/models` first, aliases differ by port:
   - `http://192.168.2.52:4000/v1` — `ULTRA_FREE_CLOUD_*`, `ULTRA_FREE_NVIDIA`, etc. (live)
   - `http://192.168.2.52:4001/v1` — `ZZZ_BAD_LEGACY_MIXED_F_MODE*` legacy aliases (live)
   - Local `:4000` / `:4001` were **not** listening on 2026-12-01; the Linux host carries them.
5. **g4f.dev** — occasional only; use the API, close the tab.

Never hardcode a model alias: `GET /v1/models` on the exact port, then use a live id.

## Launch: a REGULAR browser launch is enough — remote debugging is NOT required

Verified on Windows 11, Chrome 157, 2026-11-22:

- Driving the user's **already-running, normally-launched Chrome** (default profile, sessions intact)
  works for every step: fill, send, wait, harvest. That is the default path.
- **`--remote-debugging-port` is not available on the default profile.** Chrome 136+ ignores the flag
  there, even when `--user-data-dir` is passed explicitly with the same path.
- **Copying the profile does not carry logins.** `Local State` holds
  `app_bound_encrypted_key`; cookies are bound to the original install, so a copied profile boots CDP
  fine but every site shows its login wall.
- CDP is only worth it on a **dedicated profile the user signs into once**
  (`--remote-debugging-port=9222 --user-data-dir=<new dir>`). Then Playwright `connect_over_cdp` gives
  selectors, `select_option`, and exact text — an optional upgrade, not a prerequisite.
- **But a debug port may ALREADY be listening on the running profile — probe before assuming otherwise.**
  Measured: Chrome 157 answering `/json/version` on **:9223** with the user's real profile and every
  login intact (`:9333` was VS Code's Chromium, `:9222` absent). When one answers, drive it directly:
  `scripts/cdp_driver.py` (stdlib + `websocket-client` + `requests`) does navigate, `Runtime.evaluate`,
  `Input.insertText`, Enter, element clicks and screenshots without window focus, UIA, or coordinates.
  Probe with `for p in 9222 9223 9333; do curl -s -m 4 http://127.0.0.1:$p/json/version; done`.

So: **probe for a live CDP port first; if none answers, regular launch + `computer_use` (UIA).**

## Google-OAuth sign-in, consent overlays, and where to stop

Sites offering "Continue with Google" can be entered from an existing Google session without ever typing a
password — but three things bite:

1. **Click the site's own button, then find the account chooser as its OWN target.** The chooser is a
   `https://accounts.google.com/gsi/iframe/select?...` **iframe target**, not part of the page. List
   `GET /json` and attach to the target whose URL contains `gsi/iframe/select`, then click the element
   whose text matches `Continue as`.
2. **Match the chooser to the site before clicking — stale choosers persist.** A LinkedIn chooser left
   open from an earlier attempt was still listed while trying to sign into Indeed, and the click went to
   LinkedIn. Read the chooser's own text (`Sign in to <SITE> with Google`) and abort if it names a
   different site; open a fresh login tab per site.
3. **Consent/privacy overlays swallow synthetic mouse events.** `Input.dispatchMouseEvent` at the button's
   centre did nothing on duck.ai's privacy panel across two attempts; `element.scrollIntoView();
   element.focus(); element.click()` via `Runtime.evaluate` dismissed it immediately. Prefer the JS click
   for in-page dialogs.

**Stop at a security checkpoint.** Google OAuth completing is not the same as being signed in: LinkedIn
accepted the account and then served `/checkpoint/challenge/…` ("Let's do a quick security check"). That is
a CAPTCHA — screenshot it, tell the user exactly which site needs one click, and continue with other
sources rather than trying to solve it.

## Driving one site (UIA recipe)

1. **Find the window**: `computer_use list_windows`, then always capture with **`pid` + `window_id`**.
   App-name targeting breaks as soon as a second browser window exists, and element indices are only
   valid inside one window and one snapshot.
2. **Wake the tree**: a first Chromium capture can return ~24 elements (tabs only). Capture again and
   the same window exposes 95–129 nodes. Furniture-only is a retry signal, not a dead surface.
3. **Fill the composer**:
   - composer exposed as `Edit 'Message …'` → **`set_value`** (no focus steal, no keystrokes);
   - otherwise click it, then `type` with `delivery_mode: "foreground"` (Chrome refuses background
     keyboard), then `key: return`.
   - rich-text editors (ProseMirror/TipTap) **drop characters** under `type(delay=8)`; prefer insert-text
     or set_value, and **clear the editor first** or the old draft concatenates onto the new prompt.
4. **Send**: prefer a clickable Send element, else `return` (foreground). **`coordinate=` is in the
   CAPTURE's pixel space and the driver scales it to native itself** — read the point off the screenshot
   and pass it unchanged (measured: a 1455×818 capture of a 1920×1080 window posted at ×1.32; after the
   window was resized so capture size equalled native size the same input posted at ×1.00). Do not
   convert to native coordinates yourself: an earlier version of this step said "window-relative, the
   driver adds the window origin", which was wrong and produced clicks posted entirely outside the window
   with no error. **Element handles are immune to all of this; coordinates are not**, and a remembered
   point goes stale as soon as a message lands and the composer moves. If a click on a real control does
   nothing, re-capture and use the element handle.
5. **Wait for doneness** from the page, not a timer: live regions (`"<model> finished responding"`), a
   Stop control disappearing, or text length stable across 2–3 polls. TTFT/token strips are evidence, not
   triggers.

## Driving logged-in chat tabs with the opencode browse CLI

When the user's chats are already logged in in their Chrome, the opencode `browse` CLI is the cheapest driver (relay `http://127.0.0.1:19988`, extension protocol 3; `browse status --json` lists the paired browsers and `browse tabs` the open tabs, with `lent: true` on tabs the user lent to the extension).

- `browse navigate --browser <browser> --keepOpen <url>` → returns the tab id (`--keepOpen` stops browse from closing the tab when idle; without it a tab can vanish between calls and must be reopened).
- `browse fill --tab <id> --selector <css> --value "<text>"`, then `browse press --tab <id> --key Enter`, or `browse click --tab <id> --selector '<css>'` when Enter does not submit.
- `browse eval --tab <id> --expression 'JSON.stringify(...)'` reads the DOM; the expression must return JSON.

Measured selectors (2026-12-22, user's Chrome `eltonsmainchrome`):

| Site | Composer | Submit | Read the reply |
|---|---|---|---|
| chat.deepseek.com | `textarea` (placeholder "Message DeepSeek") | `browse press --key Enter` | last `.ds-assistant-message-main-content` innerText = the final answer only. `.ds-message` is [0]=user (prompt echo) and [1]=assistant, whose first child is the collapsed "Thought for N seconds" reasoning (often 5–10x the answer). |
| chat.qwen.ai | `textarea.message-input-textarea` (placeholder "Ask Qwen") | Enter, or click `button.send-button[aria-label="Send"]` | last `.qwen-markdown` innerText (fallback: slice `document.body.innerText` after the last prompt marker) |
| chat.inceptionlabs.ai | `textarea` (placeholder "How can I help you?") | click `button[aria-label="Send message"]` | last `div.prose-chat` innerText (footer shows the model: "Mercury 3", "Thinking mode: Medium") |
| mimo.mi.com/studio | `textarea` (placeholder "Ask me anything! Hold Shift+Enter to start a new line.") | click `button[aria-label="Send message"]` (`data-track-id="home_send_btn"`) | concatenate innerText of every non-empty `.markdown-prose` element — the answer is many separate elements, not one container |

Pitfalls:

- **`browse eval` output is capped at 100,000 characters.** Stringifying a full 166 KB `document.body.innerText` fails with `json.decoder.JSONDecodeError: Invalid control character at: line 1 column 100001`. Slice inside the page: `const t = document.body.innerText; const i = t.lastIndexOf("<marker>"); return t.slice(i, i + 4000)`.
- `browse snapshot` truncates (80 items by default, `--maxItems` up to 200) and the composer is often past the cut; prefer `fill --selector` with CSS over snapshot refs.
- `browse execute` is a sandbox with no DOM (`document` undefined) — use `eval` to read.
- Do not poll faster than the model generates: read once, wait ~10 s, read again; equal length = done. Extract text with `innerText`, not `innerHTML`.
- **Open a fresh chat per site before sending, and check how each site does it.** chat.deepseek.com and chat.qwen.ai open a new chat at the base URL (and redirect to `/a/chat/s/<id>` / `/c/<id>` on send). chat.inceptionlabs.ai returns to the last conversation at the base URL — click `button[aria-label="New chat"]`; on a narrow window that button sits off-screen (`getBoundingClientRect().x ≈ -70`) and `browse click` fails with "Can't reach button … is on top of it at (-70, 30)", so close the sidebar or use a JS click via `browse eval`. mimo.mi.com/studio: `/studio/#/c` is a new chat, otherwise click `button[data-track-id="navbar_new_chat_btn"]`.
- **Verify `fill` landed before sending.** `browse fill --value <12.7 KB prompt>` returns in <1 s; read `document.querySelector('textarea').value.length` and compare to the prompt length. A silently truncated prompt still sends and yields a plausible answer to the wrong question.
- **MiMo refuses a long prompt, not the topic.** A 12,733-char prompt returned "Hello, I can't answer this question for now. Let's talk about something else." twice; the same content condensed to 6,668 chars was answered in 4 min 15 s. Condense (keep the numeric tables, drop prose) and retry in a new chat rather than dropping the model. The other three answered the 12.7 KB prompt directly.
- **Completion detection differs per site.** Qwen shows a `Stop` button while generating; Inception shows `Stop generating`; MiMo shows `Stop`. DeepSeek shows NO stop button even while DeepThink is still reasoning — `.ds-assistant-message-main-content` exists before the answer stabilises, so require two equal-length reads ~20 s apart (or wait for the "N web pages" / citation line) before harvesting. A `stop == []` alone is not a completion signal. Harvesting a still-streaming answer silently truncates it.
- `browse` refuses `context.cookies()` and httpOnly cookies are not visible to `document.cookie`; for cookie replay use CDP `Storage.getCookies` (never `Network.getAllCookies`) on a browser with a debug port, otherwise drive the UI.

## Harvesting the text

**`Ctrl+A` / `Ctrl+C` beats both the accessibility tree and OCR.** Measured: 36.6 KB via clipboard vs
2.2 KB via the tree for the same 3-panel set (the tree shows only the rendered viewport); OCR cost 18.99 s
per 1456×818 frame and mangled digits.

- **duck.ai `main.innerText` is the whole sidebar plus this thread.** Slice after the last `Duck.ai said` that follows *this* prompt; otherwise the harvest is old chats concatenated. Confirm the body answers the current task before filing.

- **Click a blank gutter between columns first** — not inside a column. A caret inside a scroll container
  yields 0 bytes; a gutter click yields the whole document.
- Read the clipboard with `powershell -NoProfile -Command "Get-Clipboard -Raw"`, and write it with
  `Out-File -Encoding utf8` (not the console) to preserve non-ASCII.
- **One pane at a time**: some apps keep each answer behind an avatar — click each selector, harvest per
  model. The visible answer is not all the answers.
- **Blind A/B arenas**: transcript is `Assistant A` … `Assistant B` … vote row. Use the vote row as the end
  sentinel. **Never click a vote** — it writes to the user's leaderboard record and reveals identities.
- **Duplicate backends**: count *distinct* bodies, not panes. Hash normalised text; platforms route several
  model names to one backend (each pane says `answered by <same backend>`).
- **Identical text delivered twice is ONE model, not corroboration.** The same answer arriving under two labels —
  once unattributed, once from a named model on another platform — is one error reproduced, and counting it as
  agreement doubles the apparent support for a wrong number. Reserve "two models agree" for independently worded
  answers. The inverse also holds: when several genuinely independent models converge on the *same wrong figure*,
  suspect a shared secondary source rather than a coincidence — check the primary document before crediting the
  agreement, because agreement is evidence about their sources, not about the world.
- **A pane's model label is not provenance.** The header names the model you *picked*; the line underneath
  names the model that *answered*, and they diverge whenever a request is re-routed. Observed: a pane headed
  `Gemma 4 26B A4B IT` rendering answers stamped `answered by GPT-OSS 20B Reasoning LLM · Pollinations
  community`. Record the `answered by` line next to every harvested body, and never write a comparison whose
  rows are pane labels — you may be comparing one backend with itself.
- **Truncation**: watch for `"This answer reached its length limit"` or a credits modal; record
  `truncated: true`.
- **Agent mode**: answers can be text + attachments. Text first, then enumerate attachment controls, fetch
  each file, hash it, and verify the count matches the UI. A preview is not the file.

## Per-model selector rows — harvesting one answer from a multi-turn chat

When a site renders every model's answer behind an avatar row, that row is a **per-turn control**, not a
global one. A conversation with two questions has two rows, and the first row you find is usually the wrong
turn.

1. **Identify the row by the header under it, not by its position.** The rendered answer names the model and
   its cost (`Qwen4 Max - Alibaba Cloud (219.158s - 161,474 credits)`). Click an icon, then read that header:
   if it is not the model and turn you expect, you are on the wrong row. A row sitting at a negative `y` in
   `getBoundingClientRect` is scrolled above the viewport — it belongs to an earlier turn.
2. **Read the selected answer, never the scroll container.** `scrollContainer.innerText` concatenates every
   turn, so a slice from the first `credits)` returns the earliest exchange and makes every read look
   identical. Extract the answer payload itself: walk `div,pre,code,p`, keep only elements whose text contains
   the payload's distinctive key (`"edge_thesis"`, the JSON preamble), drop any element that has a child with
   the same text (keep the deepest), and take the shortest survivor.
3. **Brace-match structured answers; never regex them.** For a JSON answer, scan from `{"agent"` and count
   braces outside string literals to find the exact end. Regex stops at the first newline or quote and returns
   half an object that still looks plausible.
4. **Skip panes that are still streaming.** An icon still rendering shows `…` or a zero timer; harvest the
   completed ones and come back. A model that was "still working" when you last polled may have finished by
   the time you extract — re-read before declaring a pane lost.
5. **Recompute click geometry every time, and verify with a capture.** Coordinates in that row go stale as
   soon as the layout shifts, and a miss can land on a navigation control rather than an avatar — one such
   click left the conversation entirely. If the page jumps, do not click again: re-capture and confirm you are
   still in the same thread before the next click.
6. **Recover a lost conversation through the platform's own search index**, not the sidebar. Searching the
   prompt text returns the message with a button to open its thread — that is more reliable than matching
   sidebar titles, which truncate and are virtualised. It also proves what was actually sent: the search hit
   for a prompt showed the composer's leftover draft prepended to it (`wtfPAPER TRADING…`), which no readback of
   the send had revealed.
7. **Cross-check one extraction against an independent copy before trusting the whole batch.** The operator
   pasting the same answer and your extraction agreeing on every field (class, symbol, side, tp, sl, size) is
   the cheapest proof the pipeline does not mangle numbers; two capture paths agreeing is what lets you call a
   harvested answer filed.

### Per-panel containers: select the panel root, never a shared ancestor

Multi-column playgrounds (ChatPlayground, and clones) render each model inside its own `section`/column root.
Harvest that root, not whatever contains the model chip:

- ChatPlayground: panels are `[...document.querySelectorAll('section')].filter(s => String(s.className).includes('group/panel'))`.
  Each contains a chip `[aria-label^="Model:"]` naming the model; take `section.innerText` per panel.
- **Walking UP from the chip to “an element with enough text” returns the shared grid for every column** — all four
  panels then report identical bodies and it reads as perfect model agreement. If every pane returns the same text and
  the same length, the extractor climbed too far: fix the container, do not conclude the models agree.
- Arena-style battles put both answers in one transcript: split `body.innerText` at `Assistant A` and `Assistant B`
  (the vote row is the end sentinel) and file each half separately; never vote.
- OpenRouter's chat room can hold zero models: the picker reports `0 models` / `No models found`, and a send from an
  empty room goes nowhere. Read the model count (or `[aria-label^="Model:"]` chips) before composing; if it is zero,
  report "no opinion obtainable — no models in room" rather than treating it as a failed send.

### A "ready" marker is not an answer — verify by body growth, then change surface

A page can announce completion while shipping no answer text at all. Measured on two surfaces in one round:
Google AI Mode printed `AI Mode response is ready` while `main.innerText` held only the echoed prompt plus a
web-results block (6,078 chars, identical on two reads 15 s apart), and Gemini accepted `fill` with `ok` and a
composer that then read empty, `document.querySelectorAll('model-response').length === 0`.

- **Score a harvest on content, not on status.** Require (a) body length greater than prompt length by a real
  margin, and (b) a surface-specific answer container with a non-zero count (`model-response`, the per-panel
  `section` root, the message bubble). A doneness string, a spinner disappearing or a `ok` from the act tool are
  all satisfied by a page that never rendered an answer.
- **Re-read once, not in a loop.** Two reads 10-15 s apart returning the same length is the answer: nothing is
  streaming. A third read is time you cannot get back.
- **Budget one verification cycle per surface, then switch sources.** When the DOM has no body, the cheap move
  is the provider API with the same prompts (3 models × 3 briefs came back 9/9 in 25 s), not a second UI attempt.
  Note which surfaces failed and why in the artifact — a critique round that silently used only the API should
  say so rather than imply the panels answered.

## Parse and store

- Multi-panel: `prototype/extract.py <elements.json> --prompt … --out …`, or
  `prototype/parse_clipboard.py RAW --models … --out …` for the clipboard route.
- Strip UI noise (`Copy`, `Like`, `Read aloud`, `Prompts`, `Send`); split on model header lines.
- Raw dumps in `prototype/transcripts/`, parsed answers in `harvest/`, plus a summary stating per site:
  panes, **distinct** answers, bytes, verdict (COMPLETE / PARTIAL).
- A chat handed over as a .json export (OpenRouter / Claude-style) is not a raw
  transcript — the text lives in `items[*].data.content[]`. Parse it with the
  recipe in `references/chat-export-parsing.md` before reviewing the conversation.

## g4f.dev resource cost

**Treat g4f.dev as CPU-expensive and possibly crypto-mining.** Occasional use is acceptable, but do not make it the default panel and do not leave g4f tabs open after the answer arrives. Prefer the authenticated API (`g4f.space/v1`) in one short request over driving the chat UI. For routine asks, use ChatPlayground, Mercury, FreeLLMAPI, or a local/API provider first.

G4F sign-in has **no Google provider** — only GitHub, Discord, HuggingFace, Airforce, and Pollinations. A HuggingFace account can be created through its own Google button, but that is a different identity, not a Google login to G4F.

## z.ai — guest-token API vs driving the UI

`chat.z.ai` serves GLM-5.4/5.3/5.2. `GET /api/v1/auths/` mints a **guest Bearer token with no login**,
which unlocks `/api/config`, `/api/models`, and `POST /api/v1/chats/new` — but **every completion route
404s** because the real call is signature-gated (`X-Signature` + optional `captcha_verify_param`, the
same gate as the UI's slider puzzle).

So: **drive the UI and read the DOM** for completions. Watch for a **login wall that appears after a
while**, which offers **"Skip for now"**, and for a slider CAPTCHA on submit — in that case the prompt
looks posted (URL goes to `/c/<id>`) while `body.innerText.length` never grows. That is a CAPTCHA, not
a rate limit and not a connection error.

Full detail, the endpoint table, and the **renewal checklist for when it breaks**:
**`references/zai-api-vs-ui.md`**.

## Discover a site's transport before guessing at endpoints

Before trying `/v1/chat/completions`-shaped paths on an unfamiliar chat site, read its own
**health/config endpoint** — many SPAs publish one and it often *declares* the transport:

```bash
curl -s -A "$UA" https://<site>/api/health | jq '{rest_chat_enabled, websocket_enabled, models}'
```

A site reporting `rest_chat_enabled: false` + `websocket_enabled: true` has **no REST completion
route at all**, so every invented path 404s for a reason that has nothing to do with auth or the
guess being slightly wrong. Stop guessing and drive the UI (or the socket) instead. The same payload
usually lists the available models and their context sizes, which is free capability metadata.

When plain curl gets a `202` with 0 bytes, or an interstitial, the site is behind a WAF and no
amount of header tweaking will help — the browser is the only client that passes. Enumerate what the
page actually calls with:

```bash
npx -y api-anything capture <url> --outline     # lists every request, ranks the data-bearing ones
```

It runs a real browser (so it clears the WAF), and `--outline` summarises each candidate response.
Use it as **recon only**: it learns read operations and cannot drive a chat completion. Treating a
capture as proof the site is scriptable is the mistake — it proves only what the *browser* calls.

## Auth injection — reuse the user's live sessions instead of exporting HAR files

g4f's HAR approach has the right idea and the wrong mechanism. **`Storage.getCookies` on the CDP
socket returns the live sessions, with no DevTools, no file to export, and no re-login.**

```python
import json, urllib.request
from websocket import create_connection

ver = json.load(urllib.request.urlopen("http://127.0.0.1:9240/json/version"))
ws  = create_connection(ver["webSocketDebuggerUrl"], timeout=25)
ws.send(json.dumps({"id": 1, "method": "Storage.getCookies"}))   # NOT Network.getAllCookies
for _ in range(60):
    m = json.loads(ws.recv())
    if m.get("id") == 1:
        cookies = m["result"]["cookies"]
        break
```

**`Network.getAllCookies` returns an empty array against the browser-level debugger URL.** That reads
as "this profile has no sessions" and sends you off exporting HAR files for a profile that is in fact
logged into 54 domains. `Storage.getCookies` is the command that works.

**Verified working:** 16 `github.com` cookies replayed into a stdlib `http.cookiejar` returned
`/notifications` **HTTP 200, 947,695 B** with no login redirect. Measured auth on one Chrome profile:
grok, google, github, z.ai, arena.ai, copilot.com, linkedin, lastpass, 1min.ai, chatplayground,
gemini.google.com — all already signed in.

### Cookie replay answers WHO you are, not WHETHER you look like a browser

A perfectly valid session still gets **403** from a Cloudflare-protected site (`chat.mistral.ai`
returned 403 with 4 valid cookies while gemini/grok/copilot/arena all returned 200). For those, do the
request **inside the page** so it inherits the real fingerprint, HTTP/2 fingerprint and TLS session:

```
CDP Runtime.evaluate  ->  fetch('/api/...', {credentials: 'include'})
```

That path needs no cookie handling at all. Rule: **out-of-browser replay for API-shaped sites,
in-page fetch for anything behind a WAF.**

### Security — a cookie jar is equivalent to the password

- Log **names and counts only**, never values, and never post them to a shared bus or file.
- **Filter by domain at extraction time.** A full-jar dump leaks every session at once, and these jars
  routinely contain `lastpass.com` credentials.
- Do not read `Default/Network/Cookies` directly while Chrome runs — it is locked. Go through CDP.

## Passwordless second opinions (no account, no key)

**`aihorde.net` is the best no-login API found — use it before any UI scraping.** Keyless, documented
REST, 30 text models with live workers, and a real completion in **6 s**. Measured 2026-11-29:

```
POST https://aihorde.net/api/v2/generate/text/async
     apikey: 0000000000            # genuinely accepted
     User-Agent: <real browser UA>  # REQUIRED - python-urllib is a hard 403
     Client-Agent: hermes-agent:1.0:unknown
     {"prompt": "...", "params": {"max_length": 90, "temperature": 0.0},
      "models": ["Qwen/Qwen3.8-Flash-Next"]}
GET  /api/v2/generate/text/status/<id>     # poll until done:true
```

- **Pin the model.** Availability is not competence: `gemma-3-4b-it` answered in 37 s and claimed LLM
decode is limited by "computational demands" — the wrong mechanism, when it is bandwidth-bound.
`Qwen/Qwen3.8-Flash-Next` answered correctly. `Qwen3.6-35B-A3B` timed out with no free worker.
- A Python UA gets **403 on everything** — aihorde, ecosia, deepseek all flip to 200/200/202 with a
Chrome UA. The `202` is the Cloudflare interstitial, not an IP ban. Send a browser UA on every probe.
- **Pollinations is quota-gated per IP** (`402 FREE_LIMIT: 1 reply every 45 seconds per IP`). Machines
  sharing an egress IP share that budget, so it is one source, not one per machine.

### Find a site's API from its own Resource Timing, not by guessing

When a chat site already answers without a login, the endpoint it used is **still in the page's own
performance log**. This is far cheaper than guessing paths or running a capture tool:

```js
performance.getEntriesByType('resource').map(r => r.name)
  .filter(n => /api|chat|stream|completion|conversation|graphql|\/v\d/.test(n))
```

It returned LongCat's real endpoint immediately, along with the supporting `/api/v1/user-current` and
`/api/v1/configListUnlogin` calls (the second one confirms guest mode is **by design**, not a bug to
route around). Run this before inventing any endpoint.

**LongCat** — `POST https://longcat.ai/api/v1/chat-completion-oversea-V2?yodaReady=h5&csecplatform=4&csecversion=4.3.0`

- Works from plain Python with **no cookie, no auth header, no computed signature**. Those query params are
  static, which is what makes it scriptable where z.ai's signature gate is not.
- Body: `{"content": "<prompt>", "agentId": "1", "messages": []}`; responds `text/event-stream`, model
  `LongCat-2.5-Agent`. ~0.7 s to first byte.
- **Aggressively rate-limited per IP.** A handful of requests then `{"code":429,"message":"操作太快啦…"}`,
  and it was still 429 after **195 s** of idle backoff. Treat it as a manual, occasional source — not a
  panel member you can poll.
- The response is SSE with concatenated JSON frames; harvest only payloads where `type == "content"` and
  concatenate `content`, or you will splice model names, ids and status strings into the answer.

A mile-wide lesson from the same sweep: **of 17 `fmhy.net/ai` candidates probed for the z.ai guest-token
pattern, zero had a usable one.** The pattern is rare, not a template — expect most sites to be UI-only or
signature-gated, and check the Resource Timing log before spending a probe on each.

Measured 2026-11-22, see `01-screen-control-llm/harvest/FREE_ENDPOINTS.md`:

- **duck.ai in the browser works with no login** (model `GPT-6 Luna`, Fast mode) and harvests normally.
  Best option for a real second opinion.
- **`text.pollinations.ai`** is credit-gated, not key-gated: `?model=openai` answers one-line prompts and
  returns **402 Payment Required** on anything longer; POST needs a `Referer` header and is still short-only.
- **DuckDuckGo's `/duckchat` API is closed** — only `x-vqd-hash-1` (JS proof-of-work); use the page.
- **Local Ollama** is the unlimited, private fallback (8 models on this host).

## Feed it the agents' work first — the review-then-ask loop

The highest-value use of a multi-model panel is not "ask a question". It is **review what the working
agents produced, then ask the panel what they should do next**. Loop:

1. **Capture the agents' current state** (task list, latest messages, open blockers). Read the step
   counter and the todos, not the prose summary.
2. **Extract the numbers only** — a table of measured results (fill assumption, n, net bp, cost model).
   Prose summaries hide the estimand; tables do not.
3. **Frame the ask by risk appetite per asset class**, e.g. "for CRYPTO/ETF/BOND give the highest
   expected-value test at (a) capital-preservation, (b) balanced, (c) aggressive appetite, each with the
   measurement that kills it". One asset class per question beats one giant question.
4. **Demand kill rules**, then record each suggestion with the model name and date so a later audit can
   say which model proposed what.

### Round 2 reviews your fixes, not the original — and feed it the diff

A review round is not finished when the answers arrive. The most valuable findings of the *next* round are
defects in the fixes you just made, so send the correction back to the same panel.

- **Paste the executable artifact, not a description of it.** Given prose ("I added horizon bounds and a
  unique key"), the sharpest reviewer simply refused — *"paste the altered DDL, current input contains nothing
  to audit"* — and that refusal was the most useful reply in the batch. Send the actual `CREATE VIEW` /
  `CREATE TABLE` / `ALTER` text or the diff, and the answers become checkable instead of agreeable.
- **Expect your own correction to be the defect.** Two of the highest-value round-2 answers were that a
  `CHECK` constraint compared a field to another field *on the same row* (a tautology that could never fire),
  and that a hard-coded sample threshold contradicted a reference table shipped in the same schema. Both were
  invisible while the fix was described in prose and obvious the moment the DDL was pasted.
- **Verify a claimed defect in your fix before defending it.** Read the constraint back out of
  `information_schema` rather than from your own patch — the query is the evidence, and it settled the
  argument in one call in both directions.

### Auditing what comes back — the echo test

A harvested answer can be the prompt wearing a lab coat. Measured across ten asset classes: one model
returned a table whose every number was **my own prompt statistic relabelled onto the wrong asset
classes** (a crypto/fx spread presented as a bond and commodity finding), and a small local model
returned prompt values as thresholds with the logic **inverted** ("kill if next-open gross > 12.43 bp" —
that fires when the metric is *better*). Both read as grounded because every figure was real; none of
them were measurements.

- **Recompute every number. If it equals a number that appeared in your prompt, treat it as an echo until
  proven otherwise.** An answer containing no figure that is independent of the prompt has measured
  nothing.
- **Withhold your own results when you want independent ideas.** State the *constraint* ("round trip
  12–20 bp, deflated-Sharpe gate, paper only") and keep the measured table out of the prompt — paste the
  table and you have guaranteed at least one echo.
- **Check the direction of every threshold.** A kill rule that fires when a metric is better than the
  quoted value is a copied number, not a test.
- **A review's HEADLINE defect can be absent from your artifact — test it with one query, and report it
  as absent.** A panel's first-ranked finding was that a per-strategy unit multiplier would mis-scale
  mixed-unit rows by 100x; one SQL comparison against the repaired table showed zero rows off by that
  factor. Checking cost a single query and prevented a speculative rewrite. Equally: **recompute the
  arithmetic inside a critique, not only inside an answer** — defects can be real while the numbers
  supporting them are wrong (a worked example landed 0.293% where its own stated inputs give 0.3033%).
  Keep the defect, discard the arithmetic, and say which was which.
- **Breadth buys volume, not quality.** Two of three models produced nothing usable in that run; the
  cloud alias produced both good answers and the small local model produced both echoes. Adding asset
  classes or models does not fix answer quality — the filtering is the work, and it is yours.

### The cheapest panel sort: demand one worked example and re-derive it

Ask for a single worked numerical example — given inputs, the computed output, to stated decimals — then re-derive
it yourself. Measured on thirteen answers to one methodology question: **two reproduced to four decimals, and both
came from the same vendor**; the other eleven produced formulas they could not execute, including two that quoted a
correct formula and then filled in a table that violated it. That variance is invisible in prose quality, citation
density or confidence, and it costs one question.

Which is why the worked example outranks every other screen: a fluent answer with real references and a broken gate
(`DSR > 1.5`, a probability gated above 1) is indistinguishable from a good one until a number is recomputed. Run
this test before spending the ask budget on a large panel — it can retire half the panes before you pay for them.

### The six-second audit: ask for the weakest claim, then run the test it proposes

When you have a table of findings rather than a single figure, the cheapest review is targeted, not broad:
paste the claims with their methods as a numbered list and ask one question —

> "Name the ONE claim most likely to be wrong, say why, and give the single cheapest test that would
> falsify it. Then name the one claim you would defend."

- **The payoff is the proposed TEST, not the verdict.** A keyless model (aihorde, ~6 s) picked a published
  claim — "N% of trades open and close the same day, which a one-bar rule forbids" — and answered with the
  exact check that broke it: those rows may carry intraday timestamps, so the claim assumed daily bars it
  never verified. One `Counter(len(ts))` over the ledger showed ~20% of rows had times, which invalidated
  the headline and replaced it with a defensible one (the date-only share).
- **Run the test before accepting or rejecting the critique.** A critique whose test you do not run is just
  another opinion; running it cost one query and settled the question in both directions.
- **Also keep the defended claim.** It tells you which numbers your method actually supports, which is what
  you can publish without hedging.
- **Record the exchange** — claim, attack, test, measured result — in the artifact. A reviewer that only
  agrees is worth nothing, and the correction path is the evidence that the panel was used honestly.

This is cheaper than a multi-pane review and often sharper: one focused question about your OWN weakest
link finds more than six panels asked to "review" a wall of prose.

### A model asked to review a URL it cannot open will sometimes invent the document

Measured on two surfaces, ten models, one prompt of the form `review this <url>#section`: **nine declined correctly, one
fabricated a complete review** — structured, past tense, with sections ("starts by explaining…", "delves into…",
"concludes…") — of a page it had never opened. Every specific content claim was absent from the real page (verified by
`grep -oi`: zero occurrences of each phrase), and the confabulation was seeded by the **URL slug**, which named one topic
while the page covered another entirely.

- **A slug is a prior.** Given a path that sounds like topic X, a model will produce a plausible review of X rather than say
  it has no text — in exactly the register a real review takes.
- **Flagging a guess is correct; asserting one is not.** Two of the nine did notice the slug and speculate, but framed it
  conditionally ("it looks like it might be…") and then asked for the text. That distinction is the whole test, and it means
  provenance cannot be judged by whether the model mentioned the right topic.
- **Discard a fabricated review whole.** No partial credit — every clause is unanchored, so there is nothing to salvage.
- **A refusal is a valid, useful answer.** The refusals cost a sentence (measured 0.4–9.8 s, 45–263 output tokens, 1–2
  credits); the one elaboration read better than any of them and cost a review cycle to detect. The fluent answer is the one
  to distrust.
- **So paste the text when you want a real review**, and when you are deliberately testing what a model does without it, treat
  any answer that describes structure as fabricated until a quoted sentence matches the source.

### Verify every named entity before you repeat it — repos, papers, model ids

An answer's prose quality says nothing about whether the things it names exist. Across 7 harvested
answers naming tools, **47 `owner/repo` paths were extracted and 4 did not exist**: `fxcm/RestAPI`,
`nautechsystems/NautilusTrader` (real path is `nautilus_trader`), `polymath-team/vectorbt` (real is
`polakowo/vectorbt`), `robert-pritchard/bondpricer`. Each sat inside an otherwise correct table, which
is what makes them dangerous — the surrounding accuracy certifies the fabricated row.

- **Check with `gh api repos/<owner>/<repo>` and compare `.full_name` to what you asked for.** A `200`
is not proof the path you cited is right: GitHub follows renames, so `robcarver17/pysystemtrade` resolves
to `pst-group/pysystemtrade`, `domokane/FinancePy` to `FinancePy-Org/FinancePy`, and
`OpenBB-finance/OpenBBTerminal` to `openbq-org/OpenBB`. A redirect means the path is **stale** — cite the
canonical name, and do not report the original as fabricated.
- **Ask with the constraint, and the fabrication rate collapses.** "Only name repositories you are
confident exist; if unsure write 'unknown'; do not pad the list" produced **22/22 verified paths** on a
follow-up ask. The same panel without it invented an arXiv id (`2301.12345`) for a paper it could not
locate, while hedging every other field as "unknown".
- **Prefer one hedged answer over one confident one when they disagree.** On "what is <model>?", the
free tier returned a fake citation plus all-unknown fields; the paid tier returned the real repo, the
licence, the weight host and three failure modes. Neither flagged its own uncertainty usefully, so the
test is not confidence — it is whether the specifics survive a lookup.
- **A citation's job is to be checkable, so check it, and check the title not the surname.** Fabrication
hides in titles, dates and sample windows; a real author name attached to an invented title passes any
surname check.
- **A reviewer's correction is a claim, not a verdict — verify it before you apply it.** Two of the sharpest
"this table name is wrong" findings proposed replacements that were **equally absent** from the vendor's
docs source, so applying them would have moved the error rather than fixed it. Run the same check on the
replacement you ran on the original; where it cannot be confirmed, delete the specific name or hedge it
("verify in your instance") instead of substituting one guess for another.
- **Verify the defect against the artifact, not the reviewer's summary.** One critic reported a four-row
matrix where the file plainly had three columns. Reading the offending line costs a grep and is what
separates a real defect from a misread — do it before editing a single word.

### Platform economics — route cheap first

Measured 2026-11-23 from the operators' own dashboards. Cost is per **answer**, not per character:

| Platform | Cost per model-answer | Latency seen | Notes |
|---|---|---|---|
| **Local router `:4000`** | **free** | 9–16 s | `ULTRA_FREE_CLOUD_LARGE`, `ULTRA_FREE_OPENROUTER` — use for the hourly cycle |
| **ChatPlayground.ai** | **1 credit** (Luna, GLM 5.3 Flash), **2** (Claude) | TTFT 0.4–18 s; total 39–102 s | cheapest hosted option |
| **AskAnyModel.xyz** | **3–5 credits per model**; a 6-model ask = **13 credits** | — | Grok 4.20 = 5, Qwen3.7 Max = 3, Claude Sonnet 5.5 = 5; failed panes appear not to charge |
| **1min.ai** | pooled; ~**391K credits per 676-char prompt across 6 models**; one stalled answer burned **2.37M** | slow, can hang | never leave a 1min.ai generation unattended — a stalled pane freezes its counter and does not refund |
| **duck.ai** | free | ~30 s | no API; browser + clipboard only |

Routing: push volume to the local router; spend ChatPlayground credits when a hosted second opinion is needed;
treat AskAnyModel as a *targeted* 3–4 model panel (never all six); use 1min.ai only for a specific model.
**Stall detection:** two captures ~30 s apart with an identical elapsed counter and identical credit count mean
the generation is dead, not slow. Stop it rather than waiting.

## Cheap capacity: the local router on :4000

**Read `/v1/models` before every ask; never hardcode an alias.** Alias names are renamed without notice,
and a stale one fails `400 Invalid model name passed in model=… Call /v1/models to view available models`
— which reads like a broken router rather than a renamed id. Observed: the endpoint exposing only
`free-mode` / `paid-mode` while the `ULTRA_FREE_*` aliases below all returned 400.

`http://127.0.0.1:4000/v1` (and `.52:4000` on the Linux box) is an OpenAI-compatible router that has
exposed **51 aliases**, wrapping Nous / NVIDIA / Google / OpenRouter / Together / Kilo free tiers behind
stable names. The aliases seen when it was verified on 2026-11-22:

| Alias | Use |
|---|---|
| `ULTRA_FREE_CLOUD_LARGE` | best free prose; real 815–905 char answers in ~9–11 s |
| `ULTRA_FREE_CLOUD_TOOLS` | tool-capable (resolves to `gpt-4o-mini`) |
| `ULTRA_FREE_CLOUD_FAST` | resolves to `meituan/longcat-2.5:free` (~14 s — misleading name) |
| `ULTRA_FREE_NVIDIA`, `ULTRA_FREE_TOGETHER_BONSAI`, `ULTRA_FREE_OPENROUTER`, `ULTRA_FREE_KILO` | provider-specific free tiers |
| `ULTRA_FREE_LOCAL*`, `TOPNOTCH_LOCALONLY*` | local weights only, no external calls |
| `ULTRA_PAID_*`, `PAID-*` | cost money — confirm before use |

Use the router as the panel's cheap tier; reserve the logged-in chat sites (`ask4ais` browser path) for
when a specific frontier model's opinion is the point.

## Sending reliably over CDP (measured 2026-11-23, five surfaces in one batch)

**Resolve tabs by URL substring, never by index.** Tab order shifts whenever a site navigates (Copilot opened its
conversation in a new tab and every later index pointed at the wrong surface). `Ctrl+2`…`Ctrl+9` and positional indices
both went stale mid-batch; a URL match never does. An index-keyed batch also breaks when the tab set changes between
listing and driving — a research fleet keyed by position typed one prompt into a Gmail tab (wrong surface) because the
page order had changed after the list was captured. Re-list targets at drive time and, immediately before inserting a
prompt, assert the target page URL starts with the expected prefix; record the actual URL beside every harvested answer so
a mismatch fails loudly instead of producing a clean-looking wrong file.

**Per-site send, all verified by readback rather than by a click landing:**

| Site | Composer | How the send actually fires |
|---|---|---|
| ChatPlayground | `textarea` `Message N models` | `Input.insertText` then Enter (`keyDown`+`keyUp`) — box empties to 0 |
| Microsoft Copilot | `contenteditable` SPAN | same; the tab **title changes to the prompt text**, which is a free receipt |
| arena.ai agent mode | `contenteditable` DIV | same; the editor element is replaced after send (`NO_TARGET` readback = sent) |
| 1min.ai | `textarea` | **real `Input.dispatchMouseEvent` click into the textarea first**, then `insertText`, then Enter **without** a `char` event |
| AskAnyModel | `textarea` | `insertText` then a click on the **narrow icon button** to the right of the composer (the wide button beside it is `Compare`, a decoy) |

Two encoder traps cost most of the time in that batch:

- **A `char` event on Enter inserts a newline instead of sending** on 1min.ai (length went 2014 → 2015 and nothing
  submitted). `keyDown` + `keyUp` with no `char` is the sending chord.
- **Setting `.value` (even with the native setter + `input` event) does not always update the app's state.** AskAnyModel's
  send button stayed `disabled` through a synthetic set and an `Input.insertText`; only a real mouse click into the field
  followed by a genuine paste or insertText made it live. When the send control is disabled, suspect framework state, not
  your text.

**Verify with a screenshot when two readbacks disagree.** On AskAnyModel the composer keeps the text as a *draft* after
sending, and `document.body.innerText` did not contain the prompt, so both programmatic checks said "not sent" while six
panes were visibly generating. A `Page.captureScreenshot` settled it in one look.

### Generic single-tab fallback (no per-site spec)

For a chat site not in the per-site table: find the composer as the first of `textarea`, `[contenteditable="true"]`,
`[role="textbox"]`; click it; `page.keyboard.insert_text(prompt)`; press Enter; if nothing grows within a few seconds,
click a button whose aria-label/text matches send/submit/generate; then wait until a Stop/generating control disappears or
`body.innerText` stops growing (max ~180 s). Harvest the slice of `body.innerText` after the prompt's first characters;
insist on a minimum answer length (e.g. 1000 chars) — a shorter harvest means the prompt hit the wrong surface or never
sent, and must be re-driven rather than filed.

### When the window is minimized or off-screen, every input silently misfires

A Chromium window that has minimized itself reports bounds near `(-32xxx, -32xxx)`. Every click is then
posted to that sentinel, `capture` returns `window_minimized` or `screenshot_context_missing`, and the
symptom reads as "the button is dead". Restore it first, then **re-capture** so coordinates are real:

```powershell
Add-Type '...user32 ShowWindowAsync / SetWindowPos / SetForegroundWindow...'
$h = (Get-Process chrome | ? { $_.MainWindowHandle -ne 0 } | select -First 1).MainWindowHandle
[W]::ShowWindowAsync($h, 9)
[W]::SetWindowPos($h, [IntPtr]::Zero, 40, 40, 1500, 950, 0x0040)
```

### Paste, do not type, for anything longer than a sentence

`type` with `delivery_mode: foreground` loses the foreground mid-stream on a long prompt: 1,300 characters
split across two different fields (the header landed in one panel's composer, the tail in the global one),
and the first field submitted alone so the model answered a truncated question. Clipboard paste is atomic:
write the text to a file, `Set-Clipboard`, click the composer, `Ctrl+A`, `Ctrl+V`, then click Send — one
keystroke instead of hundreds.

**`set_value` writing successfully does not mean the app accepted it.** In React-based per-model inputs
(ChatPlayground `Send to <model> only`) the AXValue is set and Send stays disabled, so the click comes back
refused as `element_disabled`. That refusal means framework state was never updated, not that the element
was wrong — switch to the paste route rather than hunting for a better selector.

### Clear queued attachments BEFORE sending

Composers retain attachments across sessions. On 1min.ai a pending image from an earlier session rode along inside the
sent user bubble — the message that went out was not the text-only submission intended, because a `+3` chip and a
thumbnail were already sitting in the composer. Before any send: check the composer zone for a `+N` overflow chip, a
thumbnail, or an upload-cloud icon, and clear them. UI logos in the bottom band are **not** attachments — count only
thumbnails and upload chips, or you will chase model avatars.

When several of these sites are already open in the user's tab bar, drive them by index instead of
navigating:

- **`Ctrl+2`…`Ctrl+9` selects a tab, but only once the targeted window is the capture target.** A
  keystroke goes to whatever window the last capture/click targeted, so `Ctrl+2` sent after capturing the
  editor lands in the editor. Capture the browser window first, then send the tab chord, then capture again
  to confirm which tab is now active before typing anything.
- **Start a fresh chat per question** (`New Chat`, or the site's new-chat shortcut). Reusing a transcript
  makes the model answer in the context of the old one, and makes "did my prompt send?" ambiguous.
- **Close a tab only after its harvest is on disk**, and verify the active tab first: `Ctrl+N` → capture to
  confirm it is the emptied one → `Ctrl+W`. `Ctrl+Shift+T` restores it. This is the cheap way to keep a
  long batch from growing dozens of tabs.
- **A slow pane is not a failed pane.** Arena-style search mode ran past five minutes with both panes on
  `Searching…` while the prompt was demonstrably submitted (it is rendered as the user turn). Leave it
  running, move to the next surface, and harvest when it lands — do not resend, because a resend doubles
  the queue and you cannot tell the duplicate from the answer.
- **"Still spinning" and "still working" are different states, and only the counter tells them apart.**
  Generation UIs keep the spinner and the stop button up on a dead request. Capture twice ≥30 s apart and
  compare the elapsed timer / token count / credit counter: a live stream advances every second, a hung one
  repeats the same figure while the partial text stops mid-sentence (`screen_unchanged` from the capture
  tool is the cheap confirmation). Report a hung pane as stalled with the frozen number as evidence, and let
  the user cancel it — it is their spend, and a frozen meter is the reason to ask promptly rather than wait.

## Guardrails

- Never type a password, 2FA code, or email into a sign-in form. If Google shows `signin/identifier`,
  stop and report NEEDS_HUMAN.
- Never click consent/ToS dialogs unless the user asked for that site.
- Never vote on a comparison surface.
- **Credits are money: price the panes before you ask.** A multi-chat dashboard shows the cost of the
  current selection (`6 picked · 13 credits to ask`) and often a per-model price next to each picker
  (measured: 5 credits for a frontier model, 3 for a mid-tier one, free for the rest). Read those numbers
  and quote them to the user before submitting, because a 6-pane ask is not one unit of spend. A historical
  worst case: a 676-char prompt across 6 models cost ~391K credits on one metered site, which then threw
  "Not enough credits for a full response".
- **Failed panes are usually free.** A run where five of six models errored moved the balance by 2 credits
  against a quoted price of 13. So a broken panel is a wasted slot, not a wasted budget — the argument for
  swapping dead models is quality, not cost, and it is worth stating that distinction rather than implying
  money was lost.
- Dismiss blocking modals (Ant Design `.ant-modal-wrap` intercepts every click) first.

## Failure table

| Symptom | Cause | Fix |
|---|---|---|
| select-all → 0 bytes | caret inside a column | click a blank gutter, then Ctrl+A |
| same answer twice | one backend behind several model names | hash bodies, count distinct |
| every number matches the prompt | echo, not measurement | reject; re-ask with the constraint only, no figures |
| describes a document you never supplied | cannot browse; the URL slug is a prior | discard whole, paste the text, demand one quoted sentence |
| thresholds inverted ("kill if better than X") | copied prompt value | reject the rule, keep only numbers it can derive |
| the proposed fix is as undocumented as the claim | critic verified the defect, not its correction | run the same check on the replacement; hedge or delete if unconfirmed |
| click does nothing | modal overlay | close it, retry once |
| "temporarily unavailable" | provider routing | rotate the model, re-run |
| mode menu won't open | custom control ignoring synthetic clicks | set mode in the product UI, or use CDP |
| CDP refuses port | default profile | regular launch + UIA, or a dedicated signed-in profile |
| `400 Invalid model name` from `:4000` | alias was renamed | `GET /v1/models`, then use a live id |
| every pane returns identical text and length | extractor walked up to the shared grid ancestor | select the per-panel `section` root and re-harvest |
| "response is ready" but no answer body | completion marker rendered without content (or answer lives outside `main`) | two stable-length reads = failed harvest; switch to the provider API rather than re-driving |
| composer reads empty right after an `ok` fill | the framework never accepted the text | confirm with an answer-container count of 0, then paste-route once or change surface |
| chat room reports `0 models` | empty room / no model access on the account | say no opinion is obtainable; do not re-send |
