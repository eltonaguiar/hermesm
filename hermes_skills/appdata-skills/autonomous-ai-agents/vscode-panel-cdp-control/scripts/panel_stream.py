#!/usr/bin/env python3
"""panel_stream.py — guaranteed prompt stream to VS Code AI panels with delivery
confirmation and cadence escalation.

Policy (per panel, independent):
  * At least one CONFIRMED prompt every 30 minutes.
  * If a sent prompt could not be confirmed in the transcript, retry every 20 min.
  * Never inject into a panel that is mid-task (busy/thinking/running) — those are
    already active; the prompt is deferred and the panel is re-checked on the
    20-minute retry cadence.
  * Prompts carry a unique nonce so the readback check can never be satisfied by
    an older identical message.

Run this every 10 minutes (cron). 10-min checks + 30-min send threshold means the
observed gap between confirmed prompts is 30 minutes (never more), and a 20-min
retry is honored within one 10-minute tick.

Delivery confirmation is delegated to panel_ctl.py::cmd_send, which returns:
  0 = message verified in transcript (CONFIRMED)
  2 = send could not be verified (UNCONFIRMED -> retry in 20m)
  1 = panel not found / usage error

State: C:/Users/zerou/panel_stream_state.json
Usage:
  python panel_stream.py            # act per policy
  python panel_stream.py --dry-run  # report what would happen
  python panel_stream.py --force PANEL   # send to PANEL now if idle, ignoring cadence
"""
import argparse
import importlib.util
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
# Robust state path: never rely on expanduser('~') (returns literal '~' under a
# stripped scheduler env). USERPROFILE is always set on Windows.
_state_dir = os.environ.get("USERPROFILE") or os.environ.get("HOME") or "C:/Users/zerou"
if _state_dir in ("~", "", "/"):
    _state_dir = "C:/Users/zerou"
STATE_PATH = os.environ.get("PANEL_STREAM_STATE") or os.path.join(_state_dir, "panel_stream_state.json")

MIN_INTERVAL_MIN = 30      # minimum confirmed-prompt spacing
RETRY_INTERVAL_MIN = 20    # retry spacing when previous delivery unconfirmed
PANELS = ["kilo", "zoo", "copilot"]   # copilot now sends via the guarded bottom-composer path

# Rotating prompt bank. {nonce} is replaced with a unique timestamp so the
# transcript readback is always specific to this send.
PROMPT_BANK = [
    "Keeper {nonce}: In 3 numbered lines report (1) your current task, "
    "(2) one verified number from your latest run, (3) your single next action. No preamble.",
    "Keeper {nonce}: Evaluate your last result against the edge gate "
    "(hit_rate>0.55 AND total_return>buy-and-hold AND Sharpe>1). State PASS/FAIL and why in 2 lines.",
    "Keeper {nonce}: Name the one test you would run next to try to find edge, and why it is not yet ruled out. 2 lines.",
    "Keeper {nonce}: Summarize the strongest surviving signal (if any) with its number and its main decay risk. 2 lines.",
    "Keeper {nonce}: What is currently blocked for you, and what one input would unblock it? 2 lines.",
    "Keeper {nonce}: Give one concrete, falsifiable hypothesis you can test in under 10 minutes, with the pass condition. 2 lines.",
    "Keeper {nonce}: State the last number you measured, its units, and whether it is net of transaction cost. 2 lines.",
    "Keeper {nonce}: If you had to bet now, which asset+timeframe+model is closest to a real edge, and by how much? 2 lines.",
]

# Copilot is a coding assistant in the repo, not an ML lab — keep it on code tasks.
COPILOT_BANK = [
    "Keeper {nonce}: In 3 short lines: (1) what you are working on in this repo, "
    "(2) the last change you made or verified, (3) your next concrete step. No preamble.",
    "Keeper {nonce}: State the one file you would edit next and the exact change, in 2 lines.",
    "Keeper {nonce}: Name the last command or test you ran and its result, in 2 lines.",
    "Keeper {nonce}: What is currently blocking you, and what single input would unblock it? 2 lines.",
]

