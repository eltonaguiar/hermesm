# Diagnosing black / blank / zero-size / wrong windows on Windows

For Win32 desktop apps (WinRust topbar, tray apps, Electron/Chrome-based apps) where the user says
"clicking X gives a black screen" or "the wrong window shows up".

## 1. Inventory every top-level window of the app's process first

Use `scripts/window_state.ps1 -Exe chrome.exe` (or any exe). For each window record:

- `pid`, `visible` (`IsWindowVisible`), `owned` (`GetWindow(h, GW_OWNER) != 0`), `cloaked`
  (`DwmGetWindowAttribute(h, 14, ...)` — 14 = `DWMWA_CLOAKED`)
- `class` (`GetClassNameW`), `title` (`GetWindowTextW`), `title length`
- `rect` (`GetWindowRect`, print `w x h`)
- `style` (`GetWindowLongPtr(h, -16)`) and `exstyle` (`GetWindowLongPtr(h, -20)`)

Decode styles with the real constants:

| Constant | Value | Meaning |
|---|---|---|
| `WS_EX_TOOLWINDOW` | `0x00000080` | floating tool window, omitted from shell lists |
| `WS_EX_WINDOWEDGE` | `0x00000100` | 3D border — **not** APPWINDOW |
| `WS_EX_APPWINDOW` | `0x00040000` | asks for a taskbar button |
| `WS_EX_LAYERED` | `0x00080000` | per-pixel alpha / layered |
| `WS_EX_NOACTIVATE` | `0x08000000` | never takes foreground |
| `WS_EX_TOOLWINDOW \| WS_EX_NOACTIVATE` | `0x08000080` | non-activatable overlay; excluded from shell lists |

`app_style(ex)` used by WinRust (`common/src/window_list.rs`) is
`(ex & WS_EX_TOOLWINDOW == 0 || ex & WS_EX_APPWINDOW != 0) && !(ex & WS_EX_TOOLWINDOW != 0 && ex & WS_EX_NOACTIVATE != 0)`.
`WS_EX_TOOLWINDOW` alone (`0x80`) is never an app window; `0x100` fails the `WS_EX_APPWINDOW` test too.

## 2. Chrome window taxonomy (measured on Chrome 159, Windows)

| Shape | Class | Title | Rect | Notes |
|---|---|---|---|---|
| Browser window | `Chrome_WidgetWin_1` | `New Tab - Google Chrome`, `Google - Google Chrome`, ... | 1278x700 / 1376x728 / 1040x797 | `ex=0x200100`, `st=0x16CF0000` |
| Profile picker ("Who's using Chrome?") | `Chrome_WidgetWin_1` | `Google Chrome` | 1040x797 | shown by bare `chrome.exe` when 2+ profiles and picker toggle on, or `--profile-picker`; `ex=0x200100` |
| Hidden helper A | `Chrome_WidgetWin_0` | `""` | 0x0 | `ex=0x80` (tool window), hidden |
| Hidden helper B | `Chrome_WidgetWin_0` | `""` | 1440x747 | `ex=0x100`, hidden normally; may be **visible with no `Chrome_WidgetWin_1`** when Chrome comes up frameless (black 1440x747 window, client area ~1421x733) |

Launch-arg effects (measured):

- `chrome.exe` (no args) → picker when multiple profiles exist; `Show on startup` toggle ON in `Local State`.
- `--profile-picker --source-shortcut-location=taskbar` → picker as well.
- `--profile-directory=Default` → browser window immediately, no picker.

