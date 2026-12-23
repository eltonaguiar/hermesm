# 2026-12-22 — Hermes skills: backup taken, duplicate source found and cut

## What was claimed, and what was actually true

An earlier audit (`efficiency_audit_2026-12-22.md`) reported "43 skills duplicated across two roots —
800 tokens/turn wasted". That number came from walking the **filesystem** (298 `SKILL.md` files across
`hermes-agent\skills`, `appdata\skills`, `appdata\plugins`), not from the index that is actually sent to the
model. The running prompt builder disagreed with it:

```
build_skills_system_prompt() -> 21,798 chars, 260 rows, 251 unique names
```

Hermes deduplicates bundled-vs-local copies by name before rendering. There was **one** real duplication,
not 43. The correction matters because the fix for 43 would have been destructive; the fix for one was a
single config line.

## The real duplicate (and its cause)

`config.yaml` carried both:

```yaml
plugins:
  enabled: [ ..., job-search ]
skills:
  external_dirs:
    - plugins/job-search/skills
```

The plugin registry emits qualified rows (`job-search:job-search`, …) while the external root additionally
exposed the same seven skills under bare names — 16 rows for 7 skills.

Fixed with the supported path (file tools refuse to write Hermes config):

```
hermes config set skills.external_dirs '[]'
```

Verified afterwards that resolution still works: `skill_view(name='job-search:job-search')` returns the full
skill and a "Sibling skills" bundle header, so the bare-name alias was redundant, not load-bearing.
Config backed up to `config.yaml.bak-20261222T193657-skills-dedup` first.

## Junk removed

Read end-to-end before removal; all four are 78–115 byte stubs with no content:

- `coms_test` ("test skill"), `minimal-test` ("m"), `test-skill` ("a test"),
  `software-development/test-skill-create` ("Test skill creation")
- `productivity/pdf.bak` — a stray backup directory (21 files), not indexed but a divergence trap

Moved to `C:\Users\zerou\diag\skill_quarantine_20261222\`, not deleted, so recovery needs no git.

## Measured effect

| | before | after |
|---|---|---|
| index chars | 21,798 | 21,061 |
| rows | 260 | 248 |
| unique names | 251 | 240 |
| tokens/turn (chars/4) | ~5,450 | ~5,265 |

737 chars (~184 tokens) per turn, and no capability lost.

## What the numbers say about the remaining lever

The index is not wasteful because it duplicates — it is large because there are 248 distinct skills at ~85
chars per row. The families that could genuinely shrink are content merges, not dedupe: `coms` ×8,
`trader` ×21, `gha` ×9, `github` ×7, `indeed` ×5. Each merge means reading several skills end to end and
keeping the union of their procedures; that is work, and it carries a real risk of losing a step, so it was
left out of this change.

## Backup

`hermesm` commit `43074a1` — `hermes_skills/`, 2,083 files, 15.8 MB: `hermes-agent-skills/` (305),
`appdata-skills/` (1,760), `appdata-plugins/` (17, SKILL.md + references only; plugin code excluded on
purpose). Excluded as regenerable: `.hub/`, `index-cache/` (56.7 MB of model-index JSON),
`.curator_ledger.jsonl`, `.curator_backups/`, `__pycache__`.

Secret check before the push: 136 live credential values from this machine (FreeLLMAPI `unified_api_key`,
`premium_license_key`, and every value in `C:\dbpasses.txt`) searched across every file — **0 hits**. Only
placeholder examples matched (`sk-pro...IJKL`, `sk-abc...3456`, `ghp_xx...xxxx`).
