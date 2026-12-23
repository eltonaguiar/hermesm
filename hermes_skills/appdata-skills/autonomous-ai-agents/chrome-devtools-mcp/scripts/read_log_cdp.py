"""Read an authenticated GitHub Actions job log in the user's real Chrome, over raw CDP.

Use when the CLI daemon's tab is signed out (job page shows "Sign in to view logs") but the user's
everyday Chrome (commonly port 9223) holds the session. Opens a BACKGROUND tab so whatever the user
is viewing is untouched, waits for the log viewer, extracts the log text, then closes the tab.

Usage: python read_log_cdp.py <job_or_run_url> [port]
"""
import asyncio
import json
import sys
import time
import urllib.request

import websockets

URL = sys.argv[1]
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 9223

# The collapsed job page renders ZERO .js-log-line nodes, so read body text and filter it.
EXTRACT = r"""
(() => {
  const lines = [...document.querySelectorAll('.js-log-line, [data-testid="log-line"], .log-line')];
  let text = lines.length ? lines.map(n => n.innerText).join('\n') : document.body.innerText;
  const clean = text.split('\n').map(s => s.replace(/^\S*\d{4}-\d\d-\d\dT[\d:.]+Z\s*/, '').trim());
  const bad = clean.filter(l => /FAILED|ERROR|Error:|error:|AssertionError|Traceback|exit code|failed,|not found|denied/i.test(l));
  return JSON.stringify({
    url: location.href,
    title: document.title,
    needs_signin: /Sign in to view logs/i.test(document.body.innerText),
    rendered_log_lines: lines.length,
    total_lines: clean.length,
    failures: bad.slice(0, 15),
    tail: clean.slice(-15)
  });
})()
"""


def targets():
    return json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/list", timeout=5))


async def main():
    ver = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/version", timeout=5))
    async with websockets.connect(ver["webSocketDebuggerUrl"], max_size=60_000_000) as ws:
        await ws.send(json.dumps({"id": 1, "method": "Target.createTarget",
                                  "params": {"url": "about:blank", "background": True}}))
        while True:
            m = json.loads(await ws.recv())
            if m.get("id") == 1:
                tid = m["result"]["targetId"]
                break
        page_ws = None
        for _ in range(40):
            for t in targets():
                if t.get("id") == tid:
                    page_ws = t.get("webSocketDebuggerUrl")
            if page_ws:
                break
            time.sleep(0.25)
        try:
            async with websockets.connect(page_ws, max_size=60_000_000) as pws:
                await pws.send(json.dumps({"id": 1, "method": "Page.enable"}))
                await pws.send(json.dumps({"id": 2, "method": "Page.navigate", "params": {"url": URL}}))
                deadline = time.time() + 75
                while time.time() < deadline:
                    await pws.send(json.dumps({"id": 9, "method": "Runtime.evaluate",
                                               "params": {"expression": "document.readyState",
                                                          "returnByValue": True}}))
                    st = None
                    while True:
                        m = json.loads(await pws.recv())
                        if m.get("id") == 9:
                            st = m["result"]["result"].get("value")
                            break
                    if st == "complete":
                        break
                    await asyncio.sleep(0.5)
                await asyncio.sleep(6)  # let the log viewer fetch and render
                await pws.send(json.dumps({"id": 10, "method": "Runtime.evaluate",
                                           "params": {"expression": EXTRACT, "awaitPromise": True,
                                                      "returnByValue": True}}))
                while True:
                    m = json.loads(await pws.recv())
                    if m.get("id") == 10:
                        res = m["result"]
                        if "exceptionDetails" in res:
                            print("JS ERROR:", json.dumps(res["exceptionDetails"])[:400])
                        else:
                            print(res["result"]["value"])
                        break
        finally:
            await ws.send(json.dumps({"id": 3, "method": "Target.closeTarget",
                                      "params": {"targetId": tid}}))


asyncio.run(main())
