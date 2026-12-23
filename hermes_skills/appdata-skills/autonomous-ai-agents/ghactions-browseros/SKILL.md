---
name: ghactions-browseros
description: Drive BrowserOS via CDP to review GHA workflows and PRs.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [github-actions, browseros, cdp, review, orchestration]
    category: autonomous-ai-agents
    related_skills: [gha-review-corpus, worthlesspieceofshitbrowser, hermes-tab-chat-dispatch, coms]
---

# Driving BrowserOS to review GitHub Actions

BrowserOS is a Chromium-based agent browser with its own chat side panel. It has **no COMS client**, so this skill
treats it as a worker whose transcript Hermes mirrors onto the bus and whose next instruction Hermes queues.

## When to use

- The user asks BrowserOS (or "browseros") to audit workflows, PRs, or a repo, and wants it driven continuously.
- GitHub REST quota is exhausted but a logged-in browser session is available (BrowserOS keeps its own session).
- Work must survive Hermes restarts: the bridge runs detached and re-reads state from disk.

## 1. Discovery (never guess the port)

```python
import ctypes, ctypes.wintypes as wt, subprocess, json, urllib.request
user32 = ctypes.windll.user32
# visible window titles -> find "- BrowserOS"
# then: netstat -ano -p TCP  -> ports owned by that pid
# probe each: /json/list answers if it speaks CDP, /health answers {"status":"ok","cdpConnected":true}
```

Observed on this host: BrowserOS listens on **9002** (`/health`), **9004**, **9100** (CDP). `9222`/`9240` belong to
other Chromium profiles and expose different targets — do not assume they are BrowserOS.

## 2. Which target is the chat

`GET http://127.0.0.1:9100/json/list` returns ~25 targets. The agent chat is a **side panel**:

```
chrome-extension://<id>/sidepanel.html?tabId=<n>#/
```

There can be five or more; they are per-tab. Read `document.body.innerText` from each and pick the one with the
longest text. The page tabs (`https://github.com/...`, `https://eltonaguiar.github.io/GHACTIONS/`) are what the
agent is *looking at* — useful as evidence of what it has visited, not as the chat.

## 3. Read state (cheap, no quota)

```python
ws.send(json.dumps({"id":1,"method":"Runtime.evaluate",
  "params":{"expression":"document.body.innerText","returnByValue":True,"awaitPromise":True}}))
```

Running-vs-idle: a **Stop** button is present while it works.

```js
[...document.querySelectorAll('button')].some(b => /^stop$/i.test((b.innerText||'').trim()))
```

## 4. Send an instruction

The input is a single `<textarea placeholder="What should I do?">`. Use real input events, not `.value =` —
the UI is React and ignores synthetic assignment:

```python
c.ev("(()=>{const t=document.querySelector('textarea');t.focus();return 'ok';})()")
c.call("Input.insertText", text=prompt)          # real typing
c.call("Input.dispatchKeyEvent", type="keyDown", key="Enter", code="Enter",
       windowsVirtualKeyCode=13, nativeVirtualKeyCode=13)
c.call("Input.dispatchKeyEvent", type="char", text="\r", key="Enter")
c.call("Input.dispatchKeyEvent", type="keyUp", key="Enter", code="Enter",
       windowsVirtualKeyCode=13, nativeVirtualKeyCode=13)
```

Verify: the textarea is empty afterwards and the Stop button appears within a second. If the textarea still
holds text, click the send button (last `button` with an `svg` child and `cursor:pointer`, not labelled Stop).

**Never send while `running=True`** — it interrupts a live turn and you lose the work. Wait for idle.

## 5. The review programme (what to ask it, in order)

Phase order matters: cheapest signal first, and each phase's answers become the next phase's target list.

| Phase | Ask for | Why first |
|---|---|---|
| 1 | **Active scheduled workflows with a failing last run, avg runtime ≥ 10 min, or a skipped/never-run state.** One row per workflow: name, trigger, last run id + conclusion, duration, top log signature, disposition (fix / disable / reduce cadence). | Failures and long jobs carry the cost; skipped jobs hide dead automation. |
| 2 | **All remaining scheduled workflows.** Same row shape, batch 25 at a time, sorted by minutes burned. | Completes the scheduled denominator (~341 workflows, 81% of the fleet). |
| 3 | **Open PRs.** For each: number, title, failing checks, mergeability, whether main already contains the fix, one-line verdict (merge / rebase / close / superseded). | PRs rot while the fleet review runs; stale ones block the pin/guard gates. |
| 4 | **Everything else** — `workflow_dispatch`, `push`, `pull_request`, `workflow_run`, and high-run scanners. | Only worth the minutes after the scheduled surface is clean. |
| 5 | **Re-verify your own earlier findings** against current main before reporting them as open. | BrowserOS reads pages, which go stale; a claim needs a run id today. |

