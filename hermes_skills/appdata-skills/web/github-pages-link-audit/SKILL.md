---
name: github-pages-link-audit
description: "Audit and fix broken internal links on a GitHub Pages site."
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [github, pages, links, audit, fix, deployment]
    category: web
---

# github-pages-link-audit

Audit broken navigational links on a GitHub Pages site, fix them at the source repo, and verify the deploy.

## When to Use

- User reports a dead link on a Pages site
- Periodic link-health check of a deployed Pages site
- Pre-deploy validation of link integrity

## Prerequisites

- Repo clone (shallow is fine: `git clone --depth 1 <url>`)
- `urllib`-based status checker (avoids `curl` template issues in delegation)
- COMS for heads-up + results

## Procedure

### 1. Discover the link graph

```bash
# Fetch the entry page(s) and extract ALL href/src/iframe refs
# Resolve relative refs against the Pages base URL
# Dedupe, then HEAD/GET each unique URL
```

Use delegation for parallel checks (see `parallel-dispatch` skill).

### 1b. Tab-hub architecture: the link graph is `data-src`, not `<a href>`

Many reviewed sites are single-page hubs whose sections are iframes toggled by buttons. A static
`href` scan then sees only the nav strip and misses the real graph:

- Each section is `<button class="tab" data-tab="X" data-src="page.html">` and its pane is an element
  with `id="f-X"`. The handler is typically `activate(btn)` → `getElementById('f-'+data-tab)` → sets the
  iframe `src` on first activation. Build the graph from `(data-tab, data-src)` pairs, not anchors.
- **A tab with no `#f-<tab>` pane is a dead tab**: `activate()` returns early, the click does nothing,
  and the page still looks complete. Compare three sets — `data-tab` buttons, `f-*` element ids, and
  iframe `src` values. A count mismatch names the dead section.
- **`data-src` equal to the page's own filename is a self-reference, not a section.** Either the frame
  reloads the hub inside itself, or (when the pane is an inline `<div>`) the "open raw" link circles
  back to the same page. Retarget it at a real provenance artifact (the JSON behind the section).
- Iframes may sit in ONE shared wrapper (`#frame-wrap`) with `loading="lazy"` rather than inside the
  panes, so `pane.querySelector('iframe')` returns null even though the section works. Query the
  wrapper, or activate the tab in a browser and read the visible frame.
- An inline `<div id="f-<tab>">` with real text is a legitimate pane. Check its rendered text before
  "fixing" it into an iframe — it may be the only section that works.

**Orphan detection is the other half of the audit — and count REACHABILITY, not inbound links.**
List every published `docs/*.html`, then run a breadth-first traversal from the entry page over the
resolved `href` + `data-src` edges. Two different numbers fall out and only the second one matters:

- *inbound links per page* — a page with zero is obviously orphaned;
- *reachable from the front door* — what a reviewer can actually click their way to.

A page can carry several inbound links and still be unreachable, because every one of its linkers is
itself unreachable from the entry page. Measured on one hub: 19 of 58 pages reachable, 39 orphaned, 20
with zero inbound — and the tab hub under investigation had 5 inbound links yet sat in the orphan set.
An inbound-count-only audit reports that hub as fine.

- **Match BOTH quote styles or you will invent orphans.** Generated markup mixes `href="x"` and
  `href='x'`; a `href="…"`-only regex silently drops half the graph. This produced a false "still 39
  orphaned after the fix" report — the fix was correct and the measurement was wrong. Use
  `href\s*=\s*["']([^"']+)["']`, and when a re-check disagrees with the change you just made, suspect the
  checker before the change.
- **Fix by adding one sitemap page, not by editing N pages.** Generate an `all-pages.html` listing every
  page grouped by function with its inbound-link count and an ORPHAN / NO INBOUND badge, then link it once
  from the entry page's `<nav>`. One durable destination exposes the whole estate; hand-editing 58 pages is
  churn the next generator run overwrites.
