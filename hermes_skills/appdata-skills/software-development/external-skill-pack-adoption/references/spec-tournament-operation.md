# Running a spec tournament (bracket / arena harness)

Depth for packs that make N competitors fight over one open-ended deliverable, then judge the survivors.
Written from a 16-agent ETF-strategy bracket; the mechanics transfer to any "N specs, one winner" task.

## Make the task falsifiable before you start

The bracket only produces something testable if the task text forces it. Require, in the task itself:

- an exact input contract (universe, allowed data columns, a function signature with a docstring naming
  every column);
- numeric-only parameters — no ranges, no "tune as needed", no placeholders;
- an explicit no-lookahead statement (which bar the signal reads, which bar the fill happens on);
- a fixed cost model stated in bps per side, with the round-trip figure spelled out so a competitor cannot
  silently halve it;
- a named benchmark and a pass threshold per statistic, so the survivor can be judged, not admired;
- an explicit ban on inventing measured numbers ("label each claim measured or expected").

Vague task text produces a bracket of plausible prose. The task is the real deliverable of the setup phase.

## Pick debate vs spec tournament

Two different jobs share `bracket.py`. Do not reuse a finished spec run as the answer to the other:

| Job | Task file | Size | After the champion |
| --- | --- | --- | --- |
| Spec tournament | one mechanically testable strategy (signature, costs, benchmark) | `--quick` (16 / 91 calls) only when the user asked for a full arena | extract `## Implementation` and backtest vs the named benchmark |
| Pick debate | one paper candidate from **pasted measured quotes** (session date, closes, RSI, setups). Ban invented prices. SKIP is allowed | `--agents 4` (19 calls, 7 waves) | recheck at the next 09:35 ET session; do not size |

Paste the homework table into `.arena/task.md` so children never fetch dummy data. Init in a *new*
working directory (do not reuse the strategy run folder). `plan --agents 4` before `init`.

When the user says let the others know, publish a retained `notes/<date>/...` plus `mentions/all`
*during* the bracket (path, seed, phase, do-not-size), not after the champion. If they report a
free-LLM router restart, keep in-flight waves on non-router `option`s and do not probe the router
until they say it is up.

## Phase machine

`plan` → `init` (deal N distinct cards, fix a seed) → per round: `prompts spawn|attack|defend|judge` →
launch the listed jobs one wave at a time → `check <phase>` → `collect` → `advance`.

Rules that are not obvious from the CLI help:

- **Wave size is a hard limit on one message, not on the round.** Dispatch 10 jobs, let them finish, then
  the rest. Do not interleave waves across phases.
- **Verify artifacts between phases, not progress reports.** `check <phase>` counts files; a child's `DONE` / `DEFENDED` / `ATTACKED` line proves nothing. Roughly 40% of children return the solution in chat instead of writing it, and a few reply `DONE` with no file. Re-dispatch the missing ones with "the file on disk is the deliverable, do not paste it into your reply".
- **Defend writes TWO files.** `check defend` fails if `*.defense.md` is missing even when `*.solution.md` exists. Re-dispatch that one job with "write BOTH files the brief names"; do not re-run the whole wave. If `write_file` refuses to overwrite an existing solution, tell the child to write only the missing `defense.md`.
- **A 20-byte `NO ATTACKS RECEIVED` defense is valid only when the paired attack file is empty or the attacker reported 0 issues.** Confirm `*.attack.md` exists and has content before treating a tiny defense as a clean pass.
- **A spawn 429 is a missing file, not a dead round.** Re-dispatch only the missing competitor on a different
  `option` immediately. Do not wait for the failed provider or re-run the whole wave.
- **An idle child with no tool lines after kickoff is stuck.** Steer it with the exact solution path from the
  brief (`Write …\r0\a00N.md`). If still no file, stop it and spawn a replacement on another model. Do not
  wait many minutes on a blank transcript.
- **Phase ordering hazard: a defense can be written before its attack exists.** When an attack and a defend
  job for the same competitor land in the same batch, the defender sees no attack file and dutifully writes
  `NO ATTACKS RECEIVED` — which then scores as a clean defense. Confirm every `*.attack.md` exists before
  dispatching any defend job for that match, and re-run defenses after late attacks arrive.
- **`collect` accepts incomplete score pairs** and falls back to the judge's pick. Read the collected line;
  if it shows `scores incomplete` or a missing side, the judge wrote a verdict the parser could not read.
- **A missing verdict silently blocks `advance`.** One unread `*.verdict.json` leaves the round "not all
  recorded"; re-dispatch just that judge rather than re-running the round.

## Judge scores are not edge

Judges score against the task text: completeness, specificity, no lookahead, verified inputs. That is a
useful filter and a terrible predictor of returns. Expect the top-seeded specs to be near-identical ideas
with different windows (in one run, five of eight survivors were the same momentum rotation at 20/63/126/252
days), and expect the OOS spread between them to be window choice, not skill.

So: after the bracket closes, extract and execute every survivor before repeating the ranking.

## What the attack round actually catches

The valuable output is the failure class the attackers converge on, not the winner. In one run it was
liquidity asserted but never measured — every loser claimed a dollar-volume floor it had not checked, and
that was the fatal in half the matches. Report that pattern; it is transferable to the next spec.

Corollary for your own specs: any invariant the task states (a liquidity floor, a minimum sample, a cost
assumption) must appear as executable code in the implementation block, not only as prose. Attackers find
prose-only invariants every time, and they are right to.

## After the final

1. Extract the `## Implementation` code block from the winner and run it. Expect some survivors to have
   lost the block entirely during a revision round, or to crash on the input type the task specified.
   Both are real defects the judge missed; report them as such rather than hand-fixing quietly.
2. Backtest against a named benchmark in the same windows. A survivor that returns two-thirds of the
   benchmark's CAGR for three-quarters of its drawdown is a risk-control result, not an edge, and should be
   described that way.
3. Only then say whether anything is worth adopting. "The bracket picked a winner and the winner loses to
   buy-and-hold" is a successful, honest outcome.
