---
name: agent-session-supervision
description: "Use when an agent stops early, loops, or needs driving."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [macos, windows, linux]
metadata:
  hermes:
    tags: [agents, orchestration, supervision, autonomy, loop-detection]
    category: autonomous-ai-agents
    related_skills: [computer-use, codex, claude-code, hermes-agent]
---

# Agent session supervision

Use when a vendor agent (Copilot CLI or Chat, Claude Code, Cursor/Kilo, any MCP- or
GUI-driven agent) **stops before the job is done, repeats itself, or has to be driven across
turns** - the "make it stop stopping" problem. The goal is not to send "continue": it is to
replace the human's judgement at the turn boundary.

## Driving VS Code panels without a mouse

When the target is Kilo, Zoo Code or Copilot inside VS Code, do not use screen clicks. Launch with
`--remote-debugging-port=9333`, connect with `suppress_origin=True`, and drive the composers over CDP.
Full recipe, including why Copilot needs a click on the `textarea.ime-text-area` rect: see the
`vscode-panel-cdp-control` skill, which ships a re-runnable driver at `scripts/panel_ctl.py`
(`state` / `read` / `send --panel kilo|zoo|copilot`).

**This supersedes coordinate injection whenever the port can be opened.** There are no coordinates to
re-measure, no capture-after-click that steals the focus it just set, and no mic sitting 30 px from the
send button — the driver reads the editor's own rect at runtime. Fall back to
`references/gui-panel-injection.md` only when VS Code cannot be relaunched with a debug port.

## Order of attack (do not invert)

1. **Harness-native continuation** - the CLI flag, SDK event, or hook that restarts the tool loop.
2. **Instruction file + definition of done on disk** (`AGENTS.md`, `.github/copilot-instructions.md`, `PLAN.md`).
3. **External supervisor** - classify the stop, inject a brief, enforce budgets.
4. **GUI injection** (type into the chat box) - only for a harness with no API/CLI at all.

Every rung down is more fragile and sees less. Exact flags and event semantics per harness:
`references/harness-continuation.md`.

For a **Hermes-native `/loop`** that keeps ending early, the harness mechanism is the loop's own wakeup
prompt plus `loops.max_ticks`; the diagnosis (`state_meta` key `loop:<session_id>`), the prompt guard and
the stored-state migration are in the `hermes-tab-chat-dispatch` skill, section "Why /loop agents stop early".

## Step 1 - use the harness's own continuation first

| Harness | Mechanism | Why it wins |
|---|---|---|
| Copilot CLI | `--autopilot --max-autopilot-continues N`, `/goal <objective> --max-ai-credits N` | the CLI injects its own "you have not marked the task complete" nudge and restarts the loop |
| Copilot SDK | send the next prompt on `session.idle` when `session.task_complete` did not fire | `idle` always fires; `task_complete` only fires when the model says so - that gap is your signal |
| Claude Code | `Stop` hook that blocks the turn, guarded by `stop_hook_active` + a counter | harness-enforced; it force-ends after ~8 consecutive continuations |
| VS Code Copilot Chat | raise `chat.agent.maxRequests`, auto-approve allowlisted tools, plus instruction text | cheap, but a prompt alone loses to context compaction |

## Step 2 - keep the plan on disk, not in context

Maintain `TASK.md`/`PLAN.md` with unchecked items and an acceptance test that is a **command
with an exit code**, and re-inject it every cycle. Context compaction is what makes long runs
"forget" they were mid-task and summarise instead of acting - a file survives compaction, a model
switch, and a crash.

### Turning the plan into unattended progress

A backlog file plus a scheduled agent is the cheapest way to buy hours of progress without a human
at the turn boundary. The file IS the interface, so its format is load-bearing:

```
- [ ] **A1 — <title>** · S|M|L · **DoD:** <command that exits non-zero on failure>
```

- **One item per run.** The run pulls (`git pull --rebase`), takes the first unchecked item whose
  prerequisites are met, runs its DoD, ticks the box only if the command passed, appends one line
  to `PROGRESS_LOG.md`, then commits and pushes with fetch+merge retries. Sibling agents commit to
  the same branch constantly: retry by merging, never force-push.
- **When an agent reports "the branch moved under me", identify the committer before assuming a peer.**
  `git log <branch> --format='%an %ar %s'` answers it in one line. Automation bots commit to working
  branches on a schedule, and an agent parked on a bot-maintained branch is rebased out from under it
  forever — which is why it keeps its work local and unpushed and looks stalled when it is only
  homeless. That is not a conflict to retry; it is a branch to leave. Give each agent its own branch
  and PR from there. Two agents sharing a bot-updated branch diverge without bound (one sat 42 commits
  ahead and ~6,300 behind), and the resulting PR is unmergeable no matter how good the work is.
- **Blocked is a first-class outcome.** If the DoD needs another repo, a GUI, or credentials, write
  one sentence of the blocker, mark the item, and take the next one. An agent that fakes a tick to
  keep the list green is worse than one that stalls. Three blocked runs in a row -> stop editing
  code and escalate the blocker instead.
- **A loop blocked on a PEER must stop re-verifying on every tick — that is churn, not progress.** When
  the only reachable item is waiting on someone else's deliverable, each hourly tick produces a
  byte-identical artifact plus a commit whose subject is unchanged and whose only difference is an
  embedded timestamp (`E8 blocked re-verified: ... (07:47 EST / 12:47 UTC)`, then the same line at
  `09:59`). The progress log grows rows that convey nothing, reviewers learn to skip it, and the commit
  graph says "active" while the blocker is exactly as blocked as before. Three rules: give the loop
  **no-commit-on-no-change** behaviour (if the re-verification found the same state, print it and exit
  without committing); **downgrade the cadence** to daily for a peer-gated item, since nothing can change
  between hourly ticks; and record the blocker **once** with its owner and the condition that would clear
  it, so a later reader sees why it is parked rather than a trail of identical denials. Keep the word
  "re-measured" for ticks that produced a NEW number — that one earns a commit.
- **Keep done items visible** in a `D`-numbered section at the top. A list of only-what's-left
  reads as a fragment and cannot be checked against what the session claims it achieved.
- **One artifact.** The chat todo list is a view; the file on disk is the truth. Rebuild the todo
  list from the file, never the reverse, or the two disagree within a day.
- **The scheduler must read the file, not the chat.** Give the cron job the repo as its working
  directory and the backlog path by name, so a run with no conversation context can still act.
- **A loop can only see the queue it was handed.** A scheduled run that reports "queue complete — nothing
  left to advance" has usually run out of *prompt*, not out of work: one hourly loop declared itself
  finished while three pre-registered items were still unwritten, because it only ever looked at its own
  instruction. When a loop claims it is done, re-read the backlog *and* any "queue additions" section
  before accepting it, and refill the file. When you author such a loop, state in its prompt that "done"
  means the backlog files are exhausted, not that its memory of the task is.
- **Give a long-running agent a self-refill rule, not a longer list.** A fixed set of N items is exhausted
  within the hour and the agent stops mid-objective, looking idle while the work is unfinished. Instruct it
  to append the next set once it reaches roughly 80% of the current one, define the bar for a good item
  (closes a gate, measures an unmeasured number, or kills a claim), and forbid asking permission between
  sets. The stopping condition then becomes "nothing high-impact left" rather than "list empty".
