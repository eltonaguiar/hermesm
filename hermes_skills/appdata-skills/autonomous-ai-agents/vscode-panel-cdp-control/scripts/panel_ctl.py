#!/usr/bin/env python3
"""Drive VS Code AI chat panels (Kilo / Zoo Code / Copilot) over CDP.

Enumerate, read state, and send messages without touching screen or keyboard.
Requires: `pip install websocket-client` and VS Code launched with
`--remote-debugging-port=9333` (see SKILL.md for the Windows/PATH fix).

Usage:
    python panel_ctl.py state
    python panel_ctl.py read   --panel copilot --last 20
    python panel_ctl.py send   --panel zoo       --text "continue"
    python panel_ctl.py send   --panel copilot   --text "run git log --oneline -3"
    python panel_ctl.py send   --panel kilo      --text "go" --dry-run

Exit codes: 0 ok, 1 usage/target error, 2 send could not be verified.
"""

import argparse
import itertools
import json
import subprocess
import sys
import time
import urllib.request

import websocket

PORT = 9333
# Monaco renders spaces as NBSP; every text comparison must normalize.
NBSP = "\u00a0"


# ---------------------------------------------------------------- CDP plumbing

def targets(port=PORT):
    url = f"http://127.0.0.1:{port}/json/list"
    with urllib.request.urlopen(url, timeout=8) as r:
        return json.loads(r.read().decode())


def connect(ws_url):
    # suppress_origin matters: Chromium rejects every Origin header with 403.
    return websocket.create_connection(ws_url, timeout=30, suppress_origin=True)


