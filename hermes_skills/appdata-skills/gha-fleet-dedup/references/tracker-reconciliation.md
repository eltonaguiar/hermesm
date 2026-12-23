# Fleeting tracker reconciliation (Google Sheets <-> authoritative corpus)

When asked to "fix" the fleet review tracker (the "Github actions tracker" spreadsheet, tab "GH ACtions", gid=1120153637), reconcile it against the authoritative inventory — never edit rows on eyeballed judgment.

## Authoritative sources (source of truth)
- Fleet assignment: `GHACTIONS/DEDUP_APPROACH/v2_final/gha_fleet_assignment_v2.3_enriched.csv` — 457 workflows, 12 agents, Assignee column at index 12.
- Corpus folder canonical: `GHACTIONS/eltonaguiar/findtorontoevents_antigravity.ca/WORKFLOWS/` (458 dirs; one extra `_archived` is a container, not a workflow).
- Published ownership map: `GHACTIONS/DEDUP_APPROACH/OWNERSHIP_MAP.csv` / `.md` (slug -> owner -> folder link).

## Procedure
1. Read the sheet's column A slugs (bounded range `A2:A1000`).
2. Load the authoritative slug set from the assignment CSV or corpus dir list.
3. Diff: missing = authoritative - sheet; extra = sheet - authoritative. Ignore `_archived`.
4. For each missing workflow, map the assignment-CSV row (25 cols) to the sheet's 18-column layout:
   A=Workflow, B=Category, C=Trigger, D=Quadrant, E=Verdict, F=FinalState(csv idx 7),
   G=Assignee(idx 12), H=Status2(13), I=CronPattern(15), J=AvgRunMin(16), K=TotalMin(17),
   L=WastedMin(18), M=FailPct2(19), N=LastRunAtEST(20), O=LastRunBranch(21), P=LastRunConclusion(22),
   Q=ReviewedAt(23), R=VerdictNote(24).
5. Append at the first free rows with `UPDATE_SPREADSHEET_VALUES`.
6. Verify with a FRESH read-back of the appended rows — do not trust an earlier full-sheet snapshot, which predates the write and will still show the pre-fix state.

## Pitfalls
- **A cached full-sheet read goes stale.** Re-read the target range after writing; earlier spillover/cached output shows the pre-edit state and makes a correct fix look incomplete.
- **Junk-looking rows are not necessarily garbage.** Confirm against the authoritative list before clearing. If the user says a row should not be there, clear it; if they say data is missing, append the authoritative value. Do the reconciliation first, then ask if ambiguity remains.
- **Num/alpha placeholder rows are the symptom of a bad paste** (numbers in the Workflow column), not a legitimate entry — but verify against the corpus before deciding.
- The Google-workspace rule 1b governs the destructive-edit side: never clear a shared multi-agent tracker on your own judgment.
- **A spreadsheet edit is not a GitHub workflow change.** Trackers and workflow state are separate systems: editing cells in the review sheet cannot disable/delete a GitHub Action. When a user reports "you killed workflows" after a sheet edit, verify workflow state via the GitHub API (`actions/workflows` state + `updated_at`) before attributing — and keep the two mental models apart, the sheet is a projection, GitHub is the source of truth.
- **"Fix it" on a shared tracker defaults to append-only.** Reconcile against the authoritative list first; clear a row only when it is confirmed junk against the corpus, never on eyeballed judgment. Distinct a read-back of the written range to prove the fix landed.
- **Read sheet content via the API, not a browser snapshot.** A browser/CDP snapshot of a Google Sheets tab returns only the menu toolbar (File/Edit/View… buttons); the grid cells render inside an iframe that the a11y tree does not expose, so you cannot verify data that way. Use `GET_SPREADSHEET_VALUES` / `GET_SPREADSHEET` on the target range instead — browser validation of sheet content is a dead end.
- **Settle each ambiguous row ONCE against the authoritative list before the first write; do not oscillate.** Classifying a row as junk, then restoring it when the user objects, then clearing it again burns turns and erodes trust. Before any write, decide from the corpus/inventory whether the row is junk (numbers/placeholders in the Workflow column) or data, apply that single verdict, and then verify — a second pass with the opposite verdict means the first decision was never grounded.
