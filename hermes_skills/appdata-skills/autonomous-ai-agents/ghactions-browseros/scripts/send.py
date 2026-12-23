#!/usr/bin/env python3
"""Send one instruction to the BrowserOS chat, for manual steering.

  python send.py "PHASE 2: list the remaining scheduled workflows ..."

Refuses while the agent is running unless --force (an interrupt loses the current turn).
"""
import json
import os
import sys
import time

import websocket

CDP = os.environ.get("BROWSEROS_CDP", "http://127.0.0.1:9100")
RUNNING_JS = "[...document.querySelectorAll('button')].some(b=>/^stop$/i.test((b.innerText||'').trim()))"


def conn(ws):
    ws = websocket.create_connection(ws, timeout=20, suppress_origin=True)
    counter = {"n": 0}

    def call(method, **params):
        counter["n"] += 1
        ws.send(json.dumps({"id": counter["n"], "method": method, "params": params}))
        while True:
            msg = json.loads(ws.recv())
            if msg.get("id") == counter["n"]:
                return msg

    def ev(expr):
        res = call("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
        return res.get("result", {}).get("result", {}).get("value")

    return ws, call, ev


def main():
    if len(sys.argv) < 2:
        print("usage: send.py <instruction> [--force]")
        return 2
    text = sys.argv[1]
    force = "--force" in sys.argv
    import urllib.request
    panels = [t for t in json.loads(urllib.request.urlopen(CDP + "/json/list", timeout=5).read())
              if "sidepanel.html" in str(t.get("url"))]
    best, best_len = None, -1
    for t in panels:
        ws, call, ev = conn(t["webSocketDebuggerUrl"])
        n = len(ev("document.body.innerText") or "")
        ws.close()
        if n > best_len:
            best, best_len = t, n
    if not best:
        print("no browseros chat panel found")
        return 1
    ws, call, ev = conn(best["webSocketDebuggerUrl"])
    if ev(RUNNING_JS) and not force:
        print("agent is running - wait for idle or pass --force")
        ws.close()
        return 1
    ev("(()=>{const t=document.querySelector('textarea');if(t)t.focus();})()")
    call("Input.insertText", text=text)
    time.sleep(0.3)
    for kind in ("keyDown", "char", "keyUp"):
        params = {"type": kind, "key": "Enter", "code": "Enter",
                  "windowsVirtualKeyCode": 13, "nativeVirtualKeyCode": 13}
        if kind == "char":
            params["text"] = "\r"
        call("Input.dispatchKeyEvent", **params)
    time.sleep(0.8)
    print("left in box:", repr(ev("(()=>{const t=document.querySelector('textarea');return t?t.value:'';})()")))
    ws.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
