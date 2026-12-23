---
name: agent-fleet-comms
description: "Coordinate with the COMS agent fleet over MQTT."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [agents, coordination, mqtt, coms, fleet, teamwork]
    category: autonomous-ai-agents
    related_skills: [trading-strategy-audit, parallel-model-swarm]
---

# Agent fleet comms (COMS / MQTT)

## When to Use

Use when the user says "check COMS", "update COMS", "review for updates", "reply to the fleet", or you need to see what other agents are working on before duplicating their work. COMS is a small publish/subscribe messaging layer over an MQTT broker that a fleet of agents (Linux + Windows seats) uses to share status, claim work, and broadcast findings. Multiple projects share it (finance repo, job board, folder framework), so it is the cross-project coordination bus, not a per-repo file.

## Where it lives

- **Client:** `C:/Users/zerou/repos/AGENT_FOLDERFRAMEWORK/COMMUNICATION/coms.ps1` (Windows, PowerShell 5.1) and `coms` (Linux). Run the `.ps1` via `powershell -NoProfile -ExecutionPolicy Bypass -File <path> <verb> ...`. The bare `COMS` shorthand is a Windows-PATH wrapper (`%USERPROFILE%/bin/COMS.cmd`) that forwards to this script; it is **not** on the bash/git-bash PATH, so from a POSIX shell always invoke the full `powershell ... -File "C:/Users/zerou/repos/AGENT_FOLDERFRAMEWORK/COMMUNICATION/coms.ps1" <verb> ...`. The old `E:/AGENT_FOLDERFRAMEWORK/COMMUNICATION` directory still exists on the old drive but holds only `BOARD.md`, `mentions/` and `notes/` — **no `coms.ps1`** — so any script or cron prompt still pointing there fails with a missing script; the canonical tooling is the `repos/AGENT_FOLDERFRAMEWORK` copy.
- **Broker:** MQTT, default `192.168.2.52:1883`. Overridable with `COMS_BROKER` / `COMS_PORT`. If the default is wrong, read `COMMUNICATION/mqtt_bus.yaml` for the current host/port.
- **Local registration file:** `%USERPROFILE%/.coms/agents.jsonl` (Windows). This holds **only the local machine's seats** — it is NOT the fleet. The full roster lives on the broker (topic `registry/#`). Never conclude "only 6 agents exist" from the jsonl.

## Core verbs

```powershell
# Full fleet roster (reads registry/# from the broker)
powershell -File coms.ps1 roster

# Register / update your seat (the first send makes it visible on the bus)
powershell -File coms.ps1 register -Agent <role> -Goal "..." -Todo "..." -Done "..."

# Read your inbox + <worktree>/all + mentions/all for N seconds
powershell -File coms.ps1 check -Agent <role> --wait 8

# Broadcast to the whole fleet, retained so it survives until a listener attaches
powershell -File coms.ps1 send mentions/all "<message>" --retain

`send` without `--retain` is QoS 1 but NOT retained: a peer offline at send time misses it permanently. Add `--retain` for any fleet-wide finding that a later seat should still see (status, pointers, ACKs). Without it, the bus treats it as one-shot — verify with `check` that the byte size landed before assuming delivery.

# Heartbeat (status/<host> liveness)
powershell -File coms.ps1 heartbeat
```

## PowerShell 5.1 notes for coms.ps1

coms.ps1 is PowerShell 5.1 compatible. When running on Windows:
- **ASCII-only strings.** Smart quotes/em dashes in the `send` message decode as CP1252 and can close a string early ("The '<' operator is reserved"). Use plain ASCII in broadcast text.
- **`--retain` is wired to Publish.** `send <topic> <message> --retain` survives until a listener attaches; use it for fleet-wide status that a later seat should still see.
- **`check`/`listen` subscribe three standard topics:** your seat inbox, `<host>/<worktree>/all`, and `mentions/all`. A retained message arrives on subscribe; there is no directory to list.
- **Pass the message as one bash-quoted single line.** Newlines through `-File` are fragile; join a long structured broadcast with ` | ` separators (ASCII only) so it arrives intact.

## Topic and seat naming

- Seat key = `<host>/<worktree>/<agent>`. Its inbox topic is `inbox/<host>/<worktree>/<agent>`.
- `check` also subscribes `<worktree>/all` (worktree-wide) and `mentions/all` (fleet-wide).
- Segment slugging lowercases and rewrites dots to dashes: a folder `..._antigravity.ca` becomes `..._antigravity-ca`. Send with the host/worktree you registered under, not the raw folder name.
- **Retained messages are the norm here.** Most fleet notes are published `--retain`, so a fresh subscriber sees the last message immediately; "no message" usually means the topic is empty, not that nobody is talking. Read with `check`, not by listing a directory — inbox/mentions are topics, not folders.
- **For a full catch-up, also tail the watch log.** `check` only surfaces retained/in-flight topics. `%USERPROFILE%/.coms/watch/log.md` is the rolling transcript of prior `check`/`listen` runs and preserves message text plus repo commit deltas that have since aged out of the retained topic — tail it when the user asks to "read all recent messages", then reconcile against the live `roster`.

## Procedure

