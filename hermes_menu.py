#!/usr/bin/env python3
"""Hermes CLI menu: launch Hermes dashboard/gateway commands from a menu."""

import hashlib
import json
import os
import re
import socket
import sqlite3
import subprocess
import sys
import time

from coms_dashboard import (
    ComsUnavailable,
    DASHBOARD_PORT,
    coms_check_text,
    dashboard_url,
    list_topics,
    read_note,
    send_message,
    start_dashboard,
)

MSIX_PACKAGE = "NousResearchInc.HermesAgent"
API_PORT = 8642
WHATSAPP_BRIDGE_PORT = 3002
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
        result = subprocess.run(cmd_parts, capture_output=True, text=True, timeout=timeout)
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
            capture_output=True, text=True, timeout=30,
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
        result = subprocess.run(cmd_parts, capture_output=True, text=True, timeout=120)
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
            print("✓ API server listening on http://127.0.0.1:%d" % API_PORT)
            wa_port = configured_bridge_port()
            wa_ok = port_is_listening(wa_port)
            print("WhatsApp bridge port %d: %s" % (wa_port, "listening" if wa_ok else "not listening"))
        else:
            print("✗ API server NOT listening on http://127.0.0.1:%d after 30s" % API_PORT)
            print("The restart may have failed. Check gateway.log for details.")
    input("\nPress Enter to return to menu...")


def hermes_agent_dir():
    """Checkout that holds the PM modules and the bridge sources."""
    return os.path.join(HERMES_HOME, "hermes-agent")


def whatsapp_bridge_dir():
    """Bridge directory Hermes resolves first, else the legacy HERMES_HOME copy."""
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


def verify_bridge_deps(bridge_dir, env):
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
            cwd=bridge_dir, capture_output=True, text=True, timeout=120, env=env,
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
        result = subprocess.run(cmd_parts, capture_output=True, text=True, timeout=180)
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
        print("✗ No WhatsApp bridge listening on 127.0.0.1:%d after 60s" % port)
        return False
    print("✓ WhatsApp bridge listening on 127.0.0.1:%d" % port)
    state, error = whatsapp_gateway_state()
    print("Gateway reports WhatsApp: %s%s" % (
        state or "unknown", " (%s)" % error if error else ""))
    return state == "connected"


def fix_whatsapp(restart=False, interactive=True):
    """Repair the bridge npm install (PM npm, deps, stamp) and optionally restart."""
    print("\n-- FIX WHATSAPP BRIDGE --")
    print("Step-by-step reference: " + WHATSAPP_HELPER_DOC)
    bridge_dir = whatsapp_bridge_dir()
    if not bridge_dir:
        print("✗ No WhatsApp bridge directory under " + HERMES_HOME)
        print("  Expected: <HERMES_HOME>/hermes-agent/scripts/whatsapp-bridge")
        return False
    print("\nBridge directory: " + bridge_dir)

    try:
        npm = ensure_pm_npm()
    except Exception as exc:
        print("✗ PM could not provide npm: %s" % exc)
        print("  Remediation: run `hermes pm install`, then retry (see the helper doc).")
        return False
    if not npm:
        print("✗ PM still reports no npm binary.")
        print("  Remediation: run `hermes pm install`, then retry (see the helper doc).")
        return False
    print("✓ npm: " + npm)

    try:
        _, _, with_hermes_node_path = _load_pm_modules()
        env = with_hermes_node_path()
    except Exception as exc:
        print("✗ Could not compose the Hermes Node environment: %s" % exc)
        return False

    print("\nInstalling bridge dependencies...")
    try:
        result = subprocess.run(
            [npm, "install", "--no-audit", "--no-fund"],
            cwd=bridge_dir, capture_output=True, text=True, timeout=WHATSAPP_NPM_TIMEOUT,
            env=env, encoding="utf-8", errors="replace",
        )
    except subprocess.TimeoutExpired:
        print("✗ npm install timed out after %ds" % WHATSAPP_NPM_TIMEOUT)
        return False
    except (OSError, subprocess.SubprocessError) as exc:
        print("✗ npm install could not run: %s" % exc)
        return False
    output = _tail((result.stderr or "") + "\n" + (result.stdout or ""))
    if output.strip():
        print(output)
    if result.returncode != 0:
        print("✗ npm install failed with code %d" % result.returncode)
        print("  Helper doc: " + WHATSAPP_HELPER_DOC)
        return False
    print("✓ npm install completed")

    try:
        stamp = package_json_hash(bridge_dir)
        os.makedirs(os.path.dirname(stamp_path(bridge_dir)), exist_ok=True)
        with open(stamp_path(bridge_dir), "w", encoding="utf-8") as fh:
            fh.write(stamp)
        print("✓ Dependency stamp written: " + stamp)
    except OSError as exc:
        print("! Could not write dependency stamp: %s" % exc)

    print("\nVerifying bridge modules...")
    if verify_bridge_deps(bridge_dir, env):
        print("✓ All declared bridge dependencies import")
    else:
        print("✗ Some bridge dependencies failed to import (see above)")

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
    print("\n📱 Dashboard URL: http://127.0.0.1:9119/")
    print("🔐 Sign-in required: use your Hermes dashboard username & password")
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
        result = subprocess.run(["taskkill", "/F", "/IM", "Hermes Agent.exe"], capture_output=True, text=True)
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


