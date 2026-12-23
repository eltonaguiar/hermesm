---
name: worthlesspieceofshitbrowser
description: Launch agent Chrome profile with LastPass.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [browser, authenticated, chrome, lastpass, login, second-opinion]
    category: autonomous-ai-agents
---

# /worthlesspieceofshitbrowser

Launch the **separate authenticated agent Chrome profile** — never the user's Default/Yahoo browser.

## When to Use

Use this skill **first** whenever the user says or implies:
- "use an authenticated browser"
- "use the browser with my logins"
- "use LastPass" / "the real browser"
- "open GitHub/LinkedIn/the admin panel in the browser"
- any task that needs an existing session rather than a public page

Do **not** use `browser_exec(local=true)`, Puppeteer, the Hermes headless profile, or a new `--user-data-dir` for these requests. Do **not** touch the user's Default/Yahoo Chrome profile. Run this command instead.

## Run

```bash
python C:/Users/zerou/AppData/Local/hermes/scripts/worthlesspieceofshitbrowser.py
```

This is the slash-command and shell entry point. If the skill is loaded, run the command immediately; do not substitute another browser.

It uses:
- profile: `C:/Users/zerou/chrome-agent-profile`
- CDP: `http://127.0.0.1:9240`
- LastPass extension: `hdokiejnpimakedhajhdlcegeplioahd`
- landing page: `https://github.com/login`

If port 9240 is already alive, it opens GitHub login in that existing profile via CDP instead of launching a second browser. It never kills or controls the user's Yahoo/Default browser.

**Keep CDP on loopback, always.** The profile holds live logins, so CDP is equivalent to full control of every site signed
into it. Never add `--remote-debugging-address=0.0.0.0`, never republish 9240 on the LAN, and if another host needs it,
forward the loopback port over SSH from the client (`ssh -N -L 9240:127.0.0.1:9240 <user>@<host>`) or from this box
(`ssh -N -R 9240:127.0.0.1:9240 <user>@<peer>`) so the bytes arrive from the tunnel's own loopback. Windows Firewall is
default-off on this host's profiles, so nothing else is protecting an exposed port.

**One profile per agent** when several agents need a browser at once — same shape, separate state:

```bash
chrome.exe --user-data-dir=C:/Users/zerou/chrome-agent-<AGENT> --remote-debugging-port=9251 ^
           --remote-debugging-address=127.0.0.1 --no-first-run --no-default-browser-check https://github.com/login
```

Each agent gets its own cookie jar and its own port; the human signs in once per profile. A shared profile means one agent's
navigation destroys another's page state mid-task.

**Empty `/json/list` is a closed window, not a dead browser.** If `/json/list` returns only a `service_worker` entry (the
LastPass worker), the profile's window is gone; `PUT /json/new` will return a target id that is absent from the very next
list because the target has nowhere to live. Re-run the launcher to restore the window and re-check for a `page` target and
`LASTPASS_SERVICE_WORKER: True`. Do not conclude the browser is broken, do not start a second profile, and do not restart the
process tree over it.

## Drive the existing profile

Do not launch a second browser or switch to a headless tool just to read mail or an existing session.
Use CDP on port 9240 and the tab that is already signed in.

1. List targets and pick the real `page` target, not an iframe/ad frame:
   `curl -s http://127.0.0.1:9240/json/list`
2. Connect to its `webSocketDebuggerUrl` with a WebSocket client, call `Page.navigate`, then
   `Runtime.evaluate` with `returnByValue: true`. Read `document.body.innerText` before clicking.
   Two connection facts that otherwise look like "the browser is broken": Chrome rejects the
   handshake with `403 ... Rejected an incoming WebSocket connection from the http://127.0.0.1:9240
   origin` unless the client suppresses its Origin header (`suppress_origin=True` in
   websocket-client), and a target another client already holds swallows commands — `Runtime.enable`
   and every `Runtime.evaluate` time out with no reply. Open a fresh target instead of fighting it:
   `PUT http://127.0.0.1:9240/json/new?<url-encoded-url>` returns a new page with its own
   `webSocketDebuggerUrl`, which answers immediately.
3. For list results, click the inner `[role="link"]` (Yahoo `div[data-test-id="message-list-item"]` —
   the row is a `div`, never a `li`, and its child fields have no useful test-ids; parse the row's
   `innerText`) or the row (`tr.zA` in Gmail). Clicking the outer container may only select it.
4. Collapsed messages hide the useful body. Expand `Show trimmed content` / `Show original` before
   concluding that an address or phone number is absent.
5. A calendar card may show only a room; the original email body or signature may contain the
   street address. Report both if they differ.
6. When asked to check for mail from an employer or contact (e.g. "job offers from @domain"),
   search BOTH the user's inboxes (Gmail and Yahoo) with `from:<domain>` AND a keyword search,
   and verify the sender domain in the opened message before reporting presence/absence. A
   calendar notification body is not an email from the employer. See `references/cdp-page-access.md`
   for the exact search-URL shapes and the commit-verification rules.
7. Posting comments on GitHub (issues/PRs): the composer textarea is a React controlled input —
   setting `.value` via `Runtime.evaluate` does NOT register it (the Comment button stays disabled /
   the text never submits). Instead: focus the textarea (`ta.focus()`), then send real input via CDP
   `Input.insertText` (or `Input.dispatchKeyEvent`), then click the now-enabled 'Comment' button.
   Verify by reloading the page and confirming the text block is present.
