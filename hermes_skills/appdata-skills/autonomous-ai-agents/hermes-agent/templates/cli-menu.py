#!/usr/bin/env python3
"""CLI wrapper menu for repeated Hermes Agent operations.

Copy this file, edit MENU_ITEMS to match the Hermes commands you run most
often, then run:

    python cli_menu.py
"""

import socket
import subprocess
import time

API_PORT = 8642


def print_menu(title, items):
    """Print a numbered menu."""
    print("\n" + "=" * 40)
    print("  " + title)
    print("=" * 40)
    for idx, (label, _) in enumerate(items, start=1):
        print(f"  [{idx}] {label}")
    print("  [0] Exit")
    print("=" * 40)


def port_listening(port, host="127.0.0.1", timeout=0.5):
    """Return True when host:port accepts TCP connections right now."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except (ConnectionRefusedError, OSError, TimeoutError):
        return False


def wait_for_port_listening(port, timeout=30, host="127.0.0.1"):
    """Poll host:port until it accepts connections or timeout seconds pass."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if port_listening(port, host):
            return True
        time.sleep(1)
    return False


def run_hermes_command(args, label):
    """Run a Hermes CLI command with captured output, timeout, then wait for Enter."""
    print(f"\n-- {label} --")
    print(f"Launching: hermes {' '.join(args)}")
    try:
        result = subprocess.run(["hermes"] + args, capture_output=True, text=True, timeout=120)
        out = (result.stdout or "").strip()
        err = (result.stderr or "").strip()
        if out:
            print(out)
        if err:
            print(err)
        if result.returncode not in (0, 1):
            print(f"Error: {label} exited with code {result.returncode}")
    except FileNotFoundError:
        print("Error: 'hermes' command not found. Install Hermes Agent first.")
    except subprocess.TimeoutExpired:
        print(f"Error: {label} timed out after 120s.")
    input("\nPress Enter to return to menu...")


def run_gateway_command(args, label):
    """Run a gateway action with port-conflict check before and verification after."""
    print(f"\n-- {label} --")
    print(f"Launching: hermes {' '.join(args)}")
    is_restart = len(args) >= 2 and args[0] == "gateway" and args[1] == "restart"
    if is_restart:
        print("-- Port conflict check --")
        if port_listening(API_PORT):
            print(f"WARNING: port {API_PORT} is still listening — the old gateway may not have drained.")
        else:
            print(f"Port {API_PORT} is free. Safe to restart.")
    run_hermes_command(args, label)
    if is_restart:
        print("\n-- Post-restart verification --")
        if wait_for_port_listening(API_PORT, timeout=30):
            print(f"✓ API server listening on http://127.0.0.1:{API_PORT}")
        else:
            print(f"✗ API server NOT listening on http://127.0.0.1:{API_PORT} after 30s")
            print("The restart may have failed. Check gateway.log for details.")


def run_menu(title, items):
    """Run the menu loop until the user exits."""
    while True:
        print_menu(title, items)
        choice = input("Select an option: ").strip()
        if not choice.isdigit():
            print("Invalid input. Enter a number.")
            continue
        choice = int(choice)
        if choice == 0:
            print("Goodbye!\n")
            return False
        if 1 <= choice <= len(items):
            label, spec = items[choice - 1]
            args, display_label = spec
            if label.startswith("Restart"):
                run_gateway_command(args, label)
            else:
                run_hermes_command(args, label)
        else:
            print("Option out of range. Try again.")


# Edit this list to match the Hermes commands you run repeatedly.
# Each entry: (menu label, ([hermes args], display label))
MENU_ITEMS = [
    ("Run Hermes Dashboard", (["dashboard", "--host", "0.0.0.0"], "Hermes Dashboard")),
    ("Restart Hermes Gateway (default)", (["-p", "default", "gateway", "restart"], "Hermes Gateway Restart")),
    ("Run Hermes Gateway", (["gateway", "run", "--replace"], "Hermes Gateway")),
]


def main():
    items = [(label, spec) for label, spec in MENU_ITEMS]
    run_menu("Hermes CLI Menu", items)


if __name__ == "__main__":
    main()
