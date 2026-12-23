# GitHub Pull Request Workflow

Complete guide for managing the PR lifecycle. Each section shows the `gh` way first, then the `git` + `curl` fallback for machines without `gh`.

## Prerequisites

- Authenticated with GitHub (see `github-auth` skill)
- Inside a git repository with a GitHub remote

### Quick Auth Detection

```bash
# Determine which method to use throughout this workflow
if command -v gh &>/dev/null && gh auth status &>/dev/null; then
  AUTH="gh"
else
  AUTH="git"
  # Ensure we have a token for API calls
  if [ -z "$GITHUB_TOKEN" ]; then
    if _hermes_env="${HERMES_HOME:-$HOME/.hermes}/.env"; [ -f "$_hermes_env" ] && grep -q "^GITHUB_TOKEN=" "$_hermes_env"; then
      GITHUB_TOKEN=$(grep "^GITHUB_TOKEN=" "$_hermes_env" | head -1 | cut -d= -f2 | tr -d '\n\r')
    elif grep -q "github.com" ~/.git-credentials 2>/dev/null; then
      GITHUB_TOKEN=$(uv run python "${HERMES_HOME:-$HOME/.hermes}/skills/github/github-auth/scripts/git-credential-token.py")
    fi
  fi
fi
echo "Using: $AUTH"
```

### Extracting Owner/Repo from the Git Remote

Many `curl` commands need `owner/repo`. Extract it from the git remote:

```bash
# Works for both HTTPS and SSH remote URLs
REMOTE_URL=$(git remote get-url origin)
OWNER_REPO=$(echo "$REMOTE_URL" | sed -E 's|.*github\.com[:/]||; s|\.git$||')
OWNER=$(echo "$OWNER_REPO" | cut -d/ -f1)
REPO=$(echo "$OWNER_REPO" | cut -d/ -f2)
echo "Owner: $OWNER, Repo: $REPO"
```

---

## 1. Branch Creation

This part is pure `git` — identical either way:

```bash
# Make sure you're up to date
git fetch origin
git checkout main && git pull origin main

# Create and switch to a new branch
git checkout -b feat/add-user-authentication
```

Branch naming conventions:
- `feat/description` — new features
- `fix/description` — bug fixes
- `refactor/description` — code restructuring
- `docs/description` — documentation
- `ci/description` — CI/CD changes

## 2. Making Commits

Use the agent's file tools (`write_file`, `patch`) to make changes, then commit:

```bash
# Stage specific files
git add src/auth.py src/models/user.py tests/test_auth.py

# Commit with a conventional commit message
git commit -m "feat: add JWT-based user authentication

- Add login/register endpoints
- Add User model with password hashing
- Add auth middleware for protected routes
- Add unit tests for auth flow"
```

Commit message format (Conventional Commits):
```
type(scope): short description

Longer explanation if needed. Wrap at 72 characters.
```

Types: `feat`, `fix`, `refactor`, `docs`, `test`, `ci`, `chore`, `perf`

## 3. Pushing and Creating a PR

### Push the Branch (same either way)

```bash
git push -u origin HEAD
```

### Create the PR

**With gh:**

```bash
gh pr create \
  --title "feat: add JWT-based user authentication" \
  --body "## Summary
- Adds login and register API endpoints
- JWT token generation and validation

## Test Plan
- [ ] Unit tests pass

Closes #42"
```

Options: `--draft`, `--reviewer user1,user2`, `--label "enhancement"`, `--base develop`

**With git + curl:**

```bash
BRANCH=$(git branch --show-current)

curl -s -X POST \
  -H "Authorization: token $GITHUB_TOKEN" \
  -H "Accept: application/vnd.github.v3+json" \
  https://api.github.com/repos/$OWNER/$REPO/pulls \
  -d "{
    \"title\": \"feat: add JWT-based user authentication\",
    \"body\": \"## Summary\nAdds login and register API endpoints.\n\nCloses #42\",
    \"head\": \"$BRANCH\",
    \"base\": \"main\"
  }"
```

The response JSON includes the PR `number` — save it for later commands.

To create as a draft, add `"draft": true` to the JSON body.

## 4. Monitoring CI Status

### Check CI Status

**With gh:**

```bash
# One-shot check
gh pr checks

# Watch until all checks finish (polls every 10s)
gh pr checks --watch
```

**With git + curl:**

