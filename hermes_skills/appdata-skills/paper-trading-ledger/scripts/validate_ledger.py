#!/usr/bin/env python3
"""Stateless validation of the paper-trading ledger (per paper-trading-ledger skill).

Checks:
  1. Header row has the 12 canonical columns in order.
  2. Date format is YYYY-MM-DD HH:MM:SS EST (never ISO/Z).
  3. Model name == hermes-mercury3.
  4. Chat name contains 'WhatsApp'.
  5. Every pick row has entry rationale citing a specific signal (>=40 chars),
     explicit TP/SL levels (contains a digit + a % or a number), and a status
     from {OPEN, CLOSED, DEFERRED, WITHDRAWN}.
  6. Paper-only disclaimer present in the top block.
  7. Strategy-rationale section exists for every represented asset class.
  8. Cost-program parameters recorded (the 6.34bp / 26bp numbers).

Input: a JSON file with {"rows": [[...], ...]} (grid) OR a path to a CSV.
Exits 0 clean, 1 findings, 2 evaluation failure.
"""
import sys, json, re, csv

CANONICAL = ["Timestamp EST", "Model/SW", "Chat name", "Asset class", "Symbol",
             "Direction", "Entry", "Stop (SL)", "Target (TP)", "Strategy / why",
             "Kill condition", "Status"]
DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} EST$')
STATUS = {"OPEN", "CLOSED", "DEFERRED", "WITHDRAWN"}

def load(path):
    if path.endswith(".csv"):
        with open(path, newline="", encoding="utf-8") as f:
            return list(csv.reader(f))
    with open(path, encoding="utf-8") as f:
        return json.load(f)["rows"]

def main():
    if len(sys.argv) < 2:
        print("usage: validate_ledger.py <ledger.json|csv>", file=sys.stderr)
        return 2
    rows = load(sys.argv[1])
    findings = []

    # 1. header
    header = next((r for r in rows if r and r[0] == "Timestamp EST"), None)
    if header is None:
        findings.append("missing header row (Timestamp EST ...)")
    else:
        if header[:12] != CANONICAL:
            findings.append(f"header mismatch: {header[:12]}")

    # 2/3/4. preamble block scan
    alltext = " ".join(" ".join(c for c in r if c) for r in rows)
    if "Paper only, not advice" not in alltext and "Paper only, not advice" not in alltext:
        findings.append("paper-only disclaimer missing")
    if "6.34bp" not in alltext or "26bp" not in alltext:
        findings.append("cost program parameters missing (6.34bp / 26bp)")

    # pick rows: those with a known asset class in col D
    classes = set()
    for r in rows:
        if len(r) >= 12 and r[3] and r[0] != "Timestamp EST" and r[3] not in ("Asset class",):
            classes.add(r[3].upper())
            ts, model, chat = r[0], r[1], r[2]
            if not DATE_RE.match(ts):
                findings.append(f"bad date format: {ts}")
            if model != "hermes-mercury3":
                findings.append(f"model name wrong: {model}")
            if "WhatsApp" not in chat:
                findings.append(f"chat name missing WhatsApp: {chat}")
            why, entry, tp, sl, status = r[9], r[6], r[8], r[7], r[11]
            if len(why) < 40:
                findings.append(f"entry rationale too vague ({len(why)}ch) for {r[4]}")
            if not re.search(r'\d', entry):
                findings.append(f"entry missing price: {r[4]}")
            if not (re.search(r'\d', tp) and re.search(r'\d', sl)):
                findings.append(f"TP/SL missing levels: {r[4]}")
            if status not in STATUS:
                findings.append(f"bad status {status} for {r[4]}")

    # 7. strategy rationale per class
    for c in classes:
        if f"STRATEGY RATIONALE — {c}" not in alltext and c != "COST PROGRAM":
            findings.append(f"missing strategy rationale section for {c}")

    if findings:
        print("FINDINGS (%d):" % len(findings))
        for f in findings:
            print(" -", f)
        return 1
    print("LEDGER VALID: header ok, dates EST, model hermes-mercury3, chat has WhatsApp, "
          "n=%d picks, rationale for %s, disclaimer+cost present." % (
              sum(1 for r in rows if len(r) >= 12 and r[3] and r[0] != "Timestamp EST"),
              ",".join(sorted(classes))))
    return 0

if __name__ == "__main__":
    sys.exit(main())
