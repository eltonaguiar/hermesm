---
name: vscode-panel-cdp-control
description: Drive VS Code AI panels (Kilo/Zoo/Copilot) over CDP.
version: 1.1.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [vscode, cdp, browser-automation, agents, panels]
    category: autonomous-ai-agents
    related_skills: [agent-session-supervision, computer-use]
---

# Controlling VS Code AI chat panels over CDP

Type into and submit messages to Kilo Code, Zoo Code and GitHub Copilot panels in a live
VS Code window — no mouse, no keyboard, no accessibility layer.

## When to Use

- Any request to nudge, engage, read or "keep going" a Kilo / Zoo / Copilot panel inside VS Code.
- Reading a panel's conversation or status without touching the user's screen or stealing focus.
- Verifying what an agent panel claims it did, when the claim must be checked against ground truth.

Use `computer_use` screen clicks only when this recipe has been tried and the panel shape has changed.
A re-runnable driver lives in `scripts/panel_ctl.py` — prefer it over re-typing CDP boilerplate. If a panel target disappears or the keeper sees a stale `busy=true`, use `references/panel-recovery.md`.

**Reading, exporting or sharing a panel's conversation history is a different job from driving it.** The
stores are split across two machines (local UI, remote extension host) and are far too large and too full
of credentials to hand around raw. Paths per agent, the JSONL/`kind 0` format, and the digest recipe that
makes cross-agent sharing workable: `references/agent-chat-log-locations.md`.

## Launch (the only way that works on Windows)

Two independent blockers must both be cleared.

### 1. Clean PATH, or Remote-SSH dies with `spawn EPERM`

Hermes's bundled `ssh.exe` lives inside a WindowsApps package and shadows the real one:

```
where ssh →
  C:\Program Files\WindowsApps\...HermesAgent...\git-2.56.1+1-win32-x64\usr\bin\ssh.exe   ← first, refused by Windows
  C:\Windows\System32\OpenSSH\ssh.exe                                                      ← wanted
```

Launch from a script file, not an inline `cmd /c` (nested quoting mangles the folder-uri and produces
`Windows cannot find '\\'`). A per-process `PATH` set is **not** enough — `ssh` still resolved to the
packaged one. The durable fix is the VS Code setting:

```json
"remote.SSH.path": "C:\\Windows\\System32\\OpenSSH\\ssh.exe"
```

### 2. Chromium rejects every Origin header

CDP websocket connects return **403** unless `--remote-allow-origins=*` is passed. Better: connect with
`suppress_origin=True` and no relaunch is needed.

```python
ws = websocket.create_connection(url, timeout=25, suppress_origin=True)
```

### Launch command

```python
code --remote-debugging-port=9333 --folder-uri "vscode-remote://ssh-remote+<host>/<path>"
```

Do not use port 9222 — it is commonly already held by Chrome. Port 9333 avoids the collision.
`--remote-debugging-port` is not in the CLI's known-options list but is forwarded to Electron, where the
listener actually lives. Verify with `/json/version` returning `Chrome/<ver> ... Electron/...`.

### After a reboot: relaunch by EXACT-CASE SSH alias, or it hangs on "Select the platform"

A reboot leaves no CDP listener and no `Code.exe`. Launching `Code.exe --remote-debugging-port=9333`
with **no folder-uri** reopens the last window — usually a `vscode-remote` folder. If that workspace's
host alias is not an exact-case key in `remote.SSH.remotePlatform`, VS Code shows *"Select the platform
of the remote host"*; picking Linux then hangs on `Resolving SSH remote authority` and errors.

Measured trap: the workspace URI was `ssh-remote+eltonsgx10` (all-lowercase) while both the SSH config
(`Host eltonsGX10`) and the `remotePlatform` map only had the mixed-case `eltonsGX10`. SSH host patterns
are case-sensitive, so `ssh eltonsgx10` returned *"Could not resolve hostname eltonsgx10"* — that, not the
network, is the real cause of the hang.

Fix, in order:
1. Append the **exact-case** host to `~/.ssh/config` (after the `Include` line) with the real
   HostName/User/IdentityFile the working host already uses. Confirm `ssh <alias> hostname` succeeds.
2. Add the same exact-case key to `remote.SSH.remotePlatform` in `...\Code\User\settings.json`.
3. Recover the exact workspace URI (not just the authority): `openedPathsList` is often empty, so grep the
   raw `...\Code\User\globalStorage\storage.json` for `ssh-remote%2B<alias>` — the folder path rides in the
   same string (`vscode-remote://ssh-remote%2Beltonsgx10/home/<user>/<repo>`). Never guess the path.
4. Launch from a **.ps1 file** (never inline — the URI contains `+` and `/`):
   `Start-Process 'C:\Program Files\Microsoft VS Code\Code.exe' -ArgumentList '--remote-debugging-port=9333','--folder-uri',$uri`
5. Wait ~40-60 s: webviews reappear only after the remote extension host connects. A panel can read
   `missing: ['kilo']` for the first 30-40 s and then appear — retry before declaring it absent.

### Relaunching Chrome so `--remote-debugging-port` actually binds

If a Chrome for the target profile is already running, a new `chrome.exe --remote-debugging-port=9222` is
**forwarded to the existing instance and the flag is ignored** — the port never binds, yet the flag appears
in the child command lines (so a `Get-CimInstance` cmdline grep lies). Symptom: `--remote-debugging-port=9222`
visible in process cmdlines but `/json/version` refused.

Fix: stop that profile's Chrome first, then start one process with **both** flags and verify:
`Get-Process chrome | Stop-Process -Force` →
`Start-Process chrome.exe -ArgumentList '--remote-debugging-port=9222',("--user-data-dir=" + $profile)` →
`Invoke-WebRequest http://127.0.0.1:9222/json/version` must return `Chrome/<ver>`. Point `--user-data-dir`
at the Hermes browser-profile (`...\hermes\browser-profile\chrome`) to keep logins, not a fresh dir.

A gate (`Run`/`Deny` above the composer) is often what "idle but not working" really means: the panel
accepts typed text into its composer and then executes nothing, because a queued message cannot run while
the gate is up. Detect the gate before concluding a panel is idle.

## Before anything: confirm the running window has CDP at all

A VS Code that is plainly running may have **no debug port**, and every `/json/version` probe then fails —
which reads as "CDP is broken" rather than "this instance was never launched with the flag". The flag is
only honoured at process start; adding it to an already-running main process does nothing.

Diagnose from the command line, not from the failed probe:

```bash
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='Code.exe'\" | Select-Object ProcessId,CommandLine | Format-List | Out-String -Width 400"
```

Three lookalikes that are NOT the Chromium debug port:

| what you see | what it actually is |
|---|---|
| `--experimental-network-inspection --inspect-port=0` | the **Node** inspector (extension host), not Chromium CDP — `/json/version` never answers on it |
| one Code.exe listening on 80, 3306, 4000–4003, 5173, … | **Remote-SSH port forwarding**, not CDP |
| port accepts TCP but returns `404` on `/json/version` | something else holds the port (commonly Chrome) |

Only a main-process `--remote-debugging-port=<n>` yields a `/json/version` body containing
`Chrome/<ver> … Electron/<ver>`. If no process carries it, the window must be **cold-started** — and that
terminates whatever agent session is running inside it, so it is the user's decision, not a default.

**`taskkill` / `tasklist` flags are mangled by the bash shell here.** `taskkill //IM Code.exe //F` returns
`ERROR: Invalid argument/option - '//IM'` and silently kills nothing; `tasklist //FI ...` returns empty and
reads as "VS Code is not running". Use PowerShell instead:

```bash
powershell -NoProfile -Command "Get-Process Code | Stop-Process -Force"
powershell -NoProfile -Command "(Get-Process Code -ErrorAction SilentlyContinue).Count"
```

## Three layers, three techniques

Enumerate with `http://127.0.0.1:9333/json/list`. Note what is NOT there:

| Panel | Layer | Reach it via |
|---|---|---|
| Kilo Code | webview iframe | its own `iframe` target → `contentDocument` |
| Zoo Code | webview iframe | its own `iframe` target → `contentDocument` |
| **GitHub Copilot** | **native workbench DOM** | the `page` target — never an iframe |

**Copilot Chat is native DOM rendered by Monaco.** It does not appear in `/json/list` as an iframe at
all. Concluding "the Copilot panel isn't open" because no webview target exists is a false negative —
check `document.body.innerText` on the `page` target first.

## Identify which webview is which

Never assume target order, and **never identify by the model name in the footer**. Model strings change
mid-session (a panel's footer moved from `subq-savant-1.4` to `deepseek-flash`), at which point two
different panels answer to the same identity, one of them is never nudged, and the bug looks like the
agent ignoring you.

Use the extension's own boot globals, which are stable — they live in `<script>` text, not text nodes:

```js
const d = document.querySelector('iframe').contentDocument;
let txt = '';
const w = d.createTreeWalker(d.body || d, NodeFilter.SHOW_TEXT);
while (w.nextNode()) txt += (w.currentNode.nodeValue || '');
for (const s of d.querySelectorAll('script')) txt += (s.textContent || '');
/kilocode\.kilo-code|KILO_TOP_BAR/i.test(txt) ? 'kilo' : 'zoo'
```

If you keep a URL→name map instead, rebuild it every run: webview URLs are regenerated when the window
reloads (`vscode-webview://<id>`), so a remembered id goes stale after any restart.

## Webview panels (Kilo / Zoo)

Attach to the iframe target; the extension UI is one nested frame deeper, so descend:

```js
const d = document.querySelector('iframe').contentDocument;   // inside the webview target
// Kilo's composer is a plain textarea with a stable class — select it, not "the first textarea":
const ta = [...d.querySelectorAll('textarea.prompt-input')].filter(e => e.offsetWidth || e.offsetHeight)[0];
const setter = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, 'value').set;
setter.call(ta, text);                    // plain ta.value = ... is ignored by React
ta.dispatchEvent(new Event('input', {bubbles:true}));
ta.focus();
```

Send with a real key event:

```python
cdp(ws, "Input.dispatchKeyEvent", type="keyDown", windowsVirtualKeyCode=13,
    nativeVirtualKeyCode=13, key="Enter", code="Enter", text="\r", unmodifiedText="\r")
cdp(ws, "Input.dispatchKeyEvent", type="keyUp", windowsVirtualKeyCode=13, key="Enter", code="Enter")
```

## Copilot panel (native DOM)

### The click must land on the `.ime-text-area` rect

In VS Code 1.144 the composer's `textarea.ime-text-area` is **`readOnly: true`**. `Input.insertText`
against it returns no error and changes nothing, so a send looks successful while the composer stays
empty (four consecutive silent failures). The real editable is `DIV.native-edit-context`:

```js
const surf=[...document.querySelectorAll('[class*="chat-input-surface"]')].filter(e=>e.clientHeight>40)[0];
const ed=surf.querySelector('.native-edit-context');
ed.scrollIntoView({block:'center'});   // it can sit at negative y; an off-screen click misses
const r=ed.getBoundingClientRect();    // click the centre of THIS
```

Confirm focus before inserting: `surf.contains(document.activeElement)` must be `true`.

**But do not ABORT on that check alone.** On one build the focus probe returned `false` after a
`Input.dispatchMouseEvent` click, the script bailed out, and the task had in fact already been delivered
and was executing — the authoritative signal is the **transcript** (your text present as a user turn), not
`activeElement`. Treat `activeElement` as a hint: if it reads false, still verify against the transcript
before retrying or declaring failure, and never send twice on a false negative.

Also select the editor by **width**, not by `querySelector` order: a zero-width `.native-edit-context`
sits at the top of the pane (`w:0, y:44`) and `querySelector` returns it first, so a click at its centre
lands nowhere and the real composer never arms. Filter it out:

```js
[...document.querySelectorAll('.native-edit-context')].filter(e => e.getBoundingClientRect().width > 100)[0]
```

### `isContentEditable` is false on the EditContext composer

After a VS Code restart/update, `DIV.native-edit-context[role="textbox"]` can report
`isContentEditable === false` even though it is the live composer (VS Code uses the EditContext API,
not a contenteditable leaf). If the guard requires `isContentEditable`, `copilot_page()` returns
`None` and every send prints **"no page contains the bottom Chat Input (Agent)"** while the box is
plainly present at `x=1250 y=903 w=640 h=20`.

The durable qualification is `role="textbox"` + aria starts with `Chat Input (Agent)` + bottom-most
geometry (`r.bottom > vh * 0.55`, sorted by descending y). Keep the pre-Enter identity re-check; drop
the `isContentEditable` requirement, or accept `contenteditable="true"` / `role="textbox"` as
editable. Measured 2026-12-01: one Chat Input, editable false, role textbox, send via clipboard+Enter
worked first try after relaxing the check.

### Select the BOTTOM composer by aria-label, and refuse if it is not bottom-half

The class route (`[class*="chat-input-surface"]` then its first `.native-edit-context`) can resolve to a
different editable than the chat composer. On one build it put text into a top editor instead of the chat,
and VS Code then prompted **"Do you want to discard changes?"** — the tell that a file editor was edited,
not the chat. Select the composer by its own accessibility label and prove it is the bottom box before any
keystroke:

```js
const el = [...document.querySelectorAll('.native-edit-context[role="textbox"]')]
  .find(e => (e.getAttribute('aria-label') || '').startsWith('Chat Input'));   // "Chat Input (Agent), ..."
const r = el.getBoundingClientRect();
if (r.y <= innerHeight * 0.5) throw new Error('Chat Input is not in the bottom half');   // refuse
```

Then click `r`'s centre, read `document.activeElement`, and **abort unless it is that element or inside it**.
Only after that proof may you send `Ctrl+A`/`Delete`. Clearing without the focus check is what edits whichever
editor happened to hold focus.

**Guard on a non-empty composer.** Read the composer's own `innerText` first; if it holds text that is not
exactly your message, refuse to send (a distinct "draft present" status) instead of clearing it. The draft
is the user's, and a dry-run that types leaves one behind which the next tick then mistakes for the human's.

**The helper/placeholder text is not the target.** Strings like "Describe what to build" are placeholder
overlays; locate the textbox element itself (role `textbox` + aria `Chat Input`), never the helper text node.

Symptom that identifies this bug exactly: the rect is stable and clickable, the click lands, and
`insertText` still leaves the composer empty every time. Do not retry the selector — inspect
`readOnly` on the textarea first.

```python
surf = first([class*="chat-input-surface"], clientHeight>40)
ta   = surf.querySelector('textarea.ime-text-area')
rc   = ta.getBoundingClientRect()          # e.g. x=1260 w=147 → centre 1334
click(rc.x+rc.w/2, rc.y+rc.h/2)            # then, and only then:
Input.insertText(text)
```

Send button: **search the whole document, never the composer subtree.** Measured on a build where
`document.querySelectorAll('.chat-editor-container button, [role=button]')` returned an **empty list**
(and the container reported no `[contenteditable]` child and a 0-length textarea), the only live send
control sat *outside* it:

```html
<li class="action-item menu-entry chat-submit-button">        <!-- 22x22, clickable -->
  <a  class="action-label codicon codicon-arrow-up-codicon"
      aria-label="Send [Alt] Send to New Chat (C...)">
```

```js
// scan every element; the control is not inside the composer
for (const el of document.querySelectorAll('*')) {
  const cls = (el.className && el.className.baseVal !== undefined ? el.className.baseVal : el.className) || '';
  const lbl = el.getAttribute('aria-label') || '', ttl = el.title || '';
  if (!/send|submit|arrow-up|paper-plane/.test((cls + ' ' + lbl + ' ' + ttl).toLowerCase())) continue;
  const r = el.getBoundingClientRect();
  if (r.width > 0 && r.height > 0 && r.width < 160 && !el.disabled) return {x: r.x + r.width/2, y: r.y + r.height/2};
}
```

Match on `arrow-up` as well as the word "send" — the class is `codicon-arrow-up-codicon`, so a
send-only regex misses it. Clicking the wrapper `li` works; clicking the `a` works too.

Two consequences, both measured on the same panel:

- **`Enter` is not a submit here.** `Input.dispatchKeyEvent` Enter (keyDown + keyUp, VK13) with `text:
  "\r"` and without it, in one- and three-event forms, left the text staged and the panel `idle`,
  repeatedly, with `send_disabled` reading `false` and then `null`. Once `Input.insertText` has landed
  the text, the **click** is the submit; stop probing keyboard paths.
- **A staged composer is the failure mode, not a failed paste.** When a user says "your message is in
  Copilot's chat but you didn't submit", that is exactly this state: the insert worked, the submit never
  fired. Go straight to the whole-document send-element click — do **not** re-paste, which duplicates
  the task.

A related scope error shows up in state probes: reading `buttons` from inside `.chat-editor-container`
returns `[]` even while a perfectly live send control exists, which reads as "this panel cannot be
submitted". Query the document, then filter by rect size.

### Scroll the composer into view before measuring it

The chat pane scrolls, so the composer's rect is often **above the viewport** — measured `y = -315` on a
panel whose composer was working fine. A click at a negative y lands outside the panel and `insertText`
then does nothing, which reads exactly like "the panel rejects input".

Always bring it into view *through the element* and re-read the rect afterwards:

```js
const ta = [...document.querySelectorAll('textarea.ime-text-area')]
    .find(t => t.getBoundingClientRect().x > 1000);   // right-hand pane, not the Output log
if (!ta) throw new Error('no chat textarea');
ta.scrollIntoView({block: 'center'});
const r = ta.getBoundingClientRect();                 // now y is positive
return {x: Math.round(r.x + r.width/2), y: Math.round(r.y + r.height/2)};
```

Then click that rect and `Input.insertText`. JS `.focus()` + `.click()` alone does **not** satisfy Monaco —
the trusted mouse event is what arms the editor.

## Monaco returns NBSP, not spaces

**Monaco's `innerText` renders every space as `\u00a0`.** Any `includes('some text with spaces')`
check is therefore *always false* — even though the text is sitting in the composer. Normalize first:

```js
const txt = (lines.innerText || '').replace(/\u00a0/g, ' ');
```

A `landed: false` result means **re-read and normalize**, not "the insert failed". Single-token markers
with no spaces match by luck, which is why token-only tests hide this bug. Do not abort a send on the
first negative — confirm with a normalized re-read and check the send button's `disabled` class.

## Reading panel state (idle vs working)

**`panel_ctl state` needs `thinking`, not `busy`.** A finished turn can still print
`thinking=False busy=true`; `busy` is a panel/composer flag, and treating it as work makes
a keeper skip every idle tick. Parse `thinking` first; treat `thinking=false` as idle unless
a real gate or human draft is visible. If the panel target itself is missing, see
`references/panel-recovery.md` before declaring the agent dead.

Never decide "idle" from a keyword match. `working` false-positives on ordinary text — git's own
`working tree clean` / `working copy` output matches `/working/` and a busy regex reads that as a live
run. Use explicit affordances instead:

| Signal | Means |
|---|---|
| `Thinking` in the transcript | actively running |
| `Cancel (Alt+Backspace)` control present | actively executing a command |
| `1 background command running` | work in flight |
| `Task Completed` + `Start New Task` button | idle, waiting for input |
| composer contains text | an **unsent human draft** |

Webview tails are mostly whitespace from empty text nodes. Filter them before reading:

```js
let L = []; const w = d.createTreeWalker(d.body, NodeFilter.SHOW_TEXT);
while (w.nextNode()) { const v = w.currentNode.nodeValue.trim(); if (v) L.push(v); }
return L.slice(-14);          // last meaningful lines
```

**An unsent draft belongs to the human.** If the composer already holds text you did not put there,
leave it or append to it — never overwrite. Overwriting silently destroys the user's in-progress message.

## Plan mode is read-only — do not send execution steps to it

Kilo Code's **Plan** mode cannot run commands or write files. Every step that ends in an artifact
blocks, and the agent reports it honestly:

```
STEP A1 BLOCKED: python -m pytest ... > PLAN/logs/A1.log 2>&1
:: plan-mode is read-only - cannot run pytest or write non-plan files (and redirect is denied)
```

So "give them a step-by-step plan" and "put them in plan mode" are **contradictory instructions**. Plan
mode writes the plan; an implementation mode executes it. Switch modes before dispatching execution steps.

Switch via the mode switcher, using the element handle — the menu scrolls and items sit at negative y:

```js
const el=[...doc.querySelectorAll('.mode-switcher-trigger-label')][0];  // e.g. reads 'Plan'
el.click();                                                            // opens the menu
// menu items: click by exact label, never by coordinates
[...doc.querySelectorAll('div,button,li,[role="menuitem"],span')]
  .filter(e => (e.innerText||'').trim() === 'Code' && e.children.length === 0)
  .pop().click();
```

Measured: `Code` sat at `y = -333`, above the viewport, so a coordinate click misses the panel entirely.
Confirm success by re-reading `.mode-switcher-trigger-label` — it must read `Code`, not `Plan`.

Note the vendors differ: Kilo's Plan mode is genuinely read-only; Copilot's Plan mode still wrote
`PLAN/logs/C1_PR5.md` and reported "Made changes". Do not generalise the restriction across panels.

## Read only the newest turn, not the whole transcript

A transcript accumulates stale `BLOCKED`, `Done`, and even stale button labels. Scanning the whole body
for `/STEP .* BLOCKED/` or for a `Run` button returns true from an earlier turn and reverses your
conclusion. Slice from the last message you sent:

```js
const i = body.lastIndexOf('<a distinctive phrase from your last message>');
const newest = i >= 0 ? body.slice(i) : body.slice(-900);
```

## Telling idle from working (get this wrong and you will lie to the user)

**The greyed-out send arrow is the authoritative idle signal.** When the composer is empty the Send
button carries the `disabled` class — that means idle, nothing queued.

```js
const send=[...document.querySelectorAll('button,[role="button"]')]
  .find(b=>/^Send/.test(b.getAttribute('aria-label')||''));
/disabled/.test(send.className.toString())   // true = IDLE
```

Two signals that DO NOT work:

- **Button labels alone.** A hidden zero-width `Cancel` appeared as
  `{"label":"Cancel restoring this checkpoint","vis":false,"w":0}` and made an idle Copilot look
  busy. Always require `offsetParent !== null` **and** non-zero `getBoundingClientRect()`.
- **Transcript length growth.** The chat DOM is virtualised: length fell `9956 → 7668` while the agent
  was actively working. Growth is noise.

Reliable combination: visible `Cancel` (non-zero box) = running; disabled Send + empty composer = idle.

### A finished main thread is NOT an idle panel — subagents keep running

**The single most expensive idle bug.** When the main thread concludes, the panel stops showing
`Thinking` and offers `New Session` / `Fork Session` — which reads as completely idle. It often is not:
background subagents may still be executing, and the composer accepts a new message that then collides
with work already in flight.

The roster banner names it: `N of M BACKGROUND AGENTS RUNNING`, with per-agent `Running` / `Done` states.
Parse **N**, not the presence of the banner (a banner reading `0 of 2` is idle):

```js
const bg = body.match(/(\d+)\s+of\s+(\d+)\s+BACKGROUND AGENTS RUNNING/i);
const bgRunning = bg ? parseInt(bg[1], 10) : 0;
```

Three busy states the older keyword set misses, all observed live: `Planning next steps`,
`Writing response`, and the background-agent count. A regex of only `Thinking|Cancel|Running commands`
reports idle through all three.

```js
const mainRunning = /Thinking|Cancel \(Alt\+Backspace\)|Running commands|Planning next steps|Writing response/i.test(body);
const idle = !mainRunning && bgRunning === 0 && composerEmpty;
```

Report `mainRunning` and `bgRunning` as separate fields so a skip states **which** condition fired —
a bare `running: true` cannot distinguish "mid-turn" from "subagent out", and those need different waiting.

### Prefer QUEUING over skipping

Skipping every tick that lands mid-turn leaves a fast panel idle most of the day. The composer accepts
text **while the panel works**, and the message is picked up when the current turn finishes — so queuing
is usually what the user wants when they say "just keep it fed with work".

Queue by default, and refuse in exactly two cases:

- **A message is already queued.** It renders as a pill above the composer (`Optional: …`) and is *not*
in the transcript. Stacking a second duplicates the instruction, and the agent then runs it twice,
corrupting its own todo state. Detect the pill and skip.
- **The composer holds a human draft.** That is the user typing; overwriting destroys their message.
This fires constantly in practice — measured at 28, 87 and 190 characters on consecutive probes while
the user composed — so treat it as the normal case, not an edge.

Keep a `KILO_QUEUE_WHEN_BUSY=0` escape hatch for when a panel is genuinely thrashing and queuing makes
it worse.

## Agents park work in a DIFFERENT repo than you assume

An agent that says "I pushed to `<branch>` because main was in a rebase race" may have pushed to the
**review/docs repo**, not the code repo. Copilot reported a branch, `gh pr create` against the code repo
failed with "branch isn't in that repo", and the branch was actually present in the review repo.

Before telling an agent to open a PR, confirm which repo owns the branch:

```bash
git ls-remote --heads https://github.com/<owner>/<repo>.git <branch>
```

When an agent reports a hard failure instead of faking success, check its evidence before correcting it
— the agent may be right and your brief wrong.

## Verification is mandatory

`code chat` **exits 0 while doing nothing** when `VSCODE_IPC_HOOK_CLI` is absent (any non-VS-Code
shell). Exit code is worthless as proof. Never report success without reading the result back.

Before send:

```js
(surf.querySelector('.view-lines').innerText || '').replace(/\u00a0/g,' ').includes(text)
/disabled/.test(sendBtn.className)
```

After send: composer cleared (`""`) **and** the text appears as a user turn in the transcript.

### Echo proves delivery, not agency

Asking a panel to "reply with TOKEN" and getting the token back proves **one** thing: the message
arrived. It does not prove the agent can execute tools — a fast (≈2s) token echo is compliance, not work.
To test real capability, ask for output that can be checked against ground truth, e.g.
"run `git log --oneline -3` and paste it verbatim", then verify the result independently. A response
naming a real file with an unguessable path (`___HELL_HEALTH_OPENCODE.MD`, 944 KB) is strong evidence
the command actually ran; a generic-sounding answer is not.

### Verifying a claimed commit correctly

`gh api repos/<o>/<r>/commits/<sha>` returns **422 for a short SHA**, and that 422 says nothing about
whether the commit exists. Ask the agent for the full 40-char SHA (`git rev-parse HEAD`) before
concluding anything; an 11-char prefix is not evidence of fabrication. Distinguish the three real cases:
commit on a remote branch, commit local-but-unreachable (an unpushed local branch — check
`git status -sb` for a **missing upstream**, which is the tell), or genuinely invented.

## Two insertion paths, and neither is universally right — try `insertText` first

The insertion method is **build-dependent**, so do not assume either one: on one Copilot panel
`Input.insertText` returned 0 chars against `.chat-editor-container`, `.chat-input-surface` *and*
`.native-edit-context` (three targets, three silent failures) while the OS clipboard worked first try; on
another build of the same panel `panel_poke` reported `text did not land` (its clipboard path) and
`Input.insertText` into the **container** landed the full 13-line task immediately. Order the attempts
cheapest-first — `insertText` (no clipboard state, no user-visible side effect), then clipboard — and
stop at the first one the readback confirms. What matters is the **arbiter**, which is the same for both:
read the composer's own text and normalise NBSP.

```js
// works even when textarea.value is 0 and no [contenteditable] leaf is listed
const ed = document.querySelector('.chat-editor-container');
(ed.innerText || '').replace(/\u00a0/g, ' ').length   // measured 0 -> ~1,500 after insertText
```

Measured on the build where `insertText` worked: `{textareas: [0], contenteditables: [],
innerText: 'on\xa0it:\xa0regress\xa0future\xa0rank…'}` — a zero-length textarea, **no** contenteditable
elements, and the text nonetheless present in the container's `innerText`, rendered with NBSP. A probe
that only reads `textarea.value` or `querySelectorAll('[contenteditable]')` therefore reports "nothing
landed" while the task is sitting in the composer, and the natural next move (re-paste) duplicates it.

For the clipboard path on the build where it does work:

```powershell
# 1. put the task on the OS clipboard
powershell -NoProfile -Command "Set-Clipboard -Value (Get-Content -Raw '<task.txt>')"
```
```python
# 2. click the composer, then send a REAL Ctrl+V key event (modifiers=2), not insertText
for t in ("mousePressed", "mouseReleased"):
    cdp("Input.dispatchMouseEvent", type=t, x=x, y=y, button="left", clickCount=1)
cdp("Input.dispatchKeyEvent", type="keyDown", modifiers=2, key="v", code="KeyV",
    windowsVirtualKeyCode=86, nativeVirtualKeyCode=86)
cdp("Input.dispatchKeyEvent", type="keyUp",   modifiers=2, key="v", code="KeyV",
    windowsVirtualKeyCode=86, nativeVirtualKeyCode=86)
```

Verify by length, never by `insertText`'s return: `Get-Clipboard -Raw .Length` must match the file, and
`'<distinctive marker>' in document.body.innerText` must be true after the paste.

**`marker still in DOM` after Enter is ambiguous, not a failure.** The same string is present whether the
text sits unsent in the composer or has been delivered as a user turn. Decide with `panel_poke --status`
(`running` = delivered) or by measuring the composer element specifically — do not conclude from a
body-level substring either way, and do not re-paste on that signal alone (a re-paste duplicates the task).

**A paste readback taken immediately returns False; the paste itself still worked.** Measured twice on
the same panel: a script that set the clipboard, sent Ctrl+V and then read `document.body.innerText`
immediately reported `marker in DOM: False`, while a separate read of the same page a minute later
found the marker present. Treat the first readback as unreliable — sleep ~1s before checking, and treat
`panel_poke --status` plus the composer element as the arbiters rather than a body substring.

**A successful paste does not imply a successful send, and CDP Enter may never submit.** On the same
panel the marker was confirmed in the DOM, `send_disabled` was `false` (composer armed), and yet a
click on `.chat-editor-container` followed by `Input.dispatchKeyEvent` Enter left the panel `idle` with
the text still staged. Two CDP submit attempts failed this way. With a human at the window, "task staged in the composer,
needs one manual Enter" is honest. **For an unattended keeper that is not enough** — re-staged but never
sent every tick is not "keeping the panel alive". Leave a delay between insert and submit (sleep >=1s so
the framework arms its send), press Enter, then **re-read the composer**: if it still holds the text,
click the send control (whole-document scan) and re-verify the composer cleared. Delivered = composer
cleared OR the text appears as a user turn; anything else is rc=2/unconfirmed and must fall back to the
click rather than being left staged.

**Measured working submit for Copilot: clipboard paste + real Enter.** On a build where `Input.insertText`
into `.native-edit-context` landed the text but left the send control disabled — so neither Enter nor a
whole-document send-click submitted it, and the panel sat idle with the text staged — the same text
delivered first try via the OS clipboard: click the composer, `Ctrl+A` + `Delete` to clear any staged
draft, `Set-Clipboard` the text, click again, send a real `Ctrl+V` (`modifiers=2`, `code='KeyV'`, vk 86),
sleep >=1s, then a real `Enter` (keyDown+keyUp, vk 13). Verified by the composer reading length 0 and a
`sent: true` / transcript user-turn readback. When an insert-based send leaves text staged, switch to
this clipboard+Enter path; do not keep re-clicking the send control.

### Verify an artifact against ORIGIN, never a working tree or a remote clone

When a panel is asked to commit and push, the only valid question is "is it on the remote main?". Checking
a local working tree, or a clone on the agent's own host, produces **false negatives at scale**: a
coordinator reported that an agent had "produced nothing for two dispatches" while four of that agent's
artifacts were in fact on origin — it had looked at the remote host's checkout, which had not fast-forwarded.

```bash
git fetch origin main
git cat-file -e origin/main:<path> && echo present     # per artifact, not per directory
git log --oneline -3 origin/main
```

A working-tree `ls` is evidence of a *local* edit; an `origin/main` path check is evidence of delivery. When
reporting per panel, distinguish three states explicitly — **produced** (on origin), **local-only** (written
but its push lost a race; distinguish from "not done"), and **talked-without-artifact** (a fast turn with no
file). Only the third is a failure worth re-nudging.

**An exact-path `cat-file` is the only valid form of that check — a directory listing or a `ls-tree` grep is
not.** A coordinator that had already been told to read origin still reported two artifacts MISSING (and
one "at the wrong path") while all three were on `origin/main` at the exact paths the programme specified,
because it inferred presence from a glob rather than testing the path. Three consequences, all cheap:

- **Test the path the work was asked to produce**, not a parent directory and not a name fragment:
  `git cat-file -e origin/main:<full/path/from/repo/root>` per artifact, and `git show … | wc -l` for size.
- **A MISSING verdict must print every full path it tested.** Without that, the report is unfalsifiable and
  indistinguishable from a path typo — which is what it usually is.
- **Never re-dispatch a task whose artifact already exists**, and never equate "rebuild it" with "it is
  defective". If the file is present but wrong, queue a **repair that names the defect** and says in the
  task that the file exists and must be fixed, not recreated. A tick that ordered a rebuild of an existing
  222-line file put two panels on the same output and risked overwriting the better one.
- **A state check that flips its verdict between ticks is reporting its own staleness, not the artifact's
  state.** Four consecutive coordinator ticks reported the same file alternately as "populated with ten
  verdicts" and "blank on all 221 rows", then dispatched a repair on the blank premise — against a file
  that had already been corrected, where a rebuild from the blank shape would have destroyed the one
  result that survived a hard-won repair. When a check contradicts a state you previously verified on
  origin, **believe origin**: re-run the exact-path read (`git show origin/main:<path> | grep -c '<value>'`)
  before dispatching anything, and treat the disagreement as a stale clone or cached read rather than new
  information. Then write the guard into the task string itself — every repair touching a file that holds
  a corrected or unique result carries an explicit **do-not-rebuild** clause naming the value that must
  survive, because the panel cannot see your history and will faithfully blank a file you told it was empty.

## Keep agents inside the auto-approve rule, or they stall

A panel in manual-approval mode stops at a `Run` / `Deny` prompt, and **a queued message cannot execute
while a gate is up** — you can see your text delivered in the transcript and the agent still does nothing.

What triggers a gate: **command chains**. A bare `python -m pytest tests/x.py -q` matches the auto-approve
rule (`Auto-approved by your global config matched bash rule \`*\``); the same command with a redirect,
a pipe, a `;` chain, or `$( ... )` substitution does not. Observed gating on a read-only
`... | head -20 ; echo ... ; coms check ... | head -15` and on
`git diff --name-only $(git merge-base A B) C`.

So when writing steps for a panel that gates:

- **One command per step.** No pipes, no `;`, no `&&`, no redirect, no `$()`.
- Take the artifact from the reply instead of redirecting it to a file.
- If a gate is already pending, **stop sending** — the composer will accept text and never run it.

**A visible `Run` button is not proof of a gate.** Kilo's editor toolbar carries `Run` / `Run options`
at `(806, 7)` — top-right chrome, not a chat approval. Before reporting a panel as blocked, check the
button's position and its surrounding text: a real approval prompt sits directly above the composer with
`Run` **and** `Deny` side by side, and the command being approved is rendered just above them.

Clearing a gate is the user's decision — see *Never do these*.

## Cadence: nudge faster than the panel finishes

Panels differ by an order of magnitude in turn length. In one window the two Cline-family panels answered in
~10 seconds while the Copilot panel ran minutes-long background commands. A fixed nudge interval shorter than
the **fastest** panel's turn is the only setting that keeps all of them busy; with a 10-minute tick the fast
panels sit idle ~95% of the time and the user reads that as "they stopped working".

A fast turn is a *shape* problem, not a diligence problem: an open-ended request gets a paragraph back in ten
seconds. A bounded step — one command, one artifact, one allowed reply line — gets work that shows up in git.
Write steps that way rather than re-nudging an agent that "answers too quickly".

**When the user says "engage all three now", do the whole sequence in ONE pass** — snapshot, write, Enter,
verify for every panel — and report once at the end. Narrating each attempt as its own turn is what reads as
stalling, and a snapshot taken between attempts is already stale by the time it is printed.

## When the window dies, diagnose before relaunching

Losing the CDP listener loses all three panels at once, and the tempting conclusion ("VS Code crashed")
is usually wrong. **A real crash writes a Crashpad dump**; if the newest `.dmp` predates the incident, the
process exited cleanly and something else is going on — a staged update awaiting restart, a remote
connection drop, or repeated CLI invocations churning instances.

Full ladder with the exact paths and log strings: `references/vscode-process-health.md`. Relaunching
blindly on a healthy-but-reconnecting window is how you destroy in-flight sessions.

## The remote host is usually the sick one, not the editor

Panels go idle and the window feels dead while VS Code itself is fine. Before tuning any setting, measure the
remote and check for orphans — and know that most "my excludes are ignored" reports are a precedence bug, not
a missing setting.

**Object-valued settings merge across scopes; array-valued settings REPLACE.** `files.watcherExclude` is an
object, so a workspace key adds to the User key. `python.analysis.exclude` is an array, so the highest-precedence
scope wins **whole** — a workspace `.vscode/settings.json` carrying its own list silently deleted the User-level
`**/.worktrees/**` and `**/.venv/**` entries and sent Pylance back over 669k generated files. Before concluding
"excludes are not applied", compare the array at all three layers (User, Machine, workspace) and make the
workspace copy complete, because it is the one that wins.

**Reap orphaned hosts before tuning anything.** A reload can leave the previous extension host and its children
alive, so one window ends up with three hosts, each carrying a full extension set, its own watchers and its own
language server. Three stale hosts plus a 4.37 GB Pylance child held 65,399 of 65,536 inotify watches; killing
them took the count to 1,075 and freed 7.2 GB. No setting reaches a process whose client is gone: list with
`ps -eo pid,ppid,etime,rss,args | grep -E 'extensionHost|server.bundle'` and confirm each language server's
`--clientProcessId` no longer exists before killing it — and re-check that field, because killing the LIVE
window's Pylance only costs an intellisense blip and an 8-second respawn, but the reasoning error is the risk.

**A language server settles at the baseline of what it may read.** With the excludes fixed, Pylance plateaued at
~2.2 GB — the venv's site-packages, which `python.analysis.exclude` never covers. Judge a memory number against
the tree it was allowed to read, not against zero, and do not treat the post-fix figure as a leak.

**Exit code 0 with no signal is a reload, not a crash.** Extension updates restart the extension host, so on a
large extension install `extensions.autoUpdate: false` removes the commonest source of mid-session restarts.
Confirm with the Crashpad check in `references/vscode-process-health.md` before repeating any crash story.

**The watcher ceiling is a file-count fact.** 853k files against `fs.inotify.max_user_watches=65536` cannot be
fixed by excludes — 89.5% of that tree was `.worktrees`/`.venv`/`.kilo`/`.git`, and even a fully cleaned tree
was 86,760. The durable pair is a larger sysctl ceiling plus a smaller opened root; excludes only shrink what
the watcher was already told to skip, and extension-owned `rg`/chokidar scanners ignore them entirely.

**Cap the scanners that no exclude reaches.** `search.followSymlinks` defaults to true, so a search walks the
duplicated worktree farm; `search.ripgrep.maxThreads: 4` stops one search pinning every core while the agents
scan too. On the git side `git.openRepositoryInParentFolders: "never"` and `git.detectSubmodules: false` end
the parent-folder and submodule walks that re-run on activation across a worktree farm. These are CPU and
latency fixes, not memory ones — say which is which, or the user expects a RSS drop that never comes.

**Heap-raising settings in the bundled runtime are inert above ~4 GB.** The extension host's V8 limit is
compiled in (pointer compression), so `NODE_OPTIONS`, `--max-old-space-size` and a workspace-wide `--max-memory`
cannot raise it; `typescript.tsserver.maxTsServerMemory: 8192` is silently honoured only to ~4096. The only real
escape is running a server as its own process (`python.analysis.nodeExecutable`, `typescript.tsserver.nodePath`)
with a real node — and on a host with no `node` installed that fix is unavailable, which is the honest answer
rather than a setting that looks configured and does nothing.

## Keep-alive loop (queue-driven)

Nudging by hand is four manual steps per panel — read state, decide, type, verify — and it stops the
moment attention moves elsewhere. `scripts/panel_poke.py` does the whole loop in one call and is the
thing to re-run on a timer.

```bash
python scripts/panel_poke.py --status                       # state only, send nothing
python scripts/panel_poke.py --queue queue.json --dry-run   # show what WOULD go, send nothing
python scripts/panel_poke.py --queue queue.json             # pop one task per IDLE panel, send
python scripts/panel_poke.py --queue q.json --only kilo     # single panel
```

It enforces, in order:

1. **CDP liveness first.** `/json/version` dead means relaunch, not retry — and the message says so
   instead of silently skipping.
2. **Send only to `idle`.** A panel reporting `running` is skipped, because a queued message cannot
   execute behind a gate and would sit undelivered.
3. **One task per run per panel**, popped from `<queue>.json`, with a `<queue>.sent.json` ledger so the
   same task is never delivered twice. Adding work = append to the queue; nothing else changes.
4. **Verify after dispatch** by re-reading state — a panel that accepted a message stops reporting idle.

Queue format is a map of panel → ordered task strings (`scripts/queue.example.json`)::

```json
{ "kilo": ["STEP 1 ...", "STEP 2 ..."], "zoo": ["STEP 1 ..."], "copilot": ["STEP 1 ..."] }
```

**A wrong-shaped queue fails silently AS AN EMPTY QUEUE, not as a schema error.** A nested
`{"tasks": [{"panel": "zoo", "task": "..."}]}` prints `zoo skip — queue exhausted` and `0 task(s)
dispatched` — the same output a legitimately-empty queue gives, so it reads as "nothing queued" rather than
"my file is the wrong shape". The loader only does `queue.get(<panel name>)`, which yields `[]` for any
other top-level key; nothing validates the document. Use the map form above, and after writing a queue run
`--dry-run` once to confirm at least one task pops **before** interpreting any dispatch result as a delivery
failure.

**A retry needs a NEW filename — the sent-ledger is keyed on it.** `.sent.json` is written beside the queue,
so re-running the same file after a delivery that produced no artifact reports `queue exhausted` and sends
nothing at all. Name every attempt `queue_<timestamp>_<topic>.json`, including a second or third retry of the
same task; re-sending with a fresh filename is not a duplicate delivery, whereas re-sending the same file is
an unreported no-op.

**Write each task as a bounded step** — one command, one artifact, one allowed reply line. That is what
stops a panel answering in ten seconds with a paragraph: an open-ended prompt gets prose, a bounded step
gets a commit. Include the ground truth it must match (expected counts, known hashes) so a wrong answer
is visible rather than plausible.

**When `panel_poke` reports `text did not land in the Copilot editor`, the panel is still reachable —
its own send path is not.** Measured working recipe against the same window, verified twice by the
composer clearing to length 0:

```python
# click the chat surface itself, not the readOnly IME textarea
click centre of .chat-editor-container        # native pane coords, e.g. (1550, 909)
Input.insertText(text)                         # editor innerText 0 -> N
Input.dispatchKeyEvent(keyDown, VK13, 'Enter')
Input.dispatchKeyEvent(keyUp,   VK13, 'Enter')
```

Verify against the editor's own text, not a button:
`document.querySelector('.chat-editor-container').innerText.length` must be > 0 after the insert and
**back to 0 after submit**. A `Send` element matched by `aria-label^='Send'` can report a **zero-size
rect** while the panel is mid-run (`Cancel (Alt+Backspace)` visible); Enter still queues the message, so
never conclude failure from a 0×0 send button. Keep `panel_poke` reporting the failure rather than
retrying blindly, and use this recipe for that lane.

**A dispatch count is a count of attempts, not deliveries.** `panel_poke --queue` prints `N task(s)
dispatched` from what it tried, not what landed: one run reported success for a panel that went straight
back to `idle` with the marker absent from its own transcript. Verify per panel — `--status` must read
`running`, and the distinctive marker must appear in that panel's body. When a panel will not take the
text after one retry, **do the critical-path work yourself rather than blocking the deliverable on it**:
a collector or measurement the user is waiting for can be written and run in the time spent fighting a
composer, and the panel can extend it afterwards. Keep panels for parallel breadth, never for the single
task the answer depends on.

For unattended operation, run `panel_poke.py --queue queue.json` from a cronjob every 10–15 minutes. Keep
the tick idempotent: it reads state first and only acts on idle, so a tick that lands mid-turn costs
nothing.

### Confirmed-delivery keeper with cadence escalation (`panel_stream.py`)

`panel_poke` sends but does not require that the message is *verified in the transcript*, and a finite queue
drains. When the requirement is "each panel gets at least one **confirmed** prompt every 30 min, retry every
20 min if delivery is unconfirmed", use `scripts/panel_stream.py`. It:

- reads each panel's state, computes due = (last **confirmed** send ≥ 30 min ago) OR (unconfirmed and last
  attempt ≥ 20 min ago);
