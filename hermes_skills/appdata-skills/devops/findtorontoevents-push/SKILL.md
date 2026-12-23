---
name: findtorontoevents-push
description: Use when landing a commit on findtorontoevents main.
---

# Landing a commit on findtorontoevents_antigravity.ca main

Repo: `C:/Users/zerou/findtorontoevents_repo` (remote `eltonaguiar/findtorontoevents_antigravity.ca`).
It commits to main from automation continuously — measured once as a **median gap of 10 s** (173 commits/hour
over the last 40 commits, 27 of them from `github-actions[bot]`), so a plain `push` loses the race almost
always. Re-measure rather than quoting a number from an older session: `gh api
"repos/<o>/<r>/commits?per_page=40"` and take the median of consecutive `committer.date` deltas.

Clone layout on this host (checked 2026-12-08): a full clone with working hooks lives at
`C:/Users/zerou/repos/findtorontoevents_antigravity.ca`; `C:/Users/zerou/findtorontoevents_antigravity.ca`
is a placeholder on an unborn `master` (no commits, `git status` refuses) — do not edit there.

### The unborn-HEAD placeholder: how it traps you, and the index-only repair

That placeholder has real files and a populated `.git`, so nothing about it looks broken until you try to
branch. The trap has three layers, and the middle one is silent:

1. `git checkout -B <new> origin/main` **aborts** with `The following untracked working tree files would be
   overwritten by checkout` (thousands of paths). It does not switch, and because the rest of a chained
   script still runs, the next `git add` stages your file into a repo whose HEAD has **no commits**. `rev-parse
   --abbrev-ref HEAD` then prints the bare string `HEAD` and `git log` says `your current branch 'main' does
   not have any commits yet` — a commit here can never be pushed and the failure names nothing useful.
2. **Never "fix" it with `checkout -f`, `reset --hard`, or `clean -fd`.** That tree is full of uncommitted
   peer work (tens of thousands of dirty entries are normal here), and all three destroy it.
3. Repair the index only, leaving every working file untouched:

```python
git("symbolic-ref", "HEAD", "refs/heads/main")
git("update-ref", "refs/heads/main", "origin/main")   # give the branch a commit
git("read-tree", "origin/main")                     # index <- origin/main; worktree NOT touched
git("rev-parse", "--verify", "HEAD")                 # must now succeed
```

Then do the actual work in a throwaway worktree (`git worktree add --detach <wt> origin/main`) and delete it
with `worktree remove --force` afterwards. Confirm your file is clean on the placeholder with
`git status --porcelain -- <your path>` (empty = clean) and that none of the pre-existing dirty entries are
yours — the count will be large and that is expected, not damage you caused.

**`gh pr create` / `gh pr merge` resolve the repo from `cwd`, and the placeholder has no repo gitfile.** Run
from the default cwd they die with `failed to run git: fatal: gitfile does not point to a valid repository:
C:/Users/zerou/.git` — which reads like gh is broken or unauthenticated. Pass the worktree explicitly:
`gh pr create --repo <o>/<r> ...` with `cwd=<worktree path>`. Same for `gh pr view`, `gh pr list`. Verify the
result with `gh pr view <n> --json state,mergeable,mergeStateStatus,files` and assert `changedFiles` equals the
number of files you meant to ship before telling anyone it landed.
Work isolated: `git fetch origin main && git worktree add --no-checkout <path> -b <branch> origin/main`, then
`git sparse-checkout init --cone && git sparse-checkout set docs .github tests tools &&\
 git checkout <branch>` before editing (cone mode still materialises every ROOT-level file,
so expect thousands of paths, but no nested trees you did not name). For a targeted PR the
`--no-cone` form with an explicit file list is smaller and faster:
`git sparse-checkout init --no-cone && git sparse-checkout set /data_fetcher_enhanced.py /tools/x.py /tests/ /updates/ /.github/workflows/x.yml && git checkout`.
Include `/tests/` and every directory the test imports — a missing one fails at collection with
`ModuleNotFoundError`, which reads like a repo defect. This clone has `core.autocrlf=true`: files written by
LF tools (`write_file`) carry LF on disk while the checkout is CRLF, so git prints
`LF will be replaced by CRLF` on commit; the committed blobs are LF either way, but any anchor you build from
the on-disk file must use the file's current endings.
- **A `git push` wrapped in `timeout 120 … | tail` can print nothing and leave no remote branch at all**
  — the timeout kills the transfer and the pipe hides rc 124. Pushing to this repo routinely takes >120 s.
  Run it with `GIT_TERMINAL_PROMPT=0` and a 240 s+ timeout (or background it), then verify with
  `git ls-remote origin refs/heads/<branch>` before concluding either success or failure; the push itself prints
  its ref update only at the end.

**`git worktree add … origin/main` resolves your LOCAL ref — fetch in the same breath, every time.** A stale
`origin/main` builds the branch on a commit that predates peers' merges, and the damage surfaces two ways that
both look like something else: CI fails on a file you never touched (actionlint flagging a workflow a peer had
already fixed), and an anchor you built from `git show origin/main:<path>` matches nothing so a patch silently
no-ops. When a patch that must match does not, compare `git show origin/main:<path>` against your file FIRST —
and only then suspect the CRLF/indentation causes documented further down. Re-fetching also settles the
"`a branch named <x> already exists`" failure from reusing a branch name across attempts: pick a fresh name
(`-v2`) rather than deleting the old branch.

## Pitfall: `git apply` in a non-repo directory silently does nothing

`git apply <patch>` run in a directory that is **not** a git repo (e.g. a bare `git archive`
extract) exits **0** and applies nothing. You then read the unmodified file, see the old
content, and conclude your patch was rejected — or worse, conclude it landed.

Always `git init` the scratch tree before applying, and confirm the effect, not the exit code:

```
git init -q -b main && git add -A && git commit -qm base
git apply --verbose <patch>          # prints "Applied patch ... cleanly"
grep -c <marker> <file>              # assert the marker, not rc
```

## Pitfall: two paths that differ only by case

```
.claude/skills/thingstocheck-June2026/SKILL.md
.claude/skills/thingstocheck-june2026/SKILL.md   # different blob, same file on Windows
```

On a case-insensitive filesystem only one can exist, so **every worktree is permanently
`M` on those paths and `git rebase` refuses** with "cannot rebase: You have unstaged changes".
Do not fight it: `git checkout --` and `git stash` both appear to work and the file is dirty
again immediately. Never `git add -A` there - you would smuggle a skill rewrite into your commit.

Find every such pair from git — a filesystem walk cannot represent the collision it is looking for:

```python
paths = git("ls-tree", "-r", "--name-only", "HEAD").stdout.splitlines()
by = {}
for p in paths:
    by.setdefault(p.lower(), []).append(p)
collisions = {k: v for k, v in by.items() if len(set(v)) > 1}   # usually empty; when not, it blocks rebase
```

Resolve by richness: compare the two blobs as text/JSON and, if one is a strict subset of the other (fewer keys, no
newer fields), delete the loser — it carries nothing unique. Only merge when each side has fields the other lacks, and
then record the dropped side in the commit message. Re-run the fold afterwards to prove zero pairs. This is the second
cause of the same "unstaged changes" message as a peer's WIP; if stashing does not clear it, run the fold before
concluding someone else is mid-edit.

## Procedure: commit normally, land by plumbing

1. `git add -- <your files only>`; verify `git status --porcelain` shows only those staged.
2. `git commit -m ...` (detached HEAD in a worktree is fine; the commit object is what matters).
3. Build the commit that actually lands on the current tip, without touching the worktree:

```python
# GIT_INDEX_FILE isolates the temp index from the worktree's dirty state
env["GIT_INDEX_FILE"] = tmp_index
git read-tree origin/main^{tree}
for f, blob in files:      # blob = git rev-parse <mycommit>:<f>
    git update-index --add --cacheinfo 100644,<blob>,<f>
tree = git write-tree
new  = git commit-tree <tree> -p origin/main -F msg.txt
git push origin <new>:main
```

4. Retry in a loop (fetch, rebuild on the new tip, push) until it is accepted; 1-2 attempts is normal.
5. Before overwriting a path, confirm nothing upstream changed it:
   `git rev-parse origin/main:<f>` must equal `git rev-parse <mybase>:<f>`. If it differs,
   do a real merge - a squashed PR re-adding the same unchanged file (`new file mode`)
   is *not* a conflict.
6. Verify on the server, not the local ref: `gh api repos/<repo>/contents/<path>?ref=main --jq .sha`
   must equal your blob sha, then watch the runs the push triggered
   (`schedule-guard-gate.yml`, `ci.yml`) with `gh api repos/<repo>/actions/workflows/<wf>/runs`.

## One or two files: land them with the contents API instead of rebasing

For a small edit (a workflow + one script) the local path is the slow path: a full
`git worktree add` of this 53k-file blobless clone blows past a 180 s tool timeout and
leaves a half-checked-out tree, and `fetch`+`rebase`+`push` loses the race to a 1-2 min
commit cadence. Land it server-side instead:

```
# 1. precondition: main still holds the base you edited
gh api "repos/<o>/<r>/contents/<path>?ref=main" --jq .content | base64 -d > main_<f>
diff main_<f> base_<f>            # identical, or re-apply your patch to main's version
# 2. PUT {message, content: base64(your file), sha: <blob sha from step 1>, branch: main}
gh api --method PUT "repos/<o>/<r>/contents/<path>" --input payload.json
# 3. verify the server, byte for byte
gh api "repos/<o>/<r>/contents/<path>?ref=main" --jq .content | base64 -d | cmp - your_file
```

Quoting bites: build `payload.json` in Python and pass `--input`; inline `--jq`
expressions with nested quotes fail with "unterminated string literal". A 409
`does not match <sha>` means main moved since step 1 — re-read the sha, re-diff, retry.

### Land many files atomically through the git data API — never through argv

Two mechanics break the per-file contents API on a batch:

- **argv length.** `gh api -X PUT .../contents/<path> -f content=<base64>` dies with
  `FileNotFoundError: [WinError 206] The filename or extension is too long` once the payload
  passes roughly 30 KB. The shell argument is the limit, not the API. Always
  `gh api <path> --input - -X <METHOD>` with `json.dumps(payload)` on stdin.
- **A GET with a body 404s.** The same `--input -` on a read
  (`/repos/<o>/<r>/git/ref/heads/main`) returns `gh: Not Found (HTTP 404)`. Send stdin only for
  writes; read with a plain `gh api <path>`.
- **`-f tree[]=...` cannot express the tree → `Invalid tree info (HTTP 422)`.** `-f` sends flat
  strings, so an array of objects arrives as literal text. Send the whole body as JSON with
  `--input -`: `json.dumps({"base_tree": tip_tree, "tree": entries})`. Same for `parents[]`
  on the commit call.

