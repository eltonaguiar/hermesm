#!/usr/bin/env python3
"""Zero-API GitHub Actions status sweep through BrowserOS neo (MCP on 127.0.0.1:9010).

Two modes, both read the Actions UI and never call api.github.com:

  # latest run status per workflow display name
  python neo_gha_sweep.py sweep --repo OWNER/REPO --names names.json --out status.json [--offset N --limit N]

  # failing-step log for one or more jobs
  python neo_gha_sweep.py joblog --repo OWNER/REPO --manifest jobs.json --outdir logs/

names.json   : ["Workflow Display Name", ...]
jobs.json    : [{"name": "...", "run": "123", "job": "456"}, ...]

Design notes that matter (learned the hard way):
  * initialize returns the session id in the `mcp-session-id` RESPONSE HEADER, not the body.
  * responses are SSE: keep lines starting with 'data:' and json.loads(line[5:]).
  * reads truncate at ~15 KB and spill full text to disk; follow the spill path or you lose
    the tail of the log - which is exactly where the traceback is.
  * strip per-line step anchors `[24](https://github.com/...#step:5:24)` before matching.
  * per-workflow filter is ?query=workflow%3A%22<name>%22 ; ?page=N works on runs lists,
    NOT on the landing page's workflow sidebar (it returns the same 50 links forever).
"""
import argparse, json, os, re, sys, time, urllib.parse, urllib.request

MCP = os.environ.get("NEO_MCP", "http://127.0.0.1:9010/mcp")


def _rpc(method, params=None, sid=None, timeout=240):
    body = {"jsonrpc": "2.0", "id": 1, "method": method}
    if params is not None:
        body["params"] = params
    headers = {"Content-Type": "application/json",
               "Accept": "application/json, text/event-stream"}
    if sid:
        headers["mcp-session-id"] = sid
    req = urllib.request.Request(MCP, data=json.dumps(body).encode(), headers=headers)
    resp = urllib.request.urlopen(req, timeout=timeout)
    msgs = [json.loads(line[5:]) for line in resp.read().decode().splitlines()
            if line.startswith("data:") and line[5:].strip()]
    return msgs, resp.headers.get("mcp-session-id")


def _call(name, args, sid, timeout=240):
    msgs, _ = _rpc("tools/call", {"name": name, "arguments": args}, sid, timeout)
    return "\n".join(c["text"] for m in msgs
                     for c in m.get("result", {}).get("content", []) if c.get("type") == "text")


def _session():
    _, sid = _rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                 "clientInfo": {"name": "neo-gha", "version": "1"}})
    if not sid:
        sys.exit("neo did not return an mcp-session-id header")
    return sid


def _page(sid, url):
    out = _call("tabs", {"action": "new", "url": url}, sid)
    m = re.search(r"opened page (\d+)", out)
    if not m:
        sys.exit("could not open a tab: " + out[:200])
    return int(m.group(1))


def _strip(text):
    text = re.sub(r"\[(\d+)\]\(https://github\.com/[^)]*#step:[^)]*\)", "", text)
    text = re.sub(r"\[(?:END_)?UNTRUSTED_PAGE_CONTENT[^\]]*\]", "", text)
    return text


def _follow_spill(text):
    """A truncated read names the file holding the full text; open it."""
    m = re.search(r"Full content \((\d+) chars\) saved to: ([^\r\n]+)", text)
    if not m:
        return text
    spill = m.group(2).strip()
    for cand in (spill, os.path.join(os.path.dirname(spill), m.group(1))):
        if os.path.isfile(cand):
            try:
                return open(cand, encoding="utf-8", errors="replace").read()
            except OSError:
                pass
    return text


def _read(page, sid, need="actions/runs/", tries=10):
    text = ""
    for _ in range(tries):
        text = _call("read", {"page": page, "format": "markdown"}, sid)
        if need in text:
            break
        time.sleep(1.5)
    return _follow_spill(_strip(text))


def _rows(text):
    """Parse `- #### [title](.../runs/<id>)` blocks from a runs list."""
    out = []
    for block in text.split("- #### ")[1:]:
        m = re.search(r"/actions/runs/(\d+)", block)
        if not m:
            continue
        concl = re.search(r"\n([a-z][a-z ]+?):\*\*(.+?)\*\*#(\d+):", block)
        date = re.search(r"([A-Z][a-z]{2} \d+, \d{4})", block)
        out.append({"run": m.group(1),
                    "concl": concl.group(1).strip() if concl else "",
                    "name": concl.group(2) if concl else "",
                    "date": date.group(1) if date else ""})
    return out


def cmd_sweep(a):
    names = json.load(open(a.names, encoding="utf-8"))
    names = names[a.offset:(a.offset + a.limit) if a.limit else None]
    sid = _session()
    page = _page(sid, "https://github.com/%s/actions" % a.repo)
    rows = []
    for i, name in enumerate(names, 1):
        q = urllib.parse.quote('workflow:"%s"' % name)
        _call("navigate", {"page": page,
                           "url": "https://github.com/%s/actions?query=%s" % (a.repo, q)}, sid)
        got = _rows(_read(page, sid))
        top = got[0] if got else {}
        rows.append({"name": name, "concl": top.get("concl", "NO RUNS"),
                     "run": top.get("run", ""), "date": top.get("date", ""),
                     "rows": len(got)})
        if i % 10 == 0:
            print("  progress %d/%d" % (i, len(names)), flush=True)
    json.dump(rows, open(a.out, "w", encoding="utf-8"), indent=1)
    from collections import Counter
    print("WROTE %s rows=%d" % (a.out, len(rows)))
    print("CONCLUSIONS:", json.dumps(dict(Counter(r["concl"] for r in rows))))
    for r in rows[:6]:
        print("ROW", json.dumps(r))
    _call("tabs", {"action": "close", "page": page}, sid)


def cmd_joblog(a):
    os.makedirs(a.outdir, exist_ok=True)
    man = json.load(open(a.manifest, encoding="utf-8"))
    sid = _session()
    page = _page(sid, "https://github.com/%s/actions" % a.repo)
    for item in man:
        url = ("https://github.com/%s/actions/runs/%s/job/%s"
               % (a.repo, item.get("run", ""), item["job"]))
        _call("navigate", {"page": page, "url": url}, sid)
        text = _read(page, sid, need="step", tries=12)
        slug = re.sub(r"[^a-z0-9]+", "-", item["name"].lower()).strip("-")[:60]
        open(os.path.join(a.outdir, slug + ".txt"), "w", encoding="utf-8").write(text)
        lines = [re.sub(r"\s+", " ", l).strip() for l in text.splitlines() if l.strip()]
        errs = [l for l in lines
                if re.search(r"(Traceback|Error:|ERROR|::error::|Access denied|TimeoutError|"
                             r"ModuleNotFound|KeyError|fatal:|HARD_STOP)", l)]
        print("=" * 70)
        print("### %s (%d chars)" % (item["name"], len(text)))
        for l in errs[:5]:
            print("   * " + l[:200])
    _call("tabs", {"action": "close", "page": page}, sid)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sweep")
    s.add_argument("--repo", required=True)
    s.add_argument("--names", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--offset", type=int, default=0)
    s.add_argument("--limit", type=int, default=0)
    j = sub.add_parser("joblog")
    j.add_argument("--repo", required=True)
    j.add_argument("--manifest", required=True)
    j.add_argument("--outdir", default="logs")
    a = ap.parse_args()
    return cmd_sweep(a) or 0 if a.cmd == "sweep" else cmd_joblog(a) or 0


if __name__ == "__main__":
    raise SystemExit(main())
