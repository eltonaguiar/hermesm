# Rendering audit for the ServiceNow guides site (tables + Mermaid)

Run this after any multi-page edit, and always before claiming a fix landed. It catches what a green deploy cannot: pages built fine but rendering badly.

## Why DOM checks, not curl

- `curl` of a page always shows **zero** `<svg>` — Mermaid renders client-side.
- A Mermaid error bubble is itself an `<svg>`, so counting SVGs proves nothing. Read `svg.textContent` for `Syntax error` / `Parse error`.
- Table defects (leaked pipes, bleed, clipping) only exist in the laid-out DOM.

## Harness

Python + Playwright (headless Chromium is installed and works). Enumerate pages from the repo:

```python
import json, glob, os
repo = r"C:/Users/zerou/AppData/Local/hermes/cache/tsom_repo"
paths = [""]
for f in sorted(glob.glob(repo + "/docs/**/*.md", recursive=True) + glob.glob(repo + "/getting-started/*.md")):
    paths.append(os.path.relpath(f, repo).replace("\\", "/")[:-3])
json.dump(list(dict.fromkeys(paths)), open("pages.json", "w"))
```

Per page (`BASE = https://eltonaguiar.github.io/ServiceNow_Learning_TSOM-_CSM_FSM_SalesCRM_HAM_ITSM`, URL = `BASE/<path>/?audit=<ts>`), `goto(wait_until="load")`, wait for `.mermaid svg` (6 s, tolerate absence), settle 800 ms, then evaluate:

| Check | Expression | Pass criterion |
|---|---|---|
| Mermaid dead | `.mermaid` with no `svg` | none |
| Mermaid error | `/syntax error\|parse error\|error in text/i.test(svg.textContent)` | none |
| Mermaid zero-size | `svg.getBoundingClientRect().width === 0` | none (unless inside a slide/overlay) |
| Table shape | per table: every `<tr>` cell count == header count | equal |
| Table bleed | `td p, th p` with text inside a table | 0 |
| Leaked pipes | cell text containing **3+** `\|` | 0 |
| Page clip | `!wrapped && table.right > documentElement.clientWidth` | none |
| Unparsed table in `<details>` | `details` text matching `/\|\s*-{3,}\s*\|/` with no inner `table` | none |
| Literal markdown in `<details>` | `details` text containing `**` | none |
| Truncation artifact | body text containing `OUTPUT TRUNCATED` | none |

Run in batches (`pages[i:i+10]` via separate JSON files) → 50 pages ≈ 3–4 min; a single background run is fine. Aggregate the JSONL with Python and print only violations.

## Source-level Mermaid pre-check (faster than rendering)

Parse every ```` ```mermaid ```` block **and** every `<div class="mermaid">` body with Mermaid itself, without deploying:

```python
pg.set_content('<script src="https://unpkg.com/mermaid@10.9.1/dist/mermaid.min.js"></script>', wait_until="load")
err = pg.evaluate("async s => { try { await mermaid.parse(s); return null } catch(e) { return String(e.message||e) } }", src)
```

This returns the exact failing line and expected-token list — far better than the browser's generic bubble. Validate the **md source**, not the fetched HTML: kramdown escapes `<` and the browser decodes it back, so md text ≈ what Mermaid receives.

## Triage rules (avoid false alarms)

- `X[(label)]` is the stadium shape, not unquoted parentheses. Only `[...( ... )...]` (square brackets) is the error.
- `note right of` is **valid** in `stateDiagram-v2` but **invalid** in `flowchart`/`graph` — check the block's first line before deleting notes.
- `\|\|` in a table cell is legitimate escaping — but **not inside an inline code span**, where kramdown emits a visible backslash.
- `pre` blocks containing `|---|` rows are usually intentional code samples; only flag when the source md has an *unfenced* table.
- A zero-size Mermaid SVG inside `display:none` is a real defect for the user, not a false positive.

## Fix patterns

| Symptom | Fix |
|---|---|
| Mermaid parse error on `note right of` | delete the note blocks; re-add their content as a bullet list under the diagram |
| `Unable to parse` on a label | quote it: `X["text (with) parens, colons: and / slashes"]` |
| Two diagrams merged into one giant error | a closing ```` ``` ```` is indented; de-indent the fence and every following heading/paragraph in that block |
| Diagram renders 16×16 or as an error bubble | ancestor is `display:none`; hide with `visibility:hidden;height:0;overflow:hidden` so Mermaid can measure width, or re-render on show |
| Table renders as literal pipes | the `<details>` wrapper lacks `markdown="1"` |
| Visible `\|` in a cell | don't escape pipes inside code spans; rewrite as `A OR B` / `type ∈ {…}` |
| 5–6 column prose table | restructure to 3–4 columns (merge ELI5 + mechanism into one cell) — width, not styling, is the problem |

## Global table scroll (already in the layout)

`_layouts/default.html` wraps every `.content table` in `.table-scroll` (CSS in `assets/css/style.scss`), so a genuinely wide table scrolls inside its box instead of being clipped by the page edge. Do not remove this when editing the layout.
