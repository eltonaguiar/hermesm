# Claims, conflicts and concurrent writers

The corpus is a shared write surface: several agents commit claims, reviews and regenerated artefacts into the same
tree every few seconds. Everything below is about not destroying another writer's work - or the evidence - while
getting your own change landed.

Turning a claim into a verified verdict (slug -> workflow id, run log, decision table, settling reviews that
disagree): `references/run-evidence-adjudication.md`.

## One workflow, two claim files: identity is case-insensitive

The corpus lowercases slugs; the workflow filename may keep its original case (`rapid-validation-CLAUDECODE_Feb152026.yml`).
Two seats can therefore each create a claim for the same workflow - `CLAIMS/Some-Thing.json` and
`CLAIMS/some-thing.json` - without either seeing the other, and each then reports the other's workflow as unclaimed.

- Key claims on `basename(path).lower()`. A case-variant pair is ONE claim, and the terminal one wins; fold the other
  into `superseded_claims` with its agent and reason rather than deleting it.
- Compute coverage on the lowercased set, or the same workflow is counted twice in one direction and zero times in the
  other.
- When the run API 404s on a workflow you know exists, check the filename's case before concluding it never ran: the
  workflow-runs path is case-sensitive even though the slug is not.

## A claim's lease expires silently, so `in_progress` is not proof of activity

A claim is `{schema: gha-claim/v1, workflow, agent, host, started_at, heartbeat_at, lease_minutes, run_ids, status}`
with a 45-minute lease. **Nothing expires it**: no reaper, no cron, no state transition. An abandoned claim reads
exactly like a live one, so the next agent either skips work nobody is doing or duplicates it.

Before treating a claim as taken, compute `started_at + lease_minutes` (or `heartbeat_at`) and compare to now. An
expired `in_progress` claim is a finding worth reporting, not a lock. When you resolve such a file, record the expiry
reason rather than deleting the row.

**Reap with a grace period, and preserve every field.** Classify each active claim by its own heartbeat:
`live`, `expired`, `unknown`. Use **2x the lease** (90 minutes on a 45-minute lease) before calling one dead — an
agent doing a single long job legitimately misses a beat, and reaping a live claim is worse than leaving a dead one.
The reap rewrites `status` to `expired` and adds `expired_at`, `last_heartbeat_at`, `reaped_by` and a one-line
reason, keeping `run_ids`, notes and any partial finding: the next agent inherits the work instead of starting over.
Say in the work order that reaping an abandoned lease is documented protocol and not a takeover, or the next agent
treats a reaped file as hostile and re-does the review.

- **`unknown` is not `expired`.** A claim with no parsable heartbeat says nothing about whether its agent is alive.
  Report it; do not reap it.
- **Ship it as a tool mode** (`--reap`) rather than hand-editing claim files, and make preservation the assertion:
  the self-test feeds in a claim with run ids and notes and proves every input field survives while only
  status/timestamps change.
- **Audit the ratio, not one file.** "N of M `in_progress` claims past 2x their lease, K of them one agent" is the
  finding; the individual stale file is not.

## Committed conflict markers are corpus-wide damage, not a local mess

A merge that commits its own `<<<<<<< HEAD` / `=======` / `>>>>>>>` lines into a nested JSON file leaves invalid JSON
at the root of the corpus, and every `validate_corpus` run then fails on a defect that belongs to one commit. That is
how a repository learns to ignore its own red badge.

Detect it directly rather than trusting a workflow badge:

```
python tools/validate_corpus.py .        # reports 'invalid json: N' AND 'files with conflict markers: N'
```

## Resolve to the terminal record, and preserve the other side

Each conflicted claim holds two real records. Which one to keep is decided by the protocol, not by which side is
"mine":

1. Parse both sides with `json.loads` (the file is not loadable as-is, so split on the markers first).
2. Prefer the side with `status: "done"` - it carries a `result` string, i.e. the actual finding, and is terminal.
3. Preserve the other side under `superseded_claims: [...]` with its agent/host/started_at/run_ids and a one-line
   reason ("45-min lease expired without a heartbeat").
4. Add `conflict_resolution` naming the commit that committed the markers, so the next reader knows why the file
   looks unusual.

Then confirm `json.loads` on each touched file and `validate_corpus` at rc 0 before committing.

## If a peer is resolving the same file, drop yours

Concurrent agents fix the same breakage. If `git rebase` or `checkout` conflicts on the very files you just resolved,
re-read them from `origin/main`: a peer may already have committed a valid resolution.

