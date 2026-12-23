---
name: google-workspace
description: "Gmail, Calendar, Drive, Docs, Sheets via gws CLI or Python."
version: 1.2.0
author: Nous Research
license: MIT
platforms: [linux, macos, windows]
required_credential_files:
  - path: google_token.json
    description: Google OAuth2 token (created by setup script)
  - path: google_client_secret.json
    description: Google OAuth2 client credentials (downloaded from Google Cloud Console)
metadata:
  hermes:
    tags: [Google, Gmail, Calendar, Drive, Sheets, Docs, Contacts, Email, OAuth]
    homepage: https://github.com/NousResearch/hermes-agent
    related_skills: [himalaya]
---

# Google Workspace

Gmail, Calendar, Drive, Contacts, Sheets, and Docs — through Hermes-managed OAuth and a thin CLI wrapper. When `gws` is installed, the skill uses it as the execution backend for broader Google Workspace coverage; otherwise it falls back to the bundled Python client implementation.

## References

- `references/gmail-search-syntax.md` — Gmail search operators (is:unread, from:, newer_than:, etc.)
- `references/daily-brief.md` — daily/morning brief procedure: schedule + conflicts + meeting prep + urgent mail from Gmail and Calendar. Load it when the user asks for a morning brief, meeting preparation, or "what's on my calendar and what email needs attention."
- `references/sheet-backups.md` — backing up a shared tracker: dated private copy via `COPY_FILE_ADVANCED` + hidden duplicate tab inside the workbook (Sheets UI), with the "can't hide the last visible sheet" / "rename before hiding" / verification via `properties.hidden` rules. Also: recovering a tab another writer pasted over (dump a base JSON after each write; restore, relocate, verify).

## Scripts

- `scripts/setup.py` — OAuth2 setup (run once to authorize)
- `scripts/google_api.py` — compatibility wrapper CLI. It prefers `gws` for operations when available, while preserving Hermes' existing JSON output contract.
- `scripts/sheets_bulk_write.py` — bulk Sheets write through the hosted connector gateway (hundreds of rows without inlining JSON; clears the grid and verifies cell-for-cell). See "Large payloads" below.

## First-Time Setup

The setup is fully non-interactive — you drive it step by step so it works
on CLI, Telegram, Discord, or any platform.

Run the setup script with Python from the Hermes environment, not an unrelated
system Python. `--install-deps` syncs Hermes' declared Google extra through PM;
after syncing, restart Hermes and rerun the OAuth command. If Hermes is not
importable, use `hermes setup` first rather than installing packages with pip.

Define a shorthand first:

```bash
GSETUP="python ${HERMES_HOME:-$HOME/.hermes}/skills/productivity/google-workspace/scripts/setup.py"
```

### Step 0: Check if already set up

```bash
$GSETUP --check
```

If it prints `AUTHENTICATED`, skip to Usage — setup is already done.

### Step 1: Triage — ask the user what they need

Before starting OAuth setup, ask the user TWO questions:

**Question 1: "What Google services do you need? Just email, or also
Calendar/Drive/Sheets/Docs?"**

- **Email only** → They don't need this skill at all. Use the `himalaya` skill
  instead — it works with a Gmail App Password (Settings → Security → App
  Passwords) and takes 2 minutes to set up. No Google Cloud project needed.
  Load the himalaya skill and follow its setup instructions.

- **Email + Calendar** → Continue with this skill, but use
  `--services email,calendar` during auth so the consent screen only asks for
  the scopes they actually need.

- **Calendar/Drive/Sheets/Docs only** → Continue with this skill and use a
  narrower `--services` set like `calendar,drive,sheets,docs`.

- **Full Workspace access** → Continue with this skill and use the default
  `all` service set.

**Question 2: "Does your Google account use Advanced Protection (hardware
security keys required to sign in)? If you're not sure, you probably don't
— it's something you would have explicitly enrolled in."**

- **No / Not sure** → Normal setup. Continue below.
- **Yes** → Their Workspace admin must add the OAuth client ID to the org's
  allowed apps list before Step 4 will work. Let them know upfront.

### Step 2: Create OAuth credentials (one-time, ~5 minutes)

Tell the user:

> You need a Google Cloud OAuth client. This is a one-time setup:
>
> 1. Create or select a project:
>    https://console.cloud.google.com/projectselector2/home/dashboard
> 2. Enable the required APIs from the API Library:
>    https://console.cloud.google.com/apis/library
>    Enable: Gmail API, Google Calendar API, Google Drive API,
>    Google Sheets API, Google Docs API, People API
> 3. Create the OAuth client here:
>    https://console.cloud.google.com/apis/credentials
>    Credentials → Create Credentials → OAuth 2.0 Client ID
> 4. Application type: "Desktop app" → Create
> 5. If the app is still in Testing, add the user's Google account as a test user here:
>    https://console.cloud.google.com/auth/audience
>    Audience → Test users → Add users
> 6. Download the JSON file and tell me the file path
>
> Important Hermes CLI note: if the file path starts with `/`, do NOT send only the bare path as its own message in the CLI, because it can be mistaken for a slash command. Send it in a sentence instead, like:
> `The JSON file path is: ~/Downloads/client_secret_....json`

