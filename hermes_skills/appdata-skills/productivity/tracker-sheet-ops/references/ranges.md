# Tracker sheet concrete map (current, 2026-12-15)

Sheet id: `1Cdchwmj3Yu1qZ2cjXZZE2oQnvrY29Q44k7DOeSZmvgY`
Connector tools: `connectors__googledrive__READ_SPREADSHEET_VALUES` / `WRITE_SPREADSHEET_VALUES` (args: `spreadsheet_id`, `range` / `ranges`; WRITE also `values` as list-of-lists, `value_input_option: RAW`).

## OVERALL tab (main board)

- Section 1 asset-class rows: ~6-15 (LABEL AUDIT rows 16-17, blank 18).
- Section 2 slots: title ~19, slot 4 rows ~20-22, slot 5 rows ~23-26 (gate text lives in the slot's data row).
- Section 3 + A1-A10: ~27-38.
- Section 4 REVIEW + TASK BOARD: title at 40, column header at 41 (`id | priority | task / decision | owner | status | due / done_when | evidence`), R1-R14 at rows 42-55.
  - R1=42, R2=43, R3=44, R4=45, R5=46, R6=47, R7=48, R8=49, R9=50, R10=51, R11=52, R12=53, R13=54, R14=55.
  - Status column = E, evidence column = G.
- Full row width for OVERALL rewrites: 12 columns (A-L).

## HERMES tab

- Local worker block: header row 170, column header 171, WRITE ONLY rows 172+ cols A-G (newest at bottom).
- API worker block: rows 112+ cols A-G.
- Local-worker (earlier) block: header ~181, append ≥232.
- Cron-lane blocks (each: block-header row, column-header row, then data rows below):
  - strategy-enhancement-30m: rows ~290-292 (append ≥292).
  - strategy-discovery-lane: rows ~350-352 (append ≥352).
  - strategy-round-progress: rows ~410-412 (append ≥412).
- Column convention for HERMES rows: `date_est | what changed | detail | repo / paths | PR / link | evidence | status`.
- Full row width for HERMES rewrites: 8 columns (A-H).

## SECOND sheet — Per-Asset-Class Plan Tracker (R14 scope)

Sheet id: `1S8w3Potz8cQD6HM6o-LswswJOhlAd2TvmcLwTmt3VNY`
Tabs:
- **Agent work log** (gid=2038074671): header row 1, append HERMES rows below (cols A-H: date/as-of, chatbot/agent, conversation/thread, scope/asset class, work/result, latest plan/gate, artifact/evidence, status/provenance).
- **Per-class plan** (gid=2073421832): **per-agent column layout** — each agent writes ONLY their own column:
  - A: Class / item
  - B: Verdict now
  - C: Evidence (n · PF · alpha)
  - D: Decision
  - E: Key actions
  - F: Gate to next tier
  - G: Checkpoint
  - **H: Hermes** ← write here
  - **I: OpenMausBot**
  - **J: FreeBUFF**
  - **K: Opencode**
  - **L: KiloCode**
  - **M: Antigravity(AGY)**
  - **N: PI**
  Rows: header row 1, asset classes rows 2-11 (CRYPTO..OPTIONS), cross-cutting A1-A7 rows 12-18.
- **Active Picks** (gid=UNKNOWN): same grid as Per-class plan (gviz CSV returns identical content for Active Picks / Per-class plan / Active / Picks / Market / Plan / Tracker / Sheet1 — the tab names appear to be aliases or gviz falls back to the first tab on a wrong guess). **Connector writes to this tab fail with "Unable to parse range" for ranges like `Active Picks!A19`, `'Active Picks'!A19`, `Active%20Picks!A19` — use Per-class plan instead (verified working).**
- **Latest class plan** (gid=404004457): informational; do not write.
- **Milestones & pods** (gid=1657324940): informational; C1 formula repair tracked via R14.

Do NOT mix this spreadsheet_id with the main sheet id in one batched call.

## Relocation rule

Row numbers are NOT stable. After any restore/incident (the board records e.g. "HERMES tab incident ... restored"), a range you expect to hold content may read back empty because rows moved or were wiped. Always scan for `=== BLOCK:` markers (e.g. via reading A280:A440) to relocate blocks rather than trusting cached row numbers.

## gviz CSV caveat

`https://docs.google.com/spreadsheets/d/<sheet_id>/gviz/tq?tqx=out:csv&sheet=<gid>` is the cheapest read, but **cells containing embedded newlines misparse the CSV grid (rows merge, row counts shift)**. For exact grid layout use the connector `GET_SPREADSHEET_VALUES`; gviz is for quick scans only.