#!/usr/bin/env python3
"""Read-only browser for the Hermes skill library.

Binds 127.0.0.1 ONLY - reach it through an SSH tunnel:
    ssh -N -L 8787:127.0.0.1:8787 <user>@<windows-host>
then open http://127.0.0.1:8787

Routes:  /                       index (name, description, links)
         /skill?p=<relpath>      SKILL.md rendered as text + links to its support files
         /raw?p=<relpath>        text/plain for any file under the skills root
         /search?q=<term>        case-insensitive grep across every SKILL.md

No writes, no uploads, nothing outside the skills root. Templates use __TOKEN__ replacement, NOT %
formatting: the page CSS contains `width:100%}`, which makes `PAGE % (...)` raise
"unsupported format character" and turns the index into an HTTP 400 while other routes keep working.
"""
import os, html, urllib.parse, socketserver, http.server

ROOT = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "hermes", "skills")
PORT = int(os.environ.get("SKILLS_PORT", "8787"))
HOST = "127.0.0.1"


def safe(rel):
    p = os.path.abspath(os.path.join(ROOT, rel.replace("/", os.sep)))
    if not p.startswith(os.path.abspath(ROOT)):
        raise ValueError("outside root")
    if not os.path.isfile(p):
        raise ValueError("not a file")
    return p


def front(text):
    name = desc = ""
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end > 0:
            for line in text[3:end].splitlines():
                if line.lower().startswith("name:"):
                    name = line.split(":", 1)[1].strip()
                elif line.lower().startswith("description:"):
                    desc = line.split(":", 1)[1].strip().strip('"')
    return name, desc


def skills():
    out = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in (".git", "__pycache__", "node_modules")]
        if "SKILL.md" in filenames:
            p = os.path.join(dirpath, "SKILL.md")
            rel = os.path.relpath(p, ROOT).replace(os.sep, "/")
            try:
                txt = open(p, encoding="utf-8", errors="replace").read(6000)
            except Exception:
                txt = ""
            name, desc = front(txt)
            out.append({"rel": rel, "dir": os.path.relpath(dirpath, ROOT).replace(os.sep, "/"),
                        "name": name or os.path.basename(dirpath), "desc": desc,
                        "size": os.path.getsize(p)})
    out.sort(key=lambda x: (x["dir"].count("/"), x["dir"].lower()))
    return out


PAGE = """<!doctype html><meta charset=utf-8><title>Hermes skills</title>
<style>body{font:14px/1.5 -apple-system,Segoe UI,sans-serif;margin:24px;max-width:1100px}
h1{font-size:20px}table{border-collapse:collapse;width:100%}
td,th{border-bottom:1px solid #e5e5e5;padding:6px 8px;vertical-align:top;text-align:left}
code{background:#f4f4f4;padding:1px 4px;border-radius:3px}
.small{color:#666;font-size:12px}pre{background:#f7f7f7;padding:12px;overflow:auto;white-space:pre-wrap}
a{color:#0645ad;text-decoration:none}a:hover{text-decoration:underline}</style>
<h1>Hermes skill library (__N__ skills)</h1>
<p class=small>root: <code>__ROOT__</code> &middot; read-only &middot; search: <code>/search?q=...</code></p>
<form action=/search method=get><input name=q placeholder="search skills" size=40> <button>search</button></form>
__ROWS__
"""


class H(http.server.BaseHTTPRequestHandler):
    server_version = "hermes-skills/1"

    def log_message(self, *a):
        pass

    def send_body(self, body, ctype="text/html; charset=utf-8", code=200):
        data = body.encode("utf-8", "replace")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        try:
            if u.path == "/":
                all_sk = skills()
                rows = "".join(
                    f"<tr><td><a href='/skill?p={urllib.parse.quote(s['rel'])}'>{html.escape(s['name'])}</a>"
                    f"<div class=small>{html.escape(s['desc'])}</div></td>"
                    f"<td><code>{html.escape(s['dir'])}</code><div class=small>{s['size']} B</div></td></tr>"
                    for s in all_sk)
                self.send_body(PAGE.replace("__N__", str(len(all_sk)))
                                   .replace("__ROOT__", html.escape(ROOT))
                                   .replace("__ROWS__", "<table><tr><th>skill</th><th>path</th></tr>"
                                            + rows + "</table>"))
            elif u.path == "/skill":
                rel = q.get("p", [""])[0]
                p = safe(rel)
                txt = open(p, encoding="utf-8", errors="replace").read()
                d = os.path.dirname(p)
                links = []
                for sub in ("references", "templates", "scripts", "assets"):
                    sd = os.path.join(d, sub)
                    if os.path.isdir(sd):
                        for f in sorted(os.listdir(sd))[:40]:
                            fp = os.path.join(sd, f)
                            if os.path.isfile(fp):
                                rr = os.path.relpath(fp, ROOT).replace(os.sep, "/")
                                links.append(f"<li><a href='/raw?p={urllib.parse.quote(rr)}'>"
                                             f"{html.escape(sub + '/' + f)}</a></li>")
                extra = ("<h3>linked files</h3><ul>" + "".join(links) + "</ul>") if links else ""
                body = ("<!doctype html><meta charset=utf-8><style>body{font:14px/1.55 -apple-system,"
                        "Segoe UI,sans-serif;margin:24px;max-width:1000px}pre{background:#f7f7f7;"
                        "padding:14px;white-space:pre-wrap}</style><p><a href='/'>all skills</a> &middot; "
                        f"<a href='/raw?p={urllib.parse.quote(rel)}'>raw</a> &middot; "
                        f"<code>{html.escape(rel)}</code></p><pre>{html.escape(txt)}</pre>{extra}")
                self.send_body(body)
            elif u.path == "/raw":
                p = safe(q.get("p", [""])[0])
                self.send_body(open(p, encoding="utf-8", errors="replace").read(),
                               "text/plain; charset=utf-8")
            elif u.path == "/search":
                term = q.get("q", [""])[0].lower()
                hits = []
                for s in skills():
                    try:
                        t = open(safe(s["rel"]), encoding="utf-8", errors="replace").read()
                    except Exception:
                        continue
                    for i, line in enumerate(t.splitlines(), 1):
                        if term and term in line.lower():
                            hits.append((s, i, line.strip()[:200]))
                rows = "".join(
                    f"<tr><td><a href='/skill?p={urllib.parse.quote(s['rel'])}'>{html.escape(s['name'])}</a>"
                    f"<div class=small>{html.escape(s['dir'])}:{ln}</div></td>"
                    f"<td><code>{html.escape(line)}</code></td></tr>" for s, ln, line in hits[:400])
                self.send_body(f"<!doctype html><meta charset=utf-8><h1>{len(hits)} hits for "
                               f"<code>{html.escape(term)}</code></h1><p><a href='/'>back</a></p>"
                               f"<table>{rows}</table>")
            else:
                self.send_body("not found", "text/plain", 404)
        except Exception as e:
            self.send_body(f"error: {e}", "text/plain", 400)


if __name__ == "__main__":
    print(f"serving {ROOT} on http://{HOST}:{PORT}  (pid {os.getpid()})", flush=True)
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    with socketserver.ThreadingTCPServer((HOST, PORT), H) as httpd:
        httpd.serve_forever()
