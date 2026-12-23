---
name: job-hunt-validation
description: Find and validate active job postings for specialized roles.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata.hermes.tags: [job-search, validation, leads]
metadata.hermes.related_skills: [search-jobs]
---

# Job Hunt & Validation

## When to Use
Use this skill when the user requires high-precision job listings (e.g., for a curated board, specialized roles, or high-stakes applications) where providing "ghost" or expired listings is unacceptable.

## Procedure

## Procedure

1. **Multi-Source Discovery**
    - Prioritize direct sources (GSIs, Big Four portals) first for high-precision requests; use broad aggregators (Indeed, LinkedIn, Dice) only as secondary fallbacks.
    - **Direct Targeting:** For specialized roles, target the career portals of Global Systems Integrators (GSIs) and "Big Four" partners (e.g., Deloitte, Accenture, PwC, KPMG, Cognizant). These portals are the source of truth and update faster than aggregators.

2. **Strict Content Verification**
    - Never rely on search snippets or "New" tags from aggregators.
    - For every candidate link, perform a `web_extract` (or equivalent page fetch) of the final job URL. Note: Static extraction often misses JS-rendered \"expired\" messages on aggregators.
    - **Filter for Dead-ends:** Search the extracted content for expiration markers:
        - "no longer available"
        - "expired"
        - "has been filled"
        - "is no longer accepting applications"
        - "position is closed"
        - "sorry, this job was removed"
        - "removed at"
        - "job was removed"
        - "not accepting any further applicants"
    - Discard any link containing these phrases immediately.

3. **Link Optimization**
    - Prefer direct links to the company's Applicant Tracking System (ATS) or official career portal over aggregator redirect links.

4. **Final Reporting**
    - Present a clean table containing: Company, Role, Location, Source, and the verified Link.
    - Explicitly state that the links have been content-verified to ensure they are active.

## Pitfalls

- **The Aggregator Lag:** Do not trust the "Posted X hours ago" tag on boards. Aggregators often cache pages or fail to remove listings once filled. Always fetch the live page body.
- **Ghost Postings:** Avoid "Easy Apply" bulk results if the user demands high precision; these are the most prone to being stale. Prioritize direct portal entries.
- **Search Result Noise:** Search for "site:careers.[company].com" to skip aggregator layers and find roles directly on the company's internal infrastructure.
- **Redirect Deception:** A job link may return a 200 OK but redirect the user to a general company careers page or search results. This is a signal the specific role is closed. Always verify that the final URL remains a specific job page.
