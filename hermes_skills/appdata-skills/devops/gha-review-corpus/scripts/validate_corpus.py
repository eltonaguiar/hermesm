#!/usr/bin/env python3
"""Validate an audit corpus before it is published.

Exists because a corpus that audits every other repo's CI can have no checks of its own: the
GHACTIONS evidence layer had no .github/workflows at all, so merge-conflict markers reached 28
meta.json files inside string values (json.load parsed every one) and the published page kept
building from garbage until a human stripped them by hand.

Four checks, each with its own severity, because they fail for different reasons:

  1. invalid JSON                     -> fatal
  2. conflict markers                 -> fatal, with TWO rules because the shapes differ:
       * .json  -> match the token ANYWHERE. JSON has no legitimate reason to contain
                   `<<<<<<<`, and the real damage was inside a string, where an `^<<<<<<<`
                   line-start regex reports the file clean. A guard matching only line starts
                   returns exit 0 on the incident it was written for.
       * prose  -> LINE START only. A report about the incident legitimately quotes the token
                   inline; flagging that punishes the documentation.
  3. INDEX.json vs the meta.json files it derives from -> SEMANTIC fields fatal, freshness INFO
       * verdict / workflow_state / priority_quadrant / event_type / category disagreeing means
         the index was hand-edited, or a verdict changed with no rebuild. Always a defect.
       * last_completed_run lagging is ordinary: collection refreshes meta.json continuously and
         the index is rebuilt in batches. Failing on it would fail every few minutes.
  4. GREEN_VERIFIED rows citing no run id in latest/REVIEW.md -> INFO only
  5. review divergence / review staleness  -> INFO only
       A review is evidence about *the run it read*. Once the workflow runs again the review
       describes a superseded state - measured 267 of 420 - which is exactly how an already-fixed
       defect gets re-reported. Re-reviewing two-thirds of a corpus is a work item, not a lint
       failure, so this is counted and printed, never enforced.

Corpus root resolution (2026-12-22)
-------------------------------------
The GHACTIONS repository keeps the corpus under `eltonaguiar/findtorontoevents_antigravity.ca/`
while the repository root also has a stale `INDEX.json` copy and a `WORKFLOWS/` directory holding
only report folders, and CI runs `python3 tools/validate_corpus.py .` from the repository root.
All corpus-level checks therefore go through `corpus_root(root)`: the nested corpus directory when
it holds `WORKFLOWS/` + `INDEX.json`, else `root` itself (so root-level fixtures still work).

Usage:  python3 validate_corpus.py [ROOT] [--verbose]
Exit:   0 clean, 1 corruption, 2 usage error.

Pair it with a CI self-test that builds a hidden-marker tree and requires rejection; otherwise
the guard can silently regress to line-start matching and stay green forever.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime

SKIP_DIRS = {".git", "node_modules", "__pycache__"}
TEXT_EXT = (".json", ".md", ".yml", ".yaml", ".html", ".txt", ".py", ".csv")
ANY_MARKER = re.compile(r"<<<<<<<|>>>>>>>")          # .json: anywhere is corruption
LINE_MARKER = re.compile(r"^(?:<<<<<<<|>>>>>>>)(?: |$)", re.M)  # prose: line start only
BARE_SEP = re.compile(r"^=======$", re.M)
# 2026-12-22: was r"\b48\d{9}\b" (only 48xxxxxxxxx). Run ids rolled into 49/50/51xxxxxxxxx.
RUN_ID = re.compile(r"\b[45]\d{10}\b")
REVIEW_VERDICT = re.compile(r"\*{0,2}Verdict:?\*{0,2}\s*:?\s*\**([A-Z][A-Z_]{3,})")
REVIEW_DATE = re.compile(r"(\d{4}-\d{2}-\d{2})")
# 2026-12-22: was r"run id: `(\d+)" which matched 0 of 449 latest/REVIEW.md files.
CITED_RUN = re.compile(r"(?:\*\*Run:\*\*\s*\[?|run id:?\s*`?|\brun\s+)([45]\d{10})", re.I)
SEMANTIC_FIELDS = ("verdict", "workflow_state", "priority_quadrant", "event_type", "category")
TS = "%Y-%m-%dT%H:%M:%SZ"
CORPUS_SUBDIR = ("eltonaguiar", "findtorontoevents_antigravity.ca")


def corpus_root(root):
    """Directory holding INDEX.json and WORKFLOWS/<slug>/meta.json.

    CI runs this as `python3 tools/validate_corpus.py .` from the repository root, but the corpus
    lives under eltonaguiar/findtorontoevents_antigravity.ca/ and the root has a stale INDEX.json
    copy plus a WORKFLOWS/ dir with only report folders. Reading root/INDEX.json there made every
    corpus-level diagnostic vacuous (0 of 0 reviewed workflows, 0 reviews examined a current run)
    regardless of corpus state. Falls back to `root` when the nested corpus is absent.
    """
    cand = os.path.join(root, *CORPUS_SUBDIR)
    if os.path.isdir(os.path.join(cand, "WORKFLOWS")) and os.path.exists(os.path.join(cand, "INDEX.json")):
        return cand
    return root


# ── 1 + 2: corruption ───────────────────────────────────────────────────────────────────────────

def walk(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            yield os.path.join(dirpath, name)


def check(root):
    bad_json, markers, scanned = [], [], 0
    for path in walk(root):
        rel = os.path.relpath(path, root)
        if rel.endswith(".json"):
            scanned += 1
            try:
                with open(path, encoding="utf-8") as fh:
                    json.load(fh)
            except Exception as exc:  # any parse failure is the finding
                bad_json.append((rel, str(exc)[:200]))
        if rel.endswith(TEXT_EXT):
            try:
                with open(path, encoding="utf-8", errors="replace") as fh:
                    text = fh.read()
            except OSError:
                continue
            if rel.endswith(".json"):
                if ANY_MARKER.search(text) or BARE_SEP.search(text):
                    markers.append(rel)
            elif LINE_MARKER.search(text) or BARE_SEP.search(text):
                markers.append(rel)
    return scanned, bad_json, markers


# ── 3: derived index drift ──────────────────────────────────────────────────────────────────────

def index_drift(root):
    """Compare the derived INDEX.json against the meta.json files it is built from."""
    croot = corpus_root(root)
    index_path = os.path.join(croot, "INDEX.json")
    workflows = os.path.join(croot, "WORKFLOWS")
    if not (os.path.exists(index_path) and os.path.isdir(workflows)):
        return None
    with open(index_path, encoding="utf-8") as fh:
        rows = {w.get("slug"): w for w in json.load(fh).get("workflows", [])}
    semantic, missing_row, lagging, lag_minutes = [], [], 0, 0
    for slug in sorted(os.listdir(workflows)):
        meta_path = os.path.join(workflows, slug, "meta.json")
        if not os.path.exists(meta_path):
            continue
        with open(meta_path, encoding="utf-8") as fh:
            meta = json.load(fh)
        row = rows.get(slug)
        if row is None:
            missing_row.append(slug)
            continue
        for field in SEMANTIC_FIELDS:
            if meta.get(field) != row.get(field):
                semantic.append((slug, field, meta.get(field), row.get(field)))
        a = (meta.get("last_completed_run") or {})
        b = (row.get("last_completed_run") or {})
        if a.get("id") != b.get("id"):
            lagging += 1
            if a.get("at") and b.get("at"):
                try:
                    delta = (datetime.strptime(a["at"], TS) - datetime.strptime(b["at"], TS))
                    lag_minutes = max(lag_minutes, delta.total_seconds() / 60)
                except ValueError:
                    pass
    return dict(semantic=semantic, missing_row=missing_row, lagging=lagging, lag_minutes=lag_minutes)


# ── 4: evidence reviews vs published verdicts ───────────────────────────────────────────────────

def _latest_review_text(workflows, slug):
    """Current review text: latest/REVIEW.md when present, else the newest-dated file in reviews/.

    Sorting reviews/ by filename alone is not chronological: `hermes-deepseek-flash_2026-12-09.md`
    sorts AFTER `REVIEW-EVIDENCE-2026-12-22-*.md` (h > R), so a plain sorted loop kept a
    2026-12-09 verdict as "latest" for hundreds of workflows.
    """
    p = os.path.join(workflows, slug, "latest", "REVIEW.md")
    if os.path.exists(p):
        with open(p, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    rdir = os.path.join(workflows, slug, "reviews")
    if not os.path.isdir(rdir):
        return None
    names = [n for n in os.listdir(rdir) if n.endswith(".md")]
    if not names:
        return None
    best = max(names, key=lambda n: ((REVIEW_DATE.findall(n) or [""])[-1], n))
    with open(os.path.join(rdir, best), encoding="utf-8", errors="replace") as fh:
        return fh.read()


def review_divergence(root):
    """Count workflows whose evidence review reaches a different verdict than INDEX.json."""
    croot = corpus_root(root)
    index_path = os.path.join(croot, "INDEX.json")
    workflows = os.path.join(croot, "WORKFLOWS")
    if not (os.path.exists(index_path) and os.path.isdir(workflows)):
        return None
    with open(index_path, encoding="utf-8") as fh:
        published = {w.get("slug"): w.get("verdict") for w in json.load(fh).get("workflows", [])}
    pairs = {}
    for slug in sorted(os.listdir(workflows)):
        text = _latest_review_text(workflows, slug)
        if text is None:
            continue
        found = REVIEW_VERDICT.search(text)
        if found:
            pairs[slug] = (found.group(1), published.get(slug))
    disagree = {k: v for k, v in pairs.items() if v[0] != v[1]}
    worst = {k: v for k, v in disagree.items()
             if v[0] == "SILENT_FAILURE" and v[1] in ("GREEN_VERIFIED", "PROVISIONAL_GREEN")}
    return dict(total=len(pairs), disagree=len(disagree), worst=worst,
                silent_reviews=sum(1 for v in pairs.values() if v[0] == "SILENT_FAILURE"),
                silent_index=sum(1 for v in published.values() if v == "SILENT_FAILURE"))


def review_staleness(root):
    """Count reviews that examined an older run than the workflow's current one."""
    croot = corpus_root(root)
    index_path = os.path.join(croot, "INDEX.json")
    workflows = os.path.join(croot, "WORKFLOWS")
    if not (os.path.exists(index_path) and os.path.isdir(workflows)):
        return None
    with open(index_path, encoding="utf-8") as fh:
        latest = {w.get("slug"): (w.get("last_completed_run") or {}).get("id")
                  for w in json.load(fh).get("workflows", [])}
    current = stale = norun = 0
    for slug in sorted(os.listdir(workflows)):
        text = _latest_review_text(workflows, slug)
        if text is None:
            continue
        found = CITED_RUN.search(text)
        cited = found.group(1) if found else None
        if not cited:
            norun += 1
        elif latest.get(slug) and cited != str(latest[slug]):
            stale += 1
        else:
            current += 1
    return dict(current=current, stale=stale, norun=norun)