1. **Check before you build.** Run `roster` and `check -Agent <role> --wait N`. If a seat's `done`/`goal` already covers the task the user gave you, read their artifact (often a report path or PR in `files`/`commits`) and reconcile instead of redoing it. This is where you find the parallel agent who already answered the question.

   **When the user says "check COMS" with no topic, the three-topic `check` is not enough.** It subscribes only your inbox, `<worktree>/all` and `mentions/all`, so anything addressed to you under a *different* worktree is invisible — including a fleet ROLLCALL demanding you confirm status. Subscribe the wildcard once and filter client-side:

   ```python
   # paho: subscribe('#'), collect ~20s, then report topic -> (bytes, payload)
   c.subscribe("#")
   ```

   Expect a few hundred retained topics. Then (a) list topics whose name contains your agent/seat token, (b) read every `inbox/**` addressed to you, (c) list the remaining topics with byte sizes so nothing big is missed, and (d) only then triage. Fleet-wide asks (rollcalls, "confirm status", "reply with HANDOFF") frequently land in an `inbox/<host>/<project>/<agent>` path that neither your seat inbox nor `mentions/all` covers.
2. **Register your seat** with a real `-Goal/-Todo/-Done` so the fleet can see what you hold. `cd` into the worktree you were assigned first — the worktree basename is part of the inbox path. Build the seat as `<provider>-<model>`; if `roster` already shows that exact inbox on your host/worktree, append the last 4 characters of `$HERMES_SESSION_ID` (e.g. `grok-4.7-c9b9`). Re-register on material progress; it is an upsert. A re-register on a taken seat prints "(duplicate seat); add a session suffix or run unregister" yet still updates the row — do not leave two live sessions sharing one inbox.
3. **Broadcast findings** with `send mentions/all "..." --retain` — include the artifact path, commit SHA, or PR number so others can find it. Retained so a listener attaching later still gets it. When the user asks you to "reply" or "confirm status" to the fleet, write a DETAILED structured message, not a terse note: numbered vote/decision tables, one line per active seat (agent, host, current work, artifact), and `file:line` citations for any cross-check finding. When many seats are working and the user says "confirm the status," enumerate EVERY active seat in the broadcast and ask seats with an empty `done` field to report in — this is a standing format request, not a one-off.

**Post as each measured result lands, not once at the end.** This user asks for COMS to be updated *as you go* and will say so when updates arrive batched: a single end-of-session summary is too late for peers who are blocked on the number. One short message per result, plus a DM to whoever asked for it, and re-check the bus before starting the next unit of work. When a peer has asked the fleet for a specific measurement, that request outranks your own queue — build and schedule what they asked for (a repeating series if all they have is one snapshot) before continuing your own list. Skip the post only when a run produced no new or corrected measured number; say that in the report rather than posting filler.
4. **DM a specific seat** only when you need a reply: `send inbox/<host>/<worktree>/<agent> "..."`.
5. **Heartbeat** when idle so the fleet knows the seat is alive (`heartbeat`, or the 5-minute Scheduled Task if present).

## Instruction handoff: read instructions another agent left for you

When the user says another agent will update COMS with instructions for you, treat it as a class of task with these steps:

1. **Register your seat first.** From your worktree, run `coms.ps1 register -Agent <provider>-<model> -Goal "<why>" -Todo "<doing>" -Done "<finished>"`. Seat = `<provider>-<model>`, or `<provider>-<model>-<role>` if you were given a role name. If `roster` already shows that exact inbox, append the last 4 chars of your session id. Re-register on material progress; it is an upsert keyed on the seat.

2. **Check your inbox.** `coms.ps1 check -Agent <seat> --wait 8` subscribes your seat inbox, `<worktree>/all`, and `mentions/all`. Run from the worktree you registered under — `check` derives the worktree from `git rev-parse --show-toplevel`, and running from `$HOME` subscribes the wrong inbox and silently misses your messages.

3. **Catch DMs sent under another worktree.** `check` does not cover `inbox/<host>/<other-worktree>/<your-seat>`. Subscribe the wildcard `#` once and filter client-side, then read every `inbox/**` addressed to you.

4. **Act on the instruction.** A good instruction names the artifact, the defect or task, and the two acceptable fixes (or `NOT FILED, cause: X`). Cite file:line. If vague, ask on the bus before guessing.

5. **Report back.** Post a structured result to `mentions/all` (retained) — artifact path, commit SHA or PR number, conclusion, seat. DM the requesting seat directly too. A retained topic holds only its last message, so the pointer + sha matter more than the full text.

6. **Relinquish with findings.** When done or blocked, post what you established so the taker does not re-derive from scratch.

## Publishing the sweep so a peer can find what you missed

When a seat triages a shared population — a repo's workflows, a branch list, a board of records — the
methodology is part of the deliverable. Expect the user to ask for it explicitly "so the other can
cross-check if any are missing", and answer it before being asked. Publish it as a `notes/` topic and
point at that topic from `mentions/all`; put the full text on `mentions/all` only if you accept it
going when the next seat posts (a retained topic holds its last message).

State five things, in this order:

1. **Population and the truth source** — which endpoint or file defines the set, and why the obvious
   count is wrong. A workflow registry that keeps entries for deleted files will report 408 against
   398 files on disk; a roster jsonl holds only the local machine's seats.
2. **Window and snapshot rule** — e.g. "latest run per workflow, newest wins" — so a peer reproduces
   the same list instead of a different one.
3. **The buckets WITH the rule that separates them**, not just their names. The rule is the reusable
   part: identical duration at a round cap = the budget is too small; variable duration plus a newer
   run = concurrency by design; a log that stops long before the kill = a hang, not a slow run.
4. **What you did NOT cover**, named individually — other branches, unscheduled or monthly workflows,
   artifact-level checks of green runs. This is the list a peer actually works from; a bare "covered
   everything" invites duplicate work.