One commit for N files: create blobs (content-addressed, so they survive retries), one tree with
`base_tree` = the current tip, one commit, then PATCH the ref.

```python
def post(path, payload, method="POST"):
    r = subprocess.run(["gh","api",path,"--input","-","-X",method],
                       input=json.dumps(payload), capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr

blobs = []
for path, text in files.items():
    rc, out, _ = post(f"/repos/{R}/git/blobs",
                      {"content": base64.b64encode(text.encode()).decode(), "encoding": "base64"})
    blobs.append({"path": path, "mode": "100644", "type": "blob", "sha": json.loads(out)["sha"]})

for attempt in range(10):
    base = get(f"/repos/{R}/git/ref/heads/main")["object"]["sha"]   # re-read EVERY attempt
    tree = json.loads(post(f"/repos/{R}/git/trees", {"base_tree": base, "tree": blobs})[1])
    com  = json.loads(post(f"/repos/{R}/git/commits",
                           {"message": msg, "tree": tree["sha"], "parents": [base]})[1])
    rc, out, err = post(f"/repos/{R}/git/refs/heads/main", {"sha": com["sha"]}, "PATCH")
    if rc == 0: break
    # otherwise: 'Update is not a fast forward (HTTP 422)' - a race, not a permission problem
```

- **`Update is not a fast forward (HTTP 422)` is a race.** This repo commits every few seconds, so
  the base read at the top of the call is already stale at the PATCH. Re-read the ref and rebuild
  tree+commit on the new tip; never recreate blobs and never force the ref.
- **Verify by the API, not the local clone, and assert the COUNT.** One landing shipped 14 of 15
  intended files because the file map was serialised to disk before the last entry was added —
  every write returned 200 and the commit looked complete. Compare blobs created against paths you
  meant to write, then read one file back with `?ref=main`.
- **Do not land from a scratch clone that is ahead or behind.** `git status -sb` showing
  `[ahead 61, behind 1]` means that tree carries somebody's unpushed work; land through the API
  instead of rebasing it onto main and publishing their commits under your message.

**Workflow files here are CRLF — an LF anchor matches nothing and looks like "already reverted".** A `replace()` built from an LF string reported 0 matches on `.github/workflows/protected-path-guard.yml` while the same region printed correctly, and an `assert count == 1` was the only thing that stopped a silent no-op commit. Read the endings and build the anchor in them:

```python
print(repr(src[src.find("\non:"):][:120]))   # '\non:\r\n  push:\r\n...' -> CRLF
crlf = lambda t: t.replace("\n", "\r\n")
patched = src.replace(crlf(old_block), crlf(new_block))
assert patched.count("\r\n") > 0 and patched.count("\n") == patched.count("\r\n")  # no bare LF introduced
```

CRLF also breaks **anchored regex**, not just `replace`. Reading a file with `newline=""` keeps the `\r`, and in
Python `re.M` the `$` metacharacter matches before `\n` but **not before `\r\n`** — so `^([ \t]*)run: cmd[ \t]*$`
returns zero matches on a line that is visibly there, and the natural conclusion ("the step was removed") is wrong.
Splice by line index when inserting into a CRLF file, and re-parse (`yaml.safe_load`) before writing:

```python
lines = raw.splitlines(keepends=True)
idx = [i for i, l in enumerate(lines) if marker in l][0]
eol = "\r\n" if lines[idx].endswith("\r\n") else "\n"
new = "".join(lines[:idx + 1]) + "".join(f"{ind}- name: …{eol}" for …) + "".join(lines[idx + 1:])
yaml.safe_load(new)      # parse before writing; a step at the wrong indent fails here, not in CI
```