- **never injects into a panel that is not idle** — a busy panel is already active, so it defers and re-checks
  on the 20-min retry cadence;
- confirms delivery via `panel_ctl.cmd_send`'s return (0 = verified in transcript, 2 = unconfirmed → retry);
- keeps a persisted `panel_stream_state.json` with `last_confirmed`, `last_attempt`, `unconfirmed`, a rotating
  prompt index, and a unique nonce per send so readback can never match an older identical message.
- **Busy is `not idle`, never `thinking`.** The webview idle signal is the pair `Task Completed` +
  `Start New Task`; a panel can be mid-run with `thinking=false` (Zoo executing a long `python3 -c` shows no
  `Thinking` line). Derive `busy = not idle` and print `busy=` alongside `thinking=` so a false "idle"
  claim is visible in the tick output.
- **Copilot's composer disappears while it works.** `copilot_page()` returning no bottom Chat Input means
  BUSY, not missing: report `busy`, defer, and never attempt the send — the attempt returns rc=1 and would
  be recorded as an unconfirmed failure.
- **A busy deferral is not a failed delivery.** Update `last_attempt` only; do not set `unconfirmed`, or the
  panel inherits a 20-minute failure backoff after it goes idle.
- **No confirmed record is not `1000000000m ago`.** Print `no confirmed record` when `last_confirmed` is
  null; the numeric sentinel leaks into reports and reads as a bug.

