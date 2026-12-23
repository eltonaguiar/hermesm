# Secret-leak scrub (history purge + containment)

## When to Use

- A file containing credentials (API keys, passwords, tokens, .env) has been
  committed to a GitHub repo and the user asks to scrub/remove it.
- A credential is hardcoded as an `os.environ.get("X", "<literal>")` default in
  source, so there is no secret *file* to find (see the section near the end).
- The user wants a repo privatized and you must decide if it is safe
  (no GitHub Actions, no Pages).
- `gh auth status` says the token is invalid but you need push access.

When a secret file (API keys, passwords, .env) is committed to a GitHub repo:

## 1. Assess scope first

- `git log --all --oneline --name-only -- <file>` — find every commit that
  touched the file (spread across branches, not just HEAD).
- `git ls-tree origin/main -- <file>` — is it still in the default branch's tree?
- `git branch -a --contains <sha>` — which refs still reach a leaked commit.
- Check the repo is not mirrored/forked to a public location you can't scrub
  (a fork keeps the blob reachable): `gh api repos/<owner>/<repo>/forks
  --jq '.[] | {full_name}'` (paginate with `?per_page=100`; empty output
  means a fork in the API, not in the page). The GitHub UI's dangling-commit
  page itself says "may belong to a fork outside of the repository" — if a
  fork still contains the old commit, the object stays alive.

## 2. Purge from all history with filter-repo

```bash
# install once: python3 -m pip install git-filter-repo
python3 -m git_filter_repo --path <file> --invert-paths --force
```

- `--invert-paths` keeps everything EXCEPT the listed path.
- filter-repo refuses to run on a dirty tree and **removes the `origin`
  remote** — re-add it: `git remote add origin <url>`.
- Verify BEFORE pushing:
  - `git log --all --oneline --name-only -- <file>` → empty
  - `git ls-tree HEAD -- <file>` → empty
  - `git rev-list --count HEAD` → sane (rewrite preserved commits)

## 3. Force-push the rewritten history

- `git push --force-with-lease origin main` — if it fails with `stale info`,
  the tracking ref is stale from the rewrite; `git fetch origin main` first,
  then push again.
- Confirm remote HEAD == local rewritten HEAD via `git ls-remote origin refs/heads/main`.

## 4. Contain the dangling blob (critical)

**Even after the rewrite pushes, GitHub still serves the old commit's blob on
raw.githubusercontent.com/<sha>/<file> — it keeps unreachable objects until
garbage collection.** The URL you were given for the leak keeps returning
200 with the file content.

- Make the repo PRIVATE (`gh repo edit <repo> --visibility private
  --accept-visibility-change-consequences`) — this makes the dangling blob
  unreachable to the public (anonymous API returns 404 for the repo, the old
  commit, and the blob page).
- Verify with `curl -s -o /dev/null -w '%{http_code}'` on the OLD blob URL —
  expect 404 / 0 bytes for ANONYMOUS access once private.

**Private ≠ gone for authorized users.** Making the repo private stops *public*
exposure only. The owner (and any collaborator) can still open the dangling
commit's blob by exact SHA while logged in — the raw URL carries the access
via `?token=...` on the URL, and the web UI shows the dangling commit with
"This commit does not belong to any branch on this repository, and may belong
to a fork outside of the repository." Do not tell the user it is fully
removed just because the anonymous request 404s. The only ways to force
removal of the dangling object are:

1. **GitHub Support purge request** — file a support ticket asking to purge
   the unreachable commit SHA from the repo. Non-destructive; takes hours to
   days. This is the recommended path when the repo must keep its history.
