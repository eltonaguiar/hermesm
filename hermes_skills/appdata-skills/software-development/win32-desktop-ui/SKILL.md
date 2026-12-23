---
name: win32-desktop-ui
description: Use when fixing Win32 desktop app UI/DPI/window bugs.
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [windows]
metadata:
  hermes:
    tags: [windows, win32, dpi, rust, windows-sys, wndproc]
    category: software-development
---

# Win32 desktop UI fixes (Windows, Rust / windows-sys)

## When to Use

- A Win32 desktop app (taskbar/topbar shell replacement, tray app, overlay) is mis-sized,
  mis-placed or mis-scaled on a multi-monitor or mixed-DPI setup.
- You are adding or reviewing a `WM_*` arm in a window procedure.
- A patch touches `SetProcessDPIAware`, `GetDpiForMonitor`, `GetDpiForWindow`,
  `SetThreadDpiAwarenessContext`, a global `SCALE`, or icon/font caches.
- A window opens **black, blank, zero-size, or the wrong window appears** when an app is
  launched from a launcher, taskbar pin, or shortcut — classify the window before blaming
  the launcher (see rule 8 and `references/window-state-diagnostics.md`).

## Rules

1. **Per-monitor DPI needs three pieces — all three, or the bug stays:**
   1. **Awareness.** `SetProcessDPIAware()` is *system* aware: one scale for every monitor.
      Per-monitor is `SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)`
      on the UI thread (or `SetProcessDpiAwarenessContext`). NEVER delete the existing
      awareness call without putting the per-monitor one in its place — a child patch that
      only removes `SetProcessDPIAware()` makes the process DPI-unaware (blurry bitmap scaling).
   2. **Read the right monitor's DPI.** Before the thread switches to per-monitor awareness,
      `GetDpiForMonitor(hmon, MDT_EFFECTIVE_DPI, &dpi_x, &dpi_y)` returns the monitor's DPI
      (`HRESULT`, `0` = `S_OK`); it is documented as *not* DPI aware and must not be called
      from a per-monitor-aware thread. After a window exists, use `GetDpiForWindow(hwnd)`.
      Keep the old `GetDC(NULL)` + `GetDeviceCaps(LOGPIXELSX)` as a fallback.
   3. **React at runtime.** Handle `WM_DPICHANGED`: `wParam` LOWORD = new DPI X, HIWORD =
      new DPI Y (`(wp & 0xFFFF) as u32`, never `wp as f32`); `lParam` is a `*const RECT` with
      the OS-suggested position/size. Update the scale globals, `SetWindowPos` to the suggested
      RECT, re-place the strip/work area, reload icons at the new scale, clear secondary
      caches, invalidate.
2. **Follow the repo's own working per-monitor code.** Look first for an existing
   `SetThreadDpiAwarenessContext(...)` + `GetDpiForWindow(hwnd)` implementation (e.g. a
   secondary-monitor bar module) and mirror its order instead of inventing a new sequence.
3. **Caches keyed on scale rebuild themselves; the rest must be invalidated.** Check the font
   cache key (`SCALE.get()`), icon caches (`reload_icons`, `clear_icons`) and any cached pixel
   sizes before assuming a `WM_DPICHANGED` arm is enough.
4. **Check the exact `windows_sys` signatures and Cargo features.** `SetThreadDpiAwarenessContext`
   takes `DPI_AWARENESS_CONTEXT` (`*mut c_void`), `DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2`
   is a const of that type; `GetDpiForMonitor` returns `HRESULT` and needs the `Win32_UI_HiDpi`
   feature in the crate's `Cargo.toml`.
5. **Never build in the real clone.** Validate in a scratch copy with a warm `.target`:
   `cargo test -p <crate> --offline --target-dir .target` and
   `cargo clippy -p <crate> --all-targets --offline`. Establish the known-failing baseline on
   pristine HEAD first (WinRust topbar has 2 pre-existing tray test failures).
6. **Clippy is part of "tested".** Unused bindings (`let rect = lp as *const RECT;`),
   unneeded casts and dead helper branches compile with warnings; the repo CI often runs
   `clippy -D warnings`. A warning in a changed file is a defect.
7. **Re-check upstream before finalising.** `git fetch origin`, check the issue's state and open PRs, and
   re-run `git apply --check` + the tests against the CURRENT `origin/main` in a detached scratch worktree —
   the local clone may be on an older branch that is not an ancestor of main, and the issue may already be
   fixed upstream (a "fixed on main by <sha>" close or an open PR for the same bug). WinRust specifics
   (repo has no `updates/` dir; `plugins/rust-search` is a separate Cargo project named `rs`; launcher
   `build.rs` needs `payload/*.exe` stubs) are in the `subagent-orchestration` skill's
   `validated-patch-fanout` reference.