# Copilot is a page target (not an iframe webview). This reports presence + busy.
COPILOT_STATE = r"""(() => {
  const surf = [...document.querySelectorAll('[class*="chat-input-surface"]')]
      .filter(e => e.clientHeight > 40)[0];
  if (!surf) return JSON.stringify({present: false});
  const ta = surf.querySelector('textarea.ime-text-area');
  const stop = [...document.querySelectorAll('button,[role="button"]')]
      .find(b => /^\s*(stop|stop generating|stop response|stop generating response)\s*$/i
                 .test((b.getAttribute('aria-label') || '').trim()));
  return JSON.stringify({
    present: !!ta,
    busy: !!stop,
    composer: (ta ? ta.value : '').slice(0, 60)
  });
})()"""


def load_panel_ctl():
    spec = importlib.util.spec_from_file_location("panel_ctl", os.path.join(HERE, "panel_ctl.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def now_utc():
    return datetime.now(tz=timezone.utc)


def parse_ts(s):
    if not s:
        return None
    try:
        return datetime.fromisoformat(s)
    except Exception:
        return None


def load_state():
    if os.path.exists(STATE_PATH):
        try:
            return json.load(open(STATE_PATH, encoding="utf-8"))
        except Exception:
            return {}
    return {}


def save_state(st):
    tmp = STATE_PATH + ".tmp"
    json.dump(st, open(tmp, "w", encoding="utf-8"), indent=1)
    os.replace(tmp, STATE_PATH)


def resolve_panels(pc):
    """Resolve panel targets by extensionId in the CDP target URL (reliable),
    then read each panel's text to decide idle. Returns {kind: {...}}."""
    out = {}
    for t in pc.targets(pc.PORT):
        if t.get("type") != "iframe":
            continue
        u = (t.get("url") or "").lower()
        if "kilocode.kilo-code" in u:
            kind = "kilo"
        elif "zoo-code" in u:
            kind = "zoo"
        else:
            continue
        txt = ""
        try:
            c = pc.Cdp(t["webSocketDebuggerUrl"])
            try:
                info = json.loads(c.js(pc.WEBVIEW_IDENT) or "{}")
                txt = info.get("text", "") or ""
            finally:
                c.close()
        except Exception as e:
            out[kind] = {"present": False, "error": str(e)[:120], "target": t}
            continue
        idle = ("Task Completed" in txt and "Start New Task" in txt)
        out[kind] = {"present": True, "idle": idle, "target": t, "len": len(txt)}
    out["copilot"] = resolve_copilot(pc)
    return out


def send_to_target(pc, target, text):
    """Type + Enter into a specific panel target, then verify in transcript.
    Returns (rc, detail) with rc 0=confirmed, 2=unconfirmed, 1=fail."""
    c = pc.Cdp(target["webSocketDebuggerUrl"])
    try:
        draft = json.loads(c.js(pc.WEBVIEW_SEND % json.dumps(text)) or "{}")
        if not draft.get("ok"):
            return 1, {"why": draft.get("why")}
        c.call("Input.dispatchKeyEvent", type="keyDown", windowsVirtualKeyCode=13,
               nativeVirtualKeyCode=13, key="Enter", code="Enter", text="\r",
               unmodifiedText="\r")
        c.call("Input.dispatchKeyEvent", type="keyUp", windowsVirtualKeyCode=13,
               nativeVirtualKeyCode=13, key="Enter", code="Enter")
        time.sleep(1.5)
        back = json.loads(c.js(pc.WEBVIEW_READBACK % json.dumps(text)) or "{}")
        if (back.get("composer") or "").strip():
            pos = json.loads(c.js(pc.WEBVIEW_SEND_BTN) or "{}")
            if pos.get("ok"):
                c.click(pos["x"], pos["y"])
                time.sleep(2.0)
                back = json.loads(c.js(pc.WEBVIEW_READBACK % json.dumps(text)) or "{}")
        cleared = (back.get("composer") or "") == ""
        return (0 if (cleared or back.get("sent")) else 2), back
    except Exception as e:
        return 1, {"error": f"{type(e).__name__}: {str(e)[:120]}"}
    finally:
        c.close()


def resolve_copilot(pc):
    """Copilot is a page target; report presence + busy via its own DOM shape.
    While Copilot is mid-task the bottom Chat Input is absent, so a page without
    the composer counts as BUSY (never as 'missing' and never as a send target)."""
    t = pc.page_target(pc.PORT)
    if not t:
        return {"present": False}
    page, info = pc.copilot_page(pc.PORT)
    if not page or not info:
        return {"present": True, "idle": False, "busy": True, "target": t,
                "why": "composer-unavailable"}
    try:
        c = pc.Cdp(t["webSocketDebuggerUrl"])
        try:
            st = json.loads(c.js(COPILOT_STATE) or "{}")
        finally:
            c.close()
    except Exception as e:
        return {"present": True, "idle": False, "busy": True, "target": t,
                "error": str(e)[:120]}
    busy = bool(st.get("busy")) or not info.get("editable", False)
    return {"present": True, "idle": not busy, "busy": busy, "target": t,
            "len": len(st.get("composer", "") or "")}


def send_copilot(pc, target, text):
    """Delegate to the guarded bottom-composer path in panel_ctl.cmd_send.
    rc 0=confirmed, 2=unconfirmed, 1=fail."""
    rc = pc.cmd_send(pc.PORT, "copilot", text, False)
    return (0 if rc == 0 else (2 if rc == 2 else 1)), {"rc": rc}
    c = pc.Cdp(target["webSocketDebuggerUrl"])
    try:
        rect = json.loads(c.js(pc.COPILOT_RECT) or "{}")
        if "err" in rect:
            return 1, {"why": rect["err"]}

        def k(name, code, vk, mods=0, down=True):
            c.call("Input.dispatchKeyEvent", type=("keyDown" if down else "keyUp"),
                   modifiers=mods, key=name, code=code,
                   windowsVirtualKeyCode=vk, nativeVirtualKeyCode=vk)

        # 1) focus + clear any staged draft (Ctrl+A, Delete)
        c.click(rect["tx"], rect["ty"]); time.sleep(0.4)
        k("a", "KeyA", 65, 2); k("a", "KeyA", 65, 2, False); time.sleep(0.3)
        k("Delete", "Delete", 46); k("Delete", "Delete", 46, False); time.sleep(0.4)
        # 2) clipboard paste (Ctrl+V) — insertText leaves Monaco un-submittable
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        "$t=[Console]::In.ReadToEnd(); Set-Clipboard -Value $t"],
                       input=text, text=True, timeout=20)
        c.click(rect["tx"], rect["ty"]); time.sleep(0.4)
        k("v", "KeyV", 86, 2); k("v", "KeyV", 86, 2, False); time.sleep(1.2)
        chk = json.loads(c.js(pc.COPILOT_READBACK % json.dumps(text)) or "{}")
        if not ((chk.get("composer_len", 0) or 0) > 0 or text in (chk.get("composer") or "")):
            return 2, {"why": "not landed", "composer": chk.get("composer")}
        # 3) Enter to submit
        k("Enter", "Enter", 13); k("Enter", "Enter", 13, False); time.sleep(2.0)
        after = json.loads(c.js(pc.COPILOT_READBACK % json.dumps(text)) or "{}")
        cleared = after.get("composer_len", None) == 0 or (after.get("composer") or "") == ""
        return (0 if (cleared or after.get("sent")) else 2), after
    except Exception as e:
        return 1, {"error": f"{type(e).__name__}: {str(e)[:120]}"}
    finally:
        c.close()


