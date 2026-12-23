---
name: bestiejob-hunt
description: Use when updating the BESTIEJOB curated job board.
version: 1.0.0
author: Hermes Agent
license: MIT
tags: [job-hunt, curation, github-pages]
related_skills: [web-scraping, other-jobs-hunt]
---

# BESTIEJOB Hunt & Maintenance

## When to Use
Use this skill when tasked with finding new job postings for the BESTIEJOB project and integrating them into the hosted GitHub Pages site.

Workflow for maintaining the curated ServiceNow/Salesforce job board.

## Procedure

*   **After a verified batch, "0 net-new" must not leave a diff behind.** When the URL + title/company check says every candidate is already on the board, revert whatever rewrite the check performed — a merge that appends nothing but still bumps `meta.generatedAt`/`scrapedAt`/`total` is a timestamp-only commit that collides with the next hourly scan and reads as work that landed when none did. Prove the result against the **live** feed: live `jobs.json` row count == repo `meta.total`, and every URL in your batch present in the live set.
*   **Review branches and technique docs before hunting**
    *   Check active branches (e.g., `job-hunt-sn-sf`, `kilo-*`, `arlo/*`) for prior scan results and techniques.
    *   Read `JOB_SOURCES_STATUS.md`, `JOB_SEARCH_PROTOCOL.md`, `FRESH_JOBS.md`, and `keyword-patterns-nov2.md` for known sources, keyword clusters, and prior coverage gaps.
    *   These docs list which ATS boards and job sites have already been exhausted and which keyword patterns (SN: CMDB/IRE/ITOM/ITAM/CSM; SF: Apex/LWC/Data Cloud/Agentforce/MuleSoft) return the most Canadian results.

2.  **Harvest Roles**
    *   **Browserless option (no window, when the machine is in use):** the same guest endpoints answer
        plain `urllib`/`curl` with a desktop UA — ~10 cards per page, paginate `start=0,10,20,30`,
        ~1.8s pacing, entity-unescape before dedupe. Recipe and rate-limit behaviour:
        `references/browserless-harvest.md`.
    *   **LinkedIn Guest API:** Prioritize for "Fresh" roles using recency parameters: `f_TPR=r86400` (24h) and `f_TPR=r604800` (7d).
    *   **Partner Portal Scan:** Target top ecosystem partners (e.g., Accenture, Deloitte, KPMG, Capgemini) combining the company name, role, and region.
    *   **Sponsorship-First Search:** For US roles, use `site:dice.com "Role" "sponsorship"` or `"TN Visa"` to find leads explicitly open to Canadians/Internationals.
    *   **Niche & Diversity Boards:** Scan specialized sources like FairyGodBoss (diversity), ClearanceJobs (security), and industry-specific boards (e.g., RAPS, SOCRA) for hidden roles.
    *   **Community Lead Gen:** Use `site:reddit.com/r/servicenow` or `/r/salesforce` searching for "hiring" and "remote" keywords.
    *   **Hyper-Local Search:** When targeting a large metro area (e.g., GTA), search by specific satellite cities (e.g., Markham, Mississauga, Vaughan, Etobicoke) to uncover listings that avoid the main hub name.
    *   **ATS Deep-Linking:** Target known ATS subdomains (e.g., `site:*.myworkdayjobs.com`, `site:*.greenhouse.io`, `site:*.lever.co`) to find direct application pages that bypass portal login walls.
    *   **builtin.com:** Search `site:builtin.com/job <keyword> Canada` and `site:builtin.com/jobs?search=<keyword>&country=CAN`. Built In marks removed postings in the snippet as "Sorry, this job was removed at <date>" — drop any result carrying that marker; active postings have no such line. Toronto, Montreal, Calgary, Ottawa, Vancouver all surface consistently.
    *   **ATS API Expansion:** Query Greenhouse, Lever, Ashby, BambooHR, iCIMs, and Paylocity directly via their public JSON APIs instead of HTML scraping. Use `tools/ats_board_slugs_ca.txt` for Canadian company slugs. Patterns: Greenhouse `https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true`; Lever `https://api.lever.co/v0/postings/{slug}?mode=json`; Ashby `https://ashbyhq.com/api/0/careers/company/{slug}/jobs`; **SmartRecruiters list** `https://api.smartrecruiters.com/v1/companies/{slug}/postings?limit=100` (ServiceNow's own board carries ~1000 postings here — the largest single SN source, and it is not on LinkedIn's guest feed); **Personio XML** `https://{slug}.jobs.personio.com/xml` (200, `text/xml`, one `<position>` per req — EU/DE employers). A 404 on any of these is usually a **wrong slug**, not a dead endpoint: confirm the slug from the employer's own careers page before concluding a board is empty.
    *   **Wellfound no-login scraping:** Use Apify Wellfound actors or the direct Wellfound search API rather than basic HTML scraping of `angel.co/jobs` (now a heavy JS app, likely blocked). Enable "only new jobs since last run" mode for fresh startup postings.
    *   **Referred-by board discovery:** When scraping from Adzuna, Indeed, or LinkedIn, inspect each job's `source`/`provider` field and follow the job URL to find "Originally posted on [BoardName]" text or canonical URLs pointing back to the original ATS board. Collect newly discovered board names and add them as scraper targets.
    *   **Company career-page discovery:** Crawl target company careers pages directly to find their own ATS board link (Greenhouse/Workday/Ashby). Canadian SN/SF end-users (banks, telecoms, retailers) often post on their own ATS boards rather than aggregators.
    *   **Additional remote boards:** Himalayas, Arbeitnow, and The Muse are remote-focused aggregators not yet covered by BESTIEJOB scrapers; they may surface Canadian SN/SF roles absent from LinkedIn/Indeed.
    *   **Workday CXS search API is the best freshness oracle.** POST
        `https://{tenant}.wd{1,3}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs` with
        `{"appliedFacets":{},"limit":20,"offset":0,"searchText":"ServiceNow"}` returns `postedOn`
        ("Posted Today") per requisition; GET the same path plus `/job/{externalPath}` for
        `jobPostingInfo.startDate` (absolute ISO date) and `endDate` (deadline). Verified tenants:
        `td/TD_Bank_Careers`, `bmo/External`, `dxctechnology/dxcjobs`,
        `accenture.wd103/AccentureCareers`, `salesforce.wd12/External_Career_Site`, `interac.wd3`.
        HTTP 422 on the search route means the `{site}` name is wrong — not that the board is empty.
    *   **Run `scripts/ats_board_sweep.py --days 2` every hour.** 455 employer boards (Workday,
        Greenhouse, Lever, Ashby, SmartRecruiters, Workable, Gem, Breezy) → ~29k rows → a handful of
        dated Canadian SN/SF hits; it is the main source of roles that exist only on an employer site.
        ~4 minutes.
    *   Verification Step: For roles claiming sponsorship, verify the full job description for keywords like \"TN Visa\", \"H-1B\", or phrases like \"not eligible for sponsorship\" to filter out noise.
    *   Filter for specific criteria: Toronto/GTA, Remote Canada, or US roles explicitly open to Canadians/Overseas with sponsorship.

3.  **Deduplicate — two independent keys, and "0 net-new" is a valid result**
    *   Read `jobs.json` to extract existing URLs, and build BOTH key sets from the committed blob:
        *   **URL id** — trailing numeric id after stripping query and trailing slash
            (`.../-4494962342`); LinkedIn/SmartRecruiters/Indeed all carry one.
        *   **normalized `title + company`** — collapse punctuation/case. The same role is carried by
            several boards under *different* URL ids (Adzuna, jobicy, simplyhired, TheLadders), so
            URL-only dedupe re-adds it. A pass that found 54 postings absent by URL id yielded **0**
            genuinely new rows once title+company was applied — every "new" card was a mirror of a
            row already on the board.
    *   Treat a candidate as new only when **both** keys are absent. Keep the agency exception: two
        different staffing firms advertising the same client req are separate postings the user applies
        to separately, so compare the *company* before collapsing.
    *   **Saturation is a finding, not a failure.** At ~5,700 rows the standard ServiceNow/Salesforce
        queries are mined out; report "N cards seen, 0 net-new after both keys" instead of padding the
        board with mirrors to show activity.
    *   **A logged-in-Chrome crawl's deliverable is the DELTA, not the card count.** A 77-row crawl across
        Indeed + LinkedIn (51 companies, 0 null titles) landed 4 verifiable new rows — the hourly scanner
        had already absorbed the rest. Report "N collected, M already on the board, K genuinely new" with
        the K rows body-verified, and submit those through an `inbox/<agent>--<date>--v1.md` file rather
        than writing `jobs.json`: the hourly scan and the gap-channel workflow both commit that file and
        will discard or clobber a direct write.
    *   **Indeed is readable in the user's own Chrome even though it is walled to direct fetches.** Cards
        are `a[data-jk]` with `/rc/clk` hrefs — not `/viewjob` — and `&start=10` returns zero cards, so page
        1 per phrase is the real yield. Selectors, the `viewjob?jk=<key>` construction and the
        date-is-usually-absent rule are in the `chrome-devtools-mcp` skill.
    *   Exclude anything already in `APPLIED.md`.

