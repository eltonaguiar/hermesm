# Trading document estate in Google Drive

Where this user's trading research lives, so a future review does not have to re-search the whole drive. Use the googledrive connector tools: FIND_FILE with a Drive `q` string, EXPORT_GOOGLE_WORKSPACE_FILE (mimeType text/plain) for Docs, READ_SPREADSHEET_VALUES for Sheets.

## Canonical documents
- `Marginal-Profit Plan - Per Asset Class` (Doc) - per-class plan, payer/cost/power rules, the six designated forward pods, milestones, stop-doing list. The single densest strategy document.
- `Trading Research - EOD Action Plan` (Doc) - same estate, one-day posture: P0 measurement fixes, ETF candidate watch, park/kill decisions.
- `KEY PROMPTS for COMS / LLM PC CONTROL / trading challenge etc.` (Doc) - the 200-round trading challenge brief and prompt library, not analysis.
- `Trading` (Doc, 2021) - not finance: a video-game laning note. Ignore it.
- `Trading Edge Tracker` (Sheet, id 1Cdchwmj3Yu1qZ2cjXZZE2oQnvrY29Q44k7DOeSZmvgY) - the live HERMES block and daily tracker; authoritative for our own log rows.
- `Per-Asset-Class Plan Tracker` (Sheet) - tabs: Table of Contents, Per-class plan (one column per agent), Latest class plan (the readable summary), Milestones & pods, Agent work log. Read `Latest class plan` first.
- Older: `Stock Portfolio`, `Dividend Portfolio` sheets (2020-2024 holdings).

## How to review them
- Start with `Latest class plan`; it is the reconciled per-class verdict table with evidence, gates and checkpoints.
- Cross-check every claimed number against the HERMES block before repeating it - the docs mix populations (different n, cost assumptions, versions), and their own notes say not to merge PF numbers across populations.
- Cross-check strategy ideas against what we already tested in HERMES: an idea listed as promising in a doc may already be dead (momentum, RSI2, smart-money consensus), or may agree with our own runs (TSMOM weak, carry strong).
- Prefer ideas that name a mechanically compelled payer (funding, COT hedgers, roll/carry, rebalancing flows) over pure price-pattern ideas.
