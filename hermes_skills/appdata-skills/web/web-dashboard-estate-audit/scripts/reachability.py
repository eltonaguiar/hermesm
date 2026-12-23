#!/usr/bin/env python3
"""Reachability audit for a static page set.

Answers the question a status sweep cannot: which pages can a reader actually REACH?

Usage:
    python reachability.py <dir> [--entry index.html] [--json out.json]
    python reachability.py --base https://example.com/ [--entry index.html]

Reports: total pages, reachable-from-entry, orphaned (not reachable), zero-inbound
(nothing links to it anywhere). Exits non-zero when anything is orphaned, so it can gate CI.

The href regex is deliberately quote-agnostic: matching only href="..." silently skips
href='...' and makes newly-linked pages read as unlinked.
"""
import argparse, json, os, re, sys, urllib.request

HREF = re.compile(r"""href\s*=\s*["']([^"']+)["']""", re.I)
SKIP_PREFIX = ("http://", "https://", "//", "mailto:", "tel:", "javascript:", "data:", "#")


def norm(href):
    """Reduce an href to a bare page filename, or None if it is not an internal page."""
    if not href or href.lower().startswith(SKIP_PREFIX):
        return None
    path = href.split("#")[0].split("?")[0].strip()
    path = path.lstrip("./")
    return path or None


def load_local(d):
    return {f: open(os.path.join(d, f), encoding="utf-8", errors="replace").read()
            for f in os.listdir(d) if f.lower().endswith((".html", ".htm"))}


def load_remote(base, entry):
    """Fetch the entry page, then everything it links to, one hop at a time."""
    seen, pages, queue = set(), {}, [entry]
    while queue:
        p = queue.pop(0)
        if p in seen:
            continue
        seen.add(p)
        try:
            req = urllib.request.Request(base + p, headers={"User-Agent": "reachability-audit"})
            pages[p] = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")
        except Exception:
            continue
        for h in HREF.findall(pages[p]):
            t = norm(h)
            if t and t.lower().endswith((".html", ".htm")) and t not in seen:
                queue.append(t)
    return pages


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir", nargs="?")
    ap.add_argument("--base")
    ap.add_argument("--entry", default="index.html")
    ap.add_argument("--json")
    a = ap.parse_args()

    pages = load_local(a.dir) if a.dir else load_remote(a.base or "", a.entry)
    if not pages:
        sys.exit("no pages found")

    graph, inbound = {}, {p: 0 for p in pages}
    for f, html in pages.items():
        tg = set()
        for h in HREF.findall(html):
            t = norm(h)
            if t in pages and t != f:
                tg.add(t)
        graph[f] = tg
        for t in tg:
            inbound[t] += 1

    reach, queue = set(), [a.entry] if a.entry in pages else []
    while queue:
        cur = queue.pop()
        if cur in reach:
            continue
        reach.add(cur)
        queue.extend(n for n in graph.get(cur, ()) if n not in reach)

    orphaned = sorted(p for p in pages if p not in reach)
    zero = sorted(p for p in pages if inbound[p] == 0 and p != a.entry)

    print("pages            : %d" % len(pages))
    print("reachable from %-16s: %d" % (a.entry, len(reach)))
    print("orphaned         : %d" % len(orphaned))
    print("zero-inbound     : %d" % len(zero))
    if orphaned:
        print("\nORPHANED (200 is not reachable):")
        for p in orphaned:
            tag = "  [NO INBOUND]" if p in zero else ""
            print("  %-48s inbound=%d%s" % (p, inbound[p], tag))

    if a.json:
        json.dump({"total": len(pages), "entry": a.entry, "reachable": sorted(reach),
                   "orphaned": orphaned, "zero_inbound": zero, "inbound_counts": inbound},
                  open(a.json, "w"), indent=1)
        print("\nwrote %s" % a.json)

    sys.exit(1 if orphaned else 0)


if __name__ == "__main__":
    main()