Instruction template that works (short, numbered, demands evidence):

```
Continue the GitHub Actions review. Write findings as short sections: workflow, run id, quoted error, one-line disposition.
PHASE 1: list every active scheduled workflow whose last run failed, averages >= 10 min, or is skipped/never-run.
For each: name, trigger, last run id + conclusion, duration, top log signature, disposition.
Use https://eltonaguiar.github.io/GHACTIONS/ for metadata and the GitHub tabs for run logs. Do not invent run ids.
```

## 6. Keep it driven: queue + idle detection

`scripts/bridge.py` polls every 20 s: snapshots `innerText` to `transcript.txt`, detects idle, and sends the next
task from `queue.json`. Launch it detached so it survives the session:

```python
subprocess.Popen([PY, bridge], creationflags=0x08000000 | 0x00000008 | 0x00000200, close_fds=True)
```

Flags matter: `DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW`. A plain `Popen` dies with the
kernel job object, and you will find a log that stops mid-run (this happened with the PR-opener watcher: it logged
six polls then vanished).

Idle rule: `running == False` for **3 consecutive polls** (~60 s) before sending. One false idle between turns is
common and will cut a phase short.

## 7. Bridge it to COMS (it cannot do this itself)

`scripts/coms_publish.py` watches `transcript.txt` and republishes the tail to
`notes/<date>/browseros-agent-progress` (retained), so peers see its progress and can quote it. Keep the topic
stable — a topic per turn is unreadable on the bus.

## 8. Verification before you report anything it said

- Quote a **run id** from the transcript and confirm it with `gh run view <id>`; BrowserOS reads pages and will
  restate a stale conclusion as current.
- A workflow it calls "fixed" needs a green run **after** the merge commit, not a green badge on the PR.
- If it claims a file/URL does not exist, fetch that URL yourself before repeating it (a 404 in this repo once
  turned out to be a freshness gate asserting an unpublished GitHub Pages surface).

## Pitfalls

- **Five side panels, one chat.** `sidepanel.html?tabId=…` appears once per tab. Re-picking "the panel with the most
  text" on every poll types into one panel and verifies against another, which shows up as phantom `send failed`.
  **Pin the target id** to `panel.json` and reuse it; re-pick only when the pinned target disappears.
- **Blocking modals are the #1 cause of "it keeps stopping".** Two appear unprompted:
  - *Connect apps* (a long AVAILABLE list of Gmail/Slack/GitHub/…) — no buttons, `Escape` closes it.
  - *Take our survey* — "Maybe Later" only **defers** it (it reappeared three times in a minute); click
    **"Don't show this again"**, and only fall back to "Maybe Later".
  Dismiss before every send, and also whenever idle, or the prompt is typed into a page that cannot accept it.
- **`Enter` does not always submit.** Prefer clicking the `Send` button, then verify by the **textarea clearing** —
  `Stop` appearing is not a reliable success signal (it lags), and a leftover `\n` in the box blocks the send
  button (it is `disabled` while the box is "empty but not really"). Clear the box with a value setter + `input`
  event before typing.
- **Never drop a task on a failed send.** Re-queue it at the front and retry on the next idle window; otherwise a
  modal eats an instruction and the work silently disappears from the plan.
- **The transcript is huge** (150 KB+ after a few turns). Always slice (`slice(-2500)`) — dumping it whole floods
  context and buries the newest answer.
- **Inline base64 in its answers**: it sometimes pastes encoded blobs into chat (a raw YAML read). Ignore those and
  ask for the extracted fields instead.
- **It cannot see Hermes' files**: give it URLs and run ids, not local paths.
- **Do not `Stop` it to redirect.** Queue the correction; interrupting loses the turn.
- **`chrome://` and `browser_ui` targets** appear in `/json/list` — never evaluate against them.
- **Verify its claims before repeating them.** It restates stale page content as current: a "139 installs" figure
  was a log-line count (the file has 14 `pip install` lines), and a "fixed" verdict needs a green run on the merge
  commit, not a green badge.

## Files

- `scripts/bridge.py` — poll/snapshot/send/queue loop (the driver).
- `scripts/coms_publish.py` — transcript → MQTT mirror.
- `scripts/send.py` — one-shot instruction sender, for manual steering.
