---
name: coms-path-backup
description: Save Windows PATH before COMS CLI changes for restore.
---

# PATH Backup — COMS PATH modification safety net

Backed up: 2026-12-21
Host: Windows 11, user zerou
Shell: bash (MSYS/Git bash)

## Full PATH before modification

/c/Users/zerou/bin:/usr/local/bin:/usr/bin:/bin:/opt/bin:/ucrt64/bin:/usr/bin:/bin:/c/Users/zerou/AppData/Local/hermes/hermes-agent/.hermes/bin:/c/Users/zerou/AppData/Local/hermes/installs/a8262fcfeeebccaf/environments/fdf6ec29869a483da42319324988ceb7/venv/Scripts:/c/Program Files/Eclipse Adoptium/jre-17.0.19.10-hotspot/bin:/c/Program Files/Meta Horizon/Support/oculus-runtime:/c/Windows/system32:/c/Windows:/c/Windows/System32/Wbem:/c/Windows/System32/WindowsPowerShell/v1.0:/c/Windows/System32/OpenSSH:/c/Program Files/Sunshine:/c/Program Files/Sunshine/tools:/c/ProgramData/chocolatey/bin:/c/Program Files/dotnet:/c/Program Files/NVIDIA Corporation/NVIDIA App/NvDLISR:/c/Program Files (x86)/NVIDIA Corporation/PhysX/Common:/c/windows/system32:/c/windows:/c/windows/System32/Wbem:/c/windows/System32/WindowsPowerShell/v1.0:/c/windows/System32/OpenSSH:/c/Program Files/cursor/resources/app/bin:/c/Program Files/Microsoft VS Code/bin:/c/Program Files/Microsoft SQL Server/170/Tools/Binn:/c/Program Files/Microsoft SQL Server/Client SDK/ODBC/170/Tools/Binn:/c/Program Files (x86)/Windows Kits/10/Windows Performance Toolkit:/c/Program Files/GitHub CLI:/c/Program Files/PowerToys/DSCModules:/c/Program Files/Microsoft VS Code/bin/copilot-shim:/c/Program Files/Git/cmd:/c/Program Files/Tailscale:/c/Program Files/nodejs:/c/Program Files/PowerShell/7:/c/Program Files/CMake/bin:/c/Users/zerou/.pi/agent/bin:/c/Users/zerou/AppData/Local/agy/bin:/c/Users/zerou/AppData/Local/hermes/bin:/c/Users/zerou/AppData/Local/Programs/Python/Python312/Scripts:/c/Users/zerou/AppData/Local/Programs/Python/Python312:/c/Users/zerou/.cargo/bin:/c/Users/zerou/.local/bin:/c/Program Files/MySQL/MySQL Shell 8.0/bin:/c/Users/zerou/AppData/Local/Programs/Python/Python314/Scripts:/c/Users/zerou/AppData/Local/Programs/Python/Python314:/c/Users/zerou/AppData/Local/Microsoft/WindowsApps:/c/Users/zerou/.lmstudio/bin:/c/Users/zerou/AppData/Local/Microsoft/WinGet/Links:/c/Users/zerou/AppData/Local/Python/bin:/c/Users/zerou/AppData/Local/Programs/Microsoft VS Code/bin:/c/Users/zerou/AppData/Local/Microsoft/WinGet/Packages/Genymobile.scrcpy_Microsoft.Winget.Source_8wekyb3d8bbwe/scrcpy-win64-v3.3.4:/c/Users/zerou/.dotnet/tools:/c/Users/zerou/AppData/Local/Programs/Zed/bin:/c/Users/zerou/AppData/Local/Programs/Ollama:/c/Users/zerou/.bun/bin:/c/Users/zerou/AppData/Roaming/Code/User/globalStorage/moonshot-ai.kimi-code/bin/kimi:/c/Users/zerou/AppData/Local/Programs/Antigravity/bin:/c/Users/zerou/bin:/c/Users/zerou/AppData/Local/cursor-agent:/c/Users/zerou/AppData/Local/Programs/Espanso:/c/Users/zerou/AppData/Local/Programs/cursor/resources/app/bin:/c/Users/zerou/AppData/Local/Programs/Microsoft VS Code/bin/copilot-shim:/c/Users/zerou/AppData/Local/Programs/Antigravity IDE/bin:/c/Users/zerou/AppData/Roaming/npm:/c/Users/zerou/.local/zig/zig-x86_64-windows-0.17.1:/c/Users/zerou/AppData/Local/Microsoft/WinGet/Packages/x64dbg.x64dbg_Microsoft.Winget.Source_8wekyb3d8bbwe/release:/c/Users/zerou/AppData/Local/hermes/tools/python-3.14.9+20261021-win32-x64:/c/Users/zerou/AppData/Local/hermes/tools/cua-driver-0.76.3-win32-x64:/c/Users/zerou/AppData/Local/hermes/tools/ffmpeg-9.0.1-win32-x64/bin:/cmd:/c/Users/zerou/AppData/Local/hermes/tools/npm-12.2.2-win32-x64:/c/Users/zerou/AppData/Local/hermes/tools/pnpm-12.15.0-win32-x64:/c/Users/zerou/AppData/Local/hermes/tools/node-26.15.1-win32-x64:/c/Users/zerou/AppData/Local/hermes/tools/ripgrep-15.2.0-win32-x64:/usr/bin/vendor_perl:/usr/bin/core_perl:/c/Users/zerou/AppData/Local/agy/bin:/c/Program Files/Everything

## What was added to PATH
- C:/Users/zerou/repos/AGENT_FOLDERFRAMEWORK/COMMUNICATION (coms, coms.ps1, mqtt_io.py)

## Environment also set
- COMS_FRAMEWORK=C:/Users/zerou/repos/AGENT_FOLDERFRAMEWORK

## Restore
To restore original PATH, remove the COMMUNICATION entry and unset COMS_FRAMEwork.

## Notes
- `coms` was already on PATH via `c/Users/zerou/.local/bin` but its wrapper pointed to the old E: drive path; `COMS_FRAMEWORK` was unset.
- Adding COMMUNICATION dir to PATH makes `coms`, `coms.ps1`, `mqtt_io.py` directly invocable.