# --- maintenance / diagnostics -------------------------------------------------
MAINTENANCE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "maintenance")
SNAPSHOT_SCRIPT = os.path.join(MAINTENANCE_DIR, "health_snapshot.py")
STALL_SCRIPT = os.path.join(MAINTENANCE_DIR, "stall_report.py")
MAINTENANCE_SCRIPT = os.path.join(MAINTENANCE_DIR, "hermes_maintenance.ps1")
UPDATE_DOCTOR_SCRIPT = os.path.join(MAINTENANCE_DIR, "update_doctor.py")
DISK_SCRIPT = os.path.join(MAINTENANCE_DIR, "disk_report.py")


def run_health_snapshot(pause=True):
    """Read-only store/log snapshot: the number-first replacement for hand probing."""
    print("\n-- Hermes health snapshot (read-only, ~10s) --")
    if not os.path.exists(SNAPSHOT_SCRIPT):
        print("Missing: %s" % SNAPSHOT_SCRIPT)
        if pause:
            input("\nPress Enter to return to menu...")
        return 1
    try:
        rc = subprocess.run(
            [sys.executable, SNAPSHOT_SCRIPT, "--scratch-seconds", "10"]).returncode
    except OSError as exc:
        print("Error: %s" % exc)
        rc = 1
    if pause:
        input("\nPress Enter to return to menu...")
    return rc


def run_stall_report(minutes=180, pause=True):
    """Why a chat hung: writer-mutex holders, read-pool ceiling, config in one view.

    Read-only. Answers the question the logs only hint at: a reader that cannot
    get one of the pool's connections takes the writer mutex instead, so its read
    blocks every write until it finishes.
    """
    print("\n-- Hermes stall report (read-only) --")
    if not os.path.exists(STALL_SCRIPT):
        print("Missing: %s" % STALL_SCRIPT)
        if pause:
            input("\nPress Enter to return to menu...")
        return 1
    try:
        rc = subprocess.run(
            [sys.executable, STALL_SCRIPT, "--minutes", str(minutes)]).returncode
    except OSError as exc:
        print("Error: %s" % exc)
        rc = 1
    if pause:
        input("\nPress Enter to return to menu...")
    return rc


def run_update_doctor(fix=False, assume_yes=False, relaunch=True, pause=True):
    """Diagnose a stuck/owed `hermes update`; --fix performs the recovery.

    Read-only by default. The report names the last hand-off stage, whether a
    completion child is running, its py-spy stack, and whether the step is the
    post-update ACL walk (upstream #143124). --fix kills the stuck tail, parks
    the marker, finishes the tail with that step skipped for one run, relaunches.
    """
    print("\n-- Hermes update doctor%s --" % (" (fix)" if fix else " (read-only)"), flush=True)
    if not os.path.exists(UPDATE_DOCTOR_SCRIPT):
        print("Missing: %s" % UPDATE_DOCTOR_SCRIPT)
        if pause:
            input("\nPress Enter to return to menu...")
        return 1
    argv = [sys.executable, UPDATE_DOCTOR_SCRIPT]
    if fix:
        argv.append("--fix")
        if assume_yes:
            argv.append("--yes")
        if not relaunch:
            argv.append("--no-relaunch")
    try:
        rc = subprocess.run(argv).returncode
    except OSError as exc:
        print("Error: %s" % exc)
        rc = 1
    if pause:
        input("\nPress Enter to return to menu...")
    return rc


def run_disk_report(extra_args=None, pause=True):
    """Bounded size report for HERMES_HOME plus the two safe prunes.

    Never deletes anything unless the forwarded flags include --apply with
    --prune-scratch or --pm-gc.
    """
    print("\n-- Hermes disk report --", flush=True)
    if not os.path.exists(DISK_SCRIPT):
        print("Missing: %s" % DISK_SCRIPT)
        if pause:
            input("\nPress Enter to return to menu...")
        return 1
    argv = [sys.executable, DISK_SCRIPT] + list(extra_args or [])
    try:
        rc = subprocess.run(argv).returncode
    except OSError as exc:
        print("Error: %s" % exc)
        rc = 1
    if pause:
        input("\nPress Enter to return to menu...")
    return rc


