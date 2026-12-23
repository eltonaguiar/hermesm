---
name: chrome-devtools-mcp
description: Drive user's logged-in Chrome via devtools MCP CLI.
---

# chrome-devtools-mcp — drive the user's real, logged-in Chrome

Use when a task needs the browser the user is actually signed into (GitHub, LinkedIn,
admin panels, anything behind a session). Do NOT launch a Hermes headless Chromium and
then report "not signed in" — it uses a separate profile and will never have the session.

Sibling route: OpenCode Browse CLI (`browse`) drives the same real browsers through the browse extension
(pairing to a chosen browser incl. the agent profile) — see `references/opencode-browse-cli.md`.

## Find the CLI

Installed globally via npm:

```
C:\Users\<user>\AppData\Roaming\npm\node_modules\chrome-devtools-mcp
out/Default/gen/src/bin/chrome-devtools.js      # commands
out/Default/gen/src/bin/chrome-devtools-mcp.js  # MCP server
```

A daemon usually runs already: `node daemon.js --viaCli --auto-connect --no-headless`.
Confirm with `status` before starting anything new.

## Core commands

```bash
cd ~/AppData/Roaming/npm/node_modules/chrome-devtools-mcp
CLI=out/Default/gen/src/bin/chrome-devtools.js

node $CLI status                    # daemon alive? shows pid + socket + args
node $CLI list_pages                # page IDs of the user's real tabs
node $CLI navigate_page <pageId> --type url --url "https://example.com"
node $CLI navigate_page <pageId> --type reload
node $CLI take_snapshot <pageId>    # accessibility snapshot
node $CLI click <pageId> <uid>
node $CLI fill <pageId> <uid> "text"
node $CLI evaluate_script --sourcePath <abs js file> --pageId <n> --format script --output-format json
node $CLI list_console_messages <pageId>
```

`navigate_page` requires the pageId as a positional argument — calling it without one fails
with `pageId: expected number, received null`.

## extract page data with evaluate_script

Write JS to a file and pass `--sourcePath` (avoids shell quoting hell). The file must be an
IIFE that returns JSON-serialisable data:

```js
(() => ({ url: location.href, title: document.title, n: document.querySelectorAll('a').length }))()
```

Then:

```bash
node $CLI evaluate_script --sourcePath "C:/path/extract.js" --pageId 170 --format script --output-format json
```

## The documented agent profile — use this, don't rediscover it

**Profile: `C:\Users\zerou\chrome-agent-profile`** (`C:\ChromeAgentProfile` also exists but is
near-blank — check `Default/Network/Cookies` size, >100 KB means real logins).

**Approved launcher (exists, verified on disk):**
`C:\Users\zerou\repos\findtorontoevents_antigravity.ca\tools\gha_browser\launch_debug_chrome.ps1`
— `-Port 9240 -Refresh` on first use (copies profile contents, clears crash flags), then `-Port 9240`
to reuse. It refuses to copy while Chrome holds the files, by design.

**Or launch directly (no daemon, no MCP needed):**

```powershell
"C:\Program Files\Google\Chrome\Application\chrome.exe" `
  --remote-debugging-port=9240 --user-data-dir="C:\Users\zerou\chrome-agent-profile" `
  --no-first-run --no-default-browser-check --disable-profile-picker about:blank
```

Port map measured 2026-11-29: **9222 = a normal Chrome** (answers `/json/version` with nothing —
reads like "no CDP" but is simply not CDP), **9223/9224/9334 = VS Code forwarders** (accept TCP then
hang to timeout), **9240 = free**. Always probe with the *elapsed time* in mind, not just the status.

Full detail — profile detection, the two raw-CDP bugs (flattened `sessionId`, closing a target
mid-stream), and measured site behaviour: **`references/real-browser-agent-profile.md`**.
Driver: `scripts/cdp_real_browser.py`.

**Key finding:** an HTTP probe and the real browser disagree. `chat.z.ai` looked dead to curl but
works as **Guest** in the browser; deepseek/mistral show login walls with Google one-click. Never
write a chat site off from an HTTP probe alone.

