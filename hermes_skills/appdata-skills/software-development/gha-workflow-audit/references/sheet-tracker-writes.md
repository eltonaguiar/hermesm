# Writing verdicts into the GH ACtions tracker sheet

Spreadsheet `19W1UY08XNUKXhkmgCbaTXDFPohOq7jzrq2-wo9uFMoM`, tab `GH ACtions` (gid `1120153637`).
Column map: A workflow, B category, C trigger, D quadrant, E verdict, F final state, G assignee,
H status, I..P curated data, Q reviewed date, R verdict note. C..P belong to other seats - never re-sort,
restructure, or overwrite them.

## Write one row without disturbing the middle

Send ONE range per row with the middle slots as JSON `null`:

```
range:  'GH ACtions'!G<row>:R<row>
values: [[assignee, status, null, null, null, null, null, null, null, null, reviewed_date, note]]
```

The values API **skips a null cell**, so G/H/Q/R land and I..P keep whatever is there. Batching several rows
is fine (one call per range); keep a batch under the connector's 10-call cap.

**Verify by re-reading the same range.** `updatedCells: 4` is the API echoing your own request; only a read-back
confirms the cells and proves the untouched columns are still intact.

## Find the row number

1. Export the tab: open `https://docs.google.com/spreadsheets/d/<id>/export?format=csv&gid=<gid>` in a signed-in
   browser and take the downloaded CSV. Parse with a real CSV reader (quoted fields can contain newlines) and use
   `index + 1` because the header is row 1.
2. Fallback inside the grid: the sheet's Find (Ctrl+F pressed in the grid, not the browser's page find) selects the
   match and the name box then reads `A<row>`.

Do NOT derive rows from the markdown/text rendering of the page: a large tab is truncated in the middle, so
index arithmetic silently drifts by dozens of rows.

## Connector scope, not sharing

`404 File not found` from the Drive connector on a file that is link-editable means the connector's OAuth scope
cannot see it (`drive.file` only sees app-created or picker-selected files). Changing the sharing level will not
fix it - re-authorise the connector to the owning account. Until then, record the intended cells as "owed" in the
evidence repo and say so in the status note rather than claiming the sheet was updated.

## Notes column hygiene

- Lead with the verdict token and the defect class (`NEEDS_ACTION/REAL_DEFECT`, `PROVISIONAL_GREEN`,
  `GREEN_VERIFIED`), then the run id, then the quoted evidence, then the seat tag.
- Keep it under ~400 characters; longer analysis belongs in the evidence repo.
- A run whose failures are all `jobs: []` startup events gets `PROVISIONAL_GREEN` with `jobs=0` in the text - it is
  not a defect and re-opening it is wasted work.
