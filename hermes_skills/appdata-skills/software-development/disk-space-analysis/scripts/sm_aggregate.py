#!/usr/bin/env python3
"""Aggregate a SpaceMonger .sm XML scan by top-level folder.

Usage: python3 sm_aggregate.py <path-to-myscan.sm>

SpaceMonger exports are XML ~1 GB+ for a full drive. The export contains
malformed entities: negative character references (&#-NNN;) for non-ASCII
filenames and bare ampersands, which crash ElementTree.iterparse. CleanStream
sanitizes on read so the tree is never held whole in memory.

Output: volume totals, then top-level folders sorted by physical size (psize),
with file counts and files older than 180 days (cleanup candidates).
"""
import re
import sys
import time
import xml.etree.ElementTree as ET

PATH = sys.argv[1] if len(sys.argv) > 1 else r"C:\Users\zerou\Desktop\myscan.sm"
NOW = int(time.time())
OLD = 180 * 86400

NEG = re.compile(rb"&#-\d+;")
BADAMP = re.compile(rb"&(?!(?:amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);)")


class CleanStream:
    """File-like stream that neutralizes malformed XML entities on read."""
    def __init__(self, path):
        self.f = open(path, "rb")
        self.tail = b""
        self.closed = False

    def read(self, n=-1):
        if n < 0:
            n = 8 * 1024 * 1024
        data = self.tail + self.f.read(n)
        if len(data) > 64:
            body, self.tail = data[:-64], data[-64:]
        else:
            body, self.tail = data, b""
        body = NEG.sub(b"_", body)
        return BADAMP.sub(b"&amp;", body)

    def close(self):
        if not self.closed:
            self.f.close()
            self.closed = True


top = {}
volume_psize = 0
files_total = 0
stack = []
cur_top = None


def bucket(name):
    return top.setdefault(name, {"psize": 0, "files": 0,
                                 "old_files": 0, "old_bytes": 0})


src = CleanStream(PATH)
try:
    for event, elem in ET.iterparse(src, events=("start", "end")):
        tag = elem.tag.rsplit("}", 1)[-1]
        if event == "start":
            if tag in ("dir", "dirfile", "special", "link"):
                nm = elem.get("name") or ""
                stack.append(nm)
                if len(stack) == 1:
                    cur_top = nm
                    bucket(nm)
            elif tag == "file":
                psize = int(elem.get("psize") or 0)
                lsize = int(elem.get("lsize") or 0)
                volume_psize += psize
                files_total += 1
                if cur_top is not None:
                    b = bucket(cur_top)
                    b["psize"] += psize
                    b["files"] += 1
                    mt = int(elem.get("mtime") or 0)
                    if mt and (NOW - mt) > OLD:
                        b["old_files"] += 1
                        b["old_bytes"] += psize
        else:
            if tag in ("dir", "dirfile", "special", "link"):
                stack.pop()
                cur_top = stack[-1] if stack else None
            elem.clear()
finally:
    src.close()

rows = sorted(top.items(), key=lambda kv: -kv[1]["psize"])
print(f"volume psize={volume_psize:,} files={files_total:,} topfolders={len(rows)}")
print()
print(f"{'FOLDER':<45}{'PSIZE':>14}{'FILES':>10}{'OLD>180d':>10}{'OLD_BYTES':>14}")
for name, b in rows[:40]:
    print(f"{name[:44]:<45}{b['psize']:>14,}{b['files']:>10,}"
          f"{b['old_files']:>10,}{b['old_bytes']:>14,}")
