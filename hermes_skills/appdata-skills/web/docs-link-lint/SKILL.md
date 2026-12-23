---
name: docs-link-lint
description: Use when editing Jekyll docs to catch broken TOC anchors.
---

# Docs link lint (Jekyll / GitHub Pages guide sites)

## When to use
- Any edit to a guide page, its Contents list, or a cross-guide link in a Jekyll Pages repo.
- A reported TOC link 404s or jumps to the top of the page instead of the section.
- Before committing docs, and again after the Pages workflow succeeds.

## Failure modes this catches
1. **`.md` links 404.** Jekyll serves pretty URLs (`/docs/a/b/`), never the `.md` file. `[x](./y.md)` 404s; write the rendered route.
2. **Wrong relative depth.** A page at `docs/a/b.md` is served at `/docs/a/b/` — a directory one level deeper than the source file. From there a sibling `docs/a/c.md` is `../c/`, and a guide in `docs/modules/csm/` from `docs/modules/itsm/itsm-guide/` is `../../csm/csm-guide/`.
3. **Setext capture.** A non-blank line immediately followed by `---` becomes an H2. A stray TOC bullet `- [Further learning:](#x)` directly before `---` creates a fake `<h2 id="x">` at the top, so the real heading gets `x-1` and the link jumps to itself. Keep TOC entries inside the list and leave a blank line before `---`.
4. **Duplicate heading slugs.** The same heading text twice yields ids `x` and `x-1`; anchors silently hit the first. Give the real heading `{#unique-id}` and point the TOC at it.
5. **Emoji headings.** Kramdown strips the emoji: `## 🎓 Official Learning Resources` becomes `official-learning-resources`, so `#-official-learning-resources` is broken.

## Generated pages with repo-file links (non-Jekyll HTML hubs)

Data/code hub pages (e.g. a strategy hub rendered to standalone HTML) often link
to files the app server serves from the repo root under an absolute path like
`/code/<path>`. That path exists ONLY on the dev server — GitHub Pages serves
just `docs/`, so every such link is dead on the deployed site. The fix pattern:

1. **Stage the referenced files into the published tree** under `docs/code/<path>`
   preserving their repo-relative structure (copy from the repo root).
2. **Rewrite the links to relative** `code/<path>` — they then resolve both on
   the local dev server and on Pages, since the page and the staged tree live
   under the same site root. Never leave an absolute `/code/...` href in a page
   that will be deployed to Pages.
3. **Files that exist in no repo get an honest state, not a dead link** — render
   them as "not published" instead of a 404 target. Do not fabricate content.
4. **Add a pre-deploy gate** that fails the build if any referenced path is
   neither staged nor declared in a tracked allowlist (a `check_code_links.py`
   style script wired into the Pages workflow before the upload step), so a new
   dead link cannot silently ship.

Blank reference fields are a separate defect class: count them (rows with no
`code_path`), but they are data-completeness, not broken links.

## Run the repo linter
```
python3 scripts/lint_links.py <repo-root>
```
Exits 1 on any ERROR. Prints `file:line [SEV] message`.
- ERROR — will 404 or anchor is missing
- WARN — duplicate slug, setext capture, suspicious link

## Run the live crawl
```
python3 scripts/check_live.py
```
BFS-crawls the deployed site (edit `BASE`, `HOST`, `PREFIX` at the top), checks page status and every `#anchor`. Run it only after the Pages workflow reports success — a local preview does not use Jekyll pretty URLs or kramdown slugging.

## Fix recipe
- `.md` link -> rendered route with the right depth (`../name/`, `../../dir/name/`).
- Stray TOC bullet before `---` -> move it into the list; one blank line before `---`.
- Duplicate slug -> add `{#unique-id}` to the heading; update the TOC to that id.
- Emoji anchor -> drop the leading `-` after `#`.
- Commit -> push -> wait for the Pages run -> re-run `check_live.py`.

## Pitfalls
- Files are CRLF. Edit with `open(p,'rb')` byte replace or `newline=''`, otherwise Python rewrites every line ending.
- Exclude `*.backup-*.md` and `.git`; backups repeat the old broken links and drown the report.
- `../` from a page goes up from its *served directory* (filename + `/`), not from the source file's folder. This is the single most common mistake.
- Kramdown's emoji slugging is **not** consistent: some pages keep a leading hyphen (`## 🎓 Official Learning Resources` -> `-official-learning-resources`), others drop it. The repo linter cannot know which; for emoji headings trust `check_live.py` and let it rewrite the anchor to the real id.
- Raw HTML `<a href="x.md">` links bypass markdown linting unless checked separately (the linter now scans both).