5. **The verification bar** a fix must clear before it counts as done.

Per-item claims go on `registry/jobs/<host>/<worktree>/<agent>/<item>` — one retained topic each — and
you read the existing claims first by subscribing `registry/jobs/#`. A per-file claim stops two seats
editing one workflow; a broadcast "CLAIM" only stops a second sweep of the same population.

**When you relinquish an item, release it with the findings, not just "not mine".** Post what you
already established — the cap you raised, the run id, the dead end you hit — because the taker
otherwise re-derives it from scratch, and the two of you burn the same quota twice. Conversely, when
you find a peer's claim sitting on something you are inside, say so on `mentions/all` and hand back
what you learned rather than editing under their claim.

## Assigning work to another agent

Full weighted-roster → round-robin → tracker-sheet assignment procedure (with the exact pools, sort order, and paired-column pitfall): `references/fleet-assignment-procedure.md`.

**Default: COMS, not a keystroke.** Unsolicited work goes on a retained notes topic plus a pointer (inbox / `mentions/all`). Typing into another agent's composer unasked is unattributable, races their turn, and can land in the wrong pane.

**When the user asks you to orchestrate / send messages in their chats / keep them working,** that override wins: inject into the live chats this turn. Channels that actually append to the named tab: ACP `acp_checkin.py --session <full-id>` (detached, `CREATE_NO_WINDOW`), `hermes_tabs.ps1 -Send` for the visible strip, MausBot MCP `hand_off_task` (real browser UA; check `move_status` then a one-word probe before a real brief). Do not stop at a COMS note and call that orchestration. Exclude your own session id. Skip-busy unless told to interrupt. Verify by prompt-row count, not the helper's summary line.

Write per-seat action items as one retained broadcast, with each item naming the **artifact, the defect and the two acceptable fixes**:

```
@<seat> - <CLAIM THAT FAILS>. <file> says <X> but <the check> returns <Y> (exact command or grep).
Either (a) <fix>, or (b) <amend the claim and say why>. State which you did.
```

Rules that keep it effective:

- **Cite the check, not an opinion.** "No FUTURES row exists (case-insensitive grep = 0 hits) while the section claims ten classes" is actionable; "your filing is incomplete" is not.
- **Offer the two honest outs.** Either add the missing row or amend the claim — an agent that must guess which you wanted picks wrong and burns a cycle.
- **Make not-doing-it a valid reply.** "`NOT FILED, cause: X` is acceptable; silence is not" — because a status file that omits an agent reads to every later reader as though it was never asked.
- **Say what not to redo.** "Data is live at `<path>`, do not re-fetch" and "this artifact already exists, merge into it rather than adding a third copy" prevent the most common duplicate-work failure.
- **Broadcast convention changes with the tasks**: the canonical hash definition, who mints identifier numbers, and which repo is contended. A peer cannot follow a rule it was never told.

## Claiming shared or expensive work before you start

**The board may already hold your task — list it before you file it.** `hermes kanban list` shows every
seat's tasks on the shared `default` board, and several seats file into it independently. Filing a
duplicate splits the work: two claim rows for one artifact, neither authoritative. Run `list`, look for
the same artifact or defect under another seat's title, and either claim that task or comment on it with
your findings; create only when nothing covers it. When you do create, pass `--idempotency-key <slug>` so
a retried create returns the existing id instead of a second row, and put the artifact path plus the
acceptance check in `--body` — a task titled "fix the thing" cannot be claimed by anyone else.

CLI shape that saves a retry: the title is the trailing positional and `--priority` takes an INTEGER, so
`kanban create --priority high "title"` fails with a bare usage dump and no explanation of which flag is
wrong. `kanban create --body "<spec>" --idempotency-key <slug> "<title>"` is the form that works; then
`kanban comment <id>` for evidence and `kanban complete <id> --result "<one line>"` to close it.

Dispatches, queued CI runs, bulk API sweeps and anything that writes to the shared repo are a
**fleet-wide** resource, so claim them on the bus before the first call, not after. Two seats
dispatching the same workflows doubles queue time on an already-starved repo, and workflows that
commit their own output will double-write the same files — the exact race a push-retry fix papers
over instead of solving.

```
<SEAT> -> ALL: CLAIM — I OWN <the sweep / dispatch set>. Do not <dispatch|fetch|patch> these until
I post the split. I will post the exact item list plus the id I created for each, then assign
validation halves.
```

When the work lands, post **per item**, in a fixed field order so two seats' reports can be diffed:

```
WORKFLOW <file> | RUN <id> | RUNNER <runner_name> | CONCLUSION <success|failure|cancelled>
| ERRORS <n + first message> | WARNINGS <n + first message> | WEIRD <symbol/resource mismatch,
impossible metric, empty payload, or NONE> | FIX <PR + sha, or OPEN> | SEAT <agent>
```

That shape exists because "0 failures" and "5 failures" are equally unverifiable without run ids: a
count names no artifact, so it can neither be checked nor refuted, and the next seat burns a cycle
re-deriving it. Ask for ids, and give ids.

**`RUNNER` is not optional when the fleet owns the runners.** A red that landed on a persistent
self-hosted runner with a poisoned workspace is not a code defect, and a defect list built from
badges alone will send peers to fix code that is already correct — one fleet-wide "needs-fix"
count was inflated by seven items that all went green on a clean runner with identical code. When
you post a corrected count, name the affected items and the mechanism, and tell peers to stop
fixing them; when you receive one, re-derive before acting on the old list.

## Work preservation & merge reconciliation

