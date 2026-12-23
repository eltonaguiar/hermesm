#!/usr/bin/env python3
"""DNS-sweep every external host a code base calls, and report the dead ones.

Why this exists
---------------
A dead integration is invisible: the job stays green, the module logs an error per
symbol and produces nothing, or silently falls back. One such host (a whole data
source on a retired subdomain) had been scanning zero rows for weeks. Resolving the
name is the cheapest possible detector, and it costs nothing to run before an audit
rather than after a green-but-empty run reveals it.

What it does
------------
1. Collects `http(s)://<host>` literals from source files (default: .py/.php/.js/.ts).
2. Resolves each unique host in a small thread pool.
3. Prints the dead hosts, ordered by reference count, with one example file each.

Usage
-----
    python dns_host_sweep.py --root .
    python dns_host_sweep.py --root . --skip docs.,example.com,localhost --json out.json

Read the output as CANDIDATES, then classify before acting:
  * API endpoint, primary        -> the integration is dead; find the successor or retire it
  * API endpoint, secondary mirror -> drop the entry (it can never serve a failover)
  * content/placeholder URL      -> not a finding
Always confirm a *successor* with a live request before repointing. Never invent a URL;
check the vendor's own docs (a redirect on the docs domain often names the rebrand).
"""
from __future__ import annotations

import argparse
import collections
import concurrent.futures
import json
import os
import re
import socket
import sys

HOST_RE = re.compile(r"https?://([A-Za-z0-9][A-Za-z0-9._-]*)")
EXTS = (".py", ".php", ".js", ".ts", ".mjs", ".sh")
DEFAULT_SKIP = (
    "localhost",
    "127.0.0.1",
    "0.0.0.0",
    "example.com",
    "example.org",
    "w3.org",
    "json-schema.org",
    "githubusercontent.com",
    "schemas.",
)


def _clean(host: str) -> str | None:
    host = host.lower().strip(".")
    labels = host.split(".")
    if len(labels) < 2 or any(not lab for lab in labels):
        return None          # '.com' fragments and stray dots from regex edges
    if not re.fullmatch(r"[a-z0-9.-]+", host):
        return None
    return host


def collect(root: str, exts) -> tuple[dict[str, int], dict[str, str]]:
    counts: dict[str, int] = collections.Counter()
    example: dict[str, str] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [
            d for d in dirnames
            if d not in {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build"}
        ]
        for name in filenames:
            if not name.endswith(exts):
                continue
            path = os.path.join(dirpath, name)
            try:
                text = open(path, encoding="utf-8", errors="replace").read()
            except OSError:
                continue
            for raw in HOST_RE.findall(text):
                host = _clean(raw)
                if not host:
                    continue
                counts[host] += 1
                example.setdefault(host, os.path.relpath(path, root))
    return counts, example


def resolve(host: str) -> tuple[str, bool, str]:
    try:
        socket.getaddrinfo(host, 443)
        return host, True, ""
    except OSError as exc:
        return host, False, type(exc).__name__


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=".", help="directory to scan (default: .)")
    ap.add_argument("--skip", default="", help="comma-separated substrings to ignore")
    ap.add_argument("--workers", type=int, default=24)
    ap.add_argument("--json", default="", help="write full results here")
    args = ap.parse_args(argv)

    skip = tuple(DEFAULT_SKIP) + tuple(s.strip().lower() for s in args.skip.split(",") if s.strip())
    counts, example = collect(args.root, EXTS)
    hosts = sorted(h for h in counts if not any(s in h for s in skip))
    print(f"scanned {args.root}: {len(hosts)} unique hosts to resolve", file=sys.stderr)

    dead: list[dict] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        for host, ok, err in pool.map(resolve, hosts):
            if not ok:
                dead.append({"host": host, "refs": counts[host], "error": err, "example": example[host]})

    dead.sort(key=lambda r: (-r["refs"], r["host"]))
    print(f"\nDEAD: {len(dead)} of {len(hosts)}")
    for row in dead:
        print(f"  {row['refs']:>3}  {row['host']:<44} {row['error']:<12} {row['example']}")
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump({"scanned": len(hosts), "dead": dead}, fh, indent=2)
        print(f"\nwrote {args.json}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
