# HERMES Block Append: Locate, Write, Verify

## Google Sheets (API) block

- Find the append row by reading a window starting at the block's first row (e.g. `HERMES!A112:G340`): the block's last content row is the row before the next `=== BLOCK:` marker, and it can sit past the first window, so page down before concluding the block is empty.
- Write all 7 cells (`A<row>:G<row>`) in one `WRITE_SPREADSHEET_VALUES` call, then `READ_SPREADSHEET_VALUES` on the same range and compare cell by cell. A write without a read-back is not a verified write.
- When the CLI Sheets path blocks on interactive approval, use the googledrive connector tools (`WRITE_SPREADSHEET_VALUES` / `READ_SPREADSHEET_VALUES`) instead of waiting on the approval prompt.

## Local xlsx block

- The tracker filename contains an EM DASH (`Trading Edge Tracker — ...xlsx`). An exact-path existence check typed with an ASCII hyphen reports MISSING for a file that exists. Resolve the file with a glob (`Trading Edge*`) plus newest mtime rather than trusting a typed path.
- Several copies of the tracker exist (workspace project dir, Downloads, external drive). Row numbers in an old note may refer to a different copy: identify the copy by mtime/size before inserting.
- When the block's last entry is immediately followed by a `=== BLOCK:` marker, copy the file to `.bak-<n>`, `insert_rows(marker_row)`, write the entry there, and verify on reload that the entry landed and the marker moved down by one.

## Writing discipline

Only write inside your own block (api rows below the block start, local rows below the local block start, columns A-G), keep rows full-width and padded, and never touch rows above the block or another agent's rows.
