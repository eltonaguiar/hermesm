---
description: Use when editing the ServiceNow Module Guides site nav.
name: service-now-learning-site
category: web
version: 1
author: Hermes Agent
license: private
metadata:
  hermes:
    tags:
      - jekyll
      - github-pages
      - nav
      - service-now-learning
    related_skills: []
---

# ServiceNow Module Guides site edits

## When to Use

You are asked to change the left nav pane order, topnav link order, cross-guide links inside a module guide, publish those changes to GitHub Pages, fix Mermaid diagram syntax errors, fix TOC offset from duplicate heading IDs, or fix invalid raw `.md` links for the ServiceNow Module Guides site (`eltonaguiar/ServiceNow_Learning_TSOM-_CSM_FSM_SalesCRM_HAM_ITSM`).

Use when editing the ServiceNow Module Guides site nav, guide links, Mermaid diagrams, heading IDs, or GitHub Pages deploy.

## Procedure

1. Open the Pages source repo: `C:/Users/zerou/AppData/Local/hermes/cache/tsom_repo` (the `tsom_repo` cache dir). Its origin is `eltonaguiar/ServiceNow_Learning_TSOM-_CSM_FSM_SalesCRM_HAM_ITSM`.
2. `git fetch origin`, then confirm `git rev-parse main` equals `origin/main`. If local is behind or the working tree has uncommitted WIP from a prior session, `git reset --hard origin/main` before editing. Pages deploys from `origin/main` via a workflow on push — never edit on a stale or dirty clone.
3. The nav pane is the single source of truth in `_layouts/default.html`: topnav `<nav>` (~line 44) and sidebar `Guides` group (`<aside class="sidebar">`, ~line 59). Edit both consistently. `data/modules.json` is metadata only — it does not drive nav order.
4. Module guides live at `docs/modules/<module>/<module>-guide.md` with NO front matter (rendered as static pages). Only `index.md` and `getting-started/*.md` carry `layout: default`. Compute relative links from the editing file's folder: from `docs/modules/sales-crm/sales-crm-guide.md`, sibling guides are `../csm/csm-guide.md`, etc., and getting-started is `../../../getting-started/sales-crm.md`.

### Expanding a "Further learning" section

When the request is "add the concepts that were missed" to an existing Further learning section:

1. Search the guide for the concept first (use `search_files` for the term and inspect the nearby section). Do not duplicate a topic already explained deeper in the page.
2. Open the section with a holding-area note: these are likely gaps elsewhere in the documentation, recorded so they are not lost, and will be moved into the appropriate module sections as those sections mature. Call it a backlog, not a final taxonomy.
3. Add the missing concepts as a compact table or short bullets. For a SAM/Discovery gap, include the Discovery phase that actually writes `cmdb_sam_sw_install`, pattern governance (Store updates, extension sections, "Sync Installed Software", credentials, Configuration Console filters, file-based discovery), and adjacent gaps such as IRE/CMDB reconciliation, the HAM boundary, virtualization/core-factor licensing, cloud/BYOL, contract/procurement, licence metrics, audit evidence, normalization, chargeback, data quality and reclamation.
4. Keep the existing heading text and TOC anchor stable (`## Further learning:` -> `#further-learning`); add subheadings below it instead of renaming it. Only add an explicit kramdown ID when fixing a duplicate-heading collision.
5. Verify the live page after the Pages deploy contains both the holding-area sentence and a unique new subheading, not just HTTP 200.
5. **Collapsible sidebar groups**: wrap link groups in `<div class="side-group collapsible" id="group-X">` with `<p class="side-label" onclick="toggleGroup('group-X')">Label ▸</p>` and a nested `<div class="side-links" id="links-group-X">`. Add the `toggleGroup()` JS function that toggles `.open` class and rotates the arrow (▸ closed / ▾ open). Set `.side-group.collapsible > .side-links { display: none; }` and `.side-group.collapsible.open > .side-links { display: block; }` in CSS. Use `side-subgroup` for nested groups (e.g. ITOM containing Events).
6. **Nav consistency check**: when adding or moving a guide, update all three surfaces identically — `index.md` Available Guides card grid, `_layouts/default.html` topnav `<nav>`, and `_layouts/default.html` sidebar `Guides` group. Missing a surface leaves orphaned links or dead menu items.
7. **Raw .md links**: links that end in `.md` (e.g. `./docs/modules/tsom/tsom-capabilities.md`) are served by GitHub Pages as `text/markdown` raw text, not a rendered HTML page. Repoint them to the rendered HTML route (strip `.md`, add trailing slash): `./docs/modules/tsom/tsom-capabilities/`. Check `index.md` Additional Resources links and TSOM card links.
8. **Mermaid diagram validation**: extract every ` ```mermaid ` block from each `*.md` file and validate that no node bracket `[...]` or `{...}` contains: double quotes `"`, pipe `|`, unicode arrow `→`, nested brackets `[` `]` inside brackets, unbalanced brackets/parens, or other special chars Mermaid 10.9.1 rejects ($, ?, /, ., :, ;, #, +, *, &, <, >, =, @, !, ~, `, ^, \). Mermaid renders these as "Syntax error in text" on the live site. Replace `"` with nothing, `|` with " and/or comma, `→` with "to", nested brackets with parens, strip other special chars. Preserve Mermaid syntax characters (`-->` arrows, `|` separators outside brackets, `[` `]` `{` `}` delimiters, `style` declarations, hex colors) — only replace inside bracket text content.
9. **Duplicate heading ID detection (TOC offset)**: kramdown auto-generates heading IDs from heading text. If the same heading text appears twice on a page (e.g. "Further learning:" on ITSM and TSOM guides), both get `id="further-learning"` and TOC links scroll to the first occurrence instead of the intended one. Fix by adding an explicit unique kramdown ID to one heading: `## Further learning: {#further-learning-itsm}` and updating the matching TOC link to `#further-learning-itsm`. Check for duplicate IDs via browser console: `document.querySelectorAll('[id]')` and group by id.
10. **Verification**: after pushing, verify against the BUILT artifact, not just the live URL (may be cached): `gh run list --repo eltonaguiar/ServiceNow_Learning_TSOM-_CSM_FSM_SalesCRM_HAM_ITSM -L 1`, take the successful run id. Alternatively use Playwright browser automation: load each page, count `page.locator('.error-text')` (should be 0 — Mermaid syntax errors render as `.error-text`), verify every `href` starting with `#` has a matching `document.getElementById(target)` and scrolls into view (use `element.scrollIntoView()` then check `bounding_box().y < 100`).

11. `patch` the files, commit on `main`, `git push origin main`. The push is the deploy trigger — there is no separate deploy step. Confirm the Pages run concludes `success` before declaring the change live.

## Pitfalls

- Git is a native binary on this host with MSYS path conversion disabled: pass `C:/Users/...` forward-slash native paths to `git -C`, never `/c/Users/...` (fails with 'cannot change to'). Bash builtins like `cd` accept `/c/Users/...`. The `gh` CLI lives at `/c/Program Files/GitHub CLI/gh`, not on PATH as bare `gh`.
- Do not patch `_layouts/default.html` while the tree holds prior-session WIP — mangled HTML (duplicated or broken HRSD/App Engine lines) will ship. Reset to origin/main first.
- Confirm the Pages run concludes `success` before declaring the change live; a `success` run means the artifact contains the rendered HTML.
- Verify all three nav surfaces (index.md card grid, _layouts default.html topnav, _layouts default.html sidebar) match after adding a guide — one missing surface creates dead links or orphaned pages.
- Cache-bust JS assets or returning browsers run stale code after a green deploy — version the script src in _layouts/default.html with ?v={{ site.time | date: '%Y%m%d%H%M' }}.
- Mermaid syntax errors render silently as `.error-text` divs with "Syntax error in text" — they do not fail the build. Validate diagrams before pushing, not after.
- Duplicate heading IDs (kramdown auto-generates IDs from heading text) cause TOC links to scroll to the wrong element. Always check for duplicate IDs on pages with repeated heading text like "Further learning:".
