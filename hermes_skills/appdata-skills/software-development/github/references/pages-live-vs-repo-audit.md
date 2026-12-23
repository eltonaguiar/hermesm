# Auditing a published GitHub Pages site against its source repo

## When to Use

Use when asked to review a published Pages site (live URL vs repo), check a page's figures for staleness/consistency, or verify "is this page up to date". This is a *content* audit — distinct from `pages-deploy-verify.md` (proving a deploy landed).

## Procedure

1. **Find the site root.** GitHub Pages builds from a root `index.html` or a `docs/` folder. `git clone --depth 1` the repo and confirm which: `git ls-tree -r --name-only HEAD -- '*.html' | grep -E '(^|/)index\.html$'` — if it matches `docs/index.html`, prefix every route with `docs/`.
2. **Enumerate routes.** `git ls-tree -r --name-only HEAD -- '*.html'` gives the repo's page set (generated pages often live in `docs/`; prototypes/specs may live elsewhere).
3. **Probe the live site per route.** `curl -s -o /dev/null -w "%{http_code}" https://<user>.github.io/<repo>/<route>`. A repo file that returns 404 live means it is not deployed — but read step 6 before calling it a defect.
4. **Compare content.** `git show HEAD:<path>` vs the fetched page text. Match the page's own stamps (a "generated at" line, a banner) and the headline numbers, not byte equality — the point is whether the live page reflects the repo's current data.
5. **Check internal consistency against the cited data file.** Every aggregated page (status tables, tiers, totals) should sum to the count the page itself advertises, and the per-row counts should match the JSON the page cites (`git show HEAD:<datafile>`). Resolve any disagreement to the data file and quote both numbers: page vs file.
6. **Treat a 404 as intentional until the site says otherwise.** Search the site's own index for the route name plus words like "dead", "404", "no file". A deliberately unpublished prototype or page is often self-documented; the defect is a *nav link that 404s*, not an unlinked route.
7. **Staleness = label vs stamp, not age alone.** A page that says "Snapshot — kept as a record" may legitimately freeze old numbers; a page that presents a figure as current while its own generation stamp is old is the defect. The sharpest shape: a header claiming freshness ("last 24h") beside a generation stamp days older — fix by regenerating or relabeling, never by hand-editing a generator-stamped string.
8. **Gate banners need the state page.** A "14 pass / 1 fail" banner is not inconsistent if a linked state page explains the one failure. Read the explanation before flagging the number.

## Pitfalls

- A single page can carry two conflicting numbers in different sections (banner vs overview). Resolve both against the data file and report the contradiction explicitly — do not pick one.
- Sum checks are the cheapest high-value test: add the page's status counts and compare to the advertised total, then compare to the hub JSON. A mismatch on a live audit page usually means the page is stale relative to its own data source.
- Generated pages embed their own build-time values; `git show HEAD:<path>` can disagree with what is deployed if the Pages build lags the commit. When repo and live differ, fetch the live page again after a short pause before concluding the deploy is stale.
