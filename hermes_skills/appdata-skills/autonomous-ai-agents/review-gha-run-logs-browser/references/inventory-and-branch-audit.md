# Inventory counting & branch audit (GitHub Actions)

Source of truth: **origin/main tree**, not the worktree (the checkout can lag origin after a forced push).

## Count workflows by trigger (from a clone)

```bash
GIT="C:/Program Files/Git/cmd/git.exe"
# total workflow files
"$GIT" ls-tree -r --name-only origin/main .github/workflows/ | wc -l
# scheduled (have cron)
"$GIT" grep -l "cron:" origin/main -- .github/workflows | wc -l
# workflow_dispatch-capable
"$GIT" grep -l "workflow_dispatch" origin/main -- .github/workflows | wc -l
# push-triggered — use the INDENTED pattern, NOT "on: push"
"$GIT" grep -lE "^  push:" origin/main -- .github/workflows | wc -l
```

Pitfall: `grep "on: push"` matches only the inline `on: push:` style (usually ~1 hit). Most workflows write:

```yaml
on:
  push:
```

so count with `^  push:`. Always recompute against `origin/main` via `git ls-tree`/`git grep`, not the checkout — a stale worktree gives wrong totals.

## Which workflows exist ONLY on a branch (port vs delete decision)

Fetch each branch with an explicit refspec — plain `git fetch origin <branch> --depth=N` leaves FETCH_HEAD, not `origin/<branch>`:

```bash
"$GIT" fetch origin "refs/heads/$b:refs/remotes/origin/$b" --depth=20
# files on the branch but not on main:
comm -13 <("$GIT" ls-tree -r --name-only origin/main .github/workflows/ | sort) \
         <("$GIT" ls-tree -r --name-only "origin/$b" .github/workflows/ 2>/dev/null | sort)
```

Interpretation:
- **0 unique files** ⇒ the branch carries only SHARED workflows already on main — nothing to port. The branch's failing runs are just push/PR-trigger executions of main's workflows. Optional noise control: add `branches: [main]` push filters or make PR guards non-blocking.
- **Fetch returns rc=128** ⇒ the branch was already deleted (double-check `git ls-remote --heads origin <branch>` → 0 hits). Its one-off runs are gone; nothing to clean.
- **gh-pages** typically has 0 workflow files (site-only branch) — nothing to port/delete there.

## Extract run IDs from a workflow run-list page (playwright/CDP)

Links look like `/actions/runs/<digits>`. Match with a regex, not `split` (split throws `undefined.isdigit` when a link ends in `/`):

```js
Array.from(document.querySelectorAll('a[href*="/actions/runs/"]'))
 .map(a => (a.getAttribute('href')||'').match(/actions\/runs\/(\d+)/))
 .filter(m => m && m[1])
 .map(m => 'https://github.com/'+owner+'/'+repo+'/actions/runs/'+m[1])
 .filter((v,i,arr)=>arr.indexOf(v)===i)
```