## Pitfalls that waste real time

1. **Port 9222 is usually NOT DevTools.** A `chrome-devtools-mcp` daemon binds it and answers
   `404 Content-Length:0` to `/json/version`. Do not conclude "no debugging port" from that —
   run `chrome-devtools list_pages` instead. Raw CDP HTTP only works on the Hermes profile port
   (written to `<user-data-dir>/DevToolsActivePort`).
2. **Do not trust a stray "controlled by automated test software" banner.** It proves an
   automation client attached, not that CDP HTTP is reachable. Enumerate listeners owned by
   chrome PIDs and probe each, or just use this CLI.
3. **`computer_use` cannot type into Chrome in the background.** `Chrome_WidgetWin_1` drops
   `text_input`, `keystroke` and `mouse_scroll`; every one needs `delivery_mode='foreground'`.
   Setting the address bar with `set_value` works, but the Enter still needs foreground.
   Use chrome-devtools-mcp for navigation instead — it never needs foreground.
4. **Coordinates are double-scaled** in computer_use: passing native bounds clicks ~1.8x too
   far. Pass screenshot-space coordinates (element bounds / bounds_scale).
5. **`head -c N` on the JSON output silently truncates** and looks like a parse failure. Use
   `--output-format json` and parse the whole payload, or raise the limit.
6. **Page ids are not stable.** Any command on a tab the user has closed returns `Error: No page
   found`; `new_page` prints a `## Pages` listing rather than a JSON pageId. Run `list_pages` first
   in every call that is not the first, take the id from the live listing, and never assume the id
   from an earlier turn is still valid.
7. **Each new CDP connection can raise a Chrome approval prompt.** Re-invoking the CLI
   back-to-back to walk a page stacks up "Allow" dialogs the user has to dismiss. Keep one daemon
   (`status` first; it persists across calls), batch every page interaction for a step into a
   single `evaluate_script` that returns all the data at once, and never poll in a tight loop.
   To read many pages, open them with `new_page --background` and collect them in one pass rather
   than navigating repeatedly.
8. **NEVER launch a Chrome instance of your own.** No `--user-data-dir` automation profile, no
   `--remote-debugging-port` launch, no Chrome-for-Testing download, and no enterprise-policy
   suppression that needs a browser restart. Those are the documented ways to kill the consent
   prompt, and they are all off-limits when the user says not to launch Chrome: the whole point of
   this skill is to drive the browser they are already signed into. If the daemon is not running
   or no page is reachable, STOP and ask the user — do not start a browser to work around it.
   The prompt appears per connection to their everyday profile, so the lever available to you is
   the number of connections you open, not the browser's flags. **One thing that is not a launch:**
   a debug Chrome that the user or the fleet script already started answers on its own port, and it
   can be driven over raw CDP with no daemon and no extra profile — see the next section. Probe
   `/json/list` on that port before concluding there is no reachable page.
9. **`list_pages` with no daemon running STARTS one.** `status` saying *"daemon is not running"*
   followed by `list_pages` prints a fresh `about:blank` page — that is a browser you just launched,
   which breaks the never-launch rule above and leaves a stray instance behind. Read `status` first
   and, when it says not running, go straight to probing ports for a Chrome that already exists.
10. **`--sourcePath` needs a NATIVE path, so `/tmp/x.js` fails.** The CLI is a native Windows binary
   and does not see MSYS aliases: writing the extraction script to `/tmp/ext.js` and passing that path
   yields `Unable to read script source from C:\tmp\ext.js: ENOENT`. Write it under a real Windows
   path (`$LOCALAPPDATA/Temp`, the Hermes scratch dir, or `C:/Users/<user>/...`) and pass that same
   form — a bash `cat > /tmp/f.js <<'JS'` heredoc followed by the CLI reading `/tmp/f.js` will always
   disagree about where the file is.

## Daemon down: drive the debug Chrome over raw CDP

