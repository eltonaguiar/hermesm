#!/usr/bin/env python3
"""Read-only HTTP browser for a Hermes skill library.

Binds 127.0.0.1 ONLY. Reach it from another machine through an SSH tunnel:

    ssh -N -L 8787:127.0.0.1:8787 <user>@<windows-host>
    # then open http://127.0.0.1:8787

Routes
    /                    index: skill name, description, path, size
    /skill?p=<relpath>   rendered SKILL.md + links to its references/scripts/templates/assets
    /raw?p=<relpath>     text/plain for any file under the skills root
    /search?q=<term>     case-insensitive grep across every SKILL.md

Design notes that matter
  * GET only, no upload route, no writes.
  * Every path goes through safe(): abspath prefix check against the skills root, so `..` cannot escape.
  * The HTML template is filled by str.replace with __TOKEN__ placeholders, NOT by %-formatting: a CSS rule such as
    `width:100%` inside a %-formatted string raises `unsupported format character` and the index returns HTTP 400
    while /search still works, which looks like a routing bug rather than a template bug.
  * Stop it by PID (`taskkill /PID <pid> /F` on Windows). Never by image name: every other Hermes Python process
    shares the interpreter name, and the agent's own command guard blocks such a command anyway.
"""
import os, html, urllib.parse, socketserver, http.server

ROOT = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "hermes", "skills")
PORT = int(os.environ.get("SKILLS_PORT", "8787"))
HOST = "127.0.0.1"


def safe(rel):
    """Resolve rel under ROOT or raise. Blocks traversal and non-files."""
    p = os.path.abspath(os.path.join(ROOT, rel.replace("/", os.sep)))
    if not p.startswith(os.path.abspath(ROOT)):
        raise ValueError("outside root")
    if not os.path.isfile(p):
        raise ValueError("not a file")
    return p


def front(text):
    """Pull name/description out of YAML frontmatter without needing PyYAML."""
    name = desc = ""
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end > 0:
            for line in text[3:end].splitlines():
                k, _, v = line.partition(":")
                if k.strip().lower() == "name":
                    name = v.strip()
                elif k.strip().lower() == "description":
                    desc = v.strip().strip('\"')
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
            except OSError:
                txt = ""
            name, desc = front(txt)
            out.append({
                "rel": rel,
                "dir": os.path.relpath(dirpath, ROOT).replace(os.sep, "/"),
                "name": name or os.path.basename(dirpath),
                "desc": desc,
                "size": os.path.getsize(p),
            })
    out.sort(key=lambda x: (x["dir"].count("/"), x["dir"].lower()))
    return out


PAGE = """<!doctype html><meta charset="utf-8"><title>Hermes skills</title>
<style>
body{font:14px/1.5 -apple-system,Segoe UI,sans-serif;margin:24px;max-width:1100px}
h1{font-size:20px}
table{border-collapse:collapse;width:100%}
td,th{border-bottom:1px solid #e5e5e5;padding:6px 8px;vertical-align:top;text-align:left}
code{background:#f4f4f4;padding:1px 4px;border-radius:3px}
.small{color:#666;font-size:12px}
a{color:#0645ad;text-decoration:none}a:hover{text-decoration:underline}
</style>
<h1>Hermes skill library (__N__ skills)</h1>
<p class="small">root: <code>__ROOT__</code> &middot; read-only &middot; search: <code>/search?q=...</code></p>
<form action="/search" method="get"><input name="q" placeholder="search skills" size="40"> <button>search</button></form>
__ROWS__
"""


class Handler(http.server.BaseHTTPRequestHandler):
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
                rows = "".join(
                    "<tr><td><a href='/skill?p=%s'>%s</a><div class='small'>%s</div></td>"
                    "<td><code>%s</code><div class='small'>%d B</div></td></tr>"
                    % (urllib.parse.quote(s["rel"]), html.escape(s["name"]),
                       html.escape(s["desc"]), html.escape(s["dir"]), s["size"])
                    for s in skills())
                page = (PAGE.replace("__N__", str(len(skills())))
                            .replace("__ROOT__", html.escape(ROOT))
                            .replace("__ROWS__", "<table><tr><th>skill</th><th>path</th></tr>" + rows + "</table>"))
                self.send_body(page)

            elif u.path == "/skill":
                rel = q.get("p", [""])[0]
                path = safe(rel)
                txt = open(path, encoding="utf-8", errors="replace").read()
                links = []
                for sub in ("references", "templates", "scripts", "assets"):
                    sd = os.path.join(os.path.dirname(path), sub)
                    if os.path.isdir(sd):
                        for f in sorted(os.listdir(sd))[:60]:
                            fp = os.path.join(sd, f)
                            if os.path.isfile(fp):
                                rr = os.path.relpath(fp, ROOT).replace(os.sep, "/")
                                links.append("<li><a href='/raw?p=%s'>%s</a></li>"
                                             % (urllib.parse.quote(rr), html.escape(sub + "/" + f)))
                extra = ("<h3>linked files</h3><ul>" + "".join(links) + "</ul>") if links else ""
                body = ("<!doctype html><meta charset='utf-8'><style>body{font:14px/1.55 -apple-system,"
                        "Segoe UI,sans-serif;margin:24px;max-width:1000px}pre{background:#f7f7f7;padding:14px;"
                        "white-space:pre-wrap}</style>"
                        "<p><a href='/'>all skills</a> &middot; <a href='/raw?p=%s'>raw</a> &middot; <code>%s</code></p>"
                        "<pre>%s</pre>%s"
                        % (urllib.parse.quote(rel), html.escape(rel), html.escape(txt), extra))
                self.send_body(body)

            elif u.path == "/raw":
                path = safe(q.get("p", [""])[0])
                self.send_body(open(path, encoding="utf-8", errors="replace").read(),
                               "text/plain; charset=utf-8")

            elif u.path == "/search":
                term = q.get("q", [""])[0].lower()
                hits = []
                for s in skills():
                    try:
                        t = open(safe(s["rel"]), encoding="utf-8", errors="replace").read()
                    except OSError:
                        continue
                    for i, line in enumerate(t.splitlines(), 1):
                        if term and term in line.lower():
                            hits.append((s, i, line.strip()[:200]))
                rows = "".join(
                    "<tr><td><a href='/skill?p=%s'>%s</a><div class='small'>%s:%d</div></td><td><code>%s</code></td></tr>"
                    % (urllib.parse.quote(s["rel"]), html.escape(s["name"]),
                       html.escape(s["dir"]), ln, html.escape(line))
                    for s, ln, line in hits[:400])
                self.send_body("<!doctype html><meta charset='utf-8'><h1>%d hits for <code>%s</code></h1>"
                               "<p><a href='/'>back</a></p><table>%s</table>"
                               % (len(hits), html.escape(term), rows))
            else:
                self.send_body("not found", "text/plain", 404)
        except Exception as exc:  # noqa: BLE001 - report, never crash the server
            self.send_body("error: %s" % exc, "text/plain", 400)


if __name__ == "__main__":
    print("serving %s on http://%s:%d" % (ROOT, HOST, PORT), flush=True)
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    with socketserver.ThreadingTCPServer((HOST, PORT), Handler) as httpd:
        httpd.serve_forever()
