"""GitHub Actions fleet health — which workflows are actually broken.

Answers: for each workflow, is the MOST RECENT completed run a failure with no
later success? Plus skipped / stuck / stale / cancelled-latest, and optionally
the last N runs of a second repo.

Public repos need NO token (anonymous REST). Budget ~5 calls per run:
workflow list (1) + run pages + 1 per secondary repo. Anonymous limit is
60/hr/IP, so keep --pages small when polling frequently.

Usage:
    python gh_actions_audit.py --repo owner/name
    python gh_actions_audit.py --repo owner/name --pages 5 --json
    python gh_actions_audit.py --repo owner/A --secondary owner/B --secondary-runs 2

Exit code 0 = nothing flagged, 1 = at least one workflow flagged, so this works
directly as a CI/watchdog gate.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone

API = "https://api.github.com"
NEUTRAL = {"cancelled", "skipped", "neutral", "stale"}
DONE = {"success", "failure", "timed_out", "action_required", "startup_failure"}


def fetch(url: str) -> dict:
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "actions-fleet-health",
    })
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def age_hours(ts: str | None, now: datetime) -> float | None:
    if not ts:
        return None
    return (now - datetime.fromisoformat(ts.replace("Z", "+00:00"))).total_seconds() / 3600.0


def workflow_defs(repo: str, branch: str) -> dict[str, dict]:
    """Definitions on the branch — the only way to see a workflow that never ran."""
    out: dict[str, dict] = {}
    try:
        d = fetch(f"{API}/repos/{repo}/actions/workflows?per_page=100&branch={branch}")
        for wf in d.get("workflows", []):
            out[wf["name"]] = {"path": wf.get("path"), "state": wf.get("state")}
    except Exception as e:
        print(f"WARN: workflow list failed: {e}", file=sys.stderr)
    return out


def collect_runs(repo: str, pages: int, branch: str | None) -> list[dict]:
    runs: list[dict] = []
    for p in range(1, pages + 1):
        q = f"{API}/repos/{repo}/actions/runs?per_page=100&page={p}"
        if branch:
            q += f"&branch={branch}"
        try:
            batch = fetch(q).get("workflow_runs", [])
        except Exception as e:
            print(f"WARN: runs page {p} failed: {e}", file=sys.stderr)
            break
        if not batch:
            break
        runs.extend(batch)
    return runs


def analyse(defs: dict[str, dict], runs: list[dict], stale_hours: float,
            stuck_min: float) -> dict:
    now = datetime.now(timezone.utc)
    by_wf: dict[str, list[dict]] = defaultdict(list)
    for r in runs:
        by_wf[r.get("name") or str(r.get("workflow_id"))].append(r)

    rows = []
    for name in sorted(set(defs) | set(by_wf)):
        rs = sorted(by_wf.get(name, []), key=lambda r: r["created_at"], reverse=True)
        d = defs.get(name, {})
        row = {
            "workflow": name, "path": d.get("path"), "defined": bool(d),
            "runs_seen": len(rs), "flag": "OK", "detail": "",
            "last_run_at": rs[0]["created_at"] if rs else None,
            "age_hours": round(age_hours(rs[0]["created_at"], now), 1) if rs else None,
            "last_url": rs[0].get("html_url") if rs else None,
        }

        if not rs:
            # Absence inside the scanned window is NOT proof it never ran.
            row["flag"] = "NO_RUNS_IN_WINDOW" if d else "UNKNOWN"
            row["detail"] = "defined; no runs in window (widen --pages before calling it dead)"
            rows.append(row)
            continue

        inflight = [r for r in rs if r.get("status") in ("in_progress", "queued")]
        stuck = [r for r in inflight
                 if (age_hours(r["created_at"], now) or 0) > stuck_min / 60.0]
        completed = [r for r in rs if r.get("conclusion") in DONE | NEUTRAL]

        if not completed:
            row["flag"] = "STUCK" if stuck else "IN_FLIGHT"
            row["detail"] = f"{len(inflight)} run(s) not completed"
            rows.append(row)
            continue

        last = completed[0]
        row["last_conclusion"] = last["conclusion"]
        streak = 0
        for r in completed:
            if r["conclusion"] in NEUTRAL:
                continue
            if r["conclusion"] == "failure":
                streak += 1
            else:
                break
        row["streak"] = streak
        successes = [r for r in rs if r.get("conclusion") == "success"]
        row["last_success_at"] = successes[0]["created_at"] if successes else None

        if stuck:
            row["flag"] = "STUCK"
            row["detail"] = f"{len(stuck)} run(s) > {stuck_min:.0f}min in flight ({stuck[0]['id']})"
        elif last["conclusion"] == "failure":
            row["flag"] = "RED_>1" if streak > 1 else "RED_1"
            row["detail"] = f"{streak} consecutive failure(s)"
        elif last["conclusion"] == "skipped":
            row["flag"] = "SKIPPED"
            row["detail"] = "latest run skipped — workflow effectively off (silent outage)"
        elif last["conclusion"] != "success":
            row["flag"] = "ODD"
            row["detail"] = f"latest conclusion={last['conclusion']}"
        elif row["age_hours"] and row["age_hours"] > stale_hours:
            row["flag"] = "STALE"
            row["detail"] = f"last run {row['age_hours']:.1f}h ago (> {stale_hours:.0f}h)"

        if row["flag"].startswith("RED") and not row["last_success_at"]:
            row["detail"] += "; NEVER SUCCEEDED"
        rows.append(row)

    order = {"RED_>1": 0, "RED_1": 1, "STUCK": 2, "SKIPPED": 3, "STALE": 4,
             "NO_RUNS_IN_WINDOW": 5, "ODD": 6, "IN_FLIGHT": 7, "UNKNOWN": 8, "OK": 9}
    rows.sort(key=lambda r: (order.get(r["flag"], 99), -(r.get("streak") or 0), r["workflow"]))

    counts: dict[str, int] = defaultdict(int)
    for r in rows:
        counts[r["flag"]] += 1
    return {
        "generated_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "workflows_total": len(rows),
        "flagged": sum(1 for r in rows if r["flag"] not in ("OK", "IN_FLIGHT")),
        "counts": dict(counts),
        "workflows": rows,
    }


def secondary_recent(repo: str, n: int, branch: str | None) -> dict:
    """Last N runs of another repo, each marked whether a later success followed."""
    q = f"{API}/repos/{repo}/actions/runs?per_page={max(n + 20, 30)}"
    if branch:
        q += f"&branch={branch}"
    try:
        d = fetch(q)
    except Exception as e:
        return {"repo": repo, "error": str(e)}
    runs = d.get("workflow_runs", [])
    out = []
    for r in runs[:n]:
        later = next((x for x in runs
                      if x["name"] == r["name"] and x["created_at"] > r["created_at"]
                      and x.get("conclusion") == "success"), None)
        out.append({"workflow": r["name"], "conclusion": r.get("conclusion"),
                    "created_at": r["created_at"], "url": r.get("html_url"),
                    "resolved_by_later_success": bool(later)})
    return {"repo": repo, "runs": out, "total_count": d.get("total_count")}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True, help="owner/name")
    ap.add_argument("--branch", default=None)
    ap.add_argument("--pages", type=int, default=3, help="100 runs per page")
    ap.add_argument("--stale-hours", type=float, default=26.0)
    ap.add_argument("--stuck-min", type=float, default=60.0)
    ap.add_argument("--secondary", default=None, help="owner/name to spot-check")
    ap.add_argument("--secondary-runs", type=int, default=2)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    defs = workflow_defs(a.repo, a.branch) if a.branch else workflow_defs(a.repo, "")
    runs = collect_runs(a.repo, a.pages, a.branch)
    res = analyse(defs, runs, a.stale_hours, a.stuck_min)
    res["runs_scanned"] = len(runs)
    if a.secondary:
        res["secondary"] = secondary_recent(a.secondary, a.secondary_runs, a.branch)

    if a.json:
        print(json.dumps(res, indent=2))
    else:
        c = res["counts"]
        print(f"repo {a.repo}  runs_scanned {len(runs)}  {res['generated_utc']}")
        print(f"workflows: {res['workflows_total']}   FLAGGED: {res['flagged']}")
        print("  " + "  ".join(f"{k}={v}" for k, v in sorted(c.items()) if k != "OK"))
        print()
        print(f"{'flag':18} {'streak':>6} {'age_h':>6}  {'workflow':40} detail")
        print("-" * 110)
        for r in res["workflows"]:
            if r["flag"] == "OK":
                continue
            print(f"{r['flag']:18} {r.get('streak', 0):>6} {str(r['age_hours']):>6}  "
                  f"{r['workflow'][:40]:40} {r['detail'][:46]}")
        print(f"\n{c.get('OK', 0)} workflow(s) OK.")
        sec = res.get("secondary")
        if sec:
            print(f"\n--- SECONDARY {sec.get('repo')} ---")
            if sec.get("error"):
                print("  could not read:", sec["error"])
            for r in sec.get("runs", []):
                state = r["conclusion"] or "in-flight"
                resolved = ("then-succeeded" if r["resolved_by_later_success"]
                            else ("NO SUBSEQUENT SUCCESS" if state == "failure" else "-"))
                print(f"  {state:12} {r['created_at'][:19]}  {r['workflow'][:40]:40} {resolved}")

    return 1 if res["flagged"] else 0


if __name__ == "__main__":
    sys.exit(main())
