# Reading GitHub state without spending the budget

Depth behind the "Reading state without spending the budget" rules in SKILL.md. Load this when
planning a sweep, when the hourly quota is at risk, or when a log fetch behaves oddly.

## Quota table (the numbers people get wrong)

- `GITHUB_TOKEN` inside Actions is **1,000 req/hr per repository**, not 5,000.
- PAT / OAuth = 5,000/hr per user. GitHub App installation = 5,000/hr per installation.
- Unauthenticated = 60/hr. `GET /rate_limit` is free.
- Secondary limits bite first: ~100 concurrent requests, 900 REST points/min per endpoint,
  2,000 GraphQL points/min, 90s CPU per 60s wall clock.
- Honour the headers, not the endpoint: on 403/429 use `retry-after`; if
  `x-ratelimit-remaining: 0`, sleep until `x-ratelimit-reset`; otherwise back off at least 60s then
  exponentially. `x-ratelimit-*` is authoritative and can disagree with `GET /rate_limit`.
- Cut demand at the source: `concurrency` + `cancel-in-progress`, `paths:`/`branches-ignore:`
  scoping, and `workflow_dispatch` for debugging instead of dummy commits.

## A 403 inside your own scanner is usually the secondary limit — and it must say so

A scan that spends ten minutes fetching refs with `git` and then dies at its **first**
`api.github.com` call leaves this in the log:

```
##[group]Run set -uo pipefail
python tools/branch_large_blob_guard.py $args
##[endgroup]
ERROR: HTTP Error 403: Forbidden
##[error]Process completed with exit code 2.
```

That line is identical for a secondary rate limit, a missing permission, a `permissions:` block
that omits the scope, and a repo policy block — so it diagnoses nothing. On a repo running hundreds
of workflows from shared runners, the secondary limit is the most likely cause, and it is
retryable. Fix the client, not the workflow:

- retry `403, 429, 500, 502, 503, 504` up to ~5 attempts with exponential backoff (8s → 120s),
  honouring `Retry-After`; retry `URLError` the same way;
- **always read the response body** — `{"message":"You have exceeded a secondary rate limit…"}`
  versus `{"message":"Resource not accessible by integration"}` is the entire diagnosis, and
  `urllib.error.HTTPError` will otherwise escape with that body unread;
- raise a typed error and exit with the tool's documented *evaluation error* code plus one
  `ERROR:` line (`ERROR: API HTTP 403 for <url>: <body>`), never a bare traceback;
- check the workflow's own `permissions:` before blaming the token — `contents: write` implies
  read, so a `403` under that block is not a scope problem.

Rule of thumb for a silent death: **a scanner that prints nothing at all before failing did not die
mid-work — its first network call failed.** Read the step's opening lines, not the tail, and do not
chase an artifact the tool already uploaded in an earlier attempt.

## GraphQL vs REST

- GraphQL batches runs but **cannot list workflows**: `Repository.workflows` does not exist and the
  query fails with `undefinedField: Field 'workflows' doesn't exist on type 'Repository'`.
  Workflow enumeration is REST-only (`/actions/workflows`, ~4 calls for ~390 workflows).
- Once you hold a workflow id, `workflowRuns(first: N)` with nested `jobs`/`steps` does replace one
  REST call per workflow. Do not plan discovery around GraphQL — it fails at the first query.

## Log retrieval costs

- **One call per RUN, not per job.** `GET /repos/{o}/{r}/actions/runs/{id}/logs` costs **1** call and
  returns every job's log; `gh run view <id> --log` costs **3**. Run IDs are free to list.
  Anonymous pagination stops at 50 workflows, so full coverage still needs `/actions/workflows`.
- **Fetch once, grep forever.** Cache to `logs_cache/<run_id>.log`; re-downloading the same archive
  per hypothesis is the waste. For a single run you are actively debugging, 3 calls is nothing.
- **Log retrieval can return `410 Gone`** — the endpoint drops archives; that is not a permissions
  problem. Fall back to the run page's Annotations region and to the workflow definition itself
  (the step name plus its script usually states what a failure means).

## Two routes that cost no API quota