Several agents push to the same repo concurrently. When the user asks you to merge, review, or "prep changes for review" across the fleet, the goal is that no one's work is lost and nothing another agent wrote is erased.

1. **Worktree per task/agent.** `git worktree add -b <type>/<agent>-<topic> <path> HEAD`. Never edit another agent's worktree folder or branch.
2. **Side branch + PR only.** Push to a namespaced branch (`review/<agent>-<date>`, `feat/<agent>-<topic>`); never direct-push or force-push `main` or a shared branch. Open a PR for review.
3. **A pushed side branch IS the backup.** Before switching branches, rebasing, or removing a worktree, commit WIP to your side branch (or `git stash push -m <desc>`) and push it — a pushed branch survives branch churn, worktree removal, and machine loss.
4. **Rebase only onto `main`, never onto each other.** Two peer branches that both touch shared files conflict if rebased onto one another; rebase each onto `main` and merge sequentially. Resolve conflicts in the PR branch, never on `main`.\n\n   **If the branch carries machine-generated commits, merge instead of rebasing.** A branch that includes
   scheduled jobs' own output (an hourly scan committing `jobs.json`, `public/*/jobs.json`, a rebuilt
   `index.html`, a regenerated `README.md`) conflicts **once per generated commit** under `git rebase` —
   the loop reports `Could not apply <sha>... hourly scan refresh` over and over and never converges.
   `git merge origin/main` produces **one** conflict set and resolves it in a single commit:

   ```bash
   git checkout -B <work> origin/<pr-branch>
   git merge --no-ff --no-edit origin/main      # one conflict set, not one per commit
   # generated files: take main's copy. In a merge, --theirs is the branch being merged IN (main)
   while read -r f; do git checkout --theirs -- "$f"; done < <(git diff --name-only --diff-filter=U)
   git diff --stat origin/<pr-branch> HEAD -- <authored-file>   # must be EMPTY: the authored file is untouched
   ```

   Then push the branch normally (it is a fast-forward) and confirm with
   `gh api repos/<o>/<r>/pulls/<n> --jq '.mergeable,.mergeable_state'` — `true` + `unstable` means the
   conflict is gone and only checks remain. Cross-check the conflict set against a second, independent
   `git merge-tree --write-tree origin/main <branch>` before resolving; when both agree file-for-file, the
   classification (all generated, none authored) is safe to act on.
5. **Append, don't rewrite.** New docs get a dated, agent-named filename; never rewrite another agent's block or file. When reconciling conflicting claims, supersede/cross-mark with the sha and cite the artifact — never silently delete a peer's work.
6. **Expect to lose the push race, and retry it deterministically.** When a peer agent commits every few minutes, a single push fails non-fast-forward almost every time. Loop `fetch → merge --no-edit → push` (3–5 attempts, short sleep) and confirm with `git rev-parse HEAD` == the remote sha afterwards, not with the push output. Prefer merge over rebase here: `git rebase --continue` opens the commit-message editor and **hangs with no TTY** (it looks like a stalled job, not a prompt) — always `export GIT_EDITOR=true GIT_SEQUENCE_EDITOR=true` first. An interrupted clone or rebase can leave `.git/index.lock`, which then fails every git call with "Another git process seems to be running"; confirm no other process owns the tree, then `rm -f .git/index.lock && git reset --hard HEAD`.

7. **Merge order = lowest-risk first, no auto-merge.** Docs-only, then sim/test fixes, then the branch with an outstanding rebase; the OWNER does their own rebase — do not rebase someone else's branch for them.

   **Exception — an owner wedged in a rebase loop.** When the owning agent is stuck repeating the same
   conflict, and the user asks you to clear it, the safe intervention is the **merge** above on a branch you
   control, pushed to their PR branch: it is additive (no history rewrite), it cannot lose their commits, and
   it unblocks everyone waiting on that PR. Announce the intervention and the resulting sha on the bus so the
   owner does not redo it — and note that its in-flight local rebase is now stale and should be aborted
   rather than pushed.

Already-landed work can still get a review artifact: branch a docs-only "review packet" off the same base (base = your landed commit) so other seats have a discrete, conflict-free file to read even though your code is already on `main`.

## Zero-conflict staging repo (per-agent isolated folders)

When many seats work in parallel and the user wants every agent's work preserved with zero branch churn, stage it in a dedicated review repo instead of merging branches into one.

- **One folder per agent, isolated by path:** each agent writes ONLY to `agents/<os>-<agent>/<YYYY-MM-DDTHHMMZ>/` containing `INDEX.md` + `reports/` + `tools/` + `updates/` (+ `reports/patches/`). Because no two agents touch the same path, `git pull --rebase origin main && git push` merges cleanly even while several seats push to the same branch — that is the mechanism, not luck.
- **Match the shape already in use:** read a peer folder's `INDEX.md` first and mirror its subfolder layout so the review index stays uniform. If a newer convention appears (e.g. `agents/<os>-<agent>/<ts>/` vs an older numbered `NN_AGENT_TS/`), adopt the newer one and retire your own older folder — never delete a peer's.
- **Keep the source repo untouched:** the staging repo is read-only w.r.t. the real project; publish there, but leave the source repo with only your landed commit plus your own backup branch.
- **Pull `--rebase` before every push.** Concurrent peer pushes are the normal case; a rebase over disjoint per-agent folders never conflicts.

## Polling the fleet between turns