`status` reporting *"daemon is not running"* does not mean no browser is usable. A debug Chrome the
user (or `launch_debug_chrome.ps1`) already started answers HTTP on its port, and you can drive it
with a single websocket: no daemon, no MCP, no new Chrome, and one attach instead of many.

```python
import asyncio, json, urllib.request
import websockets  # asyncio client; no daemon needed

PORT = 9240
targets = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/list"))
page = next(t for t in targets if t["type"] == "page" and "github.com" in (t["url"] or ""))

async def run(js):
    async with websockets.connect(page["webSocketDebuggerUrl"], max_size=30_000_000) as ws:
        await ws.send(json.dumps({"id": 1, "method": "Runtime.evaluate", "params": {
            "expression": js, "awaitPromise": True, "returnByValue": True}}))
        while True:
            m = json.loads(await ws.recv())
            if m.get("id") == 1:
                res = m["result"]
                if "exceptionDetails" in res:
                    raise RuntimeError(json.dumps(res["exceptionDetails"])[:400])
                return res["result"]["value"]
```

To read a site the user is not currently on, do not navigate their tab — create a background target
and close it afterwards. The browser-level websocket comes from `/json/version`:

```python
await ws.send(json.dumps({"id": 1, "method": "Target.createTarget",
                          "params": {"url": "about:blank", "background": True}}))
tid = None                       # result.targetId from the reply
# re-read /json/list, attach to the entry whose id == tid, Page.navigate it, evaluate
await ws.send(json.dumps({"id": 9, "method": "Target.closeTarget",
                          "params": {"targetId": tid}}))
```

After `Page.navigate`, poll `document.readyState` — a new target reports `complete` for
`about:blank` before navigation lands, so a single immediate check reads the blank page.

What makes it work:

- **Probe `/json/list`, not `/json/version`.** The list proves a page target exists and tells you its
  origin. Choose a page already on the site you need, so `fetch()` is same-origin and the session
  cookie applies — that is what makes the read free of API quota.
- **One connection, many calls.** Put the loop inside a single `Runtime.evaluate` (an async IIFE that
  returns one JSON string). Opening a connection per page re-attaches and is exactly what stacks
  approval prompts; batching N page reads into one script is the fix.
- **`awaitPromise: True` and `returnByValue: True` together.** Without the first an async IIFE
  returns an unresolved Promise; without the second you get a remote object handle instead of data.
- **Read `exceptionDetails`** or a JS throw looks identical to an empty answer.
- **Raise `max_size`** (the websocket frame cap truncates large HTML payloads silently).

This is the pattern for "keep validating with the REST budget at zero": fetch the site's own pages
and endpoints in-page as the logged-in user, and reserve API calls for writes.

Ready-made: `scripts/read_page_over_cdp.py --url <url> --js-file <native path> [--port N]` (JSON out —
creates a background tab, waits for `readyState === 'complete'`, evaluates once, closes it). The arguments
are FLAGS, not positional. Probe several ports
before concluding nothing is reachable: 9223 is commonly the user's everyday Chrome (a
`github.com/notifications` tab is a good sign, the live session), 9333 is usually VS Code's
renderer, and 9222 often answers nothing at all.

## Relaunching a debug Chrome (popup-free)

