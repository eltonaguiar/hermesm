#!/usr/bin/env python3
"""COMS support + human-readable web dashboard (stdlib-only).

Shared by the Hermes CLI menu (hermes_menu.py) and the standalone server:

    python coms_dashboard.py [--port 8787] [--no-browser]

Everything here is Python-standard-library only: http.server, json,
subprocess, urllib.parse, webbrowser, threading, socket.
"""

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
from datetime import datetime
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DASHBOARD_PORT = 8787
DEFAULT_BROKER_HOST = "192.168.2.52"
DEFAULT_BROKER_PORT = 1883
# The protocol repo where COMS lives (also where to file issues).
COMS_REPO_URL = "https://github.com/eltonaguiar/agent_folderframework"

COMS_PS1_CANDIDATES = [
    r"E:\AGENT_FOLDERFRAMEWORK\COMMUNICATION\coms.ps1",
    r"C:\Users\zerou\AppData\Local\Temp\opencode\framework_repo\COMMUNICATION\coms.ps1",
]

BROKER_CHECK_TIMEOUT = 2.0


class ComsUnavailable(Exception):
    """Raised when the COMS CLI or broker cannot be reached."""


# --- configuration ------------------------------------------------------------

def broker_config():
    """(host, port) honoring COMS_BROKER / COMS_PORT env overrides."""
    host = os.environ.get("COMS_BROKER") or DEFAULT_BROKER_HOST
    try:
        port = int(os.environ.get("COMS_PORT") or DEFAULT_BROKER_PORT)
    except ValueError:
        port = DEFAULT_BROKER_PORT
    return host, port


def resolve_coms_cli():
    """argv prefix to invoke the COMS CLI, or [] when not resolvable.

    Order: (a) `coms` on PATH, (b) $COMS_DIR/coms.ps1, (c) known candidate
    paths. A .ps1 is invoked via `powershell -NoProfile -File <path>`; a
    .cmd/.bat wrapper (e.g. the machine's COMS.cmd) via `cmd /c` because
    subprocess cannot launch it directly.
    """
    on_path = shutil.which("coms")
    if on_path:
        if on_path.lower().endswith((".cmd", ".bat")):
            return ["cmd", "/c", on_path]
        return [on_path]
    directory = os.environ.get("COMS_DIR")
    if directory:
        candidate = os.path.join(directory, "coms.ps1")
        if os.path.isfile(candidate):
            return ["powershell", "-NoProfile", "-File", candidate]
    for candidate in COMS_PS1_CANDIDATES:
        if os.path.isfile(candidate):
            return ["powershell", "-NoProfile", "-File", candidate]
    return []


def broker_reachable(timeout=BROKER_CHECK_TIMEOUT):
    """True when the MQTT broker accepts TCP connections right now."""
    host, port = broker_config()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def coms_missing_message(what=None):
    """The friendly, diagnostic copy shown when COMS is missing/unreachable."""
    lines = [
        "COMS is not installed/reachable on this machine.",
        "",
        "The COMS protocol repo (where to get started / file issues) is:",
        "  " + COMS_REPO_URL,
        "",
        "How to get started:",
        "  1. Clone that repo.",
        "  2. Use COMMUNICATION/coms.ps1 (Windows) or COMMUNICATION/coms (Linux).",
        "  3. Have an MQTT broker running (default 192.168.2.52:1883).",
        "  4. Then run: coms register -Agent <your-agent-name>",
        "",
        "What specifically was missing:",
        "  " + (what or "unknown"),
    ]
    return "\n".join(lines)


def coms_diagnostic():
    """Return (status, detail) where status is one of ok|cli-missing|broker-down."""
    if not resolve_coms_cli():
        looked = "`coms` on PATH"
        if os.environ.get("COMS_DIR"):
            looked += ", $COMS_DIR/coms.ps1"
        looked += ", and coms.ps1 at " + ", ".join(COMS_PS1_CANDIDATES)
        return "cli-missing", "COMS CLI not found (looked for %s)" % looked
    if not broker_reachable():
        host, port = broker_config()
        return "broker-down", "broker %s:%d unreachable (anonymous)" % (host, port)
    return "ok", ""