```bash
# Get the latest commit SHA on the current branch
SHA=$(git rev-parse HEAD)

# Query the combined status
curl -s \
  -H "Authorization: token $GITHUB_TOKEN" \
  https://api.github.com/repos/$OWNER/$REPO/commits/$SHA/status \
  | python -c "
import sys, json
data = json.load(sys.stdin)
print(f\"Overall: {data['state']}\")
for s in data.get('statuses', []):
    print(f\"  {s['context']}: {s['state']} - {s.get('description', '')}\")"

# Also check GitHub Actions check runs (separate endpoint)
curl -s \
  -H "Authorization: token $GITHUB_TOKEN" \
  https://api.github.com/repos/$OWNER/$REPO/commits/$SHA/check-runs \
  | python -c "
import sys, json
data = json.load(sys.stdin)
for cr in data.get('check_runs', []):
    print(f\"  {cr['name']}: {cr['status']} / {cr['conclusion'] or 'pending'}\")"
```

### Poll Until Complete (git + curl)

```bash
# Simple polling loop — check every 30 seconds, up to 10 minutes
SHA=$(git rev-parse HEAD)
for i in $(seq 1 20); do
  STATUS=$(curl -s \
    -H "Authorization: token $GITHUB_TOKEN" \
    https://api.github.com/repos/$OWNER/$REPO/commits/$SHA/status \
    | python -c "import sys,json; print(json.load(sys.stdin)['state'])")
  echo "Check $i: $STATUS"
  if [ "$STATUS" = "success" ] || [ "$STATUS" = "failure" ] || [ "$STATUS" = "error" ]; then
    break
  fi
  sleep 30
done
```

## 5. Auto-Fixing CI Failures

When CI fails, diagnose and fix. This loop works with either auth method.

### Step 1: Get Failure Details

**With gh:**

```bash
# List recent workflow runs on this branch
gh run list --branch $(git branch --show-current) --limit 5

# View failed logs
gh run view <RUN_ID> --log-failed
```

**With git + curl:**

```bash
BRANCH=$(git branch --show-current)

# List workflow runs on this branch
curl -s \
  -H "Authorization: token $GITHUB_TOKEN" \
  "https://api.github.com/repos/$OWNER/$REPO/actions/runs?branch=$BRANCH&per_page=5" \
  | python -c "
import sys, json
runs = json.load(sys.stdin)['workflow_runs']
for r in runs:
    print(f\"Run {r['id']}: {r['name']} - {r['conclusion'] or r['status']}\")"

# Get failed job logs (download as zip, extract, read)
RUN_ID=<run_id>
curl -s -L \
  -H "Authorization: token $GITHUB_TOKEN" \
  https://api.github.com/repos/$OWNER/$REPO/actions/runs/$RUN_ID/logs \
  -o ~/.hermes/cache/scratch/ci-logs.zip
cd ~/.hermes/cache/scratch && unzip -o ci-logs.zip -d ci-logs && cat ci-logs/*.txt
```

### Step 2: Fix and Push

After identifying the issue, use file tools (`patch`, `write_file`) to fix it:

```bash
git add <fixed_files>
git commit -m "fix: resolve CI failure in <check_name>"
git push
```

### Step 3: Verify

Re-check CI status using the commands from Section 4 above.

### Auto-Fix Loop Pattern

When asked to auto-fix CI, follow this loop:

1. Check CI status → identify failures
2. Read failure logs → understand the error
3. Use `read_file` + `patch`/`write_file` → fix the code
4. `git add . && git commit -m "fix: ..." && git push`
5. Wait for CI → re-check status
6. Repeat if still failing (up to 3 attempts, then ask the user)

## 6. Merging

**With gh:**

```bash
# Squash merge + delete branch (cleanest for feature branches)
gh pr merge --squash --delete-branch

# Enable auto-merge (merges when all checks pass)
gh pr merge --auto --squash --delete-branch
```

**With git + curl:**

```bash
PR_NUMBER=<number>

# Merge the PR via API (squash)
curl -s -X PUT \
  -H "Authorization: token $GITHUB_TOKEN" \
  https://api.github.com/repos/$OWNER/$REPO/pulls/$PR_NUMBER/merge \
  -d "{
    \"merge_method\": \"squash\",
    \"commit_title\": \"feat: add user authentication (#$PR_NUMBER)\"
  }"

# Delete the remote branch after merge
BRANCH=$(git branch --show-current)
git push origin --delete $BRANCH

# Switch back to main locally
git checkout main && git pull origin main
git branch -d $BRANCH
```

Merge methods: `"merge"` (merge commit), `"squash"`, `"rebase"`