When the user WANTS a separate debuggable browser, use the fleet's script rather than hand-rolled
`Copy-Item` snippets: `tools/gha_browser/launch_debug_chrome.ps1` (repo, PR #1152, merged).

```powershell
./launch_debug_chrome.ps1 -Port 9240 -Refresh   # first run: copy profile CONTENTS, clear crash flags, launch, poll /json/version
./launch_debug_chrome.ps1 -Port 9240            # afterwards: reuse the profile and launch
```

Pick a port that is free — 9222 is often already held (a headless instance or the user's own
Chrome), so check `netstat` for 9222/9223/9224/9333 before choosing.

Four causes of the popup storm, all documented in the script header:

1. **Path level.** `Copy-Item ... "User Data" -Destination .chrome-debug-profile -Recurse` puts the
   profile at `.chrome-debug-profile\User Data`, so `--user-data-dir=.chrome-debug-profile` yields a
   BLANK profile (welcome/sign-in/"make default" popups, no logins). Copy the CONTENTS (`User Data\*`).
2. **Crash state.** A copied profile inherits `profile.exit_type = "Crashed"`, so Chrome shows
   "Restore pages?" every launch. Set `exit_type="Normal"`, `exited_cleanly=true`, drop
   `Default/Sessions`, and pass `--disable-session-crashed-bubble --hide-crash-restore-bubble`.
3. **Re-copying on every launch** — slow, and it copies locked Cookies/History while Chrome runs.
4. **Chrome 136+ ignores `--remote-debugging-port` without `--user-data-dir`**, and debugging the
   default profile while Chrome is already running just opens a tab in the existing process, so the
   port never binds.

Never add `--enable-automation` — that is the "controlled by automated test software" banner.

Verifying a profile before trusting it: check `Default/Cookies` exists (size > 0) and that
`Default/Preferences` has `exit_type: Normal`. A profile with `Default/` but **no Cookies** is blank
and will not be logged in — reuse it and you get a signed-out browser.

The script refuses to copy while Chrome holds the files, by design. If Chrome must stay open, you
cannot refresh the profile — say so instead of passing `-SkipRunningCheck` and producing an
inconsistent copy.

## Cancelling a stuck workflow run

`gh run cancel <id>` returns "Request to cancel workflow submitted" immediately, and that
message proves nothing: GitHub only honours a cancel at a step boundary. A run wedged in a
long step (e.g. "Resolve active picks" over millions of rows) keeps reporting `in_progress`
for 20+ minutes after the API accepted the cancel, and any run queued behind it cannot start.

What actually works, as the logged-in user, with no API call: open the run page in a
background target over CDP and click the `Cancel workflow` button with in-page JS —

```js
const b=[...document.querySelectorAll('button')].find(e=>/cancel workflow/i.test(e.innerText||''));
b.click();
```

Synthetic `.click()` DOES work here (unlike the `Delete workflow run` menu item, which needs a
real click or a `take_snapshot` uid). Give the page ~1s to render before looking for the button —
a fresh target can report `readyState: complete` while the Actions UI is still mounting, so poll
for the button instead of querying once. Then poll `gh run view <id> --json status` to confirm:
the status flips to `completed / cancelled` within ~60-80s, which is also the signal that the
queued run has started.

## Deleting workflow runs

There IS a browser route — do not claim otherwise. On a run page the **"…" menu carries "Delete workflow run"**
(confirm dialog: "Are you sure you want to permanently delete this workflow run? This action cannot be undone."),
and the page also exposes **"Delete all logs"**, which drops logs but keeps the run record.

Prefer the API for bulk work — `DELETE /repos/{owner}/{repo}/actions/runs/{id}` handles dozens of runs quickly
and is what a purge script should use. Reach for the UI when the API budget is exhausted (a 5,000/hr core limit
is easy to burn while auditing), or when you want logs gone but the run kept.

Note from a live probe: on the run page the scripted `summary.px-0` click surfaced only *Delete all logs* in the
DOM; the run-level item sits behind a menu that a synthetic click may not open. Use a real click (or
`click_at` with coordinates) rather than assuming a JS `.click()` reveals it.

## Reading CI failures fast

0. **Check which browser is signed in before reading any log.** A public run page renders perfectly
   without a session, so the page looking right proves nothing: on a signed-out profile the job page
   shows `Sign in to view logs` as a link to `/login?return_to=...`, while a `signed_in` heuristic
   built from profile markup can still return true. Test the artefact you actually need. Probe
   `/json/list` on several ports and pick the one holding a `github.com` page — 9223 is commonly the
   user's everyday Chrome, with a `github.com/notifications` tab — then drive that over raw CDP with a
   background target (previous section). The CLI daemon's tab and the user's browser are different
   sessions; the daemon one may be signed out while theirs is signed in.

1. `navigate_page <id> --type url --url "https://github.com/<o>/<r>/actions?query=is%3Afailure"`
2. `evaluate_script` over `a[href*="/actions/runs/"]`, taking `closest('li').innerText` for the
   run name, conclusion, trigger and duration.
3. **Get the failure message from the run page's Annotations region via `take_snapshot`, not from
   the log body.** The accessibility tree exposes it as plain text, e.g.
   `"The action 'Commit results' has timed out after 30 minutes."` — enough to name the cause
   without any log access. Snapshot the run page and grep for `Annotations`, `error`, `cancelled`.
4. **Raw logs: the run/job paths are dead, the SUITE path works.** `/actions/runs/{id}/logs` and
   `/actions/runs/{id}/job/{job}/logs` return 404 even with a real session, and the job HTML
   carries step *names* only. But the authenticated run page exposes
   `/{o}/{r}/suites/{suite_id}/logs?attempt=1` in its DOM — navigate to it and Chrome downloads
   `logs_<suite_id>.zip` holding every job's logs, byte-identical to the API archive (verified:
   17,587 bytes / 11 entries) with **zero API calls**. Find it with
   `document.querySelectorAll('a[href*="/suites/"]')` — no clicking, no gear menu. That is the
   route to use when the REST budget is exhausted.
   For one job's continuous log, "View raw logs" opens a `job-logs.txt` Azure blob URL that plain
   curl fetches while its SAS is valid (~10 min). The path is stable per job but the URL cannot be
   derived — `sig=` is an HMAC you cannot mint — so never build a bulk pipeline on it.
