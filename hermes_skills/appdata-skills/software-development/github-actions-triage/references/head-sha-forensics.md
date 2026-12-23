# Diagnosing a red run against the right revision

A red run is a statement about one commit. The default branch moves, so by the time you read the test or the
workflow YAML, `main` may no longer contain the assertion that failed.

## Procedure

1. Take `head_sha` from the run object (`gh api repos/{o}/{r}/actions/runs/{id} --jq .head_sha`).
2. Read the failing file at that sha:

```text
https://raw.githubusercontent.com/{o}/{r}/{head_sha}/{path}     # abbreviated sha works
github.com/{o}/{r}/contents/{path}?ref={head_sha}                # or via gh api
```

3. Diff that version against `main` before claiming anything is open.
4. If they differ, look up the fixing commit and its timestamp:

```bash
gh api "repos/{o}/{r}/commits?path={path}&per_page=5" --jq '.[] | [.sha[0:12],.commit.author.date,.commit.message] | @tsv'
```

## What to report

| situation | honest statement |
|---|---|
| file identical at head and on `main` | failure is open; diagnose it |
| file changed since the run | "fixed by `<commit>` at `<time>`, `<n>` min after this run started" |
| test no longer exists | the run predates a rewrite; do not re-report it |

A finding that a peer already closed is still worth one line — as a correction, not as worklist. This is the
same discipline as joining rows by path rather than display name: reconstruct the artifact that actually ran
before reasoning about it.
