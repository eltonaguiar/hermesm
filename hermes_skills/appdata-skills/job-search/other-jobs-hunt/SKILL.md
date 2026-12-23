---
name: other-jobs-hunt
description: Use when finding other-category IT jobs for BESTIEJOB.
version: 1.0.0
author: Hermes Agent
license: MIT
tags: [job-hunt, curation, github-pages]
related_skills: [web-scraping, bestiejob-hunt]
---

# Other Jobs Hunt

Finds IT roles adjacent to ServiceNow/Salesforce (the "other" category) in Canada — verified active postings.

## When to Use
User asks to find "other" jobs, ITAM/CMDB/Discovery/GRC/FSM/HRSD/CSM-adjacent roles, Salesforce non-dev, or anything not strictly ServiceNow/Salesforce dev/admin.

**Companion skill:** Use `bestiejob-hunt` for the full board curation workflow (ServiceNow + Salesforce + other categories). `other-jobs-hunt` covers the "other" category keyword set and search sources; `bestiejob-hunt` covers the end-to-end board maintenance including dedupe rules, liveness gate, and scan triggers.

## Category Keywords
- ITAM / HAM / SAM: Hardware/Software Asset Management
- CMDB / CSDM: Configuration Management Database, Common Service Data Model
- Discovery / MID Server: ITOM Discovery, probes, patterns, schedules
- ITOM / Event Management: ITOM, AIOps, alert management, CMDB Health
- GRC / IRM / Risk & Compliance: ServiceNow GRC, Policy & Compliance, Vendor Risk, Audit, Fusion Risk Management
- SPM / Platform Analytics: Strategic Portfolio Management, Performance Analytics
- FSM: Field Service Management
- HRSD: Human Resources Service Delivery
- CSM adjacent: Customer Service Management non-core roles
- Salesforce non-dev: Salesforce admin, Platform Administrator (non-dev)
- Data integration / ETL: Alteryx, SQL, VBA, Python, data pipelines

## Search Workflow
1. Run web_search in parallel per category keyword + "Canada" + "2026" + location (Toronto, Montreal, Vancouver, Ottawa, Calgary) — batch ServiceNow, Salesforce, and other-category searches together
2. For builtin.com: search `site:builtin.com/job <category> Canada`; skip any listing whose snippet says "Sorry, this job was removed" — only add active postings
3. Run web_search per category keyword + "jobs.ca" + "posted" + recent date
4. Dedupe against BESTIEJOB board: download jobs.json via raw.githubusercontent.com (GitHub API returns content:null for files >1MB); build dedupe key as `company.lower()|title.lower()`
5. Filter: Canada location, posted within ~30 days, not expired/dead link, not already on board
6. Add new jobs to jobs.json following existing schema (id, source, company, title, location, url, employmentType, salary, postedDate, scrapedAt, excerpt, workArrangement, tags)
7. Push to GitHub via Contents API PUT (use `gh auth token` for token, base64 encode full file content)
8. Trigger hourly-scan.yml: `gh workflow run hourly-scan.yml --repo eltonaguiar/BESTIEJOB`
9. Poll scan completion: `gh run list --repo eltonaguiar/BESTIEJOB --workflow=hourly-scan.yml --limit 1 --json databaseId,status,conclusion` — poll every 20s, up to 12 attempts
10. Verify board totals after scan: total jobs, Salesforce-tagged count, ServiceNow-tagged count

**Key Sources Found**
- ca.indeed.com (ITAM, CMDB, GRC, ITOM searches)
- builtin.com (site:builtin.com/job searches — skip removed postings)
- jobs.ca (individual company pages)
- LinkedIn guest search
- Randstad, Robert Half, ZipRecruiter
- Company career pages (Scotiabank, BMO, CGI, Deloitte, KPMG, Accenture)