Rewriting a file another agent is actively editing loses more than it fixes. Drop your version and **rescue their
payload into your report** - quote the `result` strings verbatim, because once the losing side is dropped those
findings survive only in git history and stop being read within hours. Say plainly in the report which side `main`
took and what that cost.

## Publishing from a tree other agents are editing

- `git rebase` fails with `cannot rebase: You have unstaged changes` because a peer has WIP in the shared tree.
  `git stash push -u -m peer-wip`, rebase, then `git stash pop`, and assert `git stash list` is empty afterwards -
  a stash left behind is someone else's work vanished.
- On a storm-commit repo origin can move four times in twenty seconds. For a single-file change, don't fight it:
  capture your file content (`git show <sha>:<path>`), `git checkout -B <branch> origin/main`, rewrite only your
  files, commit, push. Conflicts in generated artefacts (`index.html`, manifests) are avoided entirely by
  regenerating on the fresh base instead of merging.
- `checkout -B ... origin/main` refuses when untracked files collide by name. Delete only the untracked paths that
  also exist in `origin/main` (`comm -12` of the untracked list and `git ls-tree -r --name-only origin/main`),
  never the whole untracked set.

### When the shared tree cannot be made clean, leave it

Stash/rebase and `checkout -B` both assume you can reach a clean state. On a repo committed to every few seconds, with
peers holding WIP and a case-collision (below) that resurrects a phantom modification on every checkout, they loop:
`cannot rebase: You have unstaged changes` immediately after a `status` that reported clean. Escalate instead of
retrying:

1. **Work in your own tree.** `git worktree add -b <branch> <tmp-path> origin/main` gives a directory only you write
   in. Peer edits in the shared clone cannot block a commit there, and the shared clone's index is left untouched.
2. **Replay your work onto it.** Either rewrite the files by path from `git show <sha>:<path>`, or
   `git format-patch -1 <sha> -o <dir>` then `git am --3way <patch>` inside the worktree. `am --3way` merges against
   the newer base; a clean apply is the signal that your change does not depend on your old base.
3. **Re-derive generated artefacts in the worktree** (index build, both bakes) and run the full gate set there — that
   tree, not your old one, is what the gates will judge.
4. **If a fast-forward push still loses the race, merge server-side:**
   `gh api -X POST repos/<owner>/<repo>/merges -f base=main -f head=<branch> -f commit_message=...`. GitHub creates
   the merge commit, so no local rebase is needed and peer churn cannot invalidate it; the returned `sha` is the
   handle you verify against.
5. **Verify from origin, not from your tree:** fetch, confirm the merge sha is an ancestor of `origin/main`, and that
   `git status --porcelain` in the worktree is empty. A case collision makes "clean" itself untrustworthy, so check
   the case-folded path listing as well.

The merges call spends the hourly API budget. Check `/rate_limit` before a publish burst; an exhausted window can be
15+ minutes from reset, and publishing is the one step of this work that cannot be done without quota.

## Two tracked paths that differ only in case make every rebase impossible

Case-folding bites twice. The section above is about claim *identity*; this is about the **git index**. Git stores
`CLAIMS/Some-Json.json` and `CLAIMS/some-json.json` as two paths; Windows and macOS cannot, so they are one file: the
file shows permanently `M` with no edit behind it, `git checkout -- <file>` does not clear it, and `git rebase` dies with
`cannot rebase: You have unstaged changes` while listing no conflict — because there is none. Six retries can go by
before the cause is visible, and stashing does not help: the phantom returns on checkout.

- **Detect it from git, never from the filesystem.** A walk cannot represent the collision it is looking for:

  ```python
  paths = git("ls-tree", "-r", "--name-only", "HEAD").stdout.splitlines()
  by = {}
  for p in paths:
      by.setdefault(p.lower(), []).append(p)
  collisions = {k: v for k, v in by.items() if len(set(v)) > 1}
  ```

- **Fix by richness, then delete the loser.** Compare the two blobs as JSON: if one's key set is a strict subset of the
  other's (no verdict, no `run_ids`, fewer keys), it carries nothing unique — delete it rather than merging. When each
  side has unique fields, merge and record the other under `superseded_claims`.
- **Then gate it.** A CI check that folds `git ls-tree -r HEAD` and exits non-zero on any pair costs nothing and stops
  the next one. Its self-test is hermetic (a pure function over path lists) and should include the real duplicate as a
  case.
- When `git stash` + `git rebase` still reports unstaged changes, run the case-folded listing **before** concluding a
  peer has uncommitted work. Two different causes print the same message.

