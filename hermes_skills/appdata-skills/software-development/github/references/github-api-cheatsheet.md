# GitHub REST API Cheatsheet

Base URL: `https://api.github.com`

All requests need: `-H "Authorization: token $GITHUB_TOKEN"`

Use the `gh-env.sh` helper to set `$GITHUB_TOKEN`, `$GH_OWNER`, `$GH_REPO` automatically:
```bash
source "${HERMES_HOME:-$HOME/.hermes}/skills/github/github-auth/scripts/gh-env.sh"
```

## Repositories

| Action | Method | Endpoint |
|--------|--------|----------|
| Get repo info | GET | `/repos/{owner}/{repo}` |
| Create repo (user) | POST | `/user/repos` |
| Create repo (org) | POST | `/orgs/{org}/repos` |
| Update repo | PATCH | `/repos/{owner}/{repo}` |
| Delete repo | DELETE | `/repos/{owner}/{repo}` |
| List your repos | GET | `/user/repos?per_page=30&sort=updated` |
| List org repos | GET | `/orgs/{org}/repos` |
| Fork repo | POST | `/repos/{owner}/{repo}/forks` |
| Create from template | POST | `/repos/{owner}/{template}/generate` |
| Get topics | GET | `/repos/{owner}/{repo}/topics` |
| Set topics | PUT | `/repos/{owner}/{repo}/topics` |

## Pull Requests

| Action | Method | Endpoint |
|--------|--------|----------|
| List PRs | GET | `/repos/{owner}/{repo}/pulls?state=open` |
| Create PR | POST | `/repos/{owner}/{repo}/pulls` |
| Get PR | GET | `/repos/{owner}/{repo}/pulls/{number}` |
| Update PR | PATCH | `/repos/{owner}/{repo}/pulls/{number}` |
| List PR files | GET | `/repos/{owner}/{repo}/pulls/{number}/files` |
| Merge PR | PUT | `/repos/{owner}/{repo}/pulls/{number}/merge` |
| Request reviewers | POST | `/repos/{owner}/{repo}/pulls/{number}/requested_reviewers` |
| Create review | POST | `/repos/{owner}/{repo}/pulls/{number}/reviews` |
| Inline comment | POST | `/repos/{owner}/{repo}/pulls/{number}/comments` |

### PR Merge Body

```json
{"merge_method": "squash", "commit_title": "feat: description (#N)"}
```

Merge methods: `"merge"`, `"squash"`, `"rebase"`

### PR Review Events

`"APPROVE"`, `"REQUEST_CHANGES"`, `"COMMENT"`

## Commit a file + open a PR with NO local git

Use this when the repo is too large to fetch/clone quickly, the working tree is behind, or `gh` porcelain fails because it shells out to a blocked git binary. Everything is REST; no checkout, no fetch.

```bash
R=owner/repo; BR=docs/my-branch; P=path/In/Repo.md
# 1) base sha of main
MAIN=$(gh api repos/$R/git/ref/heads/main --jq .object.sha)
# 2) create the branch at main
gh api --method POST repos/$R/git/refs -f ref="refs/heads/$BR" -f sha="$MAIN"
# 3) commit one file (build payload in a file: an 18KB doc is ~25KB base64, too big/awkward as -f args)
#    payload.json = {"message":"docs: ... [skip ci]", "content":"<base64 of file>", "branch":"$BR"}
gh api --method PUT "repos/$R/contents/$P" --input payload.json
# 4) open the PR
#    pr.json = {"title":"...", "head":"$BR", "base":"main", "body":"..."}
gh api --method POST "repos/$R/pulls" --input pr.json
```

- **Read a file at a ref without cloning:** `gh api "repos/$R/contents/$P?ref=main"`, parse the FULL JSON and decode `['content']` in Python — do not pipe `--jq .content` into a decoder (it appends a newline → `Invalid base64`). Strip whitespace **and** pad `=` to a multiple of 4 (`Incorrect padding`).
- **`--input payload.json`** sidesteps shell arg-length limits and quoting for large content; build the JSON with a language's `json.dumps`, not string concatenation.
- `POST /git/refs` returns 201; a branch that already exists 422s — safe to ignore on a retry. `PUT /contents` on an existing path needs the current blob `sha`; on a fresh branch you never need it.