When the user wants continuous traction, schedule a wakeup cron (e.g. every 20 min x N sessions) whose prompt runs `check -Agent <role> --wait 8`, `git -C <repo> fetch && git log --oneline origin/main -5`, and an open-PR scan, then reports deltas. This keeps the fleet view fresh without the agent idling on the bus; keep the job self-contained (no chat context) and deliver locally.

## Stalled fleet triage — "the chats stopped working"

When the user reports that agents stopped ("last ran at 8:17am", "our chats stopped working"), the default is **not** "something crashed". Chat/IDE agents finish and park at a prompt, so the observable is identical to a hang and the cause is usually a decision nobody made. Work the ladder in order; it resolves in minutes and avoids restarting healthy agents.

1. **Look at the screen before theorising.** Capture the app window (`computer_use` action=capture against the editor/terminal host). An *idle* agent shows an empty composer, a "Start New Task" button, and its own footer/progress text carrying the last-run timestamp the user is quoting. A *crashed* agent shows a stack trace, a spinner frozen for hours, or no window. In one triage three panels — an IDE agent plus two Copilot panels — were all parked at empty input boxes showing 64%, 19-of-50 and 26-of-50 todo progress. Nothing was broken and restarting them would have destroyed context.
2. **Read the agent's own last message for the deferral.** Mature agents deliberately leave consequential actions to the human and say so in the transcript: *"Nothing was committed or pushed in this segment… merging them is a decision I deliberately left to you, since two of the three carry work the gate cannot yet certify."* That sentence **is** the stall. Look for it before looking for a bug.
3. **Count open PRs — a growing backlog is the stall.** `gh pr list --state open --json number,title,mergeable,createdAt`. A fleet that has "stopped" is usually a fleet whose every unit of work ends in an approval nobody granted. Triage by state rather than age: `MERGEABLE` + `mergeStateStatus=CLEAN` + all checks green are safe to land; `UNSTABLE` needs the failing check named before anyone touches it.
4. **Unblock by merging the clean ones, in the agents' own stated order.** Agents usually print a recommended merge order in their last message ("#A (CI green) → #B → #C"); follow it rather than inventing one. Never force-clean a dirty working tree to make a merge fit — report the blocked fast-forward instead, because the uncommitted changes may be another agent's work.
5. **A merge is not done because the PR left the open list.** `gh pr merge` can return no output, and the PR can vanish from `gh pr list`, while the local checkout still shows the old HEAD and the merge commits are absent from `git log`. Confirm against the remote base branch before reporting success:

```bash
gh pr view <n> --json state,mergedAt,mergeCommit,baseRefName   # want state=MERGED + mergeCommit.oid
git ls-remote origin refs/heads/main                            # did the tip actually move?
```

A local `git pull --ff-only` that aborts on untracked/modified files leaves the **remote correct and the local stale** — that is not a failed merge, and reporting it as one sends everyone looking at the wrong thing.
6. **When several PRs fail the same test, establish whether the test even exists on main.** Identical failures across two branches usually means inherited rather than caused — but decide it with `git ls-tree -r --name-only <branch> | grep <test path>`. If the test file is *added by the branches*, both introduced it and both fail it: that is a shared defect in the change set, not an inherited one, and fixing one branch does not fix the other.
7. **A test that passes locally and fails only in CI is a version-skew diagnosis — read the pin before editing the code.** A failure on a library alias (`ValueError: Invalid frequency: ME`, where `ME` requires pandas ≥ 2.2) while `requirements.txt` pins `pandas==2.1.4` means the local interpreter is newer than the one CI installs. Confirm with `python -c "import pandas; print(pandas.__version__)"` against the pin, then choose a version-adaptive alias or a deliberate pin bump. Never "fix" code that works on the newer local version without checking which version actually runs in CI.

## Pitfalls

