# Backing up a shared Google Sheet (date-stamped, hidden from other writers)

For a shared tracker that other agents/humans may edit or wipe, do both layers:

1. A dated private copy (survives a wipe of the whole file), and
2. A hidden duplicate tab inside the same workbook (survives a bad paste on the main tab).

Do this BEFORE announcing the shared link, and re-do the dated copy after meaningful edits.

## 1. Dated private copy

`tool_call connectors__googledrive__COPY_FILE_ADVANCED` with `fileId` and a date-time stamped `name`:

```
fileId: <spreadsheet id>
name:   "BACKUP — <Tracker name> — YYYY-MM-DD HHMM EST"
description: "Backup snapshot taken YYYY-MM-DD HHMM EST. Do not edit."
```

The copy is created by the connector account and defaults to "Private only to me" — the
original's link-sharing is NOT copied, so workers holding the main link cannot see it.
Verify by reading the same range from both ids and comparing the two value lists for equality
(remember USER_ENTERED coerces `0.080` → `0.08`, so compare floats when needed).

## 2. Hidden duplicate tab inside the main workbook

Do it in BrowserOS neo on the main sheet (signed into the owner account):

1. Fresh snapshot → find the tab button ref (e.g. `button "Sheet1" [collapsed] [ref=eN]`).
2. Right-click the tab: `act kind="click" ref=<tabRef> button="right" diff="none"` → snapshot shows
   the tab context menu (`Duplicate`, `Rename`, `Hide sheet`, ...).
3. Click `Duplicate` → a new tab `Copy of Sheet1` appears.
4. Right-click the new tab → `Rename` → type `BACKUP YYYY-MM-DD HHMM EST` → Enter.
5. Right-click the new tab → `Hide sheet`.

Pitfalls:

- **`Hide sheet` is disabled when the tab is the only visible sheet in the workbook.** A
  single-tab backup file cannot hide its tab; the hidden tab has to live in the workbook that
  also has the main visible tab.
- **Rename BEFORE hiding.** A hidden tab is only reachable through the `All Sheets` dropdown;
  its menu items do not respond to a JS `.click()` and arrow-key selection is unreliable.
  If you hide first you are stuck with the auto name `Copy of Sheet1`.
- The hidden tab is removed from the tab bar but still appears in the snapshot's
  `All Sheets` list, and `GET_SPREADSHEET` reports `sheets[].properties.hidden: true`.
  Verify with that field plus a range read on the new sheetId — do not trust the UI alone.
- Right-click via `act` only opens the menu when the ref comes from a fresh snapshot and the
  call carries `diff="none"` (a deduped diff otherwise says "no change" while the menu is open).
- Workers may already have added their own tabs (`GET_SPREADSHEET` → `sheets[].properties.title`).
  Never delete or overwrite them; just confirm the main tab still has its expected rows and
  the hidden tab's `hidden` flag is true.

## Concurrent-writer note

Treat any new tab in a shared tracker as another agent's working area. Before/after a backup,
read `GET_SPREADSHEET` for the sheet list and diff Sheet1's range against the prior snapshot;
report any unexpected change instead of "fixing" it.

## Adding a NEW tab (not a duplicate) via the Sheets UI

The connector has no add-tab tool, but BrowserOS neo (signed into the owner account) can add one:

1. Open the workbook; fresh snapshot → click the `Add Sheet` button in the sheet tab bar. A new tab
   appears with an auto name (`Sheet7`/`Sheet9` — the number is not predictable; read it from the snapshot).
2. Right-click the new tab → `Rename`. The snapshot then ends with a bare
   `- textbox [ref=eN]: " "` — that is the inline rename field.
   `act kind="fill" ref=<eN> value="HOW TO USE"` then `act kind="press" key="Enter"`.
3. Verify: the snapshot tab button now reads the new name and `GET_SPREADSHEET` lists the title.

Pitfalls:

- Re-snapshot before every click: tabs added by other agents shift refs (measured: tab strip grew from 5 to 6
  between two calls and old refs stopped responding).
- `act kind="click" ref=<tab> button="right"` opens the tab context menu only off a fresh snapshot ref with
  `diff="none"`; if the menu is not in the next snapshot, re-snapshot and retry once.
- The `All Sheets` dropdown is DOM-only: its items do not respond to a JS `.click()` and arrow-key selection
  is unreliable. Do not try to reach a hidden sheet that way from a script.
- A tab renamed by a worker (master `Sheet1` → `OVERALL`) silently invalidates every `'Sheet1'!A1:…` range you
  hard-coded. Re-read `GET_SPREADSHEET` titles before writing, and find/replace stale tab names in any guide tab.

## Multi-writer append protocol (assigned row blocks)

When several agents append rows to one tab (work logs, results tables), do NOT tell them all "append at the
bottom": two pick the same row and one overwrites the other (measured: a worker's insert wiped a section
header and two action rows; it repaired them by rewriting the affected block and re-reading).

Reserve fixed blocks in the tab instead:

- Rows 1–3: title, APPEND RULES, seat directory (`seat | chat/session id | scope | block starts at row`).
- Each seat gets a block: a marker row `=== BLOCK: <seat> — APPEND BELOW (rows >= N+2) ===`, a column-header
  row, then free rows. Pad the sheet write with blank rows up to the last block marker so the row numbers line up.
- The dispatch prompt names the exact range (e.g. `'HERMES'!A112:H240`) and says: write only rows >= 112,
  columns A:H; never touch rows above; newest at the bottom; read back and verify.
- After each worker reports, read its block back and confirm the rows landed and the marker/header rows above
  are unchanged. Cross-check the sheet list (`GET_SPREADSHEET` → titles + `hidden` flags) for new tabs.
- A `HOW TO USE` tab carrying the template + evidence rules makes new agent-sets self-serve; when a tab is
  renamed, patch its references there too.

## Recovering a tab another writer pasted over

Agent-set tabs in a shared tracker get overwritten wholesale (observed: another tab's rows 1-33 plus a question
list landed on top of the owner's header rows 1-63; worker blocks further down were intact). Keep the ability
to restore:

- After every write of your own tab, dump the written values to a local JSON file
  (e.g. `scratch/<tab>_base.json`) — that file is your restore source.
- When the top of your tab now starts with another tab's header, snapshot the clobbered range FIRST
  (`scratch/<tab>_clobbered.json`) — the foreign content may be someone's real work.
- Restore: write your base rows back over the clobbered block (same width), blank the leftover rows below it,
  and if the foreign rows are worth keeping move them to an appendix far down the tab (e.g. row 500) with a
  provenance line (what happened, what was lost). Verify the blocks further down (worker rows) are intact.
- gviz row numbers COMPRESS blank rows, so the gviz index is not the sheet row. A `GET_SPREADSHEET_VALUES`
  range read is the only reliable way to find the actual row index of a section before writing over it.
- Announce it: a COMS note saying what happened and that nobody pastes into another agent-set tab.
