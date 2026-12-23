# Auditing when the REST API is rate-limited or the clone is shallow

Two things fail quietly during a long audit and produce confident, wrong conclusions.

## REST quota exhaustion

`gh api` shares one core quota (5,000/h). A batch of log downloads plus per-run polling burns it in minutes; every later
`gh api` call then returns 403 `API rate limit exceeded` — including `gh secret set`, which needs REST even though `gh pr`
does not.

What still works at core = 0:
- **git over HTTPS** — clone, fetch, push. The fallback for every repo read and every commit.
- **GraphQL-backed porcelain** — `gh pr list/view/merge`, `gh issue list/comment`, `gh run list`. Separate quota.
- **unauthenticated HTTP** — `raw.githubusercontent.com` for one file at a specific sha; the Sheets CSV export for reads.
- **connectors** — the googledrive connector for sheet writes is independent of GitHub quota.

Practical consequences:
- Read `.resources.core.remaining` and `.reset` (an epoch, not a guess below it) and sleep to the reset instead of
  retrying into 403s.
- A secret write cannot happen while core = 0. Do the read-only work (diff review, file proof) in the dry window and write
  the secret first thing after reset.
- Cache downloaded run logs on disk keyed by run id; re-auditing a slug must not re-spend quota.

## Shallow clones lie about diffs

With `--depth 1` there is no merge base, so `git diff origin/main origin/<branch>` renders **every** tree difference as if
the branch introduced it — including reverts of other people's commits. It looks like a PR that "removes" a shipped fix;
it is an artifact.

Rules:
- Never quote `--stat` or a diff from a shallow clone as evidence of what a branch changed.
- To read what a PR touches, inspect the file at each ref: `git show <ref>:<path>`. Exact, needs no merge base.
- `git log <path>` in a shallow clone truncates to the fetched depth and can report a commit as "the only one that touched
  this file". Do not infer history from it.
- Use the forge's file list (`gh pr view --json files`) for scope, then prove the interesting hunks with `git show`.

## Corollary for log-based verdicts

A log download that returns a non-zip payload means the run had not finished when you asked. Check `status`/`conclusion`
first: a `conclusion: null` run yields no log and looks like a download failure.