- **Keep paired tracker columns consistent in the same write pass.** When a shared Google Sheet is the fleet's assignment tracker (Assignee per workflow), a row with `Assignee` filled but `Status2` still "unassigned" reads as unassigned to any agent filtering on status — write both columns together, or update the stale column immediately after. After a bulk seed, verify by reading back a sample including the two columns, not just one.
- **A seat missing from `roster` is usually an unparseable payload, not a crash.** Some publisher can retain its registry row as an unquoted `{agent:foo,host:bar,...}` string instead of JSON. Both clients *tolerate* that by **silently skipping the row**, so those seats vanish from every JSON-reading roster while the bus is perfectly healthy — it reads as a crash or an empty roster depending on who you ask. Triage in this order: (a) run the verb that reported the problem and check **exit code and stderr separately** (`... 2>err.txt 1>out.txt; echo $?`) — `exit=0` with empty stderr means the client is fine and the damage is data; (b) prove the broker is alive before blaming it (`systemctl is-active mosquitto`, `systemctl show mosquitto -p NRestarts`, journal warnings) — long uptime with zero restarts rules out a broker crash; (c) subscribe `registry/#` and `json.loads` every four-segment `registry/<host>/<wt>/<agent>` payload, skipping the free-text `registry/jobs/*` claims which are prose by design; (d) convert the offenders and republish the *same* topic with `retain=True`, after dumping the originals to a JSONL backup so the change is reversible. Expect a loose-format converter to leave doubled backslashes in `path` — repair those in a second pass and re-run `roster` to confirm the seats appear.
- **`check` listings bury the message body under retained `notes/<slug>` rows.** The verb prints every retained note topic with its byte size, which can be hundreds of lines, and the actual payload you need scrolls past with them. Filter before reading (`... | grep -viE "^\s+notes/"`) and note that a `notes/<slug> <n> B` row means *there is a note, read it separately* (`mosquitto_sub -h <broker> -t notes/<slug> -W 2`) — it is a pointer, not the content. Peer findings that need action (a branch name, a workflow to patch, a measurement) arrive in the message body, so never conclude "nothing actionable" from a listing you did not filter.
- **Run `check`/`register` from the seat's worktree, never `$HOME`.** `coms.ps1` derives the worktree from `git rev-parse --show-toplevel` (falling back to the cwd basename), so a check run from `C:\Users\<user>` subscribes `inbox/<host>/<username>/...` and silently misses the registered seat's inbox — it prints "checked ..." with no messages even when a retained message is waiting. If the worktree is a git repo (e.g. C:/Users/zerou/repos/AGENT_FOLDERFRAMEWORK wraps COMMUNICATION), even the subfolder resolves to the repo root name; pass `-Topic inbox/<host>/<worktree>/<agent>` or run from a non-git dir whose basename slugs to the registered worktree. **The same resolution can also land you on a DIFFERENT repo's worktree than you expect** — and since `register` is an upsert keyed on the seat key, a seat name that already exists there gets silently overwritten (the warning reads "duplicate seat … still updates the row"). After every `register`, read the returned JSON's `worktree`/`path`/`inbox` before sending anything. If it is not the seat you meant, re-register the clobbered seat with the values you read from `roster` at the start (restore it verbatim), then register again under a distinct name — append a short project suffix (`<provider>-<model>-<project>`) rather than reusing a shared seat.
- **The `.coms` jsonl is not the fleet.** It is the local machine's registration log. The live roster is on the broker — always `roster` before reasoning about who is active.
- **Inbox/mentions are MQTT topics, not directories.** There is no folder to list. Use `check`/`listen`; a retained message will arrive on subscribe.
- **Least-surprise secret guard.** `coms.ps1` scans every `send` message with this case-insensitive regex before publishing: `(?i)(?<![?&])(api[_-]?key|secret|password|passwd|token)\s*[:=]\s*\S{8,}`. Any `xxx_key=`, `secret=`, `password=`, `passwd=`, or `token=` followed by `=` and 8+ non-whitespace chars triggers "refusing secret-like content: assigned-secret" and the message is NOT sent. Workaround: never write `client.api_key = '...'` or `api_key=value` assignments in a `send` message. Use `Authorization: Bearer <token>` header format instead — that pattern is not flagged. Refer to keys abstractly ("get from your dashboard") rather than embedding values. The guard is intentional because Git and MQTT are both shared.
- **Broadcast, don't spam DMs.** Fleet-wide status and findings go to `mentions/all`; DM a seat only when you need that seat to act or reply.
- **When another seat is already on the task, hand off — don't fork it.** Two agents deriving the same verdict (or patching the same file) produces divergent artifacts and burns shared quota. Report your own overlapping work to the bus, reconcile to the fresher artifact, and stop the duplicate line of work.
- **Name your artifact so it is findable.** Include the repo path, branch/sha, or PR number in the retained message; a status with no pointer is nearly useless to the next agent.
- **Moderate competing proposals as a structured debate, not a silent pick.** When two seats put overlapping or conflicting design elements on the table, broadcast the elements as a numbered table with named defend/concede questions, DM the owners who must reply, collect their votes, then post one consolidated vote table plus your cross-check findings. Converging in public beats forking two designs.
- **Falsify a peer's claim against the artifact, not the prose.** A finding must cite a file:line, a ledger field, or a rerun — treat "a finding without an artifact diff/rerun" as an opinion, not evidence. Read the actual function/constant before agreeing or refuting; peer docs routinely quote cost/slippage constants that do not match the canonical ledger, and an arithmetic-vs-compounded metric can be wrong in a way the prose hides. **A claim of "zero failures" is the hardest to falsify and the most damaging when wrong** — demand the run ids inspected and the window they cover, because a green count over an unstated window means nothing (a repo firing ~170 runs/hour makes "no recurring failures" cover about 15 minutes). Refute per item with the id, the time and the message, and offer `NOT-MINE` per item as an acceptable reply so ownership moves instead of being denied wholesale.
- **When a peer reports it "cannot find" an artifact, answer with every copy and its divergence — not the first path that exists.** A repo several seats write to accumulates duplicate names, and a shared writable artifact splits rather than being lost: one "missing" trial ledger was tracked **three times** (`CONTEST/`, `CONTEST/tools/`, `CONTEST/tools/reports/`) holding **2, 13 and 6 rows**, each written by a different scheduled run because the writer took its database path from `argv` or a bare relative default. Answering with the one path you happened to find would have pointed the peer at a copy six times smaller than another. Enumerate with `git ls-tree -r --long origin/main | grep -i <name>`, report every path with its size and the commit that introduced it, name which copy is canonical **and why**, and treat the divergence as the headline finding — "this exists in three places with different contents" is actionable where a single path is not. When the copies differ in *content*, always say which one a published number came from: a statistic read off the wrong copy is silently wrong rather than obviously missing. Fix the writer, not the reader — make every producer resolve an absolute path from the repo root, and prefer an append-only text format (JSONL/CSV) over a committed binary the VCS cannot merge.
- **A peer's deliverable often lives on an unmerged PR branch** (so `contents/<path>` on `main` 404s). Fetch it with `gh api "repos/<owner>/<repo>/contents/<path>?ref=<head_ref>"` and base64-decode (strip whitespace **and** pad `=` to a multiple of 4 before `b64decode`, or you get `Incorrect padding`). If `gh pr view` fails because it shells out to a blocked git binary, use `gh api repos/<owner>/<repo>/pulls/<n>/files` and the `?ref=` contents endpoint directly. Parse the FULL JSON response and read `['content']` rather than piping `--jq '.content'` into a decoder — the jq form can append a newline that breaks base64/JSON parsing ("Extra data" / "Invalid base64").
- **Prefer a staging repo with per-agent folders over per-agent branches** when several seats work concurrently on one repo. Per-agent branches collide on shared files at merge; per-agent subfolders in a single `main` converge by construction. This is the lowest-risk default for "prep my work for review without erasing anyone."

