"""Bulk-write a TSV/JSON matrix into a Google Sheet through the Hermes hosted
connector gateway, without inlining the payload into a tool call.

Run with the Hermes venv python, e.g.
    "$HERMES_HOME"/installs/*/environments/*/venv/Scripts/python.exe sheets_bulk_write.py ...

Examples
    # replace a whole grid with header + rows from a TSV (1 tab = 1 column)
    python sheets_bulk_write.py --spreadsheet <id> --sheet "GH ACtions" \
        --tsv C:/path/data.tsv --clear-to-row 1000 --verify

    # same, from a JSON array-of-arrays
    python sheets_bulk_write.py --spreadsheet <id> --sheet Sheet1 --json rows.json --clear-to-row 200

Why a script: connector tool arguments are inlined JSON. A few hundred rows is
~100KB of output tokens and hand-copying it silently corrupts the data (a
duplicated row shifts every later row). This script reads the file, writes
once, and checks the result cell-for-cell.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import sys

TOOL_UPDATE = "GOOGLEDRIVE_UPDATE_SPREADSHEET_VALUES"
TOOL_GET = "GOOGLEDRIVE_GET_SPREADSHEET_VALUES"


def _bootstrap_path() -> None:
    """Make tools.connectors.* importable from the editable Hermes install."""
    try:
        import tools.connectors.gateway.client  # noqa: F401
        return
    except Exception:
        pass
    home = os.environ.get("HERMES_HOME") or os.path.expanduser("~/.hermes")
    pattern = os.path.join(
        home, "installs", "*", "environments", "*", "venv", "Lib",
        "site-packages", "hermes_agent-*.dist-info", "direct_url.json",
    )
    for meta in sorted(glob.glob(pattern), key=os.path.getmtime, reverse=True):
        try:
            with open(meta, encoding="utf-8") as fh:
                info = json.load(fh)
            url = info.get("url", "")
            if url.startswith("file:///"):
                ws = url[len("file:///"):].replace("/", os.sep)
                if os.path.isdir(os.path.join(ws, "tools")):
                    sys.path.insert(0, ws)
                    return
        except Exception:
            continue
    raise SystemExit("could not locate the Hermes editable install workspace")


def load_rows(args) -> list[list]:
    if args.tsv:
        text = open(args.tsv, encoding=args.encoding).read()
        rows = [line.split("\t") for line in text.split("\n") if line.strip()]
    else:
        rows = json.load(open(args.json, encoding="utf-8"))
    if not rows:
        raise SystemExit("no rows parsed from input")
    width = max(len(r) for r in rows)
    return [list(r) + [""] * (width - len(r)) for r in rows]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--spreadsheet", required=True)
    ap.add_argument("--sheet", required=True, help="tab title, quotes optional")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--tsv")
    src.add_argument("--json")
    ap.add_argument("--encoding", default="utf-8-sig")
    ap.add_argument("--clear-to-row", type=int, default=0,
                    help="pad blank rows up to this grid row so stale rows below the data are wiped "
                         "in the same write (use the sheet's full rowCount, e.g. 1000)")
    ap.add_argument("--value-input", default="RAW", choices=["RAW", "USER_ENTERED"])
    ap.add_argument("--verify", action="store_true", help="read the range back and diff cell-for-cell")
    args = ap.parse_args()

    _bootstrap_path()
    from tools.connectors.gateway.client import ConnectorClient
    from tools.connectors.gateway.merge import PlannedCall

    rows = load_rows(args)
    width = len(rows[0])
    last_col = chr(ord("A") + width - 1) if width <= 26 else ""
    if not last_col:
        raise SystemExit("widen this helper past column Z before using it")

    end_row = max(args.clear_to_row, len(rows))
    payload = rows + [[""] * width for _ in range(end_row - len(rows))]
    rng = f"'{args.sheet.strip(chr(39))}'!A1:{last_col}{end_row}"

    client = ConnectorClient()

    def call(tool: str, arguments: dict) -> dict:
        plan = PlannedCall(position=0, name=f"connectors__googledrive__{tool}",
                           connector="googledrive", tool=tool, arguments=arguments)
        return client.execute([plan])[0]

    res = call(TOOL_UPDATE, {
        "spreadsheet_id": args.spreadsheet,
        "range": rng,
        "value_input_option": args.value_input,
        "values": payload,
    })
    if res.get("error"):
        print("WRITE FAILED:", json.dumps(res)[:600])
        return 1
    print("wrote", json.dumps(res.get("data", {}))[:300])

    if not args.verify:
        return 0

    back = call(TOOL_GET, {"spreadsheet_id": args.spreadsheet, "range": rng})
    if back.get("error"):
        print("VERIFY READ FAILED:", json.dumps(back)[:600])
        return 1
    vals = back.get("data", {}).get("data", {}).get("values", [])

    def norm(row):
        return ["" if v is None else str(v) for v in row] + [""] * (width - len(row))

    for i, expected in enumerate(rows):
        got = norm(vals[i]) if i < len(vals) else None
        if got is None or got[:width] != ["" if c is None else str(c) for c in expected]:
            print(f"MISMATCH at row {i + 1}")
            print("  sheet:", got)
            print("  file :", expected)
            return 1

    stale = [i + len(rows) + 1 for i, row in enumerate(vals[len(rows):], start=0)
             if any(str(c).strip() for c in row if c is not None)]
    print(f"verified {len(rows)} rows cell-for-cell; returned rows={len(vals)}; "
          f"non-blank rows below data={stale[:10]}")
    return 0 if not stale else 1


if __name__ == "__main__":
    raise SystemExit(main())
