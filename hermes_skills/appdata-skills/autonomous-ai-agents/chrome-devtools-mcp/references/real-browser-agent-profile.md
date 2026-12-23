# Real browser, signed-in agent profile (Windows)

Use when a task genuinely needs the browser the user is signed into, and the browser must be
*scriptable* (DOM access, typing, submission) — not just viewable.

## The profile

| path | verdict |
|---|---|
| `C:\Users\zerou\chrome-agent-profile` | **USE THIS** — `Default/Network/Cookies` ~164 KB, real sessions, `exit_type: Normal` |
| `C:\ChromeAgentProfile` | exists but cookies only ~20 KB — near-blank, will be signed out |

How to tell them apart without opening Chrome: compare
`Default/Network/Cookies` size (>100 KB = real logins) and check
`Default/Preferences` contains `"exit_type":"Normal"`. A profile with `Default\` but a tiny or
absent cookie DB is blank and every site will show a login wall.

The cookie DB is locked while Chrome runs — do **not** try to `sqlite3` it directly
(`PermissionError WinError 32`). Read cookies over CDP or probe pages instead.

## Launch

```powershell
"C:\Program Files\Google\Chrome\Application\chrome.exe" `
  --remote-debugging-port=9240 `
  --user-data-dir="C:\Users\zerou\chrome-agent-profile" `
  --no-first-run --no-default-browser-check --disable-profile-picker about:blank
```

Verify: `curl -s http://127.0.0.1:9240/json/version` → expect `Browser`, `Protocol-Version`.

### Port selection (measured 2026-11-29)

| port | state | note |
|---|---|---|
| 9222 | held by a **normal** Chrome | answers `/json/version` with nothing — reads like "no CDP" but is just not CDP |
| 9223 / 9224 / 9334 | VS Code forwarders | accept TCP then **hang** to timeout |
| 9240 | free | use this |

A `LISENING` socket is not a live backend: a forwarder with a dead backend completes the TCP
handshake and then hangs, so read the *elapsed time* as well as the status code.

## Driving it over raw CDP

One browser-level websocket, one `Target.createTarget` per page, `flatten: true`.
Ready-made driver: `scripts/cdp_real_browser.py` (`cookies` / `probe` / `ask`).

### Two bugs that each cost a run

1. **Flattened sessions require `sessionId` on every call.**
   `Target.attachToTarget` returns a `sessionId`; sending `Page.enable` on the browser socket
afterwards fails with `-32601 'Page.enable' wasn't found`, which reads like an unsupported
   protocol rather than a missing field. Store the sessionId, include it in every message.

2. **Never close the target while a chat page is streaming.**
   A `finally: Target.closeTarget` kills the tab mid-answer and the reply is lost — observed on
   `chat.z.ai`: prompt landed, tab closed at the fixed wait, answer gone. Poll
   `document.body.innerText.length` until it stops growing for ~3 consecutive polls (not a fixed
   sleep), and keep the target open (`keep_open=True`).

## Site behaviour through the real browser vs an HTTP probe

Measured 2026-11-29. The two disagree badly — the SPA renders a composer no HTTP request can see.

| site | HTTP probe | real browser |
|---|---|---|
| `chat.z.ai` | `CONNECTION_ERROR` | **works as Guest** — 1 textarea, "Guest" + "Log in", GLM-5.3-Flash |
| `chat.deepseek.com` | 403 | login wall, **"Sign in with Google"** one-click available |
| `chat.mistral.ai` | 403 | ToS gate ("Accept and continue") then sign in |

**Never write a chat site off from an HTTP probe.** Confirm in the real browser before recording
it as blocked.

## Guardrails

- Never type a password, 2FA code, or credential.
- Never click an OAuth/"Sign in with Google" button without explicit user go-ahead.
- A security checkpoint (CAPTCHA, "verify it's you") is `NEEDS_HUMAN` — screenshot, report, stop.