Schedule it **every 10 minutes** (10-min ticks + 30-min threshold ⇒ observed gap is exactly 30 min, never
more; a 20-min retry is honoured within one tick). Run it as a `no_agent` script job, `deliver: local`,
`failure_deliver: origin` so it does not spam chat but still surfaces failures.

Three pitfalls specific to running these keepers **from the Hermes cron scheduler** (all measured):

1. **The scheduler's bash `PATH` does not include a Python with `websocket-client`.** A `.sh` job that runs
   `python3 panel_stream.py` dies `ModuleNotFoundError: No module named 'websocket'` even though your
   interactive `python3` has it. **Pin the interpreter by absolute path** in the wrapper
   (the Hermes venv python has websocket-client). Verify with a stripped env:
   `env -i PATH=/usr/bin:/bin bash runner.sh --dry-run` must exit 0.
2. **`identify()`'s text-based kind classification is fragile** — a panel mid-reload can contain the other
   panel's markers and get misclassified, so it reports `missing: ['kilo']` while the iframe is present.
   **Target by `extensionId` in the CDP target URL instead** (`kilocode.kilo-code` → kilo, `zoo-code` → zoo);
   `panel_stream.resolve_panels()` does this and sends to the resolved target directly.
3. **Never build the state path from `os.path.expanduser('~')`** — under a stripped scheduler env it returns
   the literal `'~'` and `save_state` raises `FileNotFoundError: '~\\panel_stream_state.json.tmp'`. Use
   `USERPROFILE` (always set on Windows) with a hardcoded fallback.

