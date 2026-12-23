# Job-hunting skills — archived 2026-12-22

Archived at Elton's request: the job hunt is closed (offer accepted, Hydro One via Acronym), so these skills
were consuming ~14 rows of the per-turn skills index for workflows that will not run again. Nothing here was
deleted from history — every folder below is the complete skill, byte for byte, including references, scripts
and fixtures.

Restore any single one by copying its folder back into `%LOCALAPPDATA%\hermes\skills\<category>\<name>\`
(folder names that contain `__` came from a nested category — split on `__` to rebuild the path).

## What was archived

| Folder | Skill | What it did |
|---|---|---|
| `indeed-full/` | indeed-full | Complete Indeed toolkit via RolesAPI.com — search + full posting + filter surface, 12 files |
| `indeed-jobs-api/` | indeed-jobs-api | Indeed search, single posting with its original ATS link, employer profiles |
| `indeed-monitor/` | indeed-monitor | Watch Indeed for businesses hiring receptionists / customer service / front desk |
| `indeed-research/` | indeed-research | Same queries through Crawlora instead of RolesAPI |
| `indeed-search/` | indeed-search | Indeed keyword+location search returning JSON |
| `search-jobs/` | search-jobs | Indeed across the full filter surface |
| `search-recent-jobs/` | search-recent-jobs | LinkedIn postings from profile-derived keywords |
| `search-startup-jobs/` | search-startup-jobs | Wellfound (ex-AngelList) startup postings |
| `google-jobs-research/` | google-jobs-research | careers.google.com via Crawlora |
| `upwork-research/` | upwork-research | Upwork postings and freelancer profiles |
| `apply-to-jobs/` | apply-to-jobs | Greenhouse application: form schema discovery + submission |
| `job-search__job-board-apply/` | job-board-apply | LinkedIn / SmartRecruiters apply through logged-in Chrome |
| `productivity__job-hunt-validation/` | job-hunt-validation | Validate that postings are still active |
| `__plugin_job-search__/` | job-search plugin (7 skills) | `agent-data-reference`, `evaluate-job-fit`, `job-preference-interview`, `job-search`, `job-search-agent`, `job-search-run`, `job-search-runbook` |

The five `indeed-*` skills overlapped heavily — three of them wrapped the same search with two different
vendors (RolesAPI vs Crawlora) and one duplicated another's endpoint list. They are archived as-is rather than
merged, because a merge of dead workflows is wasted judgement.

## Deliberately kept

- `bestiejob-hunt` — maintains the live BESTIEJOB curated board (eltonaguiar/bestiejob), a shipped product,
  not Elton's own job hunt.
- `other-jobs-hunt` — companion to the board: finds the other-category IT postings that feed it.

Say the word and both go the same way.

## Automation checked before purging

`cron/jobs.json` has two job-scan jobs ("Every morning do a scan for jobs…" 09:00, and an hourly one). Both
were already `enabled: false` before this change, so the purge breaks nothing. They are left in place, inert,
referencing skills that no longer exist — re-enable them only together with a restore.

## Secret check

Two credential-shaped strings existed, both placeholders (`API_KEY = ***`), and no match for any of the 136
live values on this machine (FreeLLMAPI unified key, premium licence key, every value in `dbpasses.txt`).
Safe in a public repo.
