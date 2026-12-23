# Harvesting un-applied roles from a LinkedIn job search

Goal: surface postings the user has NOT applied to, filtered by role + location,
with applied-status read from the live page (not a saved list that may be stale).

The LinkedIn results DOM is obfuscated (randomized class names each build), so
extract from **`document.body.innerText` + the `currentJobId` links**, never from
fixed CSS selectors.

## Step 1 — Run the search

```
https://www.linkedin.com/jobs/search/?keywords=ServiceNow%20Developer&location=Toronto%2C%20Ontario%2C%20Canada&f_TPR=r2592000
https://www.linkedin.com/jobs/search/?keywords=ServiceNow%20Developer&location=Canada&f_WT=2&f_TPR=r2592000   # remote-only
```
- `f_TPR=r2592000` = posted in last 30 days; `f_WT=2` = remote.
- Paginate with `&start=25`, `&start=50`, … (25 per page).
- The site redirects to `search-results/?currentJobId=…` — that is normal; work from
the rendered list, not the URL.

## Step 2 — Pull ids + text together

```bash
chrome-devtools evaluate_script "() => {
  const ids=[...new Set((document.body.innerHTML.match(/currentJobId=(\\d+)/g)||[]).map(s=>s.split('=')[1]))];
  const t=document.body.innerText;
  return {ids, text:t.slice(t.indexOf('results'))};
}" --pageId <pg>
```

Write the JSON to a scratch file, then parse with Python (the JSON arrives wrapped
in a ```` ```json ```` fence — regex it out). Do not try to read 25 cards by eye.

## Step 3 — Parse cards and pair to ids

Card order in `text` matches the order of `ids`. Each card is:
`title` (sometimes duplicated on the next line), `company`, `location`
(contains `ON` / `Canada` / `(Remote)` / `(Hybrid)` / `(On-site)`), then optional
salary, then status tokens ending at the next title.

Status tokens to look for: `Applied`, `Saved`, `Viewed`, `Be an early applicant`,
`Actively reviewing applicants`, `You’d be a top applicant`, `Posted …`, `Easy Apply`.
**A card is already applied iff its block contains the standalone word `Applied`.**
`Saved`/`Viewed`/`Be an early applicant` do NOT mean applied.

Pair `card[i] → ids[i]`. If the counts drift (the right-hand detail pane injects
extra text after the list), stop pairing at the last real card and drop the tail
(company blurbs, “About the job”, recruiter posts).

## Step 4 — Filter to what the user wants

- Keep developer / administrator / technical-consultant / platform / ITOM / CMDB types.
- Drop Architect, Business Analyst, Manager/Senior Manager titles.
- Drop the user's excluded companies (Elton: Acronym Solutions, Rexall).
- Drop anything already `Applied`.
- Location: Toronto (or GTA) **or** Canada-remote only.

Build the canonical URL as `https://www.linkedin.com/jobs/view/<id>/` and output a
table (title | company | location | link) plus a saved `.txt`. The user will then
say which to apply to (drive each through the LinkedIn Easy Apply flow in the parent
skill).

## Why innerText, not selectors

Current LinkedIn uses randomized class names (`ekfjzm`, `ekfkvd`, …) and drops
`data-occludable-job-id` / `.jobs-search-results__list-item`. Any selector you
remember from an old session is stale within a deploy. innerText + `currentJobId`
regexing is the only stable path.