Match the **step indentation** too: YAML steps sit under `steps:` at one level and their `run:` keys one deeper
(6 then 8 spaces in this repo's workflows). Splicing at the wrong level produces `expected <block end>, but found '-'`,
which reads like a corrupt file rather than a misplaced insert.
```

Then round-trip the result through the same parser the gate uses (`yaml.safe_load`) before PUTting it, and assert the properties you did not intend to change are still there (other triggers, `jobs`, concurrency).
When the file you are patching is **Python**, the analogue is `py_compile` before you run or publish it. A replacement assembled from quoted line fragments rather than a real block fails at import with `SyntaxError: unterminated string literal`, which reads like the tool is broken rather than like your patch is. Compile, then exercise the one behaviour you changed.
For **PHP** the equivalent is `php -l`, and no local interpreter is needed — see
`references/php-endpoint-changes.md` for the portable-build download recipe, the extract-one-function unit test,
the PHP 5.2 construct limits, and the endpoint pitfalls (a single cache path shared by every caller,
`str_replace` not being positional, `key=`-gated actions, and `continue-on-error` on the FTP deploy step).
Remember that some workflows FTP-deploy a PHP file on a schedule, so merging there is a production deploy — put the
cadence in the PR body and re-probe the live endpoint after the next tick.
A `git worktree add --no-checkout` + `sparse-checkout set --no-cone '/dir/*' '/file'`
still works when you need to run the code locally, and a partially checked-out worktree
dies with `worktree remove --force` after `worktree unlock`. On Windows that `remove --force` can print
`Permission denied` after it has already unregistered the worktree (locked files, `.pytest_cache`); finish with
`shutil.rmtree(<path>)` and confirm with `git worktree list`.

## Landing when the REST quota is 0: blobless sparse clone, then a tight push loop

`gh api` at 0/5000 kills the contents-API path, but git is free and unaffected. A blobless sparse clone is seconds
(a full clone of this repo is not):

```
git clone --depth 1 --filter=blob:none --sparse <https-url> <dir>
git -C <dir> sparse-checkout set .github/workflows tests tools/tests scripts
```

Edit, `git add -- <your paths only>`, commit, then land in a loop — peers push every few minutes, so the first
attempts lose:

```python
for attempt in range(1, 9):
    git("fetch", "--depth=60", "origin", "main")   # depth 1 alone cannot rebase: no shared ancestor
    if git("rebase", "origin/main").returncode != 0:
        git("rebase", "--abort"); continue          # real conflict: abort, never force
    p = git("push", "origin", "HEAD:main")
    if p.returncode == 0: break
    # "cannot lock ref ... is at <sha> but expected <sha>" is a LOST RACE, not auth: loop again
```

Two details that cost attempts: `--depth 1` cannot rebase (fetch `--depth 60` before the first one), and a rejected
push whose message is `cannot lock ref` means someone landed between your fetch and your push — re-fetch and retry
rather than debugging credentials. Confirm with `git rev-parse HEAD` == `git rev-parse origin/main`, then grep your
marker out of `git show origin/main:<path>` (not the raw CDN).

**Commit before entering the loop** — this one burns the whole retry budget silently. `git add` alone leaves a
staged-but-uncommitted tree, `rebase` refuses a dirty worktree on *every* attempt, and the loop prints
"rebase conflict" N times without ever reaching the push:

```python
assert git("status", "--porcelain").stdout.strip() == "", "commit first: rebase rejects a dirty tree"
```

Tell the two rejections apart by their message: `cannot rebase: You have unstaged changes` is your own tree (commit,
then retry — do not abort); a `CONFLICT (content)` block is a real conflict (abort, re-apply by hand, never force).

### Drive the retry loop non-interactively, and repair its leftovers

A `git rebase --continue` (or `--amend`, or `commit` driven by a merge) that opens the editor **blocks forever** in
a tool call and gets killed at the timeout, leaving the repo mid-rebase. Export both editors in every call:

```python
env = dict(os.environ, GIT_EDITOR="true", GIT_SEQUENCE_EDITOR="true")
```

After such a kill, `git rebase` refuses with `please \trm -fr "<repo>/.git/worktrees/<wt>/rebase-merge" and run me
again`. That directory belongs to the dead process, not to history — remove exactly that path (it is in the worktree
admin area, not `.git/rebase-merge`) and re-run. It is git telling you to clean up, not a corrupted tree.

**For a machine-generated JSON that several agents merge into, never resolve with `--ours`.** `--ours` in a rebase is
*upstream* (theirs is your commit, which reads backwards), and either blanket choice destroys the other side's
changes — on a shared index file that means silently dropping a peer's rows. Take upstream and replay your edit
programmatically:

```
git checkout --theirs <path>          # in a rebase: the OTHER side's file lands as --theirs
# reload it, re-apply your own additions by key, dump it back, git add, rebase --continue
```

Keep the additions as a small JSON/CSV patch file (slug -> fields) rather than a diff, so replaying is idempotent and
survives being applied to a tree that has moved twice. Assert the post-conditions (your N keys present, the peer's
rows still present, total count changed only by what you added) before continuing — a merge that silently drops rows
looks identical to a clean one.

**`sparse-checkout set` REPLACES the set, it does not add.** `set .github/workflows copy_trader_intel` after an
earlier `set .github/workflows tests tools/tests scripts` silently drops `tests/` from the worktree, and the next test
or grep command fails on a directory that "exists in the repo". Re-list every path you still need, or use
`sparse-checkout add`.

**A cone-mode sparse checkout also makes `git add` a silent no-op for paths outside the cone — the commit then
ships without them.** Writing a doc under `updates/` and running `git add <that file>` in a clone whose cone is
`.github/workflows tools tests` exits 0, prints a warning on stdout (not stderr), stages nothing, and the commit
message describes a file that is not in the commit. Before committing, assert the staged set equals the paths you
meant to ship (`git diff --cached --name-only`), or add the directory to the cone first (`git sparse-checkout add
updates`). The same trap catches a docs/report commit made at the end of a code fix: the code lands, the write-up
does not, and the PR looks complete. When the file is one you just wrote (`git add <path>` printed "matched paths
that exist outside of your sparse-checkout definition" on stdout and staged nothing), `git add --sparse <path>`
stages it without widening the cone — the cheapest repair, and it keeps the rest of the tree unmaterialised.
The `--no-cone` form has the same hazard from the other side: patterns such as `/*` plus
`!/*/` materialise the root FILES and no directories, so `.github/workflows` disappears wholesale and the next read
raises `FileNotFoundError` on a path you just edited. After any pattern change, assert `os.path.isdir` on the
directory you are about to read — a vanished tree reads exactly like a deleted file.

## The /audit payload is not in the repo — verify consumers against the live URL

`audit_dashboard/data/dashboard_data.json` is **deliberately not committed** (the dashboard workflow excludes it to keep the tree small) and is generated then FTP'd to the site. So "does this workflow's output reach `/audit`?" cannot be answered from git, from the workflow's `git add` list, or from the generator's source registry:

```bash
curl -sSL "https://findtorontoevents.ca/audit/data/dashboard_data.json?deploy_probe=$(date +%s)" -o dash.json
# read: generated_at, picks.active, picks.active_raw, asset_class_summary.<CLASS>.activeCount
```

Read `generated_at` before drawing a conclusion — a payload older than your fix cannot show its effect. Then measure the class there (a class with rows is not dark no matter what the registry says) and check row identity (`(symbol, strategy)` pairs) before registering a new source: a file with no registry entry can still be ingested under a row-level `source` label carried by another file, and wiring it again double-counts with no failing run.

Parsing note: `yaml.safe_load` turns the `on:` key into the boolean `True`, so read triggers as `doc.get(True) or doc.get("on")`. Hand-rolled regex over the `on:` block is not a substitute — it reported 0 of 24 push workflows having `paths:` where the real figure was 55 of 59.

Triage a reported red (a digest entry is a candidate, not a verdict; a `success` with all-zero payloads
is a false success) and audit `fetch-depth: 0` without breaking an invariant test:
`references/run-triage-and-checkout-depth.md`.

## Quantify the contention before fixing one writer

When several workflows fail on `Commit/push budget Ns exhausted before backoff`, the writer you are looking
at is usually a symptom. Measure the branch first: `gh api "repos/<o>/<r>/commits?sha=main&per_page=100"`,
keep the last 4h, and compute commits/hour plus the MEDIAN gap between commits. Measured on
findtorontoevents: 100 commits in 4h (25/hour, median gap **17 s**), while 35 workflows call
`safe_commit_push.sh` and only 2 set `SAFE_COMMIT_INDEX_ONLY=1`. That number is what makes the diagnosis
("a whole-tree rebase can never beat a 17 s cadence") and it also tells you whether raising
`MAX_TOTAL_SECONDS` is pointless — it is, when the cadence is shorter than one rebase. Report the cadence
with the fix; it is the difference between "this step was misconfigured" and "this branch cannot support
50 writers doing pull-rebase".

## Push races: prefer the index-only commit mode over raising rebase timeouts

The repo ships `.github/scripts/safe_commit_push.sh` with a purpose-built branch:
`SAFE_COMMIT_INDEX_ONLY=1` (already used by copy-trader-intelligence). It fetches
`origin/main` blobless, builds a commit whose parent is the current tip and whose
TREE is origin's tree with only your files replaced, then pushes — it never touches
the working tree. On this repo (a commit every ~14s, large tree) a plain
`git pull --rebase` times out at its cap on every attempt and the merge fallback
pushes a STALE head that GitHub rejects with `fetch first`; raising the timeout just
burns the budget. For any workflow whose step is "generate files, commit, push", set
`SAFE_COMMIT_INDEX_ONLY: "1"` in that step's env instead of tuning pull timeouts.

Prove the fix against the real race before trusting it — simulate it in a scratch
bare-origin clone:

```
git init --bare -q <origin> && git clone -q <origin> <work>
# commit base, then create the report files in <work>
# race: clone <other>, fetch+reset to origin/main, add a commit, push it to origin
export SAFE_COMMIT_INDEX_ONLY=1 MAX_TOTAL_SECONDS=60 GIT_NET_TIMEOUT=30
bash .github/scripts/safe_commit_push.sh "msg [skip ci]" reports/out.json
# assert: git merge-base --is-ancestor <race_sha> <report_sha> == 0, i.e. the
# report commit was built ON the race commit (not on the stale base). In a bare
# origin there is no HEAD — pass the two SHAs explicitly.
```

### A commit step that hangs "in git push" is usually hanging in the pull

Read the job log timestamps, not the step name. In eq-forward-tracker run 48168566690 the
`git commit` line printed at 21:45:15.9Z and then the step emitted **nothing for 24 minutes**
until `timeout-minutes: 25` cancelled the run - so `git push` never ran at all. The next
command was `git pull --rebase --autostash origin main`.

Why a pull can eat the whole job: `actions/checkout` defaults to `fetch-depth: 1`, so the
clone holds one commit. On the cron the checkout IS main and the pull is a cheap
fast-forward (~57 s runs). On a **PR-branch dispatch** the pull must find a merge base
between one isolated commit and today's main, so git deepens the shallow clone back through
history - blobs included. This repo is ~53k files / 5.94 GiB pack / ~2,500 commits a day, so
that is a multi-GB download with no timeout. Reproduction that takes seconds: depth-1 clone
of a diverged branch, `git pull --rebase --autostash origin main`, watch `rev-list --count
HEAD` go 1 -> 201 and `count-objects` pull every blob.

Do not "fix" it by adding `timeout 75` to the pull: the cap kills the deepening fetch, the
`|| true` swallows it, the retry then pushes a stale HEAD and gets `fetch first`. Use
`SAFE_COMMIT_INDEX_ONLY=1` (blobless fetch of the tip, commit rebuilt on it, no rebase) plus
`MAX_TOTAL_SECONDS`, `GIT_NET_TIMEOUT`, `SAFE_COMMIT_MAX_RETRIES`, and a step-level
`timeout-minutes: 3` so a hang fails named in ~2 minutes instead of being recorded
`cancelled`.

### The retry path commits the WHOLE working tree, not your file list

`git pull --rebase --autostash` (the helper's lost-race retry) pops the stash back into the **INDEX**, so the
following `git diff --cached --quiet || git commit -m "$commit_msg"` commits every file the job rewrote — not
just the paths passed as arguments. Measured on strategy-exploration: 21 files and 805,601 changed lines in one
commit, led by `docs/strategy_hub/all_trades.json` at +430,408/−109,958 (46 MB) plus the CSVs and benchmark
panels, none of which appear in that workflow's `files=()` array.

- **The signature is intermittency under one commit message.** `gh api "repos/<o>/<r>/commits?path=<one big
  sidecar>&per_page=8"` and count how many carry the writer's message. Three of eight = a race-dependent
  staging path; eight of eight = a constant one. That distinction is the whole diagnosis.
- **Before naming a cause, rule these out in order:** commit `stats` (file count, total lines), the parent's
  timestamp (a parent a minute older kills the "stale base diff" theory), the workflow's `files=(...)` **at that
  commit**, every `git add` in the helper (if each targets `"$f"`, the list cannot explain it), then code search
  for the message string (one emitter or several).
- **Fix in the helper:** a mixed `git reset -q` immediately before the loop that re-stages `files_to_add`, so
  only declared paths survive. Verify `bash -n`, a readback byte-compare, and `grep -c 'git add -A'` = 0.
- **State the shared blast radius:** ~31 workflows call this helper. A workflow that relied on the side effect
  now logs `No changes after pull — already up to date` where it used to commit; grep for that string in the
  next hours of runs.
- **Do not infer a second producer from "my file list doesn't include it".** No git call in the scripts you
  read is not evidence of another writer — it is evidence you have not read the retry path yet.

### Generated JSON: write it compact, and check for duplicate publication

A generated artifact that every cycle pushes into this branch should be sized like a payload, not like a
report. On the strategy hub: 49.7 MB total, of which one nested array was 28.4 MB (60 %) and `indent=2`
whitespace was 15.5 MB (31 %) — the same structure compact was 30.9 MB, so pretty-printing cost half the
compact size again. Write with `separators=(",", ":")` and confirm every consumer parses (`json.load` /
`JSON.parse`) rather than matching text. Also check whether the same records are published more than once —
the hub carried per-row trade arrays *and* the repo held `all_trades.json` (46 MB) *and* a 24 MB CSV of the
same fills; quote all three sizes before proposing a schema change, and never delete a field that N call sites
read.

### `x=$( _run_capped ... ); rc=$?` is fatal under the helper's `set -e`

A failing command substitution in a bare assignment aborts the whole script, so a rejected
push exits 1 with no retry and no auth classification (this shipped in `48c479da` and turned
`tests/test_safe_commit_push.py` into 21 failed / 5 passed). Always write
`x=$( _run_capped ... ) && rc=0 || rc=$?` - at the fetch sites as well as the push sites,
otherwise the blobless->full fallback and the lost-race retry are dead code.

### Never derive the push branch from `GITHUB_REF_NAME` alone

On `pull_request` events it is `<n>/merge` (e.g. `1681/merge`), which is not a branch:
`fetch of origin/1681/merge failed rc=128` on every attempt. The helper's rule is
`SAFE_PUSH_BRANCH` -> (only if `GITHUB_EVENT_NAME=workflow_dispatch`) `GITHUB_REF_NAME` ->
main. Test fixtures must unset the runner's `GITHUB_REF_NAME` / `GITHUB_EVENT_NAME` or a
PR-triggered run poisons them.

### Sibling repo: antigravity_review_Nov192026

`C:/Users/zerou/wt-t_<task>` worktrees track `eltonaguiar/antigravity_review_Nov192026`
(`docs/strategies_hub.json` is 40 MB; a regen commit is a few lines because the writer
preserves the indent=1 shape). Same push mechanics, plus:

- **New step in `.github/workflows/gates.yml` MUST carry `if: always()`,** or
  `tests/test_gates_no_starvation.py` fails the job (a red gate above would SKIP it).
  Run that test locally before pushing; it also catches mutation-fixture drift.
- **`gh` REST can be 5000/5000 exhausted while GraphQL still has quota.** Check status
  without logs:
  `gh api graphql -f query='query($o:String!,$n:String!,$r:String!){repository(owner:$o,name:$n){ref(qualifiedName:$r){target{... on Commit{oid checkSuites(first:20){nodes{status conclusion app{name} checkRuns(first:5){nodes{name status conclusion detailsUrl}}}}}}}}}' -f o=<owner> -f n=<repo> -f r=refs/heads/<branch>`
  and read the `GitHub Actions` suite. Job logs are not public on this repo ("Sign in to
  view logs"), so the REST `--log-failed` needs the quota.
- **Guess the failing step from the annotation line:** GraphQL
  `pullRequest.statusCheckRollup.contexts` exposes `annotations { location { start { line } } }`;
  that line is inside the workflow file, so map it to the enclosing `- name:` step.
- **`git push origin HEAD:main` on a branch whose commits are the PR head marks the PR
  MERGED** (no merge API call needed). Re-fetch `origin/main` first; automation lands
  commits every few minutes, so expect one extra rebase + CI cycle.

## Land a pushed branch without rebasing: merge it server-side

When the local tree cannot be rebased — a case-only duplicate, a peer's uncommitted WIP, a checkout too large to
refresh — but your commits are already pushed as a branch, GitHub can perform the merge:

```
gh api -X POST repos/<o>/<r>/merges -f base=main -f head=publish/<branch> \
       -f commit_message="merge: <what changed> (<why>)"
# 201 {"sha": "<merge commit>"}   204 already up to date   409 real conflict - stop, do not force
```

- The merge commit is created on the server, so no local history is rewritten and no peer commit is republished under
your message — the failure mode that makes a local rebase of a shared tree dangerous here.
- 409 is a content conflict. 204 means the branch carried nothing main did not already have: check you pushed the sha
you meant to.
- Verify by **content**, not by the 201: `git fetch && git ls-tree origin/main -- <path>` must show your blob, then run the
repo's own gates against `origin/main`'s tree (`git checkout -f --detach origin/main`, run them there) before saying it
landed. Branch protection is off on these repos, so nothing else checks you.
- When you need the commit objects rather than just the tree (e.g. to keep authorship or replay onto a newer base),
`git format-patch -1 <sha> -o <tmp>` plus a throwaway `git worktree add --detach <dir> origin/main` and
`git -C <dir> am --3way <patch>` applies cleanly onto the freshest base while the churning shared tree stays untouched.

## Check whether a peer already did it — before you build, and again after you push

Several agents and bots work this repo at once, so the same defect is often fixed twice within the hour. The second
PR is pure cost: it conflicts with the first, and a rebase can print `dropping <sha> ... patch contents already
upstream` and **silently discard the commits you believed you were landing** (measured here: a branch that deleted an
unused workflow conflicted with a peer's rename of the same file in an already-merged PR, and the rebase dropped the
second commit of the branch entirely).

- Before writing the fix: `gh pr list --repo <o>/<r> --state all --search "<filename or symptom>" --limit 20` and
  `gh issue list --repo <o>/<r> --state open`. If a peer PR is open on the same file, add your evidence as a comment
  on it instead of opening a competitor.
- Immediately before `gh pr create`, run the same search restricted to `--state open`.
- After pushing, do not assume the branch is waiting on you: `gh pr view <N> --json state,mergedAt`. In one session
  four PRs were opened and merged by the owner while work continued elsewhere, so "awaiting merge" in the summary was
  simply wrong — re-read the states before reporting.
- When a rebase says `patch contents already upstream`, diff your branch against `origin/main` before claiming the
  change is live: either a peer landed the same content (verify it, close your PR) or your commit was genuinely
  dropped (re-apply it).

### A rival fix for the same issue: diff, then prefer the stronger one

Checking open PRs is not enough — a competing fix can land on **main** while your branch is open, and the only
symptom is `gh pr merge` answering `not mergeable: the merge commit cannot be cleanly created`. Before rebuilding
the branch, find out what landed:

```
gh api "repos/<o>/<r>/commits?path=<file>&per_page=3" --jq '.[]|"\(.sha[0:8]) \(.commit.author.date) \(.commit.message|split("\n")[0])"'
```

If a peer commit on that path post-dates your base and names the same issue, **diff the two implementations before
touching either**:

```
gh api "repos/<o>/<r>/contents/<path>?ref=main" -H "Accept: application/vnd.github.raw" > main.py
gh api "repos/<o>/<r>/contents/<path>?ref=<mybranch>" -H "Accept: application/vnd.github.raw" > mine.py
difflib.unified_diff(main.py.splitlines(), mine.py.splitlines(), "main", "mine", lineterm="")
```

- If theirs is a superset (a diagnostics switch, a testable split of the model/helper, provenance fields), **close
yours as superseded** and say which parts of theirs are better — rebuilding it would either duplicate or silently
revert their work. Then open a *narrow* follow-up PR for the delta only, if the delta is real.
- If yours is stronger or genuinely different, rebuild on the new main (see "Rebuild on newer main" below) and state
  in the PR body which parts of the peer's change you preserved.
- Either way the mergeability error is the *prompt* to look, not the diagnosis: `DIRTY` here means "main already has
  a fix", not "my branch is broken".
- Verify the surviving fix independently rather than inheriting its credit: read the run that exercised it and quote
  the measured numbers, or dispatch the workflow against the branch before merging, so the report says what was
  observed and not what the commit message claimed.

## Extract a whole directory from git in one command (never loop `git show`)

Reading 400+ workflow files one at a time with `git show origin/main:<path>` costs ~0.3–1 s each and dies at the 300 s
tool timeout mid-extraction, leaving a partial tree that is easy to analyse by accident. One command materialises the
whole directory:

```
git -C <repo> archive origin/main .github/workflows | tar -x -C "/c/Users/<user>/<scratch>"
```

Pass `tar` an **MSYS** path (`/c/Users/...`). A Windows path (`-C "C:\Users\..."`) fails with
`tar: C:\\Users\\...: Cannot open: No such file or directory` even though the directory exists — and the pipe still
exits 0 on the git side, so only the missing output tree reveals it.

This is the tree to point a linter at (actionlint, `yaml.safe_load` sweeps) without touching the sparse checkout.
Delete it before committing: an extraction directory inside the repo shows up as untracked in `git status` and a
`git add -A` in a hurry would ship it.

## Opening or merging a PR when `gh pr create` / `gh pr merge` is blocked

**First try fixing gh's git rather than avoiding it:** the failure is gh shelling out to
its bundled `...\agent-payload\tools\git-2.56.1...+win32-x64\ucrt64\bin\git.exe`
(`Access is denied`), not gh itself. Put the working git first on PATH and `gh pr
create` / `gh pr merge` work normally (verified 2026-12-09: created and squash-merged
PR #1742 this way):

```
PATH="/c/Program Files/Git/cmd:$PATH" gh pr create --repo <o>/<r> --base main \
  --head <branch> --title ... --body ...
PATH="/c/Program Files/Git/cmd:$PATH" gh pr merge <N> --repo <o>/<r> --squash --delete-branch
```

A branch rebuilt onto `origin/main` and then `git push -f`-ed is what the PR should
carry: a plain `git push origin HEAD:main` loses the race to this repo's 1-2 min commit
cadence every time (`! [rejected] ... fetch first`), and a rebase against a blobless
`--depth=1` origin fails with "Could not apply <your own base commit>". The recipe that
works is `git switch -C <branch> origin/main && git cherry-pick <your commits>`.

If that still fails, do the PR lifecycle through REST with a Python-built payload:

```python
payload = {"title": t, "head": branch, "base": "main", "body": open(bodyfile).read()}
json.dump(payload, open(pf, "w"))
# gh api -X POST repos/<o>/<r>/pulls --input pf         -> {"number": N, "html_url": ...}
# gh api -X PUT  repos/<o>/<r>/pulls/N/merge -f merge_method=squash
# gh api -X PATCH repos/<o>/<r>/pulls/N -f state=closed          (supersede one)
```

- **`mergeable` oscillates — poll, and never read UNKNOWN as "not ready".** Three reads seconds
  apart on one PR returned `true/clean`, `unknown/unknown`, then `false/dirty`. Loop until `mergeable is True and mergeable_state == "clean"` before merging; a gate that treats UNKNOWN
  as a refusal blocks every merge in the repo. `statusCheckRollup` has the same trap: a check whose `conclusion`
  is an **empty string** is still in flight — read it as pending, not failed, and re-read before calling the PR
  broken (a rollup that looked like one failed gitleaks scan was 6/6 SUCCESS a minute later).
- **`gh pr merge` can print NOTHING and still merge.** Empty stdout with exit 0 is not a refusal —
  read it back (`gh pr view <n> --json state,mergedAt,mergeCommit`) before reporting *or retrying*.
  Retrying a merge that already happened answers `Pull request is not mergeable` / `already merged`
  and invites the wrong conclusion. Same for `gh pr create`: the printed URL is the success signal;
  if nothing printed, find the PR by head ref (`gh pr list --head <branch>`) rather than creating a
  second one.
- **A PR with 0 changed files and `CONFLICTING` is content already in the base — close it, never
  rebase it.** `gh pr view <n> --json files` returning `[]` across N commits means the branch tree
  equals the base's; the conflict is historical (branch cut before a rewrite), not contentual. Close
  with a comment naming both facts and where the work actually lives now, and re-cut any genuine
  re-land fresh from main. A local rebase is not even available: a promisor/blobless clone dies with
  `fatal: remote error: upload-pack: not our ref … could not fetch … from promisor remote` when it
  tries to materialise the old branch's blobs.
- **Merge only fail-free, then hold for the validation run.** A PR whose rollup shows
  `fail=0` but `mergeState=UNSTABLE`/`UNKNOWN` (checks still queued) must wait — do not merge
  into a red or pending gate. After merging a fix, the push run the merge triggers is the proof:
  watch `gh run list --workflow <file> --limit 5` for a run on the merged sha and require
  `conclusion=success` before telling anyone the fix is live (one fix PR merged clean, then its
  validation run completed success on the new commit — that run id is the evidence).
- **A conflict-stale green PR is not mergeable — do not force it.** `mergeState=DIRTY` /
  `mergeable=CONFLICTING` means a real content conflict, and a `fix` branch that predates a merge
  flips to dirty the moment a sibling lands. Rebase the branch or leave it to its owner; pushing
  an unverified hand-merge over a real conflict risks clobbering one side.
  GitHub can also mark a PR `dirty` with **no overlapping files** and never create `refs/pull/N/merge`, so the automatic `pull_request` CI Tests run never appears. `PUT .../update-branch` then 422s. Land a *new* branch from current `origin/main` with the same blobs. A `workflow_dispatch` green on the unmergeable head is evidence the *patch* works; it is not a merge path.
- **A gha-failure-digest issue is done when that workflow's latest *completed* run is success after the fix.** An in-flight schedule does not keep it open. Close with the green run URL. Do not wait for the digest bot to rewrite the body.
- **Do not try `git merge-tree --write-tree` for conflict detection on a shallow/blobless clone**
  — it exits 128 (`Could not resolve HEAD` / missing history). Fetch the two file versions via
  `gh api repos/<o>/<r>/contents/<path>?ref=<sha>` (raw Accept header) and diff them in-process;
  that answers whether a conflict is real without cloning the 5.9 GiB pack.
- **A PR whose diff touches only `.github/workflows/**` triggers none of the gated workflows.** It
  arrives with **0 runs on its branch and 0 checks**, which reads like "CI refused to run" but is
  structural: every gate here is path-filtered away from workflow YAML. Do not wait for checks that
  cannot exist. Verify statically instead — grep the changed files for the commands the gate would
  have exercised, and read the config the change interacts with (a test asserting the old value, a
  `filter:` that is orthogonal to what you changed) — then merge if it is your own branch, and state
  the CI limitation in the PR body so a reviewer is not misled into thinking it was verified by runs.
- **A `conclusion` of `""` is pending, not failed.** Re-read the rollup before calling a PR broken:
  a check that looked like a failed gitleaks scan was 6/6 SUCCESS a minute later.
- **Check whether anything is even enforced.** `gh api repos/<o>/<r>/branches/main/protection`
  returns `404 Branch protection has been disabled on this repository` — there are no required
  checks, so a red PR merges exactly as easily as a green one and the merge decision is entirely
  yours. Prefer merging only rollup-SUCCESS PRs, and say the gate is your judgement, not GitHub's.
- **Merging one PR turns its siblings CONFLICTING.** PRs that touch the same workflows flip to
  `dirty` the moment the first lands; that is expected, and the rebase cards own the rest.
  Do not force-merge a sibling whose branch predates the merge.

## Fix Survival red: prove the token ever lived at that path before "re-applying" it

`fix-survival.yml` runs `tools/check_fix_survivals.py` over `fixes/survival_manifest.json`, where each entry pairs
ONE `path` with `must_contain` / `must_not_contain` strings. A `FAIL <id> lost missing [...]` line reads as
"someone reverted the fix" and invites re-applying code that was never removed. Check the manifest's aim first:

```
git log -S '<token>' origin/main -- <entry.path>   # no commits => the token never lived at that path
git grep -n '<token>' origin/main                  # find the file that actually carries it
```

A fix that spans two files (a workflow plus a framework/tool half) tends to get ONE entry, and the second half's
string ends up on the first half's path — an unsatisfiable check that fails forever on a tree where nothing is
broken. Retarget by adding a SECOND entry with the real path and the same rationale; the checker keys on
`(id, path)` pairs, so one entry cannot cover two files. Keep the tokens that genuinely are in the original file.

Prove both directions before pushing: the checker goes rc 1 -> rc 0, **and** `--self-test` still reports that
reverted / regressed / deleted fixtures are caught. Only the second result shows you retargeted a mis-specified
entry instead of weakening the guard — a green checker alone is what a weakened guard also looks like.

`validated_run: null` is why the annotation reads "merged with validating run None". Recording a real run id is a
separate hygiene item; never invent one to quiet the message.

## A helper used as a boolean must `return` — and a duplicated helper usually diverges

`RuntimeError: could not create remote directory <dir>/css` reads like an FTP permission problem and is usually a
four-line Python bug:

```python
def ensure_dir(ftp, remote_dir):
    ...                      # no return anywhere
if not ensure_dir(ftp, d):   # always True -> always raises
    raise RuntimeError(...)
```

When a step raises on something the server demonstrably allows, read the helper's contract before the network.
Two habits find it in one pass:

- **List and diff every duplicate definition in the file.** This workflow defined `ensure_dir()` twice: the first
  copy was correct (nested `try`, `return False` on `mkd` failure, `return True` at the end), the second — the one
  `upload()` actually called — had neither. `grep -n 'def \|function ' <file>` then compare bodies; a second copy
  that diverges by a `return` is invisible in a stack trace and in a code review that skims one definition.
- **Do not accept "that's just normal mkd handling".** An `except` wrapped around `mkd()`/`cwd()` looks benign and
  was dismissed as such in an earlier review while the step was raising on every run. Check whether the caller
  TESTS the helper's return value: an `except` in a function whose result is used as a boolean is part of the
  contract, not boilerplate.

Prove the fix with the same gates the repo uses — `yaml.safe_load`, `py_compile` of every embedded
`python - <<'PYEOF'` block — then dispatch the job rather than waiting for a weekday cron window, and say in the
write-up that the deploy itself is unproven until that window runs.

## A rejected force-push means a new branch, never `--force`

Amending an already-pushed commit forces a lease push, and this environment's credential wrapper rejects it even
when the lease is genuine.

`--force-with-lease` can also fail with `! [rejected] ... (stale info)`, which is a different message and a different
cause: the clone's remote-tracking ref for that branch was never created (shallow/sparse clone, or a `fetch` whose
refspec did not include the branch). `git fetch origin <branch>` often does not repair it. Treat `(stale info)` as
"this clone cannot vouch for the remote", so again: push a fresh branch name rather than escalating to `--force`. Do not escalate to `--force`: create a branch at the corrected HEAD and push that
(`git branch <name>-v2 HEAD && git push -u origin <name>-v2`), open the PR from it, and leave the superseded
branch in place. The cleaner habit is not to amend a pushed commit at all — commit the correction on top, or fix
the text before the first push. If you already amended and the lease push was refused, you can
still land it as a fast-forward without any force: soft-reset back to the commit the remote holds
and commit the correction as a second commit.

```
git log --oneline -2          # confirm HEAD is your amended commit, HEAD@{1} the pushed one
git reset --soft HEAD@{1}     # worktree untouched; the correction is now staged
git commit -m "fix: <the correction>"
git push origin <branch>      # fast-forward, accepted
```
`--soft` is the only reset used here: `--hard` would discard the correction and is never
authorised without the user asking.

## A push can outlive the tool timeout: background it and poll a log

`git push` to this repo regularly takes longer than the 300 s `execute_code` cap. A foreground call that hits the cap
kills the transfer mid-flight, and the next attempt then argues with a half-updated ref.

```
nohup git push --force-with-lease origin <branch> > /tmp/pushb.log 2>&1 &
```

Poll the log until it contains `->` or `rejected`, reading it with `tr -d '\000'` — the redirected file is UTF-16 on
the Windows side and looks like garbage otherwise. Only after the log shows the ref update do you re-read the PR's
head SHA; "the command started" is not "the push landed".

## Rebuild on newer main, never resolve a rebase that undoes your own narrowing

When `git rebase origin/main` conflicts in a file you just edited, read main's version of that file first: a peer may
have already landed half your fix. Resolving the conflict by hand keeps both copies of the argument and ships a
duplicate.

1. `git rebase --abort`.
2. `git checkout -B <branch> origin/main`.
3. Re-apply only the still-missing edits, programmatically, against the NEW file content.
4. State the narrowed scope in the PR body — "the `::error` half is already on main; this PR adds the shell that lets it
   fire" — so a reviewer can see merged work is not being re-landed.

That is the response to "my branch is stale and conflicts". Not `--force`, not a manual merge.

**`fatal: refusing to merge unrelated histories` on this repo means re-cut, not repair.** In a scratch/blobless clone a PR branch can have no common ancestor with the fetched `origin/main` (the clone's old base was rewritten or never shared history); `git merge origin/main`, `git pull` and `git merge-base` all fail or return nothing. Do not chase the merge: `git checkout -b <new-branch> origin/main`, restore your NEW files from the old branch (`git checkout <old-branch> -- tools/x.py tests/test_x.py data/*.json`), then re-run the repo's builder against main's current page (`python tools/audit4_build.py`) so generated markup is re-inserted into main's version instead of overwriting a peer's newer edits with your snapshot. Re-run the tests, open a fresh PR that names the old one as superseded, close the conflicted PR with that link, and merge once its checks pass. Verify the generated file contains no lost main-only markers by running the builder's own QA before committing.

## Contended clones: stage explicit paths, assert the index, rebuild when it keeps moving

A clone another agent is writing (shared scratch, an active worktree) turns `git add <dir>` into a
commit of THEIR work: `git add .github/workflows` swept two unrelated modified workflows into a CI
fix and the commit had to be rebuilt and force-pushed. `git stash push` then `rebase` does not stick
either when the tree is rewritten between the two commands.

- Stage explicit paths (`git add -- .github/workflows/x.yml`), then assert
  `git diff --cached --name-only` lists exactly your files before committing. Drop foreign files with
  `git restore --staged <path>` and amend — never ship someone else's unreviewed edit inside your PR.
- **One bad pathspec aborts the WHOLE `git add`, so a multi-file commit ships a subset.**
  `git add fixed.yml removed.php writeup.md` where `removed.php` was deleted in the same change prints
  `fatal: pathspec 'removed.php' did not match any files` and stages **nothing at all** — the warning names one
  path, so the other two stage silently never happening. A three-file fix (PHP guard + workflow + update doc)
  landed as a one-file deletion commit exactly this way. Stage the deletion with `git add -A -- <path>` (or
  `git rm --cached`), stage the rest by name in a separate call, and let `git status --porcelain` confirm each
  entry is `A`/`M`/`D` before committing.
- **Check `git show --stat --format=%h HEAD` BEFORE pushing, not after.** A `git add -A` from an earlier step
  leaves foreign files STAGED across commands, so the next commit absorbs them silently (four peer `CLAIMS/*.json`
  landed inside one corpus commit that way, discovered only after the push). Repair without rewriting anything on
  the remote: `git reset --soft HEAD~1`, `git rm --cached -q -- <foreign paths>`, re-commit the single file you
  own, then re-read `git show --stat`. `git rm --cached` leaves those files on disk as untracked — never delete
  them, they are somebody's in-flight work.
- **`cannot rebase: Your index contains uncommitted changes` means the foreign files are STAGED, not dirty.**
  Unstage them first (`git reset -- <paths>`); committing them just to clear the message is exactly how another
  agent's work gets published under your message. The worktree variant reads `You have unstaged changes` and is a
  different repair (commit your own work, then retry) — do not mix the two.
- **Unstaging a peer's file plants a rebase blocker for later.** `git rm --cached -- <foreign paths>` (the correct
  repair above) leaves those files on disk as UNTRACKED. Minutes later a peer commits the same paths, and every
  subsequent `git rebase origin/main` dies with `error: The following untracked working tree files would be
  overwritten by checkout: …` — a message that names your own cleanup, not a conflict. Delete only the intersection:

  ```python
  tracked = set(git("ls-tree", "-r", "--name-only", "origin/main").stdout.splitlines())
  untracked = [l[3:] for l in git("status", "--porcelain").stdout.splitlines() if l.startswith("?? ")]
  for u in [p for p in untracked if p in tracked]:
      os.remove(os.path.join(repo, u))       # git will restore the tracked version on rebase
  ```

  Never `git clean -fd` for this: the untracked set also holds peer work that main does not have yet.
- If `git status` keeps showing files you never edited and rebase refuses with
  "cannot rebase: You have unstaged changes", stop fighting it: rebuild the change in a fresh
  clone or land it through the contents API. A plain `git checkout -B <branch> origin/main` also fails outright
  (`error: Your local changes to the following files would be overwritten by checkout: tests/…`) when a peer left an
  unrelated file dirty — `git worktree add -b <branch> <path> origin/main` gives you a clean branch without touching
  their work, and `git worktree remove --force <path>` after the push cleans up.

### A worktree with a stale `index.lock` and a half-finished checkout

Symptom: every git write in the worktree dies with
`fatal: Unable to create '.../.git/worktrees/<wt>/index.lock': File exists`, while `git status` lists thousands of
staged `D` entries for files you never touched. That is an interrupted `worktree add`/checkout, not a repo event
- and peers run git in the SAME repo continuously, so the lock may belong to a live process of theirs.

1. Check for live git processes first (`Get-Process git`, look at start times). Never delete a lock a running
   process owns.
2. Remove the stale lock in the worktree's admin dir: `<repo>/.git/worktrees/<wt>/index.lock`.
3. `git reset` (mixed): unstages everything, leaves the working tree alone.
4. `git checkout -- .` restores the missing files from HEAD -- **but it also reverts your own uncommitted edits**.
   Save them (or keep the edited file outside the tree) and re-apply afterwards; a restored clean status that
   lost your change reads exactly like "the fix never applied".
5. Assert `git status --porcelain` is empty before editing again, then commit only your path.

## Verify the failure on CURRENT main before fixing it

A log from a run twenty minutes old can describe a defect that is already fixed upstream — acting on
it produces a fix that lands nothing and a confident claim that has to be retracted. Reproduce the
failing test against current main first:

```bash
git clone --depth 1 --filter=blob:none --sparse https://github.com/<o>/<r>.git <dir>
git -C <dir> sparse-checkout set .github/workflows tests tools alpha_engine docs audit_dashboard theory_lab shared
python -m pytest tests/<the-test-file> -q --no-header      # against current main
```

A full clone of this repo exceeds a 300 s tool timeout; the blobless sparse clone lands in seconds.

When no checkout carries the files you are touching, the cheapest proof is a two-file sandbox instead of a clone: fetch `tools/<mod>.py` and `tests/test_<mod>.py` from raw, write them under `<tmp>/tools/` with an empty `tools/__init__.py`, and run `python -m pytest tests/test_<mod>.py -q` with cwd `<tmp>`. Deferred imports inside functions need nothing; only stub repo packages that are imported at module level. Extend the test file with a failing case BEFORE the fix and require it to fail there, or the sandbox proves nothing about the defect.
`sparse-checkout add <dir>` as fixtures demand it — a test importing a data file from a directory you
did not check out fails at collection (`FileNotFoundError: ...\theory_lab\ELIMINATION_CRITERIA.json`),
which reads like a repo defect rather than a missing checkout.

**A stored copy is a snapshot, not main.** A mirrored corpus copy of a workflow (any `WORKFLOWS/*/latest/*.yml`-style
archive) predates whatever landed after its capture commit: classifying triggers from one reported a still-unfiltered
`pull_request:` on a workflow whose path filter had already shipped, which reads as a live defect and is a redundant
commit waiting to happen. Read the trigger from `git show origin/main:<path>`, and re-check the same way before
publishing that a trigger is missing.

The same applies to a step's NAME and its behaviour, not just to triggers. Quoting a stale stored copy that
still read `(sequential, per-target verified)` produced a published claim that a commit had parallelised a
step without updating its name — main had said `(parallel, per-target verified)` for an hour, and the claim
had to be retracted. Before any workflow detail goes into a report, refresh the snapshots
(`tools/refresh_workflow_yaml.py --check`, then `--write`) or read `contents/<path>?ref=main` directly;
and when a stored copy and main disagree, main wins and the snapshot is the thing to fix.

When a guard rejects your fix, **its own numbers are the spec**: the horizon guard refused 30 days
with `horizon_days 30 outside [180, 1825]`, and the passing values were `1825` and
`end_date = forward_start + 1825d`. Read the assertion message for the bound instead of guessing a
plausible value.

## Swallowed `ModuleNotFoundError`s: the repo already ships the guard, use its spelling

`.github/workflows/workflow-pythonpath-guard.yml` runs `tools/check_workflow_pythonpath.py`
(tests in `tests/test_workflow_pythonpath.py`). It flags any `python <subdir>/script.py`
step whose script imports a **repo-root** package, unless the step carries `PYTHONPATH`
containing `${{ github.workspace }}` at step, job or **workflow** scope, or the script
bootstraps an ancestor onto `sys.path` itself. So a workflow-level
`env: PYTHONPATH: ${{ github.workspace }}:${{ github.workspace }}/alpha_engine` is both the
accepted spelling and the cheapest fix; setting it once per workflow beats patching each
script.

A **root-level** script (`python live_trading_bot.py`) is NOT a violation in either
sense: `sys.path[0]` is already the checkout root, so `import shared` resolves and the
guard deliberately leaves it alone. Before "fixing" a card that lists root-level
scripts, check the guard's own run for the sha it names (`gh api
repos/<o>/<r>/actions/workflows/workflow-pythonpath-guard.yml/runs`) and grep the
workflow's latest job log for `No module named` — a green guard plus a clean log means
the stated defect does not exist and the fix is cosmetic. Say that, then land only the
part that is real (e.g. a swallowed failure), instead of reporting a phantom fix.

It does **not** cover a top-level import of a module that lives *inside* a package dir:
`KIMI_RISEOFTHECLAW/live_scanner.py` does `from transaction_costs import ...` and the module
is `alpha_engine/transaction_costs.py`, so the guard stays green while the run prints
`[v11.6] transaction_costs not available (using defaults): No module named 'transaction_costs'`
and silently uses a flat 0.7% cost model. Hence the `alpha_engine` entry in PYTHONPATH.
Such failures never turn the run red — grep the log for the fallback line, never trust the
conclusion (50 of these sat inside SUCCESSFUL runs on 2026-12-08).

Prove the fix from the log, not the conclusion: one `Transaction cost model loaded` line and
zero `No module named 'transaction_costs'` / `not available` lines, with the `PYTHONPATH: ...`
env dump visible in every step. Workflow-level `env:` appears in each step's env banner, which
is the cheapest proof the value reached the interpreter.

## A long-running monitor step must tolerate exit 124, not `|| true`

`timeout 840 python live_spike_trader.py || true` makes a 14-minute run cap work, but it
also hides import errors, crashes and tracebacks behind a green job. Under the runner's
`bash -e` use `rc=0; timeout 840 python ... || rc=$?` then fail on any rc other than 0
and 124 (GNU `timeout`'s cap), with an `::error::` annotation. Test the snippet locally
against fake exit 0/3/124 before pushing.

**Tolerating 124 is only half the fix — without `-u` the step's output never reaches the log.**
`timeout … python script.py` gives Python a pipe, so stdout is block-buffered and the SIGTERM at
the cap discards it: the job runs the full 14 minutes, does real work, and logs nothing between
the install steps and the cleanup. A reviewer then reads that emptiness as "the job fetched no
data", which is a different (and wrong) defect. Add `python -u` in the step **and**
`PYTHONUNBUFFERED: "1"` in the step or job `env:`, then re-dispatch and confirm the per-cycle
counters appear before diagnosing anything about the data itself.

## Pitfall: a report-only step still shows up as a failed annotation

A run page's "Process completed with exit code 1" is not proof that the step
turned the job red. Resolve the annotation's `job/<id>#step:N` anchor to the
step NAME, and read the step body: `continue-on-error: true` plus an
unconditional `exit 0` makes a step report-only, yet its failed marker and
warning annotations still render on the run. On 2026-12-08 `Declared cost is the
basis of every published statistic (reports)` (`tools/check_cost_basis.py`) was
blamed for "every CI Tests run is red on main"; it was report-only, and both
matrix legs actually failed at step 12, `Run all tests (gating — known-drift
quarantined)`. Cheapest public evidence: the workflow page embeds every run's
`status`/`conclusion` in JSON (parse on `"runNumber"`), the run page's
annotations carry `#step:N` anchors, and the job page lists the step names.
Logs and junit artifacts need sign-in, so name the failing STEP from the
annotation, not the failing test.

## Verifying a landed commit when `gh` is rate-limited or unauthenticated

`gh api` can 403 (`API rate limit exceeded for user ID ...`) and `gh auth status` can
report an invalid keyring token even though `git push` works fine. The push itself is
the authority: `git ls-remote origin refs/heads/main` returns your commit when the
server accepted it (content-addressed), and `git ls-tree origin/main -- <paths>`
prints the blob shas that are actually on main.

**A shallow clone fakes history — do not read its shape as a repo event.** With `--depth N` the oldest fetched
commit has no parent in your clone, so `git show <that-commit>` renders every file it touches as
`new file mode 100644` and `git log -S <string>` attributes an old change to it. Both read exactly like "someone
created this workflow today" / "this line was just introduced". Before drawing a conclusion from a shallow log, check
`git rev-parse --is-shallow-repository` and deepen (`git fetch --depth=200 origin main`) until the commit you are
reading has a parent in the clone. `git log --oneline <path>` for a file's real history is safe at any depth. **`git merge-base --is-ancestor` is NOT** — it answers "is there a path in *my* history", and a shallow clone may hold both commits without the commits that connect them, so it returns 1 ("no") for a genuinely related pair. Measured 2026-12-09: `git merge-base --is-ancestor e2e59c6995 fb707aa5e` returned non-zero in a `--depth 80` clone, while `GET /repos/{r}/compare/e2e59c6995...fb707aa5e` returned `{"status":"ahead","ahead_by":107,"behind_by":0}`. Use the compare endpoint for ancestry; a non-zero merge-base on a shallow clone means "cannot tell", never "not an ancestor".

**The graft point is not necessarily an old commit — it is whatever your clone last anchored on, so YOUR OWN recent
commit can be it.** A landing verification of `e2e59c6995` reported `git show e2e59c6995 -- audit_dashboard/template.html`
as `new file mode 100644, @@ -0,0 +1,19351 @@` and `git log --diff-filter=A` naming the same commit — i.e. "my edit
created a 19k-line file that replaced the generator's template". Both were false (`--is-shallow-repository: true`),
and acting on them would have reverted a correct commit as a self-inflicted regression. When a *recent* commit's
diff claims an add, confirm it out-of-band before touching anything:

```bash
gh api "/repos/<o>/<r>/commits?path=<path>&per_page=6" --jq '.[]|"\(.sha[0:10])  \(.commit.author.date)  \(.commit.message|split("\n")[0])+"' | cat
```

Real file history (several commits) means the local "add" is a graft artifact; only an API history that begins with
your commit is evidence you created a file. Never revert, restore or `git rm` on a shallow-clone add signal.

**`raw.githubusercontent.com` is a CDN, not main — and it lags a fresh commit.** After a push it kept serving the
pre-push file for minutes, *including* with a cache-busting query param, which reads exactly like "the push silently
failed". `git show origin/main:<path>` and `git merge-base --is-ancestor <sha> origin/main` (rc 0) had the truth
the whole time. Verify a landing with git; use the raw URL only for content you know predates the push.

### Pushed is not landed: a stale-checkout commit can revert your file minutes later

A push that succeeds, and a tree read that confirms it, still do not prove the fix is in place. On this repo a
long-running publisher (the payload/deploy jobs run 60-125 min) can commit a **stale working tree over your
file**, restoring the pre-fix content while your commit stays an ancestor of main. Measured: a workflow edit
landed, was read back correctly from main, and 23 minutes later the blob on main was byte-identical to the
pre-fix version - so the next run of the "fixed" workflow still behaved the old way and the fix report had to
be retracted.

- **Re-verify at two points, not one:** >=20 min after the push, then again after the next run of the workflow
you changed. The second is the real test - that run's commit is what shows the behaviour changed, and a revert
shows up in it immediately (its `files` list still contains the path you removed).
- **Detect a revert by blob sha, not by log tools:**

```
gh api "/repos/<o>/<r>/contents/<path>?ref=main"          --jq .sha
gh api "/repos/<o>/<r>/contents/<path>?ref=<your-commit>" --jq .sha
```

Different shas plus `GET /repos/<o>/<r>/compare/<your-commit>...main` reporting your commit is an ancestor
means someone overwrote the file. Neither of the cheaper tools is evidence: `commits?path=` is advisory and has
failed three different ways in one session - returned "no commits since X" for a path that demonstrably changed,
reported a file's last commit as days old when the file had changed hours earlier, and returned HTTP 500 for a path
that exists. Do not build a conclusion on a single read of it; and `git log -- <path>` on a shallow clone blames the
graft/boundary commit and prints the whole tree as added (~53k `new file mode`) - that is the clone's graft,
not a repo event.
- **Recover through the contents-API PUT** against the current sha, not with another git push: the clone that
just lost a rebase carries a polluted tree and will sweep foreign files into your commit.
- **Report it as "landed, re-check pending", never "fixed".** On this repo a fix is not durable until a later
run of the same workflow commits without the reverted line and the blob on main is still yours.
- **The revert vector to grep for is `git pull --rebase -X theirs`, not a bare `git add -A`.** Scoped adds
  (`git add -A -- <dirs>`) cannot resurrect a file outside their paths, and the repo's guards already
  enforce that scoping, so the surviving primitive is the conflict strategy: `-X theirs` resolves a rebase
  by preferring the *runner's* content over main, so any stale copy a long job still holds wins. Enumerate
  before blaming a workflow:

```
grep -rlE -- '--rebase[^\n]*-X[[:space:]]*theirs' .github/workflows/
```

  Measured 2026-12-09: 8 workflows / 10 occurrences, and the job that produced the pre-fix blob
  (`audit-dashboard`, 60-125 min per run) was among them. A job that checked out before your push and
  resolves with `-X theirs` will publish its whole stale tree, including your file.
- **Do not convict the commit from its API `files` array.** The commit that carried the reverted blob listed
  53 files (all `*_data/*.json`) and no workflow file at all, while the path's content demonstrably changed.
  Compare blob shas (`contents/<path>?ref=<sha>`) to establish *what* changed; treat any per-commit or
  per-path file list from the API as advisory, and never use it to name the workflow responsible.

#### When a feature commit loses only its code half, the symptom is failing tests

A feature often lands as ONE commit: new tests plus the wiring they exercise. If a later stale-tree commit reverts
only the wiring, main goes red with a test that asserts the new behaviour and a function that returns the old
answer (`assert (None, 'yfinance failed') == (None, 'yfinance+equity_failover failed')`). That reads like a test
defect and invites "relax the assertion" — it is a revert. Check the code half before touching either side:

```python
def at(ref):                     # gh api contents/<path>?ref=<ref> -> base64 -> text
    ...
old, new = at(landing_sha), at("main")          # landing_sha = the commit that added the feature
for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(
        None, new.splitlines(), old.splitlines()).get_opcodes():
    if tag != "equal":
        print(tag, "main:", new.splitlines()[i1:i2], "landing:", old.splitlines()[j1:j2])
```

- **All differences are blocks the landing commit added** -> the implementation was reverted and the tests are
  right. Republish that commit's exact content through the contents-API PUT (`sha` = main's current blob). Do not
  hand-write a patch to the current file: you would be reconstructing what already exists. `py_compile` it first,
  and state in the commit message that the two versions differ by exactly N blocks so a reviewer can falsify it.
- **Any other difference** -> main has moved on deliberately; you are looking at a real conflict, not a revert.
  Stop and merge by hand.

Why the code half tends to be the victim: the reverted wiring fails SILENTLY (a missing `try/except` import path
falls back to the old single-source answer) while the tests it lost keep failing LOUDLY. The loud signal is the
revert, not the bug, so "the new test fails" is evidence to restore — never a reason to weaken the assertion.

Before restoring, confirm the revert is real and not a stale read: `contents?ref=` twice, minutes apart, plus
`compare/<landing_sha>...main` showing your commit still an ancestor. Then validate with a dispatched run — a push
run on main will be cancelled by the next commit and give you no verdict.

To watch the triggered runs without the API, fetch the public Actions HTML with a
plain UA (`urllib` is enough):

- `.../actions/workflows/<wf>.yml` embeds the newest run id for the pushed sha
- `.../actions/runs/<id>` carries `data-job-id=...`, `data-concluded="true|false"`
  and `aria-label="completed successfully: "`; poll until `data-concluded="true"`
- `.../commit/<sha>/checks` lists every workflow run triggered by the commit

A `CI Tests` run stuck at `Status Waiting` is the repo-wide concurrency backlog,
not a failure of your change — the path-filtered gates (Schedule Guard Gate, lint
job in CI) still run and report on their own.

## This host: a stale token in `url.insteadOf` overrides every credential helper

`git push` failing with `remote: Invalid username or token` while `gh auth status` is healthy is the global
config, not the token: `git config --global --get-all url.https://github.com/.insteadof` shows an
`https://eltonaguiar:<old-token>@github.com/` rewrite that embeds an expired token into every github.com URL,
and URL credentials win over `credential.helper`. Do not edit the user's global config. Push to a URL that the
rewrite cannot match (`https://github.com:443/...`) and supply the fresh token through an inline helper whose
secret comes from the environment, never argv:

```python
tok = subprocess.run([GH, "auth", "token"], capture_output=True, text=True).stdout.strip()
helper = '!f() { echo "username=eltonaguiar"; echo "password=$GH_TOKEN"; }; f'
git("-c", "credential.helper=", "-c", f"credential.helper={helper}",
    "push", "https://github.com:443/<o>/<r>.git", "<branch>:<branch>", env={**os.environ, "GH_TOKEN": tok})
```

The `:443` host also stops the rewrite (prefix match is literal), and the empty `credential.helper=` clears the
broken `/tmp/ghcred.sh` helper that the global config points at. If `/tmp/ghcred.sh` is the only thing missing,
recreating it as `exec gh auth git-credential "$@"` repairs normal pushes too.

## This host: the pre-commit hook needs a `python3` shim

`.git/hooks/pre-commit` (in the full clone) runs
`python3 C:/Users/zerou/AppData/Local/hermes/scripts/validate_workflows.py . --summary`
whenever a staged file matches `.github/workflows/*.y*ml`. On this host `python3` resolves
to the WindowsApps alias and the commit aborts with `Permission denied`. Do **not** reach
for `--no-verify` — that hook is the only local workflow validation (it catches broken
`run:` blocks before CI). Put an executable shim first on PATH instead:

```
mkdir -p $SHIM && printf '#!/bin/sh\nexec "C:/Users/zerou/AppData/Local/Programs/Python/Python314/python.exe" "$@"\n' > $SHIM/python3
chmod +x $SHIM/python3 && PATH="$SHIM:$PATH" git commit -m ...
```

Same tool run by hand gives `RESULT: PASS` over ~420 workflow files in ~17 s.

## workflow-lint's verdict on YOUR commit is usually `cancelled`

`workflow-lint.yml` sets `concurrency: {group: workflow-lint-${{ github.ref }},
cancel-in-progress: true}` while automation pushes to main every ~1.5 min, so the lint run
for a given commit is superseded within ~30-60 s (a `workflow_dispatch` on main is
cancelled the same way, before `Install actionlint` even runs). To get an authoritative
green, find a **later push run on main whose sha is a descendant of yours**:

```
gh run list --repo <repo> --workflow workflow-lint.yml --branch main --limit 20 \
  --json databaseId,status,conclusion,headSha
# then: git merge-base --is-ancestor <your-sha> <that-headSha>  -> rc 0 means it covers you
```

The job log then prints `actionlint OK on N files` (N ~420) plus the extra gates
(`No cron fires at minute 0`, the silent-`continue-on-error` ratchet, the queue-exemption
set). Those steps validate the whole tree, so a descendant commit is real evidence for
your file.

### The same is true of `ci-tests`: `cancelled` is not a verdict

The gating suite uses latest-wins concurrency on `push` while this repo commits every 1-2 minutes and the
suite takes 6-13, so push runs on main are almost always superseded. A six-run window on main has been read
as five `cancelled` plus one in flight with **no completed verdict at all**. The consequence is not cosmetic:
a change merged inside such a window has never executed a test, yet `commits/<sha>/check-runs` renders its
`test (3.11)` / `test (3.12)` jobs as `cancelled` — neither pass nor fail. Never read that as green, and never
report "tests pass" from a cancelled job.

The designed gate is the scheduled run (`17 */4 * * *` here), keyed per-sha so it cannot cancel or be cancelled
by push runs. Check a change is inside that gate's tree with the compare endpoint, not with local history:

```
gh api "/repos/<o>/<r>/compare/<your-sha>...<scheduled-run-head>" --jq '.status+" ahead "+(.ahead_by|tostring)'
# "ahead ahead 0" (or "identical") means that green scheduled run covers your commit
```

When you need a verdict before the next scheduled slot, dispatch one — dispatch is keyed per sha, so it cannot
displace a push run and cannot be displaced by one:

```
gh workflow run ci-tests.yml --repo <o>/<r> --ref main   # then cite the dispatched run id
```

Check the push `paths:` filter before concluding tests were skipped for a bad reason: a change limited to
tools, docs or data may legitimately not trigger the suite, which is a different fact from cancellation.

### A `cancelled` run with ZERO jobs started is queue starvation, not a concurrency setting

`conclusion=cancelled` covers two unrelated failures, and they need opposite fixes. Distinguish them
by whether a job ever started:

```
gh api repos/<o>/<r>/actions/runs/<id>        --jq '"\(.created_at) \(.updated_at) \(.status) \(.conclusion)"'
gh api repos/<o>/<r>/actions/runs/<id>/jobs   --jq '.jobs|length'      # 0 => no runner ever picked it up
```

A run whose `created_at` and `updated_at` are ~an hour apart **with zero jobs** sat `PENDING` for a
whole interval and was dropped when the next trigger queued into the same concurrency group.
`cancel-in-progress: false` does **not** protect it: that flag governs *in-progress* runs only, and
GitHub keeps one pending run per group, so anything that waits longer than its own schedule
interval is cancelled by its own successor. Raising timeouts, retry budgets or concurrency settings
cannot fix a job that never reaches a runner.

- **This is how a remediation sweep silently stops working.** A sweep scheduled at `:54` plus a guard
  sampling at `:01` reads as a permanent data defect: the sweep is cancelled an hour later, so its
  correction never lands before the next sample, and the guard reports the identical finding every
  tick. Before diagnosing the data, check whether the thing that fixes the data is running at all —
  one successful run of the sweep in the window is the proof it is not starved.
- **Fix:** pin short CPU-only jobs to a hosted runner. For a job that installs a couple of packages
  and finishes in minutes, `runs-on: ubuntu-latest` beats `runs-on: ${{ vars.ACTIONS_RUNNER_LABEL || 'ubuntu-latest' }}`,
  which places it in the saturated self-hosted pool. Keep the self-hosted label for the genuinely
  long or hardware-bound jobs. State the observed run ids and the pending duration in the commit
  message so the pin reads as measured, not stylistic.
- **A data-quality guard red has three possible owners, and they are different fixes:** the writer
  (a code path emitting a non-canonical value), the rows (legacy data the repo's own normaliser would
  rewrite), or the remediation (not running). Check the normaliser's mapping table for the exact rule
  and apply that same rule to any manual cleanup — stamping the tool's own marker (e.g.
  ` (STATUS_STANDARDIZED)` on `exit_reason`) keeps hand-fixed rows indistinguishable from swept ones
  and lets a later audit reconcile them.