### Many files, ONE commit, when `git push` is unusable

`PUT /contents` writes a commit per file. When a change is several files and `git push` fails
(`remote: Invalid username or token`, or it hangs on a multi-GB repo), build the commit from the
git data API — blobs, one tree, one commit, one ref — then open the PR normally:

```bash
R=owner/repo; BR=my-branch
BASE=$(gh api repos/$R/git/ref/heads/main --jq .object.sha)
TREEBASE=$(gh api repos/$R/git/commits/$BASE --jq .tree.sha)
# 1) one blob per file: gh api repos/$R/git/blobs -f encoding=utf-8 -f content="$(cat f)" --jq .sha
# 2) tree payload: {"base_tree": TREEBASE, "tree":[{"path":p,"mode":"100644","type":"blob","sha":s},...]}
gh api repos/$R/git/trees --input tree.json --jq .sha
# 3) commit payload: {"message":...,"tree":<tree sha>,"parents":[BASE]}
gh api repos/$R/git/commits --input commit.json --jq .sha
# 4) create the branch at that commit
gh api repos/$R/git/refs --input ref.json      # {"ref":"refs/heads/BR","sha":<commit sha>}
gh pr create --repo $R --base main --head $BR --title ... --body-file body.md
```

- Base64 via `-f content=` is fine for small text files; switch to `--input` JSON for anything large.
- **Verify each blob and the final branch by reading them back** (`contents/<path>?ref=<BR>` plus
  `pulls/<n> --json changed_files`) — a 201 on a blob does not prove the tree used it.
- `git push` failing is not evidence the token is dead — `gh api` writes and `gh pr create` can both
  succeed in the same minute. Two very different triggers land you here: an auth error (`remote: Invalid
  username or token`) and a **transport failure on a very large repo** — `error: RPC failed; HTTP 500 ...
  send-pack: unexpected disconnect while reading sideband packet` on a repo with hundreds of thousands of
  commits, where `git fetch` still works fine. The 500 is the remote choking on pack negotiation, not a bad
  payload, and a single-commit branch does not dodge it. Switch to the API route instead of re-pushing.
- **A branch cut from a diverged local branch carries foreign commits — rebase it onto `origin/main` first.**
  `git rev-list --count origin/main..<branch>` showing more than your own commit means an unrelated local
  commit rode along (you branched off a peer/older branch). Push only your change with
  `git rebase --onto origin/main <foreign-sha> <branch>`, then confirm the count is exactly 1 before opening
  the PR — otherwise the PR advertises someone else's diff.
- **Every `gh api ... --input -` step (blobs, trees, commits, refs, pulls) must receive the JSON on stdin;**
  an empty stdin is `HTTP 400 "malformed request ... from your client"` — a client-side shape error, not a
  server fault. The failure surfaces at the ref or PR step *after* the blobs and trees already succeeded, so
  the error points at the wrong place. Pass the payload every time.
- **Normalize line endings before committing on a Windows checkout where `core.autocrlf=false` and the repo
  stores LF.** Writing a tracked file with Python/editor default newline mode converts it to CRLF and turns a
  40-line edit into a full-file diff; `git show --numstat` reporting hundreds of insertions/deletions on a
  small change is the tell. Rewrite the bytes with `data.replace(b'\r\n', b'\n')` before staging, then confirm
  the numstat is the size of the real change. (Only matters when the branch goes through git; the API route
  sends exact bytes anyway.)

### Which `gh` subcommands survive a broken local git

`gh` porcelain is not uniformly REST-based: read commands (`gh pr list/view/diff/checks`, `gh api`, `gh issue list/view`) work fine, but anything that shells out to `git` dies with `failed to run git: ... Access is denied` — notably `gh pr create`, `gh pr merge`, `gh pr checkout`, `gh auth setup-git`, `gh repo clone`.

