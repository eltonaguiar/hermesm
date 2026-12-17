"""OpenHands server manager — launch, stop, or restart the OpenHands server.

Usage:
    python tools/openhands_server_manager.py          # interactive: launch or ask stop/restart
    python tools/openhands_server_manager.py --start  # start if not running
    python tools/openhands_server_manager.py --stop   # stop if running
    python tools/openhands_server_manager.py --restart# stop then start
    python tools/openhands_server_manager.py --status # print running status only

Defaults:
    Port: 8000 (Agent Canvas ingress; override with --port)
    Host: 0.0.0.0
    Install in the active venv if `openhands` is not importable.

Note: On Windows with Agent Canvas, the OpenHands ingress serves port 8000
(GET /health and GET /server_info answer without auth); that is what status checks.
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

DEFAULT_PORT = 8000
# Agent Canvas/OpenHands ingress answers on port 8000 (same as DEFAULT_PORT)
AGENT_CANVAS_PORT = 8000
DEFAULT_HOST = "127.0.0.1"
OPENHANDS_CMD = ["openhands-server"]
OPENHANDS_MODULE_CMD = ["-m", "openhands.server"]
HEALTH_PATH = "/api/health"  # OpenHands exposes a health endpoint
# Agent Canvas's ingress answers these without auth and names the service:
#   GET /health       -> 200 {"status":"ok"}
#   GET /server_info  -> 200 {"title":"OpenHands Agent Server", ...}
CANVAS_HEALTH_PATH = "/health"
CANVAS_INFO_PATH = "/server_info"

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def is_port_in_use(port: int, host: str = DEFAULT_HOST) -> bool:
    """Return True if something is listening on port."""
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1.0)
        return s.connect_ex((host, port)) == 0


def is_agent_canvas(port: int = AGENT_CANVAS_PORT) -> bool:
    """True only when Agent Canvas/OpenHands actually answers on *port*.

    Do NOT accept "anything is listening": port 8000 is often held by another
    process (e.g. a different dev server), and a blind port check marked
    OpenHands as running on the wrong port. Probe the auth-free endpoints
    the ingress serves: /health returns {"status":"ok"} and /server_info
    returns the service title.
    """
    import urllib.request

    if not is_port_in_use(port):
        return False
    try:
        with urllib.request.urlopen(
            f"http://{DEFAULT_HOST}:{port}{CANVAS_HEALTH_PATH}", timeout=3.0
        ) as resp:
            if resp.status == 200:
                body = resp.read().decode("utf-8", "replace")
                if '"status"' in body and "ok" in body:
                    return True
    except Exception:
        pass
    try:
        with urllib.request.urlopen(
            f"http://{DEFAULT_HOST}:{port}{CANVAS_INFO_PATH}", timeout=3.0
        ) as resp:
            if resp.status == 200:
                body = resp.read().decode("utf-8", "replace")
                if "openhands" in body.lower() or "agent server" in body.lower():
                    return True
    except Exception:
        pass
    return False


def is_openhands_running(port: int = DEFAULT_PORT) -> bool:
    """Return True if OpenHands server appears to be running on port.
    
    On Agent Canvas, OpenHands is served on port 8000 via the ingress gateway.
    This function first checks port 8000, then falls back to the specified port.
    """
    # First check port 8000 (Agent Canvas ingress / OpenHands frontend)
    if is_agent_canvas(AGENT_CANVAS_PORT):
        return True
    
    # Fall back to the specified port
    if not is_port_in_use(port):
        return False
    try:
        import urllib.request

        req = urllib.request.Request(
            f"http://localhost:{port}{HEALTH_PATH}", method="GET"
        )
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            return resp.status == 200
    except Exception:
        # Port is in use but health check failed — could be another app,
        # or OpenHands still booting. Treat as "something is there."
        return True


def get_openhands_status(port: int = DEFAULT_PORT) -> int:
    """Print running status including Agent Canvas detection."""
    # First check if Agent Canvas really answers on port 8000
    if is_agent_canvas(AGENT_CANVAS_PORT):
        print(f"OpenHands server is running on port {AGENT_CANVAS_PORT} (via Agent Canvas ingress)")
        return 0
    
    # Fall back to checking the requested port (default 8000)
    if is_openhands_running(port):
        pid = find_openhands_process(port)
        pid_str = f" (pid={pid})" if pid else ""
        print(f"OpenHands server is running on port {port}{pid_str}")
        return 0
    if is_port_in_use(AGENT_CANVAS_PORT):
        print(f"OpenHands server is not running on port {port}.")
        print(f"Port {AGENT_CANVAS_PORT} is in use, but the service there did not answer as Agent Canvas/OpenHands.")
        return 1
    print(f"OpenHands server is not running on port {port}.")
    if port != AGENT_CANVAS_PORT:
        print(f"Note: Agent Canvas OpenHands is on port {AGENT_CANVAS_PORT} - check if that's running.")
    return 1


def find_openhands_process(port: int = DEFAULT_PORT) -> Optional[int]:
    """Return the PID of the process listening on port, or None."""
    try:
        import fuser  # type: ignore
    except ImportError:
        pass

    # Try fuser CLI first
    try:
        result = subprocess.run(
            ["fuser", f"{port}/tcp"], capture_output=True, text=True, timeout=5.0
        )
        if result.returncode == 0 and result.stdout.strip():
            pids = [int(p) for p in result.stdout.strip().split() if p.isdigit()]
            return pids[0] if pids else None
    except (FileNotFoundError, subprocess.TimeoutExpired, ValueError):
        pass

    # Fallback: scan /proc
    try:
        for proc_dir in Path("/proc").iterdir():
            if not proc_dir.name.isdigit():
                continue
            try:
                cmdline = (proc_dir / "cmdline").read_bytes().decode(
                    "utf-8", errors="replace"
                )
                if "openhands" in cmdline.lower() or "openhands-server" in cmdline:
                    return int(proc_dir.name)
            except (OSError, PermissionError, ValueError):
                continue
    except Exception:
        pass

    return None


def is_openhands_installed() -> bool:
    """Return True if the `openhands` package is importable."""
    return importlib.util.find_spec("openhands") is not None


def install_openhands(venv_python: str) -> bool:
    """Install openhands into the active venv. Returns True on success."""
    print("OpenHands is not installed. Installing into the venv…")
    try:
        subprocess.run(
            [venv_python, "-m", "pip", "install", "openhands"],
            check=True,
            timeout=300,
        )
        print("OpenHands installed successfully.")
        return True
    except subprocess.CalledProcessError as e:
        print(f"Failed to install OpenHands: {e}")
        return False
    except subprocess.TimeoutExpired:
        print("OpenHands installation timed out (>5 min).")
        return False


def _agent_canvas_exe() -> str:
    """Path to the Agent Canvas launcher, or "" when it is not installed."""
    import shutil
    exe = shutil.which("agent-canvas")
    if exe:
        return exe
    cand = os.path.join(os.environ.get("APPDATA", ""), "npm", "agent-canvas.cmd")
    return cand if os.path.isfile(cand) else ""


def start_openhands(port: int = DEFAULT_PORT, host: str = DEFAULT_HOST) -> Optional[subprocess.Popen]:
    """Launch OpenHands server as a subprocess. Returns the Popen handle.

    On this host the OpenHands server is the Agent Canvas stack (ingress on
    8000, agent-server on 18000).  There is no `openhands` Python package and
    no `openhands-server` command, so starting `python -m openhands.server`
    just stalled.  Launch `agent-canvas` instead when it is installed.
    """
    print(f"Starting OpenHands server on {host}:{port} …")
    canvas = _agent_canvas_exe()
    if canvas:
        proc = subprocess.Popen(
            [canvas],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        # The first start downloads the agent-server via uvx; allow 180s.
        for _ in range(180):
            time.sleep(1.0)
            if is_openhands_running(port) or is_agent_canvas(port):
                print(f"Agent Canvas (OpenHands) is running on http://{host}:{port}")
                return proc
        print("Agent Canvas did not answer on port %d within 180s. Check %s" % (port, os.path.expanduser("~/.openhands/agent-canvas/logs")))
        return proc

    env = os.environ.copy()
    env["PORT"] = str(port)
    env["HOST"] = host

    # Try the CLI entry point first, fall back to `python -m openhands.server`
    cmd = OPENHANDS_CMD
    try:
        subprocess.run(["which", "openhands-server"], capture_output=True, timeout=5.0)
    except FileNotFoundError:
        cmd = [sys.executable] + OPENHANDS_MODULE_CMD

    proc = subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    # Wait for it to become healthy
    for _ in range(30):  # up to ~30 seconds
        time.sleep(1.0)
        if is_openhands_running(port):
            print(f"OpenHands server is running on http://{host}:{port}")
            return proc
    print("OpenHands server did not become healthy in time. Check logs above.")
    return proc


def stop_openhands(port: int = DEFAULT_PORT) -> bool:
    """Stop the OpenHands server process. Returns True if stopped."""
    pid = find_openhands_process(port)
    if pid is None:
        print("No OpenHands process found to stop.")
        return False

    try:
        os.kill(pid, signal.SIGTERM)
        print(f"Sent SIGTERM to OpenHands process (pid={pid}).")
        # Wait up to 10 seconds for it to exit
        for _ in range(10):
            time.sleep(1.0)
            try:
                os.kill(pid, 0)  # check if still alive
            except ProcessLookupError:
                print("OpenHands process stopped.")
                return True
        # Force kill if still alive
        os.kill(pid, signal.SIGKILL)
        print("OpenHands process force-killed (SIGKILL).")
        return True
    except ProcessLookupError:
        print("OpenHands process already gone.")
        return True
    except PermissionError as e:
        print(f"Permission denied stopping process {pid}: {e}")
        return False
    except Exception as e:
        print(f"Error stopping OpenHands: {e}")
        return False


# ---------------------------------------------------------------------------
# Interactive prompt
# ---------------------------------------------------------------------------


def prompt_stop_or_restart() -> str:
    """Ask the user what to do when OpenHands is already running.

    Returns one of: 'stop', 'restart', 'keep'.
    """
    # Check if Agent Canvas is running first on port 8000
    if is_agent_canvas(AGENT_CANVAS_PORT):
        print(f"\nAgent Canvas server is running on port {AGENT_CANVAS_PORT}.")
        print("In Agent Canvas, the OpenHands server functionality is built-in.")
        print("No need to start/stop it separately.")
        return "keep"
    
    print(f"\nOpenHands server is on port {DEFAULT_PORT}.")
    while True:
        choice = input(
            "What would you like to do? [s]top / [r]estart / [k]eep running: "
        ).strip().lower()
        if choice in ("s", "stop"):
            return "stop"
        if choice in ("r", "restart"):
            return "restart"
        if choice in ("k", "keep", ""):
            return "keep"
        print("Please enter s/stop, r/restart, or k/keep.")


# ---------------------------------------------------------------------------
# Main entry points
# ---------------------------------------------------------------------------


def status() -> int:
    """Print running status including Agent Canvas detection."""
    return get_openhands_status()


def ensure_installed(venv_python: str) -> bool:
    """Ensure OpenHands is installed; install if missing."""
    if is_openhands_installed():
        return True
    return install_openhands(venv_python)


def start_if_not_running(venv_python: str, port: int = DEFAULT_PORT) -> int:
    """Start OpenHands if not running. Exit 0 on success, 1 on failure."""
    if is_agent_canvas(AGENT_CANVAS_PORT):
        print(f"Agent Canvas is running on port {AGENT_CANVAS_PORT}; OpenHands is built in. Not starting another server on port {port}.")
        return 0
    if is_openhands_running(port):
        print(f"OpenHands server is already running on port {port}.")
        return 0
    # Prefer the Agent Canvas launcher when present: `openhands` may be a
    # partial/stub package with no `openhands.server`, so ensure_installed()
    # would waste a `pip install openhands` before start_openhands() can run
    # `agent-canvas`. Only fall back to the Python package when it is absent.
    if _agent_canvas_exe():
        proc = start_openhands(port)
        return 0 if proc is not None else 1
    if not ensure_installed(venv_python):
        return 1
    proc = start_openhands(port)
    return 0 if proc is not None else 1


def stop_if_running(port: int = DEFAULT_PORT) -> int:
    """Stop OpenHands if running. Exit 0 on success, 1 on failure."""
    if not is_openhands_running():
        print("OpenHands server is not running.")
        return 0
    return 0 if stop_openhands(port) else 1


def restart(venv_python: str, port: int = DEFAULT_PORT) -> int:
    """Stop then start OpenHands."""
    stop_if_running(port)
    time.sleep(2.0)
    return start_if_not_running(venv_python, port)


def interactive(venv_python: str, port: int = DEFAULT_PORT) -> int:
    """Interactive mode: launch or ask stop/restart."""
    # First check if Agent Canvas server is running on port 8000
    if is_agent_canvas(AGENT_CANVAS_PORT):
        print(f"Agent Canvas server is running on port {AGENT_CANVAS_PORT}.")
        print("In Agent Canvas, the OpenHands server functionality is built-in.")
        print("No need to start/stop it separately. Exiting.")
        input("\nPress Enter to return to menu...")
        return 0
    
    if not is_openhands_running(port):
        print(f"OpenHands server is not running on port {port}. Launching…")
        return start_if_not_running(venv_python, port)

    # Already running — ask the user
    choice = prompt_stop_or_restart()
    if choice == "keep":
        print("Keeping OpenHands server running.")
        return 0
    if choice == "stop":
        return stop_if_running(port)
    # restart
    return restart(venv_python, port)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Launch, stop, or restart the OpenHands server."
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--start", action="store_true", help="Start if not running")
    group.add_argument("--stop", action="store_true", help="Stop if running")
    group.add_argument("--restart", action="store_true", help="Stop then start")
    group.add_argument("--status", action="store_true", help="Print status only")
    parser.add_argument(
        "--port", type=int, default=DEFAULT_PORT,
        help=f"Port OpenHands listens on (default: {DEFAULT_PORT})",
    )
    parser.add_argument(
        "--venv-python", default=sys.executable,
        help="Python interpreter to use for install/launch (default: current)",
    )
    args = parser.parse_args()

    venv_python = args.venv_python
    port = args.port

    if args.status:
        return get_openhands_status(port)
    if args.start:
        return start_if_not_running(venv_python, port)
    if args.stop:
        return stop_if_running(port)
    if args.restart:
        return restart(venv_python, port)

    # Default: interactive
    return interactive(venv_python, port)


if __name__ == "__main__":
    raise SystemExit(main())