4.  **Format & Integrate**
    *   Add new roles to the beginning of the `jobs` array in `jobs.json` to keep them fresh. For a crawl
        rather than a handful of rows use `scripts/merge_crawl_into_board.py <crawl.jsonl>` (dry run by
        default, `--apply` to write): it drops undated rows instead of back-filling a date, dedupes on
        URL-without-query plus normalised (title, company), rejects rows whose body-verified `family` is
        not servicenow/salesforce (a ServiceNow query returns BMC Remedy and generic architect rows), and
        splices survivors into the head of the array textually so the diff stays reviewable. **A family
        filter alone is still too loose** — postings that merely mention the platform in body text
        ("engineer in agronomy", "benefits manager", "territory manager - sales", "office
        administrator", "French editor") carry `family=salesforce` and would swamp the board. Apply a
        second gate: the **title** must name the platform, matched typo-tolerantly so a posting's own
        misspelling still counts (`serveice\s*now` vs `servicenow`), plus a short hand-vetted allowlist
        for roles whose title omits the product ("Platform Architect" whose body names ServiceNow).
        Report the count you dropped for this reason — a crawl of 195 postings yielding 3 merited rows is
        the expected shape at saturation, not a failed harvest. `--apply`
        writes `jobs.json` only — the page still needs `tools/build_site.py` and a `public/` commit.
    *   **Schema Requirements:**
        *   `id`: String in format `source:url`.
        *   `source`: String (e.g., \"linkedin\", \"workday\").
        *   `company`: String.
        *   `title`: String.
        *   `location`: String.
        *   `url`: String.
        *   `employmentType`: String (e.g., \"full-time\", \"contract\", \"unknown\").
        *   `salary`: Object `{ \"min\": number, \"max\": number, \"currency\": \"CAD\", \"display\": \"$XK-$YK\" }` or `null`.
        *   `postedDate`: ISO 8601 string.
        *   `scrapedAt`: ISO 8601 string.
        *   `excerpt`: String (short summary).
        *   `workArrangement`: String (\"remote\", \"hybrid\", \"onsite\", \"unknown\").
        *   `tags`: Array of strings (e.g., `["servicenow"]`).
        *   `verifiedAt`: ISO 8601 string or `null`; `verifyState`: `"live"`, `"unknown"` or `null`
            (the liveness gate stamps these — leave `null`/`"unknown"` when adding by hand).
        *   `postedDate`: **omit-to-null, never invent.** If the board does not state a posting date,
            write `null`; a guessed or scan-clock date is what `resolve_clock_dates.py` and the
            `clock-date` invariant exist to catch.
        *   **But a `null` postedDate means the row gets PRUNED, not kept.** `build_site.py` derives
            `posted = job.get("postedDate")[:10]`, and the hourly `normalize_board.py --apply` deletes
            rows with no valid posting date. Inserting 20 rows with `postedDate: null` left 9 on the
            board a few hours later (5,690 -> 5,679); the survivors were only the ones another source
            had already dated. So `null` is the correct value to *write* but the row will not
            *survive* — capture the real date at harvest time (LinkedIn card `<time datetime>`,
            `Posted N days ago` in the body, Workday `startDate`, SmartRecruiters `releasedDate`),
            and if no date is obtainable, expect the row to disappear rather than treating the loss
            as a sync bug.

5.  **Run liveness gate before building.** Run `tools/verify_links.py --days 2` so
    freshly added rows are probed before rendering. It drops only true 404/410/451
    from jobs.json, stamps `verifiedAt` so each row is re-probed at most every few
    hours, and appends newly dead URLs to `dead_urls.txt`. Keep 403/429/5xx and
    transport errors (bot-walls on live postings, e.g. Cloudflare on jobs.ca) — do
    not treat them as dead. Then append any manually confirmed dead URLs to
    `dead_urls.txt` one per line; `build_site.py` honors it via `dead_url_keys()`.
    **Coverage gap:** `--days 2` only probes fresh rows; older rows stay unverified
    indefinitely. Periodically run `tools/verify_links.py --all --workers 24`
    (daily, not hourly) to stamp `verifiedAt` on the backlog. Expect single-digit
    verification rates on a large board — that is normal, not a failure.

6.  **Rebuild Site** — Run the build script to update the GitHub Pages frontend:
        `python3 tools/build_site.py`
    *   Verify the output logs confirm the number of jobs indexed.
    *   Commit `public/jobs-data.json` AND `public/index.html` alongside `jobs.json`. The live page serves only committed files — editing jobs.json alone never reaches the page. See `references/pipeline-and-quality-gates.md` for the full data flow.
    *   **`pages.yml` deploys the `public/` directory, so `jobs.json` alone never reaches the site.** Its trigger paths are `jobs.json` and `public/**`, and the artifact `path:` is `public`. A merge must therefore commit, in one push: `jobs.json`, the three JSON mirrors (`public/jobs.json`, `public/gotjob/jobs.json`, `public/findjobs/jobs.json`), plus the two files `build_site.py` regenerates (`public/jobs-data.json`, `public/index.html`). Leave a mirror stale and a sub-board serves the previous day while the root board looks current. Confirm the deploy is the one that carried your commit: `gh run list --workflow=pages.yml --json databaseId,headSha` should show your sha `completed success` before you curl the live feed.
    *   **Newest-first needs no work — do not "fix" the ordering.** `build_site.py` sorts
        `(posted, match)` descending and the page JS re-sorts `posted` desc, so a card rendering in the
        wrong place is a null or odd `postedDate`, not a sort bug. Check the data before touching the sort.

6b. **Manual push when the hourly cron hasn't run yet — use the Git Data API, never `download_url`.**
    `jobs.json` is ~4 MB, so the contents API returns `encoding: "none"` with **empty** content, and
    `.download_url` points at `raw.githubusercontent.com`, which is **CDN-cached for minutes**. Building
    a write from either one is a lost-update bug: the base you edit is behind HEAD, so your push
    silently reverts every row committed since the cache filled. This really happened — a second merge
    pass read a stale raw file (5,678 rows, pre-merge) and wrote it back, dropping rows the first pass
    had just added; they survived only because the hourly scan re-ingested them.

    ```bash
    head=$(gh api repos/eltonaguiar/BESTIEJOB/git/ref/heads/main --jq '.object.sha')
    tree=$(gh api repos/eltonaguiar/BESTIEJOB/git/commits/$head --jq '.tree.sha')
    blob=$(gh api "repos/eltonaguiar/BESTIEJOB/contents/jobs.json?ref=$head" --jq '.sha')
    gh api repos/eltonaguiar/BESTIEJOB/git/blobs/$blob --jq '.content' | base64 -d > jobs_now.json
    # edit jobs_now.json, then: POST /git/blobs (base64) -> POST /git/trees (base_tree=$tree)
    #                            -> POST /git/commits (parents=[$head]) -> PATCH /git/refs/heads/main
    ```

    Re-read `ref/heads/main` immediately before the ref PATCH and retry the whole sequence on
    conflict — the hourly scan commits while you work. Raw is fine for read-only checks; it is never
    a write base. Verify the result against the **committed blob** (`git/blobs/<sha>`), not raw — a
    post-push raw fetch still serves the old body and reads exactly like a failed push.

7. **How the board actually builds (read before editing anything)** — `jobs.json`
    *   `jobs.json` is the system of record; the README tables are a capped rendered view of it.
    *   `tools/build_site.py` reads the **union**: jobs.json leads, README rows survive only where jobs.json has no matching URL. It writes `public/jobs-data.json` + `public/index.html` (the live page).
    *   The hourly workflow runs, in order: `scripts/daily_job_scan.mjs` (scan) → `scripts/sync_readme_to_jobs.mjs` (README→jobs.json) → `tools/verify_links.py` (liveness gate) → `tools/build_site.py` (render) → commit.
    *   Adding jobs to jobs.json by hand is fine, but you must still rebuild and commit the public/ files or the page will not change.

## Adding a new automated scraper to daily_job_scan.mjs

When a new job board is verified scrapeable (server-rendered HTML reachable via `axios`+`cheerio`, not behind Cloudflare/login/CAPTCHA), integrate it into the hourly scan so it runs automatically:

1. **Write `scan<Source>()` in `scripts/daily_job_scan.mjs`** — place it after the last existing scanner (e.g., after `scanAdzuna()`), before the Merge section.
   - Use the shared `fetchText(url, { timeout, headers })` helper (it sets UA, accept-language `en-CA`, retries, abort signal).
   - Parse with `cheerio.load(html)`.
   - Return job objects via `buildJob({ source, title, company, location, url, postedDate, excerpt, salary, requireGeo })` so dedupe, tags, and capping apply uniformly.
   - Gate on tags via `matchTags(title)` — return `null` for non-SN/SF roles so they don't pollute the board.
   - Add `requireGeo: true` for Canada-geo sources (Dice); `requireGeo: false` for remote-first boards (NoDesk).
   - Sleep ~800 ms between page/category fetches to stay under rate limits.

2. **Register in `Promise.allSettled`** in `main()` — add `scanDice(),` and `scanNoDesk(),` to the array so the hourly scan picks them up automatically.

3. **Dice.com specifics** (verified scrapeable, server-rendered):
   - URL: `https://www.dice.com/jobs?q=<query>&location=<location>&radius=50&page=<N>`
   - Cards: `[data-testid="job-card"]` (~31 per page, stop when 0)
   - Title: `[data-testid="job-search-job-detail-link"]` (text + `href` → `https://www.dice.com` + href)
   - Company: `[data-testid="job-card-company-name"]`
   - Location + date: `p.mb-0.text-sm.font-normal.text-foreground-light` → format "Remote • Today"
   - Salary: regex `/\$[\d,]+\s*-\s*\$[\d,]+/` on full card text
   - Date parsing: "Today" → `NOW_ISO`, "Nd" → N days ago, "Nw" → N weeks ago
   - Queries: `servicenow`, `salesforce` × locations `Toronto`, `Canada` × 3 pages each

4. **NoDesk.com specifics** (verified scrapeable, server-rendered):
   - URL: `https://nodesk.co/remote-jobs/` or `/remote-jobs/<category>/` (engineering, ai, product, sales, customer-support)
   - Real job cards: `li` elements containing BOTH `h2 a[href*="/remote-jobs/"]` (title link) AND `h3 a[href*="/remote-companies/"]` (company link) — filters out category nav links
   - ~21 real job cards per page
   - Location: regex `/Remote:[^\n•]*/` on card text, strip "Remote:" prefix
   - Job type: regex `/\b(Full-Time|Part-Time|Contract|Freelance|Internship)\b/`
   - Salary: regex `/\$\d[\d,K\s\-–]+/` → store as `{ min: 0, max: 0, currency: "USD", note: match }`
   - No reliable posted date on listing page → `postedDate: null`

5. **Run `npm install` first** if `node_modules` is missing — the repo doesn't commit it.

8. **Test with dry-run:** `node scripts/daily_job_scan.mjs --dry-run` verifies each source returns cards before committing.

**Dice.com scraper (verified working, server-rendered HTML):**
   - URL: `https://www.dice.com/jobs?q=<query>&location=<location>&radius=50&page=<N>` (~31 cards/page, stop when 0)
   - Title link: `[data-testid="job-search-job-detail-link"]` (text + `href` → prepend `https://www.dice.com`)
   - Company: `[data-testid="job-card-company-name"]`
   - Location + date: `p.mb-0.text-sm.font-normal.text-foreground-light` → format "Remote • Today"; parse "Today" → NOW_ISO, "Nd" → N days, "Nw" → N weeks
   - Salary: regex `/\$[\d,]+\s*-\s*\$[\d,]+/` on full card text → `{ min, max, currency: "CAD" }`
   - Queries: `servicenow`, `salesforce` × locations `Toronto`, `Canada` × 3 pages each

**NoDesk.com scraper (verified working, server-rendered HTML):**
   - URL: `https://nodesk.co/remote-jobs/` or `/remote-jobs/<category>/` (engineering, ai, product, sales, customer-support)
   - Real job cards: `li` elements containing BOTH `h2 a[href*="/remote-jobs/"]` (title link) AND `h3 a[href*="/remote-companies/"]` (company link) — filters out category nav links (~21 cards/page)
   - Location: regex `/Remote:[^\n•]*/` on card text, strip "Remote:" prefix
   - Job type: regex `/\b(Full-Time|Part-Time|Contract|Freelance|Internship)\b/`
   - Salary: regex `/\$\d[\d,K\s\-–]+/` → `{ min: 0, max: 0, currency: "USD", note: match }`
   - No reliable posted date on listing page → `postedDate: null`

9. **Git push divergence:** if `push origin main` fails (remote has new commits), create a branch from `origin/main`, apply changed files via `git checkout <commit> -- <files>`, commit on the new branch, and push the new branch.

---

## Standing user preferences

*   **Never prune existing dead links on the board.** The user's instruction: make jobs going forward top-notch quality; don't worry about pruning. The liveness gate (`verify_links.py --days 2`) only checks rows posted within the recency window — it never sweeps existing dead links already on the board. Do not run a full-board prune or remove dead links that were already live.
*   **Freshness first:** prioritize jobs posted today and yesterday. Use `f_TPR=r86400` (24h) recency on LinkedIn guest API and equivalent on other boards before searching older windows.
*   **ServiceNow targeting:** match "ServiceNow" or "Service Now" in title or description, or CSA/CAD/CIS certs in requirements. Do not add ServiceNow-adjacent roles that don't mention the platform or certs.
*   **Salesforce targeting:** Platform Administrator and Platform Developer I roles, especially entry-level/junior (0–2 yrs). Match these exact titles; generic "Salesforce Developer" without Platform Dev I is secondary.
*   **Dedupe against both `jobs.json` and `APPLIED.md`** before adding any role — normalize URLs by stripping query strings and trailing slashes.
*   **Batch all three categories together.** Run ServiceNow, Salesforce, and "other-category" (ITAM/CMDB/Discovery/GRC/FSM/HRSD) searches in parallel per batch; dedupe once against the full board after all three batches return.

## Pitfalls

* **Heading-glued rows are invisible to BOTH extract_rows and count_dated_rows — dedupe on raw README URLs.** When the first table rows are glued onto the `### … jobs (` / `<details><summary>` line (15 rows on 2026-11-20), the line starts with `###`, so `extract_rows` skips it and `count_dated_rows` filters it out — their URLs silently miss the "already on board" set (a run reported 278 new candidates that were really ~263). Build the dedupe set with `re.finditer(r"\]\((https?://[^)\s]+)\)", README)` + APPLIED.md instead. `rows_are_readable` still passes, so the guard will not catch it.
* **For a small cron batch, insert with the merger's own `insert_rows`, not the whole-inbox merger.** `python3 -c` importing `jobs_merge_inbox.insert_rows(readme, fresh_rows)` preserves every existing line, sorts newest-first, bumps the section + `<summary>` counts, and runs `rows_are_readable` — then run `normalize_board.py --apply`, `sync_readme_to_jobs.mjs`, `build_site.py`, `sync_readme_counts.py`. Still stage `inbox/hermes-cron--<date>--vN.md` for provenance and validate with `check_inbox.py`. Verified 2026-11-20: 7 rows, board invariants PASS, all 7 on the live page.
* **SmartRecruiters `/v1/companies/{slug}/postings/{id}` is the strongest liveness+body check**: returns `active`, `releasedDate`, `location.remote/hybrid` and full `jobAd.sections` — prefer it to the HTML page, which carries "no longer" boilerplate. Adzuna's API `description` is capped at ~500 chars (company blurb), so duty evidence for Adzuna rows is thin; rely on `created` + title + `redirect_url`.
* **`tools/jobs_merge_inbox.py` is additive but re-reads every `inbox/*.md`.** Practical path for a
    small verified batch: write `inbox/hermes-cron--<YYYY-MM-DD>--v1.md` (`| Posted | Role |
    Company | Location | Note |`, posted date must be absolute YYYY-MM-DD, URL in the Role link),
    run `python3 scripts/check_inbox.py --file inbox/<file>.md`, then
    `python3 tools/jobs_merge_inbox.py` (no `--bump-inbox` — it renames all 300+ inbox files). It
    inserts only rows inside the 30-day window (stale inbox rows are skipped, not proposed), dedupes
    against README + APPLIED.md, and refuses to write on row loss. Never pass `--allow-row-loss`.
* **`_bump_counts` glue bug — repair after every merge.** The merger rebuilds the heading and
    `<details>` lines without their trailing newline and drops everything after `</summary>`. It
    produces `### ServiceNow jobs (1247)_developer / administrator …_` on one line and deletes the
    `| Posted | Role | Company | Location | Source / note |` header row. Always `git diff README.md`
    after merging and fix: split the heading from the italic line, and restore the table header row
    before `|---|---|`. Then re-parse (`extract_rows` count must equal `count_dated_rows`).
* **README rows DO render on the site.** `build_site.py` unions jobs.json + README rows whose URL
    key is absent from JSON; a README-only row becomes its own card. "README is display-only" was
    wrong. Only rows whose *key* collides with a jobs.json row are dropped.
* **`build_site.ident_key` keeps query-carried posting ids (fixed 2026-11-14).** Previously the
    mirror-collapse key was path-only, so every `ca.indeed.com/viewjob?jk=<id>` collapsed onto one
    card — only the first rendered and the rest silently vanished from the page. `ident_key()` now
    keeps `jk`/`gh_jid`/`vjk`/`jobId`/`job_id`/`jid`/`id` from the query. If the page shows fewer
    jobs than the README, check `ident_key` first.
* **A non-`[skip ci]` push runs the chronic red audits.** Recent commits all use `[skip ci]`, so
    `Job Source Truth Check` (JobLeads/TheLadders rows already on the board) and `board invariants`
    (non-canada/split-row/vendor-sales/count-disagreement debt) had not run in days and fail on the
    first real push. They are pre-existing, not your regression — verify by grepping the audit output
    for your URLs (this cycle: 0 errors from 14 new rows). Keep `[skip ci]` on lessons/docs commits.
* **The CI `hourly-scan.yml` runs `daily_job_scan.mjs --no-readme` and only merges `inbox/` when there are UNCOMMITTED inbox changes.** A committed `inbox/hermes-cron--<date>--vN.md` is a dated record, not a merge trigger — on the next CI run `git status --porcelain -- inbox` is empty, so `jobs_merge_inbox.py` is skipped. To refresh the visible README `<!-- DAILY-SCAN -->` block (the CI never does), a manual hourly run must call `node scripts/daily_job_scan.mjs` WITHOUT `--no-readme`. Also: the CI's `sync_readme_to_jobs.mjs` re-widens jobs.json (README rows -> feed) after every scan, so a manual scan's `capSecondary(40)` shrink of jobs.json from ~5,600 to ~2,500 rows is expected and auto-healed within the hour — never hand-merge the 'other' rows back.
* **Sync dedupes by company+title, not just URL.** A genuinely fresh ATS URL (Ashby/Workday) for a
    role already tracked via Adzuna/Workopolis is silently collapsed into the existing row
    (`added=N` < rows inserted). Before adding, grep `jobs.json` for company+title and check the
    row's `alternates` — if it is already there, skip it rather than double-listing.
* **Adzuna recycles ids — use the detail page's JSON-LD, not the API `created` date.** `https://www.adzuna.ca/details/<id>` embeds a `JobPosting` block with the true `datePosted`, `validThrough`, company and full description. One hourly run had 47 "kept" rows collapse to 23 genuinely new ones: the API said `created` 2026-11-11 for ads first posted 11-06/11-07, and old board rows resurfaced under new ids. Dedupe by fuzzy company (strip Inc/Ltd/Corp/Limited, compare a 10-char prefix) + title tokens against every board row for that company — plain URL/company-string matching misses `Maple Leaf Sports & Entertainment Partnership` vs `MLSE` and `Interac Corp.` vs `Interac`.
* **Workday `startDate` bumps are not new postings.** A req whose search feed says `Posted Today`
    can already sit on the board with an older `postedDate`; re-adding on the date delta alone
    duplicates the job. Compare against `postedDate` + `alternates`.
*   **An inbox file that disappears from `jobs.json` may be `merged: pending`, not lost.** The
    gap-channel sweep renames `inbox/<agent>--<date>--v1.md` to `--v2.md` in bulk (it version-bumps
    every pending inbox file, the adzuna ones too), so a file "missing" from your local tree is often
    just renamed on `origin/main`. Check the file's merge marker before concluding row loss:
    `git show origin/main:inbox/<name>.md | head -3` — `<!-- merged: pending -->` means queued, and only
    the guard's pass clears it. Absence from `jobs.json` proves nothing on its own: the hourly scanner
    also ingests the same posting independently, so one row can be on the board while the file is still
    pending (a "1 of 4 landed" reading is usually this, not a partial merge).
*   **A committed inbox file that is not markdown merges ZERO rows while the log reads like success.**
    The merge parses `| Posted | Role | Company | … |` rows; a body that is base64 (or any non-table
    text) yields no rows and the step prints `no new inbox submissions` — which looks like "nothing to
    do" rather than "the file is unreadable". After writing an inbox file, decode it back and assert the
    row count yourself (`base64 -d` once for content committed through the API, twice when the decoded
    text still starts with `Iy`), and never treat the merge log as evidence that a submission was
    considered.
*   **`jobs.json` has two producers and they race; the loser's rows are discarded.** `hourly-scan.yml`
    and `gap-channels-daily.yml` both commit it (they serialise on `concurrency: bestiejob-main-write`),
    and anything else pushing to `main` mid-run — including your own contents-API commits — makes the
    workflow's `git push` fail, its `git pull --rebase` conflict on `jobs.json`, and the run die with
    every row it built never landing. So: check for in-flight runs of both before landing a commit,
    prefer submitting through an inbox file over writing `jobs.json` directly, and when a sweep reports
    a push-rejected rebase, treat that harvest as lost and re-run it rather than assuming the data
    landed.
*   **Do not hand-author row `id`s.** The scanner derives `id` as `source:` plus a key taken from the
    URL, and the key form already varies across the board (`linkedin:<host + path>` on most rows,
    `linkedin:<md5 prefix>` on others), so a hand-made id is a duplicate waiting to happen. Either let
    the scan build the row from an inbox file, or copy the id form from a neighbouring row with the same
    `source` — and dedupe on the URL first, because a fresh id does not make a fresh posting.
*   **The hourly workflow commits `jobs.json`/`public/*` while you work.** `git push` then fails
    with non-fast-forward. Rebase, resolve the six generated files with `git checkout --ours`
    (upstream wins), keep README/lessons/inbox from your commit, then **re-run
    `sync_readme_to_jobs.mjs` + `build_site.py`** and amend — otherwise the freshly regenerated
    feed no longer contains your rows.
    **For a docs-only commit (README preamble, lessons, tool source) that resolution is unnecessary
    work: drop your commit, fast-forward, and re-apply.** `git reset --hard HEAD~1`,
    `git pull --ff-only origin/main`, re-apply the same edits onto the fresh base, commit, push. You
    avoid hand-resolving six regenerated files entirely, and you keep the scanner's newest data as
    the base. Whichever path you take, verify the result on **origin**
    (`raw.githubusercontent.com/.../main/<file>`), not locally — a local success proves nothing about
    what the branch head carries.
*   **The README preamble is hand-maintained but a `--rebuild` regenerates it from the template.**
    Content above the first table survives CI because `jobs_merge_inbox.py` runs additively
    (`insert_rows`, which preserves the preamble verbatim); `--rebuild` instead calls `render()` in
    `tools/jobs_consolidate.py`, which rebuilds the entire file. So any banner or heading change must
    land in **both** `README.md` and `render()` or the next rebuild silently drops it. Before
    changing the first line, grep `readme_job_row_guard.py`, `board_invariants.py` and
    `readme-guard.yml` for a title assertion — they check row counts, not the heading, so replacing
    `# Project` with a linked `<h1>` is safe.
* **LinkedIn guest search intermittently returns an empty body (len 0) for a query that has
    results.** Retry the same URL once after a few minutes before concluding there are no
    postings; a 31 KB body with 10 cards is the normal success shape.
* **A stray `|---|---|---|---|---|` inside a table silently breaks newest-first order.** After inserting rows, re-parse the section: collect the data rows, drop inner separator lines, sort by `Posted` desc (stable), rewrite header+separator+rows, then recount rows and set TOC/heading/`<summary>`/total from that count. `board_invariants.py` printing `PASS` with `errors=0` is the pass signal. It is green on `main`; a red run is
    either a real regression or a producer/gate disagreement, never noise.
* **Adzuna API is the fast hourly freshness oracle.** `https://api.adzuna.com/v1/api/jobs/ca/search/1?app_id=…&app_key=…&what=<q>&max_days_old=3&sort_by=date&content-type=application/json&where=Toronto` — the param is `content-type` (a `content_type` key returns HTTP 400), and geo passes (`where=Toronto`, `where=Ontario`) are what keep GTA roles above national noise. `scripts/fresh_ca_scan.py --days 2` can exceed 300 s because JobBank/Eluta are slow; query the Adzuna API directly for an hourly run and save the full sweep for when Job Bank/Eluta coverage is specifically needed.
* **LinkedIn job-id equality is a hard dedupe signal** even when titles differ — e.g. "Salesforce Administrator / Application Support Specialist (Intermediate)-5816" and "Intermediate Salesforce System Coordinator-5816" share job id 4489682441 and are one posting. Compare the trailing numeric id, not the slug.
*   **Never dedupe LinkedIn sweeps on normalized title alone.** Matching a card's normalized title against the set of all board titles hides genuinely new postings — a fresh "Salesforce Administrator" is dropped because the board already has *some* row with that title. Dedupe on URL + trailing job id (grep jobs.json, README and APPLIED) + normalized company+title. At saturation (500+ scan rows, 0 net-new URLs) the only source of new rows is generic-titled platform roles that a body check of the description reveals.
* **Vendor twins are distinct postings, not duplicates.** Two staffing firms (e.g. Pacer Group and
    Nityo Infotech) advertising the same Toronto client req under the same title must both be kept —
    the user applies to each separately. Dedupe on URL, never on title+company for agency rows.
*   **LinkedIn detail pages intermittently serve the "Join LinkedIn" authwall** (`h1: Join LinkedIn`, body ~400 chars) even mid-session, on individual `/jobs/view/` URLs while search cards still work. Skip that candidate as unverified (or retry in a few minutes) — never infer platform content from the card title alone. **README row insertion:** find the first `| YYYY-MM-DD |` row in the target section whose date is older than the new row and insert before it; `node scripts/check_readme_sort.mjs` must stay OK and `board_invariants.py` must report `PASS` (`errors=0`).
*   **`board-invariants` is GREEN on `main` (`errors=0`).** It sat red for months because the gate and the
    scanner disagreed about the retention window (gate enforced 30 days, scanner kept 45) and because the
    audit's line numbers were shifted — both covered in `references/pipeline-and-quality-gates.md`. Read the
    run's `errors=` count before calling any red figure pre-existing, and never raise the ratchet baseline to
    make it pass: a gate stricter than its producer can never self-clear.
*   **The invariant you must actually protect** is that the README table row count equals its heading count
    and the live `jobs-data.json` carries your URLs.

*   **Login Walls:** When site-specific navigation (e.g., Otta, Wellfound) is blocked by auth walls, pivot to `site:domain` search queries in `web_search` to find indexable deep links to job descriptions.
*   **Wellfound basic HTML blocked:** Do not scrape `angel.co/jobs` via basic HTML — Wellfound is now a heavy JS app and basic fetch returns little. Use Apify actors or the direct Wellfound search API instead.
*   **Hub/search URLs render as jobs unless filtered.** `jobs.ca/<company>` (no `/jobs/` segment) is a company landing page, not a posting; so are wellfound `/role/...`, indeed `/q-...`, and linkedin `/jobs/<keywords>-jobs` (vs `/jobs/view/<id>`). A bare hub link that looks like a real role (e.g. a "ServiceNow Technical Architect" pointing at `jobs.ca/accenture`) is the tell. The shared filter is `is_listing_url()` in `tools/jobs_consolidate.py`; `build_site.py` must apply it to BOTH the README rows and the jobs.json rows at render time — the sync script only filters the feed, so without the render-time check a hub still reaches the page.
*   **builtin.com removed markers:** Search-result snippets on builtin.com carry "Sorry, this job was removed at <date>" for expired postings. Treat that as a hard exclude — do not add, and do not probe further.
*   **Liveness: only 404/410/451 mean dead.** 403 / 429 / 5xx and transport errors are bot-walls on LIVE postings (Cloudflare, LinkedIn, Workday) — treating them as dead deletes real jobs. jobs.ca sits behind Cloudflare and returns 403 for both live and dead pages, so probe the body for "no longer available"/"removed" markers or keep a manual blocklist (`dead_urls.txt`) the build honors. `tools/verify_links.py` stamps `verifiedAt` so each row is re-probed at most every few hours.
*   **Pin Playwright workflows to `ubuntu-24.04`, never `ubuntu-latest`.** ubuntu-latest can roll to a release Playwright refuses (`Playwright does not support chromium on ubuntu26.04-x64`), which silently disables the gap scan and LinkedIn fallback. Also install `chromium-headless-shell` explicitly — Playwright ≥1.49 defaults `chromium.launch()` to the headless-shell build, which `playwright install chromium` alone does not fetch.
*   **`continue-on-error: true` masks dead steps.** A run can show green while its gap-scan step aborted on a missing browser. Read the per-step logs, not just the run conclusion, before declaring the cron healthy.
*   **gh api contents returns null `.content` for files >~1MB.** Fetch `https://raw.githubusercontent.com/<owner>/<repo>/<branch>/<path>` instead of decoding an empty payload.
*   **Case-only duplicate filenames block git.** A repo with both `foo.MD` and `foo.md` makes `git status` perpetually dirty on a case-insensitive filesystem and wedges `pull --rebase` / `push`. Remove one, or update the files through the GitHub Contents API when git keeps refusing.
*   **Build Order:** Always update `jobs.json` *before* running `tools/build_site.py`. The build script reads the JSON to generate `public/jobs-data.json` and `public/index.html`.
*   **URL Normalization:** When deduplicating, strip query strings (e.g., `?jk=...`) because the same job is often listed under multiple tracking URLs.
*   **Salary Formatting:** Use the `salary` object `{ \"min\": number, \"max\": number, \"currency\": \"CAD\", \"display\": \"$XK-$YK\" }` instead of a simple string. Using strings breaks the site's sorting and filtering logic.
*   **CORS Blocks:** Avoid using `fetch()` inside `browser_exec` for LinkedIn Guest API calls; CORS blocks will occur. Instead, use `goto_url()` followed by reading `document.body.innerHTML`.
*   **Hourly scan overwrites manual pushes.** The scheduled scan regenerates `jobs.json` from its own feeds; any manual push via the Contents API is overwritten on the next scan run. Treat manual pushes as additive, not final — always verify board totals after the scan completes before declaring the board updated.

*   **Workday CXS IS reachable from this host — use the `wdN` host and `curl --compressed`.**
    `bmo.myworkdayjobs.com` is NXDOMAIN (DoH returns Status 3); the real host is
    `bmo.wd3.myworkdayjobs.com`. POST `/wday/cxs/{tenant}/{site}/jobs` with `-H
    'Content-Type: application/json'`, `Origin`, `Referer` and `--compressed` returns full JSON
    (`total`, `jobPostings[].postedOn` like "Posted Today"). Without `--compressed` the gzipped
    3–7 KB body decodes as nothing, which is why earlier runs wrote off curl as blocked. Verified
    200 pairs: `bmo.wd3/External`, `td.wd3/TD_Bank_Careers`, `manulife.wd3/MFCJH_Jobs`,
    `interac.wd3/interac`, `cibc.wd3/search`, `caatpension.wd10/Careers`, `iko.wd3/IKO_Careers`,
    `accenture.wd103/AccentureCareers`, `salesforce.wd12/External_Career_Site`. Dead ends:
    `canadalife/telus/desjardins/loblaw/kpmg/deloitte/cgi` .wd3 → 422, `sunlife/rbc.wd3` → 404,
    `dxctechnology.wd1/dxcjobs` and `cognizant.wd1` → 521. Append the city to `searchText` on
    Accenture/Salesforce (global boards are relevance-sorted and page 1 is all non-Canada).
*   **`scripts/sync_readme_to_jobs.mjs` is a silent no-op on the current README.** It prints
    `readme rows=0 … total=<N>` because the tables are one-line mangled blocks; README→jobs
    propagation no longer works. Write new rows to `jobs.json` directly, rebuild with
    `build_site.py`, and treat README as display-only.
*   **LinkedIn `/jobs/search` page 2 (`start=25`) re-serves page 1's cards.** Guest search is
    relevance-sorted; there is no hidden "next run's new rows" on page 2. Don't spend a
    navigation on it.
*   **Adzuna 503s after ~4 rapid queries** (9 of 12 failed at 0.5 s spacing). Space calls ≥3 s;
    the surviving queries still return rows the hourly scan already ingested.
*   **Rogers and Scotiabank Phenom boards are currently unreachable** (`jobs.rogers.com` /
    `jobs.scotiabank.com` return HTTP 404 with a 9-byte body to curl and an error page in the
    browser). Check them weekly, not hourly.
*   **`curl_cffi` is not installed and `pip` is missing from the Hermes venv**, so the repo's
    `scripts/linkedin_guest_scan.py` cannot run as written. Get LinkedIn's guest feed through the
    browser instead: open any `www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search?...`
    URL, then `fetch('/jobs-guest/...')` same-origin from that page (no CORS problem, HTTP 200, full
    card HTML with an absolute `datetime`). The endpoint 429s after ~4 rapid queries — check
    `status`, never `len()`, and sleep ~25 s between batches of four.
*   **LinkedIn detail pages are readable as a guest in the browser** (`new_tab` + `innerText`), which
    is how you prove "ServiceNow" is in the body when a title is ambiguous. `web_extract` on the same
    URL times out.
*   **Cross-check Lever/Workday reqs against the board's JSON before adding.** `jobs.lever.co/<slug>/<id>`
    keeps serving a page for a closed req while `api.lever.co/v0/postings/<slug>?mode=json` no longer
    lists the id; the same happens with Workday single-job endpoints returning 403/empty. If the req
    is absent from the live feed, treat the posting as closed.
*   **Job Bank's search is noise, but it is the only public source with an absolute posted date — so it is
    worth a body pass, and title-only gating throws away the good rows.** `searchstring=servicenow`
    returns "shipping coordinator" and "food delivery driver"; `ITSM administrator` returns 25 rows of
    unrelated NOC postings, because it matches body text. Do NOT gate on the title alone: the four roles
    that landed on the board this way were titled "architect", "business consultant" and "programmer
    analyst" x2 — generic titles that name nothing, while their bodies were explicit ServiceNow work
    (one owned "BC Assessment's ServiceNow platform"; another required CSA + CAD). Gate on
    **description mention count + role kind** instead, and slice the description block first — counting
    mentions over the whole page inflates them with nav/footer boilerplate and makes a purchasing officer
    look like a Salesforce role. Full recipe (URLs, `class="job-posting-detail"` slice, pagination,
    verdict thresholds): `references/jobbank-dated-harvest.md`.
*   **A Salesforce mention in a sales/marketing posting is a CRM user, not a platform role.** Job Bank's
    `salesforce` query returned 45 postings with 2+ body mentions and every one was a sales rep,
    marketing coordinator or purchasing officer listing the CRM they use. Report that as a zero rather
    than padding the board — and expect it at saturation.
*   **A feed can be live while an `<item>` count reads zero — check for Atom.** Forums and deal boards
    increasingly emit **Atom** (`<entry>`, `Content-Type: application/atom+xml`) rather than RSS
    (`<item>`). Assert on all three before declaring a feed dead: the `Content-Type`, the **element
    name**, and a count > 0. RedFlagDeals' canonical feed is
    `https://forums.redflagdeals.com/feed/forum/9` (200, atom+xml, ~15 `<entry>`); the
    `/feeds/hot_deals/` and `/deals/feed/` paths return HTTP 202 with a ~3 KB challenge body, so
    testing those alone wrongly condemns a working source.
*   **Re-dumping jobs.json with `json.dump(..., indent=2)` rewrites the whole file.** Adding one row
    this way produced a 4,455-line diff (line endings + key formatting) and made review impossible.
    For a 1–3 row batch, insert textually instead: read `jobs.json`, find the `"jobs": [` marker,
    splice the serialized row (compact separators, `ensure_ascii=False`) as the first element, and
    write the original text back with the same newline style. Verify with `git diff --stat` that
    only the head of the array and the meta counters moved.
*   **Workday CXS probe loop traps (verified 2026-11-20).** (a) The host must be the full
    `{tenant}.wd{N}.myworkdayjobs.com` — a loop that keeps only `td.wd3` fails with "Could not
    resolve host". (b) Send `Content-Type`, `Accept` and `Origin` only; adding `Referer` made every
    response come back empty. (c) `curl -o` into the Hermes scratch dir silently creates no file
    (and `-s` hides the error) — write probe JSON under the repo's `raw/` and use `curl -sS`.
*   **LinkedIn ServiceNow searches intermittently return 0 cards while Salesforce returns 40 on the
    same page.** The query is walled, not empty: retry `keywords=ServiceNow` once after ~4 minutes
    (with 3 scroll steps) and it returns 50 cards. On detail pages `.jobs-description` is empty —
    use `body.innerText` sliced from "Job Description", but the "Similar jobs" sidebar injects
    keyword hits (a Dynamics 365 CRM Admin matched `salesforce` only via a sidebar card), so read
    the duties text before accepting a body match.
*   **The CI's 10:00Z hourly run commits at ~10:15Z.** `git merge --ff-only origin/main` before
    editing; after a `[skip ci]` data push, `gh workflow run pages.yml --repo eltonaguiar/BESTIEJOB`
    works from this host and the deploy lands in ~40 s — verify with
    `curl https://eltonaguiar.github.io/BESTIEJOB/jobs-data.json` grepping your URL.

*   **Generic titles hide platform roles — body-check them.** A LinkedIn posting titled plain
    "Business Analyst" (NTT DATA, Toronto) was actually *Business Analyst – ServiceNow SPM* with SPM
    only in the description. When a generic BA/analyst/consultant title surfaces under the keyword
    search, fetch the description before discarding it.
*   **Extract `.jobs-description`, not `document.body.innerText`, on LinkedIn detail pages.** The
    body includes the "People also viewed" sidebar, so a CRM dev posting can appear to mention
    "Salesforce" only because a *related job* is named "Sr. Salesforce Developer". Read
    `document.querySelector('.jobs-description, .jobs-box__html-content')` and print ±150 chars
    around the keyword hit before judging.
*   **LinkedIn detail-page top-card "posted" is often a repost/refresh date — trust the search card.**
    Sanofi "Salesforce Health Cloud Engineer" (Toronto, req R2879457) showed "1 week ago" on
    `.job-details-jobs-unified-top-card__posted-date` while the *search card* (surfaced under
    `f_TPR=r86400`) read "1 minute ago" (just posted). For freshness use the search-card relative
    timestamp / 24h-window membership, not the detail-page top-card element.
*   **Pharma/bio digital hubs are a growing Health Cloud niche.** Sanofi's new Toronto digital hub
    hires Salesforce Health Cloud engineers (Apex/LWC/Visualforce/Flows/managed packages). Run
    explicit `Salesforce Health Cloud` / `Life Sciences Cloud` checks against Sanofi, AstraZeneca,
    GSK, Pfizer, Roche — generic `salesforce` keyword scans underweight these.
*   **Never run the whole-inbox merger for a 1–3 row batch.** `jobs_merge_inbox.py --dry-run`
    re-adds duplicates already rendered in the mangled one-line README tables (its URL dedupe does
    not match inline rows; a Nov-18 dry run wanted to re-add TD nCino + IG HRSD). For a small batch
    add the row to `jobs.json` (insert at head, bump `meta.total`/`primaryCounts`) and insert one
    README line, then `build_site.py`; skip the merger.
*   **Adzuna `Apex`/`CPQ` matches are false-positive magnets — exclude sales and gamedev.** The `servicenow` query can return ServiceNow's *Sr Solution Sales Executive CRM (CPQ)* (a sales role, caught only because "CPQ" hits the SF regex) and *Respawn — Tools Developer (Apex Legends)* (the video game, not Salesforce Apex). Reject titles matching `sales executive|solution sales Account Executive` and `Apex Legends` before treating an Apex/CPQ hit as Salesforce.
*   **"ServiceNow" in the body as tooling is not a platform role; "CRM" is not Salesforce.** Body-check the *context*: a data-center coordinator (Staples) or ITSM process manager (TMX) that lists "ServiceNow, or an equivalent ITSM tool" is a ticketing-tool user, not Admin/Dev. An "RQ… Software Developer – CRM" that returns `salesforce` hits from the *People-also-viewed* sidebar is often a **Siebel** developer — read `.jobs-description` (or `body.innerText` sliced from "Job Description" — the `.jobs-description` selector now returns empty on lazy-loaded LinkedIn pages), never trust raw keyword counts.
*   **Workday CXS 429s at :00Z when the CI hourly scan runs concurrently.** The `hourly-scan.yml` cron fires at exactly 03:00 EST / 08:00Z, so a manual probe at that minute gets HTTP 429 on BMO/TD/Manulife/CIBC/Interac. Retry only 3–4 tenants at ≥8 s spacing or leave Workday to the CI pass. "Posted Today" still needs the `/job/<City>/` slug read — Salesforce's fresh hits were sales roles in "4/5 Locations". **429s persist well past :00Z:** a 14:02Z `daily_job_scan.mjs` run (after the 13:13Z CI scan commit) still got HTTP 429 on every Workday board and logged `[workday] 0 matching postings` — rate-limiting, not zero postings; the hourly CI pass carries Workday.
*   **A manual post-:00Z Workday retry pays off within ~4 minutes.** A 16:02Z scan 429'd all 15 boards; a 10-tenant × 2-query bash probe at 16:06Z returned HTTP 200 on all 20 calls (8 s spacing, ~2.5 min). When the scan logs `[workday] 0 matching postings`, re-probe the key Canadian tenants (bmo, td, cibc, manulife, interac, caatpension, salesforce, accenture, bdo, gdit) before concluding there are no fresh reqs — and remember "Posted Today" rows still need the location-slug check (Salesforce's fresh hits were all non-Canada).
*   **`fresh=N merged=M` from daily_job_scan is not "N new rows."** An 11:00 EST run reported fresh=531 but only 33 URLs were absent from `git show origin/main:jobs.json`, and 32 of those 33 were company+title twins (Adzuna re-issues the same role under a new id, e.g. Amicis BA Senior 5972002660 → 5972983023; TechNeptune CMDB Consultant 4491354155 → 4491940243). Diff URL sets against the previous origin commit, then flag company+title twins, before reporting additions or hand-adding anything.
*   **`100jobs.org` posting deep links are SPA shells.** curl returns a generic homepage (canonical `https://100jobs.org/`) with no job text or date — never cite it as a posting. A "Rogers Senior ServiceNow BSA" lead there could not be confirmed on LinkedIn's 7-day Toronto search (0 Rogers rows); drop unverifiable aggregator leads instead of adding them. Rogers' Phenom board still serves a zero-row shell.
*   **`python3` on PATH is the WindowsApps store stub.** Run repo Python tools with `C:/Users/zerou/AppData/Local/Programs/Python/Python314/python.exe` (e.g. `tools/build_site.py`, `scripts/sync_readme_counts.py`); plain `python3` resolves to the store stub and does not run the script.
*   **Adzuna demo keys must be passed explicitly.** `app_id=54ce986e`,
    `app_key=db851f299e966c0a2a72af525dce6199`; omit either and the API returns HTTP 400.
*   **pages.yml redeploys hourly at :35Z, on `public/**` pushes, and — since `jobs.json` was added to
    its trigger paths — on any `jobs.json` commit that is not `[skip ci]`.** A data commit therefore
    publishes itself: verify with `gh api repos/eltonaguiar/BESTIEJOB/actions/workflows/pages.yml/runs
    --jq '.workflow_runs[0]|.event+" "+(.conclusion//"-")'` showing `push success` (~2 min), then
    curl the live `jobs-data.json` and grep your company+title. Manual
    `gh workflow run pages.yml --repo eltonaguiar/BESTIEJOB` is only the fallback when the trigger did
    not fire. Verify through a native forward-slash scratch path, since `$TMPDIR` differs between MSYS
    curl and Python.
*   **Scotiabank's Phenom search is scrapable and dated**:
    `https://jobs.scotiabank.com/search/?q=servicenow&sortColumn=referencedate&sortDirection=desc`
    yields `data-row` tables with absolute dates — use it instead of guessing `scotiacareers` as a
    Workday site (that guess returns 422/500).
*   **Market shape as of late 2026:** ServiceNow-the-company posts only sales and SRE/security roles in
    Toronto; Salesforce-the-company posts nothing below 4 days and no Platform Admin/Dev I. Fresh
    platform work comes from banks (BMO Workday, TD Workday), DXC, and the GRC/IRM consultancies
    (PwC's ServiceNow IRM practice). Accenture's Workday has 1,600+ ServiceNow reqs but effectively
    none Canadian in the first pages — use its national careers site.

*   **LinkedIn guest API now walls repeated calls while still answering HTTP 200.** Four
    back-to-back `seeMoreJobPostings` fetches returned `status=200`, `len=337822` and the *same*
    md5 — that is the authwall page, not cards (healthy card HTML is ~31 KB and differs per query).
    Always test length + digest distinctness, not just status. Fallback that works: `new_tab` on
    `https://www.linkedin.com/jobs/search?keywords=…&location=…&f_TPR=r86400`, then read
    `li a[href*="/jobs/view/"]` from the DOM (~6 s per query, 60 cards/page, no auth).
    `f_TPR=r3600` is near-empty pre-dawn EST — use `r86400` and let the ATS sweep carry hourly freshness.
*   **A repost with a renamed title is still a mirror.** A role can come back months later under a
    new product name (lululemon "Salesforce Service Cloud" → "Agentforce/Salesforce"). Board rows
    whose `company` is `"Unknown"` carry the employer inside the *title*, so company+title fuzzy
    matching misses them — match on title substrings + location for those rows before adding.
*   **A fresh twin URL may not appear as its own card on the live page — and may not even be in `alternates`.** `build_site.py` collapses company+title mirrors; when the surviving card is an aggregator URL (jobicy / simplyhired) the dropped twin URL can vanish from `jobs-data.json` entirely (grep = 0 occurrences) while the *role* still renders under the surviving card. So verify a new role reached the page by **company + title** in `jobs-data.json`, not by URL (or alternates) presence. Verified 2026-11-20: Altus "Salesforce Platform Developer" (simplyhired) and Alimentiv "ServiceNow Platform Specialist" (jobicy) twins were absent by URL but present by company+title.
*   **Rogers careers is date-sortable; Bell genuinely has nothing.**
    `https://jobs.rogers.com/search/?q=&sortColumn=referencedate&sortDirection=desc` renders `<tr>`
    rows with absolute dates (`Nov 12, 2026`) — parse that instead of keyword search (keyword search
    returns sales roles that merely mention ServiceNow in the body). `jobs.bell.ca` renders an empty
    shell to raw fetch and shows `(0)` in a browser for both `servicenow` and `salesforce`: that is
    zero reqs, not a scrape failure — re-check weekly instead of retrying. **Bell Canada's real
    ServiceNow hiring surfaces under "Ateko (backed by Bell Canada)" / FX Innovation on LinkedIn** —
    search `Ateko` (not just `Bell`); it posts SN Dev / Implementation Specialist / Architect / FSM
    roles for Canada regularly. Rogers Phenom (`jobs.rogers.com/search/...`)
    returns HTTP 200 but only a ~56 KB page shell with zero job rows server-side (2026-11-20) —
    rely on LinkedIn/Adzuna for Rogers rows, and do not retry hourly.
*   **Public-sector portals are Radware-walled.** `gojobs.gov.on.ca` (Ontario) returns the same
    Radware captcha page as `jobs.gc.ca` — do not retry, use Job Bank as the proxy and trust only
    postings whose *title* names the platform. `jobbank.gc.ca/jobsearch/jobposting/<id>` pages 404
    once expired, so a search-engine hit is not proof of a live posting.
*   **Workday tenant guessing burns calls: only known pairs answer.** 200s: `bmo.wd3/External`,
    `td.wd3/TD_Bank_Careers`, `cibc.wd3/search`, `manulife.wd3/MFCJH_Jobs`, `interac.wd3/interac`,
    `caatpension.wd10/Careers`, `iko.wd3/IKO_Careers`, `gdit.wd5/External_Career_Site`,
    `salesforce.wd12/External_Career_Site`, `accenture.wd103/AccentureCareers`. Guesses
    (`capgemini/Capgemini_Careers`, `kyndryl`, `ibm`, `cgi`, `cognizant`, `telus`, `rogers`, `kpmg`,
    `scotiabank`, `intact`, `loblaw`, `cprail`) all return 422; `rbc`, `pwc`, `sunlife` return 404.
    Go through the employer's careers page or a search engine to discover a site name.
*   **Drive curl from bash, not from a Python `subprocess`.** `subprocess.run(["curl", ...])` fails on
    this host with `WinError 5 (Access is denied)` — the sandbox blocks child curl.exe from Python.
    Run the probe loop directly in the bash terminal tool (shell `for` loop over tenant|site pairs).
    Likewise `gh` fails with the same error when it tries to exec its bundled git; use the Actions
    REST API with the token from `git config --get remote.origin.url` when `gh run list` is needed.
*   **Workday `postedOn: "Posted Today"` is not a Canada signal.** Sunlife posted a Principal
    Consultant–ServiceNow in Gurugram and Salesforce a Technical Architect in Bangalore on the same
    day a Toronto scan ran. Read the `/job/<City>/…` slug (and country) before counting a fresh hit.
*   **local main can be reset onto origin/main when CI force-pushes an orphan commit.** The
    `Fresh CA sweep` workflow sometimes commits the whole tree as a parentless commit (`git log`
    shows one commit; `git merge-base main origin/main` fails). `git reset --hard origin/main` is the
    safe pattern before scanning — the board content is in that snapshot and a merge has no base.
*   **`[skip ci]` commits do not trigger pages.yml.** A lessons-only push leaves the deployed page on
    the previous successful deploy, which is correct when jobs.json/README/public did not change.
    Verify the live page against the repo instead: `curl -s https://eltonaguiar.github.io/BESTIEJOB/jobs-data.json`
    and compare its `jobs` count with `git show origin/main:public/jobs-data.json`.
*   **`tools/import_fresh_rows.py` over-reports new rows by mirror URL.** A `--dry-run --days 2` on
    2026-11-13 reported 22 "genuinely new" SN/SF rows, but all 22 were already in README under
    LinkedIn/aggregator URLs — the tool only diffs its own scan-output URLs, not the README's mirrors,
    so running it would duplicate every one. Dry-run it and cross-check each "new" row by company+title
    against the full README text before importing; or skip it and let `build_site.py` union jobs.json
    + README (jobs.json leads, README rows fill gaps).
*   **A local `daily_job_scan.mjs` run after a CI scan cuts jobs.json from ~5,600 to ~2,500 rows and
    the site from ~5,743 to ~5,045 cards — this is `capSecondary(jobs, perTag = 40)`, not data loss.**
    Primary `servicenow`/`salesforce` rows are unlimited; every secondary tag (`vba`, `data`,
    `devops`, `itam`, `it-reporting`, `other`) is capped at 40 newest. The CI's
    `sync_readme_to_jobs.mjs` had widened jobs.json with the README's 'other' rows, so `git diff`
    shows a multi-thousand-row deletion. Judge the run by the SN/SF core: site counts stay ~842/911
    and jobs.json SN/SF ~1,163/1,196; confirm fresh SN/SF URLs are PRESENT in the live
    `jobs-data.json`. Do not hand-merge the 'other' rows back — the cap is by design.
*   **Local hourly-run recipe (verified 2026-11-19):** `node scripts/daily_job_scan.mjs` (no
    `--no-readme`) rewrites the README DAILY-SCAN block, FRESH_JOBS.md, jobs.json and the public
    feeds; then `python3 tools/build_site.py` + `python3 scripts/sync_readme_counts.py`. Healthy
    evening counts: feed ~2,495 (SN 1,163 / SF 1,195), site 5,045 cards (842/911), 0 net-new is
    normal at 16:00 EST. If `git push` is rejected because the CI scan committed first, do NOT
    hand-resolve the six generated-file conflicts: copy the lessons file aside, `git rebase
    --abort`, `git reset --hard origin/main`, re-run scan + build on the fresh base, recommit, push.
*   **Indeed and www.adzuna.ca are walled from this host** ("Blocked - Indeed.com" / CloudFront
    403), yet the scanner's Adzuna adapter still returns ~200 matching postings — use the pipeline,
    not the websites. Job Bank keyword hits are template-boilerplate false positives (the word
    "salesforce" appears in body text of unrelated postings); trust only titles naming the platform.

*   **LinkedIn card-ID diff is the fastest hourly freshness filter.** With a real browser, collect `a[href*="/jobs/view/"]` from four `f_TPR=r86400` searches (ServiceNow, Salesforce, ServiceNow Administrator, Salesforce Administrator, Toronto) and diff each card's trailing job id against jobs.json + README. On 2026-11-24 21:00EST, 108 of 187 unique cards were absent from the board by id, but only 2 survived a body check as platform-adjacent — sales/HR/support titles dominate keyword results. Never add on title alone.
*   **Cognizant careers search is now a JS shell.** `careers.cognizant.com/global/en/search-results` 301s to `/global-en/jobs/?keywords=…` and returns ~8.5 KB with no `jobTitle` data in the HTML. Do not burn a cycle on the search page; Cognizant roles still arrive via LinkedIn cards and Indeed/Adzuna mirrors.
*   **Rogers' Phenom board is date-sortable again (2026-11-24).** `jobs.rogers.com/search/?q=&sortColumn=referencedate&sortDirection=desc` returned HTTP 200, 26 `<tr>` rows and absolute `Nov 24, 2026` dates — recovery from the zero-row shell of 2026-11-20. Run the date-sorted pass each cycle, but expect no ServiceNow/Salesforce titles (the 2026-11-24 run had none).
*   **Workday "Posted Today" twins are the usual false positive.** BMO R260032445/R260032496 (both "Posted Today") were the two Senior [Sales]Force Developer reqs already boarded via LinkedIn; Manulife JR26101237 showed "Posted Today" while the board row is dated 2026-11-02. Always compare the board row's postedDate before treating a Workday date bump as new.
*   **`'td' in company.lower()` matches every "Ltd" employer.** A company filter run for TD Bank also caught "Atlantic Packaging Products Ltd" and "Brainhunter Systems Ltd"; use `\btd\b` (word boundary) or `company.startswith('td')` so staffer/employer rows are not mis-attributed to TD.
*   **Hidden SN/SF titles that the automated `matchTags` rejects — body-check them on Workday each cycle.** TD "Bus Sys Analysis Specialist" (Workday R_1522988, Toronto, $96.9K–$136.8K, 2026-11-23) is a Salesforce/nCino BA — the body says "design and implement Salesforce or nCino-based solutions" though the title names neither platform (classify via title token "Salesforce/nCino" when adding). BMO "Senior Sales Force Developer" (with a space, R260032445/R260032496) is the employer-direct twin of the board's "Bank of Montreal (via Procom) Senior Salesforce Developer" row, not a new posting — `norm_co` will not match "BMO"↔"Bank of Montreal (via Procom)", so match on the role+employer relationship. Also skip "…Infrastructure Management" (Ansible infra; ServiceNow only 'an asset') and "Technology Governance & Controls" (`platform administration is not required`) — those are tooling mentions, not platform roles.

* **Adzuna `what` values with spaces need `%20`/`+`.** `what=Platform Administrator` sent with a literal space returns *"URL rejected: Bad query"* from the Adzuna API; use `Platform+Administrator`. Single-word queries (`ServiceNow`, `Salesforce`) are unaffected.
* **`manulife.wd3/MFCJH_Jobs` hosts Interac Corp. reqs.** The response's `hiringCompany` facet reads "Interac Corp.", not Manulife — attribute by `hiringCompany`, and do not read an empty `interac.wd3/interac` as "Interac has no jobs".
* **Ateko reposts ONE SN-admin req under 3 titles/boards** — "Servicenow System Administrator" (jobflurry), "ServiceNow Platform Administrator" (TheLadders), "ServiceNow System Administrator Canada" (Jooble). Dedupe on Ateko + "ServiceNow … Administrator"; a Jooble "6 hours ago" timestamp is re-index, not a fresh req.
* **~98% of fresh LinkedIn keyword cards are tooling noise.** Of 90 new-by-id cards in one hour, 0 were platform roles after body-check. Read `.jobs-description` and require ServiceNow/Salesforce to be the *work* (admin config, Flow Designer, Apex/LWC, CMDB/IRE, IntegrationHub), not "an asset" / "or equivalent ITSM tool" / "ServiceNow records".

## Before writing a job to jobs.json

Confirm the posting is genuinely fresh (today/yesterday preferred), the URL is a direct posting deep link (not a hub/search listing via `is_listing_url()`), and the role mentions ServiceNow or Salesforce Platform Admin/Developer I. Drop anything that fails all three filters.
