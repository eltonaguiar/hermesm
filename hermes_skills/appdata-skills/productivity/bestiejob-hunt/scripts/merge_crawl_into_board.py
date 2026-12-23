#!/usr/bin/env python3
"""Merge a crawl JSONL into the BESTIEJOB board as a SINGLE WRITER.

Run from the repo root, after `git merge --ff-only origin/main` so you are
editing the newest committed base (the hourly scan commits while you work).

    python scripts/merge_crawl_into_board.py crawl.jsonl            # report only
    python scripts/merge_crawl_into_board.py crawl.jsonl --apply    # write jobs.json

Then always: `python tools/build_site.py`, and commit jobs.json together with
public/jobs-data.json + public/index.html. The page serves public/ -- a
jobs.json-only commit never reaches it.

Rules baked in, each one earned:
  * an undated row is DROPPED, never back-filled. The board publishes a real
    posting date or nothing, and a null postedDate is pruned downstream anyway,
    so inventing one only makes the loss look like a sync bug later.
  * dedupe on BOTH keys -- URL (query stripped) and normalised
    (title, company). URL-only re-adds the same role carried by another board.
  * a row whose body-verified `family` is not servicenow/salesforce is rejected:
    a ServiceNow query returns BMC Remedy rows and generic "Platform Architect"
    titles, and those are not this board's product.
  * rows are spliced into the head of the array textually. Never json.dump the
    file back (4 MB, thousands of lines of diff, line-ending churn).
"""

import argparse
import json
import re
import sys

PLATFORMS = {"servicenow", "salesforce"}
LEGAL = re.compile(r"\b(inc|ltd|corp|corporation|limited|llc|ulc|company|co)\b\.?", re.I)
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}")


def norm_company(s):
    s = LEGAL.sub(" ", (s or "").lower())
    return re.sub(r"[^a-z0-9]+", "", s)


def norm_title(s):
    return re.sub(r"[^a-z0-9]+", "", (s or "").lower())


def url_key(u):
    u = (u or "").strip()
    u = u.split("?")[0].split("#")[0]
    return u.rstrip("/").lower()


def load_jsonl(path):
    rows, bad = [], 0
    with open(path, "r", encoding="utf-8-sig") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                bad += 1
                continue
            if isinstance(obj, dict):
                rows.append(obj)
            else:
                bad += 1
    return rows, bad


def posted_of(row):
    """Return an ISO posted date, or None. Date-only input keeps date semantics."""
    raw = str(row.get("posted") or row.get("postedDate") or row.get("date") or "").strip()
    m = DATE_RE.match(raw)
    if not m:
        return None
    if len(raw) == 10:
        # midnight, not a synthetic time-of-day: a guessed clock reading is what
        # resolve_clock_dates.py / the clock-date invariant exist to catch.
        return raw + "T00:00:00.000Z"
    return raw


def build_row(row, now_iso):
    source = (row.get("source") or "linkedin").strip().lower()
    url = row["url"].strip()
    title = (row.get("title") or "").strip()
    company = (row.get("company") or "").strip()
    excerpt = (row.get("excerpt") or row.get("description") or "").strip()
    tags = row.get("tags")
    if not tags:
        fam = (row.get("family") or "").strip().lower()
        tags = [fam] if fam in PLATFORMS else []
    return {
        # copy the id form of a neighbouring row with the same `source` if the
        # board's ids are md5-based; source:url is the common shape.
        "id": "%s:%s" % (source, url_key(url)),
        "source": source,
        "company": company,
        "title": title,
        "location": (row.get("location") or "Canada").strip(),
        "url": url,
        "employmentType": (row.get("employmentType") or "unknown").strip(),
        "salary": row.get("salary") or None,
        "postedDate": posted_of(row),
        "scrapedAt": now_iso,
        "excerpt": re.sub(r"\s+", " ", excerpt)[:400],
        "workArrangement": (row.get("workArrangement") or "unknown").strip(),
        "tags": tags,
        "verifiedAt": row.get("verifiedAt") or None,
        "verifyState": row.get("verifyState") or "unknown",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("crawl", help="JSONL of candidate rows")
    ap.add_argument("--board", default="jobs.json")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--family", default="", help="comma list; overrides the default sn/sf gate")
    args = ap.parse_args()

    allowed = {f.strip().lower() for f in args.family.split(",") if f.strip()} or PLATFORMS

    with open(args.board, "r", encoding="utf-8") as fh:
        text = fh.read()
    data = json.loads(text)
    board = data["jobs"] if isinstance(data, dict) else data
    before = len(board)

    urls = {url_key(r.get("url")) for r in board if r.get("url")}
    names = {(norm_company(r.get("company")), norm_title(r.get("title"))) for r in board}
    ids = {r.get("id") for r in board}

    incoming, bad = load_jsonl(args.crawl)
    now_iso = __import__("datetime").datetime.now(__import__("datetime").timezone.utc) \
        .strftime("%Y-%m-%dT%H:%M:%SZ")

    added, dup, undated, off_family, malformed = [], 0, 0, 0, 0
    for r in incoming:
        if not r.get("url") or not r.get("title"):
            malformed += 1
            continue
        fam = (r.get("family") or "").strip().lower()
        if fam and fam not in allowed:
            off_family += 1
            continue
        if not posted_of(r):
            undated += 1
            continue
        uk = url_key(r["url"])
        nk = (norm_company(r.get("company")), norm_title(r.get("title")))
        row = build_row(r, now_iso)
        if uk in urls or nk in names or row["id"] in ids:
            dup += 1
            continue
        urls.add(uk)
        names.add(nk)
        ids.add(row["id"])
        added.append(row)

    print("incoming=%d  duplicates=%d  undated-dropped=%d  off-family=%d  malformed=%d  NEW=%d"
          % (len(incoming), dup, undated, off_family, malformed + bad, len(added)))
    print("board %d -> %d rows" % (before, before + len(added)))
    for r in added:
        print("  + %-12s %-10s %s | %s" % (r["postedDate"][:10], r["source"], r["company"], r["title"]))

    if not added:
        print("nothing to write - do NOT commit a timestamp-only change")
        return 0
    if not args.apply:
        print("(dry run; re-run with --apply to write)")
        return 0

    # --- textual splice at the head of the jobs array ---
    anchor = text.index('"jobs"')
    bracket = text.index("[", anchor)
    rest = text[bracket + 1:]
    indent = "    "
    m = re.match(r"\n(\s*)\{", rest)
    if m:
        indent = m.group(1)
    ser = [json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in added]
    payload = "\n" + indent + (",\n" + indent).join(ser)
    if re.match(r"\s*\]", rest):
        new_text = text[:bracket + 1] + payload + "\n  " + rest.lstrip("\n ")
    else:
        new_text = text[:bracket + 1] + payload + "," + rest

    def bump(mo):
        return mo.group(1) + str(int(mo.group(2)) + len(added))
    new_text, n = re.subn(r'("total"\s*:\s*)(\d+)', bump, new_text, count=1)
    if n == 0:
        print("note: no meta.total field to bump")

    json.loads(new_text)  # never write a file you have not parsed
    nl = "\r\n" if "\r\n" in text else "\n"
    with open(args.board, "w", encoding="utf-8", newline=nl) as fh:
        fh.write(new_text)
    print("wrote %s (+%d). Next: python tools/build_site.py, then commit jobs.json + public/"
          % (args.board, len(added)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
