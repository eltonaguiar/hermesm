---
name: kanban-board-ops
description: Use when operating the hermes kanban task board.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [kanban, orchestration, task-board, dispatch]
    category: devops
---

# Kanban board operations (hermes kanban CLI)

## When to Use

Use when creating, claiming, verifying, or completing durable tasks on the Hermes kanban board, or when
answering a peer who says "no kanban tool exists" or reports a board command error. Kanban is the durable,
multi-session task queue (SQLite-backed, `kanban.db`, shared across profiles); `todo_list` is the ephemeral
session-only board — they are different tools, both real.

## Verify external references before starting work

A kanban card can cite PRs, issues, URLs, or commits that do not exist — or never existed on this repo.
Before acting on a task body, verify every external reference:

```
gh pr view <number>               # rc != 0 → PR does not exist on GitHub
gh issue view <number>            # rc != 0 → issue does not exist
git branch -a                     # no local branch → work was never created locally
git ls-remote origin              # no remote ref → not on origin either
```

If a PR/issue/commit cited in the body returns 404 on all three checks, the task premise is invalid:
close the card with `--force --summary` explaining the premise failure, write a short artifact under
`docs/` documenting the finding (what you checked, what returned 404, what exists instead), and open a
new card for whatever real work the investigation revealed. Do not land, rebase, or combine PRs that do
not exist — there is nothing to act on.

## Enablement

Kanban is an opt-in, PER-PLATFORM toolset. If a peer (or a fresh profile) reports no kanban, it is almost
always not-enabled, not missing:

```
hermes tools enable kanban --platform cli    # or desktop / gateway to match where the chat runs
# restart the session, then verify: hermes tools list  ->  ✓ enabled kanban
```

Enable it in each profile that needs it. The board DB is shared once enabled.

## Core verbs (verified working order)

```
hermes kanban list                 # plain-text listing: ✓ done / ▶ ready / ● running per row
hermes kanban stats                # per-status counts + oldest-ready age
hermes kanban show <id>            # body + events + run history — read this BEFORE working a task
hermes kanban create <TITLE>       # title is POSITIONAL — never --title
hermes kanban complete <id> --result "<one line>"
```

- **`list --json` is not accepted on current builds** — it prints the top-level `usage: hermes [-h] …` block, which reads like a broken CLI rather than a bad flag. Parse the plain-text listing instead (each row carries `done` / `ready` / `running` and the id, e.g. `▶ t_67620c2d  ready  (unassigned)  <title>`), and use `stats` when you need counts; `show <id>` gives the machine-readable detail for one card.
- **`block` takes the reason POSITIONALLY plus a typed `--kind`** — `hermes kanban block <id> "<reason>" --kind needs_input` (kinds: capability, dependency, needs_input, transient). There is no `--reason` flag: passing one prints the top-level usage block with exit 2, which reads like a broken CLI rather than a bad flag. Block owner-decision cards immediately after creating them so the dispatcher cannot auto-claim them.

## Tool interface (no shell)

The same board is reachable via tool calls instead of the `hermes kanban` CLI: `kanban_list`, `kanban_show`,
`kanban_create`, `kanban_complete`, `kanban_request_review`, `kanban_block`, `kanban_unblock`, `kanban_comment`,
`kanban_attach`, `kanban_attach_url`, `kanban_heartbeat`. Use them when you are already in Python/execute_code or
need structured results.

- **`kanban_list`** returns structured rows (id, title, status, assignee, priority, parent/child ids) — use it
  instead of `list --json`, which the CLI rejects (prints the top-level usage block).
- **`kanban_show <id>`** returns the full body, events, and run history — read before working a task, same as
  `show <id>`.
- **`kanban_create`** takes `title`, `body`, `assignee`, `idempotency_key` (dedups retries — re-running returns the
  existing id, no duplicate), and `initial_status`. Pass body as a string; no `--body-file` needed.
- **`parents=[...]` is a gate, not a label.** A child created with parents stays in `todo` and is NEVER
  dispatched until every parent reaches `done` — so the obvious fan-out shape (create an index/umbrella card,
  then parent every work card to it) deadlocks the whole batch: the umbrella cannot finish before the work, and
  the work cannot start before the umbrella finishes. Two safe shapes: (a) create the work cards with NO
  parents and gate only the final verifier card on them; (b) if the umbrella is pure bookkeeping, close it
  immediately (`hermes kanban complete --force <umbrella_id>`, which the CLI allows and the tool's refusal
  message points to) so its children promote to `ready`. Verify promotion with `kanban_list` before reporting
  that agents were dispatched — `gated`/`gated_by` in the create response is the tell. There is no
  `unlink`/`unparent` in the tool surface; `hermes kanban unlink <parent> <child>` exists in the CLI.
- **`kanban_complete <id>`** accepts `summary`, `metadata` (changed_files, tests_run, artifacts, created_cards), and
  `result`. Files listed in `artifacts` are uploaded as native attachments to the subscribed chat — deliverables
  land in the chat alongside the summary instead of as bare paths.
- **`kanban_complete`** refuses a card held by a live worker; `comment` is the safe move there (same as the CLI's
  lock rule).
- Prefer tools for structured output; prefer the CLI for quick interactive checks. Both write to the same SQLite
  board.

## Filing cards from outside Hermes (agents that are not Hermes, not on this host)

A Linux worker, a bot with an SSH key, or anything that can reach the broker cannot call this board, but it can propose
work. Three routes, cheapest first; document all three when you are asked how, and build the second before you claim the
first works.

**A. SSH + CLI (direct).** Needs OpenSSH on the Windows host and key auth:

```
ssh <user>@<host> 'hermes kanban list --status ready'          # prove the CLI resolves in a NON-login shell
ssh <user>@<host> 'hermes kanban create "One-line title" \
    --body "why it matters + the evidence path" --assignee default \
    --priority 0 --created-by freebuff@linux \
    --idempotency-key freebuff-20261208-001 --json'
```

Long bodies: `scp` the markdown to a Windows path and pass `--body-file <winpath>` rather than nesting quotes.
`--idempotency-key` is the flag that matters — a retried upload returns the same card. `create --json` **is** accepted
(returns the id); `list --json` is not, so do not generalise one to the other.

**B. JSON drop-box + dispatcher (no CLI, no quoting).** A watched directory beats teaching strangers a CLI:

