#!/usr/bin/env python3
"""Read one page from an already-running debug Chrome over raw CDP. No daemon, no new browser.

Probes the usual debug ports, creates a BACKGROUND tab (so the user's own tabs are never
navigated), waits for the document to finish loading, evaluates one expression and closes the
tab. Every read happens as the logged-in user, which is what makes it free of API quota.

Usage:
    python read_page_over_cdp.py --url https://github.com/o/r/actions \
        --js "(() => document.title)()"
    python read_page_over_cdp.py --url https://example.com --js-file extract.js --port 9223

The JS argument must be an expression that returns JSON-serialisable data (wrap a body in
(() => { ... })()). Pass --js-file when the script has quotes/backslashes that a shell would eat.

Needs: pip install websockets
"""
import argparse
import asyncio
import json
import sys
import urllib.request

PORTS = [9223, 9240, 9224, 9222, 9333]


def find_port(explicit=None):
    """Return (port, browser_ws) for the first debug port that answers /json/version."""
    for port in ([explicit] if explicit else PORTS):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=3) as r:
                info = json.load(r)
            return port, info["webSocketDebuggerUrl"]
        except Exception:
            continue
    return None, None


async def read(port, browser_ws, url, expr, timeout_s=45):
    import websockets

    # 1. background tab, so the user's active tab is untouched
    async with websockets.connect(browser_ws, max_size=30_000_000) as ws:
        await ws.send(json.dumps({"id": 1, "method": "Target.createTarget",
                                  "params": {"url": "about:blank", "background": True}}))
        tid = None
        while tid is None:
            msg = json.loads(await ws.recv())
            if msg.get("id") == 1:
                if "error" in msg:
                    raise RuntimeError(f"createTarget failed: {msg['error']}")
                tid = msg["result"]["targetId"]

    try:
        targets = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=5))
        page = next(t for t in targets if t.get("id") == tid)

        async with websockets.connect(page["webSocketDebuggerUrl"], max_size=30_000_000) as ws:
            counter = [0]

            async def cmd(method, params=None):
                counter[0] += 1
                mine = counter[0]
                await ws.send(json.dumps({"id": mine, "method": method, "params": params or {}}))
                while True:
                    msg = json.loads(await ws.recv())
                    if msg.get("id") == mine:
                        if "error" in msg:
                            raise RuntimeError(f"{method}: {msg['error']}")
                        return msg.get("result", {})

            await cmd("Page.enable")
            await cmd("Page.navigate", {"url": url})

            # a fresh target reports 'complete' for about:blank before navigation lands
            deadline = asyncio.get_event_loop().time() + timeout_s
            while asyncio.get_event_loop().time() < deadline:
                await asyncio.sleep(0.75)
                state = await cmd("Runtime.evaluate",
                                  {"expression": "document.readyState", "returnByValue": True})
                if state["result"].get("value") == "complete":
                    break
            await asyncio.sleep(1.0)

            res = await cmd("Runtime.evaluate", {"expression": expr, "awaitPromise": True,
                                                 "returnByValue": True})
            if "exceptionDetails" in res:
                raise RuntimeError("JS threw: " + json.dumps(res["exceptionDetails"])[:500])
            return res["result"].get("value")
    finally:
        async with websockets.connect(browser_ws) as ws:
            await ws.send(json.dumps({"id": 9, "method": "Target.closeTarget",
                                      "params": {"targetId": tid}}))
            await asyncio.sleep(0.3)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--js", default="(() => ({url: location.href, title: document.title}))()")
    ap.add_argument("--js-file")
    ap.add_argument("--port", type=int)
    args = ap.parse_args()

    expr = open(args.js_file, encoding="utf-8").read() if args.js_file else args.js

    port, browser_ws = find_port(args.port)
    if not port:
        sys.exit("no debug Chrome answered on " + ", ".join(map(str, [args.port] if args.port else PORTS))
                 + " - do NOT launch one; ask the user or use launch_debug_chrome.ps1")

    value = asyncio.run(read(port, browser_ws, args.url, expr))
    print(json.dumps(value, indent=2) if not isinstance(value, str) else value)


if __name__ == "__main__":
    main()
