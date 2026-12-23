# Scaffolding a new repo tracking page

When a new repo needs GHA review evidence, add a page under `eltonaguiar/<repo-name>/` in the GHACTIONS
corpus, following the `findtorontoevents_antigravity.ca` layout.

## Folder tree

- `readme.txt` — repo URL, corpus repo, DESIGN.md reference, captured timestamp, workflow count
- `AGENT_PROMPT.md` — agent work order for this target repo
- `DESIGN.md` — claim/lease/evidence design (copy the existing DESIGN.md template)
- `INDEX.json` — machine-readable index (schema: `gha-index/v1`)
- `INDEX.md` — human-readable index grouped by category
- `WORKFLOWS/<slug>/meta.json` — per-workflow static facts + verdict slot (one per workflow file)
- `WORKFLOWS/<slug>/latest/workflow.yml` — exact workflow file captured at that run's head sha
- `_state/api-budget.json` — API quota tracking (core/graphql/search limits + remaining)
- `_state/coverage.json` — coverage counters (inventory, live_actions, verdicts, evidence_captured, gaps)
- `_templates/CLAIM.json` — claim file template (gha-claim/v1 schema)
- `_templates/REVIEW.md` — review file template (verdict, cause, fix, re-verify)
- `PRS/README.md` — PR reference structure (meta.json, body.md, checks.json, REVIEW.md per PR)

## meta.json fields (schema: `gha-workflow/v1`)

slug, file, path, category, shard, kind, triggers, crons, runtime_verified, last_completed_run, verdict,
verdict_note, evidence, claimed_by, reviewed_at, event_type, priority_quadrant, workflow_state,
last_reviewed_utc, reviewed_by, cost.

## Verdict defaults

- `UNVERIFIABLE` — no run evidence collected yet.
- `PROVISIONAL_GREEN` — last run concluded success but no log review exists.
- `GREEN_VERIFIED` — only after run success + real side effect + no masked failure + cited run id/log line.

## Then

1. **Rebuild the index:** `tools/build_index.py --repo-dir eltonaguiar/<repo-name>` regenerates
   INDEX.json/INDEX.md; never hand-edit.
2. **Commit + push:** fetch→rebase→push to GHACTIONS main (peer agents storm-commit main, so rebase first).
3. **Publish to COMS:** post the delta (workflow, verdict, one-line cause, PR link).