Once they provide the path:

```bash
$GSETUP --client-secret /path/to/client_secret.json
```

If they paste the raw client ID / client secret values instead of a file path,
write a valid Desktop OAuth JSON file for them yourself, save it somewhere
explicit (for example `~/Downloads/hermes-google-client-secret.json`), then run
`--client-secret` against that file.

### Step 3: Get authorization URL

Use the service set chosen in Step 1. Examples:

```bash
$GSETUP --auth-url --services email,calendar --format json
$GSETUP --auth-url --services calendar,drive,sheets,docs --format json
$GSETUP --auth-url --services all --format json
```

This returns JSON with an `auth_url` field and also saves the exact URL to
`~/.hermes/google_oauth_last_url.txt`.

Agent rules for this step:
- Extract the `auth_url` field and send that exact URL to the user as a single line.
- Tell the user that the browser will likely fail on `http://localhost:1` after approval, and that this is expected.
- Tell them to copy the ENTIRE redirected URL from the browser address bar.
- If the user gets `Error 403: access_denied`, send them directly to `https://console.cloud.google.com/auth/audience` to add themselves as a test user.

### Step 4: Exchange the code

The user will paste back either a URL like `http://localhost:1/?code=4/0A...&scope=...`
or just the code string. Either works. The `--auth-url` step stores a temporary
pending OAuth session locally so `--auth-code` can complete the PKCE exchange
later, even on headless systems:

```bash
$GSETUP --auth-code "THE_URL_OR_CODE_THE_USER_PASTED" --format json
```

If `--auth-code` fails because the code expired, was already used, or came from
an older browser tab, it now returns a fresh `fresh_auth_url`. In that case,
immediately send the new URL to the user and have them retry with the newest
browser redirect only.

### Step 5: Verify

```bash
$GSETUP --check
```

Should print `AUTHENTICATED`. Setup is complete — token refreshes automatically from now on.

### Notes

- Token is stored at `~/.hermes/google_token.json` and auto-refreshes.
- Pending OAuth session state/verifier are stored temporarily at `~/.hermes/google_oauth_pending.json` until exchange completes.
- If `gws` is installed, `google_api.py` points it at the same `~/.hermes/google_token.json` credentials file. Users do not need to run a separate `gws auth login` flow.
- To revoke: `$GSETUP --revoke`

## Hosted-connector route (no OAuth setup needed) — Sheets bulk writes

For Google Sheets (and Docs/Drive) you can skip the entire OAuth setup above when the Hermes hosted connector is available. Connect once, then use the connector tools:

```bash
# 1. Connect (one-time): manage_connections {action: connect, connectors: ["googledrive"]}
# 2. Search for the connector tools:
#    connectors__googledrive__GET_SPREADSHEET (read structure/grid)
- `connectors__googledrive__UPDATE_SPREADSHEET_VALUES` (write one range)
- `connectors__googledocs__CREATE_DOCUMENT_MARKDOWN` / `connectors__googledocs__UPDATE_DOCUMENT_MARKDOWN` (Docs via the same gateway — no OAuth)
```

`CREATE_DOCUMENT_MARKDOWN` takes `title` + `markdown_text` and returns `documentId`, `display_url` and
`tab_ids`; it renders headings, tables, lists and inline code properly, so it is the cheapest durable
report artifact when the deliverable is "the owner should read this" rather than "the owner should parse a
cell". `UPDATE_DOCUMENT_MARKDOWN` replaces a tab's body and needs `id` (+ `markdown`).

**Creating a new spreadsheet from the connector:** the googledrive connector has a create tool that `tool_search`
does not surface — call it directly via `tool_call`:

```
connectors__googledrive__CREATE_FILE
{name: "Trading Edge Tracker", mimeType: "application/vnd.google-apps.spreadsheet", description: "..."}
```

→ returns `id` and `display_url`. The new file opens with a single default tab `Sheet1` (1000 rows × 26 cols), and
**no connector tool adds or renames tabs** (`GOOGLEDOCS_CREATE_TAB` is for Docs only). Two options: build a
multi-table tracker as titled sections inside `Sheet1` (title row, section header, column header, data rows, blank
separator) and write the whole block in one range; or add tabs through the Sheets UI in BrowserOS neo — click the
`Add Sheet` button, then right-click the new tab → `Rename` (the snapshot then shows a textbox ref; `act` fill +
Enter) — exact steps and pitfalls in `references/sheet-backups.md`. Files created by the googledocs connector are
visible to the googledrive connector (`FIND_FILE` finds them): same Google account.