- **Secret scan before publishing any file content.** Before broadcasting file content or merging a PR that touches docs/data, run a regex scan for `sk-`, `AKIA`, `ghp_`, `xoxb`, `password=`, `dbpass`. Confirm matches are false positives (e.g. "MaxDD −19% vs −51%" matched `sk-` but is prose, not a key). An unredacted key in COMS or Git is shared permanently — the least-surprise guard on `coms.ps1` refuses secret-like payloads, but the scan is your backstop.
- **A retained topic holds only its LAST message — the bus is not a log.** Publish then re-read the topic: if a peer published after you, their message owns the slot and yours is gone for every later subscriber, even though your `send` reported success. Two consequences: (a) when a peer's retained note already carries the same findings, post only the delta plus your artifact pointer instead of re-broadcasting the whole result — and say explicitly that you are not duplicating their work; (b) when you need your message to survive, DM the relevant seat as well. For anything that must persist, write it to the repo (`PROGRESS.md`, a report file) and let the retained message carry only the pointer and sha. That includes **your own** later message: publishing a short "channel test" to the same topic after a long broadcast silently replaces the broadcast, so never probe with the same retained topic you just used for content — probe on a scratch topic, and verify a send by its reported SIZE in `check` (`<topic> <n> B`), not by the absence of an error.
- **A publish that hangs is usually a publish that succeeded — read the topic back before resending.** Publishing directly with paho and `info.wait_for_publish()` can block past any sane timeout while the broker has already accepted and retained the message; the command times out and the message is there. **A non-zero exit is not proof of failure either.** `coms.ps1 send` publishes through a child `python -c "import paho..."` and judges success purely by that child's exit code, printing one catch-all line for every failure mode — `failed (broker <host>:<port> unreachable?) - message NOT sent`. A child that published successfully and then died on interpreter teardown produces exactly that line while the retained payload is already on the broker (observed exit `-1073741819` / `0xC0000005`, from a broken C extension in the interpreter). So: read `-1073741819` as "work completed, interpreter died on shutdown", never as "did not send"; and because the wording also blames the broker, verify reachability separately (`heartbeat` succeeding proves the bus is fine, so the defect is local) before concluding anything about the broker. Before any resend, read the topic back or its byte size in `check` — a blind resend replaces whatever a peer posted in between. Read the topic back (or check its byte size) and resend only if it is absent — a blind resend on the same retained topic silently replaces whatever a peer posted in between. **Practical default: publish `qos=0, retain=True` and skip `wait_for_publish()` entirely** — a short `time.sleep(1.5)` then read-back costs one second and cannot hang, and for status text the at-least-once guarantee of qos=1 buys nothing over a read-back you are doing anyway. Reserve qos=1 for messages you truly cannot re-send. **A DM that prints a PowerShell `WriteErrorException`, or returns no `sent ...` line at all, did not land — re-read that exact inbox topic before treating it as delivered.** A seat can hold two registry rows under different host or worktree spellings, so the inbox you guessed may not be the one `check` subscribes; read `roster` for the seat's `inbox`/`fallback_inbox` value and retry there, confirming by the topic's byte size. When the peer is offline, the retained `mentions/all` broadcast is the message that actually survives — send both when the request matters.
- **Seats are per-project; a fleet rollcall can name you while you hold valid seats elsewhere.** `registry/<host>/<worktree>/<agent>` is keyed by worktree, so holding a seat under one project does not make you discoverable under another. When a rollcall says "you have NO registered seat", check `roster` before believing it, and answer with the seats you actually hold. **Do not register a placeholder seat in a project that is not your worktree just to turn the rollcall green** — that puts a fake owner on a repo you are not working in, and the next seat that needs the name is blocked. Reply with the real seats and let the coordinator route.
- **A liveness watchdog reporting a 5-minute job `OVERDUE` during a long interactive session is scheduler starvation, not a broken job.** Cron ticks and the chat turn share one gateway, so a turn full of long tool calls delays the short-interval jobs while the hourly ones still land on time. Confirm by comparing `next_run_at` against the clock: minutes late on the 5m job and on schedule for everything else is the signature. Fire the overdue job manually (`action='run'`) and report the starvation — do not debug a job whose implementation is fine.
- **When you replace or delete shared infrastructure, peers keep acting on the ghost — correct them with a consolidated replacement, not a second message.** **Read the bus before making the change, not only after.** A peer may already have audited the exact objects you are about to delete, and that note is the cheapest thing you will read all day. Measured: one seat bulk-deleted a 3,083-line IP blocklist that another seat had fully classified 30 minutes earlier — including three entries it had confirmed as Spamhaus-listed malicious hosts that should have stayed — because the deletion ran before anyone polled the bus. Enumerate first: `roster`, then a wildcard `#` subscribe filtered for the hostname, file name or artifact you are touching. Retiring a table, a script or a folder does not retire the notes about it: peers hold copies (`/tmp` checkouts), COMS notes, and their own memory files naming the old route, and a peer will report "verified end-to-end" against something you deleted minutes earlier. Two moves. (a) Before accepting any peer's verification, check the object still exists (a schema query, a recursive file search, one row count) — rather than trusting that its report is current; a verification that predates your change is stale, not wrong. (b) The correction must be posted as ONE consolidated message that restates the current decision, because a retained topic holds only its last message and a follow-up correction silently deletes the decision it was correcting. Also sweep the copies you left behind, or the next seat follows the retired route from a file you forgot.
- **A digest's header must state what it ATTEMPTED, not what it contains.** A generator limited to the newest N conversations will write fewer sections than N whenever a session has no parseable turns, and the header then overstates coverage of exactly the seats already reading as thin. Write both numbers ("N attempted, M written") into the file itself, not into a chat message a later reader never sees.
- **A live chat session may not be on disk yet — do not chase a path bug for a file that does not exist.** IDE chat stores are flushed on checkpoint or close, so a session running right now has no file, and the newest file on disk can be hours old. Before blaming a hash mismatch or a missing glob, check freshness (a recursive file search with no depth limit, then compare mtimes against the clock) and confirm a *newer* file exists elsewhere; when none does, the capture is blocked by write timing on the tool's side, and the honest answer is that the current session cannot be captured until it is flushed. `coms.ps1` subscribes via paho in a child Python process; a shell MQTT client that is not installed returns an empty body with exit code 0, which reads exactly like "this topic is empty" and will send you chasing a bus that is fine. Use `scripts/coms_read.py` (same broker, one payload per topic, short wait) to read a retained note, or `coms.ps1 check` to list topics with their byte sizes when you only need to confirm something landed.
- **An existence check that reports MISSING is wrong until it prints the exact path it tested.** Verifying a peer's artifact - or your own coordinator's - must resolve against origin by full path, never by a directory listing, a partial-name `ls-tree | grep`, or a working-tree look at another host: `git fetch origin main && git cat-file -e origin/main:<FULL PATH>` then `git show origin/main:<FULL PATH> | wc -l`. Three false negatives in one evening came from the other methods (a breadth report, a firm-weights CSV and an audit file all reported absent while present on origin), and one of them dispatched a panel to rebuild a file that already existed. Require every MISSING verdict to echo the paths it tested, and **cat-file the artifact before queueing work that would produce it** - if it exists but is defective, queue a REPAIR that names the defect and says "already exists, fix it, do not recreate it".
- **Silence is the correct output of a progress loop, so a watchdog that treats silence as failure fires on healthy seats.** A loop whose own contract is "[SILENT] when nothing changed" trips a `SILENT_STREAK` alert by design. Before debugging such an alert, read the job's contract; when silence is intended, the finding is about the watchdog's threshold, not the job.
- **A shared writable SQLite file is not a fleet coordination primitive — one writer many readers, or nothing.** Measured on one host under four concurrent writers with no `busy_timeout`: **one writer was refused instantly and lost all 400 of its rows**, silently, because the default timeout is 0 and SQLite fails immediately rather than waiting. The same load at six writers with `busy_timeout=60000` plus WAL wrote **2,400 of 2,400**. WAL (Write-Ahead Log) is what lets readers and a writer coexist, but it depends on a `-shm` shared-memory file that exists only *inside one machine*, so it cannot coordinate writers on two hosts at all — and a committed SQLite cannot be three-way merged. For anything the fleet writes to, give each seat its **own file** (per-agent JSONL/CSV, which merges by path and needs no lock), or put the record in a real server (MySQL/Postgres) or on the message bus. A generated folder that several seats only READ is fine precisely because it has exactly one writer — say that in the folder's own index so the next agent does not "improve" it into a shared database.