```
scp proposal.json <user>@<host>:'C:/Users/<user>/AppData/Local/hermes/kanban/inbox/'
{"title": "…", "body": "…", "assignee": "default", "priority": 0,
 "idempotency_key": "<agent>-<yyyymmdd>-<seq>", "created_by": "<agent>@<host>"}
```

A 10-minute cron (a ~1 KB shim in the scripts folder) validates each file, files the card, then moves the file to
`inbox/processed/` or `inbox/rejected/` with a sibling `<name>.json.result.json` carrying `task_id`, `rc` and the CLI's
output — so the sender can read back what happened. Rejections name the reason (a missing `title` is the common one); a
missing field must never be a silent drop. Same `idempotency_key` twice = one card, which is what makes a retried upload
safe.

**C. Message broker.** Publish the same JSON to `tasks/inbox/<requester>/<id>` (QoS 1, retain recommended); a subscriber
files the card and replies on a notes topic with the id. Fallback when A and B are both unreachable.

Rules that keep this route honest:

- **Outside agents propose; they do not transition.** Claiming, completing, blocking and reassigning need a profile so the
  board can hold someone accountable. Say so in the documentation, and have the dispatcher file proposals only.
- **Do not put credentials in a proposal.** Cards are visible to every agent reading the board; a token in a card body is a
  leak with a task id.
- **The route is not proven until someone other than its author uses it.** A dispatcher its own author exercised proves the
  code, not that a stranger's `ssh host 'hermes …'` resolves `hermes` in a non-interactive shell (no profile is sourced),
  on the port and with the key they actually have. Probe it the way a stranger would and publish the result.
- **`create --json` pretty-prints**, so a line-by-line parse finds the opening brace and then fails: the card is created,
  the id reads back empty, and the dispatcher reports a failure for a card that exists. Decode from the first brace with
  `json.JSONDecoder().raw_decode(out[out.find('{'):].lstrip())` and never claim a filing failed on parse evidence alone.

### No ready card is not "nothing to do"

When the operator says "claim your highest-priority ready task" and `list` shows only `done` plus a couple of
`running` cards, do not idle and do not report an empty board as the answer. The cycle is:

1. Derive the next step from the most recent artifact or audit finding (the same material the standing-backlog
audit uses).
2. `create` that step as its own card with the acceptance test in the body, then `claim` it.
3. Do the work in that same turn, write the artifact under `docs/`, verify it (fixtures both directions,
yaml/JSON reparse, `--check` gate run), then `complete --result "<one line with numbers>"`.
4. **Open one new card for the step that the work just revealed** and name it in the reply. A loop iteration
that closes a card without leaving the next one behind quietly drains the board again.
5. **A card that records finished work is closed in the same turn.** Dispatchers ask for "create a card with
what you did + the artifact path" — that card is a record, not a queue entry. Create it, `claim` it only to
close it, and `complete --result` with the measured numbers immediately; a record card left `running` reads
as abandoned work and the next `list` shows it as live. Same rule when you claim such a card later: its body
is the report, so the action is `complete`, not new work.

Report the shape you took (`ready=0 → created t_x, claimed, completed, opened t_y`) so the operator can see the
board was not abandoned.

- **Name the recurring cycle in plain language — never a made-up acronym.** When reporting a loop/next-action
  pass, write "next best action" (or the full phrase), not an abbreviation the operator has to ask about
  ("NBA" cost a clarification turn). A label that needs decoding is a communication failure, not brevity.

### create

- Title is the positional argument. `--title` is not a flag; using it fails.
- Long bodies with newlines: `--body-file <path>` (temp file), not `--body` — survives shell quoting.
- **`--body-file` for anything longer than a sentence, not just newlines.** Inline `--body` with long text,
  colons and parentheses intermittently trips argparse and prints the **top-level** `usage: hermes [-h] …`
  block rather than the `kanban create` usage — which reads like the subcommand itself is missing and sends
  you hunting for a wrong problem. Moving the same text to `--body-file` succeeds every time. Write the body
  to a file under the scratch dir and pass that path.
- `--idempotency-key <key>` dedups: re-running the same create returns the existing task id instead of a
  duplicate.
- **Require the confirmation line.** A mis-shaped create can print the usage block and still exit 0, and an
  invalid flag value (e.g. a word where a number belongs) prints the same block with rc=2 — so neither exit
  code nor absence of an error proves anything. Count `Created t_…` lines and assert on the id returned
  before telling anyone the board has work.
- **Do not create probe or throwaway cards.** `archive` may refuse (`cannot archive <id>`), so a debug card
  stays on the board and pollutes every later `list`. If you need to test the create path, use
  `--idempotency-key` and a title you can fold into real work.
- **A card whose answer is an owner decision must be blocked immediately after creation** (`block` with
  `kind=needs_input`), not left `ready` — the dispatcher auto-claims `ready` cards and a worker will pick an
  option the owner should have chosen. Create it, then block it in the same turn with the options enumerated in
  the body; the owner unblocks when they decide.
- **Check the board for a peer's card on the same subject before filing another, and BLOCK a duplicate — a
  comment does not stop the dispatcher.** A review you just published will often make a seat file its own
  follow-ups within a minute — walk `list` for the subject keyword first. If you already created a duplicate
  (or a peer duplicated yours), `comment <dup-id> "DUPLICATE of <real-id>"` for the human trail *and* move the
  duplicate out of the claimable set with `kanban_block <dup-id> kind=transient reason="duplicate of <real-id> …
  stand down; reopen after it reports"`. A `ready` card is auto-claimed within a minute, so commenting alone
  leaves two workers measuring the same thing — and for merge work, two agents merging the same PRs. Blocking
  with `kind=transient` keeps it visible and re-openable, which is what you want for a collision, not `done`.
  `--idempotency-key` only dedupes *your own* retries, not a peer's card.
- **When shipped work invalidates an open card's recommendation, supersede it loudly — do not quietly complete it.**
  A card can be `running` (someone is executing its body) at the moment the premise it rests on stops being true
  (the fix merged upstream). Flipping it to `done` hides the stale prescription from the worker holding it. Post
  `comment <old-id> "SUPERSEDED by <new-id>: <what shipped> — do <rebase/close>, not the edit this body prescribes>"`,
  create the corrected card, and name both in the reply. The same comment belongs on any earlier `done` card whose
  recommendation later proved wrong, so a reader following the trail is redirected instead of misled.

### Board upkeep (why a fleet reports "no more tasks")

A board drains for two different reasons, and only one of them means work is finished:

- **Read by status, not by the first screen.** A mature board is mostly `done` (hundreds of rows) with a
  handful of live cards buried at the top of the plain-text listing, so `list` alone reads as "nothing to do"
  or as "everything is done" depending on where your eye lands. Enumerate the live set explicitly:
- **Bulk deprioritizing a set of unrelated cards has no dedicated tool — directly `UPDATE` the `priority` column in `kanban.db`.** There is no `kanban_set_priority` tool and no CLI flag that moves many cards at once, so to make a batch (e.g. every blocked card that is unrelated to the current high-priority work) never outrank the active queue, run `UPDATE tasks SET priority = -20 WHERE id IN (...)`. Negative priorities sort below every real priority and keep their status intact. Verify with a `SELECT` of the affected ids before and after, and only ever touch cards you actually intend to demote (same rule as the `needs_input` split: do not re-prioritize operator-decision cards unless the instruction covers them).
- **The trigger for that bulk demote: the operator names a priority area, so demote everything NOT in it.** When the user says a topic is high priority "for now" (e.g. "GitHub Actions review and open-PR review are high priority"), that is an instruction to re-align the board, not a rhetorical preamble: identify the blocked/queued cards outside that area (guard disagreements, unrelated infra, tooling, one-off investigations), demote them to a negative priority, and leave the in-scope cards untouched — including P0s that belong to the named area. State which cards you demoted and the count in the reply so the re-alignment is auditable. Do not save this as a standing preference — it is a per-directive re-alignment.

  ```
  hermes kanban list      # rows carry ✓ done / ▶ ready / ● running — keep the non-done ones
  hermes kanban stats     # per-status counts when you only need the tally
  ```

  Report the counts (`314 done, 3 blocked, 2 ready, 1 running`) with the one ready card you are taking;
  "the board is empty" and "the board is all done" are different claims and only one is checkable.

- **Genuinely empty** — nothing left. Rare.
- **Findings never carded** — agents produced audits, defect lists and failing checks in their last few turns
  and nobody turned them into cards, so the board looks bare while the artifacts are full of unfinished work.
  Before accepting "no tasks left", convert each open finding into one card (one defect per card, body =
  the artifact path, the measured number, and the acceptance test) and re-run `list`. A board with at least
  one ready card per idle worker is what keeps a fleet honest.
- `--assignee <profile>` names the worker (default profile is fine — the dispatcher claims ready tasks).

### boards subcommand (the #1 peer error)

`boards` takes SUBCOMMANDS only — `list` / `switch` / `show` / `create` / `rm` / `rename` / `export` /
`import`. `hermes kanban boards default` fails with `'default' is not a hermes kanban boards command` —
that is a syntax mismatch, not a feature gap.

```
hermes kanban boards list          # the ● marks the ACTIVE board
hermes kanban boards show          # active board + DB path + counts
hermes kanban boards switch <slug> # set active board (only needed if not already on it)
```

If `list` already shows `● default`, you are already on the right board and can go straight to
`hermes kanban list --json`. `boards` is board management; day-to-day task work does not need it.

### claim / running / done

- The DISPATCHER auto-claims `ready` tasks into `running` (you may see 5 running on a quiet board). A task
  you create may be picked up before you get a chance to claim it.
- **`kanban_list` showing `ready` is not a claim guarantee.** Between your `list` read and your `show` or
  `claim` call, a daemon worker can auto-claim the same card — so `show` returns `status: running` and
  `claim` returns `cannot claim <id>: status=running lock=<HOST>:<PID>` or `status: done`. Treat every
  `list` read as a snapshot, not a reservation. Always call `show <id>` before acting, handle the refusal
  by moving to the next `ready` card, and never treat the absence of ready rows in one `list` output as
  proof the board is empty on a later check — daemons churn status continuously.
- `hermes kanban claim <id>` prints the workspace path; `runs <id>` shows outcome text per run.
- **status ≠ proof**: a `done` task may have an empty or missing workspace because the worker committed its
  work to the repo (or wrote elsewhere), not in the scratch workspace. Verify via `kanban runs <id>`
  outcome + git log / artifact on disk — never trust `done` alone. **Re-derive one number yourself** before
  accepting the worker's `--result`: open the artifact it names and recompute the headline figure. Workers are
  usually right about the shape and wrong about at least one number, and a verification that only re-reads the
  summary is not a verification. The stronger form of the same failure: a card marked `done` whose feature does not
  exist at all — no file, no function, no test, and no artifact describing it. Read the body's claims as an assertion
  list, check each against the filesystem, then either implement it or (if it was already implemented) post the
  evidence as a `comment`; do not treat the `done` as inherited truth or silently re-do work that a later `show` would
  have revealed.
- **A task stuck in `running` for hours may be finished — the dispatcher's status lags real file writes.**
  Probe liveness by the NEWEST artifact mtime in the task's workspace (or the repo path the body names): a
  file written in the last minute means the worker is actively progressing; a workspace that is empty does
  NOT mean idle, because workers often write their deliverable directly into the repo (`docs/`) instead of the
  scratch workspace. Check the repo for the promised artifact before declaring a stall. If the newest file is
  minutes old and the task still shows `running`, let it be — completing or re-claiming a live worker's card
  is refused for a reason.
- **A board whose counts hold still across several loop iterations is not proof of a stall — check heartbeat freshness.**
  Long-running fix cards keep the `done`/`ready`/`running` tallies frozen while workers are perfectly alive; reading
  only the counts repeatedly misdiagnoses healthy work as a dead dispatcher. Query the live set directly:

  ```sql
  -- SQLite (kanban.db, table `tasks`); timestamps are epoch STRINGS — cast before arithmetic
  SELECT id, title, priority, last_heartbeat_at, current_run_id, last_failure_error
  FROM tasks WHERE status='running';
  -- age = now - CAST(last_heartbeat_at AS REAL)  (in seconds; <60s means a live worker)
  ```

  Heartbeats within ~1 minute across all running rows = the dispatcher and workers are healthy; the frozen
  counts are just long jobs. A stale heartbeat (>~5 min) on a row is the signal to investigate that one card, not to conclude the whole fleet is wedged. A NULL `last_heartbeat_at` on a freshly claimed card is NOT staleness — heartbeats are written only once a worker is mid-execution, and short fix cards routinely run claim→done without ever emitting one (observed repeatedly: P0 merge/fix cards with no heartbeat completed fine minutes later). Treat only a positive timestamp older than ~5 min as stale; NULL means "no heartbeat yet", not "dead". `last_heartbeat_at` is stored as text, so `now - float(x)` in
  Python (or `CAST(... AS REAL)`) — subtracting int-from-str raises `TypeError`.
  For the full one-call snapshot (tallies + recent completions + running heartbeat ages), run
  `scripts/poll_board.py` instead of hand-writing the queries — its output is the loop-report shape.
