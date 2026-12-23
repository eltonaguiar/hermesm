"""Latest-run status per workflow, read from the GitHub Actions UI through BrowserOS neo.

No GitHub API, no token, no rate limit: one navigate+read per workflow against
/actions?query=workflow:"<name>", which returns that workflow's runs newest-first.

    python neo_sweep.py --names names.json --out part_A.json --offset 0 --limit 33

names.json is a JSON array of workflow DISPLAY names (as printed in run rows).
Slices are disjoint, so several RUNNER children can run this concurrently and the
parent merges the --out files.
"""
import argparse
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter

URL = "http://127.0.0.1:9010/mcp"
DEFAULT_REPO = "https://github.com/owner/repo"


def rpc(method, params=None, sid=None, timeout=200):
    body = {"jsonrpc": "2.0", "id": 1, "method": method}
    if params is not None:
        body["params"] = params
    h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    if sid:
        h["mcp-session-id"] = sid
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), headers=h)
    r = urllib.request.urlopen(req, timeout=timeout)
    msgs = [json.loads(l[5:]) for l in r.read().decode().splitlines()
            if l.startswith("data:") and l[5:].strip()]
    return msgs, r.headers.get("mcp-session-id")


def call(name, args, sid, timeout=200):
    msgs, _ = rpc("tools/call", {"name": name, "arguments": args}, sid, timeout)
    return "\n".join(c["text"] for m in msgs
                     for c in m.get("result", {}).get("content", []) if c.get("type") == "text")


def parse(t):
    """Split the rendered run list into rows. The conclusion phrase is verbose
    ('completed successfully', 'failed', 'currently running'), so match it generically
    instead of testing for 'failed:' or 'success'."""
    out = []
    for b in t.split("- #### ")[1:]:
        m = re.search(r"/actions/runs/(\d+)", b)
        c = re.search(r"\n([a-z][a-z ]+?):\*\*(.+?)\*\*#(\d+):", b)
        d = re.search(r"([A-Z][a-z]{2} \d+, \d{4})", b)
        if not m:
            continue
        out.append({"run": m.group(1),
                    "concl": (c.group(1).strip() if c else ""),
                    "name": (c.group(2) if c else ""),
                    "date": (d.group(1) if d else "")})
    return out


def sweep(repo, names, out_path):
    _, sid = rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                "clientInfo": {"name": "neo-sweep", "version": "1"}})
    opened = call("tabs", {"action": "new", "url": repo + "/actions"}, sid)
    m = re.search(r"opened page (\d+)", opened)
    if not m:
        print("FATAL: could not open a tab:", opened[:200])
        return 2
    page = int(m.group(1))

    rows = []
    for i, nm in enumerate(names, 1):
        q = urllib.parse.quote('workflow:"%s"' % nm)
        try:
            call("navigate", {"page": page, "url": "%s/actions?query=%s" % (repo, q)}, sid)
            txt = ""
            for _ in range(8):
                txt = call("read", {"page": page, "format": "markdown"}, sid)
                if "actions/runs/" in txt:
                    break
                time.sleep(1.5)
            got = parse(txt)
            top = got[0] if got else {}
            rows.append({"name": nm, "concl": top.get("concl", "NO RUNS"),
                         "run": top.get("run", ""), "date": top.get("date", ""),
                         "rows": len(got)})
        except Exception as e:  # noqa: BLE001 - keep the sweep going
            rows.append({"name": nm, "concl": "ERROR:%s" % type(e).__name__,
                         "run": "", "date": "", "rows": 0})
        if i % 10 == 0:
            print("  progress %d/%d" % (i, len(names)), flush=True)

    json.dump(rows, open(out_path, "w", encoding="utf-8"), indent=1)
    print("WROTE %s rows=%d" % (out_path, len(rows)))
    print("CONCLUSIONS:", json.dumps(dict(Counter(r["concl"] for r in rows))))
    for r in rows[:6]:
        print("ROW", json.dumps(r))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--names", required=True, help="JSON array of workflow display names")
    ap.add_argument("--out", required=True)
    ap.add_argument("--repo", default=DEFAULT_REPO, help="https://github.com/<owner>/<repo>")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--offset", type=int, default=0)
    a = ap.parse_args()
    names = json.load(open(a.names, encoding="utf-8"))
    names = names[a.offset:(a.offset + a.limit) if a.limit else None]
    return sweep(a.repo.rstrip("/"), names, a.out)


if __name__ == "__main__":
    sys.exit(main())