def disk_menu():
    answer = input("Prune old cache/scratch clones? [y/N]: ").strip().lower()
    if answer not in ("y", "yes"):
        run_disk_report(pause=True)
        return
    days = input("Keep scratch untouched for how many days? [7]: ").strip() or "7"
    run_disk_report(["--prune-scratch", days], pause=True)
    confirm = input("Delete the entries listed above? [y/N]: ").strip().lower()
    if confirm in ("y", "yes"):
        run_disk_report(["--prune-scratch", days, "--apply"], pause=True)
    else:
        input("\nNothing deleted. Press Enter to return to menu...")


def run_maintenance(stop_gateway=False, purge_days=0, dry_run=False, interactive=True):
    """Archive old machine sessions, optionally prune, optimize, then snapshot.

    Nothing is deleted unless *purge_days* > 0, and even then only archived
    cron/subagent/kanban rows.
    """
    if interactive:
        print("\n-- Hermes maintenance --")
        print("Archives: cron/subagent > 2d, kanban > 3d, everything else > 7d.")
        print("Archive is reversible: rows stay in state.db, sessions leave the open list.")
        answer = input("Stop the gateway so optimize can run (VACUUM)? [y/N]: ").strip().lower()
        stop_gateway = answer in ("y", "yes")
    if not os.path.exists(MAINTENANCE_SCRIPT):
        print("Missing: %s" % MAINTENANCE_SCRIPT)
        return 1
    argv = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
            "-File", MAINTENANCE_SCRIPT]
    if stop_gateway:
        argv.append("-StopGateway")
    if purge_days:
        argv += ["-PurgeDays", str(int(purge_days))]
    if dry_run:
        argv.append("-DryRun")
    print("\nRunning: %s" % " ".join(argv))
    try:
        rc = subprocess.run(argv).returncode
    except OSError as exc:
        print("Error: %s" % exc)
        return 1
    print("\nLog: %s" % os.path.join(HERMES_HOME, "maintenance", "maintenance.log"))
    return rc


def maintenance_menu():
    run_maintenance(interactive=True)
    input("\nPress Enter to return to menu...")


# --- archive / history / restore -----------------------------------------------
HISTORY_FILE = os.path.join(HERMES_HOME, "maintenance", "history.jsonl")
EXPORT_ROOT = os.path.join(HERMES_HOME, "maintenance", "exports")
BACKUP_ROOT = os.path.join(HERMES_HOME, "backups")
STATE_DB = os.path.join(HERMES_HOME, "state.db")