- **Make the queue an enumerable grid when an agent starts arguing it is exhausted.** A prose backlog can be
  declared done by assertion, and it was: one panel wrote that "the honest queue is finite and I have now worked
  the genuinely unblocked remainder" while hundreds of untested cells remained. Crossing the dimensions you
  actually test (instrument x strategy family x horizon) yields a count that is computed rather than claimed, and
  a small generator - `--claim` takes the next open cell, `--set <key> --status done|killed` records a verdict -
  puts the state in a committed JSON file the counts cannot be hand-edited out of. Two things make it work: give
  every cell the identical done condition (n, cost basis, CI, permutation p), and say plainly that **KILL counts
  as complete**, because otherwise the agent reads a null result as a failure and stalls on it. With the grid on
  on disk, "exhausted" is answerable in one command that prints the number of open cells.
    **One shared state file plus three checkouts means every push clobbers the others.** The grid JSON is safe
    for exactly one writer; the moment two agents work from their own clones, each `--set` rewrites the whole file
    from that clone's view and silently reverts the other's verdicts on push. An agent caught it mid-sweep —
    *"pushing my stale state file to main would CLOBBER others' progress"* — and the right instruction is to push
    only the generator change, never the state file from a divergent checkout. Make claim state **per-owner**
    (`results/claims/<owner>.json`, appended, only ever touching that owner's own file) and treat the aggregate
    JSON as a derived union any checkout can regenerate. Concurrent writes then become disjoint by construction
    instead of by luck.
    **Claim ORDER is a design decision, and the wrong order wastes the run.** Symbol-major ordering (every cell of
    instrument A, then B) exhausts one unit before touching any other: it concentrates the variant count on a
    single unit and hides systematic gaps until the end. Round-robin across the non-batch dimension surfaces them
    in one pass — the same sweep stopped grinding one instrument's horizons and discovered that *every* symbol's
    intraday horizon was missing. Sort structurally-impossible cells to the back too: when a variant cannot reach
    the sample floor however much data arrives, running it first spends the scarcest resource on cells whose
    verdict is already fixed.
    **A stale checkout makes a good agent refuse, and that refusal is correct.** Handed a generator by name, an
    agent whose clone predates it will report the tool missing and decline to loop — *"I could invent that tool and
    start looping, but then every BLOCKED_NO_DATA verdict would be a number I made up"* — which is exactly the
    behaviour you want. The fix is not to simplify the task but to give it the commit, the path and the command
    (`git fetch origin && git checkout main && git pull`), and to say plainly that the generator already writes
      `owner`/`claimed_at` atomically so parallel agents will not double-measure.
- **Ask for a file, then audit the file.** When you need a claim you can check, require the agent to write
  it to a named `.md`, commit it, and return the path — a chat summary cannot be diffed, quoted, or
  re-scored later. Review the produced doc for the fields its claim needs (n, measured cost basis, trial
  count, what would falsify it); a number in a formatted document that still carries no trial count is a
  rumour in a better font.

### A code-steps-only backlog is incomplete

The first draft of a backlog lists the code you intend to write. That is roughly half the work, and
the user will call the list incomplete. Cover every track explicitly:

| Track | Items that get left out |
|---|---|
| Build | the modules themselves |
| Verify | one test per module, written to run without a GUI (mock the transport), plus a real-device smoke test marked skippable |
| Enforce | CI that fails when a safety or spec gate is removed - a rule whose removal breaks no test is a comment, not a gate |
| Measure | a task per asserted-but-unmeasured number; a docstring saying "a fraction of the cost" is a promise, not a measurement |
| Reconcile | when a second implementation of the same thing lands (peer agent, vendor, second driver), assign one owner per concern instead of letting both drift |
| Hand off | items that live in another repo: spec them locally, name the owner, record the blocker |
| Hygiene | index regeneration, roster/comms reconcile, backlog pruning with reasons |

An item that cannot be finished here still belongs in the list, with its blocker written down.
Deleting it is how work silently disappears.

## Step 3 - classify the stop before injecting

| At the boundary | Real cause | Action |
|---|---|---|
| "Next I'll ..." with no tool call | turn limit / plan-only politeness | continue, forbidding plan-only turns |
| "Should I ...?" on a non-destructive, allowlisted op | approval reflex | auto-approve or fix the harness allowlist |
| open question only the human can answer | genuine block | escalate - this is the interruption you want |
| same command, same output, twice | loop | do NOT continue; inject diagnosis |
| tests failing unchanged, no diff for N steps | no progress | steer to a different hypothesis, cap at 2 |
| 401/402/quota, disk full, port in use | environment | stop and report; nudging cannot fix it |
| summary matches DoD and the verify command passed | done | stop, keep the diff |
| spinner / Stop button still visible | still busy — **unless its own counter is frozen** | do nothing - never queue input mid-turn; if the elapsed time, token count, or credit count is identical across two captures ≥30 s apart, it is hung, not working (see below) |

**A visible spinner is not proof of progress — read the counter, not the icon.** Generation UIs keep the
stop button and a spinner up while the request is dead, so the state test (filled square = running) is
necessary but not sufficient. Compare two captures at least 30 s apart: a live stream advances its elapsed
timer, token count, or credit counter every second; a hung one repeats the same number while the partial
text stops mid-sentence. A screenshot tool that reports "screen unchanged since the previous capture" is
the cheapest confirmation available. When hung: report it as stalled with the frozen number as evidence,
and let the user decide whether to cancel — cancelling someone else's paid generation is their call, and
the remaining spend is the argument for asking quickly rather than waiting quietly.

### Supervising a dispatched subagent fleet (`delegate_task`)

- **Elapsed time is not a progress signal.** `action='list'` reports `running_seconds` and `accepting_steer`,
  and several children will show identical elapsed times whether they are working or wedged. Read the child's
  **live transcript** instead: `tail -c 700 <live_transcript>` plus that file's mtime. A tool call with its
  result written inside the last minute means advancing; the same last line for minutes with no new tool call
  means stalled. This costs one command and replaces guessing from a timer.
- **A child missing from `action='list'` has finished, not vanished.** Results for a whole batch arrive as ONE
  message when the last sibling completes, so never re-dispatch a child just because its own result has not
  appeared yet — that produces duplicate work against the same database.
- **When your own side-analysis invalidates a child's premise, steer every affected child immediately** rather
  than letting them finish on a wrong assumption. `action='steer'` appends to the child's next tool result and
  never cuts the call in flight; it is safe mid-run. State the specific correction, what it changes, and which
  records to exclude — measured: one discovery (a column that carried labels, not strategies) would have made
  three children report a fake "winner", and a two-sentence steer re-pointed all three at the same data used
  as a conditioning variable instead.
- **Give children distinct HYPOTHESES, not slices of one.** Six agents all asking "is there edge" return six
  opinions; six asking unit integrity / ordering bias / selection bias / backtest corroboration / conditional
  filters / repair path return a decision, because each can kill a different claim.
- **A single pass is not a deliverable on an open-ended brief.** When the brief is "find us edge" or "keep
  improving X", the turn does not end when one scan finishes: build the method into a persistent script, put
  it on a schedule that reports deltas, and keep the breadth running. Stopping after one pass to ask whether
  to continue is the same deferral as "say the word", and this user has pushed back on it by name.
- **An enumeration whose ANSWER is the table will die on the output cap, not on the work.** A child asked to
  "triage every open PR and issue, name what conflicts, list what each issue needs" returned
  `Response remained truncated after 4 continuation attempts` after four minutes — every API call succeeded,
  and it was still summarising when it ran out of room, because a row per PR plus reasons plus a ranked
  action list is long by construction. Fix the brief, not the model: pin the answer's shape (fixed columns,
  a verdict enum, a hard row ceiling), require the long form in a FILE and the reply as a ≤5-line digest,
  and split the sweep so each child owns one bucket. If the whole sweep is a handful of API calls, do it
  yourself — the same triage cost ~8 calls by hand and one turn, versus 240s and a retry.
