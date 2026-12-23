# CDP page access for the authenticated profile

Use this when the agent profile is already open on CDP port 9240 and you need to read or navigate a
logged-in page. It avoids a second browser and keeps the user's own profile untouched.

## Minimal client

```python
import json, time, websocket

ws = websocket.create_connection(
    "ws://127.0.0.1:9240/devtools/page/<target-id>", timeout=20
)
seq = 0

def call(method, params=None):
    global seq
    seq += 1
    ws.send(json.dumps({"id": seq, "method": method, "params": params or {}}))
    while True:
        msg = json.loads(ws.recv())
        if msg.get("id") == seq:
            return msg

def js(expression):
    r = call("Runtime.evaluate", {
        "expression": expression,
        "returnByValue": True,
        "awaitPromise": True,
    })
    return r.get("result", {}).get("result", {}).get("value")

js("document.body.innerText")
```

Find the target ID with:

```bash
curl -s http://127.0.0.1:9240/json/list
```

Pick an entry whose `type` is `page` and whose URL matches the site. Do not attach to an iframe or an
ad frame.

## When the connection or a command hangs

- **`WebSocketBadStatusException: Handshake status 403 Forbidden`** — Chrome rejects the Origin the
  client sends. Pass `suppress_origin=True` to `websocket.create_connection` (or launch Chrome with
  `--remote-allow-origins`); the same URL then connects.
- **Commands time out with no reply** — that page target is already attached to another client (a
  DevTools window, another agent). Do not raise timeouts in a loop; create your own target:
  `PUT http://127.0.0.1:9240/json/new?<url-encoded-url>` (urllib with `method="PUT"`) returns JSON
  with a fresh `id`/`webSocketDebuggerUrl`, and reads from it answer in milliseconds. Close it when
  done so the profile does not accumulate tabs.
- **Poll, never sleep-once.** Immediately after `/json/new` the target is `about:blank`; poll
  `document.readyState` until `complete` and then assert `location.href` holds the URL you asked for
  before reading `innerText` — a read taken during navigation returns an empty string, which looks
  like an empty page.

## Navigation and waits

`Page.navigate` returns before client-side rendering finishes. Sleep 4–6 seconds, then poll
`location.href`, `document.title`, and a body marker such as `Conversations` or `Messages`. Prefer a
bounded poll to a single fixed sleep when the page is slow.

## Yahoo Mail

Search URL shape:

```text
https://mail.yahoo.com/n/search/keyword=<url-encoded-query>
```

Behavior and pitfalls:

- A search with one match can redirect straight to `/messages/<id>`; that is a thread, not a result
  list. Read it, then navigate back if you need other matches.
- Message rows are `div[data-test-id="message-list-item"]` — NOT `li` and NOT the child
  `message-subject`/`message-from`/`message-snippet`/`message-date` test-ids (which do not exist).
  Each row's `innerText` contains everything (sender line including the raw address, subject with
  `Fw:`/`Re:` prefixes, date); extract the address with a regex from the row text instead of child
  selectors. Click the row's inner `[role="link"]`; clicking the outer container may only select it.
- `document.body.innerText` includes the sidebar and collapsed message summaries. Start reading at
  `Conversations`/`Messages` and stop at `Side Section` to avoid noise.
- A collapsed message shows a one-line snippet. Click `Show trimmed content` and re-read before
  saying a field is absent.
- Search is literal-ish: `from:toronto.ca` may also return display-name matches and automated City
  senders; verify the actual sender in the opened message.
- The `n/search/keyword=<encoded-query>` URL commits reliably even when typing into the box fails
  (Enter can be swallowed or open a composer). A query with a single match may redirect straight to
  `/messages/<id>` — that is a thread, not a result list.
- Recruiter/application threads may exist on only ONE of the user's inboxes (e.g. Yahoo, not
  Gmail) — when asked to check for employer emails or job offers, search BOTH accounts before
  reporting zero matches.

## Gmail

Search URL shape (per signed-in account):

```text
https://mail.google.com/mail/u/0/#search/<url-encoded-query>
https://mail.google.com/mail/u/1/#search/<url-encoded-query>
```

Behavior and pitfalls:

- **Hash navigation alone does NOT reliably commit a search.** `Page.navigate` to
  `#search/...` can leave the previous inbox rendered (rows look like results but are stale) or
  land on the search URL with zero rows. After navigating, wait ~15s, then verify the committed state
  by reading the main pane `[role=main]` innerText, NOT the `tr.zA` rows: stale inbox rows can
  persist even when the URL holds your query, so row content is not proof the search committed.
  Ground truth is the pane's summary line — `Showing most relevant …` / `N–M of many` when matches
  exist, or `No messages matched your search` for a genuine zero. A `from:<domain>` query that
  matches nothing shows that empty marker; a stale page shows the old inbox rows.
- Do not drive Gmail search by synthesizing key presses: per-character `Input.dispatchKeyEvent`
  into the search box can trigger compose/shortcut actions instead of searching, and the classic
  `input[aria-label="Search mail"]` selector does not exist in the newer UI. Prefer the
  `#search/<encoded-query>` URL and read the committed pane as above.
- The classic `input[aria-label="Search mail"]` box does not exist in the newer Gmail UI (only
  "Ask Gmail" / "Search Studio" inputs) — do not rely on typing into a search input; use the
  hash-URL + reload flow.
- Search results use `tr.zA`; click the row, then wait for the thread URL and message body.
- A calendar invitation can render only an event card with a room name. Open the original message or
  `Show original` to find the street address; do not infer it from the room alone.
- `from:(domain)` returns ONLY mail whose sender address is in that domain; a keyword search
  (e.g. `toronto.ca`) also returns third-party mail that merely mentions the domain (job-board
  postings naming an employer, newsletters from a city). When monitoring for "emails from an
  employer/city", run BOTH: `from:` proves direct sender mail, keyword finds mentions — and
  remember recruiter threads often live in only one of the user's inboxes, so search both Yahoo
  and Gmail before reporting zero.
- Gmail accounts are separate sessions; check every `u/<n>` identity the user mentions.

## Extracting contact details

Search the full message text for a phone regex and read the surrounding label:

```text
\b(?:\+?1[ .-]?)?\(?\d{3}\)?[ .-]?\d{3}[ .-]?\d{4}\b
```

Do not attribute a number to the sender just because it appears in the same thread. Check whether the
label names the sender, a proctor, a receptionist, or a signature. If the body and signature disagree
on a postal code or suite, report both and say which part of the email each came from.
