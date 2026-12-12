#!/usr/bin/env python3
"""Bounded disk report for HERMES_HOME, plus the two safe prunes.

Why this exists (measured 2026-12-12 on this host, total ~24 GB):

    cache/scratch   10,387 MB   (agent scratch clones: prcheck 2.2 GB, fte-pr2186 1.9 GB)
    tools            3,186 MB   (three Chromium builds, two git builds, two cua-driver)
    installs         2,164 MB
    browser-profile  1,616 MB
    hermes-agent/node_modules  1,275 MB
    backups            623 MB
    .curator_backups   141 MB
    logs                91 MB
    state.db           861 MB

The count matters more than the bytes: the post-update ACL repair walks every
entry under the home, so a scratch tree of old clones makes the next update
slower, even when the disk has room.

A walk of this tree is itself slow (antivirus + millions of entries), so every
size here is computed under a time budget and marked `partial` when the budget
ran out. Nothing is deleted unless the matching flag is given:

    --prune-scratch N --apply   delete cache/scratch entries untouched for N days
    --pm-gc --apply             run `hermes pm gc` (dropped tool versions)

No third-party modules.
"""

import glob
import os
import shutil
import subprocess
import sys
import time

HOME = os.environ.get("HERMES_HOME") or os.path.join(
    os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "hermes")

#: (label, path relative to HOME). Ordered by what is worth knowing, not by size.
TARGETS = [
    ("cache/scratch", "cache/scratch"),
    ("cache (all)", "cache"),
    ("tools", "tools"),
    ("installs", "installs"),
    ("browser-profile", "browser-profile"),
    ("checkpoints", "checkpoints"),
    ("backups", "backups"),
    ("curator backups", ".curator_backups"),
    ("logs", "logs"),
    ("desktop node_modules", "hermes-agent/apps/desktop/node_modules"),
    ("repo node_modules", "hermes-agent/node_modules"),
    ("state.db", "state.db"),
    ("state.db-wal", "state.db-wal"),
]


def walk_size(path, deadline):
    """(bytes, files, dirs, partial) with a hard deadline; never raises."""
    if os.path.isfile(path):
        try:
            return os.path.getsize(path), 1, 0, False
        except OSError:
            return 0, 0, 0, False
    total = files = dirs = 0
    stack = [path]
    while stack:
        if time.time() > deadline:
            return total, files, dirs, True
        current = stack.pop()
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            dirs += 1
                            stack.append(entry.path)
                        else:
                            files += 1
                            total += entry.stat(follow_symlinks=False).st_size
                    except OSError:
                        continue
        except OSError:
            continue
        if time.time() > deadline:
            return total, files, dirs, True
    return total, files, dirs, False


def human(num_bytes):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if num_bytes < 1024 or unit == "TB":
            return "%.0f %s" % (num_bytes, unit) if unit == "B" else "%.1f %s" % (num_bytes, unit)
        num_bytes /= 1024.0
    return "%.1f TB" % num_bytes


def measure(budget=90.0):
    deadline = time.time() + budget
    rows = []
    for label, rel in TARGETS:
        path = os.path.join(HOME, rel)
        if not os.path.exists(path):
            continue
        size, files, dirs, partial = walk_size(path, deadline)
        rows.append({"label": label, "path": path, "bytes": size,
                     "files": files, "dirs": dirs, "partial": partial})
        if time.time() > deadline:
            break
    return rows


def scratch_entries(older_than_days):
    """Scratch children whose newest mtime is older than the window.

    Newest mtime, not the directory's own: a clone's top dir keeps its creation
    time while files inside are still being written.
    """
    root = os.path.join(HOME, "cache", "scratch")
    if not os.path.isdir(root):
        return []
    cutoff = time.time() - older_than_days * 86400
    found = []
    try:
        with os.scandir(root) as entries:
            for entry in entries:
                if not entry.is_dir(follow_symlinks=False):
                    continue
                newest = entry.stat(follow_symlinks=False).st_mtime
                for base, _dirs, names in os.walk(entry.path):
                    for name in names:
                        try:
                            newest = max(newest, os.path.getmtime(os.path.join(base, name)))
                        except OSError:
                            continue
                    if newest > cutoff:
                        break
                if newest <= cutoff:
                    found.append((entry.path, newest))
    except OSError:
        return found
    return sorted(found, key=lambda item: item[1])