A keeper scheduled with a **bounded** `repeat` count expires silently; every panel keeper here is
`forever`.

### Keep reporting after the queue drains, or the panel goes silent

A finite queue keeps a panel busy and then stops — which the user reads as the agent giving up. Add a
second pool of short **status-update prompts** and rotate through it once the bounded tasks are exhausted:

- Keep a persisted rotation index (`idx % len(pool)`) so successive ticks do not repeat the same prompt.
- **Do not add update prompts to the sent-ledger** — they are meant to recur, and ledgering them makes the
  pool drain like the task queue.
- Vary the prompts so one canned paragraph cannot satisfy them all. The highest-value shapes ask for the
  last *verified* fact with its number, what the agent tried that **failed**, and what would **falsify**
  what it is currently asserting. A status request that only asks "how is it going" returns prose.

Report the distinction in the tick output (`SENT (n/6)` vs `SENT update:`) so a reader can tell directed
work from a progress ping.

### Demand a numbered checklist, not a status paragraph

Every nudge prompt — bounded task or rotation update — should require the agent to restate its work as a
numbered list with explicit status tags before it acts:

```
T<n> [PENDING|IN_PROGRESS|DONE|BLOCKED: reason] <task>
```

Then require it to **start** the first incomplete item rather than describe it. Two mechanisms make this
work, and neither is motivational:

- **It decouples plan from narration.** An agent holding a written list does not have to restate intent in
  prose before each action, which is what makes a long run degenerate into paragraphs. The list carries the
  plan so the transcript can carry the work.
- **It surfaces what is blocked rather than hiding it.** Requiring a `BLOCKED: reason` tag forces the
  dependency into the open; without it a blocked branch is silently skipped and the report still looks
  complete.

Add a `[PARALLEL]` tag to any item that shares no inputs with another, and tell the agent to dispatch those
as concurrent subagents. A flat list does not indicate what can run concurrently; the tag turns fan-out into
a rule it can follow instead of an intuition. Panels that expose a background-agent roster show the result
directly (`3 of 4 background agents running`, with per-agent `Running`/`Done` states), which is a far
stronger liveness signal than scanning the transcript for keywords.

Keep genuinely bounded one-command tasks bounded — appending "make a todo list" to a single-step task makes
it unbounded, which is the opposite of the goal. For those, add a **capture** clause instead: "if this turns
up further work, append it to your numbered todo list instead of doing it now".

## Never do these

- Never click `Start New Task` (Zoo), `New Session` or `Fork Session` (Kilo) to engage a panel. Those
  open new sessions the user does not want; type into the **existing** composer to continue instead.
- Never click `Run` / `Deny` / `Approve` / `Allow` on a permission prompt, and never tick todo checkboxes.
  Answering those is the user's decision.