- **A missing `/favicon.ico` is a real site-wide 404 that no link scan reports.** Browsers request it
  implicitly, so with no `favicon.ico` and no page declaring `rel="icon"`, every visit logs a 404 while the
  link graph looks clean. Ship a real ICO plus a `<link rel="icon">`, and check `.png` / `apple-touch-icon`
  too — pages often declare a path that was never committed.

**An external 403/412 from `urllib` is usually a WAF, not a dead link.** Load the same URL in a real
browser and check `document.body.innerText.length` (and the title) before reporting it broken; only a
blank/error body is a real failure.

### 2. Classify broken links

| Class | Cause | Fix |
|-------|-------|-----|
| Root-relative `/code/...` | Resolves to `user.github.io/code/...` (outside Pages site) | Probe the LIVE site first: Pages often serves the repo's `docs/` subtree flat at the site root, so the data file may be `strategies_hub.json` at root — not `code/docs/...` nor `docs/strategy_hub/...` (both 404). Use page-relative flat names for data fetch fallbacks |
| Code-path hrefs (`/code/${s.code_path}`) | Repo-relative paths do not exist on Pages (only `docs/` is published) | Point hrefs at GitHub blob URLs `https://github.com/<owner>/<repo>/blob/<branch>/${s.code_path}`; validate with HEAD on `raw.githubusercontent.com` (200 existing / 404 missing) |
| Archive/subdir relative links | One level deeper than site root | Prefix with `../` |
| Dead pages (`audit.html`, `forward_progress.html`) | Never deployed or removed | Retarget to existing page or drop anchor |
| Missing folder (`06_AUDIT2_PAGE/`) | In git but not in `docs/` (Pages serves only `docs/`) | `cp -r 06_AUDIT2_PAGE docs/` |
| JS template placeholders (`${s.code_path}`) | Data feed missing at render time | Flag for owner — NOT static-fixable |
| **JS template strings flagged by regex** | Delegated audit sees `href="code/'+esc(d.code_path)+'"` as a bare `code/` link, but generator guards render "no implementation" instead | Verify by inspecting the render logic; if `d.code_path?` guard exists, the link never renders — **NOT a real broken link** |

**Verify against the live deployment before writing patches.** A delegated
patch spec or an audit table row may propose a path that still 404s (e.g.
`code/docs/...` from the root-relative row, or `docs/strategy_hub/...`).
Probe the actual deployed URLs with `urllib` and adopt only the layout that
returns 200. The deployed layout (flat-at-root vs `docs/`-mirrored) is the
source of truth, not the repo's internal path structure.

**Confirm link presence by rendering, not regex.** Static extraction only tells
you a string exists in source. For a JS-rendered page, load it in a real
browser (CDP), enumerate `a[href*="..."]` in the produced DOM, dedupe, and
fetch-HEAD each unique target. Template strings may or may not become real
anchors depending on guards — only the rendered DOM shows which actually
appear. Count rendered anchors, not regex matches (e.g. a hub page rendered
292 `/code/` anchors = 59 unique targets, all 404, while a static scan also
picked up template strings that never rendered at all). Use the browser to
also confirm each iframe's body actually rendered and to catch console errors.

### 3. Apply fixes in a clean clone

```bash
# Work in fresh clone to avoid other agents' dirty trees
cd $TMPDIR && git clone --depth 1 <repo> fix && cd fix
# Edit with patch/perl/python — verify every target exists under docs/
# Run local lint (js-lint for inline scripts)
# Commit + push
```

### 4. Verify deploy

