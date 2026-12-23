#!/usr/bin/env python3
"""Assert that a deployed lab page actually contains the strings you added.

A green GitHub Pages run only proves the site built; it does not prove the
section rendered. Run this after the deploy completes.

Usage:
    python scripts/verify_live_lab.py <url> "string one" "string two" ...

Exit code 0 only when every string is present. Prints a per-string verdict so
a partial render is obvious.
"""
import sys
import urllib.request


def main(argv):
    if len(argv) < 3:
        print(__doc__)
        return 2

    url, needles = argv[1], argv[2:]
    req = urllib.request.Request(url, headers={"User-Agent": "lab-verify/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = resp.read().decode("utf-8", errors="replace")

    missing = []
    for needle in needles:
        hit = needle in body
        print("{}  {}".format("FOUND   " if hit else "MISSING ", needle))
        if not hit:
            missing.append(needle)

    if missing:
        print("\n{} of {} string(s) missing from {}".format(len(missing), len(needles), url))
        return 1

    print("\nAll {} string(s) present in {}".format(len(needles), url))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