8. **Diagnose a black / blank / zero-size / wrong window by classifying it first, then timing its
   first paint.** Never conclude "the launcher shows a black screen" from one screenshot or from
   the launcher's code alone. For every top-level window of the app's process, measure
   `pid, visible, class, title, rect, exstyle, style` (script: `scripts/window_state.ps1`), then:
   - Decode the exstyle with the real constants — `WS_EX_TOOLWINDOW = 0x80`,
     `WS_EX_WINDOWEDGE = 0x100`, `WS_EX_APPWINDOW = 0x40000`, `WS_EX_NOACTIVATE = 0x8000000`.
     `0x100` is NOT `WS_EX_APPWINDOW`; calling it one sends you into the wrong code path.
   - Distinguish the shapes: a healthy Chrome browser window is `Chrome_WidgetWin_1` titled
     `"<page> - Google Chrome"` / `"New Tab - Google Chrome"`; the **profile picker** is
     `Chrome_WidgetWin_1` titled `"Google Chrome"` at 1040x797; every instance also keeps hidden
     `Chrome_WidgetWin_0` helpers (`ex=0x80` 0x0, `ex=0x100` 1440x747). A visible `Chrome_WidgetWin_0`
     1440x747 with no `Chrome_WidgetWin_1` is a browser that came up without a frame.
   - `PrintWindow` of an occluded/background window is black even when the app is healthy (Chrome
     does not paint occluded windows). Make the window topmost with `SetWindowPos(h, -1, 0,0,0,0,
     0x0013)`, wait, and grab the real screen (`PIL.ImageGrab.grab(bbox=rect)`) before saying it is black;
     remove topmost (`-2`) afterwards.
   - Sample over time, not once. Chrome's profile picker window appears in 0.5 s but stays black for
     14-18 s before first paint (18.2 s with hardware acceleration off, 13.7 s with it on) and stays
     black 80+ s while occluded; a normal browser window paints in 2-3 s.
   - Read the launch path before proposing a cause. In WinRust topbar, a left click on an idle pin
     runs `hidden_window_of(target)` (matches only hidden windows with a title or `WS_EX_APPWINDOW`,
     same exe) and otherwise `open(&lnk)` -> `explorer.exe "<pin .lnk>"`, i.e. the `.lnk` is re-read at
     launch. `button_app()` / `p.args` is only used by `drop_files` (drag-and-drop), so a
     "cached stale args" fix there cannot change a click launch. Full path map:
     `references/window-state-diagnostics.md`.

## Pitfalls

- **A wndproc `WM_DPICHANGED` arm that ignores `lParam` leaves the window at its old size.**
  The OS suggested `RECT` is the size the window should take; ignoring it means the scale
  changes but the geometry is never applied.
- **Unused-variable warnings are easy to miss when a child reports only test counts** — run
  clippy yourself or ask for the warning list with file paths.
- **Line endings in a patch:** on a `core.autocrlf=true` checkout, `git diff` output is LF even
  if working files are CRLF; don't hand-convert, and capture the diff as bytes (see the
  `subagent-orchestration` skill's `validated-patch-fanout` reference).
- **The DM/DWM/DPI state changes after window creation too** (`WM_DPICHANGED` fires when the bar
  is moved to another monitor, and after display changes). A fix that only reads DPI at
  startup is half the fix.
- **`0x100` is `WS_EX_WINDOWEDGE`, not `WS_EX_APPWINDOW` (`0x40000`).** Misreading it makes a
  hidden helper window look like an app window and makes a style-based predicate look broken.
- **A black `PrintWindow` capture of an occluded window proves nothing.** Chrome does not paint
  occluded windows; bring the window topmost, wait for first paint, and grab the screen. Measure
  brightness (`max(R,G,B) > 40` share) rather than judging "looks black" by eye.
- **`SetForegroundWindow` from a background process usually fails; `SetWindowPos(HWND_TOPMOST)`
  does not need focus** and is the reliable way to un-occlude a window for a pixel check.
- **Chrome `Local State` is rewritten on exit.** Editing `hardware_acceleration_mode` (or any
  pref) while Chrome runs is overwritten; kill Chrome first, back up the file, edit, and restore
  the backup afterwards. `profile.picker_shown`, `profile.profiles_order`, `profile.last_used` and
  the profiles' `Preferences` `exit_type` tell you the picker state.
- **`Write-Output` inside an `EnumWindows` delegate does not reach stdout** (PowerShell
  scriptblock output is swallowed); collect rows in a `$script:` ArrayList and print after the
  call returns. Also write PS code to a `.ps1` file and run `-File`: inline `powershell -Command`
  with nested quotes for WMI filters silently becomes `Invalid query`.
- **Before live-testing a shared machine, check whether another agent session is already probing
  it.** While a parallel agent session was killing/relaunching Chrome on the same box, windows
  vanished mid-capture and `no visible window` appeared with no code change of mine. Check the
  other session's recent tool calls / processes, timestamp every before→launch→after sequence, and
  re-run a surprising observation before drawing a conclusion from it.

## References

- `references/dpi-awareness.md` — concrete Windows-sys recipe, code shape, test plan and baseline.
- `references/window-state-diagnostics.md` — classifying black/blank/zero-size/wrong windows,
  Chrome window taxonomy, WinRust topbar launch path, and PowerShell capture gotchas.
- `scripts/window_state.ps1` — enumerates a process's top-level windows with decoded exstyles,
  optionally pins the largest visible window topmost, captures it and prints brightness.