- **Grep `updates/` for the defect name before doing your own root-cause analysis.** This repo's
  agents commit a write-up per fix, so the cause is often already documented and merged while the
  symptom persists — the remaining gap is usually the remediation path, the runner, or un-normalised
  rows (see above), not the diagnosis.

### Read `= ERRORS =` as well as `= FAILURES =`: a setup error is a dead guard

pytest reports two independent sections, and a summary line can read `4 failed, 10684 passed ... 8 errors`.
`ERROR at setup of <test>` means the test body never ran, so every assertion in that module has been
unenforced for as long as the error has existed — the job is red, but the guard it appears to provide does
not exist. Parse both, and treat the absence of each section in the log as the clean signal:

```python
re.findall(r"(?:FAILED|ERROR at setup of) ([\w/\.]+\.py::[\w:\[\]-]+)", log)
'"= FAILURES =" in log', '"= ERRORS =" in log'      # both False = nothing failed and nothing errored
```

Repairing such a fixture is not cosmetic: it switches the guard back on and can immediately surface a real
failure that was hiding behind it. Expect that rather than treating it as a regression you caused — one
fixture repair here unblocked eight tests, and the first one to run failed legitimately.

The usual cause is a fixture asserting on a *literal position* in a generated block
(`assert lines[0].strip() == "python3 - <<'PYEOF'"`), which any comment inserted above the block breaks.
Locate the marker and assert its uniqueness rather than its index, so the fixture still fails when the thing
disappears instead of failing whenever its surroundings move.