- Never assume a panel is absent because it has no webview target, and never report "cannot control" from
  one failed probe. Re-read normalized state before declaring a failure.

## Pitfalls

- **`pgrep -af <script>` matches the wrapper command that contains it.** Run inside a shell whose own
  command text names the script and the dead job reports as alive. Match the interpreter
  (`pgrep -af "python3? .*<script>"`) and corroborate with the output file's mtime before calling a run
  live or hung.
- **Never conclude a file is missing from a truncated listing.** `ls -la | tail -8` sorts alphabetically
  and omitted the very script being looked for, which produced a confident and false "the script does not
  exist". Address the exact path, or `find` for it.
- **A headless/cron host cannot see the desktop's CDP, and saying so is a false negative.** A keeper job
  launched from a cron runtime reported "VS Code not running / CDP 9333 closed / panels unreachable" on
  every tick for hours, while the real window on the user's desktop was running with `/json/version` live
  on 9333. Diagnose from the same host that owns the desktop before concluding anything, and never treat
  "no Code.exe on the cron host" as evidence about the user's VS Code.
- **Never build a keeper on screen clicks when CDP can do it.** Blind coordinate clicks on invisible chat
  webviews opened a stray session and enraged the user; the same drive over CDP is one script call.
  "element bounds … estimated scale ~NNNx" readings on those webviews are corrupt and should not be used
  to derive a click point at all.
- **"Entered the chat but it didn't send" is a staged composer, not a delivery.** The insert landed and the
  submit never fired. Add a delay between insert and submit, then verify the composer actually CLEARED —
  text still sitting in the composer after Enter means rc=unconfirmed; fall back to clicking the send
  control and re-verify. Never count "the text appears somewhere in the DOM" as sent.
- **"Google Antigravity" is the agy CLI/swarm on the Linux host, not a VS Code webview.** It has no iframe
  target in `/json`; drive it through COMS and its own `board.jsonl`, and do NOT add it to
  `panel_stream`'s CDP `PANELS` list — a CDP keeper will report it MISSING on every tick forever.