```bash
R=owner/repo
# merge (squash) -- equivalent of `gh pr merge N --squash`
gh api --method PUT "repos/$R/pulls/$N/merge" \
  -f merge_method=squash -f commit_title="docs: subject (#$N)"
# open a PR once the branch is already pushed (build the payload in a file)
# pr.json = {"title":"...","head":"branch","base":"main","body":"..."}
gh api --method POST "repos/$R/pulls" --input pr.json --jq '"PR \(.number) \(.html_url)"'
# issue (same shape as the PR payload)
gh api --method POST "repos/$R/issues" --input issue.json --jq '"issue #\(.number)"'
```

Pushing still works if `git` itself runs and only `gh`'s bundled git is blocked — give the push an explicit credential helper so no persistent config is needed:

```bash
git -c credential.helper='!gh auth git-credential' push -u origin <branch>
```

Call the native git binary by full path when the shell's `git` is a wrapper that refuses to exec (`"C:/Program Files/Git/cmd/git.exe" ...`); quoting it inside `GIT=...; "$GIT"` splits on the space and fails — invoke it directly or put it on `PATH` first.

## Issues

| Action | Method | Endpoint |
|--------|--------|----------|
| List issues | GET | `/repos/{owner}/{repo}/issues?state=open` |
| Create issue | POST | `/repos/{owner}/{repo}/issues` |
| Get issue | GET | `/repos/{owner}/{repo}/issues/{number}` |
| Update issue | PATCH | `/repos/{owner}/{repo}/issues/{number}` |
| Add comment | POST | `/repos/{owner}/{repo}/issues/{number}/comments` |
| Add labels | POST | `/repos/{owner}/{repo}/issues/{number}/labels` |
| Remove label | DELETE | `/repos/{owner}/{repo}/issues/{number}/labels/{name}` |
| Add assignees | POST | `/repos/{owner}/{repo}/issues/{number}/assignees` |
| List labels | GET | `/repos/{owner}/{repo}/labels` |
| Search issues | GET | `/search/issues?q={query}+repo:{owner}/{repo}` |

Note: The Issues API also returns PRs. Filter with `"pull_request" not in item` when parsing.

## CI / GitHub Actions

| Action | Method | Endpoint |
|--------|--------|----------|
| List workflows | GET | `/repos/{owner}/{repo}/actions/workflows` |
| List runs | GET | `/repos/{owner}/{repo}/actions/runs?per_page=10` |
| List runs (branch) | GET | `/repos/{owner}/{repo}/actions/runs?branch={branch}` |
| Get run | GET | `/repos/{owner}/{repo}/actions/runs/{run_id}` |
| Download logs | GET | `/repos/{owner}/{repo}/actions/runs/{run_id}/logs` |
| Re-run | POST | `/repos/{owner}/{repo}/actions/runs/{run_id}/rerun` |
| Re-run failed | POST | `/repos/{owner}/{repo}/actions/runs/{run_id}/rerun-failed-jobs` |
| Trigger dispatch | POST | `/repos/{owner}/{repo}/actions/workflows/{id}/dispatches` |
| Commit status | GET | `/repos/{owner}/{repo}/commits/{sha}/status` |
| Check runs | GET | `/repos/{owner}/{repo}/commits/{sha}/check-runs` |

## Releases

| Action | Method | Endpoint |
|--------|--------|----------|
| List releases | GET | `/repos/{owner}/{repo}/releases` |
| Create release | POST | `/repos/{owner}/{repo}/releases` |
| Get release | GET | `/repos/{owner}/{repo}/releases/{id}` |
| Delete release | DELETE | `/repos/{owner}/{repo}/releases/{id}` |
| Upload asset | POST | `https://uploads.github.com/repos/{owner}/{repo}/releases/{id}/assets?name={filename}` |

## Secrets

