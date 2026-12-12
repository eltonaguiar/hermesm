"""Aggregate a py-spy collapsed profile: self time per leaf frame, and whole stacks.

Usage: python tools/agg_profile.py <profile.raw> [top_n]
"""

from __future__ import annotations

import collections
import sys
from pathlib import Path


def main(argv: list[str]) -> int:
    path = Path(argv[1])
    top_n = int(argv[2]) if len(argv) > 2 else 15
    leaf: collections.Counter[str] = collections.Counter()
    stacks: collections.Counter[str] = collections.Counter()
    parent: collections.Counter[str] = collections.Counter()
    total = 0
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        stack, _, count_s = line.rpartition(" ")
        try:
            count = int(count_s)
        except ValueError:
            continue
        total += count
        frames = stack.split(";")
        if frames:
            leaf[frames[-1]] += count
            if len(frames) > 1:
                parent[f"{frames[-2]}  ->  {frames[-1]}"] += count
            else:
                parent[frames[-1]] += count
        stacks[stack] += count

    if not total:
        print("no samples")
        return 1

    print(f"samples: {total} (100 Hz -> ~{total / 100:.1f} s of CPU)")
    print("\n=== self time (leaf frame) ===")
    for frame, count in leaf.most_common(top_n):
        print(f"{100 * count / total:6.2f}%  {count:6d}  {frame}")

    print("\n=== caller -> leaf ===")
    for pair, count in parent.most_common(top_n):
        print(f"{100 * count / total:6.2f}%  {count:6d}  {pair[:200]}")

    print("\n=== whole stacks ===")
    for stack, count in stacks.most_common(top_n):
        print(f"{100 * count / total:6.2f}%  {count:6d}  {stack[:240]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
