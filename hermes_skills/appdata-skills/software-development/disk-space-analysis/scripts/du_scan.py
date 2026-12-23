#!/usr/bin/env python3
"""Fast, read-only directory sizer for Windows (MSYS or plain cmd).

Two modes:

  children mode   python du_scan.py <dir> [budget_s]
      Sizes every immediate child of <dir> in parallel, sorted descending.
      Use this to find which app or folder is big.

  list mode       python du_scan.py @pathlist.txt [budget_s]
      Reads one absolute path per line and sizes each. Use this to hand the
      same list of roots to several agents so their numbers are comparable.

Rows marked PARTIAL hit the time budget and mean "at least this much" - report
them as lower bounds, never retry a timed-out run unchanged.

Safety properties, all deliberate:
  * read-only - never deletes, moves or renames anything;
  * reparse points (junctions/symlinks) are skipped, so a junction to a parent
    tree cannot inflate a count or loop forever;
  * enumeration errors are swallowed per-entry, so one ACL-denied folder does
    not abort the whole scan;
  * the time budget is checked per directory, so the run always returns.
"""
import os
import stat
import sys
import time
from concurrent.futures import ThreadPoolExecutor


def size_of(root, deadline):
    tot = 0
    files = 0
    partial = False
    stack = [root]
    while stack:
        if time.time() > deadline:
            partial = True
            break
        d = stack.pop()
        try:
            with os.scandir(d) as it:
                for e in it:
                    try:
                        st = e.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if stat.S_ISDIR(st.st_mode):
                        if st.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                            continue
                        stack.append(e.path)
                    else:
                        tot += st.st_size
                        files += 1
        except OSError:
            pass
    return tot, files, partial


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return 2
    budget = 300.0
    if args[-1].replace('.', '').isdigit():
        budget = float(args[-1])
        args = args[:-1]
    deadline = time.time() + budget

    if len(args) == 1 and not args[0].startswith('@'):
        target = args[0]
        try:
            roots = [e.path for e in os.scandir(target)
                     if e.is_dir(follow_symlinks=False)]
        except OSError as ex:
            print('ERR', ex)
            return 1
        loose = 0
        try:
            for e in os.scandir(target):
                try:
                    st = e.stat(follow_symlinks=False)
                except OSError:
                    continue
                if not stat.S_ISDIR(st.st_mode):
                    loose += st.st_size
        except OSError:
            pass
    else:
        roots = []
        for a in args:
            if a.startswith('@'):
                with open(a[1:], encoding='utf-8') as f:
                    roots += [l.strip() for l in f if l.strip() and not l.startswith('#')]
            else:
                roots.append(a)
        loose = 0

    res = {}
    with ThreadPoolExecutor(max_workers=10) as ex:
        futs = {ex.submit(size_of, r, deadline): r for r in roots}
        for f, r in futs.items():
            try:
                res[r] = f.result()
            except Exception:
                res[r] = (0, 0, True)

    grand = loose + sum(v[0] for v in res.values())
    print('TOTAL %.2f GB  (%d roots, loose files at target level %.2f GB)'
          % (grand / 2**30, len(roots), loose / 2**30))
    for r, (b, n, partial) in sorted(res.items(), key=lambda kv: -kv[1][0]):
        if b == 0 and not n:
            continue
        print('%9.2f GB  %9d files  %s  %s'
              % (b / 2**30, n, 'PARTIAL' if partial else '       ', r))
    if any(v[2] for v in res.values()):
        print('NOTE: PARTIAL rows hit the %.0fs budget - lower bounds only' % budget)
    return 0


if __name__ == '__main__':
    sys.exit(main())