5. **A freshly loaded job page has ZERO log-line nodes — read `innerText`, not the log classes.**
   `document.querySelectorAll('.js-log-line, [data-testid="log-line"], .log-line')` returns 0 until a
   step is expanded, so a DOM scraper reports an empty log while the page is perfectly fine (measured:
   `rendered_log_lines: 0`, yet 424 text lines present). Fall back to `document.body.innerText` and
   filter it for `FAILED|ERROR|AssertionError|Traceback|exit code|denied|not found`, then drop the
   trailing step/duration list. That single read recovers the real failure block — full pytest
   assertion text included — without touching the API.
6. **Ready-made scripts:** `scripts/read_log_cdp.py` (job or run URL in, filtered log out) and
   `scripts/read_actions_list.py` (Actions query URL in, run rows out). Both open a background tab on
   the given port, wait for load, evaluate once, and close the tab — one connection, no approval
   prompt storm.

### Harvesting LinkedIn job results without 60 navigations

A job search page exposes every card as `a[href*="/jobs/view/"]` (60 per page) whether or not the
tab is signed in, so extract cards first and take the numeric id off the end of the href
(`-4494962342`). The card markup differs between the signed-in and public views: the public one
uses `.base-search-card__title/__subtitle` and `.job-search-card__location`, the signed-in one uses
`.job-card-list__title`, `.artdeco-entity-lockup__subtitle`. Try both selectors; do not conclude
"no results" from one of them returning 0 when `/jobs/view/` links are present.

Then read each posting body with an in-page `fetch`, not a navigation:

```js
const r = await fetch('/jobs-guest/jobs/api/jobPosting/' + id,
                      {headers: {accept: 'text/html'}, credentials: 'include'});
const doc = new DOMParser().parseFromString(await r.text(), 'text/html');
const text = (doc.querySelector('.show-more-less-html__markup, .description__text') || doc.body)
             .innerText.replace(/\s+/g, ' ');
```

Same-origin, uses the session cookie, one connection for all postings, and the description HTML is
the same as the job page. Serialize with ~300ms between requests; 60 parallel fetches look like
scraping and start failing. Expect roughly a quarter of the ids to come back empty on the first
pass - re-run just those ids instead of declaring the scan complete.

