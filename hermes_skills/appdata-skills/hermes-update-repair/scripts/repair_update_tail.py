#!/usr/bin/env python3
"""Diagnose and finish an owed Hermes source-update tail that blocks the launcher.

The launcher (hermes_bootstrap -> venv_sync.prepare_launch) re-runs
``hermes_cli/source_completion.py --finish-update`` on EVERY start while the
install stamp names a different commit than HEAD and the ``source-completion-pending``
marker is armed. That tail spends ~2-3 minutes in post-build maintenance without
printing anything, so an interrupted run (Ctrl+C, closed console, tool timeout)
never writes the stamp and the loop repeats. A killed run also leaves
``.hermes-update-in-progress`` and ``.git/hermes-update.lock``, which then makes
every command fail with "an update is still running".

Usage (stdlib only, safe to run under any interpreter):
    python repair_update_tail.py --check    # diagnose only (default)
    python repair_update_tail.py --fix      # clear a dead claim, run the tail detached
    python repair_update_tail.py --wait     # wait for that tail, clear the marker on success
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200


def home() -> Path:
    env = os.environ.get("HERMES_HOME")
    if env:
        return Path(env)
    return Path(os.environ["LOCALAPPDATA"]) / "hermes"


def root() -> Path:
    return home() / "hermes-agent"


def stamp_path() -> Path:
    return root() / "install-stamp.json"


def read_stamp() -> dict:
    try:
        return json.loads(stamp_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def git_head() -> str | None:
    try:
        out = subprocess.run(
            ["git", "-C", str(root()), "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=20,
        )
        return out.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def pending_markers() -> list[Path]:
    return sorted((home() / "installs").glob("*/source-completion-pending"))


def attempts_markers() -> list[Path]:
    return sorted((home() / "installs").glob("*/source-completion-attempts"))


def claim_marker() -> Path:
    return home() / ".hermes-update-in-progress"


def checkout_lock() -> Path:
    return root() / ".git" / "hermes-update.lock"


def marker_pid() -> int | None:
    try:
        first = claim_marker().read_text(encoding="utf-8", errors="replace").split()
        return int(first[0]) if first else None
    except (OSError, ValueError):
        return None


def pid_alive(pid: int | None) -> bool:
    if not pid:
        return False
    if os.name != "nt":
        try:
            os.kill(pid, 0)
        except OSError:
            return False
        return True
    import ctypes

    kernel32 = ctypes.windll.kernel32
    handle = kernel32.OpenProcess(0x1000, False, pid)  # SYNCHRONIZE
    if not handle:
        return False
    try:
        return kernel32.WaitForSingleObject(handle, 0) == 0x00000102  # WAIT_TIMEOUT = alive
    finally:
        kernel32.CloseHandle(handle)


def tail_running() -> list[int]:
    """PIDs of python processes running source_completion.py (matched on name AND path)."""
    pids: list[int] = []
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "(Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'python.exe' -and "
             "$_.CommandLine -match 'source_completion\\.py' } | "
             "Select-Object -ExpandProperty ProcessId) -join ','"],
            capture_output=True, text=True, timeout=45,
        )
        pids = [int(x) for x in out.stdout.strip().strip('"').split(",") if x.strip().isdigit()]
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    return pids


def venv_python() -> Path | None:
    candidates = list((home() / "installs").glob("*/environments/*/venv/Scripts/python.exe"))
    if not candidates:
        return None
    return max(candidates, key=lambda p: p.stat().st_mtime)


def log_paths() -> tuple[Path, Path]:
    out = home() / "logs" / "tail-repair.out.log"
    err = home() / "logs" / "tail-repair.err.log"
    out.parent.mkdir(parents=True, exist_ok=True)
    return out, err


def check() -> int:
    stamp, head = read_stamp(), git_head()
    pend = pending_markers()
    claim, lock = claim_marker(), checkout_lock()
    pid = marker_pid()
    live = tail_running()

    print("hermes home      :", home())
    print("checkout         :", root())
    print("stamp commit     :", stamp.get("commit"), "/", stamp.get("displayVersion"), "/", stamp.get("builtAt"))
    print("HEAD             :", head)
    print("stamp matches    :", bool(head and stamp.get("commit") == head))
    print("pending markers  :", [str(p) for p in pend] or "none")
    print("attempts markers :", [str(p) for p in attempts_markers()] or "none")
    print("claim marker     :", str(claim) if claim.exists() else "none",
          "(pid %s, alive=%s)" % (pid, pid_alive(pid)) if claim.exists() else "")
    print("checkout lock    :", str(lock) if lock.exists() else "none")
    print("tail processes   :", live or "none")

    owed = bool(pend) and not (head and stamp.get("commit") == head)
    if live:
        print("\nVERDICT: a completion tail is running (pids %s). Wait, do not restart it." % live)
        return 2
    if claim.exists() and not pid_alive(pid):
        print("\nVERDICT: dead update claim -> clear it with --fix (this is what causes"
              " 'an update is still running').")
        return 1
    if owed:
        print("\nVERDICT: tail owed -> run --fix (it can take ~3 minutes).")
        return 1
    print("\nVERDICT: nothing owed; hermes should launch normally.")
    return 0


def fix() -> int:
    live = tail_running()
    if live:
        print("refusing: a completion tail is already running (pids %s)" % live)
        return 2
    pid = marker_pid()
    if claim_marker().exists() and pid_alive(pid):
        print("refusing: claim marker names a LIVE pid %s" % pid)
        return 2

    for stale in (claim_marker(), checkout_lock()):
        if stale.exists():
            stale.unlink()
            print("removed stale", stale)

    python = venv_python()
    if python is None:
        print("no managed interpreter under installs/*/environments/*/venv")
        return 1
    out, err = log_paths()
    out.write_text("", encoding="utf-8")
    err.write_text("", encoding="utf-8")
    cmd = [str(python), "-I", "-B", "-u", str(root() / "hermes_cli" / "source_completion.py"),
           "--source", str(root()), "--finish-update"]
    if (root() / "apps" / "desktop" / "dist" / "index.html").is_file() or list(
            (root() / "apps" / "desktop" / "release").glob("*")):
        cmd.append("--desktop")
    flags = DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    with open(out, "ab") as fo, open(err, "ab") as fe:
        proc = subprocess.Popen(cmd, stdout=fo, stderr=fe, stdin=subprocess.DEVNULL,
                                cwd=str(root()), creationflags=flags, close_fds=True)
    print("started tail pid %d (detached)" % proc.pid)
    print("stdout:", out)
    print("stderr:", err)
    print("next: python repair_update_tail.py --wait   (it prints nothing for ~2-3 minutes)")
    return 0


def wait(timeout: float = 900.0) -> int:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not tail_running():
            break
        time.sleep(5)
    stamp, head = read_stamp(), git_head()
    out, err = log_paths()
    for label, path in (("stderr", err), ("stdout", out)):
        if path.exists() and path.stat().st_size:
            lines = path.read_text(encoding="utf-8", errors="replace").strip().splitlines()
            print("--- %s (last %d)" % (label, min(15, len(lines))))
            print("\n".join(lines[-15:]))
    if head and stamp.get("commit") == head:
        for marker in pending_markers() + attempts_markers():
            marker.unlink(missing_ok=True)
            print("cleared", marker)
        print("DONE: stamp %s matches HEAD; the launcher will boot the TUI." % stamp.get("commit"))
        return 0
    print("NOT DONE: stamp %s != HEAD %s. Inspect the logs above; if the tail exited non-zero,"
          " run --fix again once the cause is fixed." % (stamp.get("commit"), head))
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true", help="diagnose only (default)")
    group.add_argument("--fix", action="store_true", help="clear a dead claim and run the tail detached")
    group.add_argument("--wait", action="store_true", help="wait for the tail, then clear the markers")
    args = parser.parse_args(argv)
    if args.fix:
        return fix()
    if args.wait:
        return wait()
    return check()


if __name__ == "__main__":
    raise SystemExit(main())
