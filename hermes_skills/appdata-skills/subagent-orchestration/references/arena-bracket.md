# Arena bracket: run an N-competitor tournament with subagents

Turns "give me a few options and I'll pick" into a bracket: N children get the SAME task, attack each
other's solutions, revise, and a judge scores every match on a rubric until one survives. Use when the
deliverable is an open design (a trading strategy, a spec, an architecture) and the user wants the
strongest version rather than a sample of opinions.

## Install (once per host)

`Jakeschincariol/arena-skill` is a Claude Code skill, but only `bracket.py` (stdlib Python) is needed —
it is the tournament state machine; the agent becomes the orchestrator.

```bash
git clone --depth 1 https://github.com/Jakeschincariol/arena-skill.git C:/Users/<user>/repos/arena-skill
python C:/Users/<user>/repos/arena-skill/skills/arena/bracket.py plan --quick   # 16 agents, 91 calls, 16 waves
```

## Setup sequence

1. `mkdir <workdir>/.arena`, write the task to `<workdir>/.arena/task.md`.
2. `python <skill>/bracket.py init --agents N --seed S --task-file .arena/task.md` (run with cwd = workdir; a
   fixed seed makes the cards and pairings reproducible).
3. `bracket.py next` — always drive the loop through this; it reads state from disk and prints the next command.
   It survives compaction because everything lives in `.arena/run-*/arena.json`.
4. `bracket.py prompts spawn` writes one brief per competitor and lists the jobs in waves of 10. Each brief
   already contains the task, the card, the output path and the closing `DONE <id> <words>` line — the child
   only needs to read it.

## Driving waves with delegate_task

One wave = one `delegate_task` call with one task per prompt file, each goal being:

> Read <absolute prompt path> and follow it exactly. It is your whole brief. Write the solution file it names,
> then reply with the single DONE line it specifies. The file on disk is the deliverable, not your reply.

That last clause is not decoration. Measured over one 10-child wave: 4 children answered with the full solution
in their chat message and wrote no file at all — every one of them still reported success. The briefs already say
"write your solution to <path>"; they do not say "do not paste it in your reply", and children optimise for the
visible answer. Put the constraint in EVERY goal and context, then count the artifacts:

```bash
ls .arena/run-*/r0/*.md | wc -l     # must equal the wave size before you run `bracket.py collect`
```

Re-dispatch the missing ids as a fresh wave (same prompt files, goal reworded to "WRITE IT TO DISK at <path> …
the file is the deliverable, not your reply"). Do not transcribe a child's chat answer into the file yourself:
the chat copy is truncated and its code block loses fidelity.

Put the run directory, the "do not write outside the run dir" rule, and "do not ask questions" into every
child's `context` (children share nothing). Then end the turn — the wave returns as one completion unit.
Repeat `bracket.py next` → `prompts <phase>` → one wave per phase.

## Task-file contract that makes the tournament useful

The briefs are only as good as `.arena/task.md`. It needs:

- The hard constraints as a numbered list (universe, inputs, no-lookahead rule, cost model, windows).
- An exact output section list, so judges compare like with like and the parent can parse the winner.
- A machine-checkable artefact: a fixed function signature plus a fenced JSON parameter block. This is what
  turns the winner from prose into something you can backtest or execute.
- "No fabricated results" stated explicitly — competitors have not run anything, and some will invent backtest
  numbers unless told that measured claims must carry a window and a number.

## Grading the result honestly

- Judges score against the task text and never see the cards; a high score means "met the spec", not "works".
- Before quoting the winner, run its `target_weights`-style artefact against real data with the stated costs and
  IS/OOS split. Report the winner's spec and its measured numbers as two separate things.
- A disclosed failure mode is a feature of a good competitor; an undisclosed one is the first thing to test.

## Costs and sizing

16 agents = 4 rounds, 91 sub-agent calls, 16 waves (~30–60 min of wall clock with 10-wide waves).
32 agents = 187 calls; 100 = 595 calls. Start at `--quick` for a first run on a new class of task; raise only
if the 16-way output is too homogeneous to be interesting.

## Use the wave wait to build the harness the winner will need

The parent is idle between waves, and every wave takes minutes. Spend that time on the post-tournament
measurement, because a bracket that ends in an un-runnable answer has produced a preference. Two concrete
preparations, both done before round 1 finishes:

- Confirm the data feed the winner's artefact needs actually works from this host (one cheap call: fetch a
  benchmark series and print row count + first/last date). Discovering the feed is blocked after 91 sub-agent
  calls is the expensive way to learn it.
- Write a generic runner keyed to the task's required signature: load bars -> call `target_weights(...)` on a
  rebalance schedule -> apply the stated cost per side -> report the same statistics the task told the
  competitors to report. Keep the fill convention explicit (signal on close of t, filled at open of t+1) so the
  winner's own lookahead assumption cannot leak into your numbers.

When the winner lands, run it and report the spec and the measured numbers as two separate things — a judge
scores "met the spec", not "works on real data".

## Failure modes

- **The wave returns content instead of files.** 4 of 10 children answered in chat and left no artifact (see the
  wave section). Always `ls` the phase directory and compare the count to the wave size before `collect`.
- A wave child that writes nothing even after the explicit "file is the deliverable" rewrite: `bracket.py check <phase>`
  lists missing outputs. Re-run once; a job that fails twice gets the literal line `NO OUTPUT` and the bracket moves
  on (missing attack = no attacks).
- Children writing outside `.arena/` corrupts the premise of the tournament — put the constraint in every brief
  and check `git status` in a repo working dir afterwards.
- Do not judge a match yourself when a judge child dies; re-run a fresh judge once, then record by hand with
  `bracket.py record` and say so.