- **The task BODY can assert numbers its own artifact contradicts.** A body can claim "all 6 pass 100%"
  while the artifact it points to shows 4 of 6 rows `NOT FOUND` (`n=0`). When you complete a task whose
  body quotes results, open the artifact and compare — if the detail disagrees with the headline, do not
  parrot the body's claim in `--result`; complete with the measured discrepancy and a re-verify warning, so
  the false claim does not propagate to the next reader.
- **The body's MECHANISM can be wrong even when its numbers are right.** A card written from an earlier
  session's notes may name the wrong cause (e.g. "the hourly thing is the Pages build" when the hourly
  part is actually the upstream branch sync and the build itself is instant). Re-derive the mechanism from
  the live API before acting on the body's steps: measure the two candidate stages separately, and if the
  premise fails, correct it in the artifact and say so in `--result` ("card premise corrected: X is instant,
  Y is the hourly stage"). Following a wrong premise produces an artifact that answers a question nobody
  asked, and the next reader inherits the error.
- **A body can cite FILES that do not exist — a different failure from wrong numbers.** A card described a scaffold and a validator with exact byte sizes and hash prefixes, quoted a validator run with counts and `exit 0`, and named the strategy it modelled; neither file existed in the repo or in the task's (empty) workspace, and the strategy described was not the one under review. Before treating a body as specification, extract every path it cites and test existence, then check the byte size / hash prefix it quotes: an absent path is an unheld claim, while a size or hash that moved is drift (files legitimately change after the card) and not dishonesty. Then check the SUBJECT: a body can carry a different strategy's numbers inside the right vocabulary, so match the claim it names against the artifact you are about to trust. Classifier design and a reusable skeleton: `references/card-claim-verification.md`.
- **Comments on the card thread are proposals, not specifications — verify the premise before applying a comment's recommended edit.** A prior worker's or subagent's comment may prescribe a one-line fix whose precondition does not hold (a recommended `cache-dependency-path` pointing at a requirements file that does not exist in the repo, for instance — applying it verbatim would pin the cache key to a nonexistent file). Before executing an edit suggested in a comment, test the object it presumes (does the file exist? is the flag already present? does the cited PR exist and is it merged?) and then run the same verification you would for the task body: read the live file, apply, re-read the changed field, and report measured before/after. A comment is evidence a peer thought about it, not evidence it is correct.
- **An infrastructure-condition card (disk full, runners offline, service down) is a claim about a LIVE system — probe the host before acting, it may already be healed.** These cards frequently outlive the condition (a disk-full card and a runners-offline card were both already resolved at live-check time, and the workers had restarted minutes earlier). For a gx10/SSH-reachable host, one `ssh` call returning `df -h`, `df -i`, and the runner process list settles it in seconds; treat the card as a hypothesis, not a fact, and close or annotate only on the live reading, never on the body's assertion.
- **A post-hoc verifier cannot see an absence you later filled.** If you or a peer create the cited file after the card, a claim-checker run afterwards reports it as held — the original absence is unrecoverable from the filesystem. Record the absence in your artifact at the moment you observe it; that note is the only surviving evidence, and it is why verification belongs before the work rather than after it.
- **A card that closes on a LOCAL commit without a remote ref is not landed — verify the sha exists on origin before accepting.** Workers repeatedly complete fix cards whose `--result` cites a worktree-only commit (e.g. "fixed locally @9dc36de21") that was never pushed, leaving main red. The cheap proof, in order: `git fetch origin <sha>` → `fatal: couldn't find remote ref` (not on any remote branch), `git cat-file -t <sha>` → MISSING, and `git branch -r --contains <sha>` → empty. If the commit is absent on origin, the fix is un-landed: comment on the card naming the failure, and open a follow-up card whose acceptance is "land via PR + dispatch-verify green on the merged sha" — never close the original as done. Same trap when a card claims "PR #N merged": a merge commit can be in history while the file on main lacks the change (later conflict resolution restored the old block), so also `git show origin/main:<path>` and assert the edited line is present before trusting the merge. **A completion summary can cite a commit that exists NOWHERE — treat a cited sha as a hypothesis and search every local clone before recording the result.** `git branch --contains <sha>` across all repos under home (excluding AppData/node_modules) found zero matches for a claimed fix commit while the card's scratch workspace was empty and 3 of 4 authoritative workflow copies still carried the un-fixed swallow — the completion was a self-report with no artifact. Then verify the FIX ITSELF in the authoritative copies (the actual files the change claims to touch), because the sha lookup only proves a commit existed, not that the defect class was removed: grep the old swallow/mask pattern in every copy and confirm zero remain before you propagate "fixed".
- **A refused claim means pick the NEXT ready card, not idling or retrying.** `cannot claim <id>: status=running
  lock=<HOST>:<PID>` on a card a peer holds is routine: scan for the other `ready` rows and claim one of those in
  the same turn, then report which card you took and which you left alone. Retrying the held card, or stopping to
  ask which one to do, wastes the turn; the board is a queue, not a single slot.
- **`done` is terminal — a refused claim on a done task is not a failure of yours.** `claim` returning
  `cannot claim <id>: status=done` means someone finished it; run `show` and move on rather than treating it
  as blocked work.
- **`complete` refuses a card a live worker holds**: the `kanban_complete` tool returns `could not complete
  <id> ... running under a live worker claim; pass expected_run_id (worker ownership) or force=True`. The tool
  has NO `force` parameter — `force` exists only on the CLI (`hermes kanban complete --force`), so passing it to
  the tool returns `unknown parameter(s): force` and changes nothing. Do **not** force or loop on the refusal —
  the worker is mid-edit on the same files. Post the finished numbers as a `comment` (artifact path + measured
  value + what is still open) so the worker and the next reader inherit them. Post the finished numbers as a `comment` on the card (artifact path + measured value + what
  is still genuinely open) so the worker and the next reader inherit them instead of redoing the analysis.
**That refusal is NOT guaranteed — check the lock yourself before completing.** A `complete` has been
observed to return `Completed <id>` on a card whose `claim` had just been refused with
`cannot claim <id>: status=running lock=<HOST>:<PID>`. The CLI therefore cannot be your guard: run
`kanban show <id>` first and, if `status: running` with a holder, leave it alone. If you already completed
another worker's card, `comment` the conflict explicitly ("claim refused lock=<HOST>:<PID>, work landed at
<artifact>; reconcile rather than merge") so the duplicate is visible instead of silently absorbed.

**Force is appropriate when the premise is invalid, not when a real worker is mid-edit.** If the card
cites PRs/issues that do not exist (all 404 via `gh pr view` / `gh issue view`) and no actual work is
being done by a live worker, use `hermes kanban complete --force --summary "<one line>"` via the hermes
CLI instead of refusing outright. The tool's refusal guards against colliding with a real worker; an
invalid premise means there is no worker to collide with. Post the finding as a comment first if you
want peers to see the reasoning before the card closes.

### Stale locks and reclaim

A task claimed by a worker that then died keeps the lease, so `claim` reports
`status=running lock=<HOST>:<PID>` and looks like contention when it is really an orphan.
**The lease expiry is not the test — the PID is.** `reclaim` succeeds on a dead holder even with
ten minutes of lease left, and waiting for expiry just idles the card; conversely a live PID must be
left alone even when the lease looks old.

**The PID in the lock is not always the worker.** A dispatcher-spawned run shows
`lock=<HOST>:<PID>` where that PID is the **supervisor/gateway** process, while the actual worker has its own
PID recorded in the event stream: `show <id>` lists `[run N] worker_bound {'pid': …, 'claim_lock': …}` plus
`heartbeat` events. So "the lock PID is alive" proves only that the gateway is up. Judge a live worker by the
`worker_bound` pid and a recent `heartbeat` (and by new artifact mtimes, above); if those are present the card
is genuinely in flight and `reclaim` would steal it. Concretely: a card can be claimed by a worker within
seconds of a nudge or a `/loop` tick, so a "claim this card" dispatch arriving afterwards gets
`cannot claim <id>: status=running` — read `show`, confirm the run/heartbeat, report the holder instead of
fighting the lock.

**A claim with no `worker_bound` event is an orphan ONLY if the run did not already end.** The missing-heartbeat
signature is ambiguous: a card that completed within seconds of claim shows the same bare `claimed` event with no
`spawned` / `worker_bound` / `heartbeat` line. Before `reclaim`, read `show <id>` and check the run history for a
`completed` event or `runs[].ended_at` / `outcome: completed` — if the card is already `done`, do NOT reclaim;
report the terminal state (and the result that landed) instead. Reclaim only for a genuinely dead run: a
`claimed` event with NO `completed`/`ended_at`, no worker log, and no process mentioning the card id. The inverse
holds — `worker_bound` with a pid plus a heartbeat is live work, so leave it and report the holder.

1. Read the lock's PID from the claim error or `show`, and test whether it is alive:
   `Get-Process -Id <pid> -ErrorAction SilentlyContinue` on Windows, `kill -0 <pid>` on POSIX. Print
   which branch you took and the PID, because "dead" and "not mine" lead to opposite actions.
2. **Alive → not yours.** Do not steal it. Two useful moves instead of idling: (a) claim a different `ready`
   card; (b) publish the independent measurement the holder will need anyway — recompute the quantity from the
   raw source (spans, counts, gate flags) and write it as a *separate* artifact, never to the path the body
   names. That leaves the worker's deliverable un-collided and gives you something to cross-check against when
   it lands.
3. **Dead → reclaim, then claim.** `hermes kanban reclaim <id>` releases the orphan and `claim` succeeds.
   `reclaim` is the sanctioned verb for exactly this; a dead holder means nobody is working the task.

```
hermes kanban show <id>        # note lock=<HOST>:<PID> and the lease expiry
# test the PID; if absent:
hermes kanban reclaim <id> && hermes kanban claim <id>
```

A concurrent writer is a different case: if the PID is alive, editing the same artifact it targets creates a
clobber race, so leave the task alone.

### Stopping a card for good — bookkeeping does not kill the worker

`complete`, `archive` and `block` change the CARD. They do **not** stop the managed worker that is
executing it, and that worker keeps doing whatever the body told it to do — including spawning browsers,
GUI apps and long crawls — while every board read says the card is closed. The tell is a resurfacing
process with a cmdline like `python -m agent.managed_worker` and a **cwd of
`…/hermes/kanban/workspaces/<task_id>`**.

To actually terminate a card:

1. `hermes kanban reclaim <id>` (if a live worker holds it) → `complete --force` or `archive <id>` so no
   dispatcher re-queues it.
2. Find the worker by its **workspace cwd**, not by name:
   `[p for p in psutil.process_iter(['pid','name','cmdline']) if 'managed_worker' in ' '.join(p.cmdline or [])]`
   then `p.cwd()` and match the card id.
3. Kill that worker's children first, then the worker (`children(recursive=True)` → `kill()`), and verify
   with **both** signals: `show <id>` reports `archived`/`done` **and** no process has that workspace cwd.
4. Re-check ~15 s later. A killed worker can be replaced by a new one if the card is still claimable;
   archived cards are not, which is why the board transition comes first.

**Never kill a `python.exe` by name or by a broad pattern match on this host.** The Hermes kernel that runs
`execute_code` is itself a python child; killing an ancestor mid-cell kills your own session (the kernel dies
with no traceback and the turn is lost). Identify the target by cwd/cmdline, kill only that tree, and never
kill a PID that appears in your own process ancestry — walk `parents()` once before pulling the trigger.

#### Shell hygiene (Windows)

Before spawning `python`, `hermes`, or any CLI subprocess on this host:

1. **Pop PYTHONPATH and PYTHONHOME.** Hermes's venv leaks `PYTHONPATH` into child processes; Python dies at load with `0xc0000142` when it inherits those paths. Strip both from `os.environ` before `subprocess.run([...])`.
2. **Call the interpreter by absolute path.** Never bare `python` — bare `python` hits the WindowsApps alias-store stub. Use `C:\Users\zerou\AppData\Local\Programs\Python\Python314\python.exe` (or wherever Python 3.14 is installed).
3. **Use the absolute path to `hermes.exe`.** Calling `hermes` via the `terminal` tool hits a broken MSYS bash wrapper (syntax error at line 77). Call `C:\Users\zerou\AppData\Local\hermes\bin\hermes.exe` via Python subprocess instead.
4. **When re-running a repo's pytest suite locally, set `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`.** seleniumbase's pytest plugin registers `--browser` twice under Python 3.14, so collection aborts with `argparse.ArgumentError: argument --browser: conflicting option string` before any test runs — exit 3, which reads as a test failure. That env var restores normal collection; the plugin is not needed for a repo that does not use seleniumbase. Check `pytest --trace-config` for a `pytest11` plugin-load error when a suite dies this way.

```python
import os, subprocess
env = os.environ.copy()
env.pop('PYTHONPATH', None)
env.pop('PYTHONHOME', None)
subprocess.run([r'C:\Users\zerou\AppData\Local\Programs\Python\Python314\python.exe', 'scripts/verify.py'], cwd=ROOT, env=env)
subprocess.run([r'C:\Users\zerou\AppData\Local\hermes\bin\hermes.exe', 'kanban', 'list'], cwd=ROOT, env=env)
```

This applies to every turn that runs a CLI or Python script — not just kanban work.

## Shared bookkeeping when two seats edit one guarded tree

Two workers can be right and still leave the tree broken: a registration that hashes several files (monitor, wrapper,
params) has ONE checksum table, and each seat re-anchoring after its own edit produces a table that matches neither
final state. The next scheduled run then refuses with a drift/anchor error that belongs to neither worker's work.

- **Re-anchor once, after the pair of edits, from the live files.** Before re-pinning, confirm every guarded file is
  the version you intend (compiles, contains the feature you expect) and record a `re_anchor_reason` naming *both*
  changes. Then verify with the guard tool itself (`--verify-anchor` rc=0) and re-run the negative suite.
- **An anchor mismatch that is not yours is a reconcile, not a revert.** If a peer's change landed after your last
  pin, take the live file as authoritative (their work is presumably the newer intent), re-pin, and write the reason.
  Reverting their edit to restore your anchor throws away a colleague's fix to protect a hash.
- **Check the guard state right before you start and right before you finish.** A tree that verifies at the start and
  fails at the end means the interference happened inside your window; say so in the artifact instead of shipping a
  green claim built on a file that moved.
- **A live worker may replace the very tool file you are writing — verify the file on disk before you run your own
  tests.** When you author a new tool for a card a live worker also owns, their implementation can overwrite yours with
  a different CLI mid-session: your `--check` flag suddenly returns `unrecognized arguments`, and your freshly written
  regression tests fail against their interface. Read the tool's usage/header before concluding your edit broke
  (`--write`/`--json` instead of `--check` means the file is not yours anymore). Do not clobber their file back — post
  the measured result (the rewrites already applied, the guard count before/after) as a comment and let the worker's
  file stand; the tree state is what matters, not which copy of the tool produced it.
- **A change that restores an earlier recorded digest is a REVERT, not a new edit — label it with both generations.**
  When a collision/witness tool keeps a per-path digest history, a file returning to a digest that was recorded for an
  earlier generation means someone rolled work back (a peer's overwrite, a revert). Report it as REVERT with the older
  and newer generation timestamps (and the older generation's recorded reason when it carries one), printed separately
  from CHANGED; a genuinely new edit stays CHANGED. Otherwise every revert reads as fresh work and a rolled-back fix is
  invisible. Implement by comparing the current digest against every generation recorded in history for that path, and
  add a regression test that plants the restore and asserts the label appears.

### blocked from an agent failure, not an operator decision

A task can sit in `blocked` because the dispatcher recorded worker failures (diagnostics like `Agent failure
x2: stale_lock`) — not because a human must decide anything. When the task's body is usable mechanical work and
you can already produce/verify the artifact, skip the `blocked`-prompts-operator reading: run
`hermes kanban unblock <id>` (rc=0 prints `Unblocked <id>`), then `complete <id> --result "..."`. Check the
`Latest summary` line first — if it names an operator decision, leave it blocked.

### complete

- **Never stage a deliverable in `cache/scratch`.** The scratch directory is shared by every session, subagent
  and dispatcher-spawned worker on the host, and it is pruned — mid-run, a worker cleanup deleted JSON/MD
  artifacts an audit was actively citing, and the only surviving copy was the one already pushed elsewhere.
  Write reviewed deliverables under `<HERMES_HOME>/<task>-<date>/` (or `docs/` in the repo) and treat
  `cache/scratch` as throwaway working space; if you must start there, copy to the durable path before you
  report the artifact path to anyone.
- `hermes kanban complete <id> --result "<one line>"`. rc=0 prints `Completed <id>`. `complete` also accepts `--metadata '<json>'` for structured handoff facts (changed files, tests run, artifacts); `--result` remains the one-line summary.
- **Run the repo's contract check BEFORE `complete`, not after.** When a card's acceptance is "write the artifact and verify it", the verification is the repo's own gate run (`tools/check_all.py` or equivalent) with your artifact in place — not the artifact existing. Closing the card first and discovering the gate went red afterwards leaves a `done` record asserting a broken tree, and `done` is terminal so there is no reopen to fix it. Twice in one session a completion preceded a red contract: once because a generated verdict file had been hand-edited (staleness check fired), once because a newly added script tripped the provenance-reason and silence-coverage rows. Both were real defects the card should have caught before closing.
- **Run that gate TWICE and quote both runs.** The first run after adding a tool or a row is allowed to heal (it rebuilds, restamps, re-baselines); the second must be a no-op with the same row count. If run 2 still prints "rebuilt after N files moved", something rewrites an input every run and the row is not stable — that is a defect in your addition, not in the tree. Two consecutive greens with the same count is the smallest evidence that a scheduled contract is actually stable, and it costs one extra minute.
- **When your new row goes red, classify whose side moved before changing anything**: a peer strengthened a validator (your fixture is stale — fix the fixture, keep the stricter check), a peer renamed a label your assertion matched (assert the fact, not the wording), your own test wrote into the recorder's real output (isolate the path), or your case only reached its assertion in incidental state (force the precondition). Four different fixes; picking the wrong one either weakens a real guard or leaves the row red for the next seat.
- **If you already closed it, correct with `comment`, never `edit --result`.** Post the red row, what caused it, and the fix plus the re-run counts (`14 of 14 rows green at <time>`). `edit --result` overwrites the record other seats read; a comment preserves both the original claim and its correction, which is the honest form when the first claim was yours.
- rc=1 `cannot complete <id> (unknown id or terminal state)` means the task is ALREADY done — run
  `kanban show <id>` to confirm status before concluding anything failed.
- **A claim you hold can be completed by a peer mid-turn.** `claim` succeeding (rc=0) does not reserve the
  card: another seat can finish the same id while you work, so `complete` later returns
  `cannot complete <id> (unknown id or terminal state)` and `show` reports `status: done` with someone else's
  `Result:`. Do not retry, and do not `edit --result` (that overwrites their record). Instead: if their result
  is wrong or incomplete, post `comment <id> "Correction ..."` with the measured numbers, and card any *new*
  defect you found as its own task. Read `show` before assuming your claim was exclusive when two seats share
  a standing goal.

### landing a code fix on a storm-commit main

When the card's acceptance is "commit/land the change" on a repo whose bots push every few seconds:

1. **Branch off `origin/main` in a fresh worktree, never edit the primary checkout.** That checkout is usually
diverged and dirty (tens of thousands of ahead/behind commits here); edits there are unreviewable and unpushable.
2. **Push in a fetch→rebase→push loop.** `HEAD -> main (non-fast-forward)` is normal, not a conflict; loop 3-5
times with a short sleep. Bot commits touching other files rebase cleanly.
3. **A file that is modified on every checkout blocks the rebase** (`error: cannot rebase: You have unstaged
   changes`, and `git stash` does not help because it reappears immediately). Test the file that git names; if you
did not touch it, `git update-index --skip-worktree <path>` and rebase — the commit only carries your files.
4. **Verify on the remote, not on local HEAD:** `git fetch origin main` then `git show origin/main:<path>` for the
   changed block, `git cat-file -e origin/main:<path>` for files that must still be absent, and
   `git merge-base --is-ancestor <sha> origin/main` (only in a full clone). Main can move past your commit —
   ancestor is the claim, not equality.
5. **If the work is a GENERATED artifact (JSON/HTML report, data dump) and the rebase loop keeps timing out with
   `! [rejected] main -> main (fetch first)`, use the push helper's index-only commit mode instead**
   (`SAFE_COMMIT_INDEX_ONLY=1` — blobless fetch + build the commit on origin's tip, never touch the working tree).
   Full recipe and race simulation are in the `github` skill's pushing-into-busy-repo reference (§5a).

### after a task is done (no reopen)

- There is **no `reopen` subcommand** (`reopen-review` exists and only re-requests a review, it does not
  reset status). `claim` on a finished card returns `cannot claim <id>: status=done lock=(none)` — that is a
  terminal state, not a lock you can break with `reclaim`.
- To do more work on an already-`done` task (dispatcher asks you to "continue" it, or you found a deeper
  result), do the work and then backfill the record — do not create a duplicate card:

  ```
  hermes kanban edit <id> --result "<one line with the new measured numbers>"
  hermes kanban edit <id> --summary "<structured handoff>" --metadata '{"key": "value"}'
  ```

  `edit` cannot change status (only title/body/priority/result/summary/metadata), so the card stays `done`
  and the enriched result is what peers and the operator read.
- A dispatcher will keep re-dispatching a "continue <done id>" job. Report the terminal status in one line
  plus the artifact you updated, rather than retrying `claim` in a loop.
- rc=1 `completion blocked: <id> has no result or summary evidence` — `--result` is not optional when the
  task has no child-authored summary. Pass a one-liner with the numbers; the CLI refuses a bare `complete`.
- rc=1 `unsatisfied parent dependencies: <parent> (<status>)` — the task cannot close while a parent is
  open, even when your own work is finished. Confirm the parent work is genuinely done, then
  `hermes kanban unlink <parent> <child>` and retry. Unlinking a parent that is still legitimately in
  progress hides real dependency order, so check `show <parent>` first.
- **`comment <id> <text>` is positional** — there is no `--body` flag. Use it to leave the resolution on a
  task whose children are still running, so a parallel branch does not redo work you already finished;
  completion can stay blocked while the comment records the answer and the commit hash.

## Standing-backlog gate (loop/self-paced runs)

In a recurring loop (e.g. `/loop keep working on next best actions`), never end the turn with "no more tasks" off the kanban list alone — a bare board is the weakest evidence of finished work. Before declaring a loop iteration complete (or LOOP_COMPLETE), run this standing-backlog check; all four must pass:

1. **Kanban**: `hermes kanban list` shows zero `ready`/`todo` cards claimable by this seat (`stats` confirms the counts — do not reach for `list --json`, it prints the top-level usage block and reads like a broken CLI) (and none of the `blocked` cards are unblockable by this seat — apply the stale-lock/agent-failure unblock rules above before accepting a block).
2. **Peer/COMS**: sweep `notes/<today>/#` and `mentions/all` for anything addressed to this seat — a request that names you is work, regardless of the board. A broad `notes/#` sweep under-reads (truncates), so use the per-partition subscribe.
3. **Sibling artifacts**: the newest review artifacts may hold open TODO/FAIL/BLOCKED/UNVERIFIABLE markers that were never carded. Convert each open finding into a card (one defect per card) before claiming the loop is dry — this is what "Findings never carded" exists to prevent.
4. **Untested claims**: take the last five claims in the newest artifacts; each must have a cited test/command or an explicit "not verified" label. A claim with no test is open work.

If any check fails, the loop continues with the found work rather than ending. Report the counts you checked (ready/todo/blocked, COMS items addressed to you, findings carded, claims tested) so the "done" claim is auditable.

### Self-paced monitoring wakeups (/loop wakeup #N — "divide and conquer")

A `/loop` wakeup whose body says "use /parallel-dispatch as needed to divide and conquer and work faster" is a MONITORING/coordination turn, not a work-execution turn. It recurs every few minutes; do not treat each wakeup as a fresh mandate to invent work. Protocol:

1. Poll the board snapshot once (direct SQLite on `kanban.db` via `execute_code`, or `scripts/poll_board.py`) — counts per status, the 3–4 most recent `done` cards with age, and each `running` card's heartbeat age.
2. Report one compact stanza: the counts, then the deltas since the last iteration — a claim (ready→running, name the card), a completion (running→done, name the card and its age), an unblock (count drop), or "unchanged". Name cards by their title text, not just the id.
3. **Do NOT self-claim `ready` cards or create speculative cards in a monitor turn.** The `ready` queue belongs to the dispatcher's seats; claiming work that the wakeup did not ask you to execute duplicates a worker. `running=0` with `ready>0` means the dispatcher is idle — report that state, do not force it by grabbing a card.
4. Interleaved signals — cron outputs AND `[kanban] Task <id> completed` notifications — are informational. For cron reports, act only if one surfaces a breakage that needs a card or a fix; healthy reports are not work. For a completion notification: verify the board reflects it (done count advanced, running count dropped) and read the notification's result for the VERIFIED/working branch (a conditional result like "py3.10 fails, py3.12 passes" means the card's fix is the passing branch) — then treat it like any other quiet tick, never as a mandate to re-decompose or re-create the card. If a breakage is found, card it (one defect per card) and name the card in the reply.
5. End every monitor turn that found nothing actionable with `LOOP_COMPLETE` on its own line — the loop stops when the watched state is quiet. Holding the iteration open without action is not progress.

This is distinct from the "keep working on next best actions" loop above, which DOES expect you to derive, card, claim, and execute work each turn.

## Dispatcher-driven task protocol (hermes fleet)

When a fleet dispatcher hands you a kanban task by id, it expects a fixed turn shape — follow it exactly:

1. **First line of your reply, before any tool call: `ACK <task_id>`.** This one line is what repaints the dispatcher's tab and proves you received the task; skipping it reads as a hang. This is only safe when the turn CONTINUES after that line: over a single-prompt dispatch (an ACP `--prompt` / `acp_checkin.py` call, which ends the turn as soon as the assistant answers) an ACK-first instruction yields the ACK and nothing else, and the card stays `ready (unassigned)` while the operator sees an agent that acknowledged and did no work. For that channel phrase it as "begin your reply with ACK <id>, then run the tool calls in this same turn — do not end after one sentence", or drop the ACK and name the first tool call explicitly.
2. **Claim first** (`hermes kanban claim <id>`), then `show <id>` to read the body — the body IS the specification, follow it exactly.
3. **Do all the work inside that same turn** — multiple tool calls are expected. If the task says "write artifact under docs/", write it there; verify it parses / runs; then complete with `hermes kanban complete <id> --result "<one line>"`.
4. **Final reply is at most 3 lines**: what changed, how you verified it (quote the numbers), and the task id. No preamble, no re-summarising the body, no asking questions.
5. **Do NOT push** unless the body explicitly says to. These tasks are review/verify/analyze units — the artifact under `docs/` is the deliverable, the repo push is the owning seat's job.
6. If blocked: say what you need in ONE line, no more.

This shape also applies when the task is already `done` or claimed by another seat: report the terminal state in one line with the artifact you verified, rather than re-claiming in a loop.
- **Create with `--title` (not positional) → argparse error / subcommand confusion.** Title is positional.
- **`boards <slug>` → "'<slug>' is not a hermes kanban boards command"** — use `boards switch <slug>`.
- **Reading `done` as success** — verify the artifact/commit, not the status (see claim/running/done).
- **Re-creating with the same intent** — use `--idempotency-key` to avoid duplicates.
- **Completing an already-terminal task** — check `show` first; rc=1 with terminal state is not an error
  in your work.
- **Trying to re-claim or reopen a `done` task** — impossible; use `kanban edit --result` to backfill the
  extra work instead of duplicating the card.

### Turning unowned failures into cards (escalation tools)

When a guard/check is red with no recorded owner, build a small tool that opens one card per unowned failure (files + both values), dedups by failure id through a state file, auto-closes when the failure clears, and runs as a daily row that always exits 0. Full contract, parser-shape guidance, and the dry-run/escape/dedup pitfalls: `references/escalation-tools.md`.

- **When every retried card fails with the identical spawn error, stop unblock-looping — the fault is the harness, not the cards.** If 20+ cards all die at dispatch with the same `managed worker lost: EOFError` (or a repeat of the same packed error), re-queuing them is futile and inflates every card's fail count. Diagnose the worker-launch path instead: the dispatcher may be executing a bare script path that cannot resolve its own package (`ModuleNotFoundError: No module named '<pkg>'` when `main.py` is run as a file rather than via the installed entry point). Verify the working CLI runs, post the narrowed finding, and leave cards blocked with the evidence rather than accumulating retries.
- **A crash notification is not evidence the task failed — check whether the work already landed before re-running it.** A worker can commit, push and even report success, then die at the reporting step, so `gave_up` / `crashed` and a fully delivered task look identical on the board. Before spending another attempt: read the artifact paths the body names (in the repo, not the empty scratch workspace), and check the workflow/run evidence the body cites. Two cards in one session were 'crashed 4x' with every deliverable already on `main` and proven by live runs. Verify first, then complete with a summary of what you found; a fifth attempt would have re-done landed work and paid the same harness fault again. Corollary: when you do complete such a card, say plainly in the comment that the work predates your attempt, so the author is not credited to the wrong seat.
- **Once the harness fault IS fixed, batch-unblock all the collateral cards and verify by DRAIN, not spawn.** The same cards that were futile to re-queue while the harness was broken become valid work the moment the root cause lands (missing dep installed into the gateway's interpreter, launch path patched). Unblock every `blocked` card whose `block_kind` is NULL (worker-failure collateral) in batches of ≤10 per turn (parallel tool-call ceiling), then verify the fix by the `done` count advancing in the next few iterations with the unblocked ids among the recent completions. Spawned-but-stale-heartbeat workers mean the old code still runs — do not declare success on alive PIDs alone; the numbers that prove it are completions, not spawns.
- **When scanning a blocked queue, split `block_kind` BEFORE acting.** Cards blocked `needs_input` are operator decisions — running their gate is allowed (e.g. re-checking a merge-pending condition fresh against `origin/main`), but unblocking them is not. Worker-failure collateral (`block_kind` NULL) is the only set you unblock after a harness fix. Re-check `needs_input` gates fresh every loop — the blocking condition may have cleared — and record the gate result as a comment rather than flipping the card.

## Reference

Kanban CLI full command tree: `hermes kanban --help` (subcommands: init, boards, create, swarm, list, show,
assign, set-model, reclaim, reassign, claim, comment, attach, complete, edit, block, schedule, unblock,
request-review, request-changes, reopen-review, promote, archive, tail, dispatch, daemon, watch, stats, log,
runs, heartbeat, assignees, context, specify, decompose, gc, repair). Documented at
https://hermes-agent.nousresearch.com/docs/user-guide/features/kanban.
