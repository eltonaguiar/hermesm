#!/usr/bin/env python3
"""Hermes CLI menu: launch Hermes dashboard/gateway commands from a menu."""

import hashlib
import json
import os
import re
import socket
import stat
import subprocess
import sys
import threading
import time

MSIX_PACKAGE = "NousResearchInc.HermesAgent"
API_PORT = 8642
WHATSAPP_BRIDGE_PORT = 3002
TRADING_COMPETITION_DIR = r"C:\Users\zerou\Downloads\TradingCompetitionFrameworks"
TRADING_DASHBOARD_PORT = 8765
HERMES_HOME = os.environ.get("HERMES_HOME") or os.path.join(
    os.environ.get("LOCALAPPDATA", r"C:\Users\zerou\AppData\Local"), "hermes",
)
# Kept next to this script; the fix command prints its path so the same repair
# can be replayed by hand.
WHATSAPP_HELPER_DOC = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "WHATSAPP_FIX_HELPER.md")
WHATSAPP_NPM_TIMEOUT = 600
# App execution alias: runs the Microsoft Store build with package identity, so
# the desktop app accepts it. The payload binaries under WindowsApps are not
# directly executable from outside the package.
STORE_ALIAS = os.path.join(
    os.environ.get("LOCALAPPDATA", r"C:\Users\zerou\AppData\Local"),
    "Microsoft", "WindowsApps", "hermes.exe",
)


