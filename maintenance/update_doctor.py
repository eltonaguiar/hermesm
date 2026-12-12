#!/usr/bin/env python3
"""Diagnose a stuck or owed `hermes update` (read-only unless --fix).

Why this exists (2026-12-12, this host): the Desktop's Update button sat on
"Packaging the desktop app" for 25+ minutes. The build was finished; the update
was spinning in the post-update step `windows_home_acl`
(`repair_windows_home_acl` -> `grant_tree_user_access`), which walks every entry
under HERMES_HOME and takes one CPU core with no output. Killing it made the
Desktop re-enter the same walk on the next boot ("An update is finishing…"),
so the backend never started. Upstream: NousResearch/hermes-agent#143124.

The report answers, in order:
  * did the build actually finish? (last `stage:` in the hand-off log)
  * is a completion child still running, and what is it doing? (py-spy stack)
  * is that the ACL walk? (known issue + the two workarounds)
  * does install-stamp.json match HEAD? (an owed tail keeps re-running)

`--fix` performs the recovery that worked: kill the hand-off tree, move the
stale marker aside, close the Desktop, run the tail with the ACL step skipped
for one run, then relaunch.

No third-party modules. Nothing here touches state.db.
"""

import glob
import json
import os
import shutil
import subprocess
import sys
import time

HOME = os.environ.get("HERMES_HOME") or os.path.join(
    os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "hermes")
CHECKOUT = os.path.join(HOME, "hermes-agent")
MARKER = os.path.join(HOME, ".hermes-update-in-progress")
PAUSED_GLOB = ".hermes-update-paused-gateways*.json"
HANDOFF_LOG = os.path.join(HOME, "logs", "desktop-update-handoff.log")
STAMP = os.path.join(CHECKOUT, "install-stamp.json")
TAIL_SCRIPT = "hermes_cli/source_completion.py"
ACL_SKIP_ENV = "HERMES_SKIP_WINDOWS_ACL_REPAIR"
DESKTOP_EXE_GLOBS = [
    os.path.join(CHECKOUT, "apps", "desktop", "release", "win-unpacked", "Hermes.exe"),
    os.path.join(CHECKOUT, "apps", "desktop", "release", "Hermes.exe"),
]
STALE_DIR_PREFIX = "stale-update-"


def _read(path, limit=None):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read(limit) if limit else fh.read()
    except OSError:
        return ""


def _tail_lines(path, count=40):
    text = _read(path)
    return text.splitlines()[-count:]


def _powershell_json(script, timeout=60):
    """Run a PowerShell script and parse its JSON output; [] on any failure."""
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return []
    raw = (result.stdout or "").strip()
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except ValueError:
        return []
    return data if isinstance(data, list) else [data]


def processes():
    """Every process with pid, parent, name, command line, start time and CPU."""
    return _powershell_json(
        "Get-CimInstance Win32_Process | ForEach-Object { "
        "$p = Get-Process -Id $_.ProcessId -ErrorAction SilentlyContinue; "
        "[pscustomobject]@{ PID = $_.ProcessId; PPID = $_.ParentProcessId; "
        "Name = $_.Name; Cmd = $_.CommandLine; "
        "Started = if ($_.CreationDate) { $_.CreationDate.ToString('o') } else { '' }; "
        "CPU = if ($p) { $p.CPU } else { 0 }; "
        "MemMB = if ($p) { [math]::Round($p.WorkingSet64/1MB, 0) } else { 0 } } } "
        "| ConvertTo-Json -Compress", timeout=90)


def pid_alive(pid, table):
    return any(int(row.get("PID") or 0) == int(pid) for row in table)


def age_minutes(row):
    started = row.get("Started") or ""
    if not started:
        return None
    try:
        then = time.mktime(time.strptime(started[:19], "%Y-%m-%dT%H:%M:%S"))
    except ValueError:
        return None
    return round((time.time() - then) / 60.0, 1)


