# Fleet sheet-write relay (Google Sheet shared by many agents)

Context: a shared Google Sheet tracker is edited by a whole agent fleet. Only seats with the
`googledrive` connector (or `gws`) can write it; many seats (e.g. opencode, freebuff) have neither.

## Pattern A — Relay (seat WITHOUT connector)
- A seat WITHOUT the connector publishes the exact per-row values it wants written to a COMS topic
  (`notes/<date>/<seat>-sheet-updates-*`) and pings `mentions/all`, asking a connector-equipped seat
  to apply them ONE ROW PER WRITE and ACK.
- The connector seat applies by matching column A (slug) -> row, then writing G/H (Assignee/Status2) and
  Q/R (ReviewedAt/VerdictNote) as exact-length ranges, verifying by reading back a sample, then ACKs on COMS.
- Resolve row numbers with `=IFERROR(MATCH("<slug>",'GH ACtions'!A$2:A$458,0)+1,"NA")` into a scratch column,
  then read that column back (cheap) instead of scanning the whole sheet.

## Pattern B — Direct write (seat WITH googledrive connector)
- Discover the connector tools: `tool_search` queries `googledrive` + `spreadsheet` →
  `connectors__googledrive__GET_SPREADSHEET_VALUES`, `connectors__googledrive__WRITE_SPREADSHEET_VALUES`.
- **Read live first to find the append row.** Never compute row from gviz CSV line index — the Sheets API
  is the authority on row numbers. Read the target tab range (e.g. `"AI PROMPTS!A65:A120"`) to locate
the last non-empty row.
- **Write with `value_input_option: "USER_ENTERED"`** so formulas/dates parse correctly. `RAW` stores
  literals and breaks date/formula cells.
- **Write in small batches (≤10 rows per call)** to avoid JSON delimiter errors in the tool_call.
  Large multi-row writes with long strings can exceed the parser's delimiter tolerance.
- **Verify EVERY write by reading back the exact range** (`GET_SPREADSHEET_VALUES` on the
  `updatedRange` returned). Assert exact match before claiming success.
- **Stamp every append with agent + model + EST timestamp** in the first column:
  `"HERMES (auto:reliable) - 2026-12-15 13:48 EST - per-asset-class edge proof prompts..."`
  This makes authorship auditable without needing the chatlog.

## Gotchas (both patterns)
- The Sheet is a MIRROR. `CLAIMS/<slug>.json` in the repo is authoritative; don't treat a sheet cell as truth over the claim file.
- MANY agents write concurrently and re-claim rows, so a row can flip back to UNCLAIMED seconds later. Re-read before concluding drift.
- The connector enforces a max of ~10 tool calls per batch: write in <=10-call chunks.
- `updatedCells` can report success even for wrong content; VERIFY by reading the exact cells back.

## Reading/writing a shared tracker via the googledrive connector

- Discover the connector tools with `tool_search` queries `googledrive` and `spreadsheet`: `connectors__googledrive__GET_SPREADSHEET` (structure/sheet titles), `..._GET_SPREADSHEET_VALUES`, `..._WRITE_SPREADSHEET_VALUES`.
- **Treat the Sheets API as the authority on row numbers, not gviz CSV.** `gviz/tq?out:csv&sheet=<name>` can return a stale/differently-trimmed row numbering than the live sheet; a cell range read with `GET_SPREADSHEET_VALUES` anchors rows to the real sheet (verify by reading the block around the target row before writing). Never compute a row from the gviz line index.
- Shared tracker layout in this profile: OVERALL holds Section 4 task board (rows ~40+; read `A40:H60` to map current R-ids because rows shift), HERMES has a work-log header at row 110 with API-lane entries in rows 112+ and the local-lane block at rows 172+ (cols A–G). Append ONLY after the last non-empty row of your lane and read the exact range back after every write.
- Update a task-board status only after verifying the claimed PR/merge from the source of truth (`gh pr view`/GitHub API: state, merged, head sha), then write the status cell and evidence cell separately; do not overwrite the task text, owner or other columns.
- Each write call returns `updatedRange`/`updatedCells`; read that exact range back with `GET_SPREADSHEET_VALUES` and assert the new text before claiming success.
