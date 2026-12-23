# Browserless LinkedIn harvest (no window, no focus steal)

Use this when the machine is in use (user gaming/working) and a visible browser would steal focus, or
when Playwright/CDP is unavailable. Plain HTTPS with a normal UA is enough; nothing renders.

## Endpoints (verified 200 over `urllib`/`curl`)

```
search   https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search
         ?keywords=ServiceNow%20Developer&location=Canada&start=0&f_TPR=r604800
posting  https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/<job_id>
```

Headers that matter: a desktop Chrome `User-Agent` and `Accept-Language: en-CA,en;q=0.9`. No cookies,
no auth. Search returns ~**10 cards per page** (not 60 — that is the rendered `/jobs/search` page), so
paginate `start=0,10,20,30`. Posting detail returns the description markup
(`.show-more-less-html__markup`) and a `posted-time-ago__text` node.

## Parse, then normalise

- job id = the trailing `-<digits>` of the card's `/jobs/view/` href; split cards on `<li`.
- title `base-search-card__title`, company `base-search-card__subtitle`, location
  `job-search-card__location`, date `<time datetime>`, relative age `posted-time-ago__text`.
- **`html.unescape()` before building the dedupe key.** A title containing `&amp;` ("IRM &amp;
  Security Operations") will not match the board's `&` and the row is reported as new every pass.
- Map relative ages to an absolute date, and round sub-day ages UP to 1 day ("3 hours ago" → −1d)
  so the value can never equal the scan date; the board has a `clock-date` invariant against
  `postedDate == scrapedAt`.

## Rate limits

- 429s arrive after ~3 rapid page fetches. Retry with backoff (3s, 6s, 9s) and pace at ~1.8s/page;
  at 0.6s spacing a third of the pages fail and the pass silently undercounts.
- A 200 with a small body is an authwall, not an empty result — assert on body size/shape, never just
  on status.
- **Indeed (ca.indeed.com) returns 403 to curl from this host.** Do not treat that as "no jobs in
  Canada"; take dates from LinkedIn (or Workday/SmartRecruiters) instead.

## Expectations on yield

A 5-query × 4-page sweep (ServiceNow Developer / Developer remote / ITSM Developer / CSA / Platform
Developer) yielded 75 unique cards, 61 ServiceNow-titled, and **3 absent from the board** — one of
which was a duplicate under different title wording. Read before writing:

- dedupe on job id **and** normalised title+company against the committed blob;
- when a candidate's title differs from a board row for the same employer + city, compare the req
  before adding ("Développeur ServiceNow ITSM senior" vs the board's "Développeur(se) ServiceNow
  Senior – ITSM" is one job);
- a low net-new count at saturation is the correct answer, not a failed scrape.
