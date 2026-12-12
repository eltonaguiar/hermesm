"""Name the owners of the biggest allocations in a V8 heap snapshot.

V8 snapshots store `edges` as a flat array: for every node in order, `edge_count` edges of
(type, name_or_index, to_node). `to_node` is an index into the flat `nodes` array, so the ordinal is
`to_node // len(node_fields)`.

The walk is iterative and grows its target set per hop, so it never builds a full owner index (which
would cost more memory than the snapshot itself).

    python tools/heap_owners.py <file.heapsnapshot> [--min-mb 0.5] [--hops 4] [--top 3]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("profile")
    ap.add_argument("--min-mb", type=float, default=0.5)
    ap.add_argument("--hops", type=int, default=4)
    ap.add_argument("--top", type=int, default=3)
    args = ap.parse_args(argv[1:])

    path = Path(args.profile)
    print(f"reading {path} ({path.stat().st_size / 1e6:.0f} MB)...")
    with path.open(encoding="utf-8", errors="replace") as fh:
        data = json.load(fh)

    meta = data["snapshot"]["meta"]
    nf = meta["node_fields"]
    ef = meta["edge_fields"]
    node_types = meta["node_types"][0]
    edge_types = meta["edge_types"][0]
    strings = data["strings"]
    nodes = data["nodes"]
    edges = data["edges"]
    W = len(nf)
    E = len(ef)

    i_type, i_name, i_size, i_ecount = (
        nf.index("type"), nf.index("name"), nf.index("self_size"), nf.index("edge_count")
    )
    e_type, e_name, e_to = ef.index("type"), ef.index("name_or_index"), ef.index("to_node")

    def node_ord(flat_index: int) -> int:
        return flat_index // W

    def describe(ordinal: int) -> str:
        base = ordinal * W
        name_idx = nodes[base + i_name]
        name = strings[name_idx] if name_idx < len(strings) else "?"
        if len(name) > 70:
            name = name[:70] + "..."
        return f"{node_types[nodes[base + i_type]]}  {nodes[base + i_size] / 1e6:.2f} MB  {name}"

    # Targets: every node at or above the size floor.
    floor = int(args.min_mb * 1e6)
    big: list[int] = []
    for ordinal in range(len(nodes) // W):
        if nodes[ordinal * W + i_size] >= floor:
            big.append(ordinal)
    big.sort(key=lambda o: nodes[o * W + i_size], reverse=True)
    print(f"nodes >= {args.min_mb} MB: {len(big)}")

    # One pass per hop. Each pass records owners only for the current target set.
    chains: dict[int, list[str]] = {o: [describe(o)] for o in big[: args.top]}
    targets = set(chains)
    for hop in range(1, args.hops + 1):
        owners: dict[int, tuple[int, str]] = {}
        e = 0
        for ordinal in range(len(nodes) // W):
            base = ordinal * W
            for _ in range(nodes[base + i_ecount]):
                t = edge_types[edges[e + e_type]]
                if t not in ("weak",):
                    dest = node_ord(edges[e + e_to])
                    if dest in targets and dest not in owners:
                        name_idx = edges[e + e_name]
                        label = strings[name_idx] if name_idx < len(strings) else str(name_idx)
                        owners[dest] = (ordinal, f"{t}:{label}")
                e += E
        if not owners:
            break
        new_targets: set[int] = set()
        for dest, (owner_ord, label) in owners.items():
            for root, chain in chains.items():
                if dest in targets and (dest == root or label):
                    pass
            chains.setdefault(-1, [])
        # Attach the label to the chain that reached `dest`, then continue from the owner.
        for dest, (owner_ord, label) in owners.items():
            for root in list(chains):
                if root < 0:
                    continue
                chain = chains[root]
                # match the hop by depth: chain length equals hop when this dest is its tip
                if len(chain) == hop and chain[-1] == describe(dest):
                    chain.append(f"{label} -> {describe(owner_ord)}")
            new_targets.add(owner_ord)
        chains.pop(-1, None)
        targets = new_targets
        print(f"hop {hop}: {len(owners)} owners, {len(targets)} next")

    for root, chain in chains.items():
        print(f"\n=== {chain[0]}")
        for step in chain[1:]:
            print(f"    {step}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