**A formula cell needs `value_input_option: USER_ENTERED`, not `RAW`.** RAW stores the text literally, so
`=HYPERLINK("…";"label")` lands as a visible formula string instead of a link. Write it USER_ENTERED, then
read the range back and require BOTH `formattedValue` (the label) and a non-null `hyperlink` — that pair is
the only proof the formula evaluated rather than being stored. USER_ENTERED also coerces numeric-looking strings
(`"0.080"` reads back as `0.08`) — a string cell-for-cell compare against the source rows then reports false diffs;
verify with a float-tolerant compare, or use RAW when the exact string matters.

`UPDATE_SPREADSHEET_VALUES` takes `spreadsheet_id`, `range` (A1 notation, e.g. `'GH ACtions'!A1:O151`), `value_input_option` (`RAW` or `USER_ENTERED`), and `values` (list of rows). Read a spreadsheet with `GET_SPREADSHEET` + `fields=spreadsheetId,sheets(properties(sheetId,title),data(rowData(values(formattedValue))))` and `ranges` to inspect before writing.

**"Anyone with the link can edit" is NOT an agent write path.** Link sharing still requires a signed-in Google account to edit, so a share URL handed to the agent grants nothing — it can read the public export and nothing more. Settle the write channel before promising an update: `manage_connections action=status` showing `googledrive` with `connected: true` is the green light; otherwise say plainly that the sheet is read-only from this host and name what access is missing. Do not "try the URL in a browser" as a workaround.

**A `404 File not found` is an IDENTITY mismatch, not a permissions setting — fix it with a reconnect, not with sharing.** When `READ_SPREADSHEET_VALUES` returns `404 Requested entity was not found` (and `CREATE_PERMISSION` returns `404 File not found` for the same id, and `FIND_FILE` shows only unrelated files), the connector's Google account cannot see the file at all; its Drive scope is likely `drive.file`, which sees only files the app created or the user picked. Changing the sheet to "Anyone with the link — Editor" will NOT fix it, and neither will opening it in a browser (that only proves someone else's session can edit). The fix is to re-point the connector at the owning account:

```
manage_connections {action: "reconnect", connectors: [{name: "googledrive"}], force: true}
```

That surfaces an authorisation the user approves once; afterwards read and write both work and `updatedCells` becomes meaningful. Verify with a one-range read before writing anything. Same trap in reverse: a *browser* signed into the owner account can edit the sheet while every API path 403/404s — the two identities are independent, so "I can see it in Chrome" is not evidence the connector can write.

**Read any link-shared sheet with no auth via the CSV export, and use it to answer questions about the sheet and to verify writes:**

```
https://docs.google.com/spreadsheets/d/<SPREADSHEET_ID>/export?format=csv&gid=<GID>
```

**Read any tab by NAME with the sibling gviz endpoint — no gid, no `GET_SPREADSHEET` call first:**

```
https://docs.google.com/spreadsheets/d/<SPREADSHEET_ID>/gviz/tq?tqx=out:csv&sheet=<TAB NAME url-encoded>
```