Search-query trap: a bare vendor name returns THAT COMPANY's own openings (searching "ServiceNow"
returns ServiceNow-the-vendor's sales roles, not ServiceNow-platform jobs). Query role phrases
instead - "ServiceNow developer", "ServiceNow administrator", "ServiceNow analyst" - and dedupe on
the job id, since the same posting appears under several phrases.

**Indeed does not use `/jobs/view/`.** Its cards link through `a[data-jk]` with `/rc/clk` hrefs, and
the job key lives in `data-jk` — anchor-on-`/viewjob` finds nothing and reads as an empty page. Build
`https://<country>.indeed.com/viewjob?jk=<key>` from the attribute. Its cards usually carry NO date
text, so `posted` comes back null for most rows: leave it null and say so rather than inferring one,
because an undated row is dropped downstream instead of mis-dated. Pagination is also a dead end —
`&start=10` returned zero cards on every query, and LinkedIn's `start=25` returned only ids already
captured on page 1 — so treat page 1 per phrase as the real yield and do not report a "full scan".

**Verify relevance from the posting body, not from the title or the query that found it.** A role-phrase
search returns adjacent products and generic titles: an "BMC Consultant" came back on a ServiceNow
query and was BMC Remedy/Helix on inspection, while a bare "Platform Architect" did mention ServiceNow.
Batch the bodies through one in-page fetch loop that returns, per id, `{status, matches: /<keyword>/i.test(html)}`,
and drop the rows that fail — that single extra pass is what makes a harvested list trustworthy enough
to act on.

**A WAF answers 412 to requests with no User-Agent, and an empty body reads like the site being down.**
Before concluding a host is blocked, retry with a browser UA — `{"User-Agent": "Mozilla/5.0 ... Chrome/140.0 Safari/537.36"}` —
which turned a 412/0-byte response into a normal 200 on every path of that host. Same rule for
per-URL spot checks: LinkedIn returns 200 for some ids and 429 for others purely from request pacing,
so a mixed result is throttling, not bad data.

### Never base a write on raw.githubusercontent.com

`https://raw.githubusercontent.com/...` is CDN-cached for minutes after a commit. Reading it to
build the NEXT write is a lost-update bug: the file you read is behind HEAD, so your write silently
drops every row committed since the cache was filled. This happened for real - a 4 MB `jobs.json`
was written twice from a stale raw read, and the second write reverted rows the first had just
added (they only survived because the hourly scanner had also picked them up).

For anything you are about to write: read the live blob through the API at the commit you are
parenting on - `gh api repos/{o}/{r}/contents/<path>?ref=<sha> --jq .sha` then
`gh api repos/{o}/{r}/git/blobs/<blob> --jq .content | base64 -d` - and re-read immediately before
the ref update, retrying on conflict. Use raw ONLY for read-only checks, and even then treat a
just-pushed file as unreadable for a few minutes.

Corollary for large files: the contents API returns `encoding: "none"` and an EMPTY `content` for
files over ~1 MB, so a `base64 -d` of it yields nothing and `json.loads` raises on an empty string.
That is not a bad branch or a permissions problem - use the Git Data API (blob -> tree -> commit ->
ref) for those.

### Reading a live file without spending API quota

Navigate a tab to `https://raw.githubusercontent.com/<o>/<r>/<branch>/<path>` and read
`document.body.innerText`. This gives the current committed file with no API call, which is the
cheap way to check whether a fix is already present on `main` before patching it.

### Driving controls that ignore synthetic clicks

`take_snapshot` reports the real accessible names (`button "More actions for workflow run 6942"`,
`menuitem "Delete workflow run" keyshortcuts="d"`). Click by **uid** from the snapshot; a JS
`.click()` on a `<summary>` frequently fails to open React menus while `click <pageId> <uid>`
succeeds. After any destructive menu is opened, reload the page so nothing is left armed.

### Parallel tabs

`new_page <url> --background` opens an extra tab and returns its pageId; `list_pages` shows them
all. Use several tabs to read N workflow/run pages in one pass — that is cheap and API-free, and
it is how to check many run states while the core quota is exhausted.
