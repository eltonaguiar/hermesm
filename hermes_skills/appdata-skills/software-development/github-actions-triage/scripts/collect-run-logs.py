#!/usr/bin/env python3
"""Collect the latest (and previous) run logs for every workflow at minimal API cost.

Cost model, measured with rate_limit deltas:
  REST  /actions/workflows                 4 calls for ~390 workflows   (quota)
  HTML  /actions/workflows/{file}          run IDs, newest first       (free)
  REST  /actions/runs/{id}/logs            1 call per RUN, every job    (quota)
whereas `gh run view <id> --log` costs 3 calls per run. So a sweep is ~1 call
per run instead of ~3, and run IDs are free.

Usage:
    python collect-run-logs.py --repo owner/name --runs 2
    python collect-run-logs.py --repo owner/name --only ci.yml --limit 5

Notes:
  * Downloads use urllib, not a curl subprocess -- shelling out to curl/gh from
    Python is fragile on Windows (MSYS binaries can be blocked, gh is a .cmd
    shim that needs shell=True).
  * Resume-safe: an existing non-empty zip is skipped, so re-runs cost nothing.
  * Some runs legitimately return an empty archive (logs expired); that is
    counted as `empty`, not as a failure.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
import zipfile

BASE = "https://github.com"
UA = "Mozilla/5.0 (compatible; HermesLogCollector/3.0)"


# -- gh is a .cmd shim on Windows, so it must go through the shell --------------
def gh(args):
    p = subprocess.run("gh " + args, shell=True, capture_output=True, text=True)
    return p.stdout


def get_html(url, tries=2):
    for _ in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=25) as r:
                return r.read().decode("utf-8", "replace")
        except Exception:
            time.sleep(1.2)
    return ""


def list_workflows(repo):
    """REST: (name, workflow filename, state) for every workflow."""
    out, page = [], 1
    while page <= 8:
        try:
            d = json.loads(gh(f'api "repos/{repo}/actions/workflows?per_page=100&page={page}"'))
        except Exception:
            break
        wfs = d.get("workflows") or []
        if not wfs:
            break
        out += [(w["name"], w["path"].split("/")[-1], w.get("state")) for w in wfs]
        if len(wfs) < 100:
            break
        page += 1
    return out


def run_ids(repo, wf_file, want):
    """Run IDs from the public workflow page -- no API quota."""
    html = get_html(f"{BASE}/{repo}/actions/workflows/{wf_file}")
    ids = []
    for m in re.finditer(r"/actions/runs/(\d+)", html):
        if m.group(1) not in ids:
            ids.append(m.group(1))
        if len(ids) >= want:
            break
    return ids


def fetch_zip(repo, run_id, dest, token):
    """One call, every job of the run."""
    os.makedirs(dest, exist_ok=True)
    zp = os.path.join(dest, f"{run_id}.zip")
    if os.path.exists(zp) and os.path.getsize(zp) > 200:
        return "cached"
    url = f"https://api.github.com/repos/{repo}/actions/runs/{run_id}/logs"
    try:
        req = urllib.request.Request(url, headers={
            "Authorization": f"token {token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": UA,
        })
        with urllib.request.urlopen(req, timeout=90) as r:
            blob = r.read()
        if len(blob) < 200:
            return "empty"
        with open(zp, "wb") as fh:
            fh.write(blob)
    except Exception:
        if os.path.exists(zp):
            os.remove(zp)
        return "empty"
    try:
        zipfile.ZipFile(zp).extractall(dest)
    except Exception:
        os.remove(zp)
        return "badzip"
    return "ok"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True, help="owner/name")
    ap.add_argument("--runs", type=int, default=2, help="run IDs per workflow (latest first)")
    ap.add_argument("--limit", type=int, default=0, help="cap the number of workflows")
    ap.add_argument("--only", default="", help="substring filter on workflow filename")
    ap.add_argument("--out", default="./logs_all", help="output directory")
    a = ap.parse_args()

    token = gh("auth token").strip()
    if not token:
        print("no gh token - run `gh auth login`", flush=True)
        sys.exit(1)

    wfs = list_workflows(a.repo)
    if a.only:
        wfs = [w for w in wfs if a.only.lower() in w[1].lower()]
    print(f"workflows: {len(wfs)}  runs each: {a.runs}", flush=True)
    if a.limit:
        wfs = wfs[:a.limit]

    stats = {}
    for i, (name, wf_file, state) in enumerate(wfs, 1):
        ids = run_ids(a.repo, wf_file, a.runs)
        if not ids:
            stats["norun"] = stats.get("norun", 0) + 1
            continue
        safe = re.sub(r"[^A-Za-z0-9_.-]", "_", wf_file)[:70]
        for rid in ids:
            r = fetch_zip(a.repo, rid, os.path.join(a.out, safe), token)
            stats[r] = stats.get(r, 0) + 1
        if i % 20 == 0:
            print(f"  {i}/{len(wfs)} {stats}", flush=True)

    print("DONE", json.dumps(stats), flush=True)
    print(f"under {os.path.abspath(a.out)}", flush=True)


if __name__ == "__main__":
    main()