2. **Delete + recreate the repo** — immediate and guaranteed, but you lose
   history/stars/forks. Only acceptable when the repo is private and
   low-value (check: zero forks, zero open PRs, no Pages). Requires the
   `delete_repo` scope: `gh auth refresh -h github.com -s delete_repo`
   prints a device code the USER must enter at https://github.com/login/device
   — the command blocks until they approve, so run it in the background and
   tell the user the code. Then `gh repo delete <owner>/<repo> --yes`, and
   recreate: `gh repo create <owner>/<repo> --private --source . --push`.
   Pitfall: `gh repo create --source . --push` fails with "Unable to add
   remote origin" when the local clone still has an `origin` remote — the
   create succeeded but the push was SKIPPED (new repo has empty default
   branch). Fix: `git remote set-url origin <url>` (or add it), then
   `git push -u origin main` explicitly; verify `defaultBranchRef` is set
   and remote HEAD == local HEAD afterwards.`
3. Wait for GitHub's own garbage collection — timing is unguaranteed; do not
   present this as the fix.

## 5. Rotate every credential in the leaked file

A scrub removes the file; it does NOT un-leak the keys. Anyone who saw the
file before the scrub can still use the credentials. The user must rotate
each key; after rotation, re-verify new keys through the router / provider.

## Privatization rule (user standing preference)

Only make a public repo private when it has **no GitHub Actions and no Pages
site** — i.e. no impact. Check first:

- Workflow count: `gh api repos/<owner>/<repo>/actions/workflows --paginate
  --jq '.workflows[] | {name, path, state}'` (output is newline-delimited JSON
  — parse line-by-line, not as one array).
- Pages: `gh api repos/<owner>/<repo>/pages --jq '.html_url'` → non-404 means
  a live Pages site (private breaks it unless paid plan).
- Deploy workflows: scan for lftp/scp/rsync/`tools/deploy_*.py` invocations —
  those push to a live site; disabling/privatizing them breaks production.

If a repo has Pages or deploy workflows, do NOT privatize it — scrub the
sensitive files instead (steps 1–4).

**Some repos must stay public by user intent — never include them in a
privatization sweep.** Portfolio/showcase repos must remain public on purpose
for job-applications/visibility. For those, the only safe leak treatment is a
history scrub (steps 1–4), never privatization. When asked to privatize "all
flagged repos", first separate must-stay-public portfolio repos from
privatizable ones, and confirm the keep-public list with the user before
sweeping.

## The other leak shape: a live key hardcoded as an `os.environ.get` default

Not every leak is a committed `.env` or key file. A credential used as the *fallback* of an environment
read is invisible to filename-based scans:

```python
FMP_API_KEY = os.environ.get("FMP_API_KEY", "<32-char live key>")
```

### Find it by shape, not by filename

```bash
git grep -n -E \
  'os\.environ\.get\(\s*["'"'"'][A-Z0-9_]*(PASS|SECRET|TOKEN|KEY)[A-Z0-9_]*["'"'"']\s*,\s*["'"'"'][^"'"'"']+["'"'"']' \
  origin/main -- 'alpha_engine/*.py' 'tools/*.py' 'scripts/*.py'
```

Triage every hit. Most are placeholders (`demo`, `NONE`) or already-stale values (a DB password that
no longer authenticates — prove staleness by attempting the login, then leave it as a separate change
rather than bundling it). The finding is the one whose default is long, high-entropy **and still works**.

### Liveness is decided by the provider's status code, not by the string

Call the provider with the literal and read the HTTP code:

- `401` / `403 Invalid API KEY` → already revoked; low urgency.
- `429 "Limit Reach … upgrade your plan"` (FMP) → **the key is VALID**, merely out of quota. This is
  the dangerous case: a 429 proves the credential authenticates.
- `200` → live and billable.

Never infer liveness from the key's age or shape. Quote the code in the report — "429, not 401" is the
whole finding.

### Blast radius is the whole tree, archived artifacts included

`git grep -l -F '<literal>' origin/main` lists every copy. One key sat in 7 files: two live code files,
three archived audit HTML dumps, and an earlier security-audit markdown — i.e. a previous audit had seen
it and never acted. Note those copies; do not rewrite them (they are provenance).

### Remove from HEAD, then rotate — do not rewrite history for a live key

- Patching the literal out of live code (`os.environ.get("FMP_API_KEY", "").strip()`) stops new
  exposure and is free: the call site already fails loudly when the key is empty.
- It does **not** un-publish the value — it is in public git history and in the archived copies. State
  plainly that **rotation is mandatory** and that removing it from HEAD is not a fix on its own.
- Reserve the filter-repo procedure above for leaks the user explicitly wants purged. For a still-valid
  key in a repo with forks, rotation makes the old value worthless faster and safer than a history rewrite.
- A green server-side secret scan is not evidence: this key survived months behind a passing
  `Secret Scan` workflow, because such scanners inspect committed files and diffs, not string literals
  inside a Python default.

### Report it privately, not in a public issue

A public issue advertises the location and feeds the value to scrapers. Use a **private security
advisory** (works on a public repo; visible to maintainers only):

```bash
cat > /tmp/adv.json <<'JSON'
{"summary":"Live third-party API key committed in public repo (provider)",
 "description":"<what, where, liveness evidence, that rotation is required>",
 "severity":"high",
 "cwe_ids":["CWE-798"],
 "vulnerabilities":[{"package":{"ecosystem":"pip","name":"repository"},
                    "vulnerable_functions":["path/one.py","path/two.py"]}]}
