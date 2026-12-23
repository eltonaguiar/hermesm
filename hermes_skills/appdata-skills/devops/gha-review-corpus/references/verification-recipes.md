# Verification recipes

Copy-paste checks that answered "is this fix real?" without burning API quota or trusting a badge.
Run them from `execute_code` with Python; each is self-contained.

## 1. Is the failing sha actually on main?

```python
c = gh("api", f"repos/{REPO}/compare/{merge_sha}...{failing_sha}",
       "--jq", '{status:.status,ahead:.ahead_by,behind:.behind_by}')
# diverged + behind_by>0  -> the run is on an abandoned branch; it says nothing about main
g = gh("api", f"repos/{REPO}/compare/{merge_sha}...main", "--jq", '{status:.status,behind:.behind_by}')
# behind 0 -> merge_sha is main's tip (or main moved forward with unrelated commits)
```

Then fetch the edited path at the failing sha and confirm the fix is absent:

```python
gh("api", f"repos/{REPO}/contents/{path}?ref={failing_sha}", "-H", "Accept: application/vnd.github.raw")
```

## 2. Prove a workflow fix by dispatching, not by watching push runs

```python
gh("workflow", "run", "<file>.yml", "--repo", REPO, "--ref", "main")
# poll every 20 s; the run's event must be workflow_dispatch and head_sha must be the merge commit
gh("run", "list", "--repo", REPO, "--workflow", "<file>.yml", "--limit", "2",
   "--json", "databaseId,status,conclusion,createdAt,headSha,event")
```

"success" only counts when `headSha` is the merge commit — a push run may have been cancelled by
`cancel-in-progress`, and a branch run proves nothing.

## 3. Duplicate top-level key scan (the check PyYAML will not do)

```python
from collections import Counter
keys = [l.split(":")[0] for l in open(path).read().splitlines()
        if l and not l[0].isspace() and ":" in l]
dups = {k: v for k, v in Counter(keys).items() if v > 1}      # must be empty
jobs = yaml.safe_load(open(path).read()).get("jobs")          # must be a populated dict, not []
```

`yaml.safe_load` silently keeps the last duplicate, so a parse-OK result proves nothing about
whether GitHub will load the file. `jobs: []` + `log not found` on a run is the same defect seen
from the other end.

## 4. Actionlint as the authority on workflow validity

```bash
./actionlint -no-color -shellcheck= .github/workflows/*.yml
```

It reports `key "env" is duplicated in workflow. previously defined at line:N,col:1 [syntax-check]`.
If actionlint is not installed locally, run it on a run's log instead — the workflow-lint job prints
the same message, so a red lint run on your sha tells you the file is invalid before you debug a step.

## 5. Endpoint probe loop (no GitHub quota, ~10 requests)

```python
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131 Safari/537.36"}
for name, url in tests:
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=15)
        print(200, name, r.read(80))
    except Exception as e:
        print(getattr(e, "code", type(e).__name__), name)
```

Read the result as: **404 = this path is gone**; **410 = the whole host is retired** (every sibling
route returns 410 too — check two more before concluding); **timeout = unreachable from here**, which
is not the same as dead for the runner; **451 / 403 from the runner while the same URL returns 200
from your host = the runner is geo-blocked**, not a bad key. Binance Futures answers 451 (jurisdiction)
and Bybit 403 from GitHub-hosted runners while both return 200 locally. No credential and no retry
changes that; the fix is a permitted data source or dropping the leg from CI. Confirm by reading a
log line near the failure — the code often already says "geo-blocked" explicitly. Grep `tests/` for the literal before editing: a dead URL is
often a deliberate fixture asserting that the tracker classifies 404s.

## 6. Run one failing test before touching its subject

```bash
python -m pytest tests/<file>.py::<test_name> -q     # then the whole file
```

If the single test fails but its assertion text disagrees with the code's current output, read both
sides before editing: a half-updated test (verdict string updated, HTML assertion not) is common right
after a related merge, and the correct fix may be in the renderer rather than the assertion.

## 7. Push a corpus change without fighting the shared clone

```bash
git -C <clone> fetch origin main --depth 1
git -C <clone> checkout -B <branch> origin/main      # never build on whatever branch the clone was left on
git -C <clone> add <paths> && git -C <clone> commit -m "..."
git -C <clone> push -u origin <branch> --no-verify
```

