# Verifying a fetch-driven dashboard page locally, then on the live URL

A page whose table is rendered by JS from `data/*.json` can 200 while showing nothing — a 404 on the data
file, a JS error after the first `render()`, or a panel that only works with a row object. Assert the DOM.

## 1. Serve the repo (not a build output)

```python
import subprocess, os, time
PY = r"C:\Users\zerou\AppData\Local\Programs\Python\Python314\python.exe"
env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")}
srv = subprocess.Popen([PY, "-m", "http.server", "8811", "--bind", "127.0.0.1"],
                       cwd=REPO, stdout=log, stderr=log, env=env,
                       creationflags=0x08000000)          # CREATE_NO_WINDOW
```

Probe the three paths the page depends on before opening a browser: `index.html`, `data/<table>.json`,
`data/<derived>.json` — each must be 200, otherwise you are debugging the browser for a 404.
Kill it with `taskkill /PID <pid> /F` when done (write the pid to a file; the kernel may restart).

## 2. Drive the agent Chrome over CDP

The agent profile listens on `http://127.0.0.1:9240`. Two details decide whether the connection works:

- `websocket.create_connection(ws_url, suppress_origin=True)` — the browser rejects a socket that carries
  an `http://127.0.0.1` Origin header with `403 Rejected an incoming WebSocket connection`.
- open the page with `PUT /json/new?<url-encoded url>`; `Page.navigate` on a reused tab can leave you on
  `about:blank`. Ignore a `Runtime.enable` timeout and send `Runtime.evaluate` directly.

```python
import json, urllib.request, urllib.parse, websocket
req = urllib.request.Request("http://127.0.0.1:9240/json/new?" +
        urllib.parse.quote(url, safe=":/?=&"), method="PUT")
tab = json.loads(urllib.request.urlopen(req, timeout=20).read().decode())
ws = websocket.create_connection(tab["webSocketDebuggerUrl"], suppress_origin=True, timeout=30)

def ev(expr, mid=1):
    ws.send(json.dumps({"id": mid, "method": "Runtime.evaluate",
                        "params": {"expression": expr, "returnByValue": True, "awaitPromise": True}}))
    while True:
        m = json.loads(ws.recv())
        if m.get("id") == mid:
            r = m.get("result", {}).get("result", {})
            return r.get("value", r.get("description"))
```

## 3. Assert behaviour, not presence

Wait until the table has rows (`document.querySelectorAll('#tbl tbody tr').length` above the expected
threshold) instead of `sleep`-ing a fixed time, then check each claim you intend to report:

- row count (and that it equals 2x the row count when every row carries a hidden detail row);
- every toggle is enabled once the derived JSON loads (`button.twist[disabled]` == 0);
- clicking a toggle for a known slug leaves `tr.detail-row[data-detail="<slug>"]` visible and its
  `innerText` containing the expected purpose sentence and job count;
- a second click hides it again;
- clicking a sort header keeps the open panel open (state is keyed by slug, not by index);
- a row with no stored source renders the honest "not captured" text rather than throwing.

`Page.captureScreenshot` -> `vision_analyze` is the layout check (overlap, cut-off text) that DOM
assertions cannot see.

## 4. Re-assert on the published URL

After the Pages run for your sha reports `success`, open `https://<user>.github.io/<repo>/` in the same
CDP session and re-run the assertions. This is the difference between "the deploy succeeded" and "the
feature is live"; it also catches a cached old build serving while the run is green.
