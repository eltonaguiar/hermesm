---
name: windows-exe-hot-swap
description: "Use when replacing a running Windows exe with a fresh build."
version: 1.0.0
platforms: [windows]
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [windows, rebuild, deploy, running-exe, cherry-pick]
    category: software-development
    related_skills: [windows-native-path-mangling]
---

# Hot-swapping a running Windows exe with a fresh build

## When to Use

- You rebuilt a Windows app (topbar.exe, oxid-settings.exe, rs-shell.exe, any tray/shell tool) and the installed copy must be replaced while it is running.
- A previously-fixed behavior reappeared after a rebuild and you need to know whether the fix is actually in the binary's source.
- A binary swap left the app down and you need the supervised restart procedure.

A WinRust-style app (topbar, oxid-settings, rs-shell, ...) runs while you rebuild it. The installed exe is locked, but you can still get the new code live without a reboot.

## Procedure

1. **Prove the fix is in the source you build from.** A fix that lives only on an unmerged branch vanishes on the next rebuild from main:
   ```bash
   git merge-base --is-ancestor <fix-commit> HEAD && echo "in HEAD" || echo "NOT in HEAD"
   ```
   If NOT in HEAD, cherry-pick it onto current main and resolve conflicts (usually an enum/const list that gained entries since - keep BOTH sides and bump the count):
   ```bash
   git checkout -b <fix-branch> origin/main
   git cherry-pick <fix-commit>   # resolve, git add -A, git cherry-pick --continue
   ```
   Do not trust "we fixed it before" - the build that is running only knows what is in its source.

2. **Build and confirm the artifact.**
   ```bash
   cargo build --release -p <pkg>
   ls -la target/release/<pkg>.exe
   ```

3. **Swap the binary.** A running exe CANNOT be overwritten (sharing violation) but CAN be renamed - rename first, then copy:
   ```bash
   cd "<install dir>"
   mv app.exe app.exe.old-$(date +%Y%m%d%H%M)
   cp <repo>/target/release/app.exe app.exe
   ```
   Never delete the old one before the copy - the rename is what frees the name, and the old binary is your rollback.

4. **Find the supervisor before killing.** Shell/taskbar apps are usually respawned by a parent:
   ```bash
   powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"name='app.exe'\" | Select-Object ProcessId,ParentProcessId,CommandLine | Format-List"
   ```
   If the parent is the shell/supervisor (e.g. rs-shell.exe), killing the child is safe - the parent restarts it with the new binary.

5. **Kill and let it respawn.**
   ```bash
   powershell -NoProfile -Command "Stop-Process -Id <pid> -Force"
   ```
   `taskkill /PID` and `taskkill //PID` both fail under git-bash (switch mangling), and `cmd //c "taskkill ..."` opens an interactive prompt instead of running. Use Stop-Process.

6. **Verify the restarted process** - new PID, fresh StartTime, and Path pointing at the installed exe:
   ```bash
   powershell -NoProfile -Command "Get-Process app | Select-Object Id,StartTime,Path | Format-List"
   ```

## Pitfalls
- Keeping the old exe as `.bak`/`.old` until the new one is verified; delete them only after the user confirms the behavior.
- Killing the supervisor instead of the leaf app (kills the whole bar). Check ParentProcessId first.
- `wmic` is deprecated/empty on newer Windows - use `Get-CimInstance`.
- If the app was already respawned once while you worked (PID changes between checks), that is the supervisor doing its job - kill the current PID, not the one you recorded earlier.
- **A UI check right after the respawn can still show the OLD build.** The process restarts within seconds but repaints later, so a screenshot taken immediately after Stop-Process may show the old label/behavior and send you chasing a fix that is already live. Confirm the new PID + StartTime first (`Get-Process app | Select Id,StartTime,Path`), wait a few seconds, then re-capture before judging. Also delete the `.old`/`.bak` binaries only after the user confirms the behavior, not after your own screenshot.