- **Never inject keystrokes into the user's live agent terminal.** Driving a running agy/TUI with
  `tmux send-keys`/`capture-pane`, or sending Ctrl+C, can kill the user's session and reads as "you killed
  my agent". Drive only the CDP panels you own; inspect the user's terminal read-only or leave it alone.
- **Diagnose what binds a port before killing/restarting a service the user runs.** Repeatedly killing and
  respawning a desktop app re-breaks it (each restart re-mints the listener a VS Code forward then shadows)
  and reads as thrash. Identify the owner (`Get-NetTCPConnection -LocalPort N -State Listen`), the respawn
  source (crontab / systemd), and whether a VS Code forward is mirroring it, then fix the source once.
- **Do not `--dry-run` a send to prove the pipeline and then walk away.** A dry run *types* the text into
  the real composer; the next tick then sees an unsent draft, correctly treats it as the user's, and
  locks that panel out. For a **webview** composer clear it with the native setter (`ta.value=''` + `input`
  event). For the **Copilot/Monaco** composer that setter does nothing — the text is spread across Monaco
  line spans, so there is no leaf element whose `innerText` holds it, `document.execCommand('selectAll')` /
  `('delete')` and `textContent = ''` all silently no-op. Clear it with real key events instead: triple-click
  the composer centre, then `Input.dispatchKeyEvent` keyDown/keyUp for **Ctrl+A** (`modifiers=2`, `key='a'`,
  `code='KeyA'`, vk 65), then keyDown/keyUp for **Delete** (vk 46). Verify by re-reading `document.body
  .innerText` and confirming the marker string is gone and the body shrank — a body-level substring check is
  the only reliable readback here, since the element-level one cannot see Monaco's text at all.
- **A keeper scheduled for a fixed number of ticks expires silently, and nothing reports it.** A nudge job
  with a bounded repetition count stops after the last one; the panels then sit idle for hours and it
  reads as agents that gave up. Schedule the keeper **unbounded** and open each tick with a liveness check
  on the CDP port (`/json/version`) so a dead listener is reported rather than skipped. Keep the tick
  idempotent — read state first, act only on `idle`, and never re-nudge a panel that is already running.

- **The Hermes venv intermittently loses pip packages.** `websocket-client` and `pytest` both vanished
  mid-session, and the keeper then died with `FATAL: websocket-client not importable` — which reads like
  a script bug and sends you debugging healthy code. Reinstall
  (`python -m pip install websocket-client pytest`) and prove the import works before editing anything.
- **Recovery after the listener dies:** `Get-Process Code | Stop-Process -Force`, relaunch from the script
  with a clean PATH and `--remote-debugging-port`, wait up to ~35 s for `/json/version`, then re-attach.
  The panels return with the workspace and a self-healing keeper resumes without further action.
- **Do not put `C:\Windows` first on PATH** — `timeout` then resolves to `TIMEOUT.EXE` and errors with
  `Default option is not allowed more than '1' time(s)`. Call `/usr/bin/timeout` explicitly. The same
  shadowing hits **`find`**, which resolves to `FIND.EXE` and fails with `FIND: Parameter format not
  correct` or `FIND: Invalid switch` on ordinary `find . -name` / `find "$DIR" -type f` usage — the
  error names a tool you did not mean to run, so it reads like a broken command rather than a PATH
  problem. Use `/usr/bin/find`, or avoid it entirely with `ls`/globs when the tree is small.
- Webview `iframe.contentDocument` is readable from *inside* the webview target but **cross-origin
  blocked from the `page` target** — it returns `len: 0`, which looks like an empty panel. With two
  webviews open (Zoo + Kilo), `document.querySelector('iframe')` also sees only the FIRST one, so a
  text classifier labels the other panel "zoo" and reports the second as missing; enumerate the
  `/json` targets and match `extensionId` (`kilocode.kilo-code` → kilo, `zoo-code` → zoo) instead of
  scanning iframes on the page.
- **`PANELS` and `resolve_panels()` are two separate lists.** Editing only one leaves the keeper resolving a
  panel it never sends to, or sending to one it never resolves. Change both together, then run `--dry-run`
  and confirm the printed `panels=[...]` matches the loop's intent.
- **A keeper that reports a panel BUSY forever is deferring, not failing.** Both Zoo and Kilo can stay mid-task
  across ticks; the keeper correctly never injects. Report it as "busy, deferred" rather than "not updating".
- **A panel can be idle while its remote worker is still compute-bound.** A repeating status prompt or an idle
  composer does not prove the agent's job is dead: check the worker PID, CPU, elapsed time and artifact mtime on
  the agent's host (`ps -p <pid> -o pid,etime,pcpu,rss,cmd=`, `stat` the output file, `wc -l` the result). A
  measured 70/288-cell grid at 146% CPU was a live slow worker, not a hang. Do not kill or restart a live worker
  to make the panel look active; prompt it with a bounded status/next-step command instead.
- **A webview `iframe.contentDocument` is null from the page target.** In a probe of the page, every iframe
  reported `hasDoc: false`; connect to the iframe's own CDP target (`/json` entry with its own
  `webSocketDebuggerUrl`) instead. A page-side probe that reports both iframes empty is a false negative.
- **An iframe target present but with an empty body and 0 textareas is an unrendered UI, not an absent panel.**
  Reload/reopen the window and retry; do not keep re-trying the composer selector, and do not report
  the panel as absent. This is the case where a second agent's iframe exists in `/json` while its
  composer is genuinely unreachable.
- `Page.getFrameTree` on the page shows only the top frame; out-of-process webviews are separate
  targets, not child frames.
- React-controlled inputs ignore `.value =`; always use the native prototype setter + `input` event.
- Failed send leaves text sitting in the composer — clear it if the text was only a test marker.
- Only 2 webviews often means Kilo + Zoo are open and Copilot is present-but-native. Not a missing panel.
- A panel can hold a **queued** message as a pill above the composer (`Optional: ...`); it is not sent and
  not in the transcript. It does not block typing — but do not mistake it for a delivered message.
- `Input.insertText` cannot reach a page's editor if a *different* element still holds focus: verify with
  `document.activeElement` and check `dirty_tabs` / other `.view-lines` so you can prove nothing leaked
  into a file editor.
- **A panel that drops back to `idle` seconds after a send has usually finished and committed — check the
  artifact before re-sending or calling it stalled.** A fast Cline-family turn is normal (see *Cadence*), and
  a driver reporting `SENT` followed by `idle` is not evidence of a failed delivery. Verify against ground
  truth on the agent's own host: `git log --oneline <my-sha>..origin/main` and the mtime of the file it was
  asked to write (`ls -lt --time-style=+%H:%M`). Two panels reported idle-with-no-evidence this way and had
  in fact each produced a commit within the following minutes; re-nudging would have duplicated the work.
  Corollary: a panel's own text is **not** in `document.body.innerText` on the `page` target, so failing to
  find your message there proves nothing about a webview panel — and the webview iframe targets return an
  empty body to a plain `Runtime.evaluate`, which looks identical to a dead panel.
- **Read remote JSON by writing a script and `scp`-ing it, not with a nested heredoc.** `python3 - <<PY`
  containing f-strings with escaped quotes dies with `SyntaxError: unexpected character after line
  continuation character`, and the failure looks like a bug in the data. Write the `.py` locally, then
  `scp "C:/Users/<you>/.../peek.py" host:/tmp/peek.py` — a **native** `scp.exe` will not translate an
  MSYS `/c/Users/...` path and reports `stat local ... No such file or directory` — and run it by name.
