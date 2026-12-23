#!/usr/bin/env python3
"""Drive the user's real Chrome (agent profile) over raw CDP.

Per the chrome-devtools-mcp skill: one browser-level websocket, create BACKGROUND
targets so the user's own tabs are never navigated, evaluate once per page, close the
target afterwards. No new profile, no daemon.

Usage:
  python cdp_real_browser.py cookies
  python cdp_real_browser.py probe <url> [<url> ...]
  python cdp_real_browser.py ask <url> "<prompt>"
"""
import asyncio, json, sys, time, urllib.request
import websockets

PORT = 9240


def browser_ws():
    v = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/version", timeout=8))
    return v["webSocketDebuggerUrl"]


def pages():
    return [t for t in json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/list", timeout=8))
            if t.get("type") == "page"]


class CDP:
    def __init__(self, ws): self.ws = ws; self.n = 0; self.session = None
    async def call(self, method, params=None, tmo=30):
        self.n += 1
        mid = self.n
        msg = {"id": mid, "method": method, "params": params or {}}
        if self.session: msg["sessionId"] = self.session
        await self.ws.send(json.dumps(msg))
        end = time.time() + tmo
        while time.time() < end:
            m = json.loads(await asyncio.wait_for(self.ws.recv(), timeout=tmo))
            if m.get("id") == mid:
                if "error" in m: raise RuntimeError(str(m["error"])[:300])
                return m.get("result", {})
        raise TimeoutError(method)

    async def js(self, expr, tmo=30):
        r = await self.call("Runtime.evaluate",
                            {"expression": expr, "awaitPromise": True, "returnByValue": True}, tmo)
        if "exceptionDetails" in r:
            raise RuntimeError(json.dumps(r["exceptionDetails"])[:300])
        return r.get("result", {}).get("value")


async def with_page(url, fn, background=True, wait_ms=2500, keep_open=False):
    """Create a background target, run fn(CDP) against it, optionally close it.

    keep_open=True is REQUIRED for the ask flow: closing a target while the site is
    still streaming kills the tab mid-answer and the reply is lost (observed on chat.z.ai).
    """
    bws = await websockets.connect(browser_ws(), max_size=60_000_000)
    b = CDP(bws)
    tid = (await b.call("Target.createTarget", {"url": "about:blank", "background": background}))["targetId"]
    sess = (await b.call("Target.attachToTarget", {"targetId": tid, "flatten": True}))["sessionId"]
    b.session = sess
    await b.call("Page.enable", {})
    await b.call("Page.navigate", {"url": url})
    await asyncio.sleep(wait_ms / 1000)
    # poll readyState
    for _ in range(20):
        try:
            st = await b.js("document.readyState")
            if st == "complete": break
        except Exception: pass
        await asyncio.sleep(0.5)
    try:
        return await fn(b)
    finally:
        if not keep_open:
            try: await b.call("Target.closeTarget", {"targetId": tid})
            except Exception: pass
        await bws.close()


PROBE_JS = r"""
(() => {
  const txt = (e) => (e.innerText || e.value || '').trim();
  const tAs = [...document.querySelectorAll('textarea')].filter(e=>!e.disabled);
  const ce   = [...document.querySelectorAll("div[contenteditable='true'],[contenteditable='true']")];
  const body = document.body.innerText || '';
  const wall = /log ?in|sign ?in|sign ?up|continue with google|enter your email|create an account/i.test(body.slice(0,3000));
  return JSON.stringify({
    url: location.href, title: document.title.slice(0,90),
    ready: document.readyState, bodyLen: body.length,
    textareas: tAs.length, contenteditables: ce.length,
    loginWallHint: wall,
    firstTextareas: tAs.slice(0,3).map(e=>({ph:e.placeholder||'', len:(e.value||'').length})),
    buttons: [...document.querySelectorAll('button')].slice(0,25).map(e=>txt(e).slice(0,28)).filter(Boolean),
    head: body.slice(0,260).replace(/\s+/g,' ')
  });
})()
"""


async def cmd_cookies():
    bws = await websockets.connect(browser_ws(), max_size=60_000_000)
    b = CDP(bws)
    r = await b.call("Network.getAllCookies", {}, tmo=20)
    await bws.close()
    from collections import Counter
    c = Counter(k["domain"] for k in r.get("cookies", []))
    print(f"  {len(r.get('cookies',[]))} cookies across {len(c)} domains")
    for d, n in c.most_common(30):
        print(f"    {d:<44} {n}")


async def cmd_probe(urls):
    for u in urls:
        try:
            out = await with_page(u, lambda b: b.js(PROBE_JS))
            d = json.loads(out)
            print(f"\n=== {u}")
            print(f"  title={d['title']}")
            print(f"  textareas={d['textareas']} contenteditables={d['contenteditables']} "
                  f"bodyLen={d['bodyLen']} loginHint={d['loginWallHint']}")
            print(f"  buttons={d['buttons'][:10]}")
            print(f"  head={d['head'][:160]}")
        except Exception as e:
            print(f"\n=== {u}\n  FAILED {type(e).__name__}: {str(e)[:140]}")


async def cmd_ask(url, prompt):
    async def fn(b):
        # find composer, insert text, submit
        set_js = """(sel) => { const e=document.querySelector(sel); if(!e) return false;
            e.focus(); return true; }"""
        found = await b.js(f"""(async () => {{
            const ta=[...document.querySelectorAll('textarea')].filter(e=>!e.disabled)[0];
            const ce=[...document.querySelectorAll("div[contenteditable='true']")][0];
            const e = ta || ce; if(!e) return 'NO_COMPOSER';
            e.focus();
            if (e.tagName==='TEXTAREA') {{
              const setter=Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype,'value').set;
              setter.call(e, {json.dumps(prompt)});
              e.dispatchEvent(new Event('input',{{bubbles:true}}));
            }} else {{
              e.innerHTML='';
              document.execCommand('insertText', false, {json.dumps(prompt)});
            }}
            return 'FILLED:'+e.tagName;
        }})()""")
        await asyncio.sleep(0.6)
        # submit: Enter key via Input.dispatchKeyEvent
        for typ in ("keyDown", "keyUp"):
            await b.call("Input.dispatchKeyEvent",
                         {"type": typ, "key": "Enter", "code": "Enter",
                          "windowsVirtualKeyCode": 13, "nativeVirtualKeyCode": 13})
        before = await b.js("document.body.innerText.length")
        # poll for the answer to appear / stop growing
        last, stable, best = before, 0, ""
        for _ in range(40):                      # up to ~80s
            await asyncio.sleep(2)
            body = await b.js("document.body.innerText") or ""
            ln = len(body)
            if ln > last:
                last, stable, best = ln, 0, body
            else:
                stable += 1
                if stable >= 3 and ln > before:  # 3 polls with no growth = done
                    break
        return {"fill": found, "len_before": before, "len_final": last,
                "tail": (best or "")[-1600:]}
    out = await with_page(url, fn, wait_ms=5000, keep_open=True)
    print(json.dumps({k: v for k, v in out.items() if k != "tail"}, indent=1))
    print("\n--- page tail ---")
    print(out["tail"])


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a: print(__doc__); sys.exit(2)
    if a[0] == "cookies": asyncio.run(cmd_cookies())
    elif a[0] == "probe": asyncio.run(cmd_probe(a[1:]))
    elif a[0] == "ask": asyncio.run(cmd_ask(a[1], a[2]))
    else: print(__doc__); sys.exit(2)