def record_history(action, **fields):
    """Append one JSON line so an agent can read what happened and where the data is."""
    try:
        os.makedirs(os.path.dirname(HISTORY_FILE), exist_ok=True)
        entry = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "action": action}
        entry.update(fields)
        with open(HISTORY_FILE, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError as exc:
        print("warning: could not write history: %s" % exc)


def _archived_count():
    try:
        con = sqlite3.connect("file:%s?mode=ro" % STATE_DB.replace("\\", "/"),
                              uri=True, timeout=10)
        try:
            return con.execute(
                "SELECT count(*) FROM sessions WHERE COALESCE(archived,0) <> 0").fetchone()[0]
        finally:
            con.close()
    except (sqlite3.Error, OSError):
        return None


def archive_sessions(days, dry_run=False, sources=None, pause=True):
    """Archive sessions older than *days* (per source first, then the rest).

    Hermes' ``sessions archive`` drops rows out of the open list without deleting
    them; there is no unarchive command in the CLI, so ``hermesm restore`` flips the
    flag back. Every run is recorded in maintenance/history.jsonl.
    """
    before = _archived_count()
    runs = []
    for source in (sources or []):
        # Machine runs rarely record an end, so they stay "open" forever; include-open
        # only ever applies to an explicit source list, never to the human sweep.
        runs.append((["sessions", "archive", "--source", source,
                      "--older-than", "%dd" % days, "--include-open", "--yes"], source))
    if not sources:
        runs.append((["sessions", "archive", "--older-than", "%dd" % days, "--yes"], None))
    if dry_run:
        runs = [([a for a in argv if a != "--yes"] + ["--dry-run"], src)
                for argv, src in runs]
    print("\n-- archive sessions older than %d day(s)%s --"
          % (days, " (DRY RUN)" if dry_run else ""))
    for argv, _source in runs:
        print("\n$ hermes %s" % " ".join(argv))
        try:
            proc = subprocess.run(["hermes"] + argv, capture_output=True, text=True,
                                  timeout=1800)
        except (OSError, subprocess.SubprocessError) as exc:
            print("  error: %s" % exc)
            if pause:
                input("\nPress Enter to return to menu...")
            return 1
        lines = [l for l in (proc.stdout or "").strip().splitlines() if l.strip()]
        for line in lines[-2:]:
            print("  " + line)
        if proc.returncode != 0:
            print("  exit=%d" % proc.returncode)
    after = _archived_count()
    delta = None if (before is None or after is None) else after - before
    record_history("archive", days=days, sources=list(sources or []), dry_run=dry_run,
                   archived_before=before, archived_after=after, newly_archived=delta)
    print("\narchived total: %s -> %s (newly archived: %s)"
          % (before, after, delta))
    if dry_run:
        print("dry run: nothing changed")
    if pause:
        input("\nPress Enter to return to menu...")
    return 0


def _dir_stats(path):
    total = files = 0
    for root, _dirs, names in os.walk(path):
        for name in names:
            try:
                total += os.path.getsize(os.path.join(root, name))
                files += 1
            except OSError:
                continue
    return total, files


def history_report(pause=True):
    """Where the archives are, what was archived when, and how to restore."""
    print("\n" + "=" * 64)
    print("  Archive history, backups and restore")
    print("=" * 64)
    print("  Hermes home : %s" % HERMES_HOME)
    print("  Store       : %s" % STATE_DB)
    print("  History log : %s" % HISTORY_FILE)
    entries = []
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, encoding="utf-8") as fh:
            for line in fh:
                try:
                    entries.append(json.loads(line))
                except ValueError:
                    continue
    print("\n-- archive actions (oldest first) --")
    if not entries:
        print("  (none recorded yet)")
    for entry in entries[-12:]:
        print("  %s  %-8s days=%s sources=%s newly_archived=%s%s" % (
            entry.get("at", "?"), entry.get("action", "?"), entry.get("days", "-"),
            ",".join(entry.get("sources") or []) or "all",
            entry.get("newly_archived", "-"),
            "  (dry run)" if entry.get("dry_run") else ""))
    print("\n-- export / backup directories --")
    found = False
    for root in (EXPORT_ROOT, BACKUP_ROOT):
        if not os.path.isdir(root):
            continue
        for name in sorted(os.listdir(root)):
            path = os.path.join(root, name)
            if not os.path.isdir(path):
                continue
            found = True
            size, files = _dir_stats(path)
            extra = ""
            manifest = os.path.join(path, "manifest.json")
            if os.path.exists(manifest):
                try:
                    with open(manifest, encoding="utf-8") as fh:
                        data = json.load(fh)
                    extra = "  sessions=%s failures=%s" % (
                        data.get("sessions"), data.get("failures"))
                except ValueError:
                    extra = "  (manifest unreadable)"
            print("  %s  %.1f MB  %d files%s" % (path, size / 1048576.0, files, extra))
    if not found:
        print("  (none yet — run: hermesm maintenance, or")
        print("   python maintenance/export_archived_sessions.py --days 2)")
    print("\n-- how to restore --")
    print("  Archived sessions are hidden, not deleted. The Hermes CLI has no unarchive")
    print("  command (`sessions archive --help` offers no undo, `sessions list` has no")
    print("  --include-archived), so restore one session by clearing the flag:")
    print("      hermesm restore <session-id>")
    print("  which sets sessions.archived=0 and auto_archived=0 in state.db.")
    print("  A purged session is recoverable from its export: every message row is in")
    print("  maintenance/exports/<stamp>/<source>/<id>.jsonl.gz, with per-session counts")
    print("  and sha256 in manifest.json. `hermes sessions import` only accepts")
    print("  Claude/Codex JSONL, so replay those rows into state.db (column set is in")
    print("  export_archived_sessions.py).")
    if pause:
        input("\nPress Enter to return to menu...")
    return 0


def restore_session(session_id, pause=True):
    """Clear archived/auto_archived for one session so it reappears in the list."""
    print("\n-- restore %s --" % session_id)
    try:
        con = sqlite3.connect(STATE_DB, timeout=20)
        con.execute("PRAGMA busy_timeout=15000")
        row = con.execute(
            "SELECT COALESCE(archived,0), COALESCE(auto_archived,0), COALESCE(title,'')"
            " FROM sessions WHERE id = ?", (session_id,)).fetchone()
        if row is None:
            con.close()
            print("no such session id")
            if pause:
                input("\nPress Enter to return to menu...")
            return 1
        print("  before: archived=%s auto_archived=%s title=%r" % row)
        con.execute("UPDATE sessions SET archived = 0, auto_archived = 0 WHERE id = ?",
                    (session_id,))
        con.commit()
        after = con.execute(
            "SELECT COALESCE(archived,0) FROM sessions WHERE id = ?",
            (session_id,)).fetchone()[0]
        con.close()
        print("  after : archived=%s — it should appear in `hermes sessions list`" % after)
        record_history("restore", session_id=session_id, archived_after=after)
    except sqlite3.Error as exc:
        print("  error: %s (is the gateway holding the store? try again)" % exc)
        if pause:
            input("\nPress Enter to return to menu...")
        return 1
    if pause:
        input("\nPress Enter to return to menu...")
    return 0


