#!/usr/bin/env python3
"""Parallel HTTP status sweep for a dashboard/link audit.
Usage: python link_sweep.py urls.txt out.json
Input: one URL per line. Output: JSON {url: final_status} plus non-200 list to stdout.
Treat 403 as ambiguous (WAF/proxy) — confirm in the authenticated browser before calling dead.
"""
import json, sys, urllib.request, urllib.error, concurrent.futures as cf

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

def check(url):
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=25) as r:
            return url, str(r.status)
    except urllib.error.HTTPError as e:
        return url, str(e.code)
    except Exception:
        return url, "ERR"

def main():
    src, out = sys.argv[1], sys.argv[2]
    urls = [l.strip() for l in open(src, encoding="utf-8") if l.strip()]
    results = {}
    with cf.ThreadPoolExecutor(max_workers=12) as ex:
        for u, code in ex.map(check, urls):
            results[u] = code
    json.dump(results, open(out, "w"), indent=1)
    bad = {u: c for u, c in results.items() if c not in ("200", "301", "302")}
    print(f"CHECKED {len(results)} NON200 {len(bad)}")
    for u, c in sorted(bad.items()):
        print(c, "|", u)

if __name__ == "__main__":
    main()