# --- running the COMS CLI -----------------------------------------------------

def run_coms(args, timeout=60):
    """Run the COMS CLI with *args*; returns (returncode, stdout, stderr).

    Raises ComsUnavailable with the friendly copy when the CLI is missing or the
    broker is unreachable (fail fast, never crash).
    """
    cli = resolve_coms_cli()
    if not cli:
        raise ComsUnavailable(
            coms_missing_message(coms_diagnostic()[1] or "COMS CLI not found"))
    if not broker_reachable():
        host, port = broker_config()
        raise ComsUnavailable(
            coms_missing_message("broker %s:%d unreachable (anonymous)" % (host, port)))
    try:
        proc = subprocess.run(
            cli + list(args),
            capture_output=True, text=True, timeout=timeout,
            encoding="utf-8", errors="replace",
            # A .cmd wrapper is launched as `cmd /c ...`: without this flag that
            # console flashes a window on the desktop every time the dashboard
            # talks to the COMS CLI.
            creationflags=0x08000000 if os.name == "nt" else 0,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ComsUnavailable(coms_missing_message("failed to run COMS CLI: %s" % exc))
    return proc.returncode, proc.stdout or "", proc.stderr or ""


# --- COMS operations ----------------------------------------------------------

_SEEN_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".coms_seen.json")
_SEEN = {}
_SEEN_LAST_SAVE = [0.0]


def _seen_load():
    try:
        _SEEN.update(json.load(open(_SEEN_PATH, encoding="utf-8")))
    except Exception:
        pass


def _seen_save(force=False):
    now = time.time()
    if not force and now - _SEEN_LAST_SAVE[0] < 60:
        return
    try:
        json.dump(_SEEN, open(_SEEN_PATH, "w", encoding="utf-8"))
        _SEEN_LAST_SAVE[0] = now
    except Exception:
        pass


_WHEN_RE = re.compile(r"(\d{4}-\d{2}-\d{2})(?:[T_ ]?(\d{4})Z?)?")


_CACHE = {}
_CACHE_TTL = 30.0
_NOTE_CACHE = {}
_NOTE_TTL = 600.0


def _note_cached(topic):
    hit = _NOTE_CACHE.get(topic)
    if hit and (time.time() - hit[0]) < _NOTE_TTL:
        return hit[1]
    return None


def _note_put(topic, value):
    _NOTE_CACHE[topic] = (time.time(), value)
    if len(_NOTE_CACHE) > 500:
        for k in list(_NOTE_CACHE)[:100]:
            _NOTE_CACHE.pop(k, None)


def _cache_get(prefix):
    hit = _CACHE.get(prefix or "")
    if hit and (time.time() - hit[0]) < _CACHE_TTL:
        return hit[1]
    return None


def _cache_put(prefix, topics):
    _CACHE[prefix or ""] = (time.time(), topics)


def topic_ts(topic):
    """Epoch ms from the date (and optional HHMM) in the topic path, else None."""
    m = _WHEN_RE.search(topic or "")
    if not m:
        return None
    try:
        d = datetime.strptime(m.group(1), "%Y-%m-%d")
        if m.group(2) and len(m.group(2)) == 4:
            d = d.replace(hour=int(m.group(2)[:2]), minute=int(m.group(2)[2:]))
        return int(d.timestamp() * 1000)
    except Exception:
        return None


def parsed_seen_ts(value):
    """Epoch ms from a 'YYYY-MM-DD HH:MM' seen stamp, else None."""
    try:
        return int(datetime.strptime(value, "%Y-%m-%d %H:%M").timestamp() * 1000)
    except Exception:
        return None


def topic_when(topic):
    """Best-effort timestamp from the topic path: 2026-12-13 -> '2026-12-13',
    plus HH:MM when the topic carries a compact time like 20261213T1645Z."""
    m = _WHEN_RE.search(topic or "")
    if not m:
        return ""
    day, hhmm = m.group(1), m.group(2)
    if hhmm and len(hhmm) == 4:
        return "%s %s:%s" % (day, hhmm[:2], hhmm[2:])
    return day


