"""Extract the failing-run list from GitHub's Actions page in the user's real Chrome.

Cross-checks an API-derived failure list against what the UI actually shows. Remember the UI lists
HISTORY (every failure, including superseded ones) while a correct "still broken" check is the
latest run per workflow — expect the UI to show more, and verify each extra against its latest run.

Usage: python read_actions_list.py "<actions query url>" [port]
"""
import asyncio
import json
import sys
import time
import urllib.request

import websockets

URL = sys.argv[1]
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 9223

EXTRACT = r"""
(() => {
  const out = [];
  document.querySelectorAll('a[href*="/actions/runs/"]').forEach(a => {
    const li = a.closest('li');
    if (!li) return;
    const t = li.innerText.replace(/\s+/g, ' ').trim();
    const m = t.match(/#(\d+)/);
    const time = (t.match(/(\w{3} \d{1,2}, \d{1,2}:\d{2} [A-Z]{2,4}|\d+ (?:second|minute|hour)s? ago)/) || [])[0] || '';
    if (!out.some(o => o.href === a.getAttribute('href'))) {
      out.push({ name: (a.innerText || '').trim().slice(0, 50), run: m ? m[1] : '',
                 text: t.slice(0, 150), time: time, href: a.getAttribute('href') });
    }
  });
  const count = (document.body.innerText.match(/([\d,]+)\+? workflow run results/) || [])[1] || '';
  return JSON.stringify({ url: location.href, count_label: count, rows: out.slice(0, 60) });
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
                deadline = time.time() + 60
                while time.time() < deadline:
                    await pws.send(json.dumps({"id": 9, "method": "Runtime.evaluate",
                                               "params": {"expression": "document.readyState",
                                                          "returnByValue": True}}))
                    while True:
                        m = json.loads(await pws.recv())
                        if m.get("id") == 9:
                            st = m["result"]["result"].get("value")
                            break
                    if st == "complete":
                        break
                    await asyncio.sleep(0.5)
                await asyncio.sleep(5)
                await pws.send(json.dumps({"id": 10, "method": "Runtime.evaluate",
                                           "params": {"expression": EXTRACT, "returnByValue": True}}))
                while True:
                    m = json.loads(await pws.recv())
                    if m.get("id") == 10:
                        res = m["result"]
                        print(res["result"]["value"] if "exceptionDetails" not in res
                              else "JS ERROR: " + json.dumps(res["exceptionDetails"])[:300])
                        break
        finally:
            await ws.send(json.dumps({"id": 3, "method": "Target.closeTarget",
                                      "params": {"targetId": tid}}))


asyncio.run(main())