JSON
gh api -X POST repos/O/R/security-advisories --input /tmp/adv.json
```

On success it returns `ghsa_id` and `html_url`; record the id in the PR/commit message so the rotation
request is traceable. Keep the key VALUE out of the advisory body too — location plus liveness evidence
is enough for the owner to act.

## Repo secret inventory and the 100-secret cap

Before calling a `${{ secrets.NAME }}` change safe to merge, read the inventory rather than checking one name:

```bash
# what the repo actually holds — pagination is mandatory, the cap is 100 and `gh secret list` stops there
for p in 1 2 3 4; do gh api "repos/O/R/actions/secrets?per_page=100&page=$p"; done
# what workflows reference — ONE pass, never a per-file `git show` loop (it blows the 300 s cell cap)
git grep -h -o -E 'secrets\.[A-Za-z0-9_]+' origin/main -- .github/workflows | sed 's/secrets\.//' | sort -u
```

Skip YAML *comments* before counting: a line like `# … ${{ secrets.X }} template expressions` is not a secret reference; a loose `secrets\.[A-Za-z_]` regex treats `X` as a missing name. Strip `#` lines (and the census script's own comment-skip) before the diff.

Diffing those two sets produces three findings at once:

1. **Referenced but absent** → that step has been running with an empty value all along. Exclude
   `GITHUB_TOKEN` (auto-provided) and anything set at org/environment level; a user-owned repo has neither, so
   every other name in this bucket is a real defect. Quote the count, not just the names.
   **Repair order:** alias slug typos to a name that *already exists* in the store (`X_AI_KEY` → `XAI_API_KEY`,
   `CRYPTOSCAN_API_KEY` → `CRYPTO_SCAN_KEY`) while keeping the process env var. Do not `gh secret set` a new name
   when a counterpart is already in the 99/100 list. A typo with no counterpart is owner-only — ask, do not invent a value. An alias PR does not close the umbrella issue.
2. **Present but never referenced in workflows** → the only legitimate slot-freeing candidates, and only after
   a repo-wide check: `git grep -l '<NAME>' origin/main -- . ':!.git'`. Zero workflow hits does not mean dead: a
   deploy credential referenced from `tools/*.py`, or from another repo entirely, looks exactly like this. Never
   delete one of those — GitHub keeps no secret history, so a wrong delete is unrecoverable.
3. **Env-var name collisions.** A workflow can map a *differently named* secret onto an env var that happens to
   share a secret's name (`DB_CREDENTIALS_JSON: ${{ secrets.FINDTORONTOEVENTS_DB_CREDENTIALS }}`), so a bare-name
   grep marks a dead secret as used. Match on the `secrets.` prefix only.

At the cap, every write fails identically — `gh secret set`, and a libsodium-encrypted `PUT` built from the
fetched `key_id`, both return `HTTP 400: Bad Request` with no detail. A throwaway name failing the same way is
the proof that it is the cap and not the payload.

## Credential recovery when `gh` is dead

`gh auth status` returning `401 bad credentials` does not mean no working
credential exists on the machine. In order, check:

1. Env vars: `GIT_PAT_CLASSIC`, `GH_TOKEN`, `GITHUB_TOKEN` (validate each by
   hitting `https://api.github.com/user` with `Authorization: Bearer`).
2. Windows Credential Manager: `printf 'protocol=https\nhost=github.com\n\n' | git credential fill`.
3. SSH keys: `ssh -T git@github.com`.
4. A token the user placed on disk (e.g. a Desktop text file) —
   `gh auth login --hostname github.com --with-token < file`, never echoing it.

Do not store/echo the token anywhere; use it to authenticate `gh` and push,
and leave it in place.
