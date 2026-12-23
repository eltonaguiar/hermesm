# Mixed-DPI multi-monitor fix — concrete recipe (WinRust topbar shape)

## Symptom

On a two-monitor setup with different scaling (e.g. 150 % primary laptop + 100 % external), the
taskbar/topbar on the secondary monitor is too tall and its icons/fonts too large (or the reverse
— drawn at 100 % and stretched).

## Root cause table

| What | Where (WinRust plugins/topbar) |
|---|---|
| Process set to system-DPI aware | `main.rs`: `SetProcessDPIAware()` |
| One scale read from the PRIMARY monitor DC | `main.rs`: `GetDC(null)` + `GetDeviceCaps(LOGPIXELSX)` -> `SCALE`, `SCALE_BITS` |
| Geometry / fonts / icons consume the single global SCALE | `geometry.rs` `sc()`, `icon_sc()`, `bar_h()`; `paint.rs` font cache keyed on `SCALE.get()`; `apps.rs` `icon_px()` |
| Placement never re-reads DPI | `placement.rs` `place()` on `WM_DISPLAYCHANGE` |
| No runtime reaction | wndproc has no `WM_DPICHANGED` arm |
| Already-correct model | `second.rs` (`at_monitor`): `SetThreadDpiAwarenessContext(PER_MONITOR_V2)` -> `GetDpiForWindow(hwnd)` -> restore |

## Fix shape (plugins/topbar/src/main.rs)

Imports (Win32_UI_HiDpi feature is already enabled in `plugins/topbar/Cargo.toml`):

```rust
use windows_sys::Win32::UI::HiDpi::{
    GetDpiForMonitor, SetThreadDpiAwarenessContext, MDT_EFFECTIVE_DPI,
    DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2,
};
```

Startup, after choosing the monitor (`barmon::apply()`):

```rust
SetProcessDPIAware();              // process default stays system-aware for other threads
barmon::apply();                   // pick the bar's monitor first
// GetDpiForMonitor is documented as NOT DPI aware: read it BEFORE switching the thread.
let (mut dpi_x, mut dpi_y) = (0u32, 0u32);
let s = if GetDpiForMonitor(barmon::hmon(), MDT_EFFECTIVE_DPI, &mut dpi_x, &mut dpi_y) == 0 && dpi_x > 0 {
    dpi_x as f32 / 96.0
} else {
    let dc = GetDC(null_mut());
    let s = GetDeviceCaps(dc, LOGPIXELSX as i32) as f32 / 96.0;
    ReleaseDC(null_mut(), dc);
    s
};
SCALE.set(s);
SCALE_BITS.store(s.to_bits(), Relaxed);
SetThreadDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);   // UI thread only
```

wndproc arm (next to `WM_DISPLAYCHANGE`):

```rust
WM_DPICHANGED => {
    // wParam: LOWORD = DPI X, HIWORD = DPI Y ; lParam: *const RECT (suggested window rect)
    let dpi = (wp & 0xFFFF) as u32;
    let s = dpi as f32 / 96.0;
    SCALE.set(s);
    SCALE_BITS.store(s.to_bits(), Relaxed);
    let rect = lp as *const RECT;
    SetWindowPos(
        hwnd, HWND_TOP,
        (*rect).left, (*rect).top,
        (*rect).right - (*rect).left, (*rect).bottom - (*rect).top,
        SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED,
    );
    place(hwnd);          // re-reserve the appbar strip at the new height
    reload_icons();       // redraw icons at exact new size (stretched icons blur)
    second::clear_icons(); // secondary bars rebuild their own icons
}
```

Notes:

- Fonts rebuild automatically when the font cache key includes `SCALE.get()`.
- If the bar's initial size matters before `CreateWindowExW` (`bar_h()` uses the scale), the
  startup scale must be set before creating the window.
- Do not remove the existing `SetProcessDPIAware()` unless you replace it with a per-monitor
  call — removing both leaves the process DPI-unaware.
- `second.rs` already handles secondary bars per-monitor; keep it as-is and treat it as the model.

## Verification

Run in a SCRATCH copy (never the real clone), with the warm `.target`:

```bash
cd <scratch>/winrust_copy
cargo test -p topbar --offline --target-dir .target
cargo clippy -p topbar --all-targets --offline
```

- Baseline on unmodified HEAD (WinRust topbar): 2 pre-existing tray test failures
  (`tray::tests::icon_query_uses_the_drawn_slot_in_the_bar_or_overflow`,
  `tray_flyout_tests::overflow_stays_open_for_icon_clicks_and_the_apps_menu`); patched run has the
  same 2 failures and no new ones.
- Clippy warnings on this repo live in `apps.rs`, `fly.rs`, `fly/radio.rs`, `fly/start.rs`,
  `second.rs`; zero warnings may point at `main.rs` or the changed lines.
- `git apply --check <patch>` against the clean real repo must exit 0, and the real repo
  `git status --short` must stay empty.
- Live mixed-DPI visual check cannot be automated (needs two monitors with different scaling);
  say so explicitly instead of claiming it.