def parse_marker():
    """{'custodian': pid, 'delegate': pid, 'run': id, 'age_min': n} or None."""
    text = _read(MARKER)
    if not text.strip():
        return None
    info = {"custodian": 0, "delegate": 0, "run": ""}
    stamp = None
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("delegate:"):
            parts = line.split()
            try:
                info["delegate"] = int(parts[0].split(":", 1)[1])
            except (IndexError, ValueError):
                pass
            for part in parts[1:]:
                if part.startswith("ct:"):
                    try:
                        stamp = float(part[3:])
                    except ValueError:
                        pass
            continue
        if line.startswith("run:"):
            info["run"] = line[4:]
            continue
        if line.startswith("ct:"):
            try:
                stamp = float(line[3:])
            except ValueError:
                pass
            continue
        try:
            info["custodian"] = int(line)
        except ValueError:
            pass
    if stamp:
        info["age_min"] = round((time.time() - stamp) / 60.0, 1)
    try:
        info["file_age_min"] = round((time.time() - os.path.getmtime(MARKER)) / 60.0, 1)
    except OSError:
        info["file_age_min"] = None
    return info


def last_stage():
    """(stage, age_minutes) from the last `stage:` line in the hand-off log."""
    stage, when = "", ""
    for line in _tail_lines(HANDOFF_LOG, 200):
        if " stage: " in line:
            when, _, stage = line.partition(" stage: ")
    if not stage:
        return None
    try:
        stamp = time.mktime(time.strptime(when.strip()[:19], "%Y-%m-%dT%H:%M:%S"))
        return stage.strip(), round((time.time() - stamp) / 60.0, 1)
    except ValueError:
        return stage.strip(), None


