# Is a workflow's output actually consumed? / is its verdict actually evidence?

Two measurements that are easy to get wrong in both directions: "this 20+/day job writes a file nobody reads"
and "this corpus says N workflows are GREEN_VERIFIED".

## 1. Confirm the path exists on main before calling it an unread output

A `git add` line in a workflow is a claim about intent, not evidence the file exists. Three of four flagged
"unread outputs" were **404 on main** - never committed, or committed under another path:

```
gh api "/repos/<o>/<r>/contents/<path>?ref=main" --jq '.size'     # 404 => not in the tree
```

A step written `git add -f some/file.json || echo "No changes"` **succeeds while staging nothing**, so a path in
that line can sit in a workflow for months with no file behind it. Quote a size before you quote a leak.

## 2. Count readers across every layer, including the dashboard

A code-only grep under-reports; the consumers of a dashboard payload are usually in files that are not Python:
`audit_dashboard/index.html` and `template.html` (often >1 MB), any client-side filter script, and the payload
builder itself. A path with 0 references across thousands of `.py` files but a hit in `template.html` **is**
consumed. Conversely, name the exact file: a `battleground/data/` directory count says nothing about one member,
because every reference points at a different file in it.

## 3. The cost is the commit, not the file

A 64 KB artifact rewritten by a 28/day workflow is ~1.8 MB of new git history per day. Report it as
bytes x runs/day against the commit count, not as "unused file" - and check the path is excluded from the
`git add` rather than deleted, so a future consumer doesn't need it resurrected from history.

## 4. Run frequency is the SUM of the crons

`8 * * * *` plus `56 5,11,17,23 * * *` is 28 runs/day - not 24, not 4. Parse every `cron:` before quoting a
cadence. Scheduled runs land 8-14 min after the cron time on this repo, so "it didn't run at :08" is queue delay,
not a failure; poll for a run rather than declaring the schedule dead.

## 5. A verdict count is not an evidence count

Before repeating a corpus's `GREEN_VERIFIED: N`, check it against the corpus's own review measurement. On one
corpus the page said 402 GREEN_VERIFIED while its own counter said 24 of 436 review documents met the stated
rubric (verdict + run id + quoted log line); 265 of the 402 carried a ~200-byte review reading "parallel review:
recent runs success" with no cited log line, and at least one workflow held GREEN_VERIFIED and NO_EVIDENCE in two
documents in the same folder.

- Read the review counter's docstring before re-deriving the gap - a good corpus defines its terms
  (`review_doc`, `cites_run_id`, `quotes_log`, `meets_rubric`) and may already record the inflation as a known
  product decision.
- **Do not add a second tool that measures the same fact.** If the corpus already counts "documents quoting a log
  line", a new `check_verdict_evidence.py` duplicates it. The missing piece is a decision (reclassify or accept),
  not another counter - and a redundant gate is worse than none, because it looks like progress.
- A mechanical "no failure marker in N log lines" scan cannot detect a secret literal, an empty success, or a
  skipped step, so it can never support GREEN_VERIFIED under a rubric that requires a side effect. A workflow whose
  defect is a credential leak can pass that scan and stay red for a real reason (un-rotated keys in history).

## 6. A deploy's HTTP 200 is liveness, not freshness - a status-code gate scores the PREVIOUS deploy as a pass

`[torontoevent.net] Deploy Rise of the Claw` verifies with `if: always()`, curling 5 mirror + 4 primary pages,
incrementing `ok` per HTTP 200 and erroring only at `ok == 0`. Two of 40 scheduled runs (48913082310, 48901297831)
failed all four mirror FTP attempts with `category=connect_timeout phase=connect` and still printed
`live: 9/9 dashboards`, because the mirror kept serving the earlier upload. Before accepting a deploy as verified,
find the line that ties the artifact to THIS run (a per-run stamp, a `Deployed N files` count naming the host, a
build id inside the payload) and confirm the gate asserts it; a page answering 200 after the upload failed proves
only that the host was reachable. Corollaries: (a) a corpus criterion phrased "both hosts return 200" is
insufficient for the same reason - amend it where it lives, not in a second note; (b) a per-runner egress block is
not fixed by retrying inside one run - probe the host from a non-runner machine first (port 21 answering in 0.07 s
elsewhere means the repo cannot retry its way out), and classify the FTP failure as environment while the gate that
cannot see it stays a repo defect.