| Action | Method | Endpoint |
|--------|--------|----------|
| List secrets | GET | `/repos/{owner}/{repo}/actions/secrets` |
| Get public key | GET | `/repos/{owner}/{repo}/actions/secrets/public-key` |
| Set secret | PUT | `/repos/{owner}/{repo}/actions/secrets/{name}` |
| Delete secret | DELETE | `/repos/{owner}/{repo}/actions/secrets/{name}` |

## Branch Protection

| Action | Method | Endpoint |
|--------|--------|----------|
| Get protection | GET | `/repos/{owner}/{repo}/branches/{branch}/protection` |
| Set protection | PUT | `/repos/{owner}/{repo}/branches/{branch}/protection` |
| Delete protection | DELETE | `/repos/{owner}/{repo}/branches/{branch}/protection` |

## User / Auth

| Action | Method | Endpoint |
|--------|--------|----------|
| Get current user | GET | `/user` |
| List user repos | GET | `/user/repos` |
| List user gists | GET | `/gists` |
| Create gist | POST | `/gists` |
| Search repos | GET | `/search/repositories?q={query}` |

## Pagination

Most list endpoints support:
- `?per_page=100` (max 100)
- `?page=2` for next page
- Check `Link` header for `rel="next"` URL

**`gh api --paginate` concatenates pages without a separator — never feed the raw
stream to `json.loads()` when more than one page exists (it raises "Extra data").**
Stream one object per line instead by adding `--jq` that emits a scalar per item
(e.g. `--jq '.workflow_runs[] | [.id,.created_at,.status] | @tsv'`), then read the
output line-by-line.

**Bulk per-repo sweeps: a 404 is data, not noise — shape your parser for it.**
When looping `gh api` over every repo (e.g. workflows/pages/last-run inventory), repos
without that feature return HTTP 404 and `gh` prints the error JSON to stdout, which
interleaves garbage lines into your `@tsv` stream (fragments like `{"message":"Not
Found",...}` and partial URLs). Guard by (1) checking the row shape before appending
(repo col + PUBLIC/PRIVATE col + expected field count) and (2) treating a `_PAGES_`
row whose payload starts with `{` as "no Pages". Alternatively poll `gh api -H "Accept:
 application/vnd.github+json"` and branch on HTTP status with `-o /dev/null -w '%{http_code}'`
first. The inventory is only trustworthy if your parser explicitly rejects malformed rows
and you verify the count of valid rows vs. repo count.

**A file that exists in no branch may still exist in an orphaned commit.**
`git log --all -- <path>` finds commits not reachable from any ref (agent-session
commits that were never pushed); `git show <sha>:<path>` extracts the blob. This is
how to recover a harness/registry file that a project references but that 404s on
every branch — restore it before concluding the reference is broken.

## Rate Limits

- Authenticated: 5,000 requests/hour
- Check remaining: `curl -s -H "Authorization: token $GITHUB_TOKEN" https://api.github.com/rate_limit`

## Common curl Patterns

```bash
# GET
curl -s -H "Authorization: token $GITHUB_TOKEN" \
  https://api.github.com/repos/$GH_OWNER/$GH_REPO

# POST with JSON body
curl -s -X POST \
  -H "Authorization: token $GITHUB_TOKEN" \
  https://api.github.com/repos/$GH_OWNER/$GH_REPO/issues \
  -d '{"title": "...", "body": "..."}'

# PATCH (update)
curl -s -X PATCH \
  -H "Authorization: token $GITHUB_TOKEN" \
  https://api.github.com/repos/$GH_OWNER/$GH_REPO/issues/42 \
  -d '{"state": "closed"}'

# DELETE
curl -s -X DELETE \
  -H "Authorization: token $GITHUB_TOKEN" \
  https://api.github.com/repos/$GH_OWNER/$GH_REPO/issues/42/labels/bug

# Parse JSON response with python3
curl -s ... | python3 -c "import sys,json; data=json.load(sys.stdin); print(data['field'])"
```