Chrome state files (under `%LOCALAPPDATA%\Google\Chrome\User Data\`):

- `Local State` → `profile.info_cache` (profile names), `profile.profiles_order`, `profile.last_used`,
  `profile.picker_shown`, `hardware_acceleration_mode: {"enabled": false}` (often false on this
  machine), `devtools.remote_debugging.user-enabled`.
- `Default\Preferences` / `Profile 1\Preferences` → `profile.exit_type` (`Crashed` after a killed Chrome).
- `DevToolsActivePort` exists even without `--remote-debugging-port` when the DevTools remote-debugging
  setting is user-enabled; it may answer 404 on `/json/version`.

## 3. PrintWindow / screen-grab traps (why "black" can be a false positive)

- `PrintWindow(hwnd, hdc, 2)` (`PW_RENDERFULLCONTENT`) returns the composited frame, but Chrome
  **does not paint occluded windows**. A black capture may only mean the window is behind another
  window. Also, `PrintWindow` of the wrong process can capture a different app (Electron apps share
  `Chrome_WidgetWin_1`) — filter windows by the process's executable path first.
- To judge visually: `SetWindowPos(hwnd, HWND_TOPMOST(-1), 0,0,0,0, 0x0013)` (SWP_NOSIZE |
  SWP_NOMOVE | SWP_NOACTIVATE), wait for first paint, then `PIL.ImageGrab.grab(bbox=(l,t,r,b))`.
  Undo with `HWND_NOTOPMOST(-2)`. `SetForegroundWindow` from a background process often silently fails.
- Measure brightness numerically: downscale or sample every ~8-10 px and compute the share of
  pixels whose brightness is above 40 — `max(R,G,B) > 40` or `(R+G+B)/3 > 40` (the script uses the
  mean-channel form). "Black" = share ~0.002; a painted picker = share ~0.18-0.24.
- The picker window appears at t ≈ 0.5 s but stays black until first paint: **18.2 s** with
  hardware acceleration off, **13.7 s** with it on, **80+ s** while occluded behind another
  window. Normal browser windows paint in 2-3 s. A single capture at 5-7 s is not evidence of a
  permanent black screen — sample over time.
- Chrome's verbose log (`--enable-logging --v=1 --log-file=<path>`) shows the picker renderer
  loading `chrome://profile-picker/*.js` at ~0.2 s with no errors; the delay is not a failed load.

## 4. WinRust topbar launch path (to check before blaming topbar)

Repo: `C:\Users\zerou\tmp\WinRust` (topbar source), installed binary `C:\Program Files\topbar\topbar.exe`.
The installed build (file mtime) may be older than HEAD — compare `git log --before=<build time>` and
`git diff <that commit> HEAD -- plugins/topbar/src/ common/src/launch.rs common/src/window_list.rs`.

1. `main.rs` `click()` → idle pin (`wins.first() == None`):
   - `hidden_window_of(&target)` (`apps.rs`): enumerates hidden (`IsWindowVisible == 0`), non-cloaked,
     non-owned (or `WS_EX_APPWINDOW`), `app_style(ex)` windows of `target` (lowercased `lnk_target`)
     that ALSO have `GetWindowTextLengthW(h) > 0 || ex & WS_EX_APPWINDOW != 0`. If found:
     `ShowWindow(SW_SHOW/SW_RESTORE)` + `bring(w)` and returns.
   - otherwise `open(&lnk)` (`activate.rs`): for `.lnk` it goes `is_program` (false) → fallback
     `Command::new("explorer.exe").arg(&p).spawn()` (then `ShellExecuteW` if spawn fails).
2. `launch_instance()` (`activate.rs`, Shift+click / middle-click / Win+1..9): `i18n::launch::new_instance(exe, lnk_args(&lnk), shortcut)`.
3. `button_app()` (`pins.rs`) reads `PINS` args (`p.args`, loaded once at `load_pins()` at topbar start)
   and is called only from `drop_files()` — dragged files onto a pin. The left-click path never
   uses `p.args`, so editing `button_app()` to re-read args does not change click launches.
4. Pin shortcuts: `%APPDATA%\Microsoft\Internet Explorer\Quick Launch\User Pinned\TaskBar\*.lnk`;
   Start Menu: `%ProgramData%\Microsoft\Windows\Start Menu\Programs\Google Chrome.lnk`; Desktop:
   `%USERPROFILE%\Desktop\*.lnk`. Read args with
   `(New-Object -ComObject WScript.Shell).CreateShortcut($p).Arguments`.
   Topbar's own copies: `%APPDATA%\topbar-taskband\pins.log` (target + args at last load),
   `backup\*.lnk`, `unpinned.txt`; `%APPDATA%\topbar-pin-order.txt`; `topbar-usage.txt`.

Reproduce the exact click launch with `explorer.exe "<pin .lnk>"` and watch windows. If that opens
a healthy window in 2-3 s, topbar's launch path is fine and the black screen is in the app itself
(e.g. picker first paint).

## 5. PowerShell gotchas that cost time

- Put the P/Invoke + loop in a `.ps1` file and run `powershell -NoProfile -ExecutionPolicy Bypass -File`.
  Inline `-Command` with nested quotes around `-Filter "Name='chrome.exe'"` becomes `Invalid query`.
- Output emitted with `Write-Output` inside an `EnumWindows` delegate callback is swallowed; append to a
  `$script:rows = New-Object System.Collections.ArrayList` and print after `EnumWindows` returns.
- `subprocess.run(..., text=True)` on PowerShell output can raise `UnicodeDecodeError` on window titles;
  capture bytes and `decode("utf-8", "replace")`.
- Avoid printing whole Chrome verbose logs or process lists into the chat; filter with regex before
  printing.
