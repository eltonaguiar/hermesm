# BESTIEJOB pipeline & quality gates

Depth behind the SKILL.md procedure: how data reaches the live page, and the gates
that keep junk and dead links off it.

## Data flow

```
sources (Adzuna, LinkedIn guest, ATS APIs, partner sites)
        |  scripts/daily_job_scan.mjs  (writes jobs.json + public copies)
        v
jobs.json  ──(system of record)──┐
        ^                        │
        │ scripts/sync_readme_to_jobs.mjs  (README rows -> jobs.json,
        │   skips listing URLs and undated rows)
README.md curated tables         │
        │                        v
        └──────── tools/build_site.py ──> public/jobs-data.json
                                          public/index.html  (THE live page)
```

- `build_site.py` reads the **union**: jobs.json leads; a README row survives only
  where jobs.json has no URL for it. So a row can live in README, in jobs.json, or
  both — and the page shows the union after filtering.
- The page serves only committed files. Rebuilding locally then forgetting to commit
  `public/index.html` + `public/jobs-data.json` leaves the live site unchanged.
- Hourly workflow step order: scan → sync → verify_links (liveness) → build_site → commit.

## Board invariants: reading the gate, and the two bugs that kept it red

The gate (`scripts/board_invariants.py`, run by `board-invariants.yml`) audits **README.md**, not
`jobs.json`. `scripts/normalize_board.py --apply` is what removes the rows it flags, and it rewrites
README, `jobs.json` and `inbox/`.

**Rule: a gate must judge by the same rule its producer enforces.** When `outside-window` sat red at a
permanent ~88 rows against a ratchet of 43, the cause was not stale data — `daily_job_scan.mjs` had
`MAX_AGE_DAYS = 45` while README and the gate both promised 30. Rows aged 31–45 days were ingested every
hour, carried, then failed the gate, so the count could never fall. Align the ingest window to the
published rule; do not relax the gate. When you change the constant, the README footer line that states
the window interpolates it, so it corrects itself.

**Rule: never delete lines before enumerating them if another component deletes by line number.**
`strip_scan_echo()` removed the scanner-echo block from the text ahead of `parse_readme`, which then
enumerated the shortened string — so every reported line number after the block was short by the block's
height (a row at L762 was reported at L706, exactly 56 lines of echo). `normalize_board` deletes by that
number, so each hourly prune removed ~90 innocent rows and never touched the 88 violations. Blank a span
with `chr(10) * removed.count(chr(10))` instead of cutting it; indices then stay 1:1 with the file.

**Rule: when two prunes disagree, believe the artifact, not the summary.** The same findings drove two
mechanisms: the `jobs.json` prune matches by **URL** (and worked), the README prune matches by **line**
(and was off by 56). The tell was `jobs.json` dropping to 18 stale rows while README still held all 88 —
same findings, one clean artifact, one untouched. That split is the diagnostic: it rules out "the data is
stale" and points at the index.

**Verifying a fix that touches the gate:** import the module before trusting the commit
(`python3 -c "import ast; ast.parse(open(path).read())"` or an actual import) — a string with a real
newline inside it parses as fine text and fails as code, and a syntax error there breaks both the gate and
the prune. Then dry-run `normalize_board.py --json` and confirm a known row's reported `line` equals
`grep -n`'s answer. Only then let a prune run.

## Listing vs posting URLs (is_listing_url)

`tools/jobs_consolidate.py::is_listing_url(url)` returns True for aggregator
search/category pages that are NOT postings. Rules are per-host path regexes:

| Host | Listing shape (drop) | Real posting shape (keep) |
|------|----------------------|---------------------------|
| jobs.ca | `/<company>` (no /jobs/) | `/<company>/jobs/<slug>-<hash>` |
| wellfound.com | `/role/...` | (job detail pages) |
| indeed.* | `/q-...` | `/viewjob?jk=...` |
| linkedin.com | `/jobs/<keywords>-jobs` | `/jobs/view/<id>` |
| adzuna.* | `/<keyword>` | `/details/<id>` |

Enforcement points:
- `scripts/sync_readme_to_jobs.mjs` (JS copy of the rules) — keeps the feed clean.
- `tools/build_site.py` — MUST also call `is_listing_url()` on BOTH `jobs_json_rows()`
  and the README-derived rows. The sync script only filters the feed; without a
  render-time check a hub URL that lives in README still renders as a job card.

Symptom this prevents: a card titled "ServiceNow Technical Architect" whose link is
`https://www.jobs.ca/accenture` — a company hub, not a posting.

## Liveness gate (tools/verify_links.py)

Purpose: drop postings whose URL is truly gone; never drop a live one.

- **Dead = 404 / 410 / 451 only.**
- **Keep (unknown, not dead):** 403 / 429 / 999 / 5xx and transport errors
  (timeout, DNS, TLS). These are bot-walls on live postings — LinkedIn, Indeed,
  Workday, Cloudflare all block a headless prober while the page is fine in a browser.
- Cloudflare hosts (jobs.ca) return **403** for both live and dead pages, so status
  alone can't tell. Options: parse the body for "no longer available"/"removed from
  <site>", or maintain a manual blocklist.
- Scope: probes only rows posted within `--days` (default 2), not all ~5k, so an
  hourly run is tens of requests. `verifiedAt` stamps each row; `--recheck-hours`
  (default 6) skips re-probing within the window.
- `--blocklist dead_urls.txt` appends confirmed-dead URLs; `build_site.py` honors that
  file via `dead_url_keys()` so a dead link HTTP can't verify is still suppressed.

## CI / runner traps

- **Playwright runner:** pin workflows that install a browser to `runs-on: ubuntu-24.04`.
  `ubuntu-latest` can roll to a release Playwright rejects
  (`Playwright does not support chromium on ubuntu26.04-x64`) — install then fails and the
  gap scan silently does nothing under `continue-on-error`.
- **Headless shell:** Playwright ≥1.49 defaults `chromium.launch({headless:true})` to the
  `chrome-headless-shell` build. Install it explicitly:
  `npx playwright install --with-deps chromium chromium-headless-shell`.
- **Resilient launch:** gap_scan.mjs tries headless-shell → `channel:"chromium"` →
  `executablePath` override rather than aborting the whole scan on one launch failure.
- **`continue-on-error: true` hides failures.** Read per-step logs, not the run badge,
  before calling a cron healthy.
- **A dispatch that lands mid-commit races the push.** The scan computes its commit, then a human or
  another workflow commits to `main`, and the rebase dies on a stale local commit
  (`could not apply <sha> … failed to push some refs`). The data is usually correct — re-dispatch once the
  tree is quiet rather than "fixing" the scan. Distinguish this from a real failure by checking whether the
  run printed a plausible row count before the push error.

## Large files via API

`gh api repos/<owner>/<repo>/contents/<path> --jq .content` yields `null` for files
over ~1MB (jobs.json is multi-MB). Fetch
`https://raw.githubusercontent.com/<owner>/<repo>/main/<path>` instead — but never use raw as the
base of a write: it is CDN-cached for minutes, so a PUT built from it silently reverts commits made
since the cache filled. For a read-modify-write, fetch the blob by sha via
`git/blobs/<sha>` and get the current sha from `contents/<path>?ref=main`.

## Case-only filename duplicates

A repo containing both `NAME.MD` and `NAME.md` keeps `git status` dirty forever on a
case-insensitive filesystem and wedges `pull --rebase`/`push`. Remove one, or make
file edits through the GitHub Contents API when git won't proceed.
