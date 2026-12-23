import json, sys
from panel_ctl import page_target, Cdp
t = page_target()
if not t:
    print("no page target"); sys.exit(1)
c = Cdp(t["webSocketDebuggerUrl"])
expr = r"""(() => {
  const labels = [...document.querySelectorAll('button,[role="button"],[aria-label]')]
    .map(b => (b.getAttribute('aria-label') || b.innerText || '').trim().slice(0,40))
    .filter(s => s && s.length < 40);
  const uniq = [...new Set(labels)];
  const stopish = uniq.filter(s => /stop|cancel|abort|pause/i.test(s));
  const surf = [...document.querySelectorAll('[class*="chat-input-surface"]')].filter(e=>e.clientHeight>40)[0];
  const lines = surf ? surf.querySelector('.view-lines') : null;
  const composer = ((lines && lines.innerText) || '').replace(/\u00a0/g,' ');
  const body = (document.body?document.body.innerText:'').replace(/\u00a0/g,' ');
  return JSON.stringify({stopish, composer: composer.slice(0,120), composer_len: composer.trim().length,
    hasThink: /Thinking/.test(body), tail: body.trim().split('\n').slice(-6)});
})()"""
print(c.js(expr))
c.close()
