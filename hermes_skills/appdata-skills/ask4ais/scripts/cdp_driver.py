"""Minimal Chrome DevTools Protocol driver for a Chrome that is ALREADY running.

Use when a CDP port answers on the user's real profile (usually :9223 — :9333 is
VS Code's Chromium, 9222 is often absent). Needs `requests` + `websocket-client`,
both stdlib-adjacent and usually present. No Playwright, no window focus, no
coordinate scaling, no UIA.

    python cdp_driver.py                      # list page targets
    from cdp_driver import CDP
    c = CDP(); c.attach(url_substr='duck.ai')
    c.js("document.title")
    c.type_and_send('textarea', 'prompt text')   # insertText + keyDown/keyUp Enter
    c.js("document.body.innerText")              # harvest

Notes that cost time when forgotten:
  * Enter must be keyDown+keyUp with NO `char` event, or the newline is inserted
    instead of submitting.
  * In-page consent dialogs often ignore Input.dispatchMouseEvent; use
    js_click(selector, text) which focuses and calls .click() in the page.
  * A Google account chooser is its own iframe target (accounts.google.com/gsi/
    iframe/select) — attach to it, do not look inside the page.
"""
import json
import time
import urllib.parse

import requests
import websocket

DEFAULT_PORT = 9223


class CDP:
    def __init__(self, port=DEFAULT_PORT):
        self.port = port
        self.base = f"http://127.0.0.1:{port}"
        self.ws = None
        self._id = 0

    # ---------- discovery ----------
    def version(self):
        return requests.get(f"{self.base}/json/version", timeout=5).json()

    def targets(self, kind="page"):
        return [t for t in requests.get(f"{self.base}/json", timeout=5).json()
                if t.get("type") == kind]

    def find(self, substr):
        for t in self.targets():
            if substr in (t.get("url") or ""):
                return t
        return None

    # ---------- attach ----------
    def attach(self, target=None, url_substr=None, new_url=None, reuse=True):
        if target is None and url_substr:
            target = self.find(url_substr)
        if target is None and new_url:
            if reuse:
                target = self.find(new_url.split("//")[-1].split("/")[0])
            if target is None:
                q = urllib.parse.quote(new_url, safe="")
                target = requests.put(f"{self.base}/json/new?{q}", timeout=10).json()
        if target is None:
            raise RuntimeError("no target matched")
        self.ws = websocket.create_connection(target["webSocketDebuggerUrl"],
                                             timeout=30, suppress_origin=True)
        return target

    def send(self, method, **params):
        self._id += 1
        mid = self._id
        self.ws.send(json.dumps({"id": mid, "method": method, "params": params}))
        deadline = time.time() + 40
        while time.time() < deadline:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == mid:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg.get("result", {})
        raise TimeoutError(method)

    # ---------- page ----------
    def nav(self, url, wait=3):
        self.send("Page.enable")
        self.send("Page.navigate", url=url)
        time.sleep(wait)
        return self.url()

    def url(self):
        return self.js("location.href")

    def js(self, expr, await_promise=False):
        r = self.send("Runtime.evaluate", expression=expr, returnByValue=True,
                      awaitPromise=await_promise, userGesture=True)
        res = r.get("result", {})
        if res.get("subtype") == "error":
            raise RuntimeError(res.get("description", "js error"))
        return res.get("value")

    def text(self):
        return self.js("document.body ? document.body.innerText : ''")

    def wait_for(self, expr, timeout=30, poll=1.0):
        end = time.time() + timeout
        while time.time() < end:
            try:
                if self.js(expr):
                    return True
            except Exception:
                pass
            time.sleep(poll)
        return False

    def insert_text(self, text):
        self.send("Input.insertText", text=text)

    def enter(self):
        for t in ("keyDown", "keyUp"):
            self.send("Input.dispatchKeyEvent", type=t, key="Enter", code="Enter",
                      windowsVirtualKeyCode=13, nativeVirtualKeyCode=13, text="\r")

    def type_and_send(self, selector, text):
        """Focus the composer, insert atomically, submit. Paste beats typing for long
        prompts: neither characters nor focus can be lost mid-stream."""
        if not self.js(f"!!document.querySelector({json.dumps(selector)})"):
            raise RuntimeError(f"composer not found: {selector}")
        self.js(f"document.querySelector({json.dumps(selector)}).focus()")
        self.insert_text(text)
        time.sleep(0.5)
        self.enter()

    def js_click(self, selector=None, text=None):
        """Click in-page. Survives overlays that ignore synthetic mouse events."""
        expr = """(() => {
          const els = [...document.querySelectorAll(%s)];
          const hit = %s;
          if (!hit) return false;
          hit.scrollIntoView(); hit.focus(); hit.click(); return true;
        })()""" % (
            json.dumps(selector or "button,a,div[role=button]"),
            ("els.find(e => (e.innerText||'').trim() === %s)" % json.dumps(text))
            if text else "els[0]",
        )
        return self.js(expr)

    def shot(self, path):
        import base64
        r = self.send("Page.captureScreenshot", format="png")
        open(path, "wb").write(base64.b64decode(r["data"]))
        return path

    def close(self):
        try:
            self.ws.close()
        except Exception:
            pass


if __name__ == "__main__":
    c = CDP()
    print("browser:", c.version().get("Browser"))
    for t in c.targets():
        print(" -", (t.get("title") or "")[:55], "|", (t.get("url") or "")[:75])
    c.close()