def _session_row(session_id):
    con = sqlite3.connect("file:%s?mode=ro" % STATE_DB.replace("\\", "/"),
                          uri=True, timeout=10)
    try:
        con.row_factory = sqlite3.Row
        return con.execute(
            "SELECT id, title, started_at, source, cwd FROM sessions WHERE id = ?",
            (session_id,)).fetchone()
    finally:
        con.close()


def build_digest(session_id, tail=20, max_chars=6000):
    """Head + tail digest of a session, sized to fit comfortably in a new session."""
    row = _session_row(session_id)
    if row is None:
        return None, None
    con = sqlite3.connect("file:%s?mode=ro" % STATE_DB.replace("\\", "/"),
                          uri=True, timeout=15)
    try:
        con.row_factory = sqlite3.Row
        first = con.execute(
            "SELECT content FROM messages WHERE session_id = ? AND role = 'user'"
            " ORDER BY rowid LIMIT 1", (session_id,)).fetchone()
        total = con.execute(
            "SELECT count(*) FROM messages WHERE session_id = ?", (session_id,)).fetchone()[0]
        rows = con.execute(
            "SELECT role, content FROM messages WHERE session_id = ?"
            " AND role IN ('user','assistant') AND COALESCE(content,'') <> ''"
            " ORDER BY rowid DESC LIMIT ?", (session_id, tail * 2)).fetchall()
    finally:
        con.close()
    started = time.strftime("%Y-%m-%d", time.localtime(row["started_at"] or 0))
    parts = [
        "[Continued conversation: %r, started %s, %d messages in the original.]"
        % (row["title"] or session_id, started, total),
        "",
        "Opening request:",
        (first["content"] if first else "(none)").strip()[:800],
        "",
        "Most recent exchange (oldest first):",
    ]
    for item in reversed(rows):
        who = "User" if item["role"] == "user" else "Assistant"
        parts.append("%s: %s" % (who, " ".join((item["content"] or "").split())[:400]))
    digest = "\n".join(parts)
    if len(digest) > max_chars:
        digest = digest[:max_chars] + "\n[...truncated digest...]"
    return digest, row


def split_session(session_id, tail=20, pause=True):
    """Seed a fresh, small session with a digest, then archive the oversized one.

    Hermes can only summarise a session while a turn runs in it, and `--resume` is
    rejected by this build's gateway (invalid_params), so the continuation is created
    by opening a new session whose first message carries the digest. The original is
    archived (hidden, not deleted) and can be brought back with `hermesm restore`.
    """
    print("\n-- split %s --" % session_id)
    digest, row = build_digest(session_id, tail=tail)
    if digest is None:
        print("  no such session")
        if pause:
            input("\nPress Enter to return to menu...")
        return 1
    print("  digest: %d chars from %r" % (len(digest), row["title"]))
    prompt = digest + ("\n\nAcknowledge this handoff in one short line and wait for my "
                       "next instruction. Do not call any tools.")
    print("  creating continuation session ...")
    # Sessions are workspace-scoped, so seed the continuation from the original's cwd;
    # otherwise it lands in whatever workspace this menu was launched from.
    cwd = row["cwd"] if "cwd" in row.keys() else None
    argv = ["hermes", "-z", prompt] + (["--in", cwd] if cwd and os.path.isdir(cwd) else [])
    print("  workspace: %s" % (cwd or "(menu cwd)"))
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=900)
    except (OSError, subprocess.SubprocessError) as exc:
        print("  error: %s" % exc)
        if pause:
            input("\nPress Enter to return to menu...")
        return 1
    reply = " ".join((proc.stdout or "").split())[:160]
    print("  reply: %s" % (reply or "(none)"))
    if proc.returncode != 0:
        print("  hermes exited %d — nothing archived" % proc.returncode)
        if pause:
            input("\nPress Enter to return to menu...")
        return 1
    con = sqlite3.connect("file:%s?mode=ro" % STATE_DB.replace("\\", "/"),
                          uri=True, timeout=10)
    try:
        new_id = con.execute(
            "SELECT id FROM sessions WHERE id <> ? ORDER BY started_at DESC LIMIT 1",
            (session_id,)).fetchone()[0]
    finally:
        con.close()
    # sessions.title is UNIQUE, so the short id keeps a re-split from colliding with an
    # earlier continuation of the same chat (and makes two continuations distinguishable).
    title = "%s — continued %s (%s)" % (row["title"] or session_id[:12],
                                         time.strftime("%Y-%m-%d"), new_id[:6])
    # `sessions rename` silently no-ops for a session created by a one-shot run, so the
    # title is written directly below with the rest of the continuation's metadata.
    print("  continuation: %s (%r)" % (new_id, title))
    try:
        con = sqlite3.connect(STATE_DB, timeout=20)
        con.execute("PRAGMA busy_timeout=15000")
        con.execute("UPDATE sessions SET archived = 1 WHERE id = ?", (session_id,))
        # A one-shot `hermes -z` run leaves last_activity_at empty, which sorts the
        # continuation to the bottom of the list instead of next to the chats it
        # continues. Stamp it so it shows up at the top where it is expected.
        con.execute("UPDATE sessions SET last_activity_at = strftime('%s','now') WHERE id = ?",
                    (new_id,))
        # `hermes -z` records the run as source='oneshot', which `sessions list` (and the
        # desktop list) filter out by default — the continuation would be invisible. Make
        # it a normal local chat, which is what it is.
        con.execute("UPDATE sessions SET source = 'local', created_source = 'local',"
                    " title = ?, title_source = 'manual' WHERE id = ?", (title, new_id))
        con.commit()
        con.close()
        print("  original archived (hidden, not deleted): %s" % session_id)
    except sqlite3.Error as exc:
        print("  warning: could not archive the original: %s" % exc)
    record_history("split", original=session_id, continuation=new_id, tail=tail,
                   digest_chars=len(digest), original_title=row["title"])
    if pause:
        input("\nPress Enter to return to menu...")
    return 0


