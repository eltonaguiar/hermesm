# Provider scan quirks (measured 2026-11-28)

What each BESTIEJOB source actually gives you, and where it silently returns
nothing usable. Read this before writing a scanner — three of these produced
zero mergeable rows for structural reasons, not for lack of postings.

## Job Bank — the only public source with ABSOLUTE dates

`jobbank.gc.ca/jobsearch/jobsearch?searchstring=<q>&sort=D&page=N`

- Parse `article#article-<id>` blocks: `span.noctitle` (title), `li.date`
  ("November 25, 2026" — absolute), `li.business`, `li.location`.
- **The search is fuzzy and will lie to you.** `searchstring=ITSM administrator`
  returned food-delivery drivers; `crm administrator` returns 25 unrelated rows
  per page. A query hit is not evidence.
- Therefore: fetch each posting body (`/jobsearch/jobposting/<id>`) and count real
  mentions. Slice from `class="job-posting-detail"` first — counting over the whole
  document inflates every count with nav/footer text.
- Threshold that worked: >=3 body mentions AND a platform role word
  (developer/administrator/architect/analyst/consultant) AND not a sales, marketing,
  purchasing, retail or assistant title. 226 postings verified produced 8 genuine
  platform roles.
- Salesforce is a trap here: sales/marketing postings legitimately mention
  "Salesforce" (it is the CRM they use), so mention counts alone score them as
  Salesforce roles. Require the title or the role block to be platform-shaped.

## Workday — list gives relative dates, detail gives absolute

`POST https://<tenant>.wd<N>.myworkdayjobs.com/wday/cxs/<tenant>/<site>/jobs`
with `{"appliedFacets":{},"limit":20,"offset":0,"searchText":"<kw>"}`.

- `jobPostings[].postedOn` is a RELATIVE string ("Posted Yesterday"). Never merge it.
- The absolute date is `jobPostingInfo.startDate`, reachable **only** at
  `https://<tenant>.wd<N>.myworkdayjobs.com/wday/cxs/<tenant>/<site><externalPath>`.
  The plain `externalPath` URL returns the SPA shell as ~212 bytes of HTML, which
  parses as "no date" — this cost a full scan before it was spotted.
- Many boards answer 200 with reqs that are all US; filter `locationsText` for
  Canada before spending a detail call per req (268 of 271 were not-Canada in one
  sweep).

## Indeed — undateable while signed out

- Signed-out search results AND posting pages carry no posted date at all: no
  `application/ld+json`, no "Posted N days ago" text, and the result cards expose
  only the title. 160 cards yielded 0 mergeable rows.
- Treat Indeed as discovery only unless the profile is signed in.

## Google Jobs — discovery only

- `google.com/search?q=<q>&ibp=htl;jobs` renders employer + title + a relative
  date ("1 day ago") + the source badge ("via LinkedIn"). Useful to learn which
  employers are hiring; never mergeable, because the date is relative.

## LinkedIn — needs an authenticated profile

- Guest/unauthenticated access returns 429 with a 24 KB wall.
- Google-OAuth sign-in from the browser can be accepted and then land on
  `linkedin.com/checkpoint/challenge/...` ("Let's do a quick security check") —
  that is a human checkpoint; stop and ask, do not loop.

## The board already has most of what you find

A Workday hit (SS&C "Salesforce Implementation Consultant & Platform
Administrator") was already present 8 times from LinkedIn/workopolis/adzuna, with
three different postedDates. Always dry-run the merge: `duplicates=N` on a
high-quality find is evidence the pipeline works, not that the scan failed.