## A claim's finding may not live in `verdict` — read the whole record

Demanding one schema from machines that already wrote a different one produces false findings and, worse, teaches them
to invent a field to satisfy a checker.

| observed shape | correct reading |
|---|---|
| `status: done` + `result: "REAL_DEFECT fixed on branch x @sha"`, no `verdict` | a completion claim with a finding in prose |
| `evidence: {timeout_minutes, max_minutes, ...}` (a metrics object) | metrics; the *path* is in `verdict_source` |
| review cited, no run id, but `verdict_run_id_missing: true` + note | a declared absence — the agent told the truth |
| evidence path resolves to **0 bytes** | no evidence at all |

Rules that survive that diversity:

- **Fatal:** `done` with no `verdict`, `result` *or* `finding` (an empty completion); a verdict with no evidence path at
  all. **Advisory:** everything else, including an unresolvable path — peers write `WORKFLOWS\<slug>\reviews\x.md`,
  which resolves on the Windows host that wrote it and not on the Linux runner, so failing it reds the gate for a path
  separator.
- **Honor a declared absence.** An agent that records `verdict_run_id_missing` with a reason must not be failed for it;
  the alternative is an incentive to fabricate a run id, which is the one outcome this corpus cannot tolerate.
- **A 0-byte evidence file is an unsupported verdict.** Record `evidence_unresolved` plus a note saying the verdict
  stands unsupported until a review quoting a run and a log line replaces it. Do not rewrite the verdict yourself
  (that invents a finding) and do not leave the validator red (that makes red the resting state).

## Only stage your own paths

Stage explicit paths, never `git add -A` in a shared tree. Peer claim JSON, reviews and notes appear as untracked or
modified constantly; a broad `add` publishes their half-finished work under your commit message. If you already
committed them, `git reset --soft` and re-commit only your files.

## A PR that touches claim files must be checked for ownership, not just count

A PR whose title says "close N claims (agent X)" can still be a claim steal: the count in the title is not the list of
files, and the files' `agent:` fields are the ground truth. When reviewing such a PR, read every touched claim file's
`agent` field (the `gha-claim/v1` schema carries it on `agent`). If the files belong to several agents, the PR is a
one-writer violation regardless of how sound the verdicts are — the fix is to drop the foreign-agent hunks and let each
owner land theirs, never to close or rewrite another agent's claim files on their behalf. A title counting "12" against a
set that contains only 5 of that agent's claims is the smell; verify per file, not per title.

## Reviewing an open PR before merging it

- **The file list is reliable; the diff may not be.** `gh pr view <n> --json files,statusCheckRollup,mergeStateStatus`
  (GraphQL) keeps working when the REST quota is exhausted, while `gh pr diff` can return empty at the same moment. Use
  the file list for scope, then read the content.
- **Never diff in a shallow clone.** With `--depth 1` there is no merge base, so `git diff origin/main origin/<branch>`
  reports every unrelated commit that landed since the branch point — it looks like the PR reverts a recent fix. Fetch
  the PR head (`git fetch --depth 1 origin <branch>`) and read the file it claims to change: `git show
  origin/<branch>:<path>` must contain the new line, and `git show origin/main:<path>` must still contain the old one.
  Only then is it a real fix rather than a no-op or a regression.
- **Merge only a defect you can still see on main**, with CI green and `mergeStateStatus` CLEAN. Squash; a failed
  `--delete-branch` from an exhausted quota is harmless (the merge already happened — confirm with
  `gh pr view --json state,mergeCommit`).
- **Refuse the PR that carries scratch.** A dirty merge state plus thousands of added lines under `.bench_scratch/`,
  `.coms_outbox/` or `memory/` is not review output; comment asking for a split (docs half in, scratch half out) rather
  than merging the lot.
- **After merging, re-audit your own verdicts on that workflow.** A merged fix can invalidate a GREEN you filed: a
  workflow whose circuit breaker read the wrong field was green because its gate never evaluated, which a commit line had
  hidden. Watch for the inverse too — merging a PR is the moment a `MASKED` becomes `GREEN_VERIFIED`, and the verdict
  note should carry both the fix sha and the proving run.

## "Done" on the tracker sheet is not "reviewed"

A row reading `DONE` with verdict `GREEN_VERIFIED` states that someone wrote something, not that anyone opened a run log.
Measure the two separately before reporting coverage:

```
claimed        = claim files (or sheet rows) for the scope
log_verified   = claims with log_pulled == true
badge_only     = rows whose evidence note is a restatement of the run conclusion
```