### Pin the property, not the mechanism

A test that bans a symbol (`assert "ThreadPoolExecutor" not in deploy_code`) fails as soon as an unrelated
part of the same step legitimately gains one, and the tempting fix — deleting the assertion — discards the
guarantee it was protecting. Before choosing a side, read what the test's own message promises and check
whether the new code still keeps that promise by another means. Here the message was "parallel FTP to three
hosts makes partial success the norm"; the newer code answered it with a per-site status object and an
`::error title=...-target-failed::[<site>]` emission, so the assertion was rewritten to require the
attribution marker and to require a lock whenever the pool is present. A blanket symbol ban is a mechanism;
the guarantee is attribution.

## A red actionlint may be someone else's config file

`.github/actionlint.yaml` is parsed by actionlint itself; duplicate `paths:` keys make it
exit **3** for every workflow in the repo:

```
could not parse config file ".../.github/actionlint.yaml": yaml: unmarshal errors:
  line 123: mapping key ".github/workflows/x.yml" already defined at line 93
```

That is a repo-wide breakage introduced by whichever commit last rewrote the map — check
`git log -- .github/actionlint.yaml` before blaming your diff. Prove your own file
independently: download `actionlint_1.7.7_windows_amd64.zip` from the rhysd/actionlint
releases, copy the workflow into an empty dir with **no** `.github/actionlint.yaml`, and
run `actionlint.exe -no-color -shellcheck= .github/workflows/<yours>.yml` there (rc 0).
actionlint auto-discovers the config from cwd, so the config-free dir is the point.