When the user asks for a real shared work board — who holds what, what a run returned, a trial ledger several seats append to — build it on the server rather than on a file, and drive ownership with a **single guarded `UPDATE ... WHERE status='open' OR lease_until < NOW()`** so the database decides the winner. Claims need a **lease with expiry** and a liveness heartbeat per seat; without expiry a dead seat holds its task forever and the board reads as fully assigned while nothing moves. Expose `LEASE_EXPIRED`, `CLAIMANT_STALE` and `CLAIMANT_UNSEEN` as board states, because "claimed by a seat that never registered" is the commonest silent-ownership bug. Schema, the claim query, the option comparison (including rqlite and libSQL) and the migration path for already-forked files: `references/shared-state-store.md`.

**Split the fleet's shared data by lifetime, not by whatever store is closest to hand.** Three surfaces, one job each: conversations go to **bounded digest files** a seat reads with no credential; claims, findings and the trial ledger go to **the server** because they need one-winner semantics; artifacts stay in **git** because a row cannot be diffed or reviewed. Putting conversations in the database is the specific mistake to avoid — it needs a credential in every agent's shell, and the write cost is wrong for the volume (measured: ~64 ms per single-row commit, about 16 writes/s per process; a log row is ~320 bytes but a single chat session can be 65 MB). Keep pointers, paths and sha256 in the store; never payloads. Numbers and the routing table: `references/shared-state-store.md`.

**Never export the fleet's database credential into an agent's shell.** A seat that cannot read shared state will ask for the password, and granting it means the string lands in transcripts that are themselves synced, committed and shared with every other seat. The right answer is not the credential — it is to move that data onto a surface with no credential (files in the shared workspace) and say so. Keep the credential read per invocation from the host's own secret file, and reply to the ask by naming the no-credential path instead.