class Cdp:
    def __init__(self, ws_url):
        self.ws = connect(ws_url)
        self._ids = itertools.count(1)
        self.call("Runtime.enable")

    def call(self, method, **params):
        mid = next(self._ids)
        self.ws.send(json.dumps({"id": mid, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == mid:
                return msg

    def js(self, expr):
        r = self.call("Runtime.evaluate", expression=expr, returnByValue=True)
        return r.get("result", {}).get("result", {}).get("value")

    def click(self, x, y):
        for kind in ("mousePressed", "mouseReleased"):
            self.call("Input.dispatchMouseEvent", type=kind, x=int(x), y=int(y),
                      button="left", clickCount=1)

    def close(self):
        try:
            self.ws.close()
        except Exception:
            pass


# ---------------------------------------------------------------- panel logic

WEBVIEW_IDENT = r"""(() => {
  const d = document.querySelector('iframe').contentDocument;
  let b = '';
  const w = d.createTreeWalker(d.body || d, NodeFilter.SHOW_TEXT);
  while (w.nextNode()) { const v = w.currentNode.nodeValue.trim(); if (v) b += v + '\n'; }
  return JSON.stringify({kind: /SUBQ|subq-savant|BRRR/i.test(b) ? 'zoo' : 'kilo', text: b});
})()"""

WEBVIEW_SEND = r"""(() => {
  const d = document.querySelector('iframe').contentDocument;
  const ta = [...d.querySelectorAll('textarea')].filter(e => e.offsetWidth || e.offsetHeight)[0];
  if (!ta) return JSON.stringify({ok: false, why: 'no textarea'});
  const prior = ta.value || '';
  const setter = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, 'value').set;
  setter.call(ta, %s);
  ta.dispatchEvent(new Event('input', {bubbles: true}));
  ta.focus();
  return JSON.stringify({ok: true, prior_was: prior.slice(0, 60), now: ta.value.slice(0, 60)});
})()"""

WEBVIEW_READBACK = r"""(() => {
  const d = document.querySelector('iframe').contentDocument;
  const ta = [...d.querySelectorAll('textarea')].filter(e => e.offsetWidth || e.offsetHeight)[0];
  let b = '';
  const w = d.createTreeWalker(d.body || d, NodeFilter.SHOW_TEXT);
  while (w.nextNode()) { const v = w.currentNode.nodeValue.trim(); if (v) b += v + '\n'; }
  return JSON.stringify({
    composer: (ta ? ta.value : '').slice(0, 80),
    sent: b.includes(%s),
    idle: /Task Completed/.test(b) && /Start New Task/.test(b),
    thinking: /^Thinking$/m.test(b),
    running: /Cancel \(Alt|background command running/i.test(b),
    tail: b.trim().split('\n').slice(-8)
  });
})()"""

WEBVIEW_SEND_BTN = r"""(() => {
  const d = document.querySelector('iframe').contentDocument;
  const btn = [...d.querySelectorAll('button,[role="button"],a')].find(b => {
    const lbl = ((b.getAttribute && (b.getAttribute('aria-label') || b.title)) || '').toLowerCase();
    const cls = (b.className && (b.className.baseVal !== undefined ? b.className.baseVal : b.className)) || '';
    const r = b.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && r.width < 90 && /send|submit|arrow-up|paper-plane/.test(lbl + ' ' + cls);
  });
  if (!btn) return JSON.stringify({ok: false});
  const r = btn.getBoundingClientRect();
  return JSON.stringify({ok: true, x: Math.round(r.x + r.width / 2), y: Math.round(r.y + r.height / 2)});
})()"""

COPILOT_CHAT = r"""(() => {
  const vh = innerHeight;
  const cand = [...document.querySelectorAll('.native-edit-context[role="textbox"]')]
    .filter(e => (e.getAttribute('aria-label') || '').startsWith('Chat Input (Agent)'))
    .map(e => ({ e, r: e.getBoundingClientRect() }))
    .filter(o => o.r.width > 50 && o.r.height >= 10 && o.r.bottom > vh * 0.55)
    .sort((a, b) => b.r.y - a.r.y);
  if (!cand.length) return JSON.stringify({err: 'no bottom Chat Input (Agent)'});
  const { e: el, r } = cand[0];
  return JSON.stringify({
    x: Math.round(r.x + r.width / 2), y: Math.round(r.y + r.height / 2),
    top: Math.round(r.y), vh: vh, count: cand.length,
    editable: !!(el.isContentEditable || el.getAttribute('contenteditable') === 'true' || el.getAttribute('role') === 'textbox'),
    aria: (el.getAttribute('aria-label') || '').slice(0, 60),
    text: el.innerText || ''
  });
})()"""

COPILOT_SAME = r"""(() => {
  const vh = innerHeight;
  const cand = [...document.querySelectorAll('.native-edit-context[role="textbox"]')]
    .filter(e => (e.getAttribute('aria-label') || '').startsWith('Chat Input (Agent)'))
    .map(e => ({ e, r: e.getBoundingClientRect() }))
    .filter(o => o.r.width > 50 && o.r.height >= 10 && o.r.bottom > vh * 0.55)
    .sort((a, b) => b.r.y - a.r.y);
  if (!cand.length) return JSON.stringify({ok: false});
  const { e: el, r } = cand[0];
  return JSON.stringify({ok: true, y: Math.round(r.y),
    aria: (el.getAttribute('aria-label') || '').slice(0, 60), text: el.innerText || ''});
})()"""

COPILOT_ACTIVE = r"""(() => {
  const el = [...document.querySelectorAll('.native-edit-context[role="textbox"]')]
      .find(e => (e.getAttribute('aria-label') || '').startsWith('Chat Input'));
  const a = document.activeElement;
  return JSON.stringify({is_chat: !!el && (a === el || el.contains(a)),
                         active: a ? (a.className || '').toString().slice(0, 50) : null});
})()"""

COPILOT_CHAT_READBACK = r"""(() => {
  const el = [...document.querySelectorAll('.native-edit-context[role="textbox"]')]
      .find(e => (e.getAttribute('aria-label') || '').startsWith('Chat Input'));
  const body = document.body ? document.body.innerText : '';
  return JSON.stringify({text: el ? (el.innerText || '') : '',
                         len: el ? ((el.innerText || '').trim().length) : -1,
                         sent: body.includes(%s)});
})()"""

COPILOT_READBACK = r"""(() => {
  const cont = document.querySelector('.chat-editor-container');
  const composer = ((cont && cont.innerText) || '').replace(/\u00a0/g, ' ');
  const body = (document.body ? document.body.innerText : '').replace(/\u00a0/g, ' ');
  return JSON.stringify({
    composer: composer.slice(0, 90),
    composer_len: composer.trim().length,
    sent: body.includes(%s),
    active: document.activeElement ? document.activeElement.className.toString().slice(0, 40) : null,
    dirty_tabs: [...document.querySelectorAll('.tab')]
        .filter(t => /\u25cf|unsaved/i.test(t.innerText || '')).length,
    tail: body.trim().split('\n').slice(-10)
  });
})()"""


def webview_panels(port=PORT):
    return [t for t in targets(port) if t.get("type") == "iframe"]


def page_target(port=PORT):
    for t in targets(port):
        if t.get("type") == "page":
            return t
    return None


def copilot_page(port=PORT):
    """Return (target, info) for the page that actually contains the bottom Chat Input.
    Never falls back to an arbitrary page: only a page holding the guarded box qualifies."""
    for t in targets(port):
        if t.get("type") != "page":
            continue
        try:
            c = Cdp(t["webSocketDebuggerUrl"])
            try:
                info = json.loads(c.js(COPILOT_CHAT) or "{}")
            finally:
                c.close()
            if info.get("x") is not None and info.get("editable"):
                return t, info
        except Exception:
            continue
    return None, None


def identify(port=PORT):
    out = []
    for t in webview_panels(port):
        c = Cdp(t["webSocketDebuggerUrl"])
        try:
            info = json.loads(c.js(WEBVIEW_IDENT) or "{}")
            info["target"] = t
            out.append(info)
        finally:
            c.close()
    return out


def cmd_state(port):
    found = {p["kind"]: p for p in identify(port)}
    for kind, p in found.items():
        txt = p.get("text", "")
        thinking = "\nThinking\n" in "\n" + txt
        idle = ("Task Completed" in txt and "Start New Task" in txt)
        print(f"{kind:6} len={len(txt):6} thinking={thinking!s:5} idle={idle!s:5} busy={str(not idle).lower():5}")
    page = page_target(port)
    print(f"copilot: {'page target present' if page else 'MISSING'}")
    print("missing:", [k for k in ("kilo", "zoo") if k not in found] or "none")
    return 0


def cmd_read(port, panel, last):
    if panel == "copilot":
        page = page_target(port)
        if not page:
            print("no page target", file=sys.stderr)
            return 1
        c = Cdp(page["webSocketDebuggerUrl"])
        try:
            d = json.loads(c.js(COPILOT_READBACK % json.dumps("\x00")) or "{}")
            for line in d.get("tail", [])[-last:]:
                print(line[:120])
        finally:
            c.close()
        return 0

    for p in identify(port):
        if p["kind"] == panel:
            lines = p.get("text", "").strip().split("\n")
            for line in lines[-last:]:
                print(line[:120])
            return 0
    print(f"panel {panel} not found", file=sys.stderr)
    return 1


def cmd_send(port, panel, text, dry_run=False):
    if panel == "copilot":
        page, info = copilot_page(port)
        if not page or not info:
            print("no page contains the bottom Chat Input (Agent)", file=sys.stderr)
            return 1
        c = Cdp(page["webSocketDebuggerUrl"])
        try:
            if not info.get("editable"):
                print("REFUSED: Chat Input is not contenteditable", file=sys.stderr)
                return 1
            if info.get("top", 0) <= (info.get("vh") or 0) * 0.55:
                print(f"REFUSED: Chat Input not in bottom region (y={info.get('top')} of {info.get('vh')})",
                      file=sys.stderr)
                return 1
            existing = (info.get("text") or "").strip()
            if existing and existing != text.strip():
                print(f"REFUSED: bottom composer holds other text: {existing[:80]!r}", file=sys.stderr)
                return 3
            c.click(info["x"], info["y"])
            time.sleep(0.5)
            act = json.loads(c.js(COPILOT_ACTIVE) or "{}")
            if not act.get("is_chat"):
                print(f"REFUSED: focus is not Chat Input (active={act.get('active')})", file=sys.stderr)
                return 1
            if existing != text.strip():
                subprocess.run(["powershell", "-NoProfile", "-Command",
                                "$t=[Console]::In.ReadToEnd(); Set-Clipboard -Value $t"],
                               input=text, text=True, timeout=20)
                c.call("Input.dispatchKeyEvent", type="keyDown", modifiers=2, key="v",
                       code="KeyV", windowsVirtualKeyCode=86, nativeVirtualKeyCode=86)
                c.call("Input.dispatchKeyEvent", type="keyUp", modifiers=2, key="v",
                       code="KeyV", windowsVirtualKeyCode=86, nativeVirtualKeyCode=86)
                time.sleep(1.2)
            chk = json.loads(c.js(COPILOT_CHAT_READBACK % json.dumps(text)) or "{}")
            got = (chk.get("text") or "")
            if text.replace(" ", NBSP) not in got and text not in got:
                print("NOT LANDED in Chat Input:", file=sys.stderr)
                print("  text:", got[:120], file=sys.stderr)
                return 2
            if dry_run:
                print("DRY RUN — typed, not sent:", got[:80])
                return 0
            same = json.loads(c.js(COPILOT_SAME) or "{}")
            if (not same.get("ok")) or abs(int(same.get("y", -9999)) - int(info.get("top", 0))) > 3:
                print("REFUSED: Chat Input identity changed before Enter", file=sys.stderr)
                return 1
            c.call("Input.dispatchKeyEvent", type="keyDown", key="Enter", code="Enter",
                   windowsVirtualKeyCode=13, nativeVirtualKeyCode=13)
            c.call("Input.dispatchKeyEvent", type="keyUp", key="Enter", code="Enter",
                   windowsVirtualKeyCode=13, nativeVirtualKeyCode=13)
            time.sleep(2.5)
            after = json.loads(c.js(COPILOT_CHAT_READBACK % json.dumps(text)) or "{}")
            cleared = (after.get("len") == 0) or (text not in (after.get("text") or ""))
            print(json.dumps({"composer_cleared": bool(cleared),
                              "in_transcript": bool(after.get("sent"))}, indent=1))
            return 0 if (cleared or after.get("sent")) else 2
        finally:
            c.close()

    for p in identify(port):
        if p["kind"] != panel:
            continue
        c = Cdp(p["target"]["webSocketDebuggerUrl"])
        try:
            draft = json.loads(c.js(WEBVIEW_SEND % json.dumps(text)) or "{}")
            if not draft.get("ok"):
                print(f"write failed: {draft}", file=sys.stderr)
                return 1
            if draft.get("prior_was"):
                print(f"WARNING: composer held an unsent human draft: {draft['prior_was']!r}")
            if dry_run:
                print("DRY RUN — typed, not sent:", draft.get("now"))
                return 0
            c.call("Input.dispatchKeyEvent", type="keyDown", windowsVirtualKeyCode=13,
                   nativeVirtualKeyCode=13, key="Enter", code="Enter", text="\r",
                   unmodifiedText="\r")
            c.call("Input.dispatchKeyEvent", type="keyUp", windowsVirtualKeyCode=13,
                   nativeVirtualKeyCode=13, key="Enter", code="Enter")
            time.sleep(1.5)
            back = json.loads(c.js(WEBVIEW_READBACK % json.dumps(text)) or "{}")
            # If the composer still holds the text, Enter did NOT submit -> click the send button.
            if (back.get("composer") or "").strip():
                pos = json.loads(c.js(WEBVIEW_SEND_BTN) or "{}")
                if pos.get("ok"):
                    c.click(pos["x"], pos["y"])
                    time.sleep(2.0)
                    back = json.loads(c.js(WEBVIEW_READBACK % json.dumps(text)) or "{}")
            cleared = (back.get("composer") or "") == ""
            print(json.dumps({"composer_cleared": cleared,
                              "in_transcript": back.get("sent"),
                              "thinking": back.get("thinking")}, indent=1))
            # delivered if the text left the composer OR it is visible as a user turn
            return 0 if (cleared or back.get("sent")) else 2
        finally:
            c.close()

    print(f"panel {panel} not found", file=sys.stderr)
    return 1


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["state", "read", "send"])
    ap.add_argument("--panel", choices=["kilo", "zoo", "copilot"])
    ap.add_argument("--text", default="")
    ap.add_argument("--last", type=int, default=12)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--port", type=int, default=PORT)
    a = ap.parse_args()

    if a.cmd == "state":
        return cmd_state(a.port)
    if not a.panel:
        print("--panel is required for read/send", file=sys.stderr)
        return 1
    if a.cmd == "read":
        return cmd_read(a.port, a.panel, a.last)
    if not a.text:
        print("--text is required for send", file=sys.stderr)
        return 1
    return cmd_send(a.port, a.panel, a.text, a.dry_run)


if __name__ == "__main__":
    sys.exit(main())