def hermes_cli():
    for candidate in (os.path.join(HOME, "bin", "hermes.exe"),
                      os.path.join(HOME, "bin", "hermes")):
        if os.path.isfile(candidate):
            return candidate
    return shutil.which("hermes") or ""


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "-h" in argv or "--help" in argv:
        print("Usage: disk_report.py [--budget SECONDS] [--top N]")
        print("       [--prune-scratch DAYS [--apply]] [--pm-gc [--apply]]")
        print("  --budget S           stop walking after S seconds (default 90)")
        print("  --prune-scratch N    list cache/scratch entries untouched for N days")
        print("  --apply              actually delete / actually run pm gc")
        print("  --pm-gc              run `hermes pm gc` (removes unreferenced tool versions)")
        return 0

    def opt(name, default=None):
        if name in argv:
            index = argv.index(name)
            if index + 1 < len(argv):
                return argv[index + 1]
        return default

    budget = float(opt("--budget", 90))
    top = int(opt("--top", 14))
    apply_changes = "--apply" in argv

    print("\n-- Hermes disk report (%s) --" % HOME)
    rows = measure(budget)
    rows.sort(key=lambda row: row["bytes"], reverse=True)
    print("%-22s %10s %9s %9s  %s" % ("tree", "size", "files", "dirs", "note"))
    print("-" * 70)
    for row in rows[:top]:
        note = "partial (budget)" if row["partial"] else ""
        print("%-22s %10s %9d %9d  %s" % (row["label"], human(row["bytes"]),
                                          row["files"], row["dirs"], note))
    measured = time.time()
    del measured
    total = sum(row["bytes"] for row in rows if row["label"] in
                ("cache (all)", "tools", "installs", "browser-profile", "backups",
                 "curator backups", "logs", "checkpoints", "state.db", "state.db-wal"))
    print("-" * 70)
    print("%-22s %10s" % ("sum of top trees", human(total)))
    print("note: cache (all) already contains cache/scratch; the sum above counts it once.")
    print("note: sizes are apparent file sizes. `du` can show less - hard-linked or sparse files")
    print("      (uv/pnpm stores are both) count once per link for du, once per name here.")

    if "--prune-scratch" in argv:
        days = float(opt("--prune-scratch", 7))
        stale = scratch_entries(days)
        print("\n-- scratch entries untouched for %g day(s): %d --" % (days, len(stale)))
        freed = 0
        for path, mtime in stale:
            size, files, _dirs, _partial = walk_size(path, time.time() + 30)
            print("  %-52s %10s  %5d files  %s" % (
                os.path.basename(path), human(size), files,
                time.strftime("%Y-%m-%d %H:%M", time.localtime(mtime))))
            if apply_changes:
                try:
                    shutil.rmtree(path)
                    freed += size
                except OSError as exc:
                    print("    keep: %s" % exc)
        if apply_changes:
            print("  freed: %s" % human(freed))
        else:
            print("  dry run. Add --apply to delete them.")
    else:
        print("\nnext: --prune-scratch 7   (list old scratch clones; add --apply to delete)")

    if "--pm-gc" in argv:
        cli = hermes_cli()
        if not cli:
            print("\n-- pm gc: hermes CLI not found --")
        elif not apply_changes:
            print("\n-- pm gc: dry run, would run `%s pm gc` (add --apply) --" % cli)
        else:
            print("\n-- pm gc --")
            try:
                subprocess.run([cli, "pm", "gc"], timeout=600)
            except (OSError, subprocess.SubprocessError) as exc:
                print("  pm gc failed: %s" % exc)
    else:
        print("next: --pm-gc  (Hermes' own gc: drops tool versions nothing references)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
