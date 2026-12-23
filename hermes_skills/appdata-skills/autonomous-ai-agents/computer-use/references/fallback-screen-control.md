# Fallback ladder when CDP fails — screen control & scraping

Source of truth: **`C:\Users\zerou\repos\PORTFOLIO_AND_SCREENCONTROL`**
(`github.com/eltonaguiar/PORTFOLIO_AND_SCREENCONTROL`). Read it before rebuilding anything here.

## The rule

> Use the highest rung that answers: **app API / CLI → DOM / CDP → accessibility (UIA / AT-SPI)
> selector → vision grounding → image template → raw pixels.**
> Each rung down costs roughly an order of magnitude in reliability.

The surface picks the rung, not preference. Chromium-family everywhere does **not** mean CDP everywhere —
a webview inside an Electron app (VS Code Copilot/Zoo panels) has no debug port and needs pixels.

| need | rung |
|---|---|
| real DOM, read/fill precisely, repeated | **CDP** (dedicated profile + `--remote-debugging-port`) |
| ordinary consumer site, one question, human-sized answer | **UIA + clipboard** (plain Chrome launch is enough) |
| native / Electron app shell | **UIA elements** |
| a webview inside that app (chat composers, canvas, editors) | **pixels at screenshot scale**, verified by a capture before submitting |
| nothing accessible at all | OCR on a **crop** for *state* only — never for code, numbers or paths |

## What is installed and working here

`computer_use` (cua-driver, MIT) is live — `action='list_windows'` enumerated 9 windows on
2026-11-29. Input is **background-first**: it routes to the target window without stealing the
cursor or focus. Escalate to `delivery_mode='foreground'` only when the result's `verdict` says to.

Workflow: `capture(mode='som')` → click by `element` index → re-capture to verify.
`set_value` works on selects/sliders without opening a native menu.

## Measured limits (do not re-derive)

| finding | value |
|---|---|
| Windows UIA capture of VS Code | **3 elements** (min/max/close) — chat panel invisible until accessibility is switched on |
| RapidOCR on a 1456×818 frame | 106 boxes, **18.99 s**; prose and button labels correct, **numbers and embedded code mangled** |
| `qwen3-vl:4b` reading one button label | `Keep`, ~1.0 s |
| `qwen3-vl:2b/4b/8b` returning a click coordinate | **all empty** — the thinking trace ate the budget, `think:false` ignored |

**Never OCR a number, a path, or code.** OCR is for locating text, not transcribing facts. Small
local VLMs are unreliable grounders — use ShowUI-2B / UI-TARS-2B or OmniParser if one is needed.

## Accessibility must be switched ON first

A capture returning only 3 elements is a configuration signal, not a dead surface:

- VS Code → `editor.accessibilitySupport`
- Electron → `--force-renderer-accessibility`
- JetBrains → `jabswitch -enable`

## Clipboard is the reliable harvest, not the tree

For a browser answer: click a **blank gutter** (a caret inside a scroll container yields 0 bytes),
then `Ctrl+A`, `Ctrl+C`, read with `powershell -NoProfile -Command "Get-Clipboard -Raw"`.
Measured: 36.6 KB via clipboard vs 2.2 KB via the accessibility tree for the same three panels —
the tree only exposes the rendered viewport. Write with `Out-File -Encoding utf8` for non-ASCII.

## Coordinate contract

`coordinate=` is in **screenshot pixel space** and the driver applies the scale itself (1.32× measured
on a 1456×818 capture of a 1920×1080 window). Pass the point you read off the screenshot **unchanged**.
Element handles are immune to this; coordinates go stale when the layout shifts.

## Repo layout worth knowing

| path | contents |
|---|---|
| `01-screen-control-llm/PC_AGENT_CONTROL_RESEARCH.md` | main report: five layers, ~20-tool catalogue, surface matrix |
| `01-screen-control-llm/DRIVING_BROWSER_AND_VSCODE.md` | browser vs VS Code, two methods, measured |
| `01-screen-control-llm/MEASUREMENTS.md` | every number with reproduction commands |
| `01-screen-control-llm/kernel/capture.py` | window-scoped capture + per-monitor-v2 DPI math |
| `01-screen-control-llm/TOOL_INTERFACE.md` | 14 tools in 5 families, effect/verification envelope |
| `SCRAPING/LESSONS.md` | data-validity traps (below) |

## Scraping data traps — these produce confident wrong answers

- **A 404 is a routing fact, not a verdict.** `greenhouse/servicenow` 404 ≠ ServiceNow doesn't hire;
they use SmartRecruiters.
- **Keyword search matches the description, not the title.** "ServiceNow" in Toronto returned 25 jobs
at precision 3/5 — the false positives hit *"consult the ServiceNow article entitled Internal
movements"*, an HR intranet link. Drop hits within ~80 chars of `internal employees` / `consult the` /
`article entitled`, then require ≥2 surviving mentions.
- **Fetch the detail page.** A list page cannot tell a ServiceNow consultant from a food delivery driver.
- **Filter location AFTER classification**, not before.
- **Kijiji prices are in CENTS** — `60000` is $600, not $60,000. A 100× error parses cleanly and reads
as plausible.
- **Best Buy's availability API is national online-shipping only** — identical across 9 postal codes,
`pickup` never populated. Unpopulated is **not** zero.
- **Stale ASINs render a title and price with no availability block** — no add-to-cart means a dead page,
not a bargain. Keep an MSRP band (~0.6×–1.3×) per SKU.
- **`soldBy` separates a restock from a reseller.**