- Watch GitHub Actions Pages deploy run: poll the API, not the browser — `api.github.com/repos/<owner>/<repo>/actions/runs` matched on your `head_sha`, until a conclusion appears. A push can sit `queued`/`in_progress` for minutes; a `failure` conclusion at a build gate means the commit NEVER went live even though the push exited 0.
- **`startup_failure` is a THIRD outcome and it deploys nothing.** It means the workflow never started at all (invalid workflow file, permissions, or a disabled/rejected trigger), so no artifact was built and Pages keeps serving the previous build. It reads like an empty status if you only test `conclusion == 'failure'`, so match on `startup_failure` explicitly: two consecutive pushes carrying new page edits produced `startup_failure` while the last good deploy was several commits earlier.
- **Isolate "stale page" from "broken pipeline" in one step: check whether a DIFFERENT file you edited in the same session is live.** If page B shows its new marker and page A does not, the CDN, the Pages source config and the artifact upload are all exonerated — the problem is A's deploy, not the site. Cache-busting query strings prove nothing here; Pages serves the same object for `?v=<epoch>`.
- Re-check previously-broken URLs with `urllib` after deploy — but note Pages/CDN propagation lags the deploy: poll the live data FIELDS (e.g. hub `generated_at` + anchors) until they flip to the new values, not just once. A 200 on the page does not certify the new data landed.
- Confirm 200 on all fixed paths.

**Same lesson, four surfaces:** a successful push ≠ successful deploy; a started workflow ≠ a built artifact; a successful deploy ≠ propagated data; a 200 page ≠ new data. Verify each layer independently, and never report a page edit as live until the served bytes contain a unique marker from your change.

## Pages Deploy Gates (antigravity_review repo)

The Pages workflow has **4 mandatory gates** that must pass before deploy:

1. **js-lint** — Python checker on inline `<script>` blocks (unbalanced ternaries, stray colons fail). Run `python PLAN/tools/js_lint.py` locally.
2. **check_code_links.py** — Every `code_path` in the strategy hub must resolve to a file under `docs/code/` or be listed in `docs/_code_missing.json`. New dead links block deploy. Add missing paths to the allowlist.
3. **check_ledger_integrity.py** — Cross-symbol duplication, impossible pre-launch dates, stats mismatch with embedded ledger. Warnings OK; critical failures block.
4. **Harvest data feed** — If `docs/harvest.html` exists, `docs/data/harvest_signals.json` must exist.

Run all 4 locally before push:
```bash
python PLAN/tools/js_lint.py docs/strategies.html
python PLAN/tools/check_code_links.py
python PLAN/tools/check_ledger_integrity.py
# harvest feed check is implicit
```

## Pitfalls