A long-lived clone in a shared scratch dir is routinely parked on another branch or carries other
agents' uncommitted files; `git status --porcelain` before checkout, and if it is dirty use a fresh
shallow clone rather than resetting someone else's work. `--depth 1` is fine for applying a diff, but
breaks `git merge-tree` ("refusing to merge unrelated histories") — use the compare API for conflict
reality instead.

## 8. Literal-credential scan (what a log review structurally cannot find)

A green run says nothing about a secret committed in the file. Scan the workflow text, not the logs:

```python
KEY  = re.compile(r"[?&](?:key|api_key|apikey|token|auth|access_token)=([A-Za-z0-9_\-]{6,})", re.I)
CRED = re.compile(r"://([^/\s:@]{2,}):([^/\s@]{3,})@")
for p in glob.glob("<repo>/.github/workflows/*.yml"):
    for i, l in enumerate(open(p, encoding="utf-8", errors="replace").read().splitlines(), 1):
        if l.strip().startswith("#"):            # a comment is not a credential
            continue
        for m in KEY.finditer(l):
            v = m.group(1)
            if "$" in v:                          # ${{ secrets.X }} / ${VAR} interpolation
                continue
            print(os.path.basename(p), i, v[:6] + "...")
```

**Group by VALUE, not by site** — the same gate key is typically reused across dozens of workflows,
so the report is `4 distinct values / 58 sites / 16 workflows`, which is what makes the fix mechanical
(one secret, N replacements) instead of 58 judgement calls.

Exclusions that otherwise produce mostly noise:

- `https://x-access-token:${{ secrets.GITHUB_TOKEN }}@github.com` (correct interpolation, ~25 files here).
- Values containing `$`, and placeholders like `true`/`all`/`none`.
- Query params that are **actions**, not secrets: `?action=scan` matches a naive `token|key=` pattern
  only if you widen it — keep `action` out of the alternation.