## Verified Scrapeable Sources (tested 2026)
| Source | Status | Jobs Found | Notes |
|--------|--------|------------|-------|
| Dice.com | Working | ~631 ServiceNow jobs | axios + cheerio scrapeable; no blocker |
| ServiceNow SmartRecruiters API | Working | 869 total / ~21 Canada | documented JSON, paginate by 100 |
| Salesforce Workday cxs API | Working | 44 Toronto | POST searchText, limit<=20, detail gives startDate |
| NoDesk.co | Working | ~97 remote jobs | Algolia-powered API; scrapeable |

## Blocked / Failed Sources (tested 2026 — do not retry without new approach)
| Source | Result | Blocker |
|--------|--------|---------|
| Eluta.ca | Blocked | User verification / sandbox page |
| Himalayas.app | Blocked | Cloudflare |
| MyJobHunter.ca | Unreachable | Connection failed |
| Jobillico.com | 404 | Site not found |
| Jobgether.com | 404 | Site not found |
| FlexJobs.com | Unreachable | Connection failed |
| Hiring Cafe | Blocked | Cloudflare |
| Skip the Drive | Unreachable | Connection failed |
| Google Jobs | Blocked | Anti-bot detection |
| Job Bank | Already covered | 537 jobs via existing pipeline |

**Do not attempt** blocked sources unless a new bypass method is available. Focus on verified scrapeable sources for new scrapers.

## Quality Gate
- Only add verified active postings (not expired/404, not "removed" on builtin.com)
- Dedupe against existing board (company+title key, case-insensitive)
- Canada-focused only
- Include salary and postedDate when available
- Tag by category: "servicenow", "salesforce", or "other"

## Repo Paths
- Repo: eltonaguiar/BESTIEJOB (working clone at C:/Users/zerou/bestiejob_repo)
- Git binary: C:/Program Files/Git/cmd/git.exe (/mingw64/bin/git is permission-blocked)
- jobs.json: root of repo
- Hourly scan workflow: .github/workflows/hourly-scan.yml; Pages deploy: .github/workflows/pages.yml (push on public/** + README.md, or hourly :35; `[skip ci]` commits suppress the push trigger -> `gh workflow run pages.yml`)
- Live site: https://eltonaguiar.github.io/BESTIEJOB/ (data at /jobs-data.json), rebuilt by tools/build_site.py

## Two working ATS endpoints (verified 2026-11-20)
- ServiceNow (SmartRecruiters): GET https://api.smartrecruiters.com/v1/companies/ServiceNow/postings?limit=100&offset=N (869 total, ~21 Canada) — filter location.country=='ca'.
- Salesforce (Workday cxs): POST https://salesforce.wd12.myworkdayjobs.com/wday/cxs/salesforce/External_Career_Site/jobs body {"limit":20,"offset":0,"searchText":"Toronto"} — limit caps at 20, page offsets 0/20/40. Detail GET on externalPath returns absolute startDate/endDate — use startDate as Posted, never "2 Days Ago".

## Blocked sources (in addition to the table below)
- adzuna.ca/details/<id> returns CloudFront 403 to curl AND headless browser — take description from the Adzuna search API JSON, not the detail page.
- jobs.bell.ca ignores ?q=/?search= (lands on home, 0 results); Bell ServiceNow hiring surfaces via Ateko, backed by Bell Canada.
- jobs.rogers.com: ServiceNow has 0 open; "Salesforce" matches only sales-function roles (Oct/Nov 2026).
- Job Bank keyword search returns generic IT titles; gojobs.gov.on.ca search param returns no matches.
- KPMG careers runs Jibe and returns H1=404 for closed reqs (e.g. 31517) even though the page is 329KB — check the H1, not the byte size.

## Notes
- GitHub API returns content:null for files >1MB; use raw.githubusercontent.com for full content verification
- gh.exe has ~32K char limit; use gh api REST directly with token for large PUTs
- Avoid case-only duplicate filenames on Windows (core.ignorecase)
- The hourly scan may overwrite manual pushes — the scan regenerates jobs.json from its own feeds; treat manual pushes as additive, not final
- Board totals after Nov 2026: ~5,300+ jobs, ~1,060 Salesforce-tagged, ~1,075 ServiceNow-tagged