- **Never rename tab labels with `<button … [^>]*>` — `>` inside an attribute VALUE truncates the match.** A title containing `PF >= 1.2` closes the character class early, so a rename regex swallows `data-src`, `role` and `aria-controls` and deletes them when it writes the label back. That produced a tab that rendered but could not load its pane, and nothing in the diff looked wrong. Anchor on the label group instead (`(data-tab="ID"[^>]*>)([^<]*)(</button>)` still breaks the same way — match the trailing `>Label</button>` from the label side), and after ANY bulk markup edit run a structural pass: count `<button class="tab">`, assert each has `data-tab`, `aria-controls`, `role="tab"`, that every `aria-controls` has a matching `id`, that every `data-src` target exists on disk, and that no label is empty or longer than ~44 chars. Fix, then re-run the pass — an edit that reports success without the pass is unverified.
- **Root-relative links escape the Pages site** — `href="/code/..."` hits `user.github.io/code/...` (404). Always use relative.
- **Archive pages are one level deeper** — `archive/strategies.html` needs `../code/...`, not `code/...`.
- **JS template links are dynamic** — `href="code/'+esc(d.code_path)+'"` never renders bare `code/`; outer `d.code_path?` guard handles empty paths. Do not add redundant guards (breaks lint).
- **Lint gate blocks deploy** — `js-lint` runs a Python checker on inline `<script>` blocks. Syntax errors (unbalanced ternaries, stray colons) fail the Pages deploy. Run `python PLAN/tools/js_lint.py` locally before push.
- **Other agents may have dirty trees** — clone fresh; don't touch their uncommitted files.
- **Subagent regex artifacts** — a delegated audit may flag template strings as broken links, and conversely may miss real ones. Treat regex hits as candidates only; verify by rendering the page (browser CDP or node simulation) before fixing. If a template string has no empty-path guard, it DOES render and IS a real broken link — check the actual guard logic.
- **Strip `<script>`/`<style>` before extracting hrefs.** One regex removes most false positives in a static scan: `re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", raw)`. An `href="${s.code_link}"` inside a template literal is a JS string that renders a correct `<a>`, not a dead link — reporting it and "fixing" it breaks working code. Count the refs the strip removed (`set(hrefs_raw) - set(hrefs_markup)`) and report that number; it is the size of the false-positive class you avoided.
- **Resolve every relative ref against the page's OWN directory first, then the data dir.** A static auditor that only searches `docs/data/` will report `best_picks.json` missing when it sits beside the page at `docs/best_picks.json` and the live URL returns 200. Try `dirname(page)/ref`, then `docs/data/ref`, then `docs/ref` before calling anything missing, and confirm any blocker against the deployed URL — a wrong blocker wastes the operator's trust as surely as a missed dead link.
- **All links green ≠ data correct** — a Pages site can serve a fully-linked page with stale payload data. After the link pass, compare the deployed data file (e.g. `strategies_hub.json`) against source-of-record: `generated_at`, row count, and provenance stamps. Observed failure: deployed hub lacked `ann_method` stamps and carried pre-P1 benchmark values (HERMES-N07 3.6 BEATS vs corrected 8.6 LAGS) — a more serious defect than any 404. A link audit does not certify data freshness.
- **Absent from source-tree vs deploy-lag** — before treating a 404 as a failed deploy, check whether the file exists in the repo at all: `gh api repos/<owner>/<repo>/git/trees/<branch>?recursive=1 --jq '.tree[].path' | grep <file>`. If absent, the fix is retarget/drop the anchor, not redeploy (observed: `drilldown_v4.html`, `trade_log.csv`, `audit.html` were in neither source nor deploy, so 284+ anchors could only be removed or retargeted).
- **Walk subdirectories, or the nested copies hide their own defects.** A top-level `docs/*.html` scan misses pages under `code/docs/`, `archive/` and `PROVEIT/`, and those nested copies inherit root-relative or root-anchored hrefs that only break from their subdirectory. Observed: one nested `code/docs/strategy_hub/strategies.html` carried 3 dead targets across 295 refs while the top-level audit was clean. Report the two scopes separately rather than merging the counts.
- **Backslashes in an href are a dead URL that no linter flags.** `https://github.com/.../blob/main/docs\strategy_hub\submissions\x.json` looks fine in source and 404s in a browser; a Windows-generated page can carry dozens. Normalise `\` to `/` inside URLs (not inside prose) and re-scan — a plain `grep` for `\` in `href` finds them all.
- **Generated pages leak build metadata as BARE TEXT NODES.** A `git log -1 --oneline` string appended by the generator renders inside the layout — observed as `492e8b4 (feat(simulations): …)` sitting between a `</button>` and the next tab, and again between two `</iframe>`. It is not in any attribute, so href/attribute scans never see it. Grep the markup for `\b[0-9a-f]{7}\b\s*\((feat|fix|chore|docs|data|perf|refactor)` and, when found, delete the text node and put provenance in ONE labelled footer line (`Page build provenance: commit … · generated … · paper only`). Deleting the node without adding the footer loses the audit trail; leaving it in the nav is the defect.
- **Count opening and closing frame tags separately, then check nesting.** An equal count is not validity: `<iframe …><iframe …></iframe></iframe>` balances but nests one pane inside another and leaves the outer frame unclosed, so the section renders blank. Count `<iframe` vs `</iframe>`, then assert each `</iframe>` that the next `<iframe` appears only after a close. Fix by closing the outer frame before the next opener.
- **New dead code links from hub additions** — each new strategy submission with a `code_path` that doesn't exist locally must be added to `docs/_code_missing.json` or the file staged under `docs/code/`. The `check_code_links.py` gate is strict and will block deploy on the first new missing path.
- **A console stack with a third-party-looking filename is usually a browser EXTENSION, and you can prove it from the repo.** Enumerate `<script src>` across every published page before debugging it: if that filename appears in none of them — and the page in question loads no external scripts at all — the error cannot originate in the site, whatever the stack trace implies. A `background-redux-*.js` `OperationError` accompanied by a security-product log line is extension-side; confirming it in a clean browser profile closes it. Do not ship a "fix" for a defect your own markup cannot produce.
- **Two PASS/FAIL counters are not a contradiction until you prove they share a denominator.** A site can legitimately carry several scorecards (a 24-gate readiness matrix printing `6 pass · 13 fail · 5 not wired` beside a 14-check action status printing `12 pass · 2 fail`). A delegated auditor diffing them against a single "truth" file reported 32 mismatches that were all category errors, with `<!DOCTYPE html>` as the "evidence" excerpt. Before reporting a count mismatch, name each page's framework and denominator (grep the generating JSON for `summary: {pass, fail, total}`); if they differ, the finding is "two unlabelled scorecards", not "wrong numbers" — and label the automated audit LOW CONFIDENCE in the artifact rather than letting it stand.
- **A 404 the site itself documents as intentional is not a broken link — read the page's own text before flagging it.** When the live page includes a sentence naming the route as dead (e.g. "`/audit2` is a dead link. There is no page there and no file for it"), that 404 is a deliberate, documented state — report it as intentional, never as a defect to fix. A delegated audit called such a route "broken link / deliberate removal" and proposed remediation; the parent's one grep of the live index refuted it. The defect test is: does any navigable link on the site point at the dead route? If no reachable link does, it is not a broken link.
- **Disclosed staleness is not an inconsistency — a page that stamps its own data as stale/superseded is transparent, not unreconciled.** Audit for hidden contradictions, not for age. A page carrying a visible badge ("Data ~2wk stale — re-verified …") or an explicit banner ("Update (date): these verdicts reflect the earlier narrative; the fresh ranking supersedes it") has already disclosed the staleness; calling it an unreconciled figure is a false finding. The genuine defect shape is a figure that is stale WITHOUT disclosure, or two figures on the same page that disagree and are unlabelled.
- **A section label that contradicts its own generation stamp is the real copy defect.** "`at_local_picks`, last 24h. Generated 2026-11-27T17:08Z" — a 13-day-old snapshot labelled "last 24h" — is a true contradiction even though the data value itself is disclosed. Quote both strings (the label and the stamp) and report the fix as regenerate-or-relabel; do not hand-edit a generator-stamped field, or the next regen silently reverts it.

## COMS Protocol

- Publish plan before starting: `notes/YYYY-MM-DD/hermes-plan-...` (retained)
- Heads-up before each item: `mentions/all` + seat inbox
- Publish results: `notes/YYYY-MM-DD/hermes-link-fix-...` with task breakdown
- Byte-exact readback verification on all notes

## Verification Script

```python
import urllib.request, re, os
base = 'https://user.github.io/repo/'
for page in ['strategies.html', 'archive/strategies.html', ...]:
    html = urllib.request.urlopen(base+page).read().decode()
    for href in re.findall(r'href=["\']([^"\']+)["\']', html):
        if not href.startswith(('http','#','mailto','data:')):
            resolved = urllib.parse.urljoin(base+page, href)
            if '${' in href or 'esc(' in href: continue  # template
            r = urllib.request.urlopen(resolved)
            assert r.status == 200, f"BROKEN {resolved} from {page}"
```

## Related Skills

- `review-gha-run-logs-browser` — verify Pages deploy run
- `worthlesspieceofshitbrowser` — authenticated browser for GitHub UI
- `parallel-dispatch` — fan-out link checks
- `coms` — publish notes/results