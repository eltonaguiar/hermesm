#!/usr/bin/env python3
"""Script to add OpenHands Server Management option to hermes_menu.py on Windows."""

import re
import sys

def add_openhands_option():
    # Read the hermes_menu.py file
    with open("hermes_menu.py", "r") as f:
        content = f.read()
    
    lines = content.split('\n')
    
    # Find the items list definition area - look for the menu items
    # Based on the menu shown, items are numbered [1] through [16]
    # We need to find where these are defined
    
    # Search for the pattern where menu items are configured
    # The menu seems to use an items list/dict passed to run_menu()
    # Let's find the line with "[16] Patch local mini-swe-agent" and add after it
    
    insert_line = -1
    for i, line in enumerate(lines):
        if re.search(r'^\s*\[\s*16\s*\]\s+Patch local mini-swe-agent', line):
            insert_line = i + 1
            print(f"Found [16] Patch local mini-swe-agent at line {i}")
            break
    
    if insert_line == -1:
        # Try broader search
        for i, line in enumerate(lines):
            if 'Patch local mini-swe-agent' in line:
                insert_line = i + 1
                print(f"Found Patch local mini-swe-agent at line {i}")
                break
    
    if insert_line == -1:
        print("Could not find insertion point")
        return False
    
    # Create the new menu option
    new_option = '    ["OpenHands Server Management", "python tools/openhands_server_manager.py", None],'
    
    # Check the format of existing items - they might be dicts or tuples
    # Look at a few lines before to understand the format
    for i in range(max(0, insert_line - 5), insert_line):
        if '[' in lines[i] and ']' in lines[i]:
            print(f"Context line {i}: {lines[i][:120]}")
    
    # Insert the new option
    lines.insert(insert_line, new_option)
    
    # Also need to update any max option number or menu display logic
    # But the menu seems to auto-detect from the items list
    
    new_content = '\n'.join(lines)
    
    # Write back
    with open("hermes_menu.py", "w") as f:
        f.write(new_content)
    
    print("Successfully added OpenHands Server Management option to hermes_menu.py")
    return True

if __name__ == "__main__":
    add_openhands_option()