1. **UI log archive**: the gear icon -> *Download log archive* yields a zip of per-step `.txt` files.
2. **Signed blob**: the UI's *View raw logs* link is an Azure blob
   (`productionresultssa16.blob.core.windows.net/.../job-logs.txt?...`) that plain `curl` fetches
   while the signature is valid — byte-identical to the zip. The signature cannot be derived: `sig=`
   is an HMAC over resource and expiry using a key you do not hold, and the two path GUIDs are
   opaque. Ask an endpoint to redirect to one.
3. **`raw.githubusercontent.com` and `git`** — file content and history cost **no** REST quota.
   `curl https://raw.githubusercontent.com/<o>/<r>/main/<path>` reads a file at a branch without the
   contents API; a local clone gives history, diffs and cross-file search with
   `git log --format='%h %cI %s'`, `git show <sha> -- <path>`, `git grep -n <pattern> origin/main -- <path>`.
   When `remaining` is 0 this is the *only* way to answer "what does main say" and "when did this
   change" — reach for it instead of reporting that a check is impossible. `GET /rate_limit` is free:
   `gh api rate_limit --jq '.resources.core | [.limit,.remaining,(.reset|tostring)] | @tsv'` gives the
   wall-clock reset so you can decide whether to wait or switch routes.

## Checking open PRs / merge state without REST

When `gh pr list` / `gh api` falls over with `HTTP 403: API rate limit exceeded`, note the response is
**empty stdout** — `json.loads("")` raises `JSONDecodeError`, so judge by rc/stderr, not by parsing.
The git protocol still answers "is this PR merged?" with zero quota:

```bash
git ls-remote origin 'refs/pull/*/head'           # all PR heads -> sha (REST-free)
git merge-base --is-ancestor <head_sha> origin/main  # rc 0 => merged into main
git ls-remote origin 'refs/heads/*'               # branches -> sha, map PR -> branch
```

- `refs/pull/*/head` lists every PR ever opened; pair the head sha with `git merge-base
  --is-ancestor <sha> origin/main` for the open-vs-merged verdict.
- Map a PR number to its branch by matching its head sha against `refs/heads/*` — one `ls-remote`
  pass gives both.
- This does NOT give draft/approval state (REST-only). The kanban board's running/ready cards often
  encode which PRs are actively being worked, giving ground truth without the API.

## A shallow clone fabricates history — never attribute from one

`git fetch --depth=N`, and any clone someone else made shallow, leaves **graft boundary** commits. For
such a commit `git show --stat` reports *every path in the tree as added*, `git show` prints
`new file mode` for files that long predate it, and `git log -S<symbol>` names it as the author of
every line ever written. On a clone with one reachable commit, an ordinary data-bot commit looks like
a 50,000-file dump that also created half the repository — a spectacular finding that is entirely
manufactured.

Verify before attributing anything:

```bash
git rev-list --count origin/main          # 1 => single-commit graft, no history at all
git rev-list --parents -n 1 <sha>         # only the sha, no parent => boundary commit
git cat-file -e <sha>^                    # fails => the parent is absent
git log --format=%P -1 <sha>              # empty => root/boundary in this clone
```

If the commit you are about to blame is a boundary, you have **no history**. Report only what the tip
proves ("the line is present at `origin/main`"), mark the origin **UNVERIFIED**, and either
`git fetch --unshallow` (expensive: only worth it for a real attribution question) or drop the
attribution. Never publish a commit's file count, "new file" status, or authorship read from a graft —
and when you catch yourself about to, say so as a retraction in the same thread rather than quietly
editing the earlier claim away.

## The suite route (retired web paths)

`/actions/runs/{run}/logs` and `/actions/runs/{run}/job/{job}/logs` return **404** anonymously and
inside a logged-in session. What still works is
`/{o}/{r}/suites/{suite_id}/logs?attempt=1`, which 302s to the blob zip.

Procedure: load any run page in the logged-in browser, read the suite link out of the DOM
(`document.querySelectorAll('a[href*="/suites/"]')`, no clicking), navigate to it, and let the
browser download the run zip. One navigation per RUN versus one menu-click per JOB for *View raw
logs*. Caveats: the `sig` is a rolling ~10-minute window, and downloads land with `(1)`, `(2)`
suffixes a sweep must rename.

## Failure sweep in the logged-in browser (zero API)

When the goal is "what is worth diagnosing right now" and the run list is large, drive the
logged-in agent browser (see the `worthlesspieceofshitbrowser` skill for the CDP profile) instead of
spending REST calls on enumeration:

- Navigate to `https://github.com/<o>/<r>/actions?query=is%3Afailure` — the failure-filtered view.
- Read `document.body.innerText` and parse it into blocks: walk the lines, and where a line is
  followed by `failed:` (or `completed successfully:` / `currently running:`), the preceding line is
  the workflow name and the next `#<n>:` line is the run number. This parses cleanly with plain line
  iteration; no DOM selectors needed.
- Group the same workflow's repeated failures (the filtered view lists every failed run, not just the
  latest) — a workflow appearing 3x with the same name is recurring, which ranks higher for triage
  than a single row. Cross out superseded rows: a failure whose workflow has a later success is
  residue, not current breakage.
- The filtered view is paginated; hitting `Previous/Next` (or the `?page=N` param) is required for a
  complete census, same as the API.
- Then open one run page per recurring workflow and read the **Annotations** region — it names the
  failing step and the exact message (e.g. `Process completed with exit code 1.` with a detail
  line), which is usually enough to classify without pulling the full log.

## Do not trust published DOM selectors

`.workflow-run-item` and `[data-testid="workflow-run"]` match **zero** elements on the rendered run
page, so copied browsing automation silently returns empty lists. Read run IDs with a regex over the
fetched HTML (`/actions/runs/(\d+)`) instead of querying the live DOM.

## Reading a production DB's real schema from CI

When a workflow writes to MySQL, the column contract and the guard's admission predicate live in the
database, not the repo. Design docs and schema comments go stale — a documented layout
(`strategy_name`, `entry_time`, `result`) did not exist, while the live table had
`strategy`, `opened_at`, `outcome` plus a whole `intrabar_*` family. Writing from the doc would have
mis-mapped silently.

There is no need for local DB access. Commit a throwaway `workflow_dispatch` file, let the runner
with the secret reach the server, and read the answer out of the log:

```yaml
- name: Read schema
  env:
    MYSQL_PASSWORD: ${{ secrets.MYSQL_PASSWORD || secrets.AUDIT_DB_PASS }}
  run: |
    pip install --quiet pymysql
    python - <<'PY'
    import os, pymysql
    c = pymysql.connect(host=HOST, user=USER, password=os.environ["MYSQL_PASSWORD"],
                        database=DB, port=3306, charset="utf8mb4")
    cur = c.cursor()
    cur.execute("""SELECT COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE, COLUMN_KEY
                   FROM information_schema.COLUMNS
                   WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s ORDER BY ORDINAL_POSITION""", (DB, T))
    for r in cur.fetchall(): print("  %-26s %-22s null=%-3s key=%s" % r)
    cur.execute("""SELECT INDEX_NAME, GROUP_CONCAT(COLUMN_NAME ORDER BY SEQ_IN_INDEX), NON_UNIQUE
                   FROM information_schema.STATISTICS
                   WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s GROUP BY INDEX_NAME, NON_UNIQUE""", (DB, T))
    for r in cur.fetchall(): print("  %-22s (%s) unique=%s" % (r[0], r[1], "NO" if r[2] else "YES"))
    PY
```

Rules that make this cheap and safe:

- **Print columns BEFORE querying anything by column name.** A single query that selects
  `strategy_name`/`entry_time` fails and you learn only that they are wrong, not what is right.
  Two steps: dump `information_schema`, read it, then follow up.
- **Read the credential resolver first.** `tools/db_env.py`-style helpers accept several env names in
  priority order (`DB_PASSWORDS_JSON` canonical, then `MYSQL_PASSWORD`, then legacy `DB_PASS_STOCKS`),
  and a step exporting the wrong one is a silent no-op. Match whatever the workflow you are fixing uses.
- **`STATISTICS` hands you the idempotency key.** A pre-existing UNIQUE index (e.g.
  `idx_dedup (symbol, direction, source_system, opened_at)`) means the write can `ON DUPLICATE KEY
  UPDATE` without inventing a constraint on a live table.
- **Delete the probe when done.** It is read-only, but leaving it adds a workflow object to the
  registry and another file for the next sweep to classify.

## Reusable sweep script

`scripts/collect-run-logs.py` already lists workflows over REST, takes run IDs from the public HTML
pages (no quota), then pulls one run-zip per run with resume and extraction. Measured ~1.2s per run
and ~2 calls per workflow for latest+previous. Some runs return empty archives because their logs
expired — that is not a fetch failure.
