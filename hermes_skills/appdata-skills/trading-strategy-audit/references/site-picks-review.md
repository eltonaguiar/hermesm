# Published picks / picks-site review workflow

Use when reviewing a published picks page (e.g. an antigravity review site) for contradictions between
what the endorsement/landing pages claim and what the money-ready or active-picks pages actually list.

## Step 1 — Ingest every page on the site

Pull the landing/endorsement page, the money-ready / best-picks page, the asset-class ranking page,
and any class-specific ranking pages. Read the full text of each, not just a head/tail dump.

## Step 2 — Cross-check endorsement vs money-ready pages

Compare each asset class verdict on the endorsement page against the symbols listed as active picks
on the money-ready page. Flag any symbol class that is marked KILL / NOT ENDORSED / UNMEASURABLE on
the endorsement page but appears as a Tier 2 or active pick on the money-ready page.

## Step 3 — Verify feed liveness independently

When a page claims a feed is dead (e.g. "FOREX feed dead since 2026-02-09"), check the actual feed
status from a live source before accepting the claim. A dead-feed claim that is false invalidates the
class verdict built on it.

## Step 4 — Check asset-class win rates against endorsements

If the repo has per-class trade ledgers, compute the mean PnL and win rate for each class. A class
with negative mean PnL (e.g. FOREX at −0.324 mean PnL across 35 picks, 17.1% win rate) should not be
listed as an active pick regardless of what any page says.

## Step 5 — Flag stale source data

Note the `generated_utc` or data date on the picks source. If it is more than ~7–14 days old, mark
the picks as stale and do not treat them as current recommendations.

## Step 6 — Research fresh market conditions

For each symbol flagged for revisit, check recent price direction, analyst sentiment, material news
(7–14 days), and feed status. Return a per-symbol verdict: KEEP, REMOVE, or REVISIT. Do not endorse
a class unless the research shows a clear bullish case that overrides the page's existing verdict.

## Output

Write findings as JSON to a scratch file with per-symbol: current_status, material_news_last_7-14_days,
price_direction_signal, verdict. Also write a verdict_summary and symbols_reviewed count.
