# hermes_skills — backup of the live Hermes skill trees

Snapshot taken 2026-12-22 19:34:03 local, from the running install on this machine.

| Folder | Source path | Files |
|---|---|---|
| `hermes-agent-skills/` | `C:\Users\zerou\AppData\Local\hermes\hermes-agent\skills` | 305 |
| `appdata-skills/` | `C:\Users\zerou\AppData\Local\hermes\skills` | 1760 |
| `appdata-plugins/` | `C:\Users\zerou\AppData\Local\hermes\plugins` | 17 |

Excluded on purpose: `.hub/` and `index-cache/` (56.7 MB of regenerable model-index JSON), `.curator_ledger.jsonl`
and `.curator_backups/`, `__pycache__`, and all plugin source code. For `appdata-plugins/` only `SKILL.md` and
`references/*.md` are kept — plugins are code and are recoverable from their sources, and copying them here would
add nothing but leak surface.

**Secret check before push:** 136 live credential values from this machine (FreeLLMAPI `unified_api_key` and
`premium_license_key`, plus every value in `C:\dbpasses.txt`) were searched across all 2,000+ files; **0 hits**.
Placeholder-only matches remain (`sk-pro...IJKL`, `sk-abc...3456`, `ghp_xx...xxxx`) and are examples, not keys.

Restore: copy a folder back over its source path. `hermes-agent-skills/` is the shipped default set and may be
re-created by an update — the user tree `appdata-skills/` is the one that carries edits.
