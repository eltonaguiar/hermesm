"""Scan every workflow for the defect classes that actually cause red builds.

Zero API calls: reads a local checkout of .github/workflows and reports the patterns that
have cost real hours on busy repos. Run it before opening the Actions UI.

    python scan_workflow_antipatterns.py .github/workflows [secret_names.txt]

Classes detected:

  UNSAFE_PUSH     `git push` with no safe_push.sh / safe_commit_push.sh anywhere in the file.
                  On a repo that takes pushes every few seconds this is rejected and the
                  retry hangs.
  REBASE_HANG     `git pull ... --rebase ... --autostash` inside the file. On a shallow
                  clone the rebase cannot resolve and blocks until the job timeout, so the
                  run is recorded as `cancelled`, not `failure`.
  MERGE_LOOP      a `for i in <5+ numbers>` loop around a git pull/merge. A deterministic
                  conflict fails identically on every attempt; one such loop turned a job
                  into a 1h14m run that still failed.
  NO_EMPTY_GUARD  `git commit` without `diff --cached --quiet`, `--allow-empty`, or an
                  explicit "nothing to commit" check. Exits 1 whenever the job produced no
                  changes. Expect false positives - some files guard with other phrasings.
  MISSING_SECRET  `secrets.X` not present in the provided secret-name list. Optional in many
                  files (they warn-and-skip), so report it as a lead, not a verdict.

secret_names.txt is one name per line, e.g. from:
    gh secret list --repo $R --json name --jq '.[].name'
Use that command, NOT /repos/$R/actions/secrets - that endpoint paginates at 30 and makes
real secrets look absent.
"""
import re
import sys
from pathlib import Path

WF = Path(sys.argv[1])
SECRETS = set()
if len(sys.argv) > 2:
    SECRETS = {l.strip() for l in Path(sys.argv[2]).read_text().splitlines() if l.strip()}

PUSH_ANY = re.compile(r"git push", re.M)
SAFE = re.compile(r"safe_push\.sh|safe_commit_push\.sh")
REBASE_LOOP = re.compile(r"git pull[^\n]*--rebase[^\n]*--autostash")
MERGE_LOOP = re.compile(r"for i in (?:[0-9]+ ){4,}[0-9]+;?")

findings = {k: [] for k in
            ("UNSAFE_PUSH", "REBASE_HANG", "MERGE_LOOP", "NO_EMPTY_GUARD", "MISSING_SECRET")}

files = sorted(WF.glob("*.yml")) + sorted(WF.glob("*.yaml"))
for f in files:
    txt = f.read_text(encoding="utf-8", errors="replace")
    name = f.name

    if PUSH_ANY.search(txt) and not SAFE.search(txt):
        findings["UNSAFE_PUSH"].append(name)
    if REBASE_LOOP.search(txt):
        findings["REBASE_HANG"].append(name)
    if MERGE_LOOP.search(txt) and re.search(r"git (?:pull|merge)", txt):
        findings["MERGE_LOOP"].append(name)
    if "git commit" in txt and not re.search(
            r"diff --cached --quiet|--allow-empty|nothing to commit", txt):
        findings["NO_EMPTY_GUARD"].append(name)
    if SECRETS:
        for s in sorted(set(re.findall(r"secrets\.([A-Za-z_][A-Za-z0-9_]*)", txt))):
            if s not in SECRETS and s != "GITHUB_TOKEN":
                findings["MISSING_SECRET"].append(f"{name} -> {s}")

print(f"workflows scanned: {len(files)}")
print(f"known secret names: {len(SECRETS) or 'not supplied'}\n")
for k, v in findings.items():
    uniq = sorted(set(v))
    print(f"=== {k}: {len(uniq)} ===")
    for item in uniq[:20]:
        print(f"   {item}")
    if len(uniq) > 20:
        print(f"   ... +{len(uniq) - 20} more")
    print()

print("Order of repair: REBASE_HANG and MERGE_LOOP first (they hang and burn the cap), "
      "then UNSAFE_PUSH, then sample-verify NO_EMPTY_GUARD before bulk-editing it.")