def archive_7d():
    archive_sessions(7)


def archive_72h():
    archive_sessions(3)


# --- COMS submenu -------------------------------------------------------------

def coms_launch_dashboard():
    """Start the stdlib COMS web dashboard and open the browser."""
    print("\n-- Launch COMS web dashboard --")
    url = dashboard_url(DASHBOARD_PORT)
    print("Dashboard: " + url)
    dashboard_script = os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "coms_dashboard.py")
    try:
        subprocess.Popen(
            [sys.executable, dashboard_script, "--port", str(DASHBOARD_PORT)])
        print("Started in a separate window. Close that window to stop it.")
    except OSError as exc:
        print("Could not start the dashboard: %s" % exc)
    input("\nPress Enter to return to menu...")


def coms_list_topics_menu():
    print("\n-- COMS topics (read-only) --")
    prefix = input("Prefix filter (Enter for all): ").strip()
    try:
        topics = list_topics(prefix or None)
    except ComsUnavailable as exc:
        print(exc)
        input("\nPress Enter to return to menu...")
        return
    if not topics:
        print("(no topics matched)")
    else:
        for item in topics[:200]:
            size = "%d B" % item["size"] if item["size"] else "empty"
            print("  %-72s %10s" % (item["topic"], size))
        if len(topics) > 200:
            print("  … and %d more (use a prefix filter to narrow)" % (len(topics) - 200))
    input("\nPress Enter to return to menu...")


def coms_read_note_menu():
    print("\n-- Read a COMS note --")
    topic = input("Topic: ").strip()
    if not topic:
        print("no topic given")
        input("\nPress Enter to return to menu...")
        return
    body, err = read_note(topic)
    if err:
        print(err)
    else:
        print(body)
    input("\nPress Enter to return to menu...")


def coms_add_message_menu():
    print("\n-- Post a message to COMS (explicit, retained) --")
    topic = input("Topic: ").strip()
    if not topic:
        print("no topic given")
        input("\nPress Enter to return to menu...")
        return
    message = input("Message: ")
    print("Sending retained message to %s ..." % topic)
    ok, out = send_message(topic, message)
    print(out)
    input("\nPress Enter to return to menu...")


def coms_check_menu():
    print(coms_check_text())
    input("\nPress Enter to return to menu...")


coms_items = [
    {
        "label": "Launch COMS web dashboard",
        "cmd": "hermesm coms-dashboard  (stdlib server on 127.0.0.1:8787)",
        "handler": coms_launch_dashboard,
    },
    {
        "label": "List COMS topics/notes (read-only)",
        "cmd": "hermesm coms-topics [prefix]",
        "handler": coms_list_topics_menu,
    },
    {
        "label": "Read a note (prompt for topic)",
        "cmd": "hermesm coms-note <topic>",
        "handler": coms_read_note_menu,
    },
    {
        "label": "Add / post a message to COMS (explicit, retained)",
        "cmd": "hermesm coms-add <topic> <message>",
        "handler": coms_add_message_menu,
    },
    {
        "label": "Check COMS health / errors",
        "cmd": "hermesm coms-check  (broker reachability + coms guard)",
        "handler": coms_check_menu,
    },
]


def coms_menu():
    """Nested COMS submenu (rendered by the existing run_menu loop)."""
    run_menu("COMS Menu", coms_items)


