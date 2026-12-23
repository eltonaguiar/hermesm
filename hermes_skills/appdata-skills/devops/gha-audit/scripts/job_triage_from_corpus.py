#!/usr/bin/env python3
"""Rank slowest / failing / skipped jobs from a stored GHA review corpus. Zero API calls.

Expects:
  <corpus>/INDEX.json                    workflow rows (slug, file, verdict, event_type,
                                         workflow_state, cost{runs,failure_pct,minutes,...})
  <corpus>/runs/<slug>/jobs_<run>.json   job objects with started_at/completed_at/steps[]
  <corpus>/runs/<slug>/logs/*.gz         per-job gzipped logs

Usage:
  python job_triage_from_corpus.py <corpus> [--top N] [--scan-logs]

Prints verdict/state counts, slowest jobs (active + scheduled) with their longest steps, failing
jobs, top failing workflows by failure_pct x runs, skipped jobs, skipped steps per workflow, and
with --scan-logs the fleet-wide log-signature counts. Every table is derived, never hand-edited.
"""
import argparse
import collections
import datetime as dt
import glob
import gzip
import json
import os
import re
import sys

SIGS = {
    "push_race": r"failed to push some refs|ref-lock race|Push failed on attempt|non-fast-forward",
    "rebase_timeout": r"Rebase failed or timed out",
    "no_module": r"No module named '([A-Za-z0-9_.]+)'",
    "http404": r"\b404\b",
    "timeout": r"timed out|timeout",
    "perms": r"MANAGE_MESSAGES|403 Forbidden",
}


def parse_ts(value):
    if not value:
        return None
    return dt.datetime.strptime(value.replace("Z", ""), "%Y-%m-%dT%H:%M:%S")


def minutes_between(start, end):
    a, b = parse_ts(start), parse_ts(end)
    return (b - a).total_seconds() / 60.0 if a and b else None


def load_index(corpus):
    path = os.path.join(corpus, "INDEX.json")
    if not os.path.exists(path):
        sys.exit("missing %s (regenerate with the repo's build_index tool)" % path)
    with open(path, encoding="utf-8") as fh:
        idx = json.load(fh)
    rows = idx.get("workflows") or []
    return idx, rows


def collect_jobs(corpus):
    jobs, skipped_jobs = [], []
    skipped_steps = collections.defaultdict(list)
    for path in glob.glob(os.path.join(corpus, "runs", "*", "jobs_*.json")):
        slug = os.path.basename(os.path.dirname(path))
        try:
            with open(path, encoding="utf-8") as fh:
                entries = json.load(fh)
        except Exception as exc:  # a half-written file must not abort the pass
            print("skip %s: %s" % (path, exc), file=sys.stderr)
            continue
        for job in entries:
            steps = []
            for step in job.get("steps") or []:
                d = minutes_between(step.get("started_at"), step.get("completed_at"))
                if d is not None:
                    steps.append((step.get("name"), d, step.get("conclusion")))
            steps.sort(key=lambda s: -s[1])
            jobs.append({
                "slug": slug,
                "job": job.get("name"),
                "conclusion": job.get("conclusion"),
                "run_id": job.get("run_id"),
                "minutes": minutes_between(job.get("started_at"), job.get("completed_at")),
                "nsteps": len(job.get("steps") or []),
                "longest": steps[:2],
                "failed_steps": [s.get("name") for s in (job.get("steps") or [])
                                 if s.get("conclusion") == "failure"],
            })
            if job.get("conclusion") == "skipped":
                skipped_jobs.append((slug, job.get("name"), job.get("run_id")))
            for step in job.get("steps") or []:
                if step.get("conclusion") == "skipped":
                    skipped_steps[slug].append((job.get("name"), step.get("name")))
    return jobs, skipped_jobs, skipped_steps