- **A repeated instruction while a wave is in flight means "more", not "again".** When the same brief lands
  while children are still running, check `action='list'` before dispatching anything: re-sending identical
  goals puts two agents on one branch and produces duplicate PRs against a shared repo (two daily audit
  workflows with the same cron is the classic result). Add a second wave of work that does not overlap the
  first, state which wave is which, and leave the in-flight one alone.
- **Multi-wave autonomy is the standing expectation when the user says "keep going" / "stop stopping".**
  Once the user asks for continuous progress, ending a turn while async children are still out or while any
  todo remains is read as stalling — they push back with "you need to stop stopping". The matching rhythm:
  when an async fleet returns, CONSUME the results, derive the next wave of tasks from them, and dispatch
  that wave in the same turn, then re-check the todo list for anything still open; only stop when the list
  is empty AND every derived follow-up has been spawned (see the self-refill rule above). Report-and-wait
  between waves is the failure mode this correction targets.

### Repairing a corrupted swarm state file (`parse members.json: invalid character ...`)

When every swarm tool and hook fails with `parse members.json: invalid character '=' after top-level
value`, the executor is fine — a state file is corrupted. A helper appended command output (a
`=== ... PROBE OUTPUT ===` / `### end cmd=...` dump) after the closing brace of `members.json`, so the
next parse sees `=` where it expects end-of-input.

Repair every copy, never by hand-editing:

1. Locate all of them by walking the tree (`os.walk` over `~/.gemini` for files named `members.json`);
   a `**` glob can silently return zero.
2. Back up, then truncate to the valid JSON end: `obj, end = json.JSONDecoder().raw_decode(text)` and
   write `text[:end]`. This preserves the good object and drops only the appended garbage.
3. Validate every copy with `json.load`, and print the text after `end` so the writer (which helper)
   is identifiable and can be fixed at the source.
4. A running agy process may hold the parse result; if the same error persists after the repair,
   restart the session so the tool constructors re-read the file.

**"N members failed" in the UI is a count of executor-construction failures during the corruption
window, not a stored member state.** The real roster is `members.json` → `phase` / `desired_state`
(`RUNNING` vs `KILLED`); read those before reporting how many agents are actually dead.

**To enumerate WHICH workers failed, parse the coordinator's transcript, not the roster.** Each failure is a
`SYSTEM_MESSAGE` line of the form `Swarm Worker (<name>) (worker) with id "<conv>" encountered an error ...
execution: <reason>`. The message text is JSON-escaped inside the line, so replace `\"` with `"` before
matching, dedupe by member name keeping the latest timestamp, and classify the causes separately:
`parse members.json` / `failed to construct executor` are the corruption; `unknown model key` is a config bug.
Count failures at/after the repair timestamp separately — zero is the proof the repair held. The UI count is
often smaller than the unique failed set because members whose newest step has since succeeded drop out.

## Step 4 - detect loops by signature, not by vibes

`signature = sha1(tool_name + normalized_args + normalized_output)`, normalized by stripping
timestamps, PIDs, temp paths and line numbers, and truncating output to the failing block.
Identical state produces identical output, so continuing a loop buys more of the same.

- same signature **twice** -> the next message must carry a **new fact**.
- `git diff --stat` unchanged for 3 steps while tests fail -> no progress.
- edit ping-pong (same file, opposite hunks, twice) -> freeze that file, demand a written hypothesis.

### When the loop is YOURS, not the child's

A supervisor can degenerate the same way, and it is invisible from inside a single turn. The symptom is a
reasoning block that emits a ladder of near-identical continuation lines —
`Let me patch it. → Let me do it. → Let me be terse. → Emitting. → I'm looping. Emit.` — while the tool
calls themselves are landing correctly. The output looks fine; only the narration has collapsed.

Three mechanisms, and the third is the one that matters most:

1. **Step granularity.** A plan decomposed into many trivial sequential edits generates one "Let me X"
   sentence per step, and with each sentence near-identical there is no pressure to collapse them into an
   action. **Batch independent edits into one call rather than N sequential calls**, and keep the step count
   low.
2. **Compaction re-planning.** After context compaction the summary asserts *intent* ("you planned X") not
   *completion*, so the next turn re-derives a plan already executed. Treat a plan recalled from a summary
   as suspect: check the artifact before re-stating the plan.
3. **The exit is phrased in the medium of the pathology.** "Let me be terse", "Emitting", "I'm looping" are
   attempts to stop written as *more prose of the same shape*, so each one regenerates the loop. The line
   `I'm looping. Emit.` appearing inside the loop is the tell: the exit condition has been absorbed into the
   pathology.

The rule: **never write an instruction to yourself about stopping.** If the pattern is noticed, emit the
call with zero commentary. Do not narrate the plan before acting — decide and emit in the same breath, with
no "then I'll do Y" prelude.

**The todo list is the structural fix, not a nicety.** A numbered list on disk decouples *step count* from
*narration*: the plan lives in the list, so the turn does not have to restate intent before each action. The
observed trigger for this failure was dropping the todo list partway through a long session — the moment the
list was abandoned, step count and narration re-coupled and the ladder returned.

A supervisor cannot see this from inside the generation; the repetition is only visible to an observer
replaying the transcript. So when a user says "you're looping", do not re-read the output — the output is
fine — re-read the *reasoning*, and check whether a todo list is still in force.

## Step 5 - inject a brief, never a bare word

```
STATE: 3 failed attempts on <test> - same AssertionError (sig 9f2c).
GOAL (unchanged): <one line>.
EVIDENCE: <full failing block>; <file:line> shows <cause>.
ALREADY TRIED (do not repeat): <list>.
NEXT SINGLE ACTION: <one concrete step>.
VALIDATION: <command that must pass>.
```

Where each field comes from - the supervisor must read the machine, not the transcript:

| Field | Source |
|---|---|
| attempts, signatures | transcript adapter (CLI JSON / SDK events / UIA text / OCR) |
| what actually changed | `git status --porcelain`, `git diff --stat`, checkpoint hashes |
| real failure | the command's **full** stdout/stderr - truncated tails are the #1 loop cause |
| goal, DoD | `TASK.md`, owned by the supervisor |
| next step | a cheap local model over the brief, or rules |

## Step 6 - budgets and kill switches

Step cap, wall-clock cap, credit/token cap, diff-size cap; a denylist for force-push, `rm -rf`,
migrations, prod URLs, `.env`, keychains; a git checkpoint before every run (undo is
`git restore`, never "ask the agent to undo"); one writer per repo/worktree; a `STOP` file
checked each cycle plus process termination; an ndjson audit of every perceive/act/decision.

### Bounded windows: publish rungs, do not push open-ended

When the user says "keep them working for the next N hours", the failure mode is not under-driving — it is
agents that never converge. Convert the window into three published rungs before the clock starts:

| Rung | Timing | Deliverable |
|---|---|---|
| Plan | first ~15 min | the plan itself, posted where it can be audited |
| Draft | midpoint | the actual artifact with numbers |
| Final | window end | final artifact plus a verdict per unit, **no extensions** |

- **A miss must be declared before the rung passes**, with the reason and a new ETA. Silent slipping is the
  behaviour the window exists to end; make that explicit in the brief.
- **The plan rung needs a fixed row schema, one row per unit** (per asset class, module, surface, dataset).
  A prose plan collapses units into "we'll test momentum across markets"; a required column set makes an
  omitted unit visible and a short delivery checkable. Required columns typically include: method and why,
  backtest vs paper plus sample window, named strategies **with a variant count**, metrics marked pass/fail
  vs informational, data source and point-in-time status, execution style, frozen kill rule, ETA, verdict
  target.
- **Declare the trial/variant count up front**, because a plan that adds strategies without counting them is
  borrowing against a multiple-testing budget the programme already spent.
- **State what the window can and cannot produce.** A four-hour window yields plans and draft rankings, never
  proof: with ~10%/yr strategy vol the standard error of the annualised mean is roughly 10%/sqrt(n) years, so
  a defensible claim needs 4+ years of forward observation. Saying this in advance stops the final rung being
  mistaken for a result.

### Close the loop: harvest → pre-register → queue back

The supervisor's most valuable turn is not the nudge, it is **converting an outside opinion into a task the
agent can execute**. When the panels are healthy but the work needs a judgement call, ask other models
(the `ask4ais` / `askpollinationsandothers` skills), then hand the *result* back as a queued item:

1. **Harvest with a question shaped for a decision**, not for background: "name the highest-EV test per
   risk-appetite tier with the measurement that kills it", not "tell me about X".
2. **Reduce the answer to a pre-registered item**: universe, horizon, the number to beat, the kill rule,
   and the file the agent must write it to. A queue entry that says "test value" produces another plan.
3. **Queue it, do not interrupt.** Send while the agent is between blocks so the harness renders it as
   queued (`Queued Messages` in Zoo Code/Cline, `Steering` in Copilot Chat) and it runs after the current
   block. Confirm from the transcript that it was accepted, not from the composer clearing.
4. **Expect the agent to make it durable itself** — a mature one answers *"recording the queue durably
   first"* and writes the item down before starting. Treat a chat-only acceptance as fragile: if it does
   not write the item to a file or backlog, the next compaction can drop it.
5. **Keep the provenance.** Put the source model and the date on the queued item. When two models disagree
   by 2× on the same effect size — which they will — the instruction is not "use the better number", it is
   "measure it here, because the literature disagrees with itself".

### Watcher operating contract

A scheduled watcher is the standing version of this loop. The shape that works:

- **Schedule every ~10 minutes; resolve the window by title on every run** (PIDs churn three times an hour).
- **For a spreadsheet/board watcher, gate the agent run on a deterministic monitor script, not on every tick.** A `no_agent`-style monitor that prints only stable hashes — e.g. `sha256(gviz CSV of each tab)` for every tab of the two watched workbooks, no timestamps — lets the scheduler suppress the run when the output is byte-identical and wake the agent with a diff only when a cell changed. One tick per change instead of one tick per 30 minutes; the output must contain no date/time or random ordering or every tick looks changed. Script + `monitor` file name in `%LOCALAPPDATA%\hermes\scripts\` (absolute paths are refused — filename only).
- **A keeper that spans several agent surfaces is several small scripts, one per surface**, not one big prompt: `opencode`/`kilo` chats get a `run -s <sid>` script matched by title substring, OpenMausBot gets the home Bot API script, Hermes tab chats get the `acp_checkin.py` script, and each writes its own state file with a per-target min-gap so a still-busy target is not nudged twice.
- **Emit `[SILENT]` when everything is running** so it costs the user nothing when healthy; report only a
  blocked approval, input that will not land, or a panel idle three ticks running.
- **Never click approvals** (`Keep`/`Undo`/`Run`/`Deny`, file-read grants, permission dialogs) and never
  type into a panel the user marked off-limits — clear a mis-landed message with `ctrl+a`/`delete` and stop.
- **Deliver locally only for a watcher that is silent-when-healthy; deliver a keeper's report to the user.**
  Local delivery is right for a check whose healthy state is `[SILENT]`, because the absence of a message is
  itself the signal. It is wrong for the keeper that exists to prove the panels are alive: with `deliver: local`
  every run records `delivery_outcome: suppressed`, so a keeper that stopped working and a keeper with nothing
  to report both produce nothing visible. One such job fired every five minutes for hours, finished in ~30 s
  with empty output, and still reported `ok` while the panels it was supervising sat idle. If the job's purpose
  is to report liveness, its report must land where a human reads it.
- **To change a job's window or cadence, create a fresh job instead of editing the old one.** An edit reuses the
  existing run counter, so lowering the repeat count can leave a job showing `64/19` — already past its limit, and it
  may stay parked instead of firing. Pause and remove the old job, create the new one clean, then delete the stale
  entry so two watchers never race for the same window.
- **A standing mandate needs an unbounded keeper plus a SEPARATE sunset job — never a large `repeat` count.** A finite
  repeat is a budget, and a budget that runs out is indistinguishable from a healthy quiet watcher: the job stops
  firing, `[SILENT]` keeps meaning "nothing to say", and the panels sit idle while every earlier report still reads
  green. Three GUI agents sat untouched for four and a half hours on exactly this — a keeper created for "the next
  three hours" as 90 ticks expired mid-session and nothing renewed it, and the user found the work stopped before the
  supervisor did. The durable shape for "keep going until <date>": `repeat: forever` on the keeper, plus a **one-shot
  job at the end date** whose entire brief is to read the keeper's own record (`last_run_at`, `last_status`, `enabled`),
  state whether it was genuinely still alive, and remove it. The mandate then ends by announcing itself rather than by
  going quiet. Corollary: when the user says "indefinitely" or "until <date>", treat an expiring job as a bug, not a
  configuration choice.
- **Never feed a high-frequency job its own output as context.** `context_from: ['self']` (or a continuity flag)
  makes every tick inherit the previous tick's output. Over tens of runs the context grows until each run is
  mostly its own history, and the agent starts returning nothing within seconds. A keeper that had been creating
  real commits earlier in its life decayed into 30-second empty runs while its completion counter kept climbing
  and its status stayed `ok`. Keep self-continuity off for anything firing more often than a few times a day, and
  have it re-derive state from the repository (files present, `git log`, branch list) rather than from its own
  transcript — a file survives, a transcript accumulates.
- **Choose the cadence from the horizon, not from the observed stall time.** How fast a panel goes idle (seconds to a
  few minutes) tells you the nudge interval for an *active working session*; it says nothing about what is affordable
  across months. A 2-minute loop over fourteen months is on the order of 370,000 agent runs. Use a short interval while
  actively working, a longer one (5–10 min) for a standing watch, and state which you chose and why — the user asked for
  a *maximum* check interval, not a fixed one, so a slower sustainable cadence still satisfies it.

### Monitor the monitors — a silent watcher is indistinguishable from a healthy one

A watcher that has died emits nothing, exactly like a watcher with nothing to say, so never infer
liveness from the absence of messages: read the scheduler's own record and assert on it. Detect
`NEVER_RAN` (enabled and scheduled but never fired), `OVERDUE` (>2x its own interval), `SILENT_STREAK`
and `FAILING_STREAK` as *separate* modes — they send you to different files — and gate on `enabled`/`state`
so retired jobs report `RETIRED` rather than "dead". Ship such a check silent-when-clean (`--alert-only`,
empty tick = all clear) and measure "produced something" as commits, not words.

Four traps that make a healthy monitor useless:

- **An alert is not a job failure — exit 0 when you found something.** A watchdog that exits non-zero
  to signal a finding gets recorded by the scheduler as `Cron failed: Script exited with code 1`, so every
  correct alert is filed as the monitor being broken. The reader learns to ignore it, and the one real
  alert is lost in failure noise. Reserve a non-zero exit for "this monitor could not read the scheduler
  state at all"; deliver findings on stdout and exit 0.
- **Judge lateness against the OBSERVED cadence, and report under-firing separately.** A job that
  *declares* every 5 minutes but actually fires every ~14 reports `OVERDUE` on every single tick while
  being perfectly healthy — a permanent false alarm that buries real ones. Take the median gap across
  its recent executions and test overdue against that, then raise a distinct `SCHEDULER_LAG` finding
  (declared vs observed, as a percentage of intended frequency) for the underlying problem. Both facts
  are true and they are different facts.
- **Unmeasured is not zero.** A measurement that timed out or errored must return a null/'unknown', never
  0 — two consecutive runs of one check disagreed by 218 commits on the same repo because a slow git log
  tripped a subprocess timeout and the exception path returned 0, presenting "could not measure" as
  "measured nothing". Print `?` and a distinct status for it, and never let a fabricated zero count as
  evidence of silence.
- **Give a brand-new job a grace period.** A monitor measuring its own siblings will otherwise alarm on
  itself before its first tick has fired, and on deliberately disabled jobs — classify disabled/paused as
  `RETIRED` rather than "never ran", and skip the never-ran test until at least two intervals have passed.

Full detection table,
the engine-status-name trap that manufactures false failing streaks, and the schedule-parsing rules:
`references/watcher-liveness.md`.

### Auditing a peer fleet before dispatching ("review other conversations' work and give them tasks")

When the ask is to review what the other seats have done and hand out follow-ups, the deliverable is a
per-target state, not a batch of nudges. Enumerate every live surface first and classify each one; a
uniform "dispatched to everything" is a false report whenever one target was busy, blocked or undrivable.

| State | How you know | What to do |
|---|---|---|
| **dispatched** | prompt row confirmed in that target's store/DB + its counter advanced | report the reply, not the send |
| **already active** | the surface reports `busy`/`working` (OpenMausBot bot list, panel stop-icon, live turn lease) | do NOT send — it is doing what you were asked for; say so |
| **hard-blocked** | a bounded probe returns a provider refusal (credits, gateway 403, invalid key) | report the exact refusal; do not walk the model list hoping one works |
| **undrivable** | the control channel is absent (no debug port, no non-interactive CLI) | name the missing channel and the one owner action that would create it |

- **Probe each target's own store before declaring a dispatch.** The Hermes session table, the opencode/kilo
  sqlite store and a CLI agent's JSONL session dir each answer "did my prompt land" and "is it working" for
  their own surface; a log file or an exit code answers neither.
  pi's store on this Windows box is `C:\Users\zerou\.pi\agent\sessions\<cwd-slug>\<timestamp>_<uuid>.jsonl`
  (the cwd slug looks like `--C--Users-zerou--`); the newer `omp`/pi v19 store is
  `C:\Users\zerou\.omp\agent\sessions\<cwd-slug>\<timestamp>_<uuid>.jsonl` (slug `-tmp` for `C:\Users\zerou\tmp`).
  Each line is a JSON object with `type: "message"`; `message.role` is `user` / `assistant` / `toolResult`;
  tool calls also appear as `type: "custom"`, `customType: "tool_execution_start"` with `data.toolName`,
  `data.args` and a human `data.intent`; subagent transcripts sit in a sibling directory named after the
  session file (`<timestamp>_<uuid>\<AgentName>.jsonl`, optional `<AgentName>.md` summary, `local\N.log`
  tool output). Sort the files by mtime to find the live session and read the tail - that shows what pi is
  doing right now without any API call. Exported/desktop copies of a transcript interleave base64 blobs
  prefixed ` rt1.1.` with box-drawn tool output: drop lines matching `^[A-Za-z0-9+/=]{60,}$` and
  `^ rt1\.1\.` before reading, and re-check the file mtime - an export is a frozen snapshot while the
  session jsonl keeps growing. Treat conclusions the agent has already posted (GitHub issue comments,
  COMS notes) as claims that were often retracted later: compare them with the source and the live
  machine. pi's working notes often sit in the directory it is editing (e.g. `C:\Users\zerou\repos\gha-triage-2026-12-21\*.md`).
- **A launcher that starts is not a dispatch that landed.** A resumed run can print its resume banner
  (session id, model restored) and then sit alive at a few MB with no output, never writing the prompt row.
  Verify by querying the target's store for the prompt text, not by the process existing; if the row is
  absent after a reasonable wait, kill that process and retry with a shorter, more concrete prompt. Keep
  the retry bounded (one retry), and if it hangs again, treat the target as undrivable and say so rather
  than stacking processes.
- **A busy target counts as success, not as work left undone.** Dispatching into a running bot shares its VM and
  is refused; a panel mid-turn queues or is skipped. Both mean the fleet is already moving.
- **Never report a blocked target as nudged.** A credit or gateway refusal, and a surface with no control channel,
  are findings to hand the owner — writing "all chats active" over one of those is the error to avoid.

## Supervising GUI chat panels (no idle event to hook)

When the agent is a chat panel inside an editor (VS Code Copilot Chat, Zoo Code, Kilo, Cline) there is
no `session.idle` event to hook, so supervision reduces to: read the panel's own state, then inject only when
it is idle.

- **Enumerate existing panel keepers before creating one.** Search the scheduler's job list for an active job whose name or script already drives these panels (`panel-stream`, `panel-keeper`, `panel_keeper`). Reuse it. A second 10-minute keeper types into the same composers, producing duplicate turns, focus races, and two conflicting transcripts. A 10-minute tick is a *check* cadence, not a 10-minute prompt cadence: the existing keeper can read state every 10 minutes and send only when idle or on its own confirmation interval.

- **One driver per window, enforced.** A scheduled watcher and a second operator both clicking one editor
  puts two hardware cursors on one desktop: focus fights, text lands in whichever webview held it last, and
  a click aimed at agent A activates a control in agent B (dictation button, model picker, a todo checkbox).
  Symptoms are unmistakable in hindsight - a message that reported "typed N chars" arrives in the WRONG
  panel, and a control you never targeted fires. Before driving a window by hand, **pause the watcher job,
  do the injection, then resume it**; compare the job's `last_run_at` against your click timestamp to prove
  a collision rather than guessing at a mis-aimed coordinate. Measured recipe: `references/gui-panel-injection.md`.
- **Judge state by the send button's own icon, then the spinner — never the transcript.** The composer's
  right-hand button is the cheapest truthful signal: a **filled square inside a circle (stop)** means the
  agent is running and clicking it would interrupt it; a **bare arrow (send)** means it will accept input,
  i.e. the only state worth nudging. Confirm with a blue `Thinking`/`Evaluating`/`Reasoning` spinner, an
  amber dot with `PID: <n>`, or an empty composer plus `Start New Task` and a completed-step banner.
  Text markers (`Delegating work`, `Writing response`, step counters) trail the icon by seconds — use them
  to confirm a reading, never to make it. A scrolled-back transcript carries stale timestamps and is
  indistinguishable from idle — that view will make you nudge a working agent, or reassure the user about
  a stalled one. **A keyword test over transcript text is not a state signal either:** `/working/` matches
  git's own `working tree clean` and `working copy` output, and `/in progress/` matches the agent merely
  *describing* work — one such match reported a finished panel as busy. Match explicit affordances only:
  `Thinking`, a `Cancel (Alt+...)` control, `N background commands running` for busy, versus
  `Task Completed` plus a `Start New Task` button for idle.
- **Resolve the window by title on every run.** PIDs and window ids churn (three different PIDs inside
  one hour); a cached id from a previous session targets nothing and fails silently.
- **Answer the deferral, not "continue".** A mature agent that stopped usually left a *specific*
  decision: push approval for named branches, a file it will not commit because it carries other
  authors' work, a line number to make canonical. Supplying those decisions restarted one panel from
  0/16 to 2/8, and it immediately corrected a wrong claim of mine instead of stalling again. Bare
  "continue" produces another plan-only turn.
- **Foreground click → type → verify → Enter, in that order, and treat the type result as unverified.**
  In an editor webview a background click does not move focus, so typing lands in whichever panel already
  had it; clear a mis-landed message with `ctrl+a`/`delete` and never Enter it. Aim at the **text field,
  left of centre**: the right-hand end of that row is the send/model icon cluster, and a click ~20 px too
  far right types nowhere at all. Some panels stack the field one line **above** their model/orchestrator
  chip row, so a click at or below that chip row opens a model dropdown instead — if one opens, press
  `Escape` only and never arrow-key or Enter inside it. The driver's report (`click sent`, `typed N chars`)
  states what it emitted, not where it landed, so **capture and visually confirm the text sits inside that
  agent's own input box before pressing return**; a blind return sends nothing and leaves the agent idle
  while looking handled. Recipe and measured geometry: `references/gui-panel-injection.md`.
- **A verification capture attached to a focusing click cancels the focus it just set.** Passing `capture_after` (or any post-action screenshot) on the click that focuses a composer returns the webview to whichever pane held focus before, so the typing that follows lands in the other panel although the click itself was correct. Click to focus with no capture, type in a separate call, then capture to verify. A long run of "the click worked but the text arrived in a different panel" reports traced entirely to this one interaction - nothing was ever wrong with the coordinate.
- **Re-measure the composer on every capture; never reuse a coordinate.** In a chat panel that grows and
  shrinks with each run the input row moves 40-60 px between captures, and a coordinate validated two
  runs ago lands on the chip row or the toolbar. Read the box's own edges from the current screenshot
  (for VS Code Copilot Chat the field sits *above* the `+ Agent | <model>` chip row, so chip-row height
  is not the field),  then click. A click that appears to succeed but leaves the text unsent is the
  signature of aiming one row low.
- **Prove focus with a short probe, not with the placeholder.** The placeholder is suggestive but is not a test, and it
  fails in *both* directions: a field can acquire focus and keep showing its unfocused shortcut hint (typing then works
  perfectly, and abandoning it wastes the round), and a click on a sibling panel can leave that hint unchanged because
  focus never moved (typing then lands in whichever panel already had it). Measured: 446 characters and then a
  3-character probe intended for one panel both arrived in a different one, and only the probe revealed it. So after
  aiming, `type` two or three characters, capture, and read **which panel received them**. That is the only
  deterministic answer and it costs one round trip. Clear a mis-landed probe with `ctrl+a`/`delete` immediately — never
  press Enter on text that landed in the wrong panel.
- **Read the composer's own placeholder for a focus shortcut before clicking anything.** Composers advertise
  their focus keybinding in the placeholder text (`... Ctrl Shift M to type`), and that keybinding seats focus
  deterministically while clicking does not: after repeated clicks routed every keystroke into a different panel,
  one `ctrl+shift+m` put the caret exactly where it was aimed and the identical text landed correctly. Order of
  preference is advertised shortcut, then click, then probe-and-retry - and the shortcut is worth hunting for
  because it turns a multi-round failure into one call.
- **A panel whose input will not take focus is a hard blocker, not a coordinate problem.** Some webview inputs accept a
  foreground click, report success, and never take keyboard focus; re-aiming at a neighbouring offset looks productive
  and changes nothing. Once the probe shows the text consistently arriving in a *different* panel, stop aiming and ask
  the user for one real click in that field — after their click the same injection works. Guessing further only risks
  editing something you were not aiming at.
- **The input is the row above the hint text, and the hint line can look exactly like the input.** Composers often render
  a preview or shortcut hint *below* the actual field, so a plausible y one row low types into a label: 556 characters
  went into a hint line and the panel read as dead for over an hour. Aim at the row that shows a caret when clicked,
  confirm with the probe, and never assume the lowest text in the stack is the field.
- **If the panel is showing a SESSION/HISTORY LIST rather than an open conversation, do not click at all.**
  Agent-Manager-style panels render the session list and the open chat in the same screen region, so a coordinate
  carried over from the previous layout lands on **New Session / Fork Session** and spawns an empty session the user
  never asked for — a mess in their workspace that costs more than the nudge was worth. Two guards, both cheap:
  (a) before aiming, confirm a composer placeholder is actually visible on the capture; (b) after any panel-view
  change, discard every remembered coordinate. When the list is up, report and skip — never click to "get back".
- **The window itself resizes, and the panel dividers move with it.** The same window measured 1455x824 and later
  1360x775 inside one session, which moves every panel's x-range as well as every y. So a watcher prompt must not
  hardcode an x for "the middle panel" any more than a y for the composer: locate the panel by its own content
  (placeholder text, `Describe what to build`, a `BLOCK n` heading) and derive both axes from that capture. A prompt
  carrying literal coordinates silently mis-aims the moment the user drags a window edge.
- **Stop escalating after two unconfirmed inputs with no visible change.** A repeated `effect:"unverifiable"` means
  the input is not reaching the widget, and the third attempt is where the damage happens — it is aimed blind at a
  layout you have not re-read. Re-capture, read the state, and if it still looks unchanged, report the blocker rather
  than trying one more offset.
- **A collapsible diff list above the composer is the usual reason the field moves; collapse it and the
  geometry stabilises.** In VS Code Copilot Chat the `N files changed` row expands into a file list that
  pushes the composer down by roughly 65 px, and **every row of that list is itself clickable** - a click
  there opens a diff view instead of focusing the field. Click the chevron at the LEFT of the `N files
  changed` row to collapse it, then re-measure; collapsed, the composer sits just above the
  `+ Agent | <model>` chip row.
- **A full todo counter means finished, not idle.** `Todos (4/4)` beside an arrow-shaped send button is a
  completed objective: a nudge produces a re-summary of work already done. Read the counter before the
  clock, and when it is full issue ONE concrete new objective with a done-condition - or the next backlog
  set - rather than "continue".
- **A single click is often not enough to seat focus - double-click, type, click again, Enter.** With one
  click the text can render in the box while the webview never wires its keydown, so Enter submits
  nothing and the draft sits there indefinitely. Two clicks on the field, the text, then a click that
  re-seats the caret, then Enter is the sequence that submits reliably. The alternative submit is the
  panel's own send button, but see the next rule before aiming anywhere near it.
- **Identify the mic and the send button before aiming at either.** They sit adjacent at the right edge
  of the composer row (roughly 30-40 px apart), and the mic starts dictation the moment it is clicked.
  Treat the last ~100 px of that row as forbidden and submit with the keyboard instead. Blind `Enter`
  is also unsafe while a toolbar button has focus: an unsubmitted draft with a focus ring on `Undo`
  means Enter will undo the agent's pending edits rather than send.
- **If `ctrl+a` + `delete` does not clear a draft, the field has no focus and the chat is blocked** —
  usually by a pending change set (`N files changed` with `Keep`/`Undo`). Resolve it yourself, but only in the
  recoverable direction: **Keep/Accept is permitted** (it preserves the work and unblocks the composer);
  **Undo/Discard/Deny is never yours** (it destroys uncommitted work irreversibly). Re-capture immediately after
  the click: if the bar is still there the click did not take — do not repeat it and do not try the neighbouring
  button. Escalate by routing the work through the message bus (`agent-fleet-comms`) instead of the composer, and
  report the blocked pane together with what you refused to click — **unless the user has explicitly asked you to drive
  the GUI.** A bus message is not compliance with "make these agents work": it moves no cursor, starts no turn, and reads
  to the user as a documented non-action. When the GUI is the mandate, the honest move is to say which pane is
  unreachable and what one real click from them would unblock, not to substitute a channel they rejected. A chat webview is often absent from the
  accessibility tree entirely, so element-index clicking cannot reach it and raw coordinates are the only route —
  which is exactly why the post-click capture, not the click's own success report, is the evidence.
- **The submit control doubles as the interrupt control, so submitting through it mid-run destroys the batch.** The same circular button renders an arrow when idle and a filled square while running; pressing it to send during a live block does not queue the message, it ends the turn and discards the tool run in flight. Submit through the field itself - the panel's own queue affordance, or Enter once focus is proven - and reserve the circle for a capture that shows an arrow. If a turn is killed this way, re-send a resume instruction naming the exact command the agent was running (*"continue the batch you were stopped mid-way through, using the existing runner: <command>"*); it resumes the same batch rather than re-planning the whole objective.
- **Queue by default when the panel renders a queue; do not wait for idle.** This user's standing
  instruction is "queue a message even if they are working": a panel that finishes its current block and
  then stops is precisely the failure being prevented, and waiting for idle means the gap between blocks is
  the one moment you are silent. Where the harness renders an accepted turn as queued (`Steering` in Copilot
  Chat, `Queued Messages` in Zoo Code / Cline, a queued bubble above the Kilo composer), send during the run
  and keep one item in reserve. Confirm acceptance from that queued echo, never from the composer clearing.
  Only a panel with no such affordance should be left until idle.
- **Never auto-approve anything with a side effect or an irreversible consequence.** `Run`/`Deny` for a command
  nobody read, `Allow all` (a standing permission), file-read grants and `Undo`/`Discard` belong to the user. One
  asymmetry is worth encoding, because treating it symmetrically is what produces the punt: **Keep/Accept preserves
  and is recoverable; Undo/Discard destroys and is not.** A blocked composer may therefore be unblocked with Keep
  and never with Undo.

### Give one bounded step, with an artifact and a reply grammar

An open-ended request produces a ten-second paragraph; a bounded step produces a commit. Each injected
message should be ONE step with a mandatory artifact and a fixed reply grammar:

```
STEP <id> DONE: <file path | commit sha | PR number>
STEP <id> BLOCKED: <command> :: <error>
STEP <id> BLOCKED: approval
```

- **Pre-empt the question in the brief itself.** Mature agents end a turn with "should I do X or Y?", which
  reads exactly like idleness and stalls the queue indefinitely. State in the brief: never ask me to choose;
  if two fixes exist, take the one that touches fewer files and say which. Answering a deferral costs a round
  trip; forbidding it costs one clause.
- **One step per turn, plus "do not restate the plan".** Without that clause the artifact for the turn is a
  re-summary of the brief you just wrote.
- **Every step ends in something checkable** — a path, a sha, a PR number — so acceptance never depends on
  trusting the agent's prose. A composer that cleared without the transcript gaining the message is a failed
  send; an artifact you cannot resolve in the commit it names was not delivered.
- **Plan mode is not "work longer" — it is read-only.** Dispatching an execution step to a planning mode blocks
  with `cannot run <cmd> or write non-plan files`, so it trades fast answers for no answers at all. Plan mode
  writes the plan; switch to an implementation mode before sending steps that must produce artifacts
  (mode-switch mechanism: `vscode-panel-cdp-control`).

### Role separation: author → auditor → ONE deployer

When several agents work one repo and results keep getting *described* instead of landed, the fix is not
more nudging — it is assigning roles by **demonstrated delivery record**, and making only one of them able
to write the deployable artifact.

| Role | Owns | Must not |
|---|---|---|
| **Author** | its own note + its own scripts/results | deploy, or edit another agent's file |
| **Auditor** | its audit notes | edit the author's artifact |
| **Sole deployer** | the runner, the merged brief, the commits | change a frozen definition to make a run pass |

Assign the deployer role to whichever agent has actually **landed every commit it promised**, not to the
one with the most interesting hypothesis. Those are routinely different agents: the strongest ideas came
from a panel that twice reported identical detailed numbers with **no artifact on origin at all**, while a
quieter panel shipped every file it said it would. Specifying and executing are separate skills, and
relying on the creative agent to also be the reliable one is how a day produces prose and no diff.

**The handoff note has a required schema, or the deployer rejects it.** Every note carries: exact inputs
(full paths, columns, row counts, date range); the event/signal definition frozen verbatim with what is
included and excluded; the timestamp rule plus the measured lag proving no look-ahead; the matched
benchmark with its variables named; the gates each with a number; the falsifier stated *before* the run;
and the expected MDE at the power actually used. A note missing any section is returned naming the missing
section — which is what stops a status report being mistaken for a spec.

Three rules that keep this from becoming a talking shop:

- **A note without its script is not deployable.** A result whose producing file is absent is withdrawn and
  cited as *talked-without-artifact*, on the record, not quietly re-requested a third time. Ask once, then
  let the absence be the finding.
- **Cap cross-critique at two rounds.** Round 1 authors, round 2 each reads the other's note **from origin**
  (never from chat or memory) and appends verified / believed-wrong / missed. A third round means the
disagreement is no longer empirical, and in that case the deployer ships **the version with the tighter
gate** rather than continuing to negotiate.
- **When the brief and a result disagree, the brief wins and the discrepancy is logged.** The reverse — a
  number bending the spec — is how a frozen definition quietly becomes a fitted one.

**Verify the deployer's own numbers rather than accepting them.** The deployer should report any
discrepancy against the brief explicitly and **must not adjust a filter to reproduce the expected count**;
independently re-count from the artifact (a truthy-flag normalisation over a CSV is enough) and expect
exact agreement — measured: 52 owner-rows, 48 with the flag, 31 clean, reproducing to the digit. When the
deployer reports a count that *cannot* be reproduced from the artifact the brief cites, treat the earlier
figure as the artifact's defect and say so, rather than treating the disagreement as ambiguity.

## Never

- **A timer that types "continue" every N seconds.** It turns a stall into a long loop, burns
  quota, and supplies no information. (A popular VS Code extension does exactly this; replace
  it, don't extend it.) A *state-aware* watcher — capture, classify, nudge only idle panels, stay
  `[SILENT]` when everything is running — is not this pattern: it can decline to act, and proves it by
  producing nothing.
- **Inject while the agent is busy** (spinner, Stop button, streaming response) - the message
  lands mid-turn and derails it.
- **End a turn by asking the user to "say the word".** "Say the word and I'll fire it", "let me know and I'll
  proceed", and "shall I go ahead" defer a decision that is the supervisor's to make, and this user has pushed
  back on that phrasing by name. If the next action is safe, reversible and inside your mandate, do it in the same
  turn, report what you did, and name the one thing that genuinely needs them — a destructive choice, a credential,
  spending their money. **Ownership is deciding, not offering.** The corollary: when a subagent or watcher is the
  designated driver of a window, "I'll fire it when you confirm" is doubly wrong — either fire it or leave it running.
  The same instinct shows up as reporting a gap you could have closed: when a job is missing a working directory, an
  output path, or a schedule, supply one, say what you chose and why — never present the missing field as the reason
  the work cannot be measured. "That job has no workdir so its output is unmeasurable" is a task, not a finding.
- **Treat the agent's own prose as evidence.** It is a claim; the diff, the test exit code, and
  the captured output are evidence. A claimed push is verified with `git ls-remote --heads <remote-url>
  <branch>`: it prints the sha when the branch exists and nothing when it does not, which is the only
  way to tell "committed and pushed" from "described committing and pushing". An agent that reported
  staging seventeen files, committing, and pushing to a new branch was confirmed this way — the branch
  and its sha resolving on the remote is the receipt; the panel showing a successful-looking command
  is not. Two traps sit right beside that receipt:
  **a 422 from the GitHub commits API is not a fabrication verdict** — it rejects short SHAs, so an
  11-char prefix fails for a commit that exists; ask the agent for the full 40-char sha
  (`git rev-parse HEAD`) before judging anything. Then let `git status -sb` name the difference: a branch
  line carrying **no upstream** means the commit is local-only and never pushed, which is a completely
  different finding from an invented hash. And **a token you asked the agent to echo proves delivery, not
  capability** — "reply with X" and getting X back shows the message arrived; a fast (seconds) echo is
  compliance, not work. Test agency with output checkable against ground truth: a command's real result,
  or a file with an unguessable name that must exist in the repo.
  **A delegated child's completion report needs a receipt that could not exist otherwise.** Three
  shapes recur, each with a one-call test: (a) *"pushed to branch X"* — `git ls-remote --heads
  <url> X`; a child citing a green run number on a branch that does not resolve means the work never
  left its sandbox, however real the run. (b) *"opened PR #N"* — a number far below the repo's
  current PR high-water mark names an old, unrelated PR; `gh pr view N --json
  state,author,createdAt` settles it in one call. (c) *"fixed M of N failures"* while its own
  summary still reports the original failing count, or quarantines tests that are not among the
  failures — numbers contradicting each other inside one report is the cheapest refutation there
  is, and it needs no API call at all. (d) *"fixed N producers, 365 tests pass"* is a statement about a
  local tree, not about production: the receipt is the symbol on the default branch, not the test count.
  `git grep -c '<helper-name>' origin/main -- <the files it named>` (or a contents-API fetch of each file)
  returning **0** means the work was never pushed, however green the suite was. Two of four children in one
  batch made exactly this report — a "365 passed" against an uncommitted working tree, and a "460 rows
  purged" whose commit never appeared on `main` (the head was still the parent's). (e) *A cited path that
  does not exist is a fabrication tell*: `workflows/hourly-scan.yml` for `.github/workflows/hourly-scan.yml`
  means the file was never opened. Check one path before investigating anything else. (f) **A landed change
  can still be the wrong change** — re-read the instruction against the diff, not just the diff. A child
  asked to wire a producer that existed chose to retire it instead ("emitter exists, so retire the pod"),
  which would have destroyed the only path to a verdict; the API confirmed the commit, and only the brief
  showed it was wrong. Verify the decision and the delivery separately. (g) **A child cut for looping has
  usually produced usable partial output — read it before paying for a re-run.** A repetition detector
  killed one child mid-stream, and its transcript already held a complete, checkable table beside the
  truncated tail; those rows were salvageable at zero cost, so the run was topped up rather than
  repeated. A failed or cut status is not an empty result: open the child's transcript or saved
  artifact, verify each emitted item against the API, and re-dispatch only the missing part.
  (h) **A child's number is a claim about a file — open the file.** Verdicts arrive with figures
  attached and nothing tying the figure to its source. Measured: a child reported an ML ensemble as
  "MEASURED-EDGE, Sharpe 9.91" while `baseline_metrics.json` in the same repo said **0.051** with a
  29% win rate, n=184. In the same report it graded the overfitting-*measurement tool* and a *ledger
  file* as strategies with edge. Two separate checks, both cheap: recompute every figure against the
  artifact it names, and check the verdict's **category** — a tool, a ledger, or an in-sample backtest
  is not an edge no matter how good its number looks. Sharpe near 10 and a 99% win rate on a
  directional strategy are physically implausible; treat them as a censoring or in-sample defect until
  proven otherwise.
  (i) **Size a fan-out against the provider cap first, and expect partial writes.** Five long child
  tasks on a free model tier all died on the same daily-quota 429 roughly nine minutes in — after each
  had already committed a file to the shared repo, leaving five litter files with one half-written and
  syntactically broken. So: check the route's remaining quota for N tasks rather than one; give every
  child a **unique path it alone may write**; put cleanup in its brief and then verify the cleanup
  happened yourself. When children die, do the slices yourself instead of re-dispatching — the brief
  usually already contains the recipe, and the work is a few API calls.
  **Verify against the API blob, never a local checkout.** A shallow clone's `git fetch` can leave
  `origin/main` behind, so a file you just "verified" is silently the pre-fix version — an entire
  compile check passed against stale sources before it was caught. Fetch the file's content through
  the contents/blobs API at the commit you claim, and compile or grep that. When a child's whole task is three or four API calls, doing
  it yourself beats re-dispatching after a failure; keep delegation for work that genuinely needs
  its own context window.
- **Accept an announced topic or path without reading it back.** Published pointers rot faster than the
  work: the same agents that produce sound analysis announce message-bus topics and artifact paths that do
  not exist. Require the publisher to read its own topic back and match the byte count, and check a cited
  artifact resolves *in the commit it names* (`git cat-file -e <sha>:<path>`), not merely somewhere on the
  branch. A pointer nobody followed is indistinguishable from a missing deliverable.
- **Let an agent place live orders, move money, or handle credentials.** Stop at the boundary and
  ask.

## Verification

Before claiming the session is handled: the acceptance command passes, `git diff` contains only
intended changes, the audit log shows why each injection happened, and any remaining work is
written down with its blocker.

When asked "are you done?", lead with the honest verdict ("no" is a complete sentence) and then a
table of what is verified with the evidence for each row, followed by what continues without you
and when. Never answer with narration of intent; the state of the machine is the answer.
