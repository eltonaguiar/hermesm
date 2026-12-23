# z.ai (chat.z.ai) — API vs UI, and the renewal caveat

Measured 2026-11-29. z.ai serves **GLM-5.4 / glm-5.3 / glm-5.2 / x-preview-l** and is worth a panel
slot *if* you use the right rung. Three rungs exist and only one delivers completions.

## Rung 1 — guest-token API (metadata only)

No login, no CAPTCHA, no browser. `GET https://chat.z.ai/api/v1/auths/` returns a real Bearer token:

```json
{"role":"guest","email":"guest-…@guest.com","token":"eyJhbGci… (278 chars)",
 "token_type":"Bearer",
 "permissions":{"features":{"web_search":true,"image_generation":true,"code_interpreter":true}}}
```

What the token **does** unlock:

| call | result |
|---|---|
| `GET /api/config` | 200 · 1478 B · `default_models=glm-5.3` |
| `GET /api/models` | 403 without token → **200 (153 KB)** with it |
| `GET /api/v1/chats/` | 200 `[]` |
| `POST /api/v1/chats/new` | **200** — creates a chat, returns a real uuid |

What it **does not** unlock — every completion route 404s:
`/api/chat/completions`, `/api/v1/chat/completions`, `/api/agent/v1/chat/completions`,
`zchat.z.ai/api/chat/completions`, `/api/v1/chats/{id}/completions`.

The bundle shows why: the real call is
`` fetch(`${Wi}/api/chat/completions?${l}`) `` with `Wi=""`, carrying **`X-Signature`** and an
optional **`captcha_verify_param`**. That signature/captcha gate is what the UI's **slider puzzle**
enforces, so chat creation succeeding proves nothing about completions.

**Conclusion: do not add z.ai to the panel on the strength of the guest token.**

## Rung 2 — drive the UI, read the DOM (the method that works)

Paste the prompt into the page via CDP, wait for the stream to finish, extract the assistant turn
from the DOM. No signature to reverse and no private route to guess — the browser is the *supported*
client, so it satisfies whatever the server checks.

Driver: `chrome-devtools-mcp/scripts/cdp_real_browser.py` (`ask` mode). Two rules that each cost a run:

1. **Never close the target while it is streaming.** A `finally: Target.closeTarget` kills the tab
   mid-answer and the reply is lost. Poll `document.body.innerText.length` until it stops growing for
   ~3 consecutive polls.
2. **A login wall may appear after a while**, not on first load. It offers **"Skip for now"** — click
   that rather than signing in. If a **slider CAPTCHA** (CertifyId, *"drag the slider to complete the
   puzzle"*) appears on submit, the prompt will look accepted (URL advances to `/c/<id>`) while
   `document.body.innerText.length` never grows. That is a CAPTCHA gate, **not** a rate limit and
   **not** a connection error — do not report it as either.

## Rung 3 — UIA + clipboard

If CDP is unavailable: click a blank gutter, `Ctrl+A`, `Ctrl+C`, read with
`powershell -NoProfile -Command "Get-Clipboard -Raw"`. Measured elsewhere: 36.6 KB via clipboard vs
2.2 KB via the accessibility tree for the same panels.

## RENEWAL — assume this breaks

> The UI path is at the mercy of the vendor. **Re-evaluate whenever extraction stops working.**

z.ai already changed behaviour inside a single session (login wall appearing later, with a
"Skip for now" escape, plus a slider CAPTCHA on submit). When a run fails, do **not** conclude the
method is wrong. Check in this order:

1. Page state — login wall? slider CAPTCHA? composer element renamed?
2. Did `document.body.innerText` grow at all? No growth with the prompt visibly posted = a gate, not
   a bad selector.
3. Re-probe `GET /api/v1/auths/` — if the API reopened, prefer it (cheaper than the browser).
4. Only then assume the endpoint/site changed and re-derive from the SPA bundle:
   `https://z-cdn.chatglm.cn/z-ai/frontend/prod-fe-1.2.49/assets/index-*.js`, then grep for
   `chat/completions`, `X-Signature`, `captcha_verify_param`.

Log findings with the date — an "it works" from six months ago is a claim, not a fact.