def main():
    args = [a for a in sys.argv[1:]]
    if args:
        command = args[0].strip().lower()
        if command in ("fix-whatsapp", "fixwhatsapp", "whatsapp-fix"):
            restart = any(a in ("-r", "--restart") for a in args[1:])
            raise SystemExit(0 if fix_whatsapp(restart=restart, interactive=False) else 1)
        if command in ("health", "snapshot"):
            raise SystemExit(0 if run_health_snapshot(pause=False) == 0 else 1)
        if command in ("stalls", "stall", "locks"):
            minutes = 180
            if "--minutes" in args:
                index = args.index("--minutes")
                if index + 1 < len(args):
                    try:
                        minutes = int(args[index + 1])
                    except ValueError:
                        print("--minutes needs a whole number of minutes")
                        raise SystemExit(2)
            raise SystemExit(0 if run_stall_report(minutes=minutes, pause=False) == 0 else 1)
        if command in ("update-doctor", "updatedoctor", "update-status", "stuck-update"):
            fix = "--fix" in args
            return_code = run_update_doctor(
                fix=fix,
                assume_yes="--yes" in args,
                relaunch="--no-relaunch" not in args,
                pause=False,
            )
            raise SystemExit(return_code)
        if command in ("disk", "disk-report", "space"):
            forwarded = [a for a in args[1:] if a.startswith("--") or a.replace(".", "").isdigit()]
            raise SystemExit(run_disk_report(forwarded, pause=False))
        if command in ("ai", "ai-status", "local-ai", "models"):
            script = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                  "maintenance", "ai_status.py")
            forwarded = [x for x in args[1:] if x.startswith("--") or x.isdigit()]
            raise SystemExit(subprocess.run([sys.executable, script] + forwarded).returncode)
        if command in ("maintenance", "maint"):
            purge_days = 0
            if "--purge-days" in args:
                index = args.index("--purge-days")
                try:
                    purge_days = int(args[index + 1])
                except (IndexError, ValueError):
                    print("--purge-days needs a number of days")
                    raise SystemExit(2)
            rc = run_maintenance(
                stop_gateway="--stop-gateway" in args,
                purge_days=purge_days,
                dry_run="--dry-run" in args,
                interactive=False,
            )
            raise SystemExit(0 if rc == 0 else 1)
        if command in ("archive", "archive-7d", "archive-72h"):
            days = 7
            if command == "archive-72h":
                days = 3
            if "--days" in args:
                index = args.index("--days")
                try:
                    days = int(args[index + 1])
                except (IndexError, ValueError):
                    print("--days needs a number of days")
                    raise SystemExit(2)
            sources = None
            if "--sources" in args:
                index = args.index("--sources")
                try:
                    sources = [s.strip() for s in args[index + 1].split(",") if s.strip()]
                except IndexError:
                    print("--sources needs a comma-separated list")
                    raise SystemExit(2)
            rc = archive_sessions(days, dry_run="--dry-run" in args, sources=sources,
                                  pause=False)
            raise SystemExit(0 if rc == 0 else 1)
        if command in ("split", "continue"):
            if len(args) < 2:
                print("Usage: hermesm split <session-id> [--tail N]")
                raise SystemExit(2)
            tail = 20
            if "--tail" in args:
                index = args.index("--tail")
                try:
                    tail = int(args[index + 1])
                except (IndexError, ValueError):
                    print("--tail needs a number")
                    raise SystemExit(2)
            raise SystemExit(split_session(args[1], tail=tail, pause=False))
        if command in ("history", "archives"):
            raise SystemExit(history_report(pause=False))
        if command in ("restore", "unarchive"):
            if len(args) < 2:
                print("Usage: hermesm restore <session-id>")
                raise SystemExit(2)
            raise SystemExit(restore_session(args[1], pause=False))
        if command in ("coms-menu", "coms_menu"):
            coms_menu()
            raise SystemExit(0)
        if command in ("coms-dashboard", "coms_dashboard"):
            port = DASHBOARD_PORT
            if "--port" in args:
                index = args.index("--port")
                try:
                    port = int(args[index + 1])
                except (IndexError, ValueError):
                    print("--port needs a port number")
                    raise SystemExit(2)
            start_dashboard(port, open_browser="--no-browser" not in args)
            raise SystemExit(0)
        if command in ("coms-topics", "coms_topics"):
            prefix = None
            if len(args) > 1 and not args[1].startswith("-"):
                prefix = args[1]
            try:
                topics = list_topics(prefix)
            except ComsUnavailable as exc:
                print(exc)
                raise SystemExit(1)
            for item in topics:
                size = "%d B" % item["size"] if item["size"] else "empty"
                print("%-72s %10s" % (item["topic"], size))
            raise SystemExit(0)
        if command in ("coms-note", "coms_note"):
            if len(args) < 2:
                print("Usage: hermesm coms-note <topic>")
                raise SystemExit(2)
            body, err = read_note(args[1])
            if err:
                print(err)
                raise SystemExit(1)
            print(body)
            raise SystemExit(0)
        if command in ("coms-add", "coms_add"):
            if len(args) < 3:
                print("Usage: hermesm coms-add <topic> <message>")
                raise SystemExit(2)
            message = " ".join(args[2:])
            ok, out = send_message(args[1], message)
            print(out)
            raise SystemExit(0 if ok else 1)
        if command in ("coms-check", "coms_check"):
            print(coms_check_text())
            raise SystemExit(0)
        if command in ("-h", "--help", "help"):
            print("Usage: hermesm [COMMAND]")
            print("  (no arguments)           interactive menu")
            print("  health                   read-only store/log snapshot (~10s)")
            print("  stalls [--minutes N]     why a chat hung: mutex holders, pool ceiling (180)")
            print("  update-doctor            is an update stuck/owed? stage, marker, stack, stamp")
            print("     --fix [--yes]         recover: kill the stuck tail, finish it, relaunch")
            print("     --no-relaunch         with --fix, do not start the Desktop afterwards")
            print("  disk [--budget S]        bounded HERMES_HOME size report (default 90s)")
            print("     --prune-scratch N     list cache/scratch entries untouched for N days")
            print("     --pm-gc               run `hermes pm gc` (drops unreferenced tool versions)")
            print("     --apply               with the two flags above, actually delete/run")
            print("  maintenance [flags]      archive old sessions, optimize, snapshot")
            print("     --dry-run             show what would be archived, change nothing")
            print("     --stop-gateway        stop the gateway so optimize can VACUUM")
            print("     --purge-days N        delete archived machine rows older than N days")
            print("  archive --days N         archive sessions older than N days (7d preset)")
            print("  archive-7d               archive sessions older than 7 days")
            print("  archive-72h              archive sessions older than 72 hours (aggressive)")
            print("     --dry-run             preview; --sources cron,subagent limits the sources")
            print("  history                  archive log, backup paths, restore steps")
            print("  restore <session-id>     clear the archived flag so a session comes back")
            print("  split <session-id>       seed a small continuation from a huge session")
            print("     --tail N              messages of recent context to carry over (20)")
            print("  fix-whatsapp [--restart] repair PM npm, bridge deps, dependency stamp")
            print("  coms-menu               open the nested COMS submenu")
            print("  coms-dashboard          start the web dashboard + open the browser")
            print("     --no-browser         with coms-dashboard, do not open a browser")
            print("     --port N             dashboard port (default 8787)")
            print("  coms-topics [prefix]    list COMS retained notes/topics (read-only)")
            print("  coms-note <topic>       read one COMS note")
            print("  coms-add <topic> <msg>  post a message to COMS (explicit, retained)")
            print("  coms-check              COMS health / error check (broker + coms guard)")
            print("Helper doc: " + WHATSAPP_HELPER_DOC)
            return
        print("Unknown command: %s" % args[0])
        print("Usage: hermesm [health|stalls|update-doctor|disk|maintenance|fix-whatsapp|coms-menu|coms-check] [-h]")
        raise SystemExit(2)
    items = [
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
            "label": "Hermes health snapshot (read-only, ~10s)",
            "cmd": "hermesm health  (store size, huge sessions, mutex warnings, scratch size)",
            "handler": run_health_snapshot,
        },
        {
            "label": "Hermes update doctor (is an update stuck? why?)",
            "cmd": "hermesm update-doctor  (last stage, marker, tail stack, install stamp)",
            "handler": lambda: run_update_doctor(pause=True),
        },
        {
            "label": "Hermes disk report (bounded size, safe prune of old scratch)",
            "cmd": "hermesm disk [--prune-scratch N] [--pm-gc] [--apply]",
            "handler": disk_menu,
        },
        {
            "label": "Hermes maintenance (archive old sessions, optimize, snapshot)",
            "cmd": "hermesm maintenance [--stop-gateway] [--dry-run] [--purge-days N]",
            "handler": maintenance_menu,
        },
        {
            "label": "Archive sessions older than 7 days",
            "cmd": "hermes sessions archive --older-than 7d --yes  (hidden, not deleted)",
            "handler": archive_7d,
        },
        {
            "label": "Archive sessions older than 72 hours (aggressive)",
            "cmd": "hermes sessions archive --older-than 3d --yes  (hidden, not deleted)",
            "handler": archive_72h,
        },
        {
            "label": "Archive history, backup paths and restore steps",
            "cmd": "hermesm history  (maintenance/history.jsonl + exports + restore how-to)",
            "handler": history_report,
        },
        {
            "label": "COMS - view/monitor the inter-agent bus",
            "cmd": "hermesm coms-menu  (submenu: dashboard, topics, notes, send, health)",
            "handler": coms_menu,
        },
    ]
    run_menu("Hermes Menu", items)


if __name__ == "__main__":
    main()
