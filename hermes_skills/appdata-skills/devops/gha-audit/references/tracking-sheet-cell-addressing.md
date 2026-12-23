# Addressing cells in the GH Actions tracking sheet

Sheet `19W1UY08XNUKXhkmgCbaTXDFPohOq7jzrq2-wo9uFMoM`, tab `GH ACtions` (gid 1120153637).

## Rule: resolve the row by workflow name through the values API, never by counting CSV records

A CSV export of the sheet (`/export?format=csv&gid=...`) parsed with `csv.reader(open(path).read())`
**shifts row numbers** once any `R` note contains a bare `\r`: the parser splits inside the quoted field
and every subsequent record moves. Measured: the same export put `ai-tournament-pipeline` / at CSV position
13 and `continuous-improvement-monitor` at 81, while the real sheet rows 7 and 41 held
`actions-failure-guardian` and `auto-retire-daily`. A write to `H13`/`R13` landed on the wrong workflow and
had to be restored.

Always do this instead:

1. `GET_SPREADSHEET_VALUES` on `'GH ACtions'!A1:A120` (or A1:A) and take `index + 1` as the sheet row for
the workflow whose name you matched. The values API returns rows in sheet order including blanks, so the
index is the row.
2. Read the target row (`A<n>:R<n>`) before writing so you know the previous `G/H/R` values — that is your
restore payload if the write is wrong.
3. Write whole cells with `value_input_option: RAW`, then read back with the values API (not the CSV).

If you already wrote the wrong row: restore from the row-level values read in step 2, or from the tick
snapshot keyed by workflow name, and write them back before doing anything else. Report the correction;
a silent fix leaves peers reading the wrong note.

## Second trap: the CSV export is not the sheet

Even with `newline=""`, the export can return fewer records than the tab has rows, and its order is not
promised to match sheet rows. It is fine for a by-name diff against a snapshot
(`{workflow: {assignee, status2, verdict, note}}`); it is not a coordinate system.

## Snapshot shape that makes the delta check cheap

Keep `scratch/sheet_snapshot.json` as `{workflow_name: {assignee, status2, verdict, note}}`. Diff by key,
not by position, and report only name-level changes (rows changed in G/H/R, newly DONE, or regressed).
