---
name: fleet-review-routine
description: Fleet review for eltonaguiar repos.
version: 1.0.0
author: Hermes Agent
license: MIT
---
# Fleet Review Routine

Use when running automated fleet review for GitHub repos eltonaguiar/findtorontoevents_antigravity.ca and eltonaguiar/GHACTIONS.

## What to check:
1. Open PRs and issues in findtorontoevents_antigravity.ca
2. RED/SILENT_FAILURE workflows currently failing
3. Stale verdicts (workflows that appear red but now pass)
4. Corpus coverage state (INDEX.json verdict distribution)
5. Evidence-grade reviews (latest/REVIEW.md files)
6. Dark workflows (live in Actions, no YAML on main)
7. Expired runs needing re-verification
8. COMS status note publication

## GHA corpus validator: gates advance one at a time after a fix

`validate-corpus.yml` runs ~15 checks as separate steps and fails at the FIRST red one. So a fix that clears
the visible error reveals the next gate on the following run — budget 2-3 runs, not one, and do not read the
next failure as a regression you caused.
Measured 2026-12-19: verdict-parity gate (4 page/index verdict drifts) -> after fix, entry-point gate
(`readme.txt` counts != INDEX.json, fix with `tools/bake_readme.py --bake`) -> then output-chain gate
(10 RED rows with no `output_chain`). That last one is pre-existing debt — prove it against the parent commit
(`git show <base>:tools/check_output_chain.py`, count missing fields at base) and do NOT fill `output_chain`
from `derive_output_chains.py`'s grep output: that tool writes a separate `output_chain_auto` candidate key
precisely because a grep number is not curation.

## Verdict drift is often two-way — check each slug's newest run before rebuilding

A page/index verdict disagreement is not automatically "the page holds unearned greens". For each drifting
slug: read `meta.json.verdict_note`, then `gh run list --workflow <f> --branch main --limit 4`. If a newer
green run exists, INDEX is stale and the fix is a promotion (with a REVIEW.md citing the run id AND a
log-quoted side effect); if the newest run is still green-but-empty or failing, INDEX is right and the page
file must be regenerated down. Rebuild (`build_index.py` + `refresh_page_data.py --write`) reconciles both
surfaces only after the metas are correct.

## Expected Findings:
- Main repo: 2 open PRs, 1 open issue, 2 RED workflows, 2 stale verdicts
- Corpus: 464 workflows, 377 GREEN_VERIFIED, 16 SILENT_FAILURE, 10 RED, 2 COST_DEFECT, 60 BY_DESIGN
- Evidence-grade reviews: 0 (418 provisional-green are run conclusions, not reviews)
- Dark workflows: 11
- Expired runs: 3

## Items Needing Owner Attention:
1. auto-shutdown-monitor.yml - consistently failing (5/5 recent runs failed)
2. db-sync-to-mirror.yml - cancelled runs (concurrency issue)
3. Merge PR #2457 (MERGEABLE) to main
4. Write evidence-grade REVIEW.md files for corpus workflows
5. Classify 11 dark workflows with proper workflow_state
6. Re-verify 3 expired runs

## COMS Publication:
Post status note with verdict distribution, RED workflows needing fix, and open PRs/issues