`sheet=` takes the tab title verbatim (spaces as `%20`), works for every visible tab of a link-readable workbook, and is the cheapest way to review a many-tab tracker (pull each agent's tab independently).** Discover the tab names without a connector call: GET `https://docs.google.com/spreadsheets/d/<ID>/htmlview` and regex `items\.push\(\{name: "(.*?)", pageUrl: "(.*?)", gid: "(\d+)"` — it lists every tab plus its gid. An unknown `sheet=` name does NOT error; gviz silently falls back to the default (first) tab, so a wrong guess returns the SAME CSV for every guess. Compare first-cell lengths across guesses to spot the fallback, or use the htmlview list. Two caveats: gviz is READ-ONLY (writing still needs the connector or the browser paste path below), and it trims leading blank rows — its CSV row numbers do NOT always match sheet row numbers (measured off by two on a tab with blank top rows). **Third: cells containing embedded newlines misparse the CSV grid (rows merge, row counts shift) — for exact grid layout use the connector `GET_SPREADSHEET_VALUES` instead; gviz is for quick scans only.** Use its values, not its indices; confirm any row position with the connector or `export?format=csv&gid=`.

The `gid` in the share URL IS the tab's `sheetId` (`GET_SPREADSHEET` → `sheets[].properties.sheetId`), so `#gid=1120153637` addresses that exact tab. No OAuth, no connector: a 457-row tab comes back as ~100 KB of CSV, which makes this the cheapest way to answer "which column tracks X" and it gives row NUMBERS for free (`csv` row index `i` is sheet row `i+1`). After a write, re-export and assert the cells — the write response's `updatedCells` only proves the request landed, and an export taken before the write keeps showing the old state and reads as "the write failed". Two gotchas: `ranges` must hold at least one entry (an empty list errors `List should have at least 1 item`), and the `fields` FieldMask parentheses must balance exactly — one missing or extra `)` fails with `Cannot find matching ')' for all '('`.

**`Unable to parse range: <Tab>!A1` on a tab that worked earlier means the tab was RENAMED, not that the range is malformed.** Shared trackers get restructured between turns (a `Sheet1` becoming `OVERALL`); the host still resolves unqualified ranges to the tab at position 0, and the GET response's `range` field prints the CURRENT tab name (`OVERALL!A19:J20`) — read one unqualified range such as `A1:J5` and take the prefix before `!` as the live title, then write with that name. Do not keep retrying `Sheet1!` or trying quoted `'Sheet1'!` spellings, and do not assume row numbers held: a renamed tab is usually also a re-laid-out tab, so re-read the section header before any row-anchored write.

**An `HTTP Error 401: Unauthorized` on the CSV export means the file is not link-readable — switch to the connected connector, do not chase sharing.** When `manage_connections action=status` shows `googledrive` connected, read the sheet with `tool_call connectors__googledrive__GET_SPREADSHEET_VALUES` (bounded ranges like `A1:F40`, then a narrower range to confirm row numbers) and write with `connectors__googledrive__UPDATE_SPREADSHEET_VALUES` in narrow ranges. Verify by reading the exact range back — never trust `updatedCells` alone, and never assume a public export exists for a sheet the user gave you a link to.

**Cap the batch at 10 connector calls per invocation.** A `tool_call` carrying more than ten connector calls is rejected wholesale — `too many calls: 21 > max 10` — and NONE of them run, so 10 is the planning unit for a sweep: chunk row updates in tens and expect `success_count: 10` as the normal shape for a full batch. **`updatedCells`/`updatedRows` is not verification.** The response echoes the range it accepted, not the content it stored: a write of a generated index matrix, a shifted block, or a wrong-width row returns the expected count and is still wrong. Read the exact range back after any write whose correctness matters, and read the LIVE sheet — never a CSV export taken before the write, which will keep showing the old state and read as "the write failed".

**Single-row appends are the most reliable write pattern.** A 25-row append to the AI PROMPTS tab (single column) succeeded as 25 separate `tool_call` calls (one row each), while a single call with 20 rows failed with JSON parse error. Keep payloads ≤10 rows; for single-column tabs, one-row-per-call is simplest and never hits the batch limit.

**Never round-trip a header row you read through gviz/CSV.** gviz and the CSV export render computed values, and a header cell can itself be a formula that concatenates the column's data below it (a label joined with every value, e.g. `AGENT NAME hermes hermes`). Copying that rendered text into a bulk write replaces the formula with its flattened output. Before any block write that includes row 1, read `A1:<lastcol>1` through the connector with `value_render_option: FORMULA`. If a cell is a formula, start the write at row 2, or restore plain labels only after telling the user what was flattened. The same trap applies when you build a TSV header from `tqx=out:csv` — read headers from a formula-aware source, never from the CSV render.

**Before appending to an assigned block, READ the live block — it may have been cleared or pasted over.** A row-anchored assignment ("write only rows 112+, cols A-G") assumes the block header at rows 110-111 is still on the sheet; another writer or a tab restore can leave those rows empty (gviz/connector return nothing past the last non-empty row). Check the assigned range first; if the header is gone, rewrite the block header (row 110 title, row 111 column labels) in the SAME narrow range write as your data rows, keep cols to the assigned width, and state in the reply that you restored the header. Never assume an earlier session's rows still exist — read back the whole block and report what you actually found and wrote.

### Large payloads: run the gateway client from a script, never inline the data

Connector tool arguments are inlined JSON. Pasting 400+ rows (~100KB) into a `tool_call` argument costs tens of thousands of output tokens and — measured, repeatedly — the copy silently corrupts: a duplicated row shifts every row after it and the write dies on `tried writing to row [N+1]` (or, worse, succeeds in the wrong shape). Do not hand-transcribe bulk data, and do not chunk it through repeated `tool_call`s.

Instead drive the same gateway from Python with `scripts/sheets_bulk_write.py` (run it with the Hermes venv python, e.g. `.../installs/*/environments/*/venv/Scripts/python.exe`). It reads the file itself, builds the matrix, writes, and verifies:

```bash
PY="$HERMES_HOME"/installs/*/environments/*/venv/Scripts/python.exe   # pick the live one
"$PY" "$HERMES_HOME/skills/productivity/google-workspace/scripts/sheets_bulk_write.py" \
  --spreadsheet 19W1UY... --sheet "GH ACtions" --tsv C:/path/data.tsv --clear-to-row 1000
```

Why it works: `tools.connectors.gateway.client.ConnectorClient` is on `sys.path` once you add the editable install workspace (resolve it from `site-packages/hermes_agent-*.dist-info/direct_url.json`); `ConnectorClient().execute([PlannedCall(...)])` hits the same `/v1/connectors/execute` route the tools use, with auth taken from the user's portal token automatically. No OAuth and no `google_token.json` needed.

Rules that make this reliable:

1. **Tool ids in the Python gateway client are the FULL vendor-prefixed id in BOTH fields**: `PlannedCall(name="connectors__googledrive__GOOGLEDRIVE_WRITE_SPREADSHEET_VALUES", connector="googledrive", tool="GOOGLEDRIVE_WRITE_SPREADSHEET_VALUES", arguments=...)`. Passing the short tool name (`tool="WRITE_SPREADSHEET_VALUES"`) or a name with a single prefix returns `404 TOOL_NOT_FOUND`. The search-advertised `GOOGLEDRIVE_UPDATE_SPREADSHEET_VALUES` also 404s from the Python client, while the MCP path `tool_call connectors__googledrive__UPDATE_SPREADSHEET_VALUES` works — so for Python use `GOOGLEDRIVE_WRITE_SPREADSHEET_VALUES` / `GOOGLEDRIVE_GET_SPREADSHEET_VALUES` (same args), and for a one-off write use `tool_call` directly. When unsure, call `client.search([{"useCase": "..."}])` (the field is `useCase`, not `query`) — treat its tool list as candidates only and confirm the id on a tiny write (one cell) before a big one.
2. **Clear and write in one call**: pad the payload with all-empty rows up to the sheet's full grid height (e.g. `A1:R1000`) rather than clearing then writing. One `values.update` over the whole range replaces it, so stale rows, interior blank gaps, and rows beyond the new data all disappear atomically — and a partial write can't leave the sheet half-cleared. Verify by reading the whole range back: the API returns only through the last non-empty row, so a 458-row result for `A1:R1000` proves nothing survives below.
3. **Verify cell-for-cell against the source file**, not just the row count. Compare every cell (pad short rows with `""`) and assert no non-blank rows exist below the expected last row. Row count alone hides shifted or duplicated rows.
4. Do not delegate the write to a subagent — it fails this call in the same way it fails the tool form (empty `values`, malformed JSON).
5. **Bounded ranges fail safe — but never hand-count.** A `values.update` whose array is LONGER than its range aborts with `tried writing to row [N+1]` and writes nothing, so a miscounted chunk cannot corrupt adjacent rows; an array SHORTER than the range leaves stale cells below and returns `updatedRows < expected` (detectable — rewrite the full range). This guard makes chunked writes safe but does NOT make hand-transcription reliable: repetitive arrays (dozens of identical `["schedule"]` rows) get miscounted by eye essentially every time. Generate them from a file or loop and pass the parsed list; never retype.
6. **`BATCH_UPDATE_SPREADSHEET_VALUES` is ONE atomic request — a single mismatched range aborts all of it.** An error like `Invalid data[k]: Requested writing within range [...], but tried writing to row [N]` writes NOTHING for the whole batch, so one over-long chunk silently discards the other (correct) ranges too. When several ranges are involved, issue them as SEPARATE `UPDATE_SPREADSHEET_VALUES` calls (each its own printed-verbatim array, each verified by `updatedRows`/`updatedCells`) so a bad chunk only fails itself. There is **no clear-range call** — to blank or reset an entire column you must write a full-length array for that exact range; generate it with a loop (e.g. n copies of the row) and paste the printed JSON verbatim.
7. **Match the value-array WIDTH to the target range — a narrower array silently writes only the leading columns.** If you target a wide range (say `E187:R187`, 14 columns) but pass a 10-element row, the API writes only E..N and leaves O..R untouched; it does NOT error. The response's `updatedRange` echoes exactly what was actually covered (e.g. `updatedRange: '...'!E187:N187`) — always compare that echo against the columns you intended, and re-write the missed tail columns with their own narrow range (`Q187:R187`) rather than assuming the wide range took. For sparse single-cell updates (Assignee, Status2, ReviewedAt), write one narrow range per cell instead of one padded wide row — it removes the alignment risk entirely.

   **A `null` in `values` SKIPS that cell — use it to update 3-4 scattered columns inside one wide row without touching the cells between them.** To set Assignee, Status, ReviewedAt and VerdictNote (columns G, H, Q, R) in one call, target `G19:R19` and send `["seat", "NEEDS_ACTION", null, null, null, null, null, null, null, null, "2026-12-10", "note"]`: the eight nulls leave I..P exactly as they were while the write reports `updatedCells: 4` and echoes the full `updatedRange`. This is safer than four separate narrow writes when the row belongs to other agents, because a mistyped range can only ever hit the four columns you named. Still verify by reading back those cells — `updatedCells` counts the non-null values it accepted, it does not prove they landed in the columns you meant.

   **`UPDATE_SPREADSHEET_VALUES` overwrites in place — it never inserts or shifts rows. To add rows mid-block, rewrite the ENTIRE downstream block starting at the insertion point, shifted down, with every row full-width.** A range write places your array at the range's top-left; it does not push existing rows down. If the sheet has `SECTION 2` at row 17 and you write new rows at 16-17 intending to insert, you overwrite the existing 17 instead of moving it — the old content below stays where it was and the block becomes a merged mess. The correct pattern: read the whole tail from the insertion point to the last row, build the new array (existing rows shifted down by the inserted count, new rows in place, every row padded to the sheet's full column width with `""`), write it over the full range, then verify with a CSV export of that range (`export?format=csv&gid=`) — not just `updatedCells`/`updatedRows`, which echo the accepted range, not the resulting layout.

   **A "blank row" in the values array must be a full-width row of `""`, not `[""]` — a single empty string clears only column A and leaves every other column in that row holding its stale previous content.** `values.update` writes per-cell within the row; cells beyond the row array's length are untouched. So `[""]` on a row that previously held `SECTION 2 ...` in A and data in B-K leaves B-K intact, producing a half-blank row that merges visually with the next block. When you intend to clear or pad a row, send `["", "", "", "", "", "", "", "", "", "", "", ""]` (width = the range's column count). This is the same width-matching rule as above, applied to emptiness: a blank row is not a signal to leave cells alone, it is an explicit full-width wipe.