def green_verified_without_run_id(root):
    croot = corpus_root(root)
    index = os.path.join(croot, "INDEX.json")
    if not os.path.exists(index):
        return None
    with open(index, encoding="utf-8") as fh:
        data = json.load(fh)
    missing = []
    for row in data.get("workflows", []):
        if row.get("verdict") != "GREEN_VERIFIED":
            continue
        review = os.path.join(croot, "WORKFLOWS", row.get("slug", ""), "latest", "REVIEW.md")
        if not os.path.exists(review):
            missing.append(row.get("slug"))
            continue
        with open(review, encoding="utf-8", errors="replace") as fh:
            if not RUN_ID.search(fh.read()):
                missing.append(row.get("slug"))
    return missing


def annotate(title, body):
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write("\n### %s\n\n%s\n" % (title, body))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Validate an audit corpus before publishing it.")
    ap.add_argument("root", nargs="?", default=".")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args(argv)

    root = os.path.abspath(args.root)
    if not os.path.isdir(root):
        print("not a directory: %s" % root, file=sys.stderr)
        return 2

    scanned, bad_json, markers = check(root)
    print("json files scanned: %d" % scanned)
    print("invalid json: %d" % len(bad_json))
    for rel, err in bad_json:
        print("  INVALID %s: %s" % (rel, err))
    print("files with conflict markers: %d" % len(markers))
    for rel in markers:
        print("  MARKER %s" % rel)

    missing = green_verified_without_run_id(root)
    if missing is not None:
        print("INFO: %d GREEN_VERIFIED rows cite no run id in REVIEW.md "
              "(corpus rule: a verdict cites a run id and a log line)" % len(missing))
        if args.verbose:
            for slug in missing[:50]:
                print("  NO-RUN-ID %s" % slug)
        annotate("Corpus evidence gap (not a failure)",
                 "%d `GREEN_VERIFIED` rows cite no run id in `REVIEW.md`, against the corpus rule that "
                 "*a verdict cites a run id and a log line*. These stay `GREEN_VERIFIED` until a human "
                 "records the demotion decision." % len(missing))

    div = review_divergence(root)
    if div is not None:
        print("INFO: evidence reviews disagree with INDEX.json on %d of %d reviewed workflows; "
              "%d SILENT_FAILURE reviews sit on rows published as GREEN_VERIFIED/PROVISIONAL_GREEN "
              "(reviews say %d silent failures, INDEX.json says %d). Reviews are a mechanical first "
              "pass, not confirmed verdicts - promoting them is a recorded decision, not a rebuild."
              % (div["disagree"], div["total"], len(div["worst"]), div["silent_reviews"], div["silent_index"]))
        if args.verbose:
            for slug, (rv, iv) in sorted(div["worst"].items())[:40]:
                print("  REVIEW-GAP %s: review=%s index=%s" % (slug, rv, iv))
        annotate("Evidence reviews vs published index",
                 "| | |\n|---|---|\n| reviewed workflows | %d |\n| verdict disagreements | %d |\n"
                 "| SILENT_FAILURE reviews on rows published green | **%d** |\n"
                 "| silent failures: reviews / index | %d / %d |"
                 % (div["total"], div["disagree"], len(div["worst"]), div["silent_reviews"], div["silent_index"]))

    stl = review_staleness(root)
    if stl is not None:
        print("INFO: %d reviews examined the run INDEX.json currently lists, %d examined an OLDER run "
              "(superseded), %d cite no run id. A review is evidence about the run it read; a stale one "
              "cannot support a verdict about current behaviour, which is how already-fixed defects get "
              "re-reported. Check the current workflow file, and grep the repo's updates/ notes for a "
              "peer fix, before acting on any flag."
              % (stl["current"], stl["stale"], stl["norun"]))
        annotate("Review staleness (not a failure)",
                 "| | |\n|---|---|\n| reviews on the current run | %d |\n"
                 "| reviews on a SUPERSEDED run | **%d** |\n| reviews citing no run id | %d |"
                 % (stl["current"], stl["stale"], stl["norun"]))

    drift = index_drift(root)
    semantic_fail = bool(drift is not None and (drift["semantic"] or drift["missing_row"]))
    if drift is not None:
        if semantic_fail:
            print("INDEX.json disagrees with the meta.json files it is derived from:")
            for slug, field, meta_val, idx_val in drift["semantic"][:20]:
                print("  DRIFT %s.%s: meta=%r index=%r" % (slug, field, meta_val, idx_val))
            for slug in drift["missing_row"][:20]:
                print("  MISSING-ROW %s (has meta.json, no INDEX.json row)" % slug)
            print("  rebuild with: python3 tools/build_index.py --repo <corpus root>")
        else:
            print("INFO: %d rows have a newer last_completed_run in meta.json than in INDEX.json "
                  "(max lag %.0f min) - ordinary collection lag, rebuild with tools/build_index.py"
                  % (drift["lagging"], drift["lag_minutes"]))

    if bad_json or markers or semantic_fail:
        print("\nFAILED: corpus corruption detected", file=sys.stderr)
        return 1
    print("\nOK: corpus is internally consistent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