def _capture(cmd_parts, timeout=30):
    """Run a command and return its stripped stdout ("" when it fails)."""
    try:
        result = subprocess.run(cmd_parts, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return ""
    return (result.stdout or "").strip()


def _powershell(script, timeout=30):
    return _capture(["powershell", "-NoProfile", "-Command", script], timeout=timeout)


def store_alias():
    """Path to the Store build's execution alias, or "" when absent."""
    return STORE_ALIAS if os.path.exists(STORE_ALIAS) else ""


def msix_install_location():
    """Install root of the Microsoft Store Hermes app, or "" when absent."""
    out = _powershell("(Get-AppxPackage %s).InstallLocation" % MSIX_PACKAGE)
    return out.splitlines()[0].strip() if out else ""


def port_listener_pid(port):
    """PID listening on *port*, or None."""
    for line in _capture(["netstat", "-ano"]).splitlines():
        parts = line.split()
        if len(parts) < 5 or parts[0].upper() != "TCP":
            continue
        if parts[3].upper() != "LISTENING" or not parts[1].endswith(":%d" % port):
            continue
        if parts[4].isdigit():
            return int(parts[4])
    return None


def process_image_path(pid):
    return _powershell(
        "Get-CimInstance Win32_Process -Filter 'ProcessId=%d' | "
        "Select-Object -ExpandProperty ExecutablePath" % pid
    )


def store_gateway_owns(port=API_PORT):
    """True when the port is held by the Store app's bundled gateway."""
    pid = port_listener_pid(port)
    if pid is None:
        return False
    return "\\windowsapps\\" in process_image_path(pid).lower()


def port_is_listening(port, host="127.0.0.1", timeout=0.5):
    """True when *host:port* accepts TCP connections right now."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except (ConnectionRefusedError, OSError, TimeoutError):
        return False


def describe_port_holder(port):
    """Return 'PID: image_path' for the listener on *port*, or 'free'."""
    pid = port_listener_pid(port)
    if pid is None:
        return "free"
    path = process_image_path(pid)
    return "PID %d (%s)" % (pid, path or "unknown")


def store_app_aumid():
    """Application user model ID used to launch the Store app."""
    script = (
        "$p = Get-AppxPackage %s; "
        "$id = (Get-AppxPackageManifest $p).Package.Applications.Application.Id; "
        "if ($id -is [array]) { $id = $id[0] }; "
        "Write-Output ($p.PackageFamilyName + '!' + $id)" % MSIX_PACKAGE
    )
    out = _powershell(script)
    return out.splitlines()[0].strip() if out else ""


def open_store_app():
    """Launch the Store app, which starts and supervises its own gateway."""
    aumid = store_app_aumid()
    if not aumid:
        return False
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", "Start-Process 'shell:AppsFolder\\\\%s'" % aumid],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
        )
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def gateway_cmd_parts(action):
    """Gateway command for the build that owns the port.

    The Store build is driven through its execution alias; the checkout's own
    ``hermes`` is only used when the Store app is not installed, because the
    app rejects a gateway from a different checkout.
    """
    alias = store_alias()
    if alias:
        return [alias, "-p", "default"] + list(action)
    return ["hermes", "-p", "default"] + list(action)


def check_port_conflicts():
    """Report what's holding the API and WhatsApp bridge ports before a restart."""
    print("\n-- Port conflict check --")
    api_holder = describe_port_holder(API_PORT)
    wa_port = configured_bridge_port()
    wa_holder = describe_port_holder(wa_port)
    print("API port %d: %s" % (API_PORT, api_holder))
    print("WhatsApp bridge port %d: %s" % (wa_port, wa_holder))
    problems = []
    if api_holder != "free" and "windowsapps" not in str(process_image_path(port_listener_pid(API_PORT)) or "").lower():
        problems.append("Port %d held by non-Hermes process: %s" % (API_PORT, api_holder))
    if wa_holder != "free":
        problems.append("WhatsApp bridge port %d held by: %s" % (wa_port, wa_holder))
    return problems


def wait_for_port_listening(port, timeout=30, host="127.0.0.1"):
    """Poll *host:port* until it accepts connections or *timeout* seconds pass."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if port_is_listening(port, host):
            return True
        time.sleep(1)
    return False


def run_hermes_command(title, cmd_parts):
    """Run a hermes command and wait before returning to the menu."""
    print("\n-- " + title + " --")
    print("Launching: " + " ".join(cmd_parts))
    try:
        result = subprocess.run(cmd_parts, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        out = (result.stdout or "").strip()
        err = (result.stderr or "").strip()
        if out:
            print(out)
        if err:
            print(err)
        if result.returncode not in (0, 1):
            print("Command exited with code %d" % result.returncode)
    except FileNotFoundError:
        print("Error: 'hermes' command not found. Install Hermes Agent first.")
    except subprocess.TimeoutExpired:
        print("Error: command timed out after 120s.")
    except subprocess.CalledProcessError as e:
        print("Error: command exited with code %d" % e.returncode)
    input("\nPress Enter to return to menu...")


def run_gateway_detached(cmd_parts, log_path, timeout=120):
    """Run a gateway command fully detached from this console.

    Why: subprocess.run() inherits the menu's console. On Windows, closing that
    console window delivers CTRL_CLOSE_EVENT to every process attached to it,
    so the freshly started gateway dies with the menu. DETACHED_PROCESS plus
    CREATE_NEW_PROCESS_GROUP gives the child no console of its own, and
    redirecting stdio to a file keeps its output readable.
    """
    import time

    flags = 0
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP

    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    with open(log_path, "ab") as lf:
        lf.write(("\n=== %s ===\n" % time.strftime("%Y-%m-%d %H:%M:%S")).encode("utf-8", "replace"))
        lf.flush()
        proc = subprocess.Popen(
            cmd_parts,
            stdin=subprocess.DEVNULL,
            stdout=lf,
            stderr=subprocess.STDOUT,
            creationflags=flags,
            close_fds=True,
        )

    deadline = time.time() + timeout
    while time.time() < deadline:
        if proc.poll() is not None:
            break
        time.sleep(0.5)
    return proc.returncode, log_path


def run_gateway_command(title, action):
    """Run a gateway action with the build that owns (or may own) the port.

    Hardened: checks port conflicts before restarting, runs the command
    detached so closing this window cannot kill the gateway, and verifies the
    API port is actually listening afterward.
    """
    print("\n-- " + title + " --")
    cmd_parts = gateway_cmd_parts(action)
    print("Launching (detached): " + " ".join(cmd_parts))
    if not store_alias() and msix_install_location():
        print("The Store build's alias was not found; relaunching the app instead.")
        if open_store_app():
            print("Relaunched the Store app.")
        else:
            print("Could not relaunch the Store app; start it from the Start menu.")
        input("\nPress Enter to return to menu...")
        return
    is_restart = action and action[0] == "restart"
    if is_restart:
        problems = check_port_conflicts()
        for p in problems:
            print("WARNING: " + p)
    log_path = os.path.join(HERMES_HOME, "logs", "menu-gateway.log")
    try:
        code, log_path = run_gateway_detached(cmd_parts, log_path, timeout=120)
        print("Command finished with exit code %s" % code)
        try:
            with open(log_path, "r", encoding="utf-8", errors="replace") as fh:
                tail = [ln.rstrip("\n") for ln in fh.readlines()[-25:]]
            if tail:
                print("-- output (tail) --")
                for ln in tail:
                    print(ln)
                print("-- full log: %s --" % log_path)
        except OSError:
            pass
        if code not in (0, 1, None):
            print("Command exited with code %s" % code)
    except FileNotFoundError:
        print("Error: 'hermes' command not found. Install Hermes Agent first.")
        input("\nPress Enter to return to menu...")
        return

    except subprocess.TimeoutExpired:
        print("Error: command timed out after 120s.")
        input("\nPress Enter to return to menu...")
        return
    except subprocess.CalledProcessError as e:
        print("Error: command exited with code %d" % e.returncode)

    if is_restart:
        print("\n-- Post-restart verification --")
        if wait_for_port_listening(API_PORT, timeout=30):
            print("[OK] API server listening on http://127.0.0.1:%d" % API_PORT)
            wa_port = configured_bridge_port()
            wa_ok = port_is_listening(wa_port)
            print("WhatsApp bridge port %d: %s" % (wa_port, "listening" if wa_ok else "not listening"))
        else:
            print("[X] API server NOT listening on http://127.0.0.1:%d after 30s" % API_PORT)
            print("The restart may have failed. Check gateway.log for details.")
    input("\nPress Enter to return to menu...")


def hermes_agent_dir():
    """Checkout that holds the PM modules and the bridge sources."""
    return os.path.join(HERMES_HOME, "hermes-agent")


def whatsapp_bridge_dir():
    """The bridge directory the GATEWAY actually resolves.

    A read-only install tree (the Microsoft Store payload) is mirrored to
    HERMES_HOME by gateway.platforms.whatsapp_common.resolve_whatsapp_bridge_dir(),
    and that mirror is the copy the adapter spawns. Repairing only the agent
    checkout repaired a copy the gateway never ran -- which is how `fix-whatsapp`
    could report success while WhatsApp stayed parked on whatsapp_npm_install_failed.
    """
    try:
        agent = hermes_agent_dir()
        if agent and agent not in sys.path:
            sys.path.insert(0, agent)
        os.environ.setdefault("HERMES_HOME", HERMES_HOME)
        from gateway.platforms.whatsapp_common import resolve_whatsapp_bridge_dir
        resolved = str(resolve_whatsapp_bridge_dir())
        if os.path.isfile(os.path.join(resolved, "package.json")):
            return resolved
    except Exception:
        pass
    for candidate in (
        os.path.join(hermes_agent_dir(), "scripts", "whatsapp-bridge"),
        os.path.join(HERMES_HOME, "scripts", "whatsapp-bridge"),
    ):
        if os.path.isfile(os.path.join(candidate, "package.json")):
            return candidate
    return ""


def package_json_hash(bridge_dir):
    """First 16 hex chars of sha256(package.json) — the stamp the adapter writes."""
    with open(os.path.join(bridge_dir, "package.json"), "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()[:16]


def stamp_path(bridge_dir):
    return os.path.join(bridge_dir, "node_modules", ".hermes-pkg-hash")


def read_stamp(bridge_dir):
    try:
        with open(stamp_path(bridge_dir), "r", encoding="utf-8-sig") as fh:
            return fh.read().strip()
    except OSError:
        return ""


def _load_pm_modules():
    """Import PM from the checkout so the menu uses the same npm as the gateway."""
    agent = hermes_agent_dir()
    if not os.path.isdir(agent):
        raise RuntimeError("Hermes checkout not found at %s" % agent)
    if agent not in sys.path:
        sys.path.insert(0, agent)
    os.environ.setdefault("HERMES_HOME", HERMES_HOME)
    import pm
    from hermes_constants import find_node_executable, with_hermes_node_path
    return pm, find_node_executable, with_hermes_node_path


def ensure_pm_npm():
    """Return PM's npm, selecting/healing the package when PM reports none."""
    pm, find_node_executable, _ = _load_pm_modules()
    npm = find_node_executable("npm")
    if not npm:
        pm.ensure("npm")
        npm = find_node_executable("npm")
    if not npm:
        installed = pm.installed_package("npm")
        if installed is not None and installed.binary is not None:
            npm = str(installed.binary)
    return npm or ""


def node_modules_ready(bridge_dir):
    """True when the stamp matches package.json, so the adapter skips npm install."""
    return (os.path.isdir(os.path.join(bridge_dir, "node_modules"))
            and read_stamp(bridge_dir) == package_json_hash(bridge_dir))


def _tail(text, limit=1200):
    return (text or "").strip()[-limit:]


def clear_readonly_tree(root):
    """Remove read-only bits under *root*; return how many files were cleared.

    The bridge mirror inherits read-only bits from the WindowsApps install
    tree (shutil.copytree preserves them), and npm cannot rewrite a
    read-only package-lock.json -- that is the "Access is denied." failure.
    Clearing the bits lets a real `npm install` run, peer deps included.
    """
    cleared = 0
    for dirpath, _dirnames, filenames in os.walk(root):
        for name in filenames:
            path = os.path.join(dirpath, name)
            try:
                mode = os.stat(path).st_mode
                if not mode & stat.S_IWRITE:
                    os.chmod(path, mode | stat.S_IWRITE)
                    cleared += 1
            except OSError:
                continue
    return cleared


def bridge_port_owner(port):
    """(pid, command_line) of the process listening on *port*, else (None, "")."""
    pid = port_listener_pid(port)
    if not pid:
        return None, ""
    cmdline = _powershell(
        "(Get-CimInstance Win32_Process -Filter \"ProcessId=%d\").CommandLine" % pid)
    return pid, " ".join(cmdline.splitlines()).strip()


def session_logged_out(sess_dir):
    """True when a logged-out marker sits in (or beside) the session dir.

    The bridge writes `session.logged-out-backup` when WhatsApp logs the
    device out (401 device_removed). fix-whatsapp never re-pairs -- that
    needs `hermes whatsapp` (QR/passkey) -- but it must *detect* this state
    instead of reporting a healthy-looking repair.
    """
    for where in (sess_dir, os.path.dirname(os.path.abspath(sess_dir))):
        try:
            names = os.listdir(where)
        except OSError:
            continue
        if any(n.lower() == "session.logged-out-backup" for n in names):
            return True
    return False


def health_failure_kind(exc):
    """Classify a bridge /health failure.

    HTTP 401 -> "auth401": a bridge IS listening but rejected our bearer
    token (foreign/stale-token bridge on the port, or .bridge-token rotated
    under a running bridge). That is a port/token problem -- emphatically
    NOT a WhatsApp logout, and must never corroborate one. Anything else
    (connection refused, timeout, ...) -> "down".
    """
    return "auth401" if getattr(exc, "code", None) == 401 else "down"


def logged_out_corroborated(marker, creds_ok, healthy):
    """True only when a logged-out marker is corroborated as a LIVE logout:
    creds invalid, or a health JSON actually answered with a non-connected
    status. healthy=None (health unreachable/401/no-token) never
    corroborates -- a marker beside a valid session whose bridge is merely
    down (or foreign) needs a bridge start/token fix, not a re-pair.
    """
    return bool(marker) and ((not creds_ok)
                             or (healthy is not None and healthy != "connected"))


def verify_bridge_deps(bridge_dir, env, check_peers=True):
    """Import every declared dependency with the managed Node the bridge uses."""
    try:
        _, find_node_executable, _ = _load_pm_modules()
        node = find_node_executable("node") or "node"
    except Exception:
        node = "node"
    try:
        with open(os.path.join(bridge_dir, "package.json"), "r", encoding="utf-8-sig") as fh:
            names = sorted((json.load(fh).get("dependencies") or {}).keys())
    except (OSError, ValueError):
        names = []
    # Baileys needs link-preview-js as a *peer* dependency: it is not declared
    # in package.json, so a declared-only import check passes while link
    # previews throw ERR_MODULE_NOT_FOUND. Check it explicitly.
    if check_peers and os.path.isdir(
            os.path.join(bridge_dir, "node_modules", "@whiskeysockets", "baileys")):
        if "link-preview-js" not in names:
            names.append("link-preview-js")
    if not names:
        return True
    script = (
        "for (const m of %s) {"
        " try { await import(m) }"
        " catch (e) { console.log('MISSING ' + m + ' (' + (e.code || e.message) + ')'); process.exitCode = 1 }"
        " }" % json.dumps(names)
    )
    try:
        result = subprocess.run(
            [node, "--input-type=module", "-e", script],
            cwd=bridge_dir, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, env=env,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        print("Could not verify modules with Node: %s" % exc)
        return False
    out = _tail((result.stdout or "") + (result.stderr or ""))
    if out:
        print(out)
    return result.returncode == 0


def configured_bridge_port():
    """bridge_port from config.yaml (first match), else the menu default."""
    try:
        with open(os.path.join(HERMES_HOME, "config.yaml"), "r", encoding="utf-8-sig") as fh:
            for line in fh:
                match = re.match(r"\s*bridge_port:\s*(\d+)", line)
                if match:
                    return int(match.group(1))
    except OSError:
        pass
    return WHATSAPP_BRIDGE_PORT


def whatsapp_gateway_state():
    """(state, error_code) the gateway recorded for WhatsApp, or ("", "")."""
    try:
        with open(os.path.join(HERMES_HOME, "gateway_state.json"), "r", encoding="utf-8-sig") as fh:
            platform = (json.load(fh).get("platforms") or {}).get("whatsapp") or {}
    except (OSError, ValueError):
        return "", ""
    return platform.get("state") or "", platform.get("error_code") or ""


def restart_gateway_for_whatsapp(assume_yes=True):
    """Restart the gateway build that owns the profile, then wait for a bridge."""
    print("\n-- Restarting gateway --")
    cmd_parts = gateway_cmd_parts(["gateway", "restart"] + (["-y"] if assume_yes else []))
    print("Launching: " + " ".join(cmd_parts))
    try:
        result = subprocess.run(cmd_parts, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    except (OSError, subprocess.SubprocessError) as exc:
        print("Restart failed to run: %s" % exc)
        return False
    for stream in (result.stdout, result.stderr):
        text = _tail(stream)
        if text:
            print(text)
    if result.returncode != 0:
        print("Restart exited with code %d" % result.returncode)
        return False
    port = configured_bridge_port()
    print("\n-- Post-restart verification --")
    if not wait_for_port_listening(port, timeout=60):
        print("[X] No WhatsApp bridge listening on 127.0.0.1:%d after 60s" % port)
        return False
    print("[OK] WhatsApp bridge listening on 127.0.0.1:%d" % port)
    # The port comes up before the gateway finishes connecting the platform;
    # poll the recorded state instead of trusting a single read.
    deadline = time.time() + 90
    state, error = "", ""
    while time.time() < deadline:
        state, error = whatsapp_gateway_state()
        if state == "connected" or error:
            break
        time.sleep(3)
    print("Gateway reports WhatsApp: %s%s" % (
        state or "unknown", " (%s)" % error if error else ""))
    if state != "connected":
        print("Run `hermesm whatsapp diagnose` for bridge/session detail.")
    return state == "connected"


def fix_whatsapp(restart=False, interactive=True):
    """Repair the bridge npm install (PM npm, deps, stamp) and optionally restart."""
    print("\n-- FIX WHATSAPP BRIDGE --")
    print("Step-by-step reference: " + WHATSAPP_HELPER_DOC)
    bridge_dir = whatsapp_bridge_dir()
    if not bridge_dir:
        print("[X] No WhatsApp bridge directory under " + HERMES_HOME)
        print("  Expected: <HERMES_HOME>/hermes-agent/scripts/whatsapp-bridge")
        return False
    print("\nBridge directory: " + bridge_dir)

    try:
        npm = ensure_pm_npm()
    except Exception as exc:
        print("[X] PM could not provide npm: %s" % exc)
        print("  Remediation: run `hermes pm install`, then retry (see the helper doc).")
        return False
    if not npm:
        print("[X] PM still reports no npm binary.")
        print("  Remediation: run `hermes pm install`, then retry (see the helper doc).")
        return False
    print("[OK] npm: " + npm)

    # A *selected* npm can still be broken (half-extracted PM store). Smoke-test
    # it before trusting an install against the live bridge tree.
    try:
        ver = subprocess.run([npm, "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
        if ver.returncode != 0:
            print("[X] PM npm does not run: %s" % _tail(ver.stderr or ver.stdout))
            print("  Remediation: run `hermes pm install`, then retry.")
            return False
        print("[OK] npm runs: %s" % (ver.stdout or "").strip())
    except (OSError, subprocess.SubprocessError) as exc:
        print("[X] PM npm could not run: %s" % exc)
        print("  Remediation: run `hermes pm install`, then retry.")
        return False

    # Preflight: a stray/manual bridge holding the configured port fights the
    # gateway's bridge for the same WhatsApp session (440 "replaced" logouts).
    # Only treat it as stray when the gateway is not already connected --
    # otherwise the owner is the gateway's own healthy bridge.
    port = configured_bridge_port()
    owner_pid, owner_cmd = bridge_port_owner(port)
    gw_state, _gw_error = whatsapp_gateway_state()
    if owner_pid and "bridge.js" in owner_cmd and "whatsapp-bridge" in owner_cmd \
            and gw_state != "connected":
        print("[!] Port %d is held by a bridge process (pid %d) while the gateway "
              "reports WhatsApp: %s" % (port, owner_pid, gw_state or "unknown"))
        if restart:
            print("  Stopping it so the gateway can own the session after restart...")
            subprocess.run(["taskkill", "/PID", str(owner_pid), "/F"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
    sess_dir = os.path.join(HERMES_HOME, "whatsapp", "session")
    if gw_state != "connected" and session_logged_out(sess_dir):
        print("[!] Logged-out session marker found under %s" % sess_dir)
        print("  fix-whatsapp does not re-pair: run `hermes whatsapp` and pair from the phone.")

    try:
        _, _, with_hermes_node_path = _load_pm_modules()
        env = with_hermes_node_path()
    except Exception as exc:
        print("[X] Could not compose the Hermes Node environment: %s" % exc)
        return False

    # The mirror inherits read-only bits from the WindowsApps install tree;
    # npm cannot rewrite a read-only package-lock.json ("Access is denied.").
    # Clear them first so the install -- Baileys peer deps included -- can run.
    cleared = clear_readonly_tree(bridge_dir)
    if cleared:
        print("[OK] Cleared read-only bits on %d file(s) in the bridge tree" % cleared)

    print("\nInstalling bridge dependencies...")
    try:
        result = subprocess.run(
            [npm, "install", "--no-audit", "--no-fund"],
            cwd=bridge_dir, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=WHATSAPP_NPM_TIMEOUT,
            env=env,
        )
    except subprocess.TimeoutExpired:
        print("[X] npm install timed out after %ds" % WHATSAPP_NPM_TIMEOUT)
        return False
    except (OSError, subprocess.SubprocessError) as exc:
        print("[X] npm install could not run: %s" % exc)
        return False
    output = _tail((result.stderr or "") + "\n" + (result.stdout or ""))
    if output.strip():
        print(output)
    if result.returncode != 0:
        # A read-only mirror (Microsoft Store payload copied to HERMES_HOME) cannot
        # rewrite package.json/package-lock.json, so npm install dies with EACCES even
        # when node_modules is already fully installed. That is NOT a broken bridge:
        # if every dependency already imports, accept it and just fix the stamp so the
        # adapter stops re-running npm install on every gateway start.
        _, _, with_hermes_node_path = _load_pm_modules()
        deps_ok = os.path.isdir(os.path.join(bridge_dir, "node_modules")) and \
            verify_bridge_deps(bridge_dir, with_hermes_node_path(), check_peers=False)
        if deps_ok:
            print("[!] npm install failed with code %d, but node_modules already satisfies "
                  "package.json (read-only bridge copy) -- keeping the existing install"
                  % result.returncode)
            print("  Fixing the dependency stamp so the gateway skips npm install.")
        else:
            print("[X] npm install failed with code %d" % result.returncode)
            print("  Helper doc: " + WHATSAPP_HELPER_DOC)
            return False
    else:
        print("[OK] npm install completed")

    try:
        stamp = package_json_hash(bridge_dir)
        os.makedirs(os.path.dirname(stamp_path(bridge_dir)), exist_ok=True)
        with open(stamp_path(bridge_dir), "w", encoding="utf-8") as fh:
            fh.write(stamp)
        if read_stamp(bridge_dir) == stamp:
            print("[OK] Dependency stamp written and verified: " + stamp)
        else:
            print("[X] Dependency stamp did not verify after writing (have %s, want %s)"
                  % (read_stamp(bridge_dir) or "missing", stamp))
            print("  The adapter will re-run npm install on the next gateway start.")
            return False
    except OSError as exc:
        print("[X] Could not write dependency stamp: %s" % exc)
        return False

    print("\nVerifying bridge modules...")
    if not verify_bridge_deps(bridge_dir, env, check_peers=False):
        print("[X] Some declared bridge dependencies failed to import (see above)")
        return False
    print("[OK] All declared bridge dependencies import")
    if not verify_bridge_deps(bridge_dir, env, check_peers=True):
        print("[!] A peer dependency is missing (link-preview-js): WhatsApp will "
              "connect, but link previews fail. The read-only clear above should "
              "have let npm install it; if this persists, check network/registry.")

    # Keep the other bridge tree's stamp in sync too: a stale stamp there is
    # how a future tree switch re-breaks WhatsApp (see whatsapp_bridge_dir).
    for other in (os.path.join(HERMES_HOME, "scripts", "whatsapp-bridge"),
                  os.path.join(HERMES_HOME, "hermes-agent", "scripts", "whatsapp-bridge")):
        if os.path.abspath(other) == os.path.abspath(bridge_dir):
            continue
        if os.path.isdir(os.path.join(other, "node_modules")):
            try:
                want = package_json_hash(other)
                if read_stamp(other) != want:
                    with open(stamp_path(other), "w", encoding="utf-8") as fh:
                        fh.write(want)
                    print("[OK] Synced dependency stamp in %s" % other)
            except OSError as exc:
                print("! Could not sync stamp in %s: %s" % (other, exc))

    if restart:
        return restart_gateway_for_whatsapp(assume_yes=True)

    state, error = whatsapp_gateway_state()
    print("\nGateway reports WhatsApp: %s%s" % (
        state or "unknown", " (%s)" % error if error else ""))
    if state != "connected":
        print("The gateway keeps the platform parked until it restarts.")
        if interactive:
            answer = input("Restart the gateway now? [Y/n]: ").strip().lower()
            if answer in ("", "y", "yes"):
                return restart_gateway_for_whatsapp(assume_yes=True)
        else:
            print("Re-run with --restart to do that now:")
            print("  hermesm fix-whatsapp --restart")

    # Session-fence check: unknown_execution admissions block queued input
    # on WhatsApp (and other) sessions. Offer to discard them so the chat
    # can run again without dropping to the `hermes` CLI.
    try:
        import sqlite3
        conn = sqlite3.connect(state_db_path(), timeout=30)
        c = conn.cursor()
        c.execute("""
            SELECT s.id, s.title, COUNT(a.seq) as unknown_count
            FROM sessions s
            JOIN session_admissions a ON s.id = a.target_session_id
            WHERE s.chat_type = 'dm' AND s.chat_id LIKE '%@lid' AND a.status = 'unknown'
            GROUP BY s.id
        """)
        fenced_wa = c.fetchall()
        if fenced_wa:
            print("\n[!] WhatsApp session(s) fenced unknown_execution (queued input blocked):")
            for sid, title, count in fenced_wa:
                print("    id=%s title=%r unknown_admissions=%d" % (sid, title, count))
            if interactive:
                answer = input("Discard unknown admissions for these sessions? [y/N]: ").strip().lower()
                if answer in ("y", "yes"):
                    for sid, title, count in fenced_wa:
                        print("    discarding admission for %s ..." % sid)
                        sessions_discard(sid, yes=True)
            conn.close()
    except Exception as exc:
        print("[!] Could not check session fences: %s" % exc)

    return True


def fix_whatsapp_menu():
    fix_whatsapp(restart=False, interactive=True)
    input("\nPress Enter to return to menu...")


def show_commands(items):
    """Display each menu option and the command it would run."""
    print("\n" + "=" * 40)
    print("  Menu Options and Commands")
    print("=" * 40)
    for idx, item in enumerate(items, start=1):
        print("  [%d] %s" % (idx, item["label"]))
        print("       -> %s" % item["cmd"])
    print("  [X] Show this help")
    print("  [0] Exit")
    print("=" * 40)
    input("\nPress Enter to return to menu...")


def quit_app():
    print("\nExiting...\n")
    return False


def show_aliases():
    """Display the known command aliases for launching this menu."""
    print("\n" + "=" * 40)
    print("  Launch Aliases")
    print("=" * 40)
    print("  hermesmenu   -> launch Hermes Menu")
    print("  hermesm      -> launch Hermes Menu")
    print("  hermes_menu  -> launch Hermes Menu")
    print("=" * 40)
    input("\nPress Enter to return to menu...")


def show_how_it_works():
    """Explain how the bare-command aliases work."""
    print("\n" + "=" * 40)
    print("  How the aliases work")
    print("=" * 40)
    print("  1. Your PATH includes: C:/Users/zerou/bin")
    print("  2. Three wrapper scripts live there:")
    print("       bin/hermesmenu")
    print("       bin/hermesm")
    print("       bin/hermes_menu")
    print("  3. Each wrapper runs: python hermes_menu.py")
    print("     (or hermesm.py / hermesmenu.py)")
    print("  4. So typing just 'hermesmenu' launches the menu")
    print("     without needing 'python <script>.py'.")
    print("=" * 40)
    input("\nPress Enter to return to menu...")


def gx10_offload_menu():
    """GX10 offload hub: agy swarm dispatch, browser tasks, login help, prompts."""
    sections = [
        ("1", "Facts + traps (relays, browsers, no BrowserOS)", [
            "gx10: 192.168.2.52 (LAN) / 100.125.17.75 (Tailscale), user eaguiar2015",
            "Windows host Tailscale: 100.71.121.119 (user zerou)",
            "gx10 runs plain Google Chrome + browse extension. There is NO BrowserOS install.",
            "Same gx10 Chrome extension is paired to TWO relays at the same time:",
            "  gx10 relay  127.0.0.1:19988 -> browser browseos-neo-blue (old label), use via SSH only",
            "  Windows relay 0.0.0.0:19988 (100.71.121.119:19988) -> browser id gx10-prime (GX10_PRIME)",
            "Both paths work at once. gx10 browse is v0.5.2; agy on gx10 is 1.6.4.",
            "TRAP: never re-add ssh -L 100.71.121.119:19988:127.0.0.1:19988 (it steals GX10_PRIME).",
            "TRAP: do not kill the Windows relay on 0.0.0.0:19988, and do not use http://192.168.2.52:19988",
            "      from another host (relay rejects non-loopback; CLI only uses 127.0.0.1 on its host).",
        ]),
        ("2", "Dispatch a gx10 agy swarm", [
            "ssh -o BatchMode=yes eaguiar2015@192.168.2.52 'python3 ~/.local/bin/agy_swarm.py launch \"TASK\" --name mytask --model freellmapi-auto'",
            "Long task: scp prompt.txt eaguiar2015@192.168.2.52:/tmp/prompt.txt",
            "         ssh ... 'python3 ~/.local/bin/agy_swarm.py launch \"$(cat /tmp/prompt.txt)\" --name mytask --model freellmapi-auto'",
            "ssh ... 'python3 ~/.local/bin/agy_swarm.py list'",
            "ssh ... 'python3 ~/.local/bin/agy_swarm.py status --lines 40'   | status <ID> --lines 40",
            "ssh ... 'python3 ~/.local/bin/agy_swarm.py kill <ID|all>'",
            "Single run: ssh ... '~/.local/bin/agy-litellm < /tmp/prompt.txt'",
            "State: ~/.agy_swarm_gx10/ on gx10. Parallel: launch several named swarms, poll list.",
            "Use full paths (~/.local/bin/...) - non-interactive SSH does not source ~/.profile.",
        ]),
        ("3", "Drive gx10 browser from Windows (GX10_PRIME)", [
            "browse status --json",
            "browse tabs",
            "timeout 45 browse navigate --browser gx10-prime \"https://chat.qwen.ai/\"",
            "browse snapshot --tab <TAB>",
            "timeout 20 browse eval --tab <TAB> --expression 'JSON.stringify(document.body.innerText.slice(0,1000))'",
            "browse fill <ref> \"your message\" --tab <TAB>",
            "timeout 10 browse press Enter --tab <TAB>",
            "browse eval --tab <TAB> --expression 'JSON.stringify(document.body.innerText.slice(-2000))'",
            "browse tabs close --tab <TAB>",
            "Always pass --browser gx10-prime on navigate and --tab <TAB> on later calls.",
            "Use timeout on navigate/eval. eval must return JSON. Re-snapshot after page change.",
        ]),
        ("4", "Drive gx10 relay browser over SSH (browseos-neo-blue)", [
            "ssh -o BatchMode=yes eaguiar2015@192.168.2.52 'export PATH=$HOME/.local/bin:$PATH; timeout 45 browse navigate --browser browseos-neo-blue \"URL\"'",
            "ssh -o BatchMode=yes eaguiar2015@192.168.2.52 'export PATH=$HOME/.local/bin:$PATH; timeout 20 browse eval --tab <TAB> --expression \"JSON.stringify(document.body.innerText.slice(0,1000))\"'",
            "Check first with the same ssh wrapper: browse status --json ; browse tabs",
        ]),
        ("5", "Login check + ask user, chat sites, ready prompts", [
            "Login check before asking a site anything:",
            "browse eval --tab <TAB> --expression 'JSON.stringify({url:location.href,title:document.title,login:/Sign in|Log in|登录/i.test(document.body.innerText),len:document.body.innerText.length})'",
            "If login is true or the composer textbox is missing: STOP and ask the user to open",
            "the site in the gx10 browser and log in there. Do not try to handle passwords.",
            "Sites: https://chat.qwen.ai/  https://chat.deepseek.com/  https://mimo.mi.com/studio/#/c  https://freellmapi.dev/",
            "Verified 2026-12-28: Qwen answered a test question; DeepSeek + FreeLLMAPI tabs open. MiMo untested.",
            "Prompt for an AI chat tab:",
            "  You are the assistant open in this tab. Answer the question below in plain text.",
            "  Rules: be short (under 200 words), no markdown tables, and finish with one line that starts with \"SUMMARY:\".",
            "  QUESTION: <your question here>",
            "Prompt for a gx10 agy swarm worker:",
            "  Work only inside <workspace path on gx10>. Do not run git push, do not post anywhere.",
            "  Task: <one clear task>. Use simple English. Check your result before you report.",
            "  Report: files changed, exact commands run, what passed, what failed, what is still open.",
        ]),
        ("6", "Old single agy-litellm offload prompt (still valid)", [
            "Offload this task to the gx10 Linux box instead of running it locally.",
            "1. Write your full task prompt to prompt.txt in the workspace.",
            "2. Copy it over:  scp prompt.txt eaguiar2015@192.168.2.52:/tmp/prompt.txt",
            "3. Run it there:  ssh eaguiar2015@192.168.2.52 '~/.local/bin/agy-litellm < /tmp/prompt.txt'",
            "4. For parallel work, copy prompt_1.txt, prompt_2.txt, ... and run them concurrently",
            "   on gx10 (or use agy_swarm.py launch), then scp the outputs back.",
            "Pipe prompts via stdin; never pass -p \"...\" from PowerShell (nested quotes mangle).",
        ]),
        ("7", "COMS notes", [
            "How-to:   notes/kilocode-buffy-gx10-browser-command-20261228",
            "Correction: notes/kilocode-buffy-gx10-browse-correction-20261228",
            "Publish:  COMS_BROKER=127.0.0.1 python C:/Users/zerou/diag/coms_pub_safe.py <topic> \"\" <file>",
        ]),
    ]
    while True:
        print("\n" + "=" * 62)
        print("  GX10 OFFLOAD: AGY SWARM + BROWSER TASKS")
        print("=" * 62)
        for key, title, _ in sections:
            print("  [%s] %s" % (key, title))
        print("  [0] Back")
        print("=" * 62)
        choice = input("Select an option: ").strip()
        if choice in ("0", "", "x", "X"):
            return
        for key, title, lines in sections:
            if choice == key:
                print("\n" + "-" * 62)
                print("  " + title)
                print("-" * 62)
                for line in lines:
                    print(line)
                input("\nPress Enter to return...")
                break


def print_menu(title, items):
    print("\n" + "=" * 40)
    print("  " + title)
    print("=" * 40)
    for idx, item in enumerate(items, start=1):
        print("  [%d] %s" % (idx, item["label"]))
    print("  [X] Show commands")
    print("  [Y] Show aliases")
    print("  [Z] How aliases work")
    print("  [0] Exit")
    print("=" * 40)


def run_menu(title, items):
    while True:
        print_menu(title, items)
        choice = input("Select an option: ").strip()
        if choice.upper() == "X":
            show_commands(items)
            continue
        if choice.upper() == "Y":
            show_aliases()
            continue
        if choice.upper() == "Z":
            show_how_it_works()
            continue
        if not choice.isdigit():
            print("Invalid input. Enter a number, X, or 0.")
            continue
        choice = int(choice)
        if choice == 0:
            return quit_app()
        if 1 <= choice <= len(items):
            item = items[choice - 1]
            handler = item.get("handler")
            if handler:
                handler()
            else:
                run_hermes_command(item["label"], item["cmd_parts"])
        else:
            print("Option out of range. Try again.")


def start_web_server():
    """Restart the Hermes gateway so external agents can talk to Hermes via
    OpenAI-compatible HTTP on 127.0.0.1:8642."""
    print("\n-- HERMES WEB SERVER (LET OTHERS TALK) --")
    print("API endpoint: http://127.0.0.1:%d/v1" % API_PORT)
    print("Auth: Bearer <API_SERVER_KEY from .env>")
    run_gateway_command("HERMES WEB SERVER (LET OTHERS TALK) 127.0.0.1:8642",
                        ["gateway", "restart"])

def run_dashboard_command():
    """Launch the Hermes dashboard and show the access URL."""
    print("\n-- Run Hermes Dashboard --")
    print("Launching: hermes dashboard --host 0.0.0.0")
    print("\nDashboard URL: http://127.0.0.1:9119/")
    print("Sign-in required: use your Hermes dashboard username & password")
    print("   (the dashboard uses basic auth — see config.yaml dashboard.basic_auth)")
    try:
        subprocess.run(["hermes", "dashboard", "--host", "0.0.0.0"], check=True)
    except FileNotFoundError:
        print("Error: 'hermes' command not found. Install Hermes Agent first.")
    except subprocess.CalledProcessError as e:
        print("Error: command exited with code %d" % e.returncode)
    input("\nPress Enter to return to menu...")

def restart_desktop_app():
    """Kill redundant Hermes Agent desktop processes and relaunch hermes desktop."""
    print("\n-- Restart Hermes Desktop App --")
    print("Killing redundant 'Hermes Agent.exe' processes (gateway hermes.exe is left running)...")
    try:
        result = subprocess.run(["taskkill", "/F", "/IM", "Hermes Agent.exe"], capture_output=True, text=True, encoding="utf-8", errors="replace")
        out = (result.stdout or "").strip()
        err = (result.stderr or "").strip()
        if out:
            print(out)
        if err:
            print(err)
        if result.returncode not in (0, 128):
            print("taskkill exited with code %d (128 = no matching processes, usually fine)." % result.returncode)
    except FileNotFoundError:
        print("taskkill not available.")
    except Exception as e:
        print("Error killing Hermes Agent: %s" % e)

    print("\nRelaunching: hermes desktop")
    try:
        subprocess.run(["hermes", "desktop"], check=True)
    except FileNotFoundError:
        print("Error: 'hermes' command not found. Install Hermes Agent first.")
    except subprocess.CalledProcessError as e:
        print("Error: hermes desktop exited with code %d" % e.returncode)
    input("\nPress Enter to return to menu...")


def gateway_restart_hard(assume_yes=True, detach=True):
    """Truly restart the gateway: kill ALL gateway processes across all
    profiles (so every in-memory config/session is dropped), interrupt live
    sessions, then restart detached and verify the API port comes back.

    This is the controlled equivalent of `taskkill /F /IM Hermes.exe`, with
    a guaranteed clean config reload on the next spawn.
    """
    print("\n-- Restart Hermes Gateway (force: kill all + interrupt sessions) --")
    action = ["gateway", "restart", "--all"]
    if assume_yes:
        action.append("-y")
    if detach:
        action.append("--detach")
    cmd_parts = gateway_cmd_parts(action)
    print("Launching (detached): " + " ".join(cmd_parts))
    for p in check_port_conflicts():
        print("WARNING: " + p)
    log_path = os.path.join(HERMES_HOME, "logs", "menu-gateway.log")
    try:
        code, log_path = run_gateway_detached(cmd_parts, log_path, timeout=120)
    except (OSError, subprocess.SubprocessError) as exc:
        print("Restart failed to run: %s" % exc)
        return False
    print("Command finished with exit code %s" % code)
    try:
        with open(log_path, "r", encoding="utf-8", errors="replace") as fh:
            tail = [ln.rstrip("\n") for ln in fh.readlines()[-25:]]
        if tail:
            print("-- output (tail) --")
            for ln in tail:
                # The captured log is UTF-8; a legacy cp1252 console raised
                # UnicodeEncodeError on a glyph inside it and aborted the restart
                # routine before its verification steps ran. Never let that happen.
                try:
                    print(ln)
                except UnicodeEncodeError:
                    enc = getattr(sys.stdout, "encoding", None) or "utf-8"
                    print(ln.encode(enc, "replace").decode(enc, "replace"))
            print("-- full log: %s --" % log_path)
    except OSError:
        pass
    print("\n-- Post-restart verification --")
    ok = True
    if wait_for_port_listening(API_PORT, timeout=60):
        print("[OK] API server listening on http://127.0.0.1:%d" % API_PORT)
    else:
        print("[X] API server NOT listening on http://127.0.0.1:%d after 60s" % API_PORT)
        ok = False

    # WhatsApp bridge: poll for actual /health=connected (spawn+connect takes ~40s),
    # not just the TCP port — a single instant probe is a false negative.
    wa_port = configured_bridge_port()
    try:
        import urllib.request
        tok = ""
        tok_path = os.path.join(HERMES_HOME, "whatsapp", "session", ".bridge-token")
        if os.path.exists(tok_path):
            tok = open(tok_path, encoding="utf-8").read().strip()
        wa_ok = False
        started = time.time()
        deadline = started + 300
        last_note = 0
        # Spawn + connect routinely takes 2-3 minutes after a dependency reinstall
        # (npm install, then the Baileys handshake). A 90s window reports a false
        # negative while the bridge is still starting.
        while time.time() < deadline:
            try:
                if tok:
                    req = urllib.request.Request("http://127.0.0.1:%d/health" % wa_port,
                                                 headers={"Authorization": "Bearer " + tok})
                    h = json.loads(urllib.request.urlopen(req, timeout=5).read())
                    if h.get("status") == "connected":
                        wa_ok = True
                        break
                else:
                    if port_is_listening(wa_port):
                        wa_ok = True
                        break
            except Exception:
                pass
            elapsed = int(time.time() - started)
            if elapsed - last_note >= 30:
                last_note = elapsed
                print("  ... whatsapp bridge not connected yet (%ds elapsed, waiting up to 300s)" % elapsed)
            time.sleep(5)
        elapsed = int(time.time() - started)
        if wa_ok:
            print("[OK] WhatsApp bridge connected on 127.0.0.1:%d (%ds)" % (wa_port, elapsed))
        else:
            print("\u2717 WhatsApp bridge still not connected on 127.0.0.1:%d after %ds" % (wa_port, elapsed))
            blog = os.path.join(HERMES_HOME, "whatsapp", "bridge.log")
            tail = []
            try:
                with open(blog, encoding="utf-8", errors="replace") as fh:
                    tail = [ln.rstrip() for ln in fh.readlines()[-8:]]
            except OSError:
                pass
            if tail:
                print("  bridge.log tail:")
                for ln in tail:
                    print("   ", ln[:160])
                if any(("npm" in ln.lower()) or ("Cannot find package" in ln) for ln in tail):
                    print("  hint: dependency problem -- run menu option [8] Fix WhatsApp bridge, then restart")
            ok = False
    except Exception as e:
        print("WhatsApp bridge verification error: %s" % e)
    return ok


def whatsapp_diagnose(repair=False):
    """Diagnose the WhatsApp bridge: which bridge copy is used, script hash
    parity, session creds integrity, and bridge /health. With repair=True,
    sync bridge.js from the agent checkout when it differs and restore creds.json
    from the newest valid copy when it is corrupt/non-parseable.
    """
    import hashlib, json as _json
    print("\n-- WhatsApp bridge diagnose --")
    agent_bridge = os.path.join(hermes_agent_dir(), "scripts", "whatsapp-bridge", "bridge.js")
    legacy_bridge = os.path.join(HERMES_HOME, "scripts", "whatsapp-bridge", "bridge.js")
    agent_dir = os.path.dirname(agent_bridge)
    legacy_dir = os.path.dirname(legacy_bridge)
    problems = []

    def sha(p):
        try:
            return hashlib.sha256(open(p, "rb").read()).hexdigest()[:16]
        except OSError:
            return None

    a_h = sha(agent_bridge)
    l_h = sha(legacy_bridge)
    print("agent bridge.js  : %s (%s B)" % (a_h, os.path.getsize(agent_bridge) if os.path.exists(agent_bridge) else "missing"))
    print("legacy bridge.js : %s (%s B)" % (l_h, os.path.getsize(legacy_bridge) if os.path.exists(legacy_bridge) else "missing"))
    if a_h and l_h and a_h != l_h:
        print("[!] bridge.js copies DIFFER (legacy is what the adapter usually spawns)")
        problems.append("bridge_copy_mismatch")
    elif not l_h:
        print("[!] legacy bridge.js missing")
        problems.append("legacy_bridge_missing")

    if repair and a_h and l_h and a_h != l_h:
        import shutil
        bak = legacy_bridge + ".bak-diagnose"
        if not os.path.exists(bak):
            shutil.copy2(legacy_bridge, bak)
            print("backup legacy bridge.js -> %s" % bak)
        shutil.copy2(agent_bridge, legacy_bridge)
        print("[OK] synced legacy bridge.js from agent copy")
        l_h = sha(legacy_bridge)

    # dependency stamp: the adapter re-runs npm install whenever the stamp is not
    # the FIRST 16 hex chars of package.json. An older repair wrote the full 64-char
    # SHA256 here, which never compares equal -- so every gateway start tried to
    # npm install in the read-only mirror, failed with EACCES, and parked WhatsApp
    # with whatsapp_npm_install_failed while this diagnose still said "no issues".
    for label, d in (("agent", agent_dir), ("legacy", legacy_dir)):
        if not os.path.isdir(d):
            continue
        want = package_json_hash(d)
        have = read_stamp(d)
        print("%s dep stamp : %s (want %s)" % (label, have or "missing", want))
        if have != want:
            problems.append("%s_stamp_mismatch" % label)
            if repair and os.path.isdir(os.path.join(d, "node_modules")):
                try:
                    with open(stamp_path(d), "w", encoding="utf-8") as fh:
                        fh.write(want)
                    print("  [OK] rewrote %s dependency stamp" % label)
                except OSError as exc:
                    print("  [X] could not rewrite %s stamp: %s" % (label, exc))

    # read-only mirror: npm cannot rewrite read-only files, so the next
    # package.json change re-breaks the bridge even with a correct stamp.
    # link-preview-js is a Baileys *peer* dep (undeclared in package.json):
    # the bridge connects without it, but link previews fail.
    for label, d in (("agent", agent_dir), ("legacy", legacy_dir)):
        lock = os.path.join(d, "package-lock.json")
        if os.path.isfile(lock) and not os.access(lock, os.W_OK):
            print("%s mirror is READ-ONLY (package-lock.json not writable)" % label)
            problems.append("%s_readonly" % label)
        nm = os.path.join(d, "node_modules")
        if os.path.isdir(os.path.join(nm, "@whiskeysockets", "baileys")) \
                and not os.path.isdir(os.path.join(nm, "link-preview-js")):
            print("%s tree missing link-preview-js (Baileys peer dep)" % label)
            problems.append("%s_peer_missing" % label)

    # Logged-out marker: a *stale* marker (e.g. session.logged-out-backup left
    # from a previous logout beside a re-paired session) must not be reported
    # as a live fault. Capture it here; only flag it as a problem below when
    # creds/health corroborate an actually logged-out session.
    _logged_out_marker = session_logged_out(os.path.join(HERMES_HOME, "whatsapp", "session"))
    if _logged_out_marker:
        print("logged-out marker present under whatsapp/session (checked against creds/health below)")

    # who holds the bridge port? Report the owner; a stray bridge.js process
    # holding it while the gateway is parked fights for the same session.
    _port = configured_bridge_port()
    _pid, _cmd = bridge_port_owner(_port)
    if _pid:
        print("bridge port %d held by pid %d%s" % (_port, _pid,
              (" (%s)" % _cmd[:120]) if _cmd else ""))
    else:
        print("bridge port %d: nothing listening" % _port)

    # bridge token: the adapter keeps its token in MEMORY and only rotates it
    # when IT spawns the bridge. A missing token file means any externally
    # spawned bridge (keepalive, hand start) can never authenticate: sends fail
    # with {"error":"Unauthorized"} while the gateway still claims connected.
    # Detecting it here replaces the false "re-pair" advice with the real fix.
    _tok = os.path.join(HERMES_HOME, "whatsapp", "session", ".bridge-token")
    if os.path.isfile(_tok) and os.path.getsize(_tok) > 0:
        print("bridge token file : present")
    else:
        print("bridge token file : MISSING - the adapter holds its token in memory;")
        print("  an externally spawned bridge cannot authenticate (sends fail Unauthorized)")
        print("  fix: hermesm gateway restart --force -y   (only a service restart re-syncs both)")
        problems.append("bridge_token_missing")

    # keepalive spawn log: empty-token spawns die instantly, so the watchdog can
    # loop "gave up: bridge not healthy after 2 spawns" forever without healing.
    _spawn_log = os.path.join(HERMES_HOME, "whatsapp", "bridge-keepalive-spawn.log")
    try:
        _tail = open(_spawn_log, "rb").read()[-4000:].decode("utf-8", "replace")
    except OSError:
        _tail = ""
    _empty_spawns = _tail.count("HERMES_WHATSAPP_BRIDGE_TOKEN is required")
    try:
        _recent = (time.time() - os.path.getmtime(_spawn_log)) < 600
    except OSError:
        _recent = False
    if _empty_spawns and _recent:
        print("keepalive spawned %d bridge(s) WITHOUT a token in the last 10 min - it can never heal this"
              % _empty_spawns)
        problems.append("keepalive_empty_token_spawns")

    # gateway state: a parked platform is the actual user-visible outage, and it
    # stays parked until the gateway restarts even after the stamp is repaired.
    state, error = whatsapp_gateway_state()
    print("gateway whatsapp : %s%s" % (state or "unknown", " (%s)" % error if error else ""))
    if error:
        problems.append(error)

    if state != "connected" and _pid and "bridge.js" in _cmd \
            and "whatsapp-bridge" in _cmd:
        print("[!] gateway reports %s but a bridge.js process holds :%d -- likely a "
              "stray/manual bridge; stop pid %d and restart the gateway"
              % (state or "unknown", _port, _pid))
        problems.append("stray_bridge_holds_port")

    # session creds
    sess = os.path.join(HERMES_HOME, "whatsapp", "session")
    creds = os.path.join(sess, "creds.json")
    creds_ok = False
    if os.path.exists(creds):
        try:
            c = _json.load(open(creds, encoding="utf-8"))
            creds_ok = bool(c.get("me")) and bool(c.get("noiseKey"))
        except Exception:
            creds_ok = False
    print("session creds.json : %s (%s B)" % ("VALID" if creds_ok else "CORRUPT/MISSING",
                                               os.path.getsize(creds) if os.path.exists(creds) else 0))
    if not creds_ok:
        problems.append("creds_corrupt")
        if repair:
            # restore from newest valid copy
            import shutil
            cands = []
            for root, dirs, files in os.walk(HERMES_HOME):
                if "node_modules" in root or "website" in root:
                    dirs[:] = [d for d in dirs if d not in ("node_modules", "website", "__pycache__")]
                    continue
                for f in files:
                    if f == "creds.json":
                        fp = os.path.join(root, f)
                        if fp == creds:
                            continue
                        try:
                            c = _json.load(open(fp, encoding="utf-8"))
                            if c.get("me") and c.get("noiseKey"):
                                cands.append((os.path.getmtime(fp), fp))
                        except Exception:
                            pass
            if cands:
                cands.sort(reverse=True)
                best = cands[0][1]
                shutil.copy2(creds, creds + ".corrupt-bak")
                shutil.copy2(best, creds)
                print("[OK] restored creds.json from %s" % best)
                creds_ok = True
            else:
                print("[X] no valid creds.json copy found — re-pairing required (QR)")

    # bridge health
    tok_path = os.path.join(sess, ".bridge-token")
    tok = open(tok_path, encoding="utf-8").read().strip() if os.path.exists(tok_path) else ""
    healthy = None
    if tok:
        import urllib.request
        try:
            req = urllib.request.Request("http://127.0.0.1:%d/health" % configured_bridge_port(),
                                         headers={"Authorization": "Bearer " + tok})
            h = _json.loads(urllib.request.urlopen(req, timeout=6).read())
            healthy = h.get("status")
            print("bridge /health : %s (scriptHash %s, uptime %ss)" % (
                healthy, h.get("scriptHash"), round(h.get("uptime", 0))))
        except Exception as e:
            if health_failure_kind(e) == "auth401":
                # Bridge is UP but rejected our token: foreign/stale-token
                # bridge holds the port (e.g. a keepalive respawn predating
                # a .bridge-token rotation). Creds may be perfectly valid --
                # this is NOT a logout and must not trigger re-pair advice.
                print("bridge /health : UNAUTHORIZED (401) -- a bridge is up on :%d "
                      "but rejects our token; check the port owner above" % _port)
                problems.append("bridge_auth_mismatch")
            else:
                print("bridge /health : unreachable (%s)" % e)
                problems.append("bridge_down")
    else:
        print("bridge /health : no token (bridge not started yet)")

    if logged_out_corroborated(_logged_out_marker, creds_ok, healthy):
        print("session appears LOGGED OUT (marker + creds/health) -- "
              "re-pair with `hermes whatsapp` (QR/passkey from the phone)")
        problems.append("session_logged_out")

    if not problems:
        print("\n[OK] no issues found")
        return True
    print("\nIssues: %s" % ", ".join(problems))
    if any(p.endswith("_stamp_mismatch") for p in problems) or error:
        print("A stamp/state fault keeps WhatsApp parked until a gateway restart:")
        print("  hermesm gateway restart --force")
    if repair and "bridge_down" not in problems:
        print("repair applied; restart the gateway to unpark the platform")
    return not problems or repair

DEAD_RECEIPT_REASONS = ("startup_orphan_reap", "ws_orphan_reap")


def reclaim_dead_admission_receipts(db_path=None, dry_run=False):
    """Delete stored turn results belonging to sessions the gateway already reaped.

    Each of those rows holds the full message list of one settled turn (multi-MB on
    long sessions) and exists only to replay an exact retry of the same request.
    A session ended by startup/ws orphan reaping can never be retried, and
    sessions.auto_prune never touches them because the session row still exists,
    so the blobs otherwise sit there forever. Returns (rows, megabytes).
    """
    import sqlite3
    path = db_path or state_db_path()
    if not os.path.exists(path):
        return 0, 0.0
    join = (
        "JOIN session_admissions a ON m.key = 'gateway.admission.result.v1.' || a.admission_id "
        "JOIN sessions s ON s.id = a.target_session_id "
        "WHERE s.end_reason IN (?, ?)"
    )
    con = sqlite3.connect(path, timeout=60)
    try:
        cur = con.cursor()
        cur.execute("PRAGMA busy_timeout=60000")
        rows, size = cur.execute(
            "SELECT COUNT(*), COALESCE(SUM(LENGTH(m.value)), 0) / 1048576.0 "
            "FROM state_meta m " + join, DEAD_RECEIPT_REASONS).fetchone()
        if dry_run or not rows:
            return int(rows or 0), float(size or 0.0)
        cur.execute("BEGIN IMMEDIATE")
        cur.execute("DELETE FROM state_meta WHERE key IN (SELECT m.key FROM state_meta m " + join + ")",
                    DEAD_RECEIPT_REASONS)
        con.commit()
        return int(rows), float(size or 0.0)
    finally:
        con.close()


def state_db_path():
    return os.path.join(HERMES_HOME, "state.db")


def sessions_discard(session_id, admission_id=None, yes=False):
    """Wrapper for `hermes sessions discard` — clears unknown_execution fenced
    admissions so a jammed session can run again.

    Passes stdin=DEVNULL because `hermes sessions discard` hangs when stdin
    is an open pipe (documented pitfall in whatsapp-bridge-repair skill).
    """
    cmd = ["hermes", "sessions", "discard", session_id]
    if admission_id:
        cmd += ["--admission", admission_id]
    if yes:
        cmd += ["--yes"]
    print("Running: " + " ".join(cmd))
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, stdin=subprocess.DEVNULL,
        )
        if result.stdout:
            print(result.stdout.strip())
        if result.stderr:
            print(result.stderr.strip())
        return result.returncode == 0
    except (OSError, subprocess.SubprocessError) as exc:
        print("Failed to run hermes sessions discard: %s" % exc)
        return False


def sessions_prune(days, yes=False):
    """Wrapper for `hermes sessions prune --older-than <days>` — deletes ended
    sessions older than N days (keeps open/pinned sessions by default)."""
    cmd = ["hermes", "sessions", "prune", "--older-than", str(days)]
    if yes:
        cmd += ["--yes"]
    print("Running: " + " ".join(cmd))
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, stdin=subprocess.DEVNULL,
        )
        if result.stdout:
            print(result.stdout.strip())
        if result.stderr:
            print(result.stderr.strip())
        return result.returncode == 0
    except (OSError, subprocess.SubprocessError) as exc:
        print("Failed to run hermes sessions prune: %s" % exc)
        return False


def health_check():
    """Read-only health snapshot: state.db size, fenced (unknown_execution)
    sessions, WhatsApp sessions with queued admissions."""
    import sqlite3
    import time

    print("-- Hermes health --")
    db_path = state_db_path()

    # state.db size
    if os.path.exists(db_path):
        size_mb = os.path.getsize(db_path) / (1024 * 1024)
        print("state.db: %.1f MB" % size_mb)
    else:
        print("state.db: not found")

    # Fenced sessions (unknown_execution admissions)
    try:
        conn = sqlite3.connect(db_path, timeout=30)
        c = conn.cursor()

        c.execute("""
            SELECT s.id, s.title, s.last_activity_description,
                   COUNT(a.seq) as unknown_count
            FROM sessions s
            JOIN session_admissions a ON s.id = a.target_session_id
            WHERE a.status = 'unknown'
            GROUP BY s.id
        """)
        fenced = c.fetchall()
        if fenced:
            print("\nFENCED SESSIONS (unknown_execution — queued input blocked):")
            for row in fenced:
                print("  id=%s title=%r activity=%s unknown_admissions=%d" % row)
        else:
            print("\nNo fenced (unknown_execution) sessions.")

        # WhatsApp sessions with queued admissions
        c.execute("""
            SELECT s.id, s.title, COUNT(a.seq) as queued_count
            FROM sessions s
            JOIN session_admissions a ON s.id = a.target_session_id
            WHERE s.chat_type = 'dm' AND s.chat_id LIKE '%@lid' AND a.status = 'queued'
            GROUP BY s.id
        """)
        wa_queued = c.fetchall()
        if wa_queued:
            print("\nWhatsApp sessions with queued admissions:")
            for row in wa_queued:
                print("  id=%s title=%r queued=%d" % row)
        else:
            print("No WhatsApp sessions with queued admissions.")

        conn.close()
    except Exception as exc:
        print("\nCould not read state.db: %s" % exc)

    return True


def human_bytes(n):
    try:
        n = float(n)
    except (TypeError, ValueError):
        return "?"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return ("%d B" % n) if unit == "B" else ("%.1f %s" % (n, unit))
        n /= 1024.0
    return "?"


def state_db_size():
    try:
        return os.path.getsize(state_db_path())
    except OSError:
        return 0


def wait_for_port_closed(port, timeout=120, host="127.0.0.1"):
    """Poll until nothing accepts connections on host:port (gateway fully down)."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not port_is_listening(port, host):
            return True
        time.sleep(1)
    return False


def run_capture_logged(cmd_parts, log_path, timeout):
    """Run a command, append its output to log_path, return (code, output)."""
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    try:
        result = subprocess.run(cmd_parts, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
        code = result.returncode
        out = ((result.stdout or "") + (result.stderr or "")).strip()
    except FileNotFoundError:
        return 127, "Error: '%s' not found." % cmd_parts[0]
    except subprocess.TimeoutExpired:
        return 124, "Error: timed out after %ss: %s" % (timeout, " ".join(cmd_parts))
    except OSError as exc:
        return 1, "Error running %s: %s" % (" ".join(cmd_parts), exc)
    try:
        with open(log_path, "a", encoding="utf-8", errors="replace") as fh:
            fh.write("\n=== %s ===\n%s\n" % (" ".join(cmd_parts), out))
    except OSError:
        pass
    return code, out


def print_tail(text, limit=40):
    lines = (text or "").splitlines()
    if len(lines) > limit:
        print("... (%d earlier lines omitted)" % (len(lines) - limit))
        lines = lines[-limit:]
    for line in lines:
        print(line)


def gateway_ancestor_pid(max_depth=8):
    """PID of a Hermes gateway process that is an ancestor of this one, else None.

    Stopping the gateway from a shell it spawned kills that shell mid-optimize,
    which can leave state.db half-rewritten. Walk the parent chain and refuse.
    """
    try:
        pid = os.getpid()
    except OSError:
        return None
    for _ in range(max_depth):
        script = (
            "$p = Get-CimInstance Win32_Process -Filter 'ProcessId=%d'; "
            "if ($p) { Write-Output ($p.ParentProcessId.ToString() + [char]124 + "
            "$p.CommandLine) }" % pid
        )
        out = _powershell(script, timeout=25)
        if not out:
            return None
        parent_s, _, cmdline = out.partition("|")
        if not parent_s.strip().isdigit():
            return None
        low = (cmdline or "").lower()
        if "hermes" in low and "gateway" in low:
            return pid
        parent = int(parent_s.strip())
        if parent <= 0:
            return None
        pid = parent
    return None


def optimize_chats_with_restart(assume_yes=False):
    """Restart the gateway around `hermes sessions optimize` (compact state.db).

    Stops the gateway, runs the non-destructive optimize (FTS merge + VACUUM),
    then starts the gateway again and verifies it answers. Deletes no messages
    or sessions; the database file is rewritten in place.
    """
    print("\n-- Restart Hermes Gateway & Optimize Chats --")
    before = state_db_size()
    print("Database : %s" % state_db_path())
    print("Size now : %s" % human_bytes(before))
    print("")
    print("WHAT THIS DOES")
    print("  1. Stops the Hermes gateway (all chats, WhatsApp/Telegram replies and")
    print("     any running agent turn pause or are interrupted).")
    print("  2. Reclaims stored turn-result receipts belonging to sessions the gateway")
    print("     already reaped (dead retry entries; no messages or sessions are deleted).")
    print("  3. Runs 'hermes sessions optimize': merges the full-text search index")
    print("     and VACUUMs state.db, so the reclaimed space actually leaves the file.")
    print("  4. Starts the gateway again and verifies the API port answers.")
    print("")
    print("WHAT IT DOES NOT DO")
    print("  - Deletes no conversations, messages, settings, memories or skills.")
    print("  - It rewrites state.db in place, so do not power off during the run.")
    print("")
    print("IMPACT / EXPECTED OUTAGE")
    print("  - Hermes is offline for the duration: typically 1-5 minutes on a 2.6 GB")
    print("    database. The desktop app may show 'disconnected' until it returns.")
    print("  - The desktop app, dashboard or a cron run holding state.db makes")
    print("    optimize refuse; close the desktop app first and retry if so.")
    print("")
    gw_pid = gateway_ancestor_pid()
    if gw_pid:
        print("\u2717 Refusing to run: this shell is a child of the Hermes gateway (PID %d)." % gw_pid)
        print("  Stopping the gateway would kill this process mid-optimize and could")
        print("  leave state.db half-rewritten.")
        print("  Run it from a separate terminal outside Hermes:  hermesm  ->  option 4")
        return False

    if not assume_yes:
        answer = input("Proceed? Type Y to continue, anything else cancels: ").strip().lower()
        if answer not in ("y", "yes"):
            print("Cancelled. Nothing was changed.")
            return True

    log_path = os.path.join(HERMES_HOME, "logs", "menu-optimize.log")
    try:
        with open(log_path, "a", encoding="utf-8", errors="replace") as fh:
            fh.write("\n=== %s optimize run (before %s) ===\n"
                     % (time.strftime("%Y-%m-%d %H:%M:%S"), human_bytes(before)))
    except OSError:
        pass

    ok = True

    print("\n-- Step 1/4: stopping the gateway --")
    if not port_is_listening(API_PORT):
        print("Gateway port %d is already free; skipping stop." % API_PORT)
    else:
        code, out = run_capture_logged(gateway_cmd_parts(["gateway", "stop"]), log_path, 180)
        print_tail(out, 15)
        if code not in (0, 1):
            print("Stop returned exit code %s (continuing to wait for the port)." % code)
        if wait_for_port_closed(API_PORT, timeout=120):
            print("[OK] Gateway stopped (port %d closed)." % API_PORT)
        else:
            print("\u2717 Port %d still open after 120s - aborting before touching state.db." % API_PORT)
            print("  Nothing was optimized. Close whatever holds the gateway and retry.")
            return False

    print("\n-- Step 2/4: optimizing chats (this can take a few minutes) --")
    try:
        n_rows, mb = reclaim_dead_admission_receipts()
        if n_rows:
            print("Reclaimed %d dead turn-result receipt(s), %.1f MB of rows." % (n_rows, mb))
        else:
            print("No dead turn-result receipts to reclaim.")
    except Exception as exc:
        print("Receipt reclaim skipped: %s" % exc)
    code, out = run_capture_logged(gateway_cmd_parts(["sessions", "optimize"]), log_path, 1800)
    print_tail(out, 40)
    if code != 0:
        ok = False
        print("\n\u2717 'hermes sessions optimize' exited with code %s." % code)
        if "hold" in out.lower() or "live writer" in out.lower():
            print("  Something else still holds state.db (desktop app, dashboard, cron).")
            print("  Close it and run this again.")

    print("\n-- Step 3/4: starting the gateway --")
    code, out = run_capture_logged(gateway_cmd_parts(["gateway", "start"]), log_path, 180)
    print_tail(out, 15)
    if code not in (0, 1):
        print("Start returned exit code %s." % code)

    print("\n-- Step 4/4: verifying --")
    if wait_for_port_listening(API_PORT, timeout=120):
        print("[OK] API server listening on http://127.0.0.1:%d" % API_PORT)
    else:
        print("\u2717 API server NOT listening on http://127.0.0.1:%d after 120s" % API_PORT)
        print("  Try: hermesm -> 'Restart Hermes Gateway (default)'")
        ok = False
    status = _capture(gateway_cmd_parts(["gateway", "status"]), timeout=60)
    if status:
        print_tail(status, 10)

    after = state_db_size()
    print("\n-- Result --")
    print("state.db: %s -> %s" % (human_bytes(before), human_bytes(after)))
    if after and before and after < before:
        print("Reclaimed: %s" % human_bytes(before - after))
    print("Log: %s" % log_path)
    print("[OK] Done." if ok else "[!] Finished with problems (see above).")
    return ok


def optimize_menu():
    optimize_chats_with_restart(assume_yes=False)
    input("\nPress Enter to return to menu...")


def venv_sync_check(repair=False):
    """Diagnose (and optionally repair) the Hermes venv vs uv.lock sync state.

    The gateway's boot check emits "install out of sync (venv: out of sync
    with uv.lock)" for the SEALED desktop-app payload (Microsoft Store build).
    That sealed tree cannot be repaired locally — it ships its own venv and
    the only fix is a vendor artifact rebuild/reinstall (upstream action).
    The dev checkout under HERMES_HOME, by contrast, is a git tree that PM
    can sync in place.

    Run from HP menu option: venv-sync [--fix]
    """
    print("\n-- Venv / uv.lock sync check --")
    root = os.path.join(HERMES_HOME, "hermes-agent")
    sealed_payload = None
    # Try to locate the sealed payload the gateway actually runs from.
    try:
        import re as _re
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | "
             "Where-Object { $_.CommandLine -match 'gateway' } | "
             "Select-Object -First 1 -ExpandProperty CommandLine"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30).stdout
        m = _re.search(r"([A-Za-z]:\\Program Files\\WindowsApps\\.*?hermes-agent)", out)
        if m:
            sealed_payload = m.group(1)
    except Exception:
        pass

    # Ensure the hermes-agent checkout is on sys.path so hermes_cli imports resolve.
    _load_pm_modules()
    from hermes_cli.venv_sync import sync
    results = []
    try:
        results.append(("dev checkout", sync(root, check=True)))
    except Exception as e:
        results.append(("dev checkout", {"state": "error", "detail": str(e)}))
    if sealed_payload:
        try:
            results.append(("sealed Store payload", sync(sealed_payload, check=True)))
        except Exception as e:
            results.append(("sealed Store payload", {"state": "error", "detail": str(e)}))

    need_fix = False
    for label, r in results:
        state = r.get("state")
        print("  %-20s : %s" % (label, state))
        if r.get("detail"):
            print("      detail: %s" % r["detail"])
        if state in ("would-sync", "failed") or (state == "out-of-sync"):
            need_fix = True

    if need_fix and repair:
        print("\nAttempting in-place sync on the dev checkout...")
        try:
            r = sync(root, check=False)
            print("  result:", r)
            return r.get("ok", False)
        except Exception as e:
            print("  sync error: %s" % e)
            return False
    if need_fix:
        print("\nThe dev checkout is out of sync — run `hermesm venv-sync --fix` to repair it.")
        print("The sealed Store payload cannot be repaired locally; a vendor artifact rebuild (app update/reinstall) is required.")
    return not need_fix


DOCTOR_TIMEOUT = 900
PM_DOCTOR_TIMEOUT = 600
PURGE_SOURCES = ("cron", "subagent", "kanban")


def _config_model_retention():
    """Return (model.default, model.provider, sessions.retention_days)."""
    model = provider = retention = None
    try:
        lines = open(os.path.join(HERMES_HOME, "config.yaml"),
                     encoding="utf-8", errors="replace").read().splitlines()
    except OSError:
        return model, provider, retention
    section = ""
    for raw in lines:
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if not raw[:1].isspace():
            section = raw.split(":", 1)[0].strip()
            continue
        key, _, val = raw.strip().partition(":")
        val = val.split("#", 1)[0].strip().strip('"').strip("'")
        if section == "model":
            if key == "default":
                model = val
            elif key == "provider":
                provider = val
        elif section == "sessions" and key == "retention_days":
            retention = val
    return model, provider, retention


def _run_capture(cmd_parts, timeout=180):
    """Return (returncode, combined output)."""
    try:
        result = subprocess.run(cmd_parts, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    except FileNotFoundError:
        return 127, "Error: %r not found." % (cmd_parts[0],)
    except subprocess.TimeoutExpired:
        return 124, "Error: timed out after %ss." % timeout
    return result.returncode, ((result.stdout or "") + (result.stderr or "")).strip()


def show_provider_status():
    print("\n-- Provider / model / auth status --")
    model, provider, retention = _config_model_retention()
    print("  config model.default   : %s" % (model or "(unset)"))
    print("  config model.provider  : %s" % (provider or "(unset)"))
    print("  sessions.retention_days: %s" % (retention or "(unset)"))
    print("  state.db size          : %s" % human_bytes(state_db_size()))
    rc, out = _run_capture(["hermes", "auth", "list"], timeout=120)
    print("\n-- hermes auth list --")
    print(out or "(no output)")
    print("\nNote: x_search prefers an explicit XAI_API_KEY over a SuperGrok OAuth")
    print("credential. A key that is out of credits makes the tool return zero")
    print("results with no error -- remove it with: hermes auth remove xai <id>")
    return rc == 0


def run_doctor():
    print("\n-- Hermes doctor --")
    print("  Takes 4-6 minutes: probes state.db write-health (only while state.db is")
    print("  under 1 GB), runs npm audits and 8 provider connectivity checks. Output")
    print("  is buffered until it finishes, so a quiet screen is expected.")
    print("  Launching: hermes doctor")
    rc, out = _run_capture(["hermes", "doctor"], timeout=DOCTOR_TIMEOUT)
    print(out or "(no output)")
    if "Found " in out:
        print("\n[!] Doctor reported issue(s) -- see the 'Found N issue(s)' block above.")
    elif rc == 0:
        print("\n[OK] Doctor finished.")
    return rc == 0


def run_pm_doctor(repair=False):
    """Check the PM tool store against the lockfile (re-hashes every entry).

    Read-only unless repair=True, and ``--repair`` only evicts corrupt uv
    cache entries -- installed tools are never deleted or replaced here.
    A 'realized bytes do not match recorded digest' line means a tool's
    files changed after install (Git for Windows regenerates etc/hosts and
    etc/mtab at runtime); reinstall with `hermes pm install <name>`.
    """
    print("\n-- Hermes PM doctor --")
    print("  Re-hashes every installed PM tool entry against its recorded")
    print("  digest. Read-only: finds drift, removes nothing.")
    if repair:
        print("  --repair: also evicts corrupt uv cache entries (re-fetched on use).")
    print("  Takes 10-60 seconds; output is shown when it finishes.")
    cmd = ["hermes", "pm", "doctor"]
    if repair:
        cmd.append("--repair")
    print("  Launching: " + " ".join(cmd))
    rc, out = _run_capture(cmd, timeout=PM_DOCTOR_TIMEOUT)
    print(out or "(no output)")
    lines = out.splitlines()
    fails = [ln for ln in lines if "✗" in ln]
    warns = [ln for ln in lines if ln.lstrip().startswith("?") and "not installed" not in ln]
    if fails:
        print("\n[!] PM doctor reported %d failure(s):" % len(fails))
        for ln in fails:
            print("    " + ln.strip())
    if warns:
        print("\n[!] PM doctor reported %d warning(s):" % len(warns))
        for ln in warns:
            print("    " + ln.strip())
    if rc == 0 and not fails:
        print("\n[OK] PM doctor finished -- every installed tool matches its recorded digest.")
    return rc == 0


def pm_doctor_menu():
    _menu_action(lambda: run_pm_doctor(repair=False))


def purge_generated_sessions(assume_yes=False):
    """Delete cron/subagent/kanban sessions older than 1 day, archived included.

    These are never resumable chats, and sessions.auto_prune cannot reach the
    archived rows where state.db growth actually accumulates. Chat sources
    (local/gui/whatsapp/cli/tui) are never touched, so compression checkpoints
    and resume keep working.
    """
    print("\n-- Purge generated sessions (cron / subagent / kanban) --")
    model, provider, retention = _config_model_retention()
    before = state_db_size()
    print("  state.db now      : %s" % human_bytes(before))
    print("  retention_days    : %s  (auto_prune skips archived rows)" % (retention or "(unset)"))
    print("  Deletes           : cron, subagent, kanban sessions older than 1 day,")
    print("                      including archived ones.")
    print("  Keeps             : every chat source (local, gui, whatsapp, cli, tui).")
    print("  Disk is not reclaimed until a VACUUM runs -- use")
    print("  'Restart Hermes Gateway & Optimize Chats', or restart the app.")
    plan, totals = [], 0
    for src in PURGE_SOURCES:
        rc, out = _run_capture(["hermes", "sessions", "prune", "--older-than", "1",
                                "--source", src, "--include-archived", "--dry-run"],
                               timeout=240)
        lines = out.splitlines()
        line = next((l for l in lines if "session(s) match" in l or "No session" in l),
                    lines[0] if lines else "")
        plan.append((src, line))
        m = re.search(r"(\d+) session\(s\) match", line)
        if m:
            totals += int(m.group(1))
    for src, line in plan:
        print("  %-9s %s" % (src + ":", line or "(no output)"))
    print("  total matched     : %d session(s)" % totals)
    if not totals:
        print("[OK] Nothing to purge.")
        return True
    if not assume_yes:
        try:
            answer = input("\nProceed with the purge? [y/N] ").strip().lower()
        except EOFError:
            answer = ""
        if answer not in ("y", "yes"):
            print("Cancelled -- nothing deleted.")
            return True
    failed = 0
    for src in PURGE_SOURCES:
        rc, out = _run_capture(["hermes", "sessions", "prune", "--older-than", "1",
                                "--source", src, "--include-archived", "--yes"], timeout=900)
        line = next((l for l in out.splitlines() if "Pruned" in l or "No session" in l), "")
        print("  %-9s %s" % (src + ":", line or "(no output)"))
        if rc not in (0, 1):
            failed += 1
    after = state_db_size()
    print("\n  state.db before/after: %s -> %s" % (human_bytes(before), human_bytes(after)))
    if after >= before:
        print("  (unchanged on disk -- expected: pages are freed; the file shrinks on VACUUM)")
    print("[OK] Purge finished." if not failed else "[!] %d source(s) reported errors." % failed)
    return failed == 0


def gateway_status():
    """Gateway status, plus the Scheduled Task's real last-run state."""
    print("\n-- Gateway status --")
    print("Launching: hermes gateway status")
    rc, out = _run_capture(["hermes", "gateway", "status"], timeout=120)
    print(out or "(no output)")
    task_out = _capture(["schtasks", "/query", "/tn", "Hermes_Gateway", "/fo", "list", "/v"], timeout=60)
    last, ran = "", ""
    for line in task_out.splitlines():
        if "Last Result" in line:
            last = line.strip()
        elif "Last Run Time" in line:
            ran = line.split(":", 1)[1].strip()
    if last:
        print("\n  Scheduled Task: %s   (last run: %s)" % (last, ran or "?"))
        if "267011" in last:
            print("  [!] 267011 = SCHED_S_TASK_HAS_NOT_RUN -- the task is registered but has")
            print("      never fired. Whatever gateway is running now was started another way,")
            print("      so 'task exists' is not the same as 'task supervises the gateway'.")
    return rc == 0


def _menu_action(action):
    try:
        action()
    except KeyboardInterrupt:
        print("\nCancelled.")
    input("\nPress Enter to return to menu...")


# ---------- model swap for recent conversations (works while the gateway is stopped) ----------

MODEL_SWAP_BACKUP_DIR = os.path.join(HERMES_HOME, "logs")
# Slugs the live model picker shows for hermes's own providers (no "custom:" prefix).
# A provider declared in config.yaml under one of these is an endpoint override for a
# built-in, not a new custom endpoint (e.g. `nvidia:` + an alias using custom:nvidia).
_BUILTIN_PROVIDERS = {
    "nous", "openrouter", "kilocode", "ollama-cloud", "nvidia", "zai", "kimi-coding",
    "deepseek", "xai", "anthropic", "openai", "gemini", "google", "groq", "mistral",
    "ollama", "freellmapi", "pollinations", "g4f", "axforge", "tokenharbor", "gonkabroker",
}


def _routing_db():
    import sqlite3
    conn = sqlite3.connect(state_db_path(), timeout=30)
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


def _load_model_catalog():
    """(default_model, default_provider, [(provider_ref, model, base_url)]) from config.yaml.

    Manual parse (no ruamel in the menu's interpreter): `providers:` entries become
    custom:<name> unless the name is a built-in, and model.default is listed first.
    """
    default_model = default_provider = None
    entries, seen = [], set()

    def add(provider, model, base_url=""):
        if not model:
            return
        if (provider, model) in seen:
            if base_url:
                for i, (p, m, b) in enumerate(entries):
                    if (p, m) == (provider, model) and not b:
                        entries[i] = (p, m, base_url)
            return
        seen.add((provider, model))
        entries.append((provider, model, base_url))

    try:
        text = open(os.path.join(HERMES_HOME, "config.yaml"),
                    encoding="utf-8", errors="replace").read()
        lines = text.splitlines()
    except OSError:
        return default_model, default_provider, entries

    def provider_ref(name):
        """How hermes refers to a declared provider. A confirmed built-in slug stays bare;
        anything else is 'custom:<name>' when the config says so, or by default."""
        if name in _BUILTIN_PROVIDERS:
            return name
        if re.search(r"custom:%s\b" % re.escape(name), text):
            return "custom:" + name
        if re.search(r"provider:\s*[\"']?%s[\"']?\s*$" % re.escape(name), text, re.M):
            return name
        return "custom:" + name
    section = ""
    prov = None
    prov_base = ""
    prov_models = []
    in_models = False

    def flush():
        nonlocal prov, prov_base, prov_models
        if prov:
            ref = provider_ref(prov)
            for m in prov_models:
                add(ref, m, prov_base)
        prov, prov_base, prov_models = None, "", []

    for raw in lines:
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip())
        if indent == 0:
            flush()
            section = raw.split(":", 1)[0].strip()
            continue
        key, _, val = raw.strip().partition(":")
        val = val.split(" #", 1)[0].strip().strip('"').strip("'")
        if section == "model":
            if indent == 2 and key == "default":
                default_model = val
            elif indent == 2 and key == "provider":
                default_provider = val
        elif section == "providers":
            if indent == 2:
                flush()
                prov = key
                in_models = False
            elif prov:
                if indent == 4:
                    in_models = key == "models"
                    if key in ("api", "base_url") and val and not prov_base:
                        prov_base = val
                    elif key in ("model", "default_model") and val:
                        prov_models.append(val)
                elif in_models and indent >= 6:
                    name = re.match(r"^(.*?):\s*(\{.*\}|)$", raw.strip())
                    prov_models.append(name.group(1).strip() if name else key)
    flush()
    if default_model:
        # Reuse a declared entry for the same model so the default is not listed twice.
        prod = default_provider or ""
        match = next(((p, b) for p, m, b in entries
                      if m == default_model and p.split(":", 1)[-1] == prod.split(":", 1)[-1]), None)
        if match:
            add(match[0], default_model, match[1])
        else:
            add(prod, default_model)
    return default_model, default_provider, entries


def _recent_sessions(limit=25):
    """Recent active sessions with their routing keys and persisted model overrides."""
    rows = []
    if not os.path.exists(state_db_path()):
        return rows
    import sqlite3
    conn = _routing_db()
    try:
        sessions = conn.execute(
            "SELECT id, title, display_name, source, model, started_at, last_activity_at "
            "FROM sessions WHERE ended_at IS NULL ORDER BY last_activity_at DESC LIMIT ?",
            (limit,)).fetchall()
        routing = {}
        try:
            for key, entry_json in conn.execute("SELECT session_key, entry_json FROM gateway_routing"):
                try:
                    entry = json.loads(entry_json)
                except (ValueError, TypeError, RecursionError):
                    continue
                if not isinstance(entry, dict):
                    continue
                sid = entry.get("session_id")
                if not sid:
                    continue
                ov = entry.get("model_override") or {}
                routing.setdefault(sid, []).append(
                    (key, ov.get("model") or "", ov.get("provider") or "", ov.get("base_url") or ""))
        except sqlite3.Error:
            pass
        for sid, title, dname, source, model, started, last in sessions:
            rows.append({"id": sid, "title": title or dname or "", "source": source or "",
                         "model": model or "", "last": last or started or 0,
                         "routes": routing.get(sid, [])})
    finally:
        conn.close()
    return rows


def _fmt_ts(ts):
    try:
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(float(ts)))
    except (TypeError, ValueError, OSError):
        return "?"


def _print_recent_sessions(rows):
    print("\n-- Recent conversations (from the routing index) --")
    print("  #   session                          platform      model                    override               last activity")
    for i, r in enumerate(rows, start=1):
        ov = r["routes"][0][1] if r["routes"] else ""
        print("  %-3d %-32s %-13s %-24s %-22s %s" % (
            i, r["id"][:32], r["source"][:13] or "-", (r["model"] or "-")[:24],
            (ov or "(none)")[:22], _fmt_ts(r["last"])))
    if not rows:
        print("  (no active sessions)")
    print("  (a '->' entry is set by /model; it survives restarts and beats config.yaml)")


def _gui_available():
    if os.name != "nt":
        return False
    return bool(_which_powershell())


def _which_powershell():
    import shutil
    return shutil.which("powershell") or shutil.which("pwsh")


def _gui_pick(title, items, columns):
    """Pick rows in a real Windows PowerShell grid window; None when unavailable/cancelled."""
    if not _gui_available() or not items:
        return None
    import tempfile
    ps = _which_powershell()
    tmp_in = os.path.join(tempfile.gettempdir(), "hermesm-gui-in-%d.json" % os.getpid())
    tmp_out = os.path.join(tempfile.gettempdir(), "hermesm-gui-out-%d.json" % os.getpid())
    try:
        with open(tmp_in, "w", encoding="utf-8-sig") as fh:
            json.dump(items, fh)
        sel = ",".join(columns)
        # -OutputMode already returns the picks; adding -PassThru is an ambiguous
        # parameter set ("Parameter set cannot be resolved"), which aborted the grid.
        script = (
            "$ErrorActionPreference='Stop';"
            "$rows = Get-Content -Raw '%s' | ConvertFrom-Json;"
            "$picked = $rows | Select-Object %s | Out-GridView -Title '%s' -OutputMode Multiple;"
            "@($picked) | ConvertTo-Json -Depth 3 | Set-Content -Encoding UTF8 '%s'"
            % (tmp_in, sel, title.replace("'", "''"), tmp_out))
        subprocess.run([ps, "-NoProfile", "-STA", "-Command", script], timeout=600)
        if not os.path.exists(tmp_out):
            return None
        with open(tmp_out, encoding="utf-8-sig") as fh:
            data = json.load(fh)
        return [d for d in (data if isinstance(data, list) else [data]) if d]
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    finally:
        for p in (tmp_in, tmp_out):
            try:
                os.remove(p)
            except OSError:
                pass


def _resolve_model_choice(choice, catalog, default_provider):
    """(provider, model, base_url) for a catalog number, 'provider/model', or a bare model name."""
    choice = (choice or "").strip()
    if not choice:
        return None
    if choice.isdigit():
        idx = int(choice) - 1
        return catalog[idx] if 0 <= idx < len(catalog) else None
    if "/" in choice:
        prov_text, model = choice.split("/", 1)
        for p, m, base in catalog:
            if m == model and (p == prov_text or p.split(":", 1)[-1] == prov_text):
                return p, m, base
    for p, m, base in catalog:  # exact model id, current provider preferred
        if m == choice and (not default_provider or p == default_provider):
            return p, m, base
    for p, m, base in catalog:
        if m == choice:
            return p, m, base
    return None


def _stop_gateway_for_swap(assume_yes=False, confirm=None):
    """The gateway rewrites the routing index, so it must be down for a swap to stick.

    *confirm* is a callable(prompt) -> bool used instead of input() by the GUI hub."""
    if not port_is_listening(API_PORT):
        return True
    print("\n[!] The Hermes gateway is running on %d and rewrites the routing index." % API_PORT)
    print("    A swap written under it would be overwritten.")
    if not assume_yes:
        prompt = "Stop the Hermes gateway on %d now and continue?" % API_PORT
        if confirm is not None:
            ans = "yes" if confirm(prompt) else ""
        else:
            try:
                ans = input("    Stop the gateway now and continue? [y/N] ").strip().lower()
            except EOFError:
                ans = ""
        if ans not in ("y", "yes"):
            print("Cancelled -- nothing changed.")
            return False
    rc, out = _run_capture(["hermes", "gateway", "stop"], timeout=180)
    print((out or "").strip()[-500:])
    if rc != 0:
        # `hermes gateway stop` refuses (exit 1) while live work would be interrupted;
        # a swap written then would be overwritten by the still-running gateway.
        print("[X] Gateway stop returned exit code %s; nothing changed." % rc)
        return False
    ok = wait_for_port_closed(API_PORT, timeout=90)
    print("[OK] Gateway stopped." if ok else "[X] Gateway still listening on %d." % API_PORT)
    return ok


def _apply_model_swap(session_ids, model, provider, base_url, assume_yes=False, dry_run=False, confirm=None):
    """Set model_override on every gateway_routing row naming *session_ids*."""
    override = {k: v for k, v in (("model", model), ("provider", provider), ("base_url", base_url)) if v}
    conn = _routing_db()
    try:
        plan = []
        # gateway_routing's primary key is (scope, session_key): the same key can exist in
        # several scopes, so every read/update must carry the scope.
        for scope, key, entry_json, updated in conn.execute(
                "SELECT scope, session_key, entry_json, updated_at FROM gateway_routing"):
            try:
                entry = json.loads(entry_json)
            except (ValueError, TypeError, RecursionError):
                continue
            if not isinstance(entry, dict):
                continue
            if entry.get("session_id") in session_ids:
                over = entry.get("model_override")
                old = (over.get("model") if isinstance(over, dict) else "") or ""
                plan.append((scope, key, entry, updated, old))
        if not plan:
            print("\n[!] No routing entry names the selected session(s).")
            print("    (A session with no gateway route has no persisted /model override to set;")
            print("     it will use config.yaml's model.default when resumed.)")
            return False
        print("\n-- Planned swaps --")
        print("  override: %s" % ", ".join("%s=%s" % kv for kv in override.items()))
        for scope, key, _entry, _updated, old in plan:
            print("  %s%s  %s -> %s" % ((scope + " " if scope else "(default) "), key, old or "(default)", model))
        if dry_run:
            print("\n(dry run: nothing written)")
            return True
        if not assume_yes:
            prompt = "Apply the model override to %d routing entr%s?" % (
                len(plan), "y" if len(plan) == 1 else "ies")
            if confirm is not None:
                ans = "yes" if confirm(prompt) else ""
            else:
                try:
                    ans = input("\nApply to %d routing entr%s? [y/N] " % (
                        len(plan), "y" if len(plan) == 1 else "ies")).strip().lower()
                except EOFError:
                    ans = ""
            if ans not in ("y", "yes"):
                print("Cancelled -- nothing changed.")
                return False
        os.makedirs(MODEL_SWAP_BACKUP_DIR, exist_ok=True)
        backup = os.path.join(MODEL_SWAP_BACKUP_DIR, "model-swap-backup-%s.json" % time.strftime("%Y%m%dT%H%M%S"))
        # One record per (scope, session_key) row: a dict keyed by session_key alone
        # collapsed duplicate keys across scopes and restored the wrong payload.
        with open(backup, "w", encoding="utf-8") as fh:
            json.dump([{"scope": scope, "session_key": key, "entry": entry}
                       for scope, key, entry, _u, _o in plan], fh, indent=2)
        print("  Backup of the old rows: %s" % backup)
        now = time.time()
        for scope, key, entry, _updated, _old in plan:
            entry["model_override"] = dict(override)
            conn.execute("UPDATE gateway_routing SET entry_json=?, updated_at=? WHERE scope=? AND session_key=?",
                         (json.dumps(entry, separators=(",", ":")), now, scope, key))
        conn.commit()
        print("[OK] %d routing entr%s updated (state.db is the primary index; sessions.json is a"
              " legacy mirror the gateway rewrites)." % (len(plan), "y" if len(plan) == 1 else "ies"))
        print("     Undo with: hermesm swap-model --restore \"%s\"" % backup)
        return True
    finally:
        conn.close()


def _model_swap_backup_records(saved):
    """[{scope, session_key, entry}] from a backup, accepting the old dict format too."""
    records = []
    if isinstance(saved, list):
        for item in saved:
            if (isinstance(item, dict) and isinstance(item.get("entry"), dict)
                    and isinstance(item.get("session_key"), str)):
                records.append({"scope": str(item.get("scope") or ""),
                                "session_key": item["session_key"], "entry": item["entry"]})
    elif isinstance(saved, dict):
        # Legacy format: {session_key: entry} written before the scope fix.
        for key, entry in saved.items():
            if isinstance(entry, dict):
                records.append({"scope": "", "session_key": key, "entry": entry})
    return records


def _restore_model_swap(backup_path, confirm=None, assume_yes=False):
    if not os.path.exists(backup_path):
        print("[X] Backup not found: %s" % backup_path)
        return False
    try:
        with open(backup_path, encoding="utf-8") as fh:
            saved = json.load(fh)
    except (ValueError, OSError) as exc:
        print("[X] Backup is unreadable: %s" % exc)
        return False
    records = _model_swap_backup_records(saved)
    if not records:
        print("[X] Backup is empty or malformed (no {session_key, entry} records).")
        return False
    was_running = port_is_listening(API_PORT)
    if not _stop_gateway_for_swap(assume_yes=assume_yes, confirm=confirm):
        return False
    conn = _routing_db()
    try:
        n = 0
        for rec in records:
            conn.execute("UPDATE gateway_routing SET entry_json=?, updated_at=? WHERE scope=? AND session_key=?",
                         (json.dumps(rec["entry"], separators=(",", ":")), time.time(),
                          rec["scope"], rec["session_key"]))
            n += 1
        conn.commit()
        print("[OK] Restored %d routing entr%s from %s" % (n, "y" if n == 1 else "ies", backup_path))
    finally:
        conn.close()
    if was_running:
        _offer_gateway_restart(confirm=confirm)
    return True


def _offer_gateway_restart(confirm=None):
    if port_is_listening(API_PORT):
        return
    if confirm is not None:
        ans = "y" if confirm("Start the Hermes gateway again now?") else "n"
    else:
        try:
            ans = input("\nStart the gateway again now? [Y/n] ").strip().lower()
        except EOFError:
            ans = ""
    if ans in ("", "y", "yes"):
        rc, out = run_gateway_detached(gateway_cmd_parts(["gateway", "start"]),
                                      os.path.join(HERMES_HOME, "logs", "menu-gateway.log"), timeout=120)
        if wait_for_port_listening(API_PORT, timeout=60):
            print("[OK] Gateway listening again on %d." % API_PORT)
        else:
            print("[!] Gateway not listening yet -- check %s" % os.path.join(HERMES_HOME, "logs", "menu-gateway.log"))


def run_model_swap(list_only=False, dry_run=False, model=None, session_ids=None,
                   assume_yes=False, restore=None, gui=None, confirm=None):
    """Swap the persisted model of recent conversations; works with the gateway stopped.

    Writes the same model_override the gateway's /model writes (model/provider/base_url
    in gateway_routing), so a resume picks it up after a restart.
    """
    if restore:
        return _restore_model_swap(restore, confirm=confirm, assume_yes=assume_yes)
    interactive = confirm is None
    rows = _recent_sessions()
    _print_recent_sessions(rows)
    if list_only:
        return True
    if not rows:
        return False

    # --- pick sessions ---
    if session_ids:
        by_id = {r["id"]: r for r in rows}
        picked = [by_id[s] for s in session_ids if s in by_id]
        missing = [s for s in session_ids if s not in by_id]
        for s in missing:
            print("[!] Not in the recent list: %s" % s)
        if not picked:
            return False
    else:
        picked = None
        # The grid needs no terminal (the hub runs with stdin on DEVNULL), so try it
        # before requiring a tty for the console prompt.
        use_gui = gui if gui is not None else _gui_available()
        if use_gui:
            items = [{"n": i, "session": r["id"], "platform": r["source"],
                      "model": r["model"], "override": r["routes"][0][1] if r["routes"] else "",
                      "last": _fmt_ts(r["last"])} for i, r in enumerate(rows, start=1)]
            picked_items = _gui_pick("Pick conversation(s) to re-model", items,
                                     ["n", "session", "platform", "model", "override", "last"])
            if picked_items:
                picked = [rows[int(it["n"]) - 1] for it in picked_items if str(it.get("n", "")).isdigit()]
        if picked is None and not (interactive and sys.stdin.isatty()):
            print("\n[!] No --sessions given and no picker available (stdin is not a terminal).")
            return False
        if picked is None and interactive:
            try:
                raw = input("\nSessions to change (numbers, comma separated; Enter = 1) : ").strip()
            except EOFError:
                return False
            raw = raw or "1"
            picked = []
            for part in raw.split(","):
                part = part.strip()
                if part.isdigit() and 1 <= int(part) <= len(rows):
                    picked.append(rows[int(part) - 1])
        if not picked:
            print("Nothing selected.")
            return False

    # --- pick model ---
    default_model, default_provider, catalog = _load_model_catalog()
    chosen = None
    if model:
        chosen = _resolve_model_choice(model, catalog, default_provider)
        if chosen is None:
            base = next((b for p, _m, b in catalog if p == default_provider and b), "")
            chosen = (default_provider or "", model, base)
    else:
        print("\n-- Available models (config.yaml providers) --")
        for i, (p, m, _b) in enumerate(catalog, start=1):
            print("  %-4d %-28s %s" % (i, p, m))
        if not catalog:
            print("  (none parsed from config.yaml -- type provider/model)")
        print("  Tip: type a number, 'provider/model', or any model id.")
        use_gui = (gui if gui is not None else _gui_available()) and catalog
        if use_gui:
            items = [{"n": i, "provider": p, "model": m} for i, (p, m, _b) in enumerate(catalog, start=1)]
            picked_items = _gui_pick("Pick the new model", items, ["n", "provider", "model"])
            if picked_items:
                it = picked_items[0]
                if str(it.get("n", "")).isdigit():
                    chosen = catalog[int(it["n"]) - 1]
        if chosen is None and interactive:
            try:
                raw = input("\nNew model (number or provider/model) : ").strip()
            except EOFError:
                return False
            chosen = _resolve_model_choice(raw, catalog, default_provider)
            if chosen is None and raw:
                print("[!] Not in the catalog -- using provider '%s' and its configured base_url."
                      % (default_provider or "(unset)"))
                base = next((b for p, _m, b in catalog if p == default_provider and b), "")
                chosen = (default_provider or "", raw, base)
        if chosen is None:
            print("No model chosen.")
            return False

    provider, model_id, base_url = chosen
    was_running = port_is_listening(API_PORT)
    if not _stop_gateway_for_swap(assume_yes=assume_yes, confirm=confirm):
        return False
    ok = _apply_model_swap({r["id"] for r in picked}, model_id, provider, base_url,
                           assume_yes=assume_yes, dry_run=dry_run, confirm=confirm)
    if ok and was_running and not dry_run:
        _offer_gateway_restart(confirm=confirm)
    return ok


def model_swap_menu():
    _menu_action(lambda: run_model_swap())


# ---------- command hub (GUI): every hermesm command in one window, live output ----------

def _hub_entry(label, mode, argv, hint="", args=None, arg_hint=""):
    """One hub command. mode: 'capture' (stream output inline), 'console' (real window
    for interactive prompts), 'swap' (in-process model swap with grid pickers). args:
    None, 'raw' (typed text appended) or 'file' (path picker, appended as --restore)."""
    return {"label": label, "mode": mode, "argv": list(argv), "hint": hint,
            "args": args, "arg_hint": arg_hint}


def _hub_sections():
    return [
        ("Model swap", [
            _hub_entry("Swap model (grid pickers)", "swap", ["swap-model"],
                       "Lists recent conversations, picks in Windows grid windows, then asks before writing."),
            _hub_entry("List recent conversations + overrides", "capture", ["swap-model", "--list", "--no-gui"],
                       "Read-only listing of recent sessions and their persisted model override."),
            # Console, not capture: restoring may have to stop the gateway, which asks y/N.
            _hub_entry("Undo a swap (restore backup)", "console", ["swap-model"],
                       "Restores the routing rows saved in a logs/model-swap-backup-*.json file.",
                       args="file", arg_hint="backup json"),
            _hub_entry("Swap model (console picker)", "console", ["swap-model", "--no-gui"],
                       "The console picker in its own window (interactive prompts)."),
        ]),
        ("Gateway & desktop", [
            _hub_entry("Run Hermes Dashboard", "console", ["dashboard"]),
            _hub_entry("Restart Hermes Gateway (default)", "console", ["gateway", "restart"]),
            _hub_entry("Restart Hermes Gateway (FORCE: kill all, interrupt sessions)", "console",
                       ["gateway", "restart", "--force", "-y"]),
            _hub_entry("Restart Hermes Gateway & Optimize Chats", "console", ["optimize", "-y"]),
            _hub_entry("Restart Hermes Desktop App", "console", ["desktop-restart"]),
            _hub_entry("Gateway status", "capture", ["gateway-status"]),
            _hub_entry("HERMES - web server (let others talk) 127.0.0.1:8642", "console", ["web-server"]),
        ]),
        ("Diagnostics", [
            _hub_entry("Run hermes doctor (4-6 min)", "capture", ["doctor"]),
            _hub_entry("Run hermes pm doctor (PM tool digests)", "capture", ["pm-doctor"]),
            _hub_entry("Update doctor (stuck/owed update)", "capture", ["update-doctor"]),
            _hub_entry("Stall report (why is a chat stuck)", "capture", ["stalls"]),
            _hub_entry("Health snapshot (state.db, locks, logs)", "capture", ["health"]),
            _hub_entry("Provider / model / auth status", "capture", ["status"]),
            _hub_entry("Disk report (HERMES_HOME size, ~90s)", "capture", ["disk"]),
        ]),
        ("Free models", [
            _hub_entry("Free models: list (OpenCode + KiloCode /models)", "capture", ["free-models", "list", "all"],
                       "Free model ids from each provider's /models endpoint (no completions)."),
            _hub_entry("Free models: probe all (10 s cooldown)", "capture", ["free-models", "probe", "all"],
                       "Calls each free model with a tiny prompt; shows AVAILABLE / EXHAUSTED / RATE_LIMITED."),
            _hub_entry("Free models: find first working (10 s cooldown)", "capture", ["free-models", "find", "all"],
                       "Calls free models one by one and stops at the first confirmed working one."),
            _hub_entry("OpenCode free models: probe each", "capture", ["free-models", "probe", "opencode"]),
            _hub_entry("KiloCode free models: probe each", "capture", ["free-models", "probe", "kilocode"]),
        ]),
        ("Local AI", [
            _hub_entry("Local AI status (Windows + Linux: ports, models, busy, last seen)", "capture", ["ai"],
                       "Local model servers on this machine and on gx10, what each serves and whether it is busy."),
            _hub_entry("Local AI status (this machine only)", "capture", ["ai", "--no-remote"],
                       "Skips the remote hosts, faster when gx10 is unreachable."),
            _hub_entry("Local AI status as JSON", "capture", ["ai", "--json"],
                       "Structured output for scripts."),
            _hub_entry("Model-lock reference (gx10 lease: storage, commands, endpoints, live status)", "capture", ["model-lock", "reference"],
                       "Where the local-model reservation lives and who holds which model right now."),
        ]),
        ("FreezeWatch", [
            _hub_entry("FreezeWatch status", "capture", ["freeze", "status"],
                       "Perf collector (PDH) + snapshot task state."),
            _hub_entry("FreezeWatch start", "capture", ["freeze", "start"]),
            _hub_entry("FreezeWatch stop", "capture", ["freeze", "stop"]),
        ]),
        ("COMS (agent bus)", [
            _hub_entry("COMS dashboard (web UI on 127.0.0.1:8787)", "console", ["coms", "web"],
                       "Opens the bus dashboard in its own console window (Ctrl+C stops it)."),
            _hub_entry("COMS summary (retained topics)", "capture", ["coms-check"]),
            _hub_entry("COMS status (roster, notes, inbox)", "capture", ["coms"]),
        ]),
        ("Sessions & maintenance", [
            _hub_entry("Purge generated sessions (cron/subagent/kanban)", "console", ["purge"]),
            _hub_entry("Maintenance dry run (what would be archived)", "capture", ["maintenance", "--dry-run"]),
            _hub_entry("Maintenance (archive old machine sessions)", "console", ["maintenance"]),
            _hub_entry("Sessions discard (clear unknown_execution fence)", "console", ["sessions", "discard"],
                       "Appends what you type, e.g. 20261210_162320_9b357b0e --yes", args="raw",
                       arg_hint="<session> [--admission <id>] [--yes]"),
            _hub_entry("Sessions prune (delete ended sessions older than N days)", "console",
                       ["sessions", "prune"], "Appends what you type, e.g. 30 --yes", args="raw",
                       arg_hint="<days> [--yes]"),
        ]),
        ("Services & tools", [
            _hub_entry("Fix WhatsApp bridge (npm install errors)", "console", ["fix-whatsapp"]),
            _hub_entry("Diagnose WhatsApp bridge", "capture", ["whatsapp", "diagnose"]),
            _hub_entry("Check venv vs uv.lock sync", "capture", ["venv-sync"]),
            _hub_entry("pi model health", "capture", ["pi-models"]),
        ]),
        ("Miscellaneous tools", [
            _hub_entry("WSL - check if running and shut down (frees memory)", "console", ["wsl"]),
            _hub_entry("OpenHands server management (launch/stop/restart/status)", "console", ["openhands"]),
            _hub_entry("Patch local mini-swe-agent (lone-surrogate crash, issue #1116)", "console", ["patch-mini"]),
            _hub_entry("Trading competition dashboard (OMS-1 feed / server / status)", "console", ["trading"]),
        ]),
    ]


class _HubWriter:
    """File-like stdout replacement that feeds the hub's output queue."""

    def __init__(self, queue_):
        self.queue = queue_

    def write(self, text):
        if text:
            self.queue.put(("out", text))
        return len(text)

    def flush(self):
        pass


class _HubApp:
    """tkinter hub: command tree on the left, live console on the right."""

    def __init__(self, root):
        import queue as _queue
        import tkinter as tk
        from tkinter import messagebox, ttk
        self.tk = tk
        self.messagebox = messagebox
        self.root = root
        self.queue = _queue.Queue()
        self.by_item = {}
        self.selected = None
        self.proc = None
        self.worker = None
        self.confirm_event = None
        self.confirm_answer = False
        root.title("Hermes Menu Hub")
        root.geometry("1180x760")
        root.minsize(900, 560)

        paned = ttk.PanedWindow(root, orient="horizontal")
        paned.pack(fill="both", expand=True, padx=6, pady=(6, 0))
        left = ttk.Frame(paned)
        right = ttk.Frame(paned)
        paned.add(left, weight=1)
        paned.add(right, weight=3)

        ttk.Label(left, text="Commands", font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=4)
        tree_frame = ttk.Frame(left)
        tree_frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(tree_frame, show="tree", selectmode="browse")
        tree_scroll = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=tree_scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        tree_scroll.pack(side="right", fill="y")
        self.tree.tag_configure("section", font=("Segoe UI", 9, "bold"))
        for section, entries in _hub_sections():
            parent = self.tree.insert("", "end", text=section, open=True, tags=("section",))
            for entry in entries:
                item = self.tree.insert(parent, "end", text=entry["label"], tags=("cmd",))
                self.by_item[item] = entry
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._on_select())

        self.hint = ttk.Label(right, text="Pick a command on the left.", wraplength=760,
                             justify="left", foreground="#444")
        self.hint.pack(anchor="w", padx=4, pady=(0, 4))
        self.argbar = ttk.Frame(right)
        self.argbar.pack(fill="x", padx=4)
        self.arg_label = ttk.Label(self.argbar, text="")
        self.arg_var = tk.StringVar()
        self.arg_entry = ttk.Entry(self.argbar, textvariable=self.arg_var)
        self.browse_btn = ttk.Button(self.argbar, text="Browse...", command=self._browse)
        self.arg_entry.bind("<Return>", lambda _e: self._run())

        out_frame = ttk.Frame(right)
        out_frame.pack(fill="both", expand=True, pady=4)
        self.out = tk.Text(out_frame, wrap="word", font=("Consolas", 9), background="#111",
                           foreground="#ddd", insertbackground="#ddd", state="disabled")
        out_scroll = ttk.Scrollbar(out_frame, orient="vertical", command=self.out.yview)
        self.out.configure(yscrollcommand=out_scroll.set)
        self.out.pack(side="left", fill="both", expand=True)
        out_scroll.pack(side="right", fill="y")

        bar = ttk.Frame(root)
        bar.pack(fill="x", padx=6, pady=6)
        self.run_btn = ttk.Button(bar, text="Run", command=self._run)
        self.run_btn.pack(side="left")
        self.console_btn = ttk.Button(bar, text="Open in console", command=self._run_console)
        self.console_btn.pack(side="left", padx=(6, 0))
        self.stop_btn = ttk.Button(bar, text="Stop", command=self._stop, state="disabled")
        self.stop_btn.pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="Clear", command=self._clear).pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="Copy output", command=self._copy).pack(side="left", padx=(6, 0))
        self.status = ttk.Label(bar, text="Ready.", foreground="#555")
        self.status.pack(side="right")
        root.protocol("WM_DELETE_WINDOW", self._close)
        root.after(80, self._pump)

    # --- widgets ---
    def _append(self, text):
        at_end = self.out.yview()[1] >= 0.999
        self.out.configure(state="normal")
        self.out.insert("end", text)
        self.out.configure(state="disabled")
        if at_end:
            self.out.see("end")

    def _clear(self):
        self.out.configure(state="normal")
        self.out.delete("1.0", "end")
        self.out.configure(state="disabled")

    def _copy(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.out.get("1.0", "end-1c"))

    def _show_args(self, show, label):
        self.arg_label.pack_forget()
        self.arg_entry.pack_forget()
        self.browse_btn.pack_forget()
        if not show:
            return
        self.arg_label.configure(text=label or "Args:")
        self.arg_label.pack(side="left")
        self.arg_entry.pack(side="left", fill="x", expand=True, padx=4)
        if self.selected and self.selected["args"] == "file":
            self.browse_btn.pack(side="left")

    def _on_select(self):
        self.selected = self.by_item.get(self.tree.focus())
        if not self.selected:
            self.hint.configure(text="Pick a command on the left.")
            self._show_args(False, "")
            return
        self.hint.configure(text="%s\n%s" % (self.selected["label"], self.selected["hint"] or ""))
        self._show_args(bool(self.selected["args"]), self.selected["arg_hint"])

    def _browse(self):
        from tkinter import filedialog
        path = filedialog.askopenfilename(
            title="Pick a model-swap backup",
            initialdir=MODEL_SWAP_BACKUP_DIR if os.path.isdir(MODEL_SWAP_BACKUP_DIR) else None,
            filetypes=[("JSON", "*.json"), ("All files", "*.*")])
        if path:
            self.arg_var.set(path)

    # --- running ---
    def _entry_argv(self):
        if not self.selected:
            return None, None
        extra = self.arg_var.get().strip()
        argv = list(self.selected["argv"])
        if extra and self.selected["args"] == "raw":
            argv += extra.split()
        return self.selected, argv

    def _busy(self):
        return (self.proc is not None and self.proc.poll() is None) or (
            self.worker is not None and self.worker.is_alive())

    def _run(self):
        if self._busy():
            self.status.configure(text="A command is still running (Stop first).")
            return
        entry, argv = self._entry_argv()
        if not entry:
            self.status.configure(text="Pick a command first.")
            return
        if entry["mode"] == "console":
            return self._run_console()
        pre = []
        if entry["args"] == "file":
            path = self.arg_var.get().strip()
            if not path:
                self.status.configure(text="Pick a backup file (Browse...) first.")
                return
            pre = ["--restore", path]
        self._append("\n=== %s ===\n" % entry["label"])
        self.run_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self.status.configure(text="Running: %s" % entry["label"])
        if entry["mode"] == "swap":
            self.worker = threading.Thread(target=self._worker_swap, daemon=True)
        else:
            self.worker = threading.Thread(target=self._worker_capture, args=(argv + pre,), daemon=True)
        self.worker.start()

    @staticmethod
    def _cmd_safe(text):
        """Text that cmd.exe treats as literal inside a bat line: metacharacters removed,
        percent signs doubled (a bat expands %VAR%)."""
        text = text.encode("ascii", "replace").decode()
        for ch in "&|<>^()":
            text = text.replace(ch, " ")
        return text.replace("%", "%%")

    def _console_bat(self, label, argv):
        import tempfile
        bat = os.path.join(tempfile.gettempdir(), "hermesm-hub-%d-%d.bat" % (os.getpid(), int(time.time() * 1000) % 100000))
        # One argv list, quoted once: raw text must never be concatenated into the bat
        # (cmd would execute `& ...` in it), and CRLF is written once (newline="\n").
        cmdline = subprocess.list2cmdline([sys.executable, os.path.abspath(__file__)] + argv)
        lines = [
            "@echo off",
            "title Hermes: %s" % self._cmd_safe(label),
            'set "HERMES_HOME=%s"' % self._cmd_safe(HERMES_HOME),
            cmdline,
            "echo.",
            "echo [hermesm hub] exit code %ERRORLEVEL%",
            "pause",
        ]
        with open(bat, "w", encoding="ascii", errors="replace", newline="\n") as fh:
            fh.write("\r\n".join(lines) + "\r\n")
        return bat

    def _run_console(self):
        entry, argv = self._entry_argv()
        if not entry:
            return
        if entry["args"] == "file":
            path = self.arg_var.get().strip()
            if not path:
                self.status.configure(text="Pick a backup file (Browse...) first.")
                return
            argv = argv + ["--restore", path]
        bat = self._console_bat(entry["label"], argv)
        subprocess.Popen(["cmd", "/c", "start", "", bat], shell=False)
        self.status.configure(text="Opened a console window: %s" % entry["label"])

    HUB_CAPTURE_TIMEOUT = 3600  # hard ceiling; every listed command finishes far sooner

    def _worker_capture(self, argv):
        import threading as _threading
        exe = [sys.executable, os.path.abspath(__file__)] + argv
        env = dict(os.environ, PYTHONUNBUFFERED="1", HERMES_HOME=HERMES_HOME)
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        try:
            self.proc = subprocess.Popen(exe, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        stdin=subprocess.DEVNULL, text=True, encoding="utf-8",
                                        errors="replace", bufsize=1, env=env, creationflags=flags)
            # Drain on a helper: a grandchild can inherit the pipe and hold it open after
            # the child exits, so reading to EOF alone has no deadline.
            reader = _threading.Thread(target=lambda: [self.queue.put(("out", ln)) for ln in self.proc.stdout],
                                       daemon=True)
            reader.start()
            reader.join(self.HUB_CAPTURE_TIMEOUT)
            if reader.is_alive():
                subprocess.run(["taskkill", "/PID", str(self.proc.pid), "/T", "/F"], capture_output=True)
                self.queue.put(("out", "\n[timeout after %ds -- process tree killed]\n" % self.HUB_CAPTURE_TIMEOUT))
            rc = self.proc.wait()
            self.queue.put(("done", "exit code %s" % rc))
        except Exception as exc:
            self.queue.put(("out", "ERROR: %s\n" % exc))
            self.queue.put(("done", "failed"))

    def _confirm_thread(self, text):
        self.confirm_event = threading.Event()
        self.queue.put(("ask", text))
        if not self.confirm_event.wait(300):
            return False
        return self.confirm_answer

    def _worker_swap(self):
        import contextlib
        with contextlib.redirect_stdout(_HubWriter(self.queue)):
            try:
                ok = run_model_swap(gui=True, confirm=self._confirm_thread)
            except Exception as exc:
                print("ERROR: %s" % exc)
                ok = False
        self.queue.put(("done", "swap %s" % ("done" if ok else "not applied")))

    def _stop(self):
        if self.proc is not None and self.proc.poll() is None:
            subprocess.run(["taskkill", "/PID", str(self.proc.pid), "/T", "/F"],
                           capture_output=True)
            self._append("\n[stopped]\n")
        elif self.worker is not None and self.worker.is_alive():
            self._append("\n[stop: the in-process swap finishes on its own; cancel the dialogs]\n")
        self.stop_btn.configure(state="disabled")

    def _pump(self):
        import queue as _queue
        try:
            while True:
                kind, payload = self.queue.get_nowait()
                if kind == "out":
                    self._append(payload)
                elif kind == "done":
                    self._append("\n[%s]\n" % payload)
                    self.status.configure(text="Finished: %s" % payload)
                    self.stop_btn.configure(state="disabled")
                    # The worker queues `done` before it returns: re-enable Run only once
                    # it has actually exited, or the next click hits "still running".
                    self.pending_done = True
                elif kind == "ask":
                    self.confirm_answer = bool(self.messagebox.askyesno("Confirm", payload))
                    if self.confirm_event is not None:
                        self.confirm_event.set()
        except _queue.Empty:
            pass
        if getattr(self, "pending_done", False) and (self.worker is None or not self.worker.is_alive()):
            self.pending_done = False
            self.run_btn.configure(state="normal")
        self.root.after(80, self._pump)

    def _close(self):
        if self.proc is not None and self.proc.poll() is None:
            subprocess.run(["taskkill", "/PID", str(self.proc.pid), "/T", "/F"], capture_output=True)
        # Release a swap worker waiting up to 300s on a confirm dialog.
        if self.confirm_event is not None and not self.confirm_event.is_set():
            self.confirm_answer = False
            self.confirm_event.set()
        self.root.destroy()