**Diagnosing a "corrupted" shared sheet:** read one column at a time (`A1:A30`, then the tail) to see where data actually starts and ends. Blank rows between the header and the first data row mean a row SHIFT, not lost data — the missing rows are usually appended at the very bottom (check the tail before assuming they're gone). Compare against a fresh CSV export (File ▸ Download) which shows what is really on the live sheet versus what you believe you wrote. Two extra signatures: a first-column run of ascending integers (`11,12,13…` then `21,22…`) is a generated row/column-counter matrix (an `index = r*10 + c`-style enumeration) written in place of data — a writer bug, not content to preserve. **And check row 1 before writing at all: a header cell holding a seat/agent name instead of a label (e.g. `Assignee` replaced by `hermes-mercury3`) means a previous writer addressed a shifted range and overwrote the header. Restore the label, then re-read the header row back; do not write data rows until the header is correct, because every column-letter assumption downstream of it depends on that row.** And when the data is merely SHIFTED (rows harmless, just displaced to the bottom), the fix is surgical: copy the appended tail rows back to the top rows they belong in (full width), then blank the tail — do not re-derive and rewrite the entire grid.

**Reconcile against the authoritative source before declaring a tracker sheet "missing" rows.** To check whether a fleet/tracker sheet has all expected rows, fetch the authoritative slug list (corpus `WORKFLOWS/` dirs, or the assignment CSV) and diff it against the sheet's first column — report the exact `missing` and `extra` sets. Append only the missing rows, mapped into the sheet's column order (the source and the sheet rarely share column order — write a column mapper, don't hand-paste). Verify the write with a FRESH read of the range right after writing (read the tail), never against a cached/spilled read taken before the write — a stale snapshot keeps showing the rows as "missing" after they have landed.

**Sheets filters match the whole cell, not substrings.** A `filter by value` on a column restricts to the exact cell string, so a cell like `schedule,workflow_dispatch` cannot be isolated by ticking "schedule", and single-token neighbors (`workflow_call`) seem to "leak" through when the filter ran as text-contains or over a range that doesn't cover every row. If a column must be filterable by type, store exactly ONE canonical token per cell (e.g. `schedule` / `workflow_dispatch` / `workflow_call` / `pull_request` / `push` / `workflow_run`), normalizing the multi-value source on load; keep the full list in a separate column or the source file.

### Reading a large sheet WITHOUT pulling hundreds of cells into context

Do not `GET` a 450-row range and eyeball it — count by eye is unreliable and floods context. Let the
sheet's own engine compute into a single scratch cell (an unused column like `Z`), read that one cell,
then blank it:

- **Filtered list as one string** (e.g. scheduled & unclaimed items) — constrain to the head so output stays small:
  `=TEXTJOIN("|",TRUE,ARRAY_CONSTRAIN(ARRAYFORMULA(FILTER(ROW(A$2:A$458)&":"&A$2:A$458,(B$2:B$458="scheduled")*(H$2:H$458="UNCLAIMED"))),14,1))`
  → the cell holds `row:slug|row:slug|…`. `ARRAY_CONSTRAIN(...,N,1)` caps it to N so you read 14 not 300.
- **Exact tallies** (counts, distributions) — `=COUNTIF(...)` / `=COUNTIFS(...)` in scratch cells (e.g. `Z1:Z8`), `GET` them, then blank them. This is how you get an exact "how many UNCLAIMED" or per-agent cross-tab without reading the whole column.
- **Resolve a row by key** without reading column A: `=MATCH("slug",A$2:A$458,0)+1` gives its sheet row.
- **Always blank the scratch cells after reading** (write `""` to that exact range) so a later reader doesn't mistake a formula/leftover for data.

A TSV paste into the grid through BrowserOS neo WORKS only when the anchor cell is selected first via the Name box: fill the Name box textbox (the one right after `generic "Name box (Ctrl + J)"`) with the cell (e.g. `N16`), press Enter, `evaluate_in_page` `await navigator.clipboard.writeText(<TSV>)`, then `act kind="press" key="Control+v"` — Sheets fills the range from that anchor exactly (verified: 2×2 probes landed on the requested cells and were read back). An unanchored paste (selecting text on a `file://` page then Ctrl+V) lands offset: whole rows jammed into column A with the next row's fields spilling into B..R. If a paste does go in wrong, Ctrl+Z undoes it; confirm the restore by reading the range back. Switching tabs: use the gid URL (`?gid=<sheetId>#gid=<sheetId>`); clicking a tab only works through neo's fresh-snapshot `act click`, and `Control+Page_Down` via neo did not switch. Helper: `C:\Users\zerou\neo_sheet.py --gid <gid> --cell <A1> --tsv <file|-> [--page <id>]`. A JS-synthesised `ClipboardEvent('paste')` (dispatching a paste event at the grid or a cell) is ignored by Sheets and saves nothing — only the real clipboard write + a real `Control+v` key event fills the range.

Pitfall: the **pull-request list API does not return a `merged` field** (it's `null`); use `merged_at != null` to detect merged PRs. Parse the raw array with `json.loads`, not per-line splitting (line-splitting a JSON array mangles nested objects). Large listings (branches, PRs) are capped at `per_page=100` — loop `page=1,2,...` until a page returns fewer than 100 rows, or you silently miss everything past row 100.

## Usage

All commands go through the API script. Set `GAPI` as a shorthand:

```bash
GAPI="python ${HERMES_HOME:-$HOME/.hermes}/skills/productivity/google-workspace/scripts/google_api.py"
```

### Gmail

```bash
# Search (returns JSON array with id, from, subject, date, snippet)
$GAPI gmail search "is:unread" --max 10
$GAPI gmail search "from:boss@company.com newer_than:1d"
$GAPI gmail search "has:attachment filename:pdf newer_than:7d"

# Read full message (returns JSON with body text)
$GAPI gmail get MESSAGE_ID

# Send
$GAPI gmail send --to user@example.com --subject "Hello" --body "Message text"
$GAPI gmail send --to user@example.com --subject "Report" --body "<h1>Q4</h1><p>Details...</p>" --html
$GAPI gmail send --to user@example.com --subject "Hello" --from '"Research Agent" <user@example.com>' --body "Message text"

# Reply (automatically threads and sets In-Reply-To)
$GAPI gmail reply MESSAGE_ID --body "Thanks, that works for me."
$GAPI gmail reply MESSAGE_ID --from '"Support Bot" <user@example.com>' --body "Thanks"

# Labels
$GAPI gmail labels
$GAPI gmail modify MESSAGE_ID --add-labels LABEL_ID
$GAPI gmail modify MESSAGE_ID --remove-labels UNREAD
```

### Calendar

```bash
# List events (defaults to next 7 days)
$GAPI calendar list
$GAPI calendar list --start 2026-03-01T00:00:00Z --end 2026-03-07T23:59:59Z

# Create event (ISO 8601 with timezone required)
$GAPI calendar create --summary "Team Standup" --start 2026-03-01T10:00:00-06:00 --end 2026-03-01T10:30:00-06:00
$GAPI calendar create --summary "Lunch" --start 2026-03-01T12:00:00Z --end 2026-03-01T13:00:00Z --location "Cafe"
$GAPI calendar create --summary "Review" --start 2026-03-01T14:00:00Z --end 2026-03-01T15:00:00Z --attendees "alice@co.com,bob@co.com"

# Delete event
$GAPI calendar delete EVENT_ID
```

### Drive

```bash
# Search existing files
$GAPI drive search "quarterly report" --max 10
$GAPI drive search "mimeType='application/pdf'" --raw-query --max 5

# Get metadata for a single file
$GAPI drive get FILE_ID

# Upload a local file (auto-detects MIME type)
$GAPI drive upload /path/to/report.pdf
$GAPI drive upload /path/to/image.png --name "Logo.png" --parent FOLDER_ID

# Download (binary files download as-is; Google-native files export to a
# sensible default — Docs→pdf, Sheets→csv, Slides→pdf, Drawings→png)
$GAPI drive download FILE_ID
$GAPI drive download DOC_ID --output ~/doc.pdf
$GAPI drive download DOC_ID --export-mime text/plain --output ~/doc.txt

# Create a folder
$GAPI drive create-folder "Reports"
$GAPI drive create-folder "Q4" --parent FOLDER_ID

# Share
$GAPI drive share FILE_ID --email alice@example.com --role reader
$GAPI drive share FILE_ID --email alice@example.com --role writer --notify
$GAPI drive share FILE_ID --type anyone --role reader        # anyone with link
$GAPI drive share FILE_ID --type domain --domain example.com --role reader

# Delete — defaults to trash (reversible). Use --permanent to skip the trash.
$GAPI drive delete FILE_ID
$GAPI drive delete FILE_ID --permanent
```

### Contacts

```bash
$GAPI contacts list --max 20
```

### Sheets

```bash
# Create a new spreadsheet
$GAPI sheets create --title "Q4 Budget"
$GAPI sheets create --title "Inventory" --sheet-name "Stock"

# Read
$GAPI sheets get SHEET_ID "Sheet1!A1:D10"

# Write
$GAPI sheets update SHEET_ID "Sheet1!A1:B2" --values '[["Name","Score"],["Alice","95"]]'

# Append rows
$GAPI sheets append SHEET_ID "Sheet1!A:C" --values '[["new","row","data"]]'
```

### Docs

```bash
# Read (a tabbed Doc returns a "tabs" array; single-tab and legacy Docs also return "body")
$GAPI docs get DOC_ID
$GAPI docs get DOC_ID --tab TAB_ID     # read one tab of a tabbed Doc

# Create a new Doc (optionally seeded with body text)
$GAPI docs create --title "Meeting Notes"
$GAPI docs create --title "Draft" --body "First paragraph..."

# Append text to the end of an existing Doc
$GAPI docs append DOC_ID --text "Additional content to append"
$GAPI docs append DOC_ID --tab TAB_ID --text "..."   # --tab required when the Doc has multiple tabs
```

## Output Format

All commands return JSON. Parse with `jq` or read directly. Key fields:

- **Gmail search**: `[{id, threadId, from, to, subject, date, snippet, labels}]`
- **Gmail get**: `{id, threadId, from, to, subject, date, labels, body}`
- **Gmail send/reply**: `{status: "sent", id, threadId}`
- **Calendar list**: `[{id, summary, start, end, location, description, htmlLink}]`
- **Calendar create**: `{status: "created", id, summary, htmlLink}`
- **Drive search**: `[{id, name, mimeType, modifiedTime, webViewLink}]`
- **Drive get**: `{id, name, mimeType, modifiedTime, size, webViewLink, parents, owners}`
- **Drive upload**: `{status: "uploaded", id, name, mimeType, webViewLink}`
- **Drive download**: `{status: "downloaded", id, name, path, mimeType}`
- **Drive create-folder**: `{status: "created", id, name, webViewLink}`
- **Drive share**: `{status: "shared", permissionId, fileId, role, type}`
- **Drive delete**: `{status: "trashed" | "deleted", fileId, permanent}`
- **Contacts list**: `[{name, emails: [...], phones: [...]}]`
- **Sheets get**: `[[cell, cell, ...], ...]`
- **Sheets create**: `{status: "created", spreadsheetId, title, spreadsheetUrl}`
- **Docs create**: `{status: "created", documentId, title, url}`
- **Docs append**: `{status: "appended", documentId, inserted_at, characters}`

## Rules

1. **Never send email, create/delete calendar events, delete Drive files, share files, or modify Docs/Sheets without confirming with the user first.** Show what will be done (recipients, file IDs, content, share role) and ask for approval. For `drive delete`, prefer the default trash (reversible) over `--permanent`.
1b. **Clearing or deleting cells/rows is a destructive modification — confirm first, and never do it to a shared multi-agent tracker on your own judgment.** A tracker/ledger the user maintains across agents (e.g. the fleet GHA review sheet) has meaning in every row. Rows that look like junk — stray numbers in the first columns, shifted/scraped fragments — are usually data another agent wrote or is in the middle of writing, not garbage. If a row looks malformed, read it as "unknown meaning," do not clear it. If you ever do clear cells and the user objects, restore the exact prior values immediately (you have them from your own earlier read) and verify by read-back. An explicit instruction from the user/operator to replace the sheet is the confirmation — that is not your own judgment. Shared trackers often have more than one writer: re-read right before a destructive write, expect cell values that differ from a snapshot taken minutes ago (another agent mid-write), and state in your report which live values your write replaced.
2. **Check auth before first use** — run `setup.py --check`. If it fails, guide the user through setup.
3. **Use the Gmail search syntax reference** for complex queries — load it with `skill_view("google-workspace", file_path="references/gmail-search-syntax.md")`.
4. **Calendar times must include timezone** — always use ISO 8601 with offset (e.g., `2026-03-01T10:00:00-06:00`) or UTC (`Z`).
5. **Respect rate limits** — avoid rapid-fire sequential API calls. Batch reads when possible.

## Troubleshooting

| Problem | Fix |
|---------|-----|
| `NOT_AUTHENTICATED` | Run setup Steps 2-5 above |
| `REFRESH_FAILED` | Token revoked or expired — redo Steps 3-5 |
| `HttpError 403: Insufficient Permission` | Missing API scope — `$GSETUP --revoke` then redo Steps 3-5 |
| `AUTHENTICATED (partial)` or "Token missing scopes" | New write capabilities (Drive write/delete, Docs create/edit) require re-authorization. `$GSETUP --revoke` then redo Steps 3-5 to grant the upgraded scopes. |
| `HttpError 403: Access Not Configured` | API not enabled — user needs to enable it in Google Cloud Console |
| `ModuleNotFoundError` | Run `$GSETUP --install-deps` |
| Advanced Protection blocks auth | Workspace admin must allowlist the OAuth client ID |

## Revoking Access

```bash
$GSETUP --revoke
```