def stamp_vs_head():
    """(stamp_commit, stamp_version, head_commit, owed: bool)."""
    try:
        stamp = json.loads(_read(STAMP) or "{}")
    except ValueError:
        stamp = {}
    head = ""
    try:
        head = subprocess.run(["git", "-C", CHECKOUT, "rev-parse", "HEAD"],
                              capture_output=True, text=True, timeout=30
                              ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        head = ""
    commit = str(stamp.get("commit") or "")
    return commit, str(stamp.get("displayVersion") or ""), head, bool(head and commit != head)


def completion_procs(table):
    """Processes running the update tail (bootstrap or prepared child)."""
    found = []
    for row in table:
        cmd = (row.get("Cmd") or "")
        if "source_completion.py" in cmd or "update_completion.py" in cmd or "source_check" in cmd:
            found.append(row)
    return sorted(found, key=lambda r: int(r.get("PID") or 0))


def py_spy_path():
    found = shutil.which("py-spy") or shutil.which("py-spy.exe")
    if found:
        return found
    for pattern in (
        os.path.join(os.environ.get("APPDATA", ""), "Python", "*", "Scripts", "py-spy.exe"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Python", "*", "Scripts", "py-spy.exe"),
    ):
        hits = sorted(glob.glob(pattern))
        if hits:
            return hits[-1]
    return ""


def stack_of(pid):
    """Top frames of a running python, or '' when py-spy is missing/refused."""
    exe = py_spy_path()
    if not exe:
        return ""
    try:
        result = subprocess.run([exe, "dump", "--pid", str(pid)],
                                capture_output=True, text=True, timeout=90)
    except (OSError, subprocess.SubprocessError):
        return ""
    return (result.stdout or "").strip()


def is_acl_hang(stack):
    return "repair_windows_home_acl" in stack or "grant_tree_user_access" in stack


def hermes_exe():
    candidates = [
        os.path.join(HOME, "bin", "hermes.exe"),
        os.path.join(HOME, "bin", "hermes"),
    ]
    for path in candidates:
        if os.path.isfile(path):
            return path
    return shutil.which("hermes") or ""


def project_python():
    hits = sorted(glob.glob(os.path.join(HOME, "tools", "python-*", "python.exe")))
    return hits[-1] if hits else sys.executable


def report():
    table = processes()
    marker = parse_marker()
    stage = last_stage()
    commit, version, head, owed = stamp_vs_head()
    tail_procs = completion_procs(table)
    acl_proc = None
    stacks = {}
    for row in tail_procs:
        if int(row.get("CPU") or 0) < 5:      # freshly started: nothing to sample yet
            continue
        stack = stack_of(row.get("PID"))
        if stack:
            stacks[row.get("PID")] = stack
            if is_acl_hang(stack):
                acl_proc = row
                break

    print("\n-- hermes update doctor (read-only) --")
    print("HERMES_HOME: %s" % HOME)
    print("checkout:    %s" % CHECKOUT)

    if stage:
        label, stage_age = stage
        suffix = "" if stage_age is None else "  (%.1f min ago)" % stage_age
        print("last stage:  %s%s" % (label, suffix))
    else:
        print("last stage:  none found in %s" % HANDOFF_LOG)

    print("HEAD:        %s" % (head[:12] or "unknown"))
    print("stamp:       %s %s%s" % (
        commit[:12] or "missing", ("v%s" % version) if version else "",
        "   <- owed tail: stamp does not name HEAD" if owed else "   (matches HEAD)"))

    if not marker:
        print("marker:      absent")
    else:
        dead = []
        for key in ("custodian", "delegate"):
            pid = int(marker.get(key) or 0)
            if pid and not pid_alive(pid, table):
                dead.append("%s %d" % (key, pid))
        print("marker:      present  custodian=%s delegate=%s age=%s min%s" % (
            marker.get("custodian") or "?",
            marker.get("delegate") or "?",
            marker.get("file_age_min"),
            ("  DEAD: " + ", ".join(dead)) if dead else ""))

    if tail_procs:
        print("tail:        running")
        for row in tail_procs:
            print("  pid %-6s cpu %-6s mem %-5s MB  %s" % (
                row.get("PID"), round(float(row.get("CPU") or 0), 1),
                row.get("MemMB"), ((row.get("Cmd") or "")[:90]).strip()))
    else:
        print("tail:        no completion process running")

    if acl_proc:
        print("\nVERDICT: the tail is in the post-update ACL repair (windows_home_acl).")
        print("  It grants an ACE on every entry under HERMES_HOME: no output, one core,")
        print("  minutes to hours on a large home. Upstream: NousResearch/hermes-agent#143124.")
        print("  workaround 1: run updates from a NON-elevated shell (the step returns at once)")
        print("  workaround 2: hermesm update-doctor --fix   (skips it for one run, finishes the tail)")
    elif owed and not tail_procs:
        print("\nVERDICT: an owed update tail is not running. The next launch will retry it")
        print("  (and will re-enter the ACL walk if the process is elevated).")
        print("  recommendation: hermesm update-doctor --fix")
    elif tail_procs:
        print("\nVERDICT: the tail is running normally (or in another step). Re-run this in a")
        print("  minute; the stage line and the stack above name what it is doing.")
    else:
        print("\nVERDICT: nothing stuck. Stamp and HEAD agree, no marker, no tail.")

    for pid, stack in stacks.items():
        print("\nstack of pid %s (first frames):" % pid)
        for line in stack.splitlines()[3:12]:
            print("  " + line.strip())

    print("\nlog: %s" % HANDOFF_LOG)
    return 0


def _kill_tree(pid, table):
    """Kill one process and its descendants (taskkill /T /F), newest last."""
    try:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                       capture_output=True, text=True, timeout=60)
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def _close_desktop():
    _powershell_json(
        "Get-Process -Name Hermes -ErrorAction SilentlyContinue | Stop-Process -Force; "
        "'[]'", timeout=60)


def _relaunch_desktop():
    exe = next((p for p in DESKTOP_EXE_GLOBS if os.path.isfile(p)), "")
    if not exe:
        return ""
    _powershell_json(
        "Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{"
        "CommandLine = '\"%s\"'; CurrentDirectory = $env:USERPROFILE } | Out-Null; '[]'" % exe,
        timeout=60)
    return exe


def fix(assume_yes=False, relaunch=True, tail_timeout=1800):
    """Recover from the ACL hang: kill, park the marker, run the tail, relaunch.

    Only the last step's environment is unusual: HERMES_SKIP_WINDOWS_ACL_REPAIR=1
    makes `repair_windows_home_acl` log one line and return, which is the
    documented workaround for #143124 on an always-elevated host.
    """
    table = processes()
    marker = parse_marker()
    if not marker and not completion_procs(table):
        print("Nothing to fix: no update marker and no completion process.")
        print("Run `hermesm update-doctor` for the full report.")
        return 1
    print("\n-- update-doctor --fix --")
    print("This will: kill the hand-off tree, move the marker aside, close the Desktop,")
    print("run the update tail once with the ACL step skipped, then relaunch the Desktop.")
    if not assume_yes:
        print("Re-run with --yes to do it.")
        return 2

    killed = []
    if marker:
        for key in ("delegate", "custodian"):
            pid = int(marker.get(key) or 0)
            if pid and pid_alive(pid, table):
                killed.append((key, pid))
    for row in completion_procs(table):
        killed.append(("tail", int(row.get("PID") or 0)))
    seen = set()
    for _label, pid in killed:
        if pid in seen:
            continue
        seen.add(pid)
        print("  killing %d ..." % pid)
        _kill_tree(pid, table)

    parked = os.path.join(HOME, STALE_DIR_PREFIX + time.strftime("%Y%m%d-%H%M%S"))
    os.makedirs(parked, exist_ok=True)
    moved = 0
    for name in [os.path.basename(MARKER), os.path.basename(MARKER) + ".lock"]:
        src = os.path.join(HOME, name)
        if os.path.exists(src):
            try:
                shutil.move(src, os.path.join(parked, name))
                moved += 1
            except OSError as exc:
                print("  warning: could not move %s: %s" % (name, exc))
    for src in glob.glob(os.path.join(HOME, PAUSED_GLOB)):
        try:
            shutil.move(src, os.path.join(parked, os.path.basename(src)))
            moved += 1
        except OSError as exc:
            print("  warning: could not move %s: %s" % (os.path.basename(src), exc))
    if moved:
        print("  parked %d update-state file(s) in %s" % (moved, parked))

    _close_desktop()
    time.sleep(2)

    python = project_python()
    env = dict(os.environ)
    env["HERMES_HOME"] = HOME
    env[ACL_SKIP_ENV] = "1"
    argv = [python, "-I", "-B", "-u", TAIL_SCRIPT, "--source", CHECKOUT,
            "--desktop", "--finish-update"]
    print("  running the tail: %s" % " ".join(argv))
    started = time.time()
    try:
        result = subprocess.run(argv, cwd=CHECKOUT, env=env, timeout=tail_timeout)
        code = result.returncode
    except subprocess.TimeoutExpired:
        print("  tail timed out after %ds; check `hermesm update-doctor`" % tail_timeout)
        code = 124
    except OSError as exc:
        print("  could not start the tail: %s" % exc)
        code = 1
    elapsed = round(time.time() - started, 1)
    print("  tail exited %d after %ss" % (code, elapsed))

    commit, version, head, owed = stamp_vs_head()
    print("  stamp now: %s v%s%s" % (commit[:12] or "missing", version,
                                     "" if not owed else "  (still not HEAD)"))
    if relaunch:
        exe = _relaunch_desktop()
        print("  relaunched: %s" % (exe or "Desktop exe not found; run `hermes desktop`"))
    return 0 if code == 0 and not owed else 1


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "-h" in argv or "--help" in argv:
        print("Usage: update_doctor.py [--json] [--fix [--yes] [--no-relaunch]]")
        print("  (no flags)    read-only report: stage, marker, tail process, stack, stamp")
        print("  --fix         kill the stuck tail, park the marker, finish the tail, relaunch")
        print("  --yes         required for --fix")
        print("  --no-relaunch do not start the Desktop after the tail")
        return 0
    if "--fix" in argv:
        return fix(assume_yes="--yes" in argv, relaunch="--no-relaunch" not in argv)
    return report()


if __name__ == "__main__":
    raise SystemExit(main())