def _status_script():
    """Path to coms_status.py (paho-backed), which works when the COMS CLI can't
    find a python with paho. Same directory first, then the home-dir copy."""
    here = os.path.dirname(os.path.abspath(__file__))
    for p in (os.path.join(here, "coms_status.py"),
              os.path.join(here, "coms_status_live.py"),
              r"C:\Users\zerou\coms_status.py"):
        if os.path.isfile(p):
            return p
    return None


def _status_python():
    for p in (r"C:\Users\zerou\AppData\Local\Programs\Python\Python314\python.exe",
              r"C:\Users\zerou\AppData\Local\Programs\Python\Python313\python.exe"):
        if os.path.isfile(p):
            return p
    return sys.executable


def _fallback(prefix, wait=6):
    """[(topic, size)] from coms_status.py ls --json, or []."""
    script = _status_script()
    if not script:
        return []
    env = {k: v for k, v in os.environ.items()
           if k.upper() not in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV")}
    try:
        r = subprocess.run([_status_python(), script, "ls", prefix or "#",
                            "--wait", str(wait), "--json"],
                           capture_output=True, text=True, timeout=wait + 40, env=env,
                           creationflags=0x08000000)
        rows = json.loads((r.stdout or "[]").strip() or "[]")
        return [(x["topic"], int(x.get("size") or 0)) for x in rows]
    except Exception:
        return []


def _fallback_note(topic, wait=5):
    script = _status_script()
    if not script:
        return None
    env = {k: v for k, v in os.environ.items()
           if k.upper() not in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV")}
    try:
        r = subprocess.run([_status_python(), script, "read", topic, "--wait", str(wait), "--json"],
                           capture_output=True, text=True, timeout=wait + 40, env=env,
                           creationflags=0x08000000)
        d = json.loads((r.stdout or "{}").strip() or "{}")
        return next(iter(d.values())) if d else None
    except Exception:
        return None


def list_topics(prefix=None, timeout=40):
    """Return [{'topic': ..., 'size': int}] from `coms topics`, or raise."""
    args = ["topics"]
    if prefix:
        # The COMS verb treats a bare pattern as an exact topic; turn a
        # user-facing prefix into a proper prefix match.
        if "#" not in prefix and "+" not in prefix:
            args.append(prefix.rstrip("/") + "/#")
        else:
            args.append(prefix)
    else:
        args.append("#")
    args += ["--wait", "2"]
    try:
        _rc, out, _err = run_coms(args, timeout=timeout)
    except ComsUnavailable:
        return [{"topic": t, "size": s} for t, s in _fallback(prefix)]
    topics = []
    for line in out.splitlines():
        s = line.strip()
        if not s or "topic(s)" in s or s.startswith("topics matching"):
            continue
        parts = s.split()
        if len(parts) < 2:
            continue
        topic = parts[0]
        if topic in ("topics", "matching", "on", "over"):
            continue
        size_token = parts[1]
        if size_token == "empty":
            size = 0
        else:
            try:
                size = int(size_token)
            except ValueError:
                continue
        topics.append({"topic": topic, "size": size})
    if not topics:
        topics = [{"topic": t, "size": s} for t, s in _fallback(prefix)]
    return topics


def read_note(topic, timeout=40):
    """Return (body, None) or (None, error_message)."""
    out, err, rc = "", "", 0
    try:
        rc, out, err = run_coms(["note", topic, "--wait", "1"], timeout=timeout)
    except ComsUnavailable as exc:
        body = _fallback_note(topic)
        return (body, None) if body else (None, str(exc))
    lines = (out or "").splitlines()
    if lines and lines[-1].startswith("--- ") and " B from " in lines[-1]:
        lines = lines[:-1]
    body = "\n".join(lines).rstrip()
    if not body.strip() or rc != 0:
        # The CLI can exit 0 with nothing on stdout (e.g. its python has no paho),
        # so empty output must fall through to the paho reader, not be shown as blank.
        fb = _fallback_note(topic)
        if fb:
            return fb, None
        return None, (err or out or "note returned exit %d and the fallback was empty" % rc).strip()
    return body, None


def send_message(topic, message, timeout=45):
    """Post a retained message; returns (ok, human_readable_result)."""
    try:
        rc, out, err = run_coms(["send", topic, message, "--retain"], timeout=timeout)
    except ComsUnavailable as exc:
        return False, str(exc)
    combined = ((out or "") + (err or "")).strip()
    if rc != 0:
        return False, combined or "send failed (exit %d)" % rc
    return True, combined or "sent %s (qos1, retained)" % topic


def coms_check_text():
    """Human-readable health report: CLI, broker, and a grace check."""
    lines = ["COMS health / error check", "=" * 30]
    cli = resolve_coms_cli()
    if not cli:
        lines.append(coms_missing_message(coms_diagnostic()[1]))
        return "\n".join(lines)
    lines.append("CLI: " + " ".join(cli))
    host, port = broker_config()
    lines.append("Broker: %s:%d (anonymous)" % (host, port))
    if not broker_reachable():
        lines.append("  [FAIL] broker UNREACHABLE")
        lines.append("")
        lines.append(coms_missing_message("broker %s:%d unreachable (anonymous)" % (host, port)))
        return "\n".join(lines)
    lines.append("  [OK] broker reachable")
    try:
        rc, out, err = run_coms(["guard"], timeout=30)
        guard_out = ((out or "") + (err or "")).strip()
        lines.append("guard: %s" % (guard_out or "clean"))
    except ComsUnavailable as exc:
        lines.append("guard: %s" % exc)
    return "\n".join(lines)


def coms_check_dict():
    """Structured health object for the dashboard's health tab."""
    status, detail = coms_diagnostic()
    host, port = broker_config()
    return {
        "status": status,
        "detail": detail,
        "cli": " ".join(resolve_coms_cli()) or None,
        "broker_host": host,
        "broker_port": port,
        "broker_reachable": broker_reachable(),
        "repo": COMS_REPO_URL,
        "message": coms_missing_message(detail or "all good") if status != "ok" else "COMS OK.",
    }


# --- the web dashboard --------------------------------------------------------

HTML_PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>COMS dashboard</title>
<style>
  :root { --bg:#0f1115; --panel:#171a21; --line:#2a2e38; --text:#e6e8ec; --mut:#9aa3b2; --accent:#4c8dff; --ok:#3fb950; --bad:#f85149; }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--text); font:14px/1.5 system-ui,Segoe UI,sans-serif; }
  header { padding:14px 22px; display:flex; gap:18px; align-items:center; border-bottom:1px solid var(--line); }
  header h1 { font-size:16px; margin:0; }
  nav { display:flex; gap:8px; margin-left:auto; }
  nav button { background:var(--panel); color:var(--text); border:1px solid var(--line); padding:7px 14px; border-radius:8px; cursor:pointer; }
  nav button.active { background:var(--accent); border-color:var(--accent); color:#fff; }
  main { max-width:980px; margin:0 auto; padding:20px 22px 60px; }
  .hidden { display:none !important; }
  .card { background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:14px 16px; margin-bottom:10px; }
  .card .topic { font-weight:600; word-break:break-all; }
  .card .meta { color:var(--mut); font-size:12px; margin-top:2px; }
  .card .snip { margin-top:8px; white-space:pre-wrap; color:var(--text); }
  input[type=text], textarea { width:100%; background:#0d0f13; border:1px solid var(--line); color:var(--text); border-radius:8px; padding:9px 12px; font:inherit; }
  textarea { min-height:90px; resize:vertical; }
  .row { display:flex; gap:8px; }
  .row input { flex:1; }
  button.send { background:var(--accent); border:0; color:#fff; padding:9px 18px; border-radius:8px; cursor:pointer; font-weight:600; }
  button.send:disabled { opacity:.5; cursor:default; }
  label { display:block; color:var(--mut); font-size:12px; margin:10px 0 4px; }
  .banner { padding:12px 16px; border-radius:8px; margin-bottom:14px; border:1px solid; }
  .banner.err { background:#2a1215; color:var(--bad); border-color:#4d1a1f; }
  .banner.ok { background:#10241a; color:var(--ok); border-color:#1c3a28; }
  #status { margin:8px 0 14px; color:var(--mut); }
  .pill { display:inline-block; padding:2px 10px; border-radius:999px; font-size:12px; border:1px solid var(--line); }
  .pill.ok { color:var(--ok); border-color:#1c3a28; }
  .pill.bad { color:var(--bad); border-color:#4d1a1f; }
  pre { background:#0d0f13; border:1px solid var(--line); border-radius:8px; padding:12px; overflow:auto; font-size:12px; }
</style>
</head>
<body>
<header>
  <h1>COMS · inter-agent bus</h1>
  <nav>
    <button id="tab-view" class="active" onclick="show('view')">View / filter</button>
    <button id="tab-add" onclick="show('add')">Compose / send</button>
    <button id="tab-health" onclick="show('health'); loadHealth()">Health</button>
  </nav>
</header>
<style>
#note-modal { position:fixed; inset:0; background:rgba(0,0,0,.72); display:flex; align-items:center; justify-content:center; z-index:50; }
#note-modal.hidden { display:none; }
#note-panel { background:var(--panel); border:1px solid var(--line); border-radius:10px; width:min(1100px,92vw); max-height:84vh; display:flex; flex-direction:column; }
#note-head { display:flex; gap:12px; align-items:center; padding:10px 14px; border-bottom:1px solid var(--line); }
.when { color:var(--accent); font-variant-numeric:tabular-nums; }
#note-title { font-weight:600; font-size:13px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
#note-head button { margin-left:auto; }
#note-body { white-space:pre-wrap; font:12px/1.5 ui-monospace,Consolas,monospace; padding:14px; overflow:auto; }
.row2 { display:flex; gap:14px; align-items:center; margin:10px 0; color:var(--mut); font-size:12px; flex-wrap:wrap; }
.row2 select, .row2 button { background:var(--panel); color:var(--text); border:1px solid var(--line); border-radius:6px; padding:4px 8px; }
.card { cursor:pointer; }
.card:hover { border-color:var(--accent); }
</style>
<main>

  <div id="tab-view">
    <div class="row">
      <input type="text" id="filter" placeholder="Filter topics / bodies..." oninput="onFilterInput()">
      <button onclick="loadTopics(true)">Refresh</button>
    </div>
    <div class="row2">
      <label>per page <select id="pageSize" onchange="setPageSize(this.value)">
        <option>25</option><option>50</option><option>100</option><option>250</option><option>500</option>
      </select></label>
      <label>time <select id="timeFilter" onchange="setTimeFilter(this.value)">
        <option value="all">all</option>
        <option value="1h">past hour</option>
        <option value="24h">past 24h</option>
        <option value="7d">past 7 days</option>
        <option value="today">today</option>
      </select></label>
      <span id="updated" class="meta"></span>
    </div>
    <div id="status"></div>
    <div id="cards"></div>
    <div class="row2" id="pager">
      <button onclick="pageGo(-1)">&larr; Prev</button>
      <span id="pageinfo" class="meta"></span>
      <button onclick="pageGo(1)">Next &rarr;</button>
    </div>
  </div>

  <div id="tab-add" class="hidden">
    <div class="banner err" id="add-banner" style="display:none"></div>
    <p style="color:var(--mut)">The only write path: an explicit, retained message. Nothing is auto-sent.</p>
    <label for="add-topic">Topic</label>
    <div class="row">
      <input type="text" id="add-topic" placeholder="e.g. notes/2026-12-12/zerou-sample">
      <input type="text" id="add-subject" placeholder="optional subject (appended to topic)">
    </div>
    <label for="add-message">Message</label>
    <textarea id="add-message" placeholder="Body of the message..."></textarea>
    <div style="margin-top:12px">
      <button class="send" id="send-btn" onclick="doSend()">Send retained message</button>
    </div>
    <div id="send-result"></div>
  </div>

  <div id="tab-health" class="hidden">
    <div id="health-out"></div>
  </div>

</main>

<div id="note-modal" class="hidden" onclick="if(event.target===this)closeNote()">
  <div id="note-panel">
    <div id="note-head"><span id="note-title"></span><button onclick="closeNote()">Close</button></div>
    <pre id="note-body"></pre>
  </div>
</div>
<script>
let data = [];

function show(name) {
  ["view","add","health"].forEach(function(t){
    document.getElementById("tab-"+t).classList.toggle("hidden", t !== name);
    document.getElementById("tab-"+t).classList.toggle("active", t === name);
  });
  if (name === "view") loadTopics();
  if (name === "health") loadHealth();
  if (name === "add") document.getElementById("add-banner").style.display = "none";
}

async function getJSON(url) {
  const r = await fetch(url);
  return r.json();
}

function pill(ok, text) {
  return '<span class="pill ' + (ok ? "ok" : "bad") + '">' + text + '</span>';
}

function esc(s) {
  const d = document.createElement("div");
  d.textContent = s == null ? "" : String(s);
  return d.innerHTML;
}

let view = { page: 0, size: 25, time: "all", q: "" };
let lastUpdated = "";

function onFilterInput() {
  view.q = document.getElementById("filter").value.toLowerCase();
  view.page = 0;
  renderCards();
}
function setPageSize(v) { view.size = parseInt(v, 10) || 25; view.page = 0; renderCards(); }
function setTimeFilter(v) { view.time = v; view.page = 0; renderCards(); }
function pageGo(d) { view.page = Math.max(0, view.page + d); renderCards(); }

function timeCutoff() {
  const now = Date.now(), H = 3600000;
  if (view.time === "1h") return now - H;
  if (view.time === "24h") return now - 24 * H;
  if (view.time === "7d") return now - 7 * 24 * H;
  if (view.time === "today") { const d = new Date(); d.setHours(0, 0, 0, 0); return d.getTime(); }
  return null;
}

async function loadTopics(force) {
  const statusEl = document.getElementById("status");
  const cardsEl = document.getElementById("cards");
  statusEl.innerHTML = "Loading topics...";
  const j = await getJSON("/api/topics" + (force ? "?refresh=1" : ""));
  if (j.error) {
    statusEl.innerHTML = "";
    cardsEl.innerHTML = '<div class="banner err">' + esc(j.error) + '</div>';
    return;
  }
  data = j.topics || [];
  lastUpdated = j.generated_at || "";
  data.sort(function(a, b){
    const wa = a.when || "", wb = b.when || "";
    if (wa !== wb) return wa < wb ? 1 : -1;
    return (b.size || 0) - (a.size || 0);
  });
  view.page = 0;
  renderCards();
}

function renderCards() {
  const cardsEl = document.getElementById("cards");
  const cutoff = timeCutoff();
  const filtered = data.filter(function(t){
    if (view.q && (t.topic + " " + (t.snippet || "")).toLowerCase().indexOf(view.q) === -1) return false;
    if (cutoff !== null && (!t.ts || t.ts < cutoff)) return false;
    return true;
  });
  const total = filtered.length;
  const pages = Math.max(1, Math.ceil(total / view.size));
  if (view.page >= pages) view.page = pages - 1;
  const start = view.page * view.size;
  const shown = filtered.slice(start, start + view.size);
  document.getElementById("status").innerHTML = total + " topic(s)" +
    (lastUpdated ? " · data as of " + esc(lastUpdated) : "");
  document.getElementById("pageinfo").textContent = "page " + (view.page + 1) + " / " + pages +
    " (" + (total ? start + 1 : 0) + "\u2013" + Math.min(start + view.size, total) + " of " + total + ")";
  document.getElementById("updated").textContent = lastUpdated ? "last updated " + lastUpdated : "";
  if (!shown.length) {
    cardsEl.innerHTML = '<div class="banner ok">No matching topics in this window.</div>';
    return;
  }
  cardsEl.innerHTML = shown.map(function(t){
    const size = t.size ? t.size + " B" : "empty";
    const snip = t.snippet ? '<div class="snip">' + esc(t.snippet) + '</div>' : "";
    const when = t.when ? '<span class="when">' + esc(t.when) + '</span> · ' : "";
    return '<div class="card" onclick="openNote(this)" data-topic="' + esc(t.topic) + '"><div class="topic">' + esc(t.topic) + '</div>' +
           '<div class="meta">' + when + size + (t.error ? " · " + esc(t.error) : "") + '</div>' + snip + '</div>';
  }).join("");
}

function applyFilter() { loadTopics(); }

async function openNote(el) {
  const topic = el.getAttribute("data-topic");
  const box = document.getElementById("note-modal");
  document.getElementById("note-title").textContent = topic;
  document.getElementById("note-body").textContent = "Loading...";
  box.classList.remove("hidden");
  try {
    const j = await getJSON("/api/note?topic=" + encodeURIComponent(topic));
    document.getElementById("note-body").textContent = j.error ? ("ERROR: " + j.error) : (j.body || "(empty)");
  } catch (e) {
    document.getElementById("note-body").textContent = "failed: " + e;
  }
}
function closeNote() { document.getElementById("note-modal").classList.add("hidden"); }
document.addEventListener("keydown", function (e) { if (e.key === "Escape") closeNote(); });

async function loadHealth() {
  const j = await getJSON("/api/health");
  let html = "";
  html += '<div class="banner ' + (j.status === "ok" ? "ok" : "err") + '">' + esc(j.message) + '</div>';
  html += '<div class="card">';
  html += '<div class="topic">CLI</div><div class="meta">' + (j.cli ? esc(j.cli) : "<i>not resolved</i>") + '</div>';
  html += '<div class="meta">Broker: ' + esc(j.broker_host + ":" + j.broker_port) + ' ' +
          (j.broker_reachable ? pill(true, "reachable") : pill(false, "unreachable")) + '</div>';
  html += '<div class="meta">Repo: <a href="' + esc(j.repo) + '" style="color:var(--accent)">' + esc(j.repo) + '</a></div>';
  html += '</div>';
  document.getElementById("health-out").innerHTML = html;
}

async function doSend() {
  const topic = document.getElementById("add-topic").value.trim();
  const subject = document.getElementById("add-subject").value.trim();
  const message = document.getElementById("add-message").value;
  const banner = document.getElementById("add-banner");
  const result = document.getElementById("send-result");
  banner.style.display = "none";
  result.innerHTML = "";
  if (!topic) { banner.textContent = "Topic is required."; banner.style.display = "block"; return; }
  if (!message && !subject) { banner.textContent = "Message is required."; banner.style.display = "block"; return; }
  const fullTopic = subject ? topic.replace(/\/+$/, "") + "/" + subject : topic;
  let btn = document.getElementById("send-btn");
  btn.disabled = true; btn.textContent = "Sending...";
  try {
    const resp = await fetch("/api/send", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({topic: fullTopic, message: message})
    });
    const j = await resp.json();
    const ok = j.ok;
    banner.textContent = j.output || (ok ? "sent" : "send failed");
    banner.className = "banner " + (ok ? "ok" : "err");
    banner.style.display = "block";
    result.innerHTML = '<pre>' + esc(j.output || "") + '</pre>';
  } catch (e) {
    banner.textContent = "Request failed: " + e;
    banner.className = "banner err";
    banner.style.display = "block";
  } finally {
    btn.disabled = false; btn.textContent = "Send retained message";
  }
}

loadTopics();
</script>
</body>
</html>
"""


class DashboardHandler(BaseHTTPRequestHandler):
    server_version = "COMSDashboard/1.0"

    def _send_json(self, obj, status=200):
        payload = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def _send_text(self, text, status=200, ctype="text/html; charset=utf-8"):
        payload = text.encode("utf-8")
        try:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
        except (ConnectionResetError, BrokenPipeError, ConnectionAbortedError, OSError):
            # a browser that navigates away mid-response must not kill the server
            return

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)
        if path == "/" or path == "/index.html":
            self._send_text(HTML_PAGE)
            return
        if path == "/api/topics":
            prefix = (query.get("prefix") or [""])[0].strip() or None
            want_snips = (query.get("snippets") or ["0"])[0] in ("1", "true", "yes")
            try:
                want_fresh = (query.get("refresh") or ["0"])[0] in ("1", "true", "yes")
                topics = None if want_fresh else _cache_get(prefix)
                if topics is None:
                    topics = list_topics(prefix)
                    _cache_put(prefix, topics)
            except ComsUnavailable as exc:
                self._send_json({"error": str(exc)})
                return
            # Fetch a small snippet for the top cards, in parallel so the page
            # stays responsive (a single `note` subprocess is ~1-2s).
            def _with_snippet(item):
                body, err = read_note(item["topic"])
                if err:
                    item["error"] = err
                else:
                    item["snippet"] = body[:300]
                return item
            if want_snips:
                with ThreadPoolExecutor(max_workers=6) as ex:
                    list(ex.map(_with_snippet, topics[:8]))
            stamp = time.strftime("%Y-%m-%d %H:%M")
            for t in topics:
                w = topic_when(t["topic"])
                ts = topic_ts(t["topic"])
                if not w:
                    # MQTT retained messages carry no timestamp: fall back to
                    # first-seen, persisted so it stays stable across restarts.
                    seen = _SEEN.setdefault(t["topic"], stamp)
                    w = "seen " + seen
                    ts = parsed_seen_ts(seen)
                t["when"] = w
                t["ts"] = ts
            _seen_save()
            self._send_json({"topics": topics,
                             "generated_at": time.strftime("%Y-%m-%d %H:%M:%S %Z")})
            return
        if path == "/api/note":
            topic = (query.get("topic") or [""])[0].strip()
            if not topic:
                self._send_json({"error": "missing topic"}, status=400)
                return
            cached = _note_cached(topic)
            if cached is not None:
                self._send_json({"topic": topic, "body": cached, "cached": True})
                return
            body, err = read_note(topic)
            if err:
                self._send_json({"error": err})
            else:
                _note_put(topic, body)
                self._send_json({"topic": topic, "body": body})
            return
        if path == "/api/health":
            self._send_json(coms_check_dict())
            return
        self._send_text("Not found", status=404, ctype="text/plain")

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path != "/api/send":
            self._send_json({"error": "not found"}, status=404)
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else b"{}"
            payload = json.loads(body.decode("utf-8", "replace"))
        except Exception:
            self._send_json({"ok": False, "output": "bad request"}, status=400)
            return
        topic = str(payload.get("topic") or "").strip()
        message = str(payload.get("message") or "")
        if not topic or not message:
            self._send_json({"ok": False, "output": "topic and message are required"}, status=400)
            return
        ok, output = send_message(topic, message)
        self._send_json({"ok": ok, "output": output})

    def log_message(self, fmt, *args):  # keep the server console quiet
        sys.stderr.write("[coms-dashboard] %s\n" % (fmt % args))


def dashboard_url(port=DASHBOARD_PORT):
    return "http://127.0.0.1:%d" % port


def start_dashboard(port=DASHBOARD_PORT, open_browser=True):
    """Run the dashboard server (blocking) on *port*."""
    host = "127.0.0.1"
    httpd = ThreadingHTTPServer((host, port), DashboardHandler)
    print("COMS dashboard listening on %s" % dashboard_url(port))
    print("(Ctrl-C to stop)")
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(dashboard_url(port))).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


def _prewarm():
    """Prime the topic cache in the background so the first page load is instant."""
    try:
        topics = _cache_get(None)
        if topics is None:
            topics = list_topics(None)
            _cache_put(None, topics)
    except Exception:
        pass


def main(argv=None):
    _seen_load()
    threading.Thread(target=_prewarm, daemon=True).start()
    argv = list(sys.argv[1:] if argv is None else argv)
    port = DASHBOARD_PORT
    if "--port" in argv:
        idx = argv.index("--port")
        try:
            port = int(argv[idx + 1])
        except (IndexError, ValueError):
            print("--port needs a port number")
            return 2
    open_browser = "--no-browser" not in argv
    if any(a in argv for a in ("-h", "--help", "help")):
        print("Usage: python coms_dashboard.py [--port PORT] [--no-browser]")
        return 0
    start_dashboard(port, open_browser)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
