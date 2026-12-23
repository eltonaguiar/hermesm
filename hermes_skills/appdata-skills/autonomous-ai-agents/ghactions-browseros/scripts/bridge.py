#!/usr/bin/env python3
"""Drive a BrowserOS side-panel agent over CDP: pin the chat, dismiss modals, send queued tasks.

Hard-won details, each of which caused a real failure:
  * five sidepanel targets exist - pin ONE by id (panel.json), or you type into one and verify another
  * blocking modals ("Connect apps", "Take our survey") stop the chat accepting prompts - dismiss first
  * Enter does not always submit; click Send and verify the textarea CLEARS
  * a failed send must be re-queued, never dropped

State on disk: transcript.txt, queue.json, panel.json, bridge.log
Launch detached: CREATE_NO_WINDOW|DETACHED_PROCESS|CREATE_NEW_PROCESS_GROUP
"""
import hashlib
import json
import os
import time
import urllib.request

import websocket

BASE = os.path.dirname(os.path.abspath(__file__))
TR = os.path.join(BASE, "transcript.txt")
QUEUE = os.path.join(BASE, "queue.json")
PIN = os.path.join(BASE, "panel.json")
CDP = os.environ.get("BROWSEROS_CDP", "http://127.0.0.1:9100")
POLL = int(os.environ.get("BROWSEROS_POLL_S", "20"))
IDLE_POLLS = int(os.environ.get("BROWSEROS_IDLE_POLLS", "2"))

RUNNING = "[...document.querySelectorAll('button')].some(b=>/^stop$/i.test((b.innerText||'').trim()))"
DIALOG = "document.querySelectorAll('[role=dialog],[role=alertdialog]').length"
BOX = "(()=>{const t=document.querySelector('textarea');return t?t.value:null;})()"
SURVEY = "/Take our survey|3-minute survey/i.test(document.body.innerText)"
# Order matters: "Maybe Later" only defers the survey; "Don't show this again" suppresses it.
DISMISS_JS = ("(()=>{const b=[...document.querySelectorAll('button')];"
              "const pick=re=>b.find(x=>re.test((x.innerText||'')));"
              "const c=pick(/don'?t show this again/i)||pick(/maybe later/i)||pick(/no thanks|not now/i);"
              "if(c){c.click();return c.innerText.trim();}return '';})()")


def log(msg):
    with open(os.path.join(BASE, "bridge.log"), "a", encoding="utf-8") as fh:
        fh.write("%s %s\n" % (time.strftime("%H:%M:%S"), msg))


class C:
    def __init__(self, url):
        self.ws = websocket.create_connection(url, timeout=20, suppress_origin=True)
        self.n = 0

    def call(self, method, **params):
        self.n += 1
        self.ws.send(json.dumps({"id": self.n, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == self.n:
                return msg

    def ev(self, expr):
        res = self.call("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
        return res.get("result", {}).get("result", {}).get("value")

    def close(self):
        try:
            self.ws.close()
        except Exception:
            pass


def targets():
    return [t for t in json.loads(urllib.request.urlopen(CDP + "/json/list", timeout=5).read())
            if "sidepanel.html" in str(t.get("url"))]


def pinned():
    tid = None
    if os.path.exists(PIN):
        try:
            tid = json.load(open(PIN)).get("id")
        except Exception:
            tid = None
    for t in targets():
        if tid and t["id"] == tid:
            return t
    best, best_len = None, -1
    for t in targets():
        try:
            c = C(t["webSocketDebuggerUrl"])
            n = len(c.ev("document.body.innerText") or "")
            c.close()
        except Exception:
            continue
        if n > best_len:
            best, best_len = t, n
    if best:
        json.dump({"id": best["id"], "url": best["url"]}, open(PIN, "w"))
    return best


def dismiss(c):
    changed = False
    for _ in range(2):
        if c.ev(DIALOG):
            for kind in ("keyDown", "keyUp"):
                c.call("Input.dispatchKeyEvent", type=kind, key="Escape", code="Escape",
                       windowsVirtualKeyCode=27, nativeVirtualKeyCode=27)
            time.sleep(0.5)
            changed = True
        if c.ev(SURVEY):
            clicked = c.ev(DISMISS_JS)
            if clicked:
                log("dismissed survey via %r" % clicked)
                time.sleep(0.5)
                changed = True
    return changed


def send(c, text):
    dismiss(c)
    for attempt in (1, 2):
        if c.ev(BOX):  # stale draft (often a lone newline) keeps Send disabled
            c.ev("(()=>{const t=document.querySelector('textarea');if(t){t.value='';"
                 "t.dispatchEvent(new Event('input',{bubbles:true}));}})()")
            time.sleep(0.3)
        c.ev("(()=>{const t=document.querySelector('textarea');if(t)t.focus();})()")
        c.call("Input.insertText", text=text)
        time.sleep(0.5)
        if text.strip()[:60] not in (c.ev(BOX) or ""):
            log("attempt %d: text did not land" % attempt)
            continue
        c.ev("(()=>{const b=[...document.querySelectorAll('button')].find(x=>/^send$/i.test((x.innerText||'').trim()));"
             "if(b){b.click();return 1;}return 0;})()")
        time.sleep(1.5)
        if not (c.ev(BOX) or "").strip():
            return True
        for kind in ("keyDown", "char", "keyUp"):
            params = {"type": kind, "key": "Enter", "code": "Enter",
                      "windowsVirtualKeyCode": 13, "nativeVirtualKeyCode": 13}
            if kind == "char":
                params["text"] = "\r"
            c.call("Input.dispatchKeyEvent", **params)
        time.sleep(1.2)
        if not (c.ev(BOX) or "").strip():
            return True
        dismiss(c)
    return False


def main():
    queue = json.load(open(QUEUE)) if os.path.exists(QUEUE) else []
    last, idle = "", 0
    while True:
        try:
            panel = pinned()
            if not panel:
                time.sleep(POLL)
                continue
            c = C(panel["webSocketDebuggerUrl"])
            text = c.ev("document.body.innerText") or ""
            running = bool(c.ev(RUNNING))
            digest = hashlib.sha1(text.encode("utf-8", "replace")).hexdigest()
            if digest != last:
                open(TR, "w", encoding="utf-8").write(text)
                log("snapshot %d chars running=%s panel=%s" % (len(text), running, panel["id"][:8]))
                last, idle = digest, 0
            else:
                idle += 1
            if not running:
                dismiss(c)
            if not running and idle >= IDLE_POLLS and queue:
                nxt = queue[0]
                if send(c, nxt):
                    queue.pop(0)
                    log("sent OK: %s" % nxt[:80])
                else:
                    log("SEND FAILED, keeping task: %s" % nxt[:70])
                json.dump(queue, open(QUEUE, "w"), indent=1)
                idle, last = 0, ""
            c.close()
        except Exception as exc:
            log("err %s" % exc)
        time.sleep(POLL)


if __name__ == "__main__":
    main()
