#!/usr/bin/env python3
"""Lint markdown docs for Jekyll/GitHub Pages link failures.

Checks: .md links (404 on Pages), broken pretty-URL targets, missing #anchors,
duplicate heading slugs, and the setext `---` capture bug.

Usage: python3 lint_links.py <repo-root>
Exit 1 if any ERROR.
"""
import os
import re
import sys
from urllib.parse import urljoin, urlsplit

EXCLUDE_DIRS = {".git", "node_modules", ".venv", "vendor", "_site", ".jekyll-cache"}
SKIP_FILE = re.compile(r"(\.backup-[^/]*\.md|\.bak)$", re.I)
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
HREF = re.compile(r'<a\s[^>]*href="([^"]+)"', re.I)
HEAD = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
SETEXT = re.compile(r"^(=+|-+)\s*$")


def slug(text):
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = text.strip().lower()
    text = re.sub(r"[^\w\s-]", "", text, flags=re.UNICODE)
    return text.strip().replace(" ", "-")


def analyze(lines):
    ids_all = set()
    base_counts = {}
    dup = []
    setext = []
    in_fence = False
    for i, raw in enumerate(lines):
        s = raw.rstrip("\r\n")
        if s.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = HEAD.match(s)
        text = None
        if m:
            text = m.group(2)
        elif i + 1 < len(lines) and s.strip() and SETEXT.match(lines[i + 1].rstrip("\r\n")):
            text = s.strip()
            if re.match(r"^\s*[-*+]\s", s) or "](#" in s:
                setext.append((i + 1, "line followed by --- becomes an H2 (setext); move it into the list or add a blank line"))
        if text is None:
            continue
        explicit = None
        me = re.search(r"\{#([^}]+)\}\s*$", text)
        if me:
            explicit = me.group(1)
            text = text[: me.start()].rstrip()
        base = explicit or slug(text)
        if not base:
            continue
        if base in base_counts:
            base_counts[base] += 1
            key = "%s-%d" % (base, base_counts[base])
            dup.append((i + 1, base, key))
        else:
            base_counts[base] = 0
            key = base
        ids_all.add(key)
    return ids_all, dup, setext


def anchor_ok(frag, ids):
    if frag in ids:
        return True
    nf = frag.lstrip("-").replace("--", "-")
    return any(i.lstrip("-").replace("--", "-") == nf for i in ids)


def resolve_repo_file(repo, urlpath):
    rel = urlpath.lstrip("/")
    if rel == "":
        cands = ["index.md", "index.html"]
    elif urlpath.endswith("/"):
        r = rel.rstrip("/")
        cands = [r + "/index.md", r + "/index.html", r + ".md"]
    elif rel.endswith(".md"):
        cands = [rel]
    else:
        cands = [rel + ".md", rel + "/index.md", rel + ".html", rel]
    for c in cands:
        fp = os.path.join(repo, c.replace("/", os.sep))
        if os.path.isfile(fp):
            return fp
    return None


def ids_for(path, cache):
    try:
        mt = os.path.getmtime(path)
    except OSError:
        return set()
    hit = cache.get(path)
    if hit and hit[0] == mt:
        return hit[1]
    with open(path, encoding="utf-8", errors="replace") as fh:
        ids, _, _ = analyze(fh.read().splitlines())
    cache[path] = (mt, ids)
    return ids


def check_file(path, repo, cache):
    with open(path, encoding="utf-8", errors="replace") as fh:
        lines = fh.read().splitlines()
    ids_all, dup, setext = analyze(lines)
    rel = os.path.relpath(path, repo).replace(os.sep, "/")
    if os.path.basename(rel) == "index.md":
        d = os.path.dirname(rel)
        file_url = "/" + (d + "/" if d else "")
    else:
        file_url = "/" + rel[:-3] + "/"
    findings = []
    for n, msg in setext:
        findings.append((n, "WARN", msg))
    for n, base, key in dup:
        findings.append((n, "WARN", "duplicate heading id '%s' (this is '%s'); #%s hits the first" % (base, key, base)))
    in_fence = False
    for i, raw in enumerate(lines):
        s = raw.rstrip("\r\n")
        if s.strip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        for m in list(LINK.finditer(s)) + list(HREF.finditer(s)):
            target = (m.group(1) or "").strip()
            if not target:
                continue
            if target.startswith("#"):
                frag = target[1:]
                if frag and not anchor_ok(frag, ids_all):
                    findings.append((i + 1, "ERROR", "missing same-page anchor #%s" % frag))
                continue
            if "://" in target or target.startswith(("mailto:", "javascript:", "tel:", "data:")):
                continue
            parts = urlsplit(target)
            frag = parts.fragment
            p = parts.path
            if not p:
                if frag and not anchor_ok(frag, ids_all):
                    findings.append((i + 1, "ERROR", "missing anchor #%s" % frag))
                continue
            if p.endswith(".md"):
                findings.append((i + 1, "ERROR", ".md link '%s' 404s on Pages; use the rendered route" % target))
            tgt = urljoin(file_url, p)
            tp = urlsplit(tgt).path
            resolved = resolve_repo_file(repo, tp)
            if resolved is None:
                findings.append((i + 1, "ERROR", "link target 404: %s -> %s" % (target, tp)))
                continue
            if frag:
                tids = ids_for(resolved, cache)
                if not anchor_ok(frag, tids):
                    trel = os.path.relpath(resolved, repo).replace(os.sep, "/")
                    findings.append((i + 1, "ERROR", "missing anchor #%s in %s" % (frag, trel)))
    return findings


def main():
    repo = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".")
    roots = [os.path.join(repo, "docs"), os.path.join(repo, "getting-started")]
    index = os.path.join(repo, "index.md")
    files = []
    for root in roots:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in EXCLUDE_DIRS]
            for fn in filenames:
                if fn.endswith(".md") and not SKIP_FILE.search(fn):
                    files.append(os.path.join(dirpath, fn))
    if os.path.isfile(index):
        files.append(index)
    cache = {}
    errors = 0
    warns = 0
    for path in sorted(files):
        rel = os.path.relpath(path, repo).replace(os.sep, "/")
        for n, sev, msg in check_file(path, repo, cache):
            print("%s:%d [%s] %s" % (rel, n, sev, msg))
            if sev == "ERROR":
                errors += 1
            else:
                warns += 1
    print("\n%d file(s), %d error(s), %d warning(s)" % (len(files), errors, warns))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
