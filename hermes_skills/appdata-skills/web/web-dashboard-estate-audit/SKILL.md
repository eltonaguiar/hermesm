---
name: web-dashboard-estate-audit
description: Audit dashboards/links for dead, stale pages.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [dashboard, audit, link-check, stale, second-opinion]
    category: web
---

# Web dashboard-estate audit

## When to Use

Use when the user asks to evaluate "all the links" across navigation paths (e.g. an
Investment hub menu or /investments/all-dashboards.html), check dashboards for dead /
stale / placeholder data, or wants the site's pages reviewed with AI second opinions
via the open AI-chat tabs. The user expects EVERY listed URL evaluated and results
committed (report file in the review repo) plus a COMS update with a second-look request.

## Procedure

1. **Build the canonical URL inventory** from the nav/directory pages: fetch the index(es),
   extract every internal href with `https?://[^\s)]+"` on the page text, dedupe after
   dropping fragments (`#...`) but KEEP the path. Never collapse to the domain — a cut at
   the first `/` destroys per-page granularity.
2. **Parallel HTTP sweep**: ThreadPoolExecutor over the URLs (curl/urllib), record the final
   status after redirects, flag non-200. Treat 403 as AMBIGUOUS (WAF/anti-bot vs gone) —
   confirm each in the authenticated agent browser before calling it dead. 404s are dead
   until proven moved. A browser-confirmed body containing `Access forbidden! … no index document
   or the directory is read-protected` is a hosting misconfiguration (the path lacks an index file),
   not a WAF block — classify it dead/broken-config once reproduced.
3. **Freshness beyond status**: grep page text for placeholder markers (`Loading...`, zero
   counts, `last updated` dates older than ~48h, empty table bodies). A 200 page can still
   be stale or broken; status alone is never enough for JS-rendered dashboards.
4. **AI second opinion**: send the inventory + findings to the AI-chat tabs the user points
   at (OpenRouter room, 1min.ai, …) asking for prioritization and moved-path guesses. Before
   harvesting, assert the sent prompt echoes in `document.body.innerText` — an unhydrated
   landing (login/room not loaded) means the send did nothing. Harvest by slicing innerText
   at the marker; never return DOM handles through `js()`.
5. **Deliverable**: aggregate into a report (status table grouped healthy / dead / stale /
   needs-browser-check), save it to the review repo `docs/`, push, verify the live URL, then
   publish a COMS note with a pointer and "second look requested".
6. **Fan out big inventories**: shard the sweep by navigation section across parallel subagents,
   monitor every dispatch to completion, then aggregate into the single report + COMS note. The
   user expects /parallel-dispatch usage with continuous monitoring on large audits.

### Reachability is a separate check from status (a 200 page can be unreachable)

Every page can return 200 and still be effectively dead because nothing links to it. Status sweeps cannot
see this. Run a href-graph breadth-first traversal from the real front door:

1. Build adjacency from every internal `href` of every page, then BFS from `index.html`. Report three sets:
   reachable, **orphaned** (not reachable from the entry point), and **zero-inbound** (nothing anywhere
   links to it — strictly worse, because even the pages that link it are themselves unreachable).
2. Report the counts, not just the warnings: "19 of 58 reachable, 39 orphaned, 20 zero-inbound" is a
   finding; a list of 39 filenames is not.
3. Fix discoverability with ONE durable destination — a generated `all-pages.html` listing every page
   grouped by function with its inbound-link count and an ORPHAN / NO INBOUND badge — plus a single link
   to it from the entry page's `<nav>`. Do not hand-edit 39 pages' menus.
4. Re-measure after the fix and state the before/after count (e.g. 19/58 → 59/59).

Use `scripts/reachability.py`; it does the graph, the BFS, and the report in one pass.

## Pitfalls

- **Extract `href` with a quote-agnostic regex.** `href="([^"]+)"` silently skips `href='...'`, so a page
  you just generated with single-quoted links reads as unlinked and you publish a false "still broken"
  report. Use `href\s*=\s*["']([^"']+)["']`. Verify a fix by re-running the same measurement that found
  the bug, not by eyeballing the HTML.
- **Attribute console errors before blaming the page.** Count `<script src>` and inline `<script>` blocks
  first. A stack trace naming a file that appears on zero pages (browser-extension background scripts,
  password-manager or DLP agents) cannot be the site's, and no amount of page debugging will fix it. A
  page with zero scripts cannot emit a script error at all — that single count settles the question.
- **Staleness must be measured from the SOURCE artifact, not the render date.** A page stamped "rendered
today" can carry week-old source data, and a page claiming "refreshed every 2 hours" can be days stale.
  Read the source JSON/artefact mtime and publish that; a prose refresh cadence is a promise, not a
  measurement. Prefer one generated `as_of` + staleness badge over per-page text.
- **A page with no generator, no backing JSON, and no dates is unverifiable, not authoritative.** Before
  quoting any number from a dashboard, check: is there a script that produces it, is there an output
  artefact, is there a date? If all three are missing, the figure cannot be re-run or aged — reproduce it
  in-parent under a stated assumption or label it unverifiable. A partially reproducible page is the
  common case: one headline cell matches to two decimals and another is several points off, which means
  the method is shared and one cell is simply wrong.
- **Sweep `/favicon.ico` with the pages.** Browsers request it on every page, so a missing icon is a
  site-wide 404 that pollutes every console; check it and add a real ICO plus `<link rel="icon">`.
- A single directory page is often incomplete — cross-check against the site sitemap, footer
  nav, and the repo source (e.g. `git ls-tree` for the docs/workflows tree) before claiming
  full coverage.
- Interactive dashboards render client-side: curl sees a shell, not the data state. Fetch in
  the browser when a page looks empty.
- For GITHUB WORKFLOW inventories specifically, use the git tree (`git ls-tree -r
  --name-only origin/main | grep -E '^\.github/workflows/'`) — the Actions "workflows" UI
  page is partial/paginated and is not the true list.
- Use exactly the tabs/resources the user names; do not substitute alternatives. If a tab is
  an unhydrated landing, say so rather than claiming the model reviewed it.
- Driving via opencode browse (`browse` CLI): pair it with the AGENT browser by running
  `browse pair` and pasting the printed code into the browse extension's Options > advanced >
  "Pair with a code" on the agent profile (port 9240). Address commands with
  `--browser chrome-this-computer-2` (the second "Chrome on this computer" entry). The
  `execute` sandbox has no Node modules and no `document` — use `browse eval --tab <id>
  --code '<JSON.stringify(...)>'` for reads, and `fill`/`type`/`press` refs from `snapshot`
  for inputs. Do not pair/use the user's everyday Chrome unless they explicitly ask.

Support scripts: `scripts/link_sweep.py` (URL-per-line file -> status map); `scripts/reachability.py` (href-graph BFS from the entry page -> reachable / orphaned / zero-inbound report).
