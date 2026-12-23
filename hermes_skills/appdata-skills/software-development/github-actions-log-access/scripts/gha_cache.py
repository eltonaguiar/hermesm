#!/usr/bin/env python3
"""Cheap GitHub-Actions lookups: GraphQL for per-commit check state, disk cache for REST.

Why: REST core and GraphQL are separate 5,000/hour buckets, and a log/run sweep exhausts REST
while GraphQL stays idle. Check state is a check-run question, so it costs ONE GraphQL point per
commit instead of a REST call per commit.

  python gha_cache.py rate
  python gha_cache.py checks <owner/repo> <sha> [<sha> ...]
  python gha_cache.py runs   <owner/repo> [--per-page 60] [--ttl 300]

REST responses are cached under %LOCALAPPDATA%\\hermes\\cache\\gha with a TTL, so a re-audit inside
the TTL costs zero calls (verified: second `runs` prints cache_hit=True). Logs are NOT fetched
here - download once with `gh run view <id> --log-failed > file` (or the run-zip endpoint) and
analyse the file.

Shell hygiene on Windows: call this with an absolute interpreter path and with PYTHONPATH /
PYTHONHOME removed from the child env, or python can fail at load (0xc0000142) instead of running.
"""
from __future__ import annotations
import hashlib, json, os, subprocess, sys, time

CACHE = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "hermes", "cache", "gha")
os.makedirs(CACHE, exist_ok=True)

QUERY = ("query($o:String!,$n:String!,$sha:String!){rateLimit{cost remaining} "
         "repository(owner:$o,name:$n){object(expression:$sha){... on Commit{"
         "checkSuites(first:20){nodes{app{name} status conclusion "
         "checkRuns(first:50){nodes{name conclusion}}}}}}}}")


def gh(args, timeout=180):
    p = subprocess.run(["gh"] + args, capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        raise SystemExit("gh failed: " + (p.stderr or p.stdout)[:300])
    return p.stdout


def rate():
    return json.loads(gh(["api", "rate_limit"]))["resources"]


def checks(repo, shas):
    owner, name = repo.split("/")
    out = {}
    for sha in shas:
        raw = gh(["api", "graphql", "-f", "query=" + QUERY,
                  "-f", "o=" + owner, "-f", "n=" + name, "-f", "sha=" + sha])
        d = json.loads(raw)["data"]
        obj = ((d.get("repository") or {}).get("object") or {})
        suites = ((obj.get("checkSuites") or {}).get("nodes") or [])
        rows = []
        for su in suites:
            for run in ((su.get("checkRuns") or {}).get("nodes") or []):
                rows.append({"name": run.get("name"), "conclusion": run.get("conclusion"),
                             "app": (su.get("app") or {}).get("name"), "suite_status": su.get("status")})
        out[sha] = {"cost": d["rateLimit"]["cost"], "remaining": d["rateLimit"]["remaining"], "checks": rows}
    return out


def runs(repo, per_page=60, ttl=300):
    key = "runs:%s:%d" % (repo, per_page)
    path = os.path.join(CACHE, hashlib.sha256(key.encode()).hexdigest()[:24] + ".json")
    if os.path.exists(path) and time.time() - os.path.getmtime(path) < ttl:
        return json.load(open(path, encoding="utf-8")), True
    data = json.loads(gh(["api", "repos/%s/actions/runs?per_page=%d" % (repo, per_page)]))
    json.dump(data, open(path, "w", encoding="utf-8"))
    return data, False


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    mode = argv[1]
    if mode == "rate":
        r = rate()
        print(json.dumps({"core": r["core"], "graphql": r["graphql"]}, indent=1))
        return 0
    if len(argv) < 3:
        print(__doc__)
        return 2
    repo = argv[2]
    if mode == "checks":
        shas = argv[3:]
        if not shas:
            print("checks needs at least one sha")
            return 2
        for sha, v in checks(repo, shas).items():
            print("%s cost=%s remaining=%s checks=%d" % (sha[:8], v["cost"], v["remaining"], len(v["checks"])))
            for c in v["checks"][:8]:
                print("    %-46s %-10s %s" % ((c["name"] or "")[:46], c["conclusion"], c["app"] or ""))
        return 0
    if mode == "runs":
        per, ttl = 60, 300
        rest = argv[3:]
        i = 0
        while i < len(rest):
            if rest[i] == "--per-page" and i + 1 < len(rest):
                per = int(rest[i + 1]); i += 2
            elif rest[i] == "--ttl" and i + 1 < len(rest):
                ttl = int(rest[i + 1]); i += 2
            else:
                i += 1
        data, hit = runs(repo, per, ttl)
        wrs = data.get("workflow_runs", [])
        print("runs=%d cache_hit=%s" % (len(wrs), hit))
        for r_ in wrs[:5]:
            print("  %s %-9s %s %s" % (r_["created_at"], str(r_.get("conclusion")), r_["head_sha"][:7], r_["name"][:40]))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