def scan_logs(corpus, workers=16):
    files = glob.glob(os.path.join(corpus, "runs", "*", "logs", "*.gz"))
    if not files:
        return {}, {}, 0
    patterns = {k: re.compile(v, re.I) for k, v in SIGS.items()}
    per_slug = collections.defaultdict(collections.Counter)
    mods = collections.defaultdict(set)

    def scan(path):
        slug = path.split(os.sep)[-3]
        hits, names = collections.Counter(), set()
        try:
            with gzip.open(path, "rt", errors="replace") as fh:
                for line in fh:
                    for key, pat in patterns.items():
                        m = pat.search(line)
                        if m:
                            hits[key] += 1
                            if key == "no_module":
                                names.add(m.group(1))
        except Exception:
            return None
        return slug, hits, names

    try:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(workers) as pool:
            results = list(pool.map(scan, files))
    except ImportError:  # pragma: no cover
        results = [scan(f) for f in files]
    for result in results:
        if not result:
            continue
        slug, hits, names = result
        per_slug[slug].update(hits)
        mods[slug] |= names
    return per_slug, mods, len(files)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("corpus")
    ap.add_argument("--top", type=int, default=12)
    ap.add_argument("--scan-logs", action="store_true")
    args = ap.parse_args()

    idx, rows = load_index(args.corpus)
    print("counts:", json.dumps(idx.get("counts") or {}))
    print("verdicts:", json.dumps(idx.get("verdicts") or {}))
    print("quadrants:", json.dumps(idx.get("quadrants") or {}))

    meta = {r.get("slug"): r for r in rows}

    def live(row):
        row = row or {}
        return row.get("workflow_state") == "active" and row.get("event_type") == "schedule"

    jobs, skipped_jobs, skipped_steps = collect_jobs(args.corpus)
    print("\njobs read: %d (with duration: %d)" %
          (len(jobs), sum(1 for j in jobs if j["minutes"] is not None)))

    ranked = sorted([j for j in jobs if j["minutes"] is not None and live(meta.get(j["slug"]))],
                    key=lambda j: -j["minutes"])
    print("\n== slowest jobs (active + scheduled) ==")
    for j in ranked[:args.top]:
        longest = "; ".join("%s=%.1fm" % (str(n)[:38], d) for n, d, _ in j["longest"])
        print("%-38s %-22s %7.1f  %s" % (j["slug"], str(j["job"])[:22], j["minutes"], longest))

    print("\n== failing jobs ==")
    for j in [x for x in jobs if x["conclusion"] == "failure"]:
        print("%-34s %-24s run=%s failed_steps=%s" %
              (j["slug"], str(j["job"])[:24], j["run_id"], j["failed_steps"]))

    print("\n== top failing workflows by failure_pct x runs ==")
    costed = [r for r in rows if live(r) and (r.get("cost") or {})]
    costed.sort(key=lambda r: -((r["cost"].get("failure_pct") or 0) * (r["cost"].get("runs") or 0)))
    for r in costed[:args.top]:
        c = r["cost"]
        print("%-38s runs=%-5s fail%%=%-6s wasted=%-8s verdict=%s" %
              (r.get("slug"), c.get("runs"), c.get("failure_pct"), c.get("wasted_minutes"), r.get("verdict")))

    print("\n== skipped jobs (%d) ==" % len(skipped_jobs))
    for slug, job, run_id in sorted(skipped_jobs):
        print("%-34s %-30s run=%s" % (slug, job, run_id))

    print("\n== skipped steps per workflow (guards, not verdicts) ==")
    for slug, items in sorted(skipped_steps.items(), key=lambda kv: -len(kv[1]))[:args.top]:
        print("%-34s %d  %s" % (slug, len(items), items[:6]))

    if args.scan_logs:
        per_slug, mods, nfiles = scan_logs(args.corpus)
        totals = collections.Counter()
        for counter in per_slug.values():
            totals.update(counter)
        print("\n== log signatures across %d files ==" % nfiles)
        print(dict(totals))
        print("\n== push_race by workflow ==")
        for slug, counter in sorted(per_slug.items(), key=lambda kv: -kv[1]["push_race"])[:args.top]:
            print("%-38s push=%-5d no_module=%-4d 404=%-4d timeout=%-4d" %
                  (slug, counter["push_race"], counter["no_module"], counter["http404"], counter["timeout"]))
        print("\n== distinct missing modules by workflow ==")
        for slug, names in sorted(mods.items(), key=lambda kv: -len(kv[1]))[:args.top]:
            print("%-38s %s" % (slug, sorted(names)[:8]))


if __name__ == "__main__":
    main()