### Merge failures that are not merge failures

- **"Base branch was modified" / "Not possible to fast-forward"** — the base
  moved between your check and the merge (bot auto-commits on this class of
  repo). If **you own** the branch: fetch, rebase onto `origin/main`, force-push,
  retry. If it is a **peer** branch: `gh api -X PUT repos/O/R/pulls/<n>/update-branch`
  then retry squash — never force-push someone else's head. `--auto` is not a
  fallback when the repo has auto-merge disabled (`enablePullRequestAutoMerge`).
- **Do not put `Fixes #<umbrella>` in a PR that only closes one defect class.**
  GitHub will close the whole ticket on merge. Use `Refs` / `Partial`, then reopen
  if a keyword already closed it.
- **`gh pr merge` output only complains about deleting the branch** (HTTP 403
  rate-limit on `git/refs/heads/...`) — the merge itself likely succeeded. Do
  NOT re-run the merge; verify with `gh pr view <n> --json state,mergedAt`.
- **A PR can read CLOSED with `mergedAt: null`** after an interrupted merge
  attempt, and `gh pr reopen` may fail ("Could not open"). If the content must
  still land, cut a fresh branch from `origin/main`, cherry-pick the commits,
  force-push, and open a new PR — do not keep trying to reopen the corpse.
### Enable Auto-Merge (curl)

```bash
# Auto-merge requires the repo to have it enabled in settings.
# This uses the GraphQL API since REST doesn't support auto-merge.
PR_NODE_ID=$(curl -s \
  -H "Authorization: token $GITHUB_TOKEN" \
  https://api.github.com/repos/$OWNER/$REPO/pulls/$PR_NUMBER \
  | python -c "import sys,json; print(json.load(sys.stdin)['node_id'])")

curl -s -X POST \
  -H "Authorization: token $GITHUB_TOKEN" \
  https://api.github.com/graphql \
  -d "{\"query\": \"mutation { enablePullRequestAutoMerge(input: {pullRequestId: \\\"$PR_NODE_ID\\\", mergeMethod: SQUASH}) { clientMutationId } }\"}"
```

## 7. Complete Workflow Example

```bash
# 1. Start from clean main
git checkout main && git pull origin main

# 2. Branch
git checkout -b fix/login-redirect-bug

# 3. (Agent makes code changes with file tools)

# 4. Commit
git add src/auth/login.py tests/test_login.py
git commit -m "fix: correct redirect URL after login

Preserves the ?next= parameter instead of always redirecting to /dashboard."

# 5. Push
git push -u origin HEAD

# 6. Create PR (picks gh or curl based on what's available)
# ... (see Section 3)

# 7. Monitor CI (see Section 4)

# 8. Merge when green (see Section 6)
```

## 8. Batch triage: "review all open PRs and handle them"

Handle means a decision per PR — merged, or closed with a stated reason — not a review comment dump. Procedure:

1. Inventory with everything that drives the decision in one call:
   `gh pr list --state open --limit 100 --json number,title,author,createdAt,isDraft,mergeable,mergeStateStatus,reviewDecision,headRefName,baseRefName,additions,deletions,files`
2. Per PR, read the body, commits, comments and reviews — `gh pr view <n> --json number,title,body,state,mergeable,mergeStateStatus,commits,comments,reviews`. Bot review comments that say "review could not be completed / usage limits" are noise, not findings.
3. Read the actual diff before merging (`gh pr diff <n>`), then grep it for the things the PR claims: `grep -nEi '<pii pattern>|<<<<<<<|TODO|FIXME'`. A PR body is a self-report; the diff is evidence.
4. Check merge preconditions yourself: `gh pr checks <n>` ("no checks reported on the '<branch>' branch" = no CI configured, not a failure), `mergeable`, and whether the repo protects the base branch (`gh api repos/<o>/<r>/branches/main/protection` — 404 "Branch not protected" means no review gate).
5. Merge sequentially, one call per PR, capturing each result; then re-read state to prove it: `gh pr view <n> --json state,mergedAt,mergeCommit`.

### `mergeable` is computed lazily — never read UNKNOWN as "conflicts"

`gh pr list --json mergeable` returns `UNKNOWN` for most open PRs on a busy repo, because GitHub
computes mergeability on demand and a list read does not trigger it. Ten of eleven open PRs reading
`UNKNOWN` is the normal state, not ten conflicts. `mergeable_state` alongside it is equally useless
until computed.

Two ways to get a real answer:

```bash
# (a) force the computation: one PR at a time, and space the calls out
github_prs=$(gh pr list --state open --json number --jq '.[].number')
for n in $github_prs; do gh api repos/$OWNER/$REPO/pulls/$n --jq .mergeable; sleep 2; done
# empty output = not computed yet, NOT a conflict. Rapid sequential calls do return empty.

# (b) ask git instead — deterministic, free, works while rate-limited
git fetch -q origin <branch>
git merge-tree --write-tree origin/main origin/<branch> >/dev/null 2>&1 && echo CLEAN || echo CONFLICTS
```

Use (b) as the authoritative conflict check for a triage table. It costs zero API calls, it answers
for every branch in one loop, and it cannot be confused by a lazy field.

### Two PRs can fix the same thing — compare diffs before merging either

A batch of open PRs from parallel agents routinely contains duplicates aimed at the same defect, and
merging both leaves two implementations racing (two scheduled workflows on one cron is the worst case:
two reports that disagree about the same fleet). Before merging, compare the file sets:

```bash
for n in $(gh pr list --state open --json number --jq '.[].number'); do
  echo "== #$n"; gh pr diff $n --name-only | head -5
done
```

When two overlap, prefer the one that fixes the ROOT CAUSE with a test over the one that patches a
caller, and land the other's unique piece separately. If the duplicate belongs to another agent,
comment rather than close — name what your version does that theirs lacks, offer both resolutions, and
state that whichever lands second loses its schedule. Closing a peer's PR unilaterally is a decision
for the owner.
6. **Superseded re-lands:** when a PR re-lands another PR's content on top of current main (common when the original branch is hundreds of commits behind and only touched generated data), merge the clean re-land and close the original with a comment naming the merge that carried the content. Do not force-push or hand-rebase the stale branch to "preserve history" — the content is identical and the rebase only re-decides which hourly snapshot wins.
7. Drop merged branches from consideration only after the merge returns `merged: true`; a zero exit code alone is weaker than the JSON response.

### Why PRs targeting docs can still be unsafe to merge blind

- Committed merge-conflict markers (`^<<<<<<< `) pass every markdown check and render as garbage. Before declaring a docs PR clean, grep the whole tree of the base branch for `^<<<<<<< ` and treat every hit as a defect: inside `.md` resolve block by block keeping the fuller/newer side; inside generated `.json` do **not** hand-resolve — regenerating is the fix, because picking a side fabricates a snapshot that never existed. File that as its own issue.
- A "privacy scrub" PR is a claim about the whole tree, not about the files it touched. After merging it, re-grep the base branch for every identifier it redacted, and fix survivors in a follow-up PR rather than declaring the tree clean.

### Verify the merge landed, from a fresh checkout

```bash
git clone --depth 1 https://github.com/<owner>/<repo>.git /tmp/verify && cd /tmp/verify
grep -cE '^(<<<<<<<|=======|>>>>>>>)' <file>            # expect 0
grep -rniE '<redacted identifiers>' --include='*.md' .    # expect no output
git log --oneline -1
```

Then confirm the push actually triggered the repo's workflows, named per run, with conclusions: `gh api "repos/<o>/<r>/actions/runs?per_page=10" --jq '.workflow_runs[] | "\(.created_at) \(.name) [\(.event)] \(.status)/\(.conclusion // "-") \(.head_sha[0:8])"'`. GitHub's code-search index lags merges by minutes — a `search/code` hit on a file you just scrubbed is usually stale index, so confirm with the clone grep before re-fixing anything.

## Useful PR Commands Reference

| Action | gh | git + curl |
|--------|-----|-----------|
| List my PRs | `gh pr list --author @me` | `curl -s -H "Authorization: token $GITHUB_TOKEN" "https://api.github.com/repos/$OWNER/$REPO/pulls?state=open"` |
| View PR diff | `gh pr diff` | `git diff main...HEAD` (local) or `curl -H "Accept: application/vnd.github.diff" ...` |
| Add comment | `gh pr comment N --body "..."` | `curl -X POST .../issues/N/comments -d '{"body":"..."}'` |
| Request review | `gh pr edit N --add-reviewer user` | `curl -X POST .../pulls/N/requested_reviewers -d '{"reviewers":["user"]}'` |
| Close PR | `gh pr close N` | `curl -X PATCH .../pulls/N -d '{"state":"closed"}'` |
| Check out someone's PR | `gh pr checkout N` | `git fetch origin pull/N/head:pr-N && git checkout pr-N` |
