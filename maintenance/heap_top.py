"""Summarise a V8 heap snapshot (`.heapsnapshot`).

V8 snapshots do not carry retained sizes unless the caller computes them, but every node has a
`self_size`, which is enough to answer "what holds the bytes": strings, arrays, typed arrays, code.

    python tools/heap_top.py <file.heapsnapshot> [top_n]
"""

from __future__ import annotations

import collections
import json
import sys
from pathlib import Path


def main(argv: list[str]) -> int:
    path = Path(argv[1])
    top_n = int(argv[2]) if len(argv) > 2 else 25
    print(f"reading {path} ({path.stat().st_size / 1e6:.0f} MB of JSON)...")
    with path.open(encoding="utf-8", errors="replace") as fh:
        data = json.load(fh)

    meta = data["snapshot"]["meta"]
    fields = meta["node_fields"]
    types = meta["node_types"][0]
    strings = data["strings"]
    nodes = data["nodes"]
    width = len(fields)
    idx_type = fields.index("type")
    idx_name = fields.index("name")
    idx_size = fields.index("self_size")

    by_name: collections.Counter[int] = collections.Counter()
    by_type: collections.Counter[str] = collections.Counter()
    count_by_type: collections.Counter[str] = collections.Counter()
    total = 0

    for i in range(0, len(nodes), width):
        node_type = types[nodes[i + idx_type]]
        name_idx = nodes[i + idx_name]
        size = nodes[i + idx_size]
        total += size
        by_type[node_type] += size
        count_by_type[node_type] += 1
        by_name[name_idx] += size

    print(f"\nnodes: {len(nodes) // width}   total self size: {total / 1e6:.1f} MB")
    print(f"strings pool: {len(strings)} entries")

    print("\n=== by node type ===")
    for node_type, size in by_type.most_common():
        print(f"{size / 1e6:9.1f} MB  {100 * size / total:5.1f}%  {count_by_type[node_type]:>8} nodes  {node_type}")

    print(f"\n=== top {top_n} constructors by self size ===")
    for name_idx, size in by_name.most_common(top_n):
        name = strings[name_idx] if name_idx < len(strings) else "?"
        print(f"{size / 1e6:9.2f} MB  {100 * size / total:5.1f}%  {name[:100]}")

    # The single biggest allocations answer "is one transcript or one image holding it".
    biggest: list[tuple[int, str, str]] = []
    for i in range(0, len(nodes), width):
        size = nodes[i + idx_size]
        if size >= 500_000:
            node_type = types[nodes[i + idx_type]]
            name_idx = nodes[i + idx_name]
            name = strings[name_idx] if name_idx < len(strings) else "?"
            biggest.append((size, node_type, name))
    biggest.sort(reverse=True)
    print(f"\n=== individual nodes >= 0.5 MB ({len(biggest)} of them) ===")
    for size, node_type, name in biggest[:15]:
        print(f"{size / 1e6:9.2f} MB  {node_type:<12} {name[:90]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
