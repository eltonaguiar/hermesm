# Publishing the canonical hub library to origin/main (checked recipe)

Use when the host's regenerated `strategies.html`/`strategies_hub.json` (or new submissions) are absent from origin/main and the goal is to expose the library on GitHub and on the local `localhost:8099` service.

## 1. Check the three states before doing anything

```bash
# (a) host regen — authoritative; usually ahead of origin/main
ssh -i <KEY> eaguiar2015@gx10-c9b9.local "grep -o 'data-t=\"library\"[^>]*>' docs/strategy_hub/strategies.html | head -1"
# (b) origin/main
cd <clean_local_repo>
git fetch origin main
git show origin/main:docs/strategy_hub/strategies.html | grep -c 'tp-library'
# (c) local service — compare size + md5 of what it actually serves
curl -s http://localhost:8099/strategies.html -o "C:/Users/zerou/AppData/Local/Temp/live.html"
md5sum "C:/Users/zerou/AppData/Local/Temp/live.html"
```

## 2. Stage the canonical files locally

```bash
ssh -i <KEY> eaguiar2015@gx10-c9b9.local \
  "cd ~/findtorontoevents_antigravity.ca && cp docs/strategy_hub/strategies.html docs/strategy_hub/strategies_hub.json /tmp/"
scp -i <KEY> <host>:/tmp/strategies.html <host>:/tmp/strategies_hub.json <staging_dir>/
```

Copy each submission file present on the host but absent from main (`comm -13 <(git ls-tree origin/main --name-only docs/strategy_hub/submissions/ | sort) <(git ls-tree HEAD --name-only docs/strategy_hub/submissions/ | sort)`).

## 3. Commit on a clean side branch, merge via PR

```bash
git checkout -b feat/library-canon-$(date +%F) origin/main
cp <staging_dir>/* docs/strategy_hub/ docs/strategy_hub/submissions/  # only the intended files
git add docs/strategy_hub/strategies.html docs/strategy_hub/strategies_hub.json docs/strategy_hub/submissions/<missing>.json
git commit -m "feat(strategy-hub): publish canonical library regen + N submissions"
git push -u origin <branch>
gh pr create --base main --head <branch> --title ... --body ...
# wait for checks; UNSTABLE means pending, not failure
gh pr checks <n>           # poll until pass/fail
gh pr merge <n> --merge --delete-branch
```

## 3b. A failing check is not necessarily yours — verify against origin/main first

If a check fails on your PR, determine whether your diff could have caused it before editing anything:

```bash
# your PR touches none of the failing path? show the drift exists on main independently:
git ls-tree origin/main --name-only -r | grep -c '^<dir>/.*\.json$'   # e.g. reports/*.json
# and read the failing test's own assertion/error text — pinned-count tests usually say
# "re-measure and update <PIN>" when artifacts were legitimately added
```

- The repo's own bot auto-commits land artifacts (e.g. `reports/*.json`) on main continuously; pinned-count tests (`PARSED_ARTIFACT_COUNT`-style) then fail on every PR even when your diff touches none of that directory. Confirm with `git ls-tree origin/main` (the count already drifted on main) and `git diff origin/main...HEAD -- <that directory>` (empty).
- Fix only per the test's own remediation contract: re-measure the pin and bump it in a separate small commit on the PR branch, with a comment citing what grew and when. Do not modify the code under test to dodge the failure.
- Detach the pin bump from the library files: two commits, two titles — the pin bump is CI hygiene, not content.

## 4. Verify after merge

```bash
git fetch origin main && git show origin/main:docs/strategy_hub/strategies.html | grep -c 'tp-library'
curl -s http://localhost:8099/code/docs/strategy_hub/strategies_hub.json -o "C:/Users/zerou/AppData/Local/Temp/hub.json"
python3 -c "import json;d=json.load(open(r'C:\Users\zerou\AppData\Local\Temp\hub.json'));rows=d if isinstance(d,list) else d.get('strategies',d.get('rows',[]));print(len(rows));print({s:sum(1 for r in rows if r.get('status')==s) for s in set(r.get('status') for r in rows)})"
```

Row count + status ladder from the JSON is the proof of integration; the HTML anchor alone is not.