8. Driving external AI-chat tabs (OpenRouter room, 1min.ai, chatplayground) for second opinions:
   send the prompt, then harvest the answer by slicing `document.body.innerText` at the unique prompt
   marker. Never return DOM element handles through `js()` — the CDP wrapper throws `Object reference
   chain is too long`; operate on selectors and primitives only. After the send, assert the page body
   actually contains your prompt before harvesting: if it does not, the tab is an unhydrated landing
   (not signed in / chat room not open) and the send silently did nothing.
9. Multi-tab research loops: key saved outputs by the tab URL asserted AT harvest time, never by
   assumed tab index. Tab order changes between CDP connections, so an index-mapped result can be
   junk (e.g. a Gmail tab sitting at index 0 writing into a crypto result file).

10. **Reading GitHub run/PR/check pages and Actions logs when the REST quota is gone.** NEVER report
`API rate limit exceeded` as a blocker or a reason to stop — there are two quota-free routes and one of
them is always enough. Pick the cheapest that answers the question:

    - **Run status, run number, sha, duration, conclusion, PR mergeability, the check list, and the
      failed-step text: use the built-in `browser_exec` tool.** `goto_url(...)` + `wait_for_load()` +
      `js("document.body.innerText")` on `/actions/workflows/<wf>.yml`, `/pull/<n>`, `/pull/<n>/checks`,
      or a run URL costs zero API calls and needs no signed-in profile. This is the default route; only
      fall through to raw CDP below when you need the full multi-MB job log rather than the rendered
      failed step.
    - **Full job logs: CDP on the agent profile.** Actions logs are REST-only, so a drained `core` budget
      makes `gh run view --log-failed` fail while the browser still sees everything the signed-in UI sees.
      Recipe that works:

    ```python
    import json, urllib.request, urllib.parse
    from websockets.sync.client import connect

    BASE = "http://127.0.0.1:9240"
    def newtab(url):
        req = urllib.request.Request(f"{BASE}/json/new?{urllib.parse.quote(url, safe='')}", method="PUT")
        return json.loads(urllib.request.urlopen(req, timeout=15).read())
    def ev(tgt, expr, timeout=40):
        with connect(tgt["webSocketDebuggerUrl"], max_size=None, open_timeout=15) as ws:
            ws.send(json.dumps({"id": 1, "method": "Runtime.evaluate",
                                "params": {"expression": expr, "returnByValue": True}}))
            while True:
                m = json.loads(ws.recv(timeout=timeout))
                if m.get("id") == 1:
                    return m["result"]["result"].get("value")
    ```

    - List failing runs: open `/actions?query=is%3Afailure` (or `?query=branch%3Amain+is%3Afailure`),
      then regex `runs/(\d+)` out of `document.querySelectorAll('a[href*="/actions/runs/"]')`.
    - Per run, take the first `a[href*="/job/"]` href, `location.href = <that>`, wait ~5 s, and read
      `document.body.innerText`. The job page renders the failed step's own output (~3 k chars), which
      contains the assertion text and the `file:line` — enough to diagnose without the zip.
    - Filter locally: `re.search(r"(##\[error\]|AssertionError|Traceback|ModuleNotFound|No such file|denied|FAILED tests/)", line)`.
    - Close each tab (`GET {BASE}/json/close/<id>`) — targets accumulate and every new `/json/list` and
      connect gets slower.
    - Targets created through `PUT /json/new` answer immediately with `websockets.sync` and need no
      Origin suppression; only reusing a target another client already holds needs that dance.
    - **A fresh `/json/new` target can still miss the first `Runtime.evaluate` for ~45 s** while the new
      GitHub page hydrates; that timeout is a loading page, not a wedged browser. Do not restart the
      profile over it — either retry the evaluate after the page settles, or switch to `browser_exec`
      (which waits for load for you). Restarting the profile on a single evaluate timeout is the wrong
      fix and costs you the signed-in session.
    - `gh api` is still the right tool for structured queries (PR bodies, workflow lists). Spend the REST
      budget on those; spend browser calls on pages and logs, which is what drains the budget fastest.

Do not print cookies, tokens, passwords, or full message bodies containing sensitive data. Extract
only the requested fields. See `references/cdp-page-access.md` for the concrete WebSocket pattern and
Yahoo/Gmail search behavior.

Verify output includes `LASTPASS_SERVICE_WORKER: True` and a GitHub login page target.

## If pages won't load

Do not assume the browser is broken. Diagnose in order (full recipe: `references/browser-troubleshooting.md`):
- "Target page, context or browser has been closed" on every navigation -> the agent-profile browser is wedged; restart ONLY that profile's process tree (identify via command line `--user-data-dir=...chrome-agent-profile`, `taskkill /F /T /PID <root>`) and relaunch with the script above. Never kill the user's Default/Yahoo browser.
- `net::ERR_NAME_NOT_RESOLVED` -> host DNS, not the browser. Compare `nslookup <domain>` vs `nslookup <domain> 8.8.8.8`; if the router resolver NXDOMAINs names public DNS resolves, pin the active adapter to 8.8.8.8/1.1.1.1 (`netsh interface ipv4 set/add dnsservers`), flush, and re-verify. The user's other browser can still "work fine" via Chrome Secure DNS (DoH) while the agent profile inherits the broken system resolver.