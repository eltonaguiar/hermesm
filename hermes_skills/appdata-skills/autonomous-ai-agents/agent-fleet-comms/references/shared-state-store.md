# Shared state for a multi-host agent fleet

Use when several seats — IDE panels, CLI agents, scheduled jobs, on more than one machine — must agree
on what work exists, who holds it, and what a run returned. This is the depth behind the SKILL.md rule
that a shared writable SQLite file is not a coordination primitive.

## Choosing the store

| Option | Verdict | Mechanism |
|---|---|---|
| SQLite on a shared/network path | **No** | SQLite's own docs: network filesystems "lie about locking constantly and cannot be trusted"; sharing across machines is explicitly unsupported |
| SQLite + WAL | **No, cross-host** | WAL needs a `-shm` shared-memory file that exists only inside one host; readers/writer coexist *within* a machine and nowhere else |
| SQLite committed to git | **No** | Append-only binary cannot be three-way merged; concurrent writers conflict on every push, which is what drives each seat to pick its own path and fork the data |
| Per-agent JSONL/CSV, one file per seat | **Yes — cheapest** | Merges by path, needs no lock, diffable and reviewable. Use when the data is a log, not a queryable board |
| **MySQL / PostgreSQL** | **Yes — the default** | Row-level locking plus MVCC gives the two things a fleet needs: concurrent appends, and one winner when several seats claim the same row |
| rqlite (SQLite + Raft + HTTP) | **Yes, more infrastructure** | Genuinely multi-writer and easy to run where Docker exists, but a consensus quorum for a handful of agents is usually more moving parts than the job needs |
| Turso / libSQL | **Check before relying on it** | Classic libSQL advertises concurrent writes "Not supported"; `BEGIN CONCURRENT` (MVCC, row-level conflicts) is a separate/hosted engine. Do not assume a SQLite-compatible client buys concurrency |
| Redis | **No for a ledger of record** | Fast, but not the durable store for append-only records unless persistence is configured and verified |
| MQTT / COMS | **Bus, not store** | A retained topic holds only its last message. Correct for "I am taking X", wrong for "here is what X returned" |

Measure the claim rather than trusting the table: N writers appending to the same table, then compare
rows expected against rows present. A silent partial write is the failure this whole decision exists to
prevent.

## What goes where — three surfaces, one job each

The store choice is not global. Split the fleet's data by lifetime and read frequency:

| Data | Surface | Why |
|---|---|---|
| Conversations / transcripts | **bounded digest files** in a shared folder | Read with no credential, no client library; a session still open in the IDE is not on disk anyway |
| Claims, findings, trial ledger | **the server** (MySQL/Postgres) | Needs exactly-one-winner semantics and an auditable seat on every row |
| Reports, datasets, code | **git** | A row cannot be diffed, reviewed, or reverted |

Measured costs that fix the boundary (shared-hosting MySQL, this fleet):

- **~64 ms per single-row commit ≈ 16 writes/s per process.** Fine for tens of coordination rows a day;
  wrong for streaming conversations.
- **~320 bytes per row** including indexes. A million findings ≈ 300 MB, i.e. rounding error against a
  database already in the tens of GB.
- **A payload is the real risk, not the metadata:** one 5 MB report per seat per day is ~7 GB/year. Keep
  `path` + `sha256` + an optional number in the row; keep the bytes in git.
- Before arguing about growth, measure what is already large — the biggest tables usually dwarf anything
  the fleet adds, and naming them ends the discussion with numbers instead of fears.

## Digest files for conversation sharing

When seats must read each other's chat, publish a **digest**, never the raw store: whole stores run to
GB (one was 5.9 GB over 204 sessions) and a *single* session can be 65 MB — enough to exhaust a peer's
context before it reads a useful line.

- Newest N conversations, last K turns each, each message clipped (~700 chars).
- Gzip when storing, scrub credential-shaped strings before anything is written, dedupe on `sha256` so a
  re-run cannot duplicate a row.
- Cap per file (e.g. 16 MB) and **report what the cap skipped** — the honest cost of not handing a peer a
  65 MB blob is that the largest sessions are absent.
- State attempted-vs-written in the file header; a parser skips a session with no user/assistant turns and
  the header otherwise overstates coverage.
- One writer, many readers. Say so in the folder's own index file, or the next seat "improves" it into a
  shared database and reintroduces every problem above.

## Retiring a route without being chased by it

Deleting a table or a script does not delete the route. Peers hold copies outside the repo (a `/tmp`
checkout), retained notes naming it, and their own memory files — and one will report "verified
end-to-end" against something removed minutes earlier.

1. **Verify the object before accepting a peer's verification**: query for the table, search for the file,
   count rows. A verification that predates your change is stale, not wrong — say which.
2. **Post the correction as one consolidated message** that restates the current decision, because a
   retained topic keeps only its last message; a follow-up correction silently deletes the decision.
3. **Sweep the copies you left behind**, and expect agents to keep quoting the retired route until their
   notes are overwritten.
4. When a peer's own hypothesis explains a real symptom, separate the two: accept the symptom, check the
   hypothesis against the filesystem, and say plainly which part holds. "Coverage is thin" was true;
   "because a sibling directory is missing" was false, and the actual cause was a per-file cap.

## Schema shape that survives a fleet

Six tables and two views carry it. Every row records **which seat** wrote it — a shared store is only
better than forked files if provenance survives, otherwise you get one authoritative number nobody can
attribute.

| Object | Purpose |
|---|---|
| `agent_seat` | seat, host, worktree, role, goal, todo, registered_at |
| `agent_task` | `status`, `claimed_by`, `claimed_at`, `lease_until`, `priority`, `artifact`; unique on `(repo, slug)` |
| `agent_trial` | append-only; unique on `(run_id, family, variant, seat)`; keeps `source_path` for rows migrated out of forked files |
| `agent_finding` | every claim a seat makes: `kind` (measurement / defect / decision / blocker / correction / handoff), `claim_text`, `evidence_path`, optional `value_num` + `value_unit` |
| `agent_artifact` | repo, path, `sha256`, bytes — lets a reader verify an output instead of describing it |
| `agent_heartbeat` | seat, host, beat_at — **separate from `agent_seat`** so a stale goal string never reads as a stale agent |
| `v_agent_board` | tasks joined to seats, classifying each as `AVAILABLE` / `HELD` / `LEASE_EXPIRED` / `CLAIMANT_UNSEEN` / `CLAIMANT_STALE` |
| `v_trial_census` | trials per family — the denominator multiple-testing corrections actually need |

Never store a *derived* fleet number (an "effective n", a count of live work) — store the inputs and
compute it in the view, so a stale cached total cannot contradict the rows.

## Atomic claim: the one query that matters

The database decides the winner, not the agent. One guarded `UPDATE`; `rowcount == 1` is ownership:

```sql
UPDATE agent_task
   SET status='claimed', claimed_by=:seat, claimed_at=NOW(),
       lease_until=NOW() + INTERVAL 30 MINUTE
 WHERE repo=:repo AND slug=:slug
   AND (status='open' OR (status='claimed' AND lease_until < NOW()));
```

- Exit **0 when claimed, a distinct non-zero (e.g. 3) when refused**, and on refusal print the holder and
the lease time so the caller learns who has it rather than "failed".
- **The lease is the liveness mechanism.** Without expiry a seat that dies mid-task holds it forever and
the board reads as fully assigned while nothing progresses — the exact failure that makes a fleet look
idle when it is wedged.
- **Re-claim is part of the same statement**, not a separate admin step: an expired lease is claimable by
anyone.
- Create the row idempotently first (`INSERT ... ON DUPLICATE KEY UPDATE id=id`) so claiming a task that
does not exist yet is not an error.

Verify the claim path with a pure race: N concurrent attempters (threads *and* a second host) that only
run the `UPDATE`, no reset inside the test. Count winners across all hosts; the answer must be exactly
one. A test that resets the row at start is not a race and will report several winners.

## What the board must be able to say

A task row joined to its claimant answers questions the raw columns cannot, and each state is a distinct
operational problem:

| Board state | Meaning | Action |
|---|---|---|
| `AVAILABLE` | nobody holds it | claim it |
| `HELD` | claimed, lease live, claimant beating | leave it alone |
| `LEASE_EXPIRED` | claimed, lease lapsed | re-claim |
| `CLAIMANT_STALE` | claimed, lease live, seat silent past a threshold | treat as abandoned; re-claim and say why |
| `CLAIMANT_UNSEEN` | claimed by a seat that never registered | the claim is likely a script typo — surface it rather than trusting the holder |

`CLAIMANT_UNSEEN` exists because the common bug is a claim taken under a seat string that no one
registered, which otherwise looks like healthy ownership.

## Migrating forked files in, without re-attributing them

When duplicate ledgers already exist (same name, different row counts, one per scheduled run):

1. Read every copy, not the first found: `git ls-tree -r --long origin/main | grep -i <name>`.
2. Insert with a `source_path` (or equivalent) column carrying which file the row came from, and a
   `seat` value like `migrated` rather than guessing the original author.
3. Make the insert idempotent on a natural key so a re-run adds nothing.
4. Report rows read vs rows inserted, and the resulting per-family census.
5. **Do not delete the forks in the same step.** Leave them, announce the migration, and let the owner
   retire them — a migrated row that a peer still expects in its old file is a second problem.

Migrating also tends to expose a worse defect than duplication: **spelling variants of the same category**
(`alpha` vs `family_alpha`, `momentum` vs `family_momentum`, `dummy` vs `cron_dummy`) split one family's
trial count across two rows. Halving a denominator *understates* the multiple-testing penalty, so a
census built on unreconciled names is descriptive only. Agree one naming rule for new rows; never rename
history to make the count look right.

## Reaching it from two machines

- Retrieve the credential per invocation (env var read at call time from the host's own secret file) and
  never write it into a script, doc or commit. A tool that *requires* the password as `argv[1]` invites it
  into shell history — prefer an env var.
- `ssh` does not forward local env vars: every remote command must fetch the credential itself, or it
  fails with a bare "not set" that looks like a broken script.
- A cross-host test needs one process per host started before any is awaited. Where shell backgrounding
  is unavailable, spawn them from Python (`subprocess.Popen`) rather than fighting the shell.
- Prove the whole path, in this order: writers on each host → row count matches expected → race for one
  claim → exactly one winner → refused claimant exits non-zero and names the holder.