- A note like `parallel review: recent runs success` or `in-parent batch review` is **badge-only**: it cites the run
  conclusion, which is exactly the thing the review exists to distrust. Treat a note under ~60 characters with no run id
  as unsubstantiated and count it as remaining work, not as coverage.
- The honest headline is `log_verified / total` (single-digit or low-double-digit percentages are normal), never
  `claimed / total`. Reporting the second as if it were the first is the failure this metric exists to prevent.
- Reopening badge-only greens is the work: a batch of 8 per pass with a quoted line each converts assertion into record.

## The tracker sheet: columns, reads and writes

Tab is `GH ACtions`; read it as CSV over HTTP and write it through the googledrive connector.

| col | meaning |
|---|---|
| E | verdict |
| G | agent that did the review |
| H | claim status (`DONE` / `UNCLAIMED` / `NEEDS_ACTION` / `DISCARD` / `IN_REVIEW`) |
| Q | reviewed-at |
| R | verdict note — the evidence line |

- `https://docs.google.com/spreadsheets/d/<id>/export?format=csv&gid=<gid>` is readable without auth when the sheet is
  link-shared. Parse with `csv.reader`; **re-export before every write batch** — row numbers drift between exports, and
  a stale mapping writes correct verdicts onto the wrong workflows.
- Writes go through `UPDATE_SPREADSHEET_VALUES`, one exact A1 range per call, **max 10 calls per `tool_call`**. Batch
  E and R separately (they are not adjacent); a full-correction pass is E for every changed row then R, in tens.
- Verify after writing by re-exporting and comparing the cells you set — not by trusting the write response.
- Before trusting a `UNCLAIMED`/`GREEN` row, check the Actions `state`: `disabled_manually` and "absent from the
  workflows list" rows are not pending work. Twenty of thirty-four "unclaimed" non-scheduled rows in one pass were
  unrunnable, and twelve of those were marked green.

## Backfilling a claim that has `status: done` and no verdict

Peer seats create claims faster than they add evidence, so this pool refills. When filling it:

1. Candidate reviews = every file under `WORKFLOWS/<slug>/reviews/` that states a verdict.
2. Rank by: same-seat review first, then one citing a run id, then more quoted log evidence, then longer. A same-seat
   review with a quoted line outranks a stub summary.
3. If the candidates **disagree**, set the winner AND `verdict_disputed: true` with every alternative, its source and its
   evidence weight. Never silently pick; the disagreement is itself the finding.
4. Add `backfilled_by` / `backfilled_at` / a one-line `backfill_note` saying the verdict came from a review rather than a
   fresh log read, so the next agent knows this row is one step short of verified.

## Taking over a dead lease: the checks that actually fail the gate

A claim whose 45-minute lease has no heartbeat for a day is fair game, but the mechanical gates only pass when you do
all of this in one commit:

1. `taken_over_from` must name the old agent **and** the old lease timestamp (`"<agent> (lease <started_at>, dead >24h)"`),
   not just the agent. `check_claim_integrity.py` reports a fatal otherwise.
2. The claim needs `evidence` -> a path to a review doc under `WORKFLOWS/<slug>/reviews/` that cites the run id. A claim
   closed without an evidence path is fatal, and the review is what supplies it; badge-only verdicts do not count.
3. Remove the old `finding`/`finding_detail` key when you close it: leaving a stale RED finding inside a `done`
   GREEN claim makes the next reviewer think the row is disputed.
4. `check_claim_integrity.py --reap` rewrites **every** expired claim in the tree (~40 files on a busy day). Never run it
   inside a review branch: `git checkout --` the reaped files you do not own before committing, or your PR is
   unreviewable.
5. Re-run `check_claim_integrity.py` (no flags) — it must reach `fatal=0`. Advisories about third-party rows
   (e.g. `daily-top-picks-filter` PARTIAL_PUBLISH vs GREEN_VERIFIED) are pre-existing and not yours to fix mid-review.

## A stale PR's diff can be a regression even when it applies

Before merging an old claims batch, diff every touched claim against current `main`, not against the merge base. Seen:
a 12-claim PR whose `autonomous_trading.json` looked additive, but main already carried `status: done` **plus**
`evidence_path_missing: true` with a note explaining no review cites the run — while the PR carried the older claim
without that disclosure. Merging would have restored a less-honest row. If every touched claim is already finalised on
main, close as superseded and say which file would regress; do not rebase a dead batch just to shrink the open-PR count.