def build_prompt(state, panel, now):
    count = int(state.get(panel, {}).get("count", 0))
    bank = COPILOT_BANK if panel == "copilot" else PROMPT_BANK
    tmpl = bank[count % len(bank)]
    nonce = now.strftime("%Y%m%dT%H%M%SZ")
    return tmpl.format(nonce=nonce)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", choices=PANELS)
    args = ap.parse_args()

    now = now_utc()
    st = load_state()
    pc = load_panel_ctl()
    status = resolve_panels(pc)

    print(f"panel_stream {now.strftime('%Y-%m-%dT%H:%M:%SZ')}  panels={sorted(status.keys()) or 'NONE'}")
    acted = 0
    for panel in PANELS:
        s = st.setdefault(panel, {"last_confirmed": None, "last_attempt": None,
                                  "unconfirmed": False, "count": 0, "last_rc": None})
        info = status.get(panel) or {"present": False}
        if not info.get("present"):
            print(f"  {panel:5} MISSING (no webview target) — will retry")
            continue

        last_conf = parse_ts(s.get("last_confirmed"))
        last_att = parse_ts(s.get("last_attempt"))
        unconf = bool(s.get("unconfirmed"))

        age_conf = (now - last_conf).total_seconds() / 60 if last_conf else 1e9
        age_att = (now - last_att).total_seconds() / 60 if last_att else 1e9

        if args.force == panel:
            due, why = True, "force"
        elif last_conf is None:
            due, why = True, "no confirmed record"
        elif age_conf >= MIN_INTERVAL_MIN:
            due, why = True, f"confirmed {age_conf:.0f}m ago >= {MIN_INTERVAL_MIN}m"
        elif unconf and age_att >= RETRY_INTERVAL_MIN:
            due, why = True, f"UNCONFIRMED, retry {age_att:.0f}m ago >= {RETRY_INTERVAL_MIN}m"
        else:
            due, why = False, f"confirmed {age_conf:.0f}m ago (<{MIN_INTERVAL_MIN}m)"

        # busy = mid-task; do not inject
        # Webviews expose 'idle' reliably; anything not idle is mid-task -> do not inject.
        busy = not info.get("idle")

        if not due:
            print(f"  {panel:5} not due — {why}")
            continue

        if busy:
            # Panel is mid-task: already active. Defer without counting a failed delivery.
            s["last_attempt"] = now.isoformat()
            s["note"] = "busy-deferred"
            print(f"  {panel:5} DUE ({why}) but BUSY — deferred, will re-check in {RETRY_INTERVAL_MIN}m")
            continue

        text = build_prompt(s, panel, now)
        print(f"  {panel:5} DUE ({why}) — sending: {text[:80]}...")
        if args.dry_run:
            print(f"  {panel:5} DRY-RUN: not sent")
            continue
        try:
            if panel == "copilot":
                rc, detail = send_copilot(pc, info["target"], text)
            else:
                rc, detail = send_to_target(pc, info["target"], text)
        except Exception as e:
            rc = 1
            print(f"  {panel:5} send exception: {type(e).__name__}: {str(e)[:100]}")
        s["last_attempt"] = now.isoformat()
        s["last_rc"] = rc
        if rc == 0:
            s["last_confirmed"] = now.isoformat()
            s["unconfirmed"] = False
            s["count"] = int(s.get("count", 0)) + 1
            s["note"] = "confirmed"
            acted += 1
            print(f"  {panel:5} CONFIRMED delivered (rc=0)")
        else:
            s["unconfirmed"] = True
            s["note"] = f"unconfirmed rc={rc}"
            print(f"  {panel:5} UNCONFIRMED (rc={rc}) — retry in {RETRY_INTERVAL_MIN}m")
        time.sleep(1.0)

    save_state(st)
    print(f"{acted} confirmed prompt(s) dispatched")
    return 0


if __name__ == "__main__":
    sys.exit(main())
