#!/usr/bin/env python3
"""Crawl a deployed GitHub Pages docs site: 404 pages + missing #anchors.

Edit BASE/HOST/PREFIX for the site, then: python3 check_live.py
Exit 1 if any broken page or anchor is found.
"""
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://eltonaguiar.github.io/ServiceNow_Learning_TSOM-_CSM_FSM_SalesCRM_HAM_ITSM/"
HOST = "eltonaguiar.github.io"
PREFIX = "/ServiceNow_Learning_TSOM-_CSM_FSM_SalesCRM_HAM_ITSM/"
LIMIT = 200


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "hermes-linkcheck"})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception:
        return 0, ""


def ids_of(html):
    return set(re.findall(r'id="([^"]+)"', html))


def hrefs(html, base):
    out = []
    for m in re.finditer(r'<a\s[^>]*href="([^"]+)"', html, re.I):
        h = m.group(1).strip()
        if not h or h.startswith(("mailto:", "javascript:", "tel:", "data:")):
            continue
        out.append(urllib.parse.urljoin(base, h))
    return out


def main():
    seen, queue, pages = set(), [BASE], {}
    while queue and len(seen) < LIMIT:
        url = queue.pop(0)
        if url in seen:
            continue
        seen.add(url)
        status, html = get(url)
        pages[url] = (status, html)
        if status != 200:
            continue
        for link in hrefs(html, url):
            p = urllib.parse.urlparse(link)
            if p.netloc and p.netloc != HOST:
                continue
            if not p.path.startswith(PREFIX):
                continue
            clean = urllib.parse.urlunparse(p._replace(fragment="", query=""))
            if clean not in seen and len(seen) + len(queue) < LIMIT:
                queue.append(clean)

    broken_pages = [(u, s) for u, (s, _) in pages.items() if s != 200]
    broken_anchors = []
    checked = 0
    for url, (status, html) in list(pages.items()):
        if status != 200:
            continue
        for link in hrefs(html, url):
            p = urllib.parse.urlparse(link)
            if p.netloc and p.netloc != HOST:
                continue
            if not p.path.startswith(PREFIX) or not p.fragment:
                continue
            target = urllib.parse.urlunparse(p._replace(fragment="", query=""))
            if target not in pages:
                pages[target] = get(target)
            tstatus, thtml = pages[target]
            checked += 1
            if tstatus != 200:
                broken_anchors.append((url, link, "target http %s" % tstatus))
            elif p.fragment not in ids_of(thtml):
                broken_anchors.append((url, link, "missing #id"))

    print("pages_crawled: %d" % len(pages))
    print("anchor_links_checked: %d" % checked)
    print("broken_pages: %d" % len(broken_pages))
    for u, s in broken_pages:
        print("  PAGE %s %s" % (s, u))
    print("broken_anchors: %d" % len(broken_anchors))
    for u, link, why in broken_anchors:
        print("  ANCHOR %s | %s -> %s" % (why, u.replace(BASE, "/"), link.replace(BASE, "/")))
    return 1 if (broken_pages or broken_anchors) else 0


if __name__ == "__main__":
    sys.exit(main())