## Getting run evidence while REST is exhausted

- Job logs work without admin: `gh api repos/<o>/<r>/actions/jobs/<job_id>/logs`
  (the **run**-logs endpoint can 403 `Must have admin rights`).
- Artifacts (a workflow's own uploaded JSON/log) download fine:
  `gh api repos/<o>/<r>/actions/artifacts/<artifact_id>/zip > a.zip` — fetch with `gh`,
  not `urllib` (urllib keeps the `Authorization` header across the signed redirect and 401s).
- REST core quota resets hourly; `gh api rate_limit` is free. GraphQL has its own budget
  and answers run/check status meanwhile.

## A secret must exist before the commit that stops using the literal

A sweep that replaces a working literal with `${{ secrets.X }}` is **fail-closed**: the workflow is green today and goes
red on its next cron if the secret is absent, and a PHP endpoint starts returning 500 the moment the deploy lands. Both
read as "the change broke production" when the real defect is a missing precondition, and the red first appears hours
later on a schedule you are not watching.

**A missing secret is an empty string, and an endpoint's own token check then answers 403 `{"error":"Forbidden"}`** -
which reads exactly like a WAF/bot block and sends you after User-Agents. When a fetch step 403s while a ping to the
same URL passes, run `gh secret list` before touching headers: forward-observations-ingest was red for days because
`DB_SCRIPT_TOKEN` did not exist, and the deploy step was re-uploading the PHP with an empty token (clobbering the
working one) on every run. The mergeable fix is a named guard step that refuses to deploy when the secret is empty;
the unblock is the owner setting the secret.

**When the workflow itself deploys the endpoint, the secret's value IS the endpoint's token - do not hunt for the old one.**
The deploy step re-uploads the PHP with whatever the secret holds, so probing the live endpoint with candidate tokens
(the user's guess, the empty string, sibling keys) answers 403 for all of them and proves nothing: the accepted value is
unknown by construction and about to be replaced. The efficient path is: set the secret from stdin
(`gh secret set X --body` never on argv; `subprocess.run([...], input=value)`), dispatch the workflow, wait for success,
then verify from outside - the endpoint must answer 200 `{status:ok}` with that token and still 403 a wrong one
(fails closed). Read the run log for the deploy ping and the row counts before declaring it fixed; a green run alone
is not proof the endpoint rotated.


Order the work, then prove the consumer can see the value:

1. `gh secret list --repo <o>/<r>` and confirm every name the diff introduces **before** the merge — not after the
   first red run.
2. **Actions:** the secret must be exported in the step, `env: X: ${{ secrets.X }}`. A `${{ secrets.X }}` interpolated
   into a shell string that is never exported is empty, so the workflow looks migrated and still sends nothing.
3. **PHP on shared hosting:** `getenv('X')` only sees what php-fpm or an env file provides on the server. A secret
   handed to the FTP deploy step does **not** become an environment variable in the request. Before merging, either
   deploy an env file / config alongside the code, or keep a documented fallback that `error_log`s loudly when unset.
4. **Close the loop after the merge:** read the next scheduled run's log for the variable, and curl the endpoint for a
   non-500 body. Until that run happens the change is "landed, unverified" — say exactly that rather than "fixed".

When the secret cannot be created yet, split the work: create the secret, then land. Never land first and treat the
red cron as the test — on a repo that fires every few minutes the red also trains everyone to ignore red.

- **A shared credential secret is a canary — when the endpoint flips to unavailable, check the secret's mtime first**

Secrets named `*_DB_*` / `*_ADMIN_KEY` are shared across many workflows. Any agent can overwrite one as a side effect of
unrelated work, and the failure **does not appear at write time** — it shows up on the *next deploy* that ships the new
value. Measured multiple times in one day on this repo: a `TORONTOEVENT_DB_*` secret was rewritten to the wrong account by an
unrelated task, and the next scheduled deploy silently repointed the endpoint to a database account it cannot read, so the
live endpoint flipped to `db:"unavailable"` while the PHP was unchanged.

- **Diagnose the timestamp first, not the PHP.** When a live endpoint that reads its credentials from repo secrets goes
  unavailable, read the secret's `updated_at` (`gh secret list --repo <o>/<r>`). If a secret's mtime is *after* the
  endpoint's last healthy run, that secret is the cause — the PHP is the victim, not the bug.
- **A single restore is not durable — the overwrite can recur.** One external actor re-wrote the same two secrets ~20 min
  after a restore, three times in a day. Before trusting a fix, re-read the secret's mtime immediately before the next
  verification run, and identify the external writer (grep workflows for `gh secret set`; if none do, the writer is outside
  the repo — state that rather than assuming the fix held). Do not report "fixed" until a run on the restored value is green
  **and** the secret's mtime has not moved since your set.
- **Verify the correct value before restoring.** Confirm the intended credential actually connects (`SELECT CURRENT_USER()`,
  a row count) before writing it back; the deployed value being wrong is the fact, and restoring the known-good account is
  the fix.
- **A server-side constant defeats any secret.** If the endpoint validates against a hardcoded constant in the repo
  (e.g. `$ADMIN_KEY='***';`), then *no* secret value will ever authenticate no matter how it is spelled in the workflow.
  Verify the endpoint's expected value matches what the workflow sends before concluding a secret is the whole fix — probe
  the live endpoint with the candidate value and confirm `ok:true` before assuming the plumbing.

### `curl -w %{size_download}` can report 0 on a healthy endpoint

With `--compressed`, `curl -o /dev/null -w '%{http_code} %{size_download}'` can print `200 0` even when the response body
is complete — the compression/probe path undercounts. Do not call a 0-size 200 "empty body"; fetch the real body and check
it (e.g. look for `ok:true`) before classifying a regression.

## Local test runner on this host

The Hermes python has no pytest and PYTHONPATH leaks break the system python, so:

```
PY=C:/Users/zerou/AppData/Local/Programs/Python/Python314/python.exe
env -u PYTHONPATH -u PYTHONHOME -u VIRTUAL_ENV PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
  "$PY" -m pytest tests/<file> -q -p no:cacheprovider
```

`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` is required: global seleniumbase/langsmith plugins
collide on `--browser` before collection.

### Pitfall: stale tool copies in the Hermes scratch dir shadow the repo's own tools

A Kanban worker whose workspace lives under `.../hermes/cache/scratch/<task>` gets
`.../hermes/cache` and `.../hermes/cache/scratch` injected into `sys.path` ahead of
the checkout. Any earlier agent's stray `hub_forward_progress.py` / `hub_prereg_forward.py`
/ `trade_unit.py` in scratch then wins over `tools/`, and tests fail with errors the
repo does not have (`AttributeError: module 'hub_forward_progress' has no attribute
'expected_gates'`, `KeyError: 'net_pct'`) while the traceback path reads `..\<module>.py`.
Diagnose with `print(mod.__file__)` inside pytest before believing the failure; fix by
moving the strays aside for the run, or run pytest from a checkout **outside**
`hermes/cache/scratch`. Restore anything you moved that is not yours.
