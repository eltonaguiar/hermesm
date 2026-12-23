# Syncing verdicts into the tracking spreadsheet

The tracker is a Google Sheet read/written through the googledrive connector. Reading is free; writing is per-cell.

## Read it as CSV, not through the API

A link-shared sheet exports to CSV without auth and gives you the exact grid, including the row numbers you are about
to write to:

    https://docs.google.com/spreadsheets/d/<id>/export?format=csv&gid=<gid>

Parse with `csv.reader`, build `{workflow_name: (row_number, row)}` where `row_number = index + 2` (header is row 1),
and treat that dict as the only source of truth for cell addresses.

## Row numbers DRIFT — always re-export immediately before writing

Two exports of the same tab minutes apart disagreed by a row. A plan built from a stale export silently writes verdicts
onto the wrong workflows, and the write succeeds, so nothing announces the error. Re-fetch the CSV at the start of the
writing step, rebuild the dict, and ideally spot-check one known row (a workflow whose current value you already know)
before the first write.

## Writing

- **One cell or one contiguous range per call.** Non-contiguous rows cannot be written in a single request, and writing
  a wide range to reach a far column (`E:R`) wipes every column in between — the tracker mixes verdicts (E), agent
  attribution (G), status (H) and evidence notes (Q, R).
- **Batch at most 10 calls per `tool_call`.** More is rejected outright (`too many calls: 11 > max 10`).
- **`RAW` for text verdicts and notes.** `USER_ENTERED` would let a leading `#` or a date-like note be interpreted.
- **Never overwrite another seat's attribution.** If the agent column names a different seat, leave it and put your
  attribution in the evidence note instead. Only fill a blank attribution.

## Verify by re-export, not by the write response

`updatedCells: 1` only says the request was accepted. Re-export the CSV and assert, for every planned row, that the
cell now holds the intended value — count the passes (`23/23 rows`) and quote it. If a row fails, re-fetch first: a
mismatch is usually drift, not a rejected write.

## Where the verdict actually lives

The sheet is a mirror. The claim/review files in the corpus repo are the evidence of record; the sheet row is a pointer
plus a human-readable note. Write the run id into the note so a reader can re-derive the verdict, and keep the note
under ~60 chars only when the verdict itself is self-evident — a note that merely restates the run conclusion
("recent runs success") is what makes a sheet look complete while nothing has been reviewed.