def run_hub():
    """Open the hub window; returns when it is closed."""
    import tkinter as tk
    root = tk.Tk()
    _HubApp(root)
    root.mainloop()
    return True


def provider_status_menu():
    _menu_action(show_provider_status)


def doctor_menu():
    _menu_action(run_doctor)


def purge_menu():
    _menu_action(purge_generated_sessions)


def _harden_stdout():
    """Never let a stray non-cp1252 glyph abort a run mid-print (the menu may
    run on legacy Windows consoles). Degrade unencodable chars instead."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except Exception:
            pass


def main():
    _harden_stdout()
    args = [a for a in sys.argv[1:]]
    if args:
        command = args[0].strip().lower()
        if command in ("fix-whatsapp", "fixwhatsapp", "whatsapp-fix"):
            restart = any(a in ("-r", "--restart") for a in args[1:])
            raise SystemExit(0 if fix_whatsapp(restart=restart, interactive=False) else 1)
        if command in ("optimize", "optimise", "compact"):
            yes = any(a in ("-y", "--yes") for a in args[1:])
            ok = optimize_chats_with_restart(assume_yes=yes)
            raise SystemExit(0 if ok else 1)
        if command == "gateway":
            sub = args[1].lower() if len(args) > 1 else ""
            rest = args[2:]
            if sub == "restart":
                hard = any(a in ("--all", "--force") for a in rest)
                yes = any(a in ("-y", "--yes", "--interrupt") for a in rest)
                detach = not any(a in ("--foreground", "-f") for a in rest)
                ok = gateway_restart_hard(assume_yes=yes or hard, detach=detach)
                raise SystemExit(0 if ok else 1)
            if sub == "status":
                gateway_status()
                return
            print("Usage: hermesm gateway restart [--all|--force] [-y] [--detach|--foreground]")
            print("       hermesm gateway status")
            raise SystemExit(2)
        if command in ("venv-sync", "venvsync", "venv"):
            fix = any(a in ("--fix", "-f") for a in args[1:])
            raise SystemExit(0 if venv_sync_check(repair=fix) else 1)
        if command in ("whatsapp", "wa"):
            sub = args[1].lower() if len(args) > 1 else "diagnose"
            repair = any(a in ("--repair", "-r") for a in args[2:])
            ok = whatsapp_diagnose(repair=repair)
            raise SystemExit(0 if ok else 1)
        if command in ("status", "providers", "auth"):
            raise SystemExit(0 if show_provider_status() else 1)
        if command == "coms-menu":
            coms_submenu()
            return
        if command == "coms-dashboard":
            coms_dashboard_menu()
            return
        if command == "coms-topics":
            raise SystemExit(_coms(["ls", (args[1] if len(args) > 1 else "#"), "--wait", "6"]))
        if command == "coms-note":
            if len(args) < 2:
                print("usage: hermesm coms-note <topic>"); raise SystemExit(2)
            raise SystemExit(_coms(["read", args[1]]))
        if command == "coms-check":
            raise SystemExit(_coms(["summary", "--limit", "5"]))
        if command in ("coms", "bus", "coms-status"):
            here = os.path.dirname(os.path.abspath(__file__))
            sub = args[1].strip().lower() if len(args) > 1 else ""
            if sub in ("web", "dashboard", "ui", "serve"):
                script = os.path.join(here, "coms_dashboard.py")
                print("Starting the COMS dashboard on http://127.0.0.1:8787  (Ctrl+C to stop)")
                raise SystemExit(subprocess.run([sys.executable, script]).returncode)
            script = os.path.join(here, "coms_status.py")
            raise SystemExit(subprocess.run([sys.executable, script] + args[1:]).returncode)
        if command in ("freeze", "freezeman", "freeze-watch", "freezewatch"):
            script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "maintenance", "freeze_status.py")
            sub = [x for x in args[1:]]
            if not sub:
                sub = ["status"]
            if sub[0].lower() in ("check", "state", "show"):
                sub[0] = "status"
            if sub[0].lower() in ("on", "run", "begin"):
                sub[0] = "start"
            if sub[0].lower() in ("off", "halt"):
                sub[0] = "stop"
            raise SystemExit(subprocess.run([sys.executable, script] + sub).returncode)
        if command in ("wsl", "wsl-shutdown", "wslshutdown"):
            yes = any(a in ("-y", "--yes") for a in args[1:])
            raise SystemExit(0 if wsl_shutdown(assume_yes=yes, interactive_prompt=not yes) else 1)
        if command in ("ai", "ai-status", "local-ai", "models"):
            script = _local_script("ai_status.py")
            forwarded = [x for x in args[1:] if x.startswith("--") or x.isdigit()]
            raise SystemExit(subprocess.run([sys.executable, script] + forwarded).returncode)
        if command in ("model-lock", "modellock", "lease"):
            script = _local_script("model_lock.py")
            forwarded = [x for x in args[1:] if x in ("status", "call", "run", "reference", "loaded")
                         or x.startswith("--")]
            raise SystemExit(subprocess.run([sys.executable, script] + forwarded).returncode)
        if command in ("doctor", "doc"):
            raise SystemExit(0 if run_doctor() else 1)
        if command in ("pm-doctor", "pmdoctor", "pmdoc"):
            repair = any(a in ("--repair", "-r") for a in args[1:])
            raise SystemExit(0 if run_pm_doctor(repair=repair) else 1)
        if command in ("swap-model", "swapmodel", "re-model", "remodel"):
            rest = args[1:]
            sessions = None
            for i, a in enumerate(rest):
                if a == "--sessions" and i + 1 < len(rest):
                    sessions = [s.strip() for s in rest[i + 1].split(",") if s.strip()]
            model_arg = next((rest[i + 1] for i, a in enumerate(rest) if a == "--model" and i + 1 < len(rest)), None)
            restore = next((rest[i + 1] for i, a in enumerate(rest) if a == "--restore" and i + 1 < len(rest)), None)
            gui = None
            if "--gui" in rest:
                gui = True
            elif "--no-gui" in rest:
                gui = False
            raise SystemExit(0 if run_model_swap(
                list_only="--list" in rest, dry_run="--dry-run" in rest, model=model_arg,
                session_ids=sessions, assume_yes=any(a in ("-y", "--yes") for a in rest),
                restore=restore, gui=gui) else 1)
        if command in ("purge", "purge-sessions", "purge-generated"):
            yes = any(a in ("-y", "--yes") for a in args[1:])
            raise SystemExit(0 if purge_generated_sessions(assume_yes=yes) else 1)
        if command in ("patch-mini", "mini-patch", "patch-minisweagent"):
            raise SystemExit(patch_mini(args[1:]))
        if command in ("pi-models", "pi-health", "pimodels"):
            script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "maintenance", "pi_model_health.py")
            raise SystemExit(subprocess.run([sys.executable, script] + args[1:]).returncode)
        if command in ("free-models", "freemodels", "free-model-capacity", "fm"):
            script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "maintenance", "free_models.py")
            raise SystemExit(subprocess.run([sys.executable, script] + args[1:]).returncode)
        if command in ("update-doctor", "updatedoctor", "update-doc"):
            script = _local_script("update_doctor.py")
            raise SystemExit(subprocess.run([sys.executable, script] + args[1:]).returncode)
        if command in ("disk", "disk-report"):
            script = _local_script("disk_report.py")
            raise SystemExit(subprocess.run([sys.executable, script] + args[1:]).returncode)
        if command in ("stalls", "stall", "stall-report"):
            script = _local_script("stall_report.py")
            raise SystemExit(subprocess.run([sys.executable, script] + args[1:]).returncode)
        if command in ("maintenance", "maint"):
            script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "maintenance", "hermes_maintenance.ps1")
            ps_args = ["-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script]
            rest = args[1:]
            for flag, param in (("--dry-run", "-DryRun"), ("--stop-gateway", "-StopGateway"),
                                ("--skip-optimize", "-SkipOptimize")):
                if flag in rest:
                    ps_args.append(param)
            for flag, param in (("--purge-days", "-PurgeDays"), ("--archive-days", "-ArchiveDays"),
                                ("--machine-days", "-MachineArchiveDays")):
                if flag in rest and rest.index(flag) + 1 < len(rest):
                    ps_args += [param, rest[rest.index(flag) + 1]]
            raise SystemExit(subprocess.run(["powershell"] + ps_args).returncode)
        if command in ("sessions", "session"):
            sub = args[1].lower() if len(args) > 1 else ""
            if sub == "discard":
                if len(args) < 3:
                    print("usage: hermesm sessions discard <session> [--admission <id>] [--yes]")
                    raise SystemExit(2)
                session_id = args[2]
                admission_id = None
                yes = False
                rest = args[3:]
                i = 0
                while i < len(rest):
                    if rest[i] == "--admission" and i + 1 < len(rest):
                        admission_id = rest[i + 1]
                        i += 2
                    elif rest[i] in ("-y", "--yes"):
                        yes = True
                        i += 1
                    else:
                        i += 1
                raise SystemExit(0 if sessions_discard(session_id, admission_id=admission_id, yes=yes) else 1)
            elif sub == "prune":
                if len(args) < 3:
                    print("usage: hermesm sessions prune <days> [--yes]")
                    raise SystemExit(2)
                try:
                    days = int(args[2])
                except ValueError:
                    print("days must be a number (e.g. 15)")
                    raise SystemExit(2)
                yes = any(a in ("-y", "--yes") for a in args[3:])
                raise SystemExit(0 if sessions_prune(days, yes=yes) else 1)
            else:
                print("usage: hermesm sessions {discard|prune} ...")
                print("  discard <session> [--admission <id>] [--yes]  clear unknown_execution fenced admission")
                print("  prune   <days> [--yes]                  delete ended sessions older than N days")
                raise SystemExit(2)
        if command in ("live-studio", "livestudio", "tiktok-live-studio"):
            sub = args[1].strip().lower() if len(args) > 1 else "restart"
            if sub == "restart":
                raise SystemExit(0 if tiktok_live_studio_restart() else 1)
            if sub == "stop" or sub == "kill":
                raise SystemExit(0 if tiktok_live_studio_stop() else 1)
            if sub == "start":
                raise SystemExit(0 if tiktok_live_studio_start() else 1)
            if sub == "status":
                n = tiktok_live_studio_count()
                print("TikTok LIVE Studio processes running: %d" % n)
                raise SystemExit(0 if n > 0 else 1)
            print("usage: hermesm live-studio [restart|stop|start|status]")
            raise SystemExit(2)
        if command in ("game", "overlay", "tiktok-game"):
            sub = args[1].strip().lower() if len(args) > 1 else ""
            if sub == "start":
                raise SystemExit(0 if game_start(extra=args[2:]) else 1)
            if sub == "stop":
                raise SystemExit(0 if game_stop() else 1)
            if sub == "status":
                raise SystemExit(0 if game_status() else 1)
            if sub == "demo":
                raise SystemExit(0 if game_start(demo=True, extra=args[2:]) else 1)
            print("usage: hermesm game start [--game trivia|triviaplus|guessword|chess|boss] [--rounds N] [--mode speed|timed]")
            print("       hermesm game stop | status | demo [bridge args]")
            raise SystemExit(2)
        if command in ("hub", "ui", "gui"):
            return run_hub()
        if command in ("dashboard", "dash"):
            raise SystemExit(0 if run_dashboard_command() else 1)
        if command in ("gateway-status", "gw-status"):
            raise SystemExit(0 if gateway_status() else 1)
        if command in ("desktop-restart", "restart-desktop"):
            restart_desktop_app()
            raise SystemExit(0)
        if command in ("web-server", "web-api", "api-server"):
            start_web_server()
            raise SystemExit(0)
        if command in ("openhands", "openhands-server"):
            openhands_server_manager()
            raise SystemExit(0)
        if command in ("trading", "trading-dashboard"):
            trading_competition_menu()
            raise SystemExit(0)
        if command in ("health", "health-check", "healthcheck"):
            raise SystemExit(0 if health_check() else 1)
        if command in ("-h", "--help", "help"):
            print("Usage: hermesm [fix-whatsapp [--restart]] [gateway restart [--force] [-y]] [whatsapp diagnose [--repair]] [venv-sync [--fix]]")
            print("  (no arguments)         interactive menu")
            print("  fix-whatsapp           repair PM npm, bridge deps, dependency stamp")
            print("  fix-whatsapp --restart repair, restart the gateway, verify /health")
            print("  gateway restart --force truly restart the gateway: kill ALL gateway")
            print("                         processes across profiles (clean config reload),")
            print("                         interrupt live sessions, restart detached, verify")
            print("  gateway status          show gateway status")
            print("  venv-sync              diagnose venv vs uv.lock sync (dev checkout;")
            print("                         sealed Store payload requires vendor artifact rebuild)")
            print("  venv-sync --fix        attempt in-place sync on the dev checkout")
            print("  status                 active model/provider, retention, state.db size, auth list")
            print("  free-models [list|probe|find] [opencode|kilocode|all] [--cooldown N]")
            print("                         list = free models from /models; probe = call each with")
            print("                         a 10 s cooldown; find = first working free model")
            print("                         (OpenCode Zen + KiloCode; stop at first confirmed working)")
            print("  doctor                 run hermes doctor (4-6 min, buffered output)")
            print("  pm-doctor [--repair]   re-hash installed PM tools vs recorded digests")
            print("                         (read-only; --repair evicts corrupt uv cache entries)")
            print("  purge [--yes]          delete cron/subagent/kanban sessions >1 day (keeps chats)")
            print("  freeze [start|stop|status]  control the FreezeWatch perf collector")
            print("                         and show the collector + snapshot task state")
            print("  wsl [--yes]            show if WSL is running (distros + memory) and")
            print("                         shut it down to free memory; --yes skips the prompt")
            print("  patch-mini [--dry-run] [--verify]  patch local mini-swe-agent so lone")
            print("                         UTF-16 surrogates do not crash it (issue #1116)")
            print("  optimize [-y]           stop the gateway, compact state.db")
            print("                         (sessions optimize: FTS merge + VACUUM,")
            print("                         deletes nothing), start it again, verify")
            print("  sessions discard <session> [--admission <id>] [--yes]")
            print("                         clear unknown_execution fenced admission so")
            print("                         a jammed chat (e.g. WhatsApp) runs again")
            print("  sessions prune <days> [--yes]")
            print("                         delete ended sessions older than N days")
            print("  health                 read-only snapshot: state.db size, fenced")
            print("                         sessions, WhatsApp sessions with queued input")
            print("Helper doc: " + WHATSAPP_HELPER_DOC)
            return
        print("Unknown command: %s" % args[0])
        print("Usage: hermesm [fix-whatsapp [--restart]] [gateway restart [--force] [-y]]")
        raise SystemExit(2)
    items = [
        {
            "label": "Menu Hub (GUI: run every command here, live output)",
            "cmd": "hermesm hub",
            "handler": run_hub,
        },
        {
            "label": "Run Hermes Dashboard",
            "cmd": "hermes dashboard --host 0.0.0.0",
            "cmd_parts": ["hermes", "dashboard", "--host", "0.0.0.0"],
            "handler": run_dashboard_command,
        },
        {
            "label": "Restart Hermes Gateway (default)",
            "cmd": "hermes.exe -p default gateway restart (Microsoft Store build via app alias)",
            "handler": lambda: run_gateway_command("Restart Hermes Gateway (default)", ["gateway", "restart"]),
        },
        {
            "label": "Restart Hermes Gateway (FORCE: kill all + interrupt sessions)",
            "cmd": "hermesm gateway restart --force -y --detach (clean config reload)",
            "handler": lambda: gateway_restart_hard(assume_yes=True, detach=True),
        },
        {
            "label": "Restart Hermes Gateway & Optimize Chats (compact state.db)",
            "cmd": "hermes gateway stop; hermes sessions optimize; hermes gateway start",
            "handler": optimize_menu,
        },
        {
            "label": "Run Hermes Gateway",
            "cmd": "hermes.exe -p default gateway run --replace (Microsoft Store build via app alias)",
            "handler": lambda: run_gateway_command("Run Hermes Gateway", ["gateway", "run", "--replace"]),
        },
        {
            "label": "Restart Hermes Desktop App",
            "cmd": 'taskkill /F /IM "Hermes Agent.exe"; hermes desktop',
            "handler": restart_desktop_app,
        },
        {
            "label": "HERMES - WEB SERVER (LET OTHERS TALK) 127.0.0.1:8642",
            "cmd": "hermes.exe -p default gateway restart (API server on 127.0.0.1:8642)",
            "handler": start_web_server,
        },
        {
            "label": "Fix WhatsApp bridge (npm install errors)",
            "cmd": "hermesm fix-whatsapp  (PM npm repair, bridge npm install, stamp, optional gateway restart)",
            "handler": fix_whatsapp_menu,
        },
        {
            "label": "Diagnose/Repair WhatsApp bridge (copy hash + session + health)",
            "cmd": "hermesm whatsapp diagnose [--repair]",
            "handler": lambda: whatsapp_diagnose(repair=False),
        },
        {
            "label": "Check/Repair venv vs uv.lock sync (install out of sync)",
            "cmd": "hermesm venv-sync [--fix]  (dev checkout only; sealed Store payload needs vendor rebuild)",
            "handler": lambda: venv_sync_check(repair=False),
        },
        {
            "label": "Provider / model / auth status (x_search credential trap)",
            "cmd": "hermesm status  (config model+provider, retention, state.db size, auth list)",
            "handler": provider_status_menu,
        },
        {
            "label": "Run hermes doctor (4-6 min, buffered)",
            "cmd": "hermesm doctor",
            "handler": doctor_menu,
        },
        {
            "label": "Run hermes pm doctor (re-hash PM tools vs recorded digests)",
            "cmd": "hermesm pm-doctor  (hermes pm doctor; read-only, ~10-60 s)",
            "handler": pm_doctor_menu,
        },
        {
            "label": "Swap model for recent conversation(s) (also with the gateway stopped)",
            "cmd": "hermesm swap-model [--list] [--dry-run] [--model M] [--sessions ID,..] [-y] [--restore FILE] [--gui|--no-gui]",
            "handler": model_swap_menu,
        },
        {
            "label": "Purge generated sessions (cron/subagent/kanban, keeps chats)",
            "cmd": "hermesm purge [--yes]  (older than 1 day, archived included)",
            "handler": purge_menu,
        },
        {
            "label": "COMS - review the agent bus (dashboard, notes, inbox, search)",
            "cmd": "hermesm coms [web|notes|read|inbox|roster|search|ls]",
            "handler": coms_submenu,
        },
        {
            "label": "Local AI status (Windows + Linux: ports, models, busy, last seen)",
            "cmd": "hermesm ai [--json] [--no-remote] [--watch N]",
            "handler": local_ai_status_menu,
        },
        {
            "label": "Model-lock - local model lease (reference, live status)",
            "cmd": "hermesm model-lock [reference|status] [--json] [--no-live]",
            "handler": model_lock_menu,
        },
        {
            "label": "FreezeWatch - start / stop / status the freeze monitor",
            "cmd": "hermesm freeze [start|stop|status]  (PDH collector FreezeWatch + snapshot task)",
            "handler": freeze_menu,
        },
        {
            "label": "WSL - check if running and shut down (frees memory)",
            "cmd": "wsl --shutdown  (shows running distros + vmmemWSL memory, asks first)",
            "handler": wsl_shutdown_menu,
        },
        {
            "label": "OpenHands Server Management (launch/stop/restart/status)",
            "cmd": "python tools/openhands_server_manager.py --port 8000",
            "handler": openhands_server_manager,
        },
        {
            "label": "Patch local mini-swe-agent (lone-surrogate crash, issue #1116)",
            "cmd": "hermesm patch-mini [--dry-run] [--verify]",
            "handler": mini_patch_menu,
        },
        {
            "label": "Session health + fence check (unknown_execution)",
            "cmd": "hermesm health",
            "handler": lambda: health_check(),
        },
        {
            "label": "Sessions discard / prune wrapper",
            "cmd": "hermesm sessions {discard|prune} ...",
            "handler": sessions_menu,
        },
        {
            "label": "Trading competition dashboard (OMS-1 feed rebuild / server / status)",
            "cmd": "cd %s && python scripts/build_dashboard_feed.py --season OMS-1  |  python scripts/serve_dashboard.py --rebuild  |  status 127.0.0.1:%d" % (TRADING_COMPETITION_DIR, TRADING_DASHBOARD_PORT),
            "handler": trading_competition_menu,
        },
        {
            "label": "GX10 offload: agy swarm + browser tasks (commands, prompts, login help)",
            "cmd": "ssh eaguiar2015@192.168.2.52 '~/.local/bin/agy-litellm < /tmp/prompt.txt'",
            "handler": gx10_offload_menu,
        },
        {
            "label": "TikTok LIVE game overlay (start / stop / status / demo)",
            "cmd": "hermesm game {start|stop|status|demo}",
            "handler": game_menu,
        },
        {
            "label": "Free models list only (OpenCode + KiloCode /models, fast)",
            "cmd": "hermesm free-models list all",
            "handler": free_models_list_menu,
        },
        {
            "label": "Free models available (OpenCode Zen + KiloCode): probe each / find one that works",
            "cmd": "hermesm free-models [list|probe|find] [opencode|kilocode|all] [--cooldown 10]",
            "handler": free_models_menu,
        },
    ]
    run_menu("Hermes Menu", items)




def _wsl_running_distros():
    """Return the list of running WSL distro names.

    [] when WSL is installed but not running; None when wsl.exe is missing.
    wsl.exe writes UTF-16LE on some builds, so NULs are stripped and the rest
    is parsed line by line.
    """
    try:
        res = subprocess.run(["wsl.exe", "--list", "--running", "--quiet"],
                             capture_output=True, text=True, encoding="utf-8",
                             errors="replace", timeout=30)
    except FileNotFoundError:
        return None
    except Exception as exc:
        print("[!] Could not query WSL: %s" % exc)
        return None
    out = (res.stdout or "").replace("\x00", "")
    return [line.strip() for line in out.splitlines() if line.strip()]


def _vmmem_wsl_mb():
    """Approximate memory (MB) held by the WSL VM host process, or None."""
    try:
        res = subprocess.run(["tasklist", "/FI", "IMAGENAME eq vmmemWSL", "/FO", "CSV", "/NH"],
                             capture_output=True, text=True, encoding="utf-8",
                             errors="replace", timeout=30)
        total = 0
        for row in (res.stdout or "").splitlines():
            if "vmmemWSL" not in row:
                continue
            parts = [p.strip('"') for p in row.split('","')]
            mem = parts[-1].replace(",", "").replace(" K", "").strip()
            if mem.isdigit():
                total += int(mem) // 1024
        return total or None
    except Exception:
        return None


def wsl_shutdown(assume_yes=False, interactive_prompt=True):
    """Check whether WSL is running and offer to shut it down.

    Returns True when WSL is not running or was shut down, False when the
    user cancelled or the shutdown failed.
    """
    print("\n-- WSL CHECK / SHUTDOWN --")
    names = _wsl_running_distros()
    if names is None:
        print("WSL is not available on this machine (wsl.exe not found) - nothing to do.")
        return True
    if not names:
        print("WSL is not running - no action needed.")
        return True
    mem = _vmmem_wsl_mb()
    print("WSL is running: %s" % ", ".join(names))
    if mem:
        print("Memory held by the WSL VM (vmmemWSL): about %d MB" % mem)
    if interactive_prompt and not assume_yes:
        answer = input("Shut WSL down now? All distros stop (saved state is kept). [y/N]: ").strip().lower()
        if answer not in ("y", "yes"):
            print("Cancelled - WSL left running.")
            return False
    print("Running: wsl --shutdown")
    try:
        rc = subprocess.run(["wsl.exe", "--shutdown"], timeout=180).returncode
    except Exception as exc:
        print("[!] wsl --shutdown failed: %s" % exc)
        return False
    names_after = _wsl_running_distros() or []
    if not names_after:
        print("WSL shut down%s." % (" - freed about %d MB" % mem if mem else ""))
        return True
    print("WSL still reports running distros: %s (exit code %d)" % (", ".join(names_after), rc))
    return False


def wsl_shutdown_menu():
    """Menu wrapper: check WSL and offer to shut it down."""
    wsl_shutdown(interactive_prompt=True)
    input("\nPress Enter to return to menu...")


GAME_DIR = os.path.join(os.path.expanduser("~"), "repos", "tiktok-live-game")
GAME_PORT = 8000


def _game_running():
    try:
        with socket.create_connection(("127.0.0.1", GAME_PORT), timeout=1.0):
            return True
    except OSError:
        return False


def game_start(demo=False, extra=None):
    """Start the TikTok LIVE overlay bridge (trivia by default) in the background.
    `extra` is passed straight to bridge.py, e.g. ['--game', 'chess', '--rounds', '10', '--mode', 'timed']."""
    if _game_running():
        print("game already running on http://localhost:%d/" % GAME_PORT)
        return True
    bridge = os.path.join(GAME_DIR, "bridge.py")
    if not os.path.isfile(bridge):
        print("Missing: %s" % bridge)
        return False
    exe = os.path.join(GAME_DIR, ".venv", "Scripts", "python.exe")
    if not os.path.isfile(exe):
        exe = sys.executable
    cmd = [exe, bridge] + (["--demo"] if demo else []) + list(extra or [])
    env = os.environ.copy()
    if not demo and "--user" not in cmd and not env.get("TIKTOK_USER"):
        # read the account from a local config file (never hardcode a username in this repo)
        cfg = os.path.join(os.path.expanduser("~"), ".tiktok_live_user")
        try:
            with open(cfg, encoding="utf-8") as f:
                user = f.read().strip()
            if user:
                env["TIKTOK_USER"] = user
        except OSError:
            pass
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.Popen(cmd, cwd=GAME_DIR, creationflags=flags, env=env,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as exc:
        print("failed to start the game: %s" % exc)
        return False
    try:
        with open(os.path.join(GAME_DIR, "bridge.pid"), "w") as f:
            f.write(str(proc.pid))
    except OSError:
        pass
    time.sleep(4)
    ok = _game_running()
    print(("started" if ok else "started pid %d but port %d is not listening yet" % (proc.pid, GAME_PORT))
          + " - pid %d" % proc.pid)
    print("overlay: http://localhost:%d/" % GAME_PORT)
    return ok


def game_stop():
    """Stop every running overlay bridge process."""
    try:
        with open(os.path.join(GAME_DIR, "bridge.pid")) as f:
            pid = int(f.read().strip())
        subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True)
    except (OSError, ValueError):
        pass
    ps = ("Get-CimInstance Win32_Process -Filter \"name='python.exe'\" | "
          "Where-Object { $_.CommandLine -match 'bridge' } | "
          "ForEach-Object { Stop-Process -Id $_.ProcessId -Force }")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True)
    try:
        os.remove(os.path.join(GAME_DIR, "bridge.pid"))
    except OSError:
        pass
    time.sleep(1)
    ok = not _game_running()
    print("game stopped" if ok else "could not confirm the stop - port %d still listening" % GAME_PORT)
    return ok


def game_status():
    running = _game_running()
    print("game bridge: %s  (overlay http://localhost:%d/)" % ("RUNNING" if running else "stopped", GAME_PORT))
    return running


def game_menu():
    """TikTok LIVE overlay game: start, stop, status, demo, LIVE Studio restart."""
    while True:
        running = _game_running()
        print("\n-- TikTok LIVE game (overlay) --  currently %s" % ("RUNNING" if running else "stopped"))
        print("  [1] start        [2] stop")
        print("  [3] status       [4] start in demo mode")
        print("  [5] terminate all TikTok LIVE Studio instances and start again")
        print("  [6] terminate all TikTok LIVE Studio instances only")
        print("  [0] back")
        try:
            choice = input("Choice: ").strip()
        except EOFError:
            return
        if choice in ("0", ""):
            return
        if choice == "1":
            game_start()
        elif choice == "2":
            game_stop()
        elif choice == "3":
            game_status()
        elif choice == "4":
            game_start(demo=True)
        elif choice == "5":
            tiktok_live_studio_restart()
        elif choice == "6":
            tiktok_live_studio_stop()
        else:
            print("Invalid input.")
            continue
        input("\nPress Enter to return...")


TIKTOK_LIVE_STUDIO_LAUNCHER = r"C:\Program Files\TikTok LIVE Studio\TikTok LIVE Studio Launcher.exe"


def tiktok_live_studio_count():
    """How many TikTok LIVE Studio processes are running (0 if none)."""
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "(Get-Process 'TikTok LIVE Studio' -ErrorAction SilentlyContinue | Measure-Object).Count"],
            capture_output=True, text=True, timeout=30)
        return int((out.stdout or "").strip() or 0)
    except Exception:
        return 0


def tiktok_live_studio_stop():
    """Terminate every TikTok LIVE Studio instance (Electron spawns many child processes)."""
    before = tiktok_live_studio_count()
    ps = ("Get-Process -Name 'TikTok LIVE Studio','TikTok LIVE Studio Launcher' "
          "-ErrorAction SilentlyContinue | Stop-Process -Force")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, timeout=60)
    time.sleep(2)
    after = tiktok_live_studio_count()
    print("TikTok LIVE Studio: %d processes before, %d after" % (before, after))
    return after == 0


def tiktok_live_studio_start():
    """Launch TikTok LIVE Studio via its launcher."""
    launcher = TIKTOK_LIVE_STUDIO_LAUNCHER
    if not os.path.isfile(launcher):
        print("Missing: %s" % launcher)
        return False
    try:
        subprocess.Popen([launcher], close_fds=True)
    except Exception as exc:
        print("failed to launch TikTok LIVE Studio: %s" % exc)
        return False
    time.sleep(4)
    n = tiktok_live_studio_count()
    print("TikTok LIVE Studio launched - %d processes running" % n)
    return n > 0


def tiktok_live_studio_restart():
    """Terminate all TikTok LIVE Studio instances and start it again."""
    print("\n-- Restarting TikTok LIVE Studio (kill all + start) --")
    tiktok_live_studio_stop()
    return tiktok_live_studio_start()


def freeze_menu():
    """FreezeWatch control submenu: status, start, stop."""
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "maintenance", "freeze_status.py")
    while True:
        print("\n-- FreezeWatch (freeze monitor) --")
        choice = input("  [1] status   [2] start   [3] stop   [0] back: ").strip()
        if choice == "0":
            return
        action = {"1": "status", "2": "start", "3": "stop"}.get(choice)
        if not action:
            print("Invalid input.")
            continue
        try:
            subprocess.run([sys.executable, script, action], timeout=60)
        except Exception as exc:
            print("failed to run freeze_status.py: %s" % exc)
        input("\nPress Enter to return...")


def patch_mini(rest):
    """Run maintenance/mini_surrogate_patch.py; returns its exit code."""
    here = os.path.dirname(os.path.abspath(__file__))
    script = os.path.join(here, "maintenance", "mini_surrogate_patch.py")
    if not os.path.isfile(script):
        script = os.path.join(here, "hermesm", "maintenance", "mini_surrogate_patch.py")
    if not os.path.isfile(script):
        print("Missing: %s" % script)
        return 1
    return subprocess.run([sys.executable, script] + list(rest)).returncode


def openhands_server_manager():
    """OpenHands server management: launch, stop, restart, check status."""
    print("\n-- OpenHands Server Management --")
    # The tool can live next to this menu (hermesm/tools/) or in another
    # hermesm checkout; a copy without tools/ must not report "Missing".
    here = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.path.join(here, "tools", "openhands_server_manager.py"),
        os.path.join(os.path.expanduser("~"), "hermesm", "tools", "openhands_server_manager.py"),
        os.path.join(here, "..", "hermesm", "tools", "openhands_server_manager.py"),
    ]
    script = next((c for c in candidates if os.path.isfile(c)), "")
    if not script:
        print("Missing: searched %s" % ", ".join(candidates))
        print("Note: openhands_server_manager.py should be in hermesm/tools/")
        input("\nPress Enter to return to menu...")
        return
    try:
        result = subprocess.run([sys.executable, script, "--port", "8000"], timeout=300)
        print("exit code:", result.returncode)
    except Exception as exc:
        print("failed to run openhands_server_manager.py: %s" % exc)
    input("\nPress Enter to return to menu...")


def mini_patch_menu():
    print("\n-- Patch local mini-swe-agent (lone-surrogate fix, issue #1116) --")
    rc = patch_mini(["--verify"])
    print("patch-mini:", "OK" if rc == 0 else "FAILED (exit %d)" % rc)


def sessions_menu():
    """Interactive submenu for sessions discard / prune."""
    while True:
        print("\n-- Sessions (discard / prune) --")
        print("  [1] discard <session> [--admission <id>] [--yes]")
        print("  [2] prune <days> [--yes]")
        print("  [0] back")
        choice = input("Select: ").strip()
        if choice == "0":
            return
        if choice == "1":
            session_id = input("session id: ").strip()
            if not session_id:
                continue
            admission_id = input("admission id (optional, press Enter to skip): ").strip() or None
            yes = input("skip confirmation? [y/N]: ").strip().lower() in ("y", "yes")
            sessions_discard(session_id, admission_id=admission_id, yes=yes)
        elif choice == "2":
            days = input("older than N days: ").strip()
            try:
                days = int(days)
            except ValueError:
                print("days must be a number")
                continue
            yes = input("skip confirmation? [y/N]: ").strip().lower() in ("y", "yes")
            sessions_prune(days, yes=yes)
        else:
            print("Invalid input.")
        input("\nPress Enter to return...")


def _local_script(name):
    here = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.path.join(here, name),
        os.path.join(here, "maintenance", name),
        os.path.join(here, "hermesm", name),
        os.path.join(here, "hermesm", "maintenance", name),
        os.path.join(os.path.expanduser("~"), "hermesm", name),
        os.path.join(os.path.expanduser("~"), "hermesm", "maintenance", name),
    ]
    for c in candidates:
        if os.path.isfile(c):
            return c
    return candidates[0]


def local_ai_status_menu():
    """Windows + Linux local-AI status: ports, models, busy, last seen."""
    print("\n-- Local AI status (Windows + Linux) --")
    script = _local_script("ai_status.py")
    if not os.path.isfile(script):
        print("Missing: %s" % script)
    else:
        try:
            subprocess.run([sys.executable, script], timeout=180)
        except Exception as exc:
            print("failed to run ai_status.py: %s" % exc)
    input("\nPress Enter to return to menu...")


def free_models_list_menu():
    """Quick free model list from the OpenCode + KiloCode catalogues (no completions)."""
    script = _local_script("free_models.py")
    if not os.path.isfile(script):
        print("Missing: %s" % script)
        input("\nPress Enter to return to menu...")
        return
    try:
        subprocess.run([sys.executable, script, "list", "all"], timeout=120)
    except Exception as exc:
        print("failed to run free_models.py: %s" % exc)
    input("\nPress Enter to return to menu...")


def free_models_menu():
    """Free models: list from /models, probe each with a 10 s cooldown, or find the first working one."""
    script = _local_script("free_models.py")
    if not os.path.isfile(script):
        print("Missing: %s" % script)
        input("\nPress Enter to return to menu...")
        return
    while True:
        print("\n-- Free models (OpenCode Zen + KiloCode): which free models work now? --")
        print("1) List free models from /models (fast, no completions)")
        print("2) Probe every free model (10 s cooldown between calls)")
        print("3) Find a working free model (10 s cooldown; stops on the first that works)")
        print("4) Probe OpenCode free models only")
        print("5) Probe KiloCode free models only")
        print("0) Back")
        try:
            choice = input("Choice: ").strip()
        except EOFError:
            return
        if choice in ("0", ""):
            return
        extra = {"1": ["list", "all"], "2": ["probe", "all"],
                 "3": ["find", "all"], "4": ["probe", "opencode"],
                 "5": ["probe", "kilocode"]}.get(choice)
        if not extra:
            print("Invalid.")
            continue
        try:
            subprocess.run([sys.executable, script] + extra, timeout=1800)
        except Exception as exc:
            print("failed to run free_models.py: %s" % exc)
        input("\nPress Enter to return...")


def model_lock_menu():
    """Model-lock lease: reference, live status, JSON. One writer per gx10 model."""
    script = _local_script("model_lock.py")
    if not os.path.isfile(script):
        print("Missing: %s" % script)
        input("\nPress Enter to return to menu...")
        return
    while True:
        print("\n-- Model-lock (one lease per gx10 local model) --")
        print("1) Reference + live status (where it is stored, commands, endpoints)")
        print("2) Live status only (who holds which model right now)")
        print("3) Reference as JSON")
        print("4) Loaded models + who is using them (Windows Ollama + gx10)")
        print("0) Back")
        try:
            choice = input("Choice: ").strip()
        except EOFError:
            return
        if choice in ("0", ""):
            return
        extra = {"1": ["reference"], "2": ["status"], "3": ["reference", "--json"],
                 "4": ["loaded"]}.get(choice)
        if not extra:
            print("Invalid.")
            continue
        try:
            subprocess.run([sys.executable, script] + extra, timeout=120)
        except Exception as exc:
            print("failed to run model_lock.py: %s" % exc)
        input("\nPress Enter to return...")


def _coms(args, timeout=120):
    script = _local_script("coms_status.py")
    if not os.path.isfile(script):
        print("Missing: %s" % script)
        return 1
    try:
        return subprocess.run([sys.executable, script] + list(args), timeout=timeout).returncode
    except Exception as exc:
        print("failed: %s" % exc)
        return 1


def _dashboard_running(port=8787):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1.0):
            return True
    except OSError:
        return False


def coms_dashboard_menu():
    """Start the COMS web UI (127.0.0.1:8787) if it is not already up."""
    print("\n-- COMS web dashboard --")
    if _dashboard_running():
        print("Already running: http://127.0.0.1:8787/")
        input("\nPress Enter to return to menu...")
        return
    script = _local_script("coms_dashboard.py")
    if not os.path.isfile(script):
        print("Missing: %s" % script)
        input("\nPress Enter to return to menu...")
        return
    print("Starting on http://127.0.0.1:8787/  (close this window or Ctrl+C to stop)")
    try:
        subprocess.Popen([sys.executable, script],
                         creationflags=0x08000000 | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
    except Exception as exc:
        print("failed to start: %s" % exc)
        input("\nPress Enter to return to menu...")
        return
    for _ in range(20):
        if _dashboard_running():
            break
        time.sleep(0.4)
    print("Dashboard: http://127.0.0.1:8787/" if _dashboard_running() else "did not come up - see console")
    input("\nPress Enter to return to menu...")


def coms_submenu():
    """COMS: human review of the agent bus."""
    while True:
        print("\n========================================")
        print("  COMS - agent bus")
        print("========================================")
        print("  [1] Open the web dashboard (127.0.0.1:8787)")
        print("  [2] Recent notes")
        print("  [3] Read a note (enter a topic)")
        print("  [4] Inbox topics")
        print("  [5] Roster / registry")
        print("  [6] Search inside payloads")
        print("  [7] Bus overview (counts by group)")
        print("  [8] Read today's notes")
        print("  [0] Back")
        print("========================================")
        choice = input("Select an option: ").strip()
        if choice == "0":
            return
        if choice == "1":
            coms_dashboard_menu()
        elif choice == "2":
            _coms(["notes", "--limit", "25"])
            input("\nPress Enter to return...")
        elif choice == "3":
            topic = input("Topic: ").strip()
            if topic:
                _coms(["read", topic])
            input("\nPress Enter to return...")
        elif choice == "4":
            _coms(["inbox", "--limit", "30"])
            input("\nPress Enter to return...")
        elif choice == "5":
            _coms(["roster", "--limit", "30"])
            input("\nPress Enter to return...")
        elif choice == "6":
            needle = input("Text to find: ").strip()
            if needle:
                _coms(["search", needle, "--limit", "20"])
            input("\nPress Enter to return...")
        elif choice == "7":
            _coms(["summary", "--limit", "12"])
            input("\nPress Enter to return...")
        elif choice == "8":
            _coms(["notes", "--since", time.strftime("%Y-%m-%d"), "--limit", "30"])
            input("\nPress Enter to return...")
        else:
            print("Invalid input.")


def _trading_competition_run(args):
    """Run a TradingCompetitionFrameworks script from its own directory."""
    scripts_dir = os.path.join(TRADING_COMPETITION_DIR, "scripts")
    if not os.path.isdir(scripts_dir):
        print("Missing: %s" % scripts_dir)
        return 1
    try:
        return subprocess.run([sys.executable] + list(args), cwd=TRADING_COMPETITION_DIR).returncode
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        print("failed to run %s: %s" % (args[0], exc))
        return 1


def trading_competition_menu():
    """Trading competition dashboard: rebuild the OMS-1 feed, serve it, status."""
    while True:
        print("\n-- Trading competition (OMS-1) --")
        print("  [1] Rebuild dashboard feed (season OMS-1)")
        print("  [2] Launch dashboard server (http://127.0.0.1:%d)" % TRADING_DASHBOARD_PORT)
        print("  [3] Status (is 127.0.0.1:%d listening)" % TRADING_DASHBOARD_PORT)
        print("  [0] back")
        choice = input("Select: ").strip()
        if choice == "0":
            return
        if choice == "1":
            _trading_competition_run(["scripts/build_dashboard_feed.py", "--season", "OMS-1"])
        elif choice == "2":
            print("Serving on http://127.0.0.1:%d/  (Ctrl+C to stop)" % TRADING_DASHBOARD_PORT)
            _trading_competition_run(["scripts/serve_dashboard.py", "--rebuild"])
        elif choice == "3":
            if port_is_listening(TRADING_DASHBOARD_PORT):
                print("Listening: http://127.0.0.1:%d/" % TRADING_DASHBOARD_PORT)
            else:
                print("Not listening on 127.0.0.1:%d" % TRADING_DASHBOARD_PORT)
        else:
            print("Invalid input.")
            continue
        input("\nPress Enter to return to menu...")




if __name__ == "__main__":
    main()