Distinguish what was found: a query-string gate on the project's **own** endpoint is a public-API
access issue (callers must be trusted); a leaked **provider** key (exchange, LLM, FTP) is a money/
access incident. The fix shape differs — the endpoint gate needs `env: K: ${{ secrets.X }}` plus
`"...?key=$K"` indirection (so it is also absent from the runner's command line), while a provider key
needs rotation first, code second. Never paste the value into the report, the PR body, or COMS; cite
`file:line` and the first 6 characters.

## 9. Working when the REST quota is 0

`core 0/5000` blocks every `gh api` / `gh pr` call but **not** `git push`: pushes authenticate with the
same credential over git's transport and do not draw on the REST budget. So the productive shape is:
fetch → branch → commit → push, and open the PRs (with `gh api -X POST .../pulls --input <json>`)
when the hour resets. Read the reset with `gh api rate_limit --jq '.resources.core'` before deciding.
Everything genuinely local — YAML scans, log greps in the corpus, endpoint probes, `pytest` — keeps
working and is usually where the findings are anyway.

## 10. Reader-before-writer (missing_file) chain

`missing_file` findings almost never mean "the reader has a bug". Walk the chain in this order; the first
three steps each kill a plausible-but-wrong fix in under a minute.

```python
# 1. which workflows hit it, and on which filename
db = sqlite3.connect("file:<tracker>.sqlite3?mode=ro", uri=True)
db.execute("SELECT workflow, sample FROM findings WHERE category='missing_file'")
# aggregate the basename out of each sample -> one filename usually dominates
```

2. **Is the read still enabled?** Grep the consumer's path table — a prior fix is often a commented-out
   line, and the findings then describe history only (`# "ml_bg_a": "ml_battleground/system_a_filter/data/active_picks.json"`).
3. **Does the producer write that exact filename?** Grep the producer for the literal. A scanner that
   emits `{"active_picks": [...]}` *inside* `dashboard.json` never creates `data/active_picks.json`, so
   the path can only ever 404 — the consumer must read `dashboard.json` instead.
4. **Is the path even committable?** A cross-workflow handoff goes through the repo, so an ignored path
   means the producer's output never reaches the consumer's checkout. Probe with a real file — do not
   reason about pattern order:

```python
open(probe_path, "w").write('{"probe":1}')
subprocess.run([GIT, "-C", repo, "status", "--porcelain", "--ignored", "--", rel])  # '!!' = ignored, '??' = committable
os.remove(probe_path)
```

   `git check-ignore -v` is not reliable enough here: it can print a negation pattern (`!path`) and still
   exit 0, which reads as "ignored by the un-ignore rule". The probe answers the question git will actually
   act on. A global `**/data/<file>.json` ignore plus a partial `!` re-include list is the usual shape; the
   re-include list must name the path, and it must be extended in the SAME commit that re-enables the read.
5. **Can the producer fail silently?** A step wrapped as `cmd 2>&1 || echo "Approach X failed"` makes a
   crash indistinguishable from "no signals today": the run stays green, no `failed` line appears, and the
   consumer reads an absent file. Grep the producing workflow for `|| echo` / `|| true` around the scanner
   before concluding the producer "works but finds nothing".

Report the cause per workflow, not per marker: one filename with 122 occurrences usually reduces to 3-4
workflows and, once traced, to 1 fixed + 3 live causes. Verify each cause against current `main` files,
never against the plan's marker totals.

## 11. Coverage ledger ("is every workflow actually reviewed?")

A review is not coverage until you can name the unreviewed set. Join the three independent layers and
tag each row with `meta.json.kind`:

```python
rows = []   # slug, kind, triggers, evidence_verdict, evidence_markers, static_verdict, static_p1, static_p2
# evidence_verdict from reports/evidence-reviews-<date>.csv, static_verdict from the rule scan
active = [r for r in rows if r["kind"] == "active"]
```

Then define the end state explicitly, because three whole categories are legitimately unreviewable:

- `workflow_call` helpers never trigger themselves — they cannot have run evidence, and their
  correctness is the calling workflow's.
- `workflow_dispatch`-only workflows with no recorded run are `NEVER_RAN`, which is a finding in itself
  (prove once manually or delete) but not a missing review.
- residue (`disabled` / `retired` / `draft`) needs no review.

So "every active, runnable workflow has an evidence review" is the finish line — quote the ACTIVE column,
name the exceptions with their reason, and keep the ledger as the artifact that proves it. Re-derive it
at the end of each loop rather than trusting an earlier count.

## 12. Rate-limit concentration and API arithmetic

A `rate_limited` class is almost never "N workflows need retries". Measure concentration before touching anything:

```python
# per workflow: count 429-ish lines, and whether any of them mention a retry attempt
RL    = re.compile(r"\b429\b|rate.?limit|too many requests", re.I)
RETRY = re.compile(r"retry|retrying|backoff|sleep|cooldown", re.I)
```

Two numbers decide the work: the **top workflow's share** (a 94% share means the class is one producer, not forty) and
the **retry share** (0% means nothing is being retried, so "rate limited" is really "skipped"). Then count the calls:

```
calls_per_run = requests_per_item x items_per_run        # e.g. 2 x ~500 = ~1,000
provider_ceiling = rpm x minutes_in_run                  # e.g. 60/min x 35 min = 2,100
```

If `calls_per_run` approaches or exceeds the ceiling, the 429s are arithmetic. Two fixes, in this order:

1. **Bulk endpoint.** Most providers offer one call for the whole window (a date range, a market, a symbol list) —
   fetch it once, cache it in a module dict, and have the per-item path read the cache first. `fetch_batch()` should
   prime the cache once, so an N-item batch costs 1 bulk call + N cheap calls instead of 2N.
2. **Pace the endpoint that has no bulk form.** A monotonic-timestamp guard that sleeps to keep a minimum interval
   (`env EARNINGS_HTTP_MIN_INTERVAL_S`, default ~1.05 s = 57/min) is what actually prevents the wall; retries without
   pacing just re-hit it.

Prove it with a test that counts requests, not with a code reading:

```python
def test_fetch_batch_primes_in_one_call(...):
    f.finnhub._http_get = fake_get          # records URLs
    f.fetch_batch(["AAPL", "MSFT"])
    bulk = [u for u in calls if "calendar/earnings" in u]
    assert len(bulk) == 1 and "symbol=" not in bulk[0]
```

Run the whole family of tests for the module before pushing — these fetchers have sibling suites (filter, loader,
wrapper) that import the same shapes.

## 13. Is the published page showing this round's work?

The GHACTIONS site is `index.html` at the repo root: hand-maintained static HTML, no generator, no manifest behind it
(the only fetch is a log-viewer JSON). Corpus artifacts therefore do **not** appear on it by themselves.

```python
html = urllib.request.urlopen("https://<org>.github.io/GHACTIONS/").read().decode()
missing = [name for name in my_artifact_filenames if name not in html]   # non-empty = drift
```

Fix: insert one `<section>` before `</main>` listing the round's artifacts with a one-line "what it establishes" each,
including the standing warning to quote the *active* column rather than totals. Verify from the committed blob, not the
worktree (`git show HEAD:index.html`), that every filename is present and the table row count is right; then push a
branch — the page is peer-edited, so never rewrite whole sections.

Drift is structural, not a one-off: because the page is hand-edited, every review round re-creates it. Say so to its
owner and suggest a small generator over `reports/*.md`; do not unilaterally replace a shared page with generated
output.

### 13b. Derive the numbers, then prove the JS computes them

Headline numbers on the page should be derived from the data file it already fetches, not typed. Extract the page's own
script and run it with no browser — `node --check` only proves it parses, which a script that silently sets nothing also
does:

```javascript
// harness.js <extracted-script.js> <data/workflows.json>
const fs = require('fs');
const js = fs.readFileSync(process.argv[2], 'utf8');
const payload = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
const els = {};
const mk = id => ({ id, textContent: '', innerHTML: '', attrs: {}, setAttribute(k, v) { this.attrs[k] = v; } });
['c-total-min', 'c-sched', 'c-active', 'c-nosched-active', 'c-hero-sub', 'c-def-nums'].forEach(i => els[i] = mk(i));
global.document = { getElementById: id => els[id] || null };
global.fetch = () => Promise.resolve({ ok: true, json: () => Promise.resolve(payload) });
eval(js);
setTimeout(() => { for (const k in els) console.log(k, els[k].textContent || els[k].innerHTML, els[k].attrs['data-derived']); }, 60);
```

Extract the block by its own comment marker (`re.search(r"<script>\n(/\* Health-summary.*?)</script>", html, re.S)`) so a
second `<script>` does not get mixed in. Two rules make the result trustworthy:

- Assert the **count** of elements that came back `data-derived="1"` equals the number of ids you wired — a harness that
  prints a few blanks otherwise reads as a partial pass.
- Compare the values to the payload computed independently in Python, not to the static fallback: if the fallback and the
derived value happen to agree, the test proved nothing.

Then verify the **deployed** page in a browser and check the same ids carry the same values, because the harness proves
the logic and only the live fetch proves the rollout. Expect Pages to lag: poll with a cache-buster query every ~20 s
until the new ids appear (one deploy needed three polls). A correct-but-incomplete first fix shows up exactly here —
derived cards reading the new numbers with the hand-typed hero card above them still reading the old one.

## 14. Authoring a corpus consistency gate (record vs artifact, with a fixture self-test)

The corpus has three surfaces that must agree: the **record** (`{INDEX.json}` rows, which are copied from
`WORKFLOWS/<slug>/meta.json`), the **artifact** (`WORKFLOWS/<slug>/latest/workflow.yml`), and the **page data**
(`data/workflows.json`). Gate (1) record↔review and (2) page↔record usually exist; the missing one is usually
record↔artifact, because nothing parses the YAML back.

### 14a. Parse `on:` without being fooled by YAML 1.1

```python
ON_KEY = re.compile(r"^\s*(?:'on'|"on"|on|'true'|"true"|true)\s*:", re.I)

def strip_comment(line):
    out, q = [], None
    for ch in line:
        if q:
            out.append(ch); q = None if ch == q else q
        elif ch in "'\"":
            q = ch; out.append(ch)
        elif ch == "#":
            break
        else:
            out.append(ch)
    return "".join(out)
```

A bare `on` is boolean `True` in YAML 1.1, so a third of stored workflow files carry the key quoted (`'on':`) and a
`^on:` regex finds no block — reporting a plainly present trigger as **missing**, the exact failure the gate was
written to catch, inverted. Count crons with `^\s*-?\s*cron\s*:` on **comment-stripped** text; a commented-out
schedule otherwise inflates the count (15 false mismatches → 1 true one).

### 14b. Give the tool a `--root` so the self-test never touches the real corpus

```yaml
- name: Self-test (the gate must reject a record that contradicts its own YAML)
  run: |
    set -euo pipefail
    tmp="$(mktemp -d)"
    d="$tmp/eltonaguiar/<repo>"
    mkdir -p "$d/WORKFLOWS/x/latest"
    printf "name: X\n'on':\n  push:\n  schedule:\n    - cron: '0 * * * *'\n" > "$d/WORKFLOWS/x/latest/workflow.yml"
    printf '{"workflows": [{"slug": "x", "triggers": ["push"], "crons": 0, "workflow_state": "active"}]}' > "$d/INDEX.json"
    if python3 tools/<gate>.py --root "$tmp"; then
      echo "::error::gate passed a record that contradicts the YAML beside it"; exit 1
    fi
```

Two rules: the self-test runs **before** the real check (a green second step otherwise proves nothing about a check
that silently stopped working), and the tool resolves its repo dir from `--root` rather than `__file__`, so proving
the gate fires never means corrupting the corpus first. Report unparsable / missing-YAML rows as **skipped**, never
as passing.

### 14c. Rewriting a data file a page fetches

```python
old = json.loads(subprocess.run([GIT,"-C",R,"show",f"{sha}:data/workflows.json"],capture_output=True,text=True).stdout)
idx = json.load(open(INDEX, encoding="utf-8"))
assert sorted(old) == sorted(idx)                      # top-level key parity, both directions
assert {k for r in old["workflows"] for k in r} == {k for r in idx["workflows"] for k in r}
open(PAGE_DATA,"w",encoding="utf-8",newline="\n").write(json.dumps(idx, indent=1, sort_keys=True) + "\n")
```

A page data file is a **document**, not a row list: it carries `counts`/`verdicts`/`quadrants`/`event_types`/
`cost_totals` that the renderer reads. Writing back a filtered list of rows silently drops all of them, and the
comparison gate then dies on `TypeError: list indices must be integers` rather than naming the drift. Copy the whole
document once key parity holds; that makes page↔record agreement structural instead of a hand-maintained promise.

### 14d. Whole-repo consumer search ("nobody reads this output")

```python
import urllib.parse, json, subprocess
q = '"market_analysis.json"'
url = f"/search/code?q={urllib.parse.quote(q)}+repo:{REPO}"
d = json.loads(subprocess.run(["gh","api",url],capture_output=True,text=True).stdout)
```

- `-f q=...` on the GET returns nothing useful — URL-encode the query into the path instead.
- Search the **exact literal with extension and quotes**. A bare stem (`regime_cache`) returned 22 hits, **19 of them a
  Python variable** of the same name; the quoted filename returned 6, of which 4 were real (writer, two readers, its
  own workflow).
- Classify every hit: writer / reader / docs / backup / its-own-workflow. "Its own workflow" and `.bak` copies are not
  consumers, and neither is a docstring usage example.

### 14e. Verification checklist before claiming a gate landed

1. Tool exits 0 on the real corpus, and prints `compared=N, mismatched=0, skipped=0` — a nonzero skipped count means
   part of the corpus is unverified, not clean.
2. Fixture self-test exits **1** with the expected `::error::`, and exits 0 after the fixture is corrected.
3. Baselines: green on recorded debt, red on new drift, and an unparsable baseline exits non-zero.
4. The CI run on the landed sha shows **your step**, not just a green job — `skipped` is not `passed`.
5. Baseline `why` says what it is: a ledger entry, not a clean bill.

### 14f. Counting published artifacts (the page's evidence claims)

A page that states how much evidence the corpus holds is making a claim about the **repository**, so the numbers must
come from tracked paths, not from the directory you happen to be sitting in.

```python
def tracked(ROOT, rel):
    out = subprocess.run([git_exe(), "-C", ROOT, "ls-files", "-z", "--", rel],
                         capture_output=True, text=True, timeout=600).stdout
    return [p for p in out.split("\0") if p]

files = tracked(ROOT, rel_repo)
logs      = [f for f in files if f.lower().endswith((".gz", ".log"))]
log_dirs  = {p.split("/")[1] for p in logs if p.split("/")[:3][0] == "runs" and p.split("/")[2] == "logs"}
yaml      = [f for f in files if f.endswith("latest/workflow.yml")]
run_json  = {p.split("/")[-1] for p in files if p.split("/")[-1].startswith("run_") and p.endswith(".json")}
prs       = {p.split("/")[1] for p in files if p.split("/")[0] == "PRS" and len(p.split("/")) > 2}
```

Rules that make the output trustworthy:

- **Tracked only.** `PRS/` held 39 directories on disk and `git ls-files` tracked three entries; publishing 39 put
  evidence on a public page that nobody could clone. Untracked looks identical to published until you count it.
- **Publish with its basis** (`"basis": "git-tracked files only"`) and keep the counting definitions in the tool's
  docstring — `logs = *.gz/*.log anywhere`, `log_folders = runs/<slug>/logs dirs containing one`, `run_json =
  distinct basenames`, `review_docs = everything under reviews/`. A count without a definition is not a number, and
  the same "how many non-scheduled" question had three different answers on one page because of it.
- **`--check` exits 1 on any recorded≠measured field**, printing `field recorded X measured Y`, and the build runs it
  rather than letting the page publish a stale figure.
- **Self-test both directions inside a real repo:** `git init`, config an identity, commit a base tree, `--write`,
  `--check` → 0; then add a file and **commit** it → `--check` must exit 1; finally add a file and **do not commit**
  it → `--check` must stay 0. The uncommitted arm is the one that proves the tool reads what the check reads; a
  self-test that only mutates the worktree passes against a directory walker.
- **Expect the first CI run to catch your own measurement.** It did: `pr_folders recorded 39 measured 1`. A gate that
  never contradicts its author on first run has probably not been pointed at anything real.

Portability detail for any tool that shells out to git: try `CORPUS_GIT`, then PATH, then the standard Windows install
path, and remember the first that answers `git --version`. A host shell may have a wrapper on PATH that raises
`PermissionError` while a CI runner needs plain `git`, and the tool has to work in both.

### 14g. Producer -> consumer map for a portfolio of workflows ("where does the output go?")

Answers "do these workflows provide value / does the output reach the dashboard" with a population, without reading
every workflow's body. Scope the portfolio by name first, then test only the paths each one commits.

```python
FIN = re.compile(r"pick|signal|scan|portfolio|trade|pnl|crypto|stock|equit|forex|bond|commodit|futures|market|alpha|predict|price|ohlcv|regime", re.I)
for fn in glob.glob(f"{WFD}/*.yml"):
    t = open(fn, encoding="utf-8", errors="replace").read()
    adds = set()
    for m in re.finditer(r"git add ([^\n;&|]+)", t):
        for tok in m.group(1).split():
            tok = tok.strip("'\"")
            if tok.startswith("-") or any(c in tok for c in "*?$") or tok in ("-A", ".", "This"):
                continue                      # flags, globs and `2>/dev/null` are not paths
            adds.add(tok)
```

Then a path is consumed if its **basename** appears in an ingest module, the page template/JS, or a workflow YAML
**other than its own**:

```python
def consumers(path, own_file):
    b = os.path.basename(path.rstrip("/"))
    hits = ["ingest/page"] if b and b in module_text else []
    hits += [fn for fn, t in wf.items() if fn != own_file and b and b in t]
    return hits
```

Rules learned the hard way:

- **Exclude the producer from its own search.** Without it every output looks consumed (measured: 40 of 40), because
  the producing workflow's `git add` names the file. The first run of this test returned "0 unread" for that reason.
- **A `git add` path is a declaration, not a delivery.** Three of six sampled paths did not exist in the repository at
  all, so the workflow `git add`s a file that is never created — probe `contents/<path>` (or `git ls-files`) before
  counting an output as real.
- **Read the file, do not infer from its size.** A 189-byte JSON is not noise when it says
  `{"total_raw": 0, "quality": 0, "status": "EMPTY", "symbols_tracked": 35, "strategies_run": 12}` — that is a scanner
  proving it ran and found nothing. Likewise `{"total_raw": 17, "quality": 0, "live_performance_note": "Live WR: 29.9% ... gate now
  blocks high-vol spikes"}` is a *working* gate. Both are different defects from "real rows, no reader".
- **Cover the trees you do not hold.** A sparse checkout omits whole directories, so confirm the strongest cases with
  `gh api '/search/code?q="<file>"+repo:OWNER/REPO'`; a producer plus docs and no reader is a real orphan, while a hit in
  `tools/*_index.py` means the file is at least catalogued.
- **Check for prior art before reporting the class as new.** `docs/ORPHAN_PAYLOAD_SCAN.md` had already found 43 orphan
  files and 17 systems active-but-not-in-dashboard months earlier, and named one of them for integration; it stayed
  unactioned because a file count has no owner. Cite the earlier scan, state what is still open, and add the producer
  attribution it lacked.
- **Report per case, never as one number.** The recommendation differs by shape: integrate the ones carrying rows, stop
  the scheduled commits for the ones emitting `[]`, do not touch a gate that is refusing rows on a bad win rate, and
  delete the `git add` lines for paths that never materialise.
