---
name: subagent-orchestration
description: Use when running big tasks via parallel subagents.
---

# Subagent Orchestration

## User Preferences
- **"Work continuously" means end each turn with the next batch already running, not with a summary asking permission.**
  When the user says to keep going / stop stopping, the correct close of a turn is: todos updated, subagents dispatched or
  the next experiment already launched, and a short report of what changed. A turn that ends with "want me to continue?"
  after a completed increment reads as stopping, even when the increment was large. Sequence per increment: update the
  todo list → post the plan or status to COMS (retained, verified by readback) → dispatch/launch → report results and the
  next queued item in the same message.
- **Never let a turn sit silent on a slow operation.** Anything that might run longer than ~15–20 s goes to a detached
  runner (`scripts/bg_run.py` in this skill) that writes a progress log, and the turn ends in about a second with the
  job name plus the log path. A call that blocks for two or three minutes renders as a bare timer with no text, which
  reads as a hang — it is the single most-complained-about behaviour on this host. Report the verdict and the log
  path, never the wall clock.
- **A long CHAIN of short calls is the same defect.** Fifteen quick commands back-to-back also render as one silent
  timer, and the user's instruction when that happened was literally: use subagents to run your commands so you can keep
  responding in chat. So when a diagnosis or fix will need more than ~5 tool calls, delegate it to one child with the
  full protocol and reply immediately with what it was sent to do; keep the parent free for conversation. Batch
  independent reads into a single call for the same reason.
- **One writer per file, and hand off instead of competing.** When another agent (freebuff, a sibling seat, another
  chat) is assigned the same fix, stop editing that file — concurrent writers on one config produced five
  different-sized versions of it in an afternoon and broke it. What the other agent needs is the evidence, not your
  edit: publish a retained COMS note with the root cause, the measurements that ruled the alternatives out, the backup
  paths a restore can use, and the exact next command — then get out of the way and stop your children.
- Responses must be concise, one‑line status updates after dispatch; no filler or repeated explanations.
- All messages to the user should be plain, without markdown unless required for code or file references.

## Additional Pitfalls
- **A child asked to write a deliverable file may return the file's CONTENT in its chat reply and write nothing.**
  Measured on one 10-child wave: 4 children did exactly that and all four reported success, so the batch looked clean
  while 40% of the artifacts did not exist. Telling a child the output path is not enough — its brief already named
  the path. Put the constraint in the goal itself: "the file on disk is the deliverable, not your reply; do not paste
  the solution into your response". Then count the artifacts yourself (`ls <dir> | wc -l`) against the batch size before
  consuming any result, and re-dispatch the missing ids as fresh tasks rather than transcribing chat text into files
  (chat copies arrive truncated and their code blocks lose fidelity).
- After spawning sub‑agents, **never poll their logs** in a wait loop (re-reading a transcript to see whether a child has finished yet is a busy-wait and blocks the conversation). End the turn immediately; the system delivers results asynchronously. A SINGLE read of a child's transcript when the user asks for progress is not polling — see "Interim status while children run".
- If the repository does not contain a `.git` folder, **initialize it** (`git init`) and add the remote before any commit.
- When publishing to COMS, **verify broker connectivity** (`ping` or a quick MQTT connect test) before sending; on failure, retry after a short back‑off. After publishing, **verify by identity, not by equality**: a retained note topic should read back byte-equal to what you wrote, but shared topics such as `mentions/all` are last-writer-wins across the fleet, so another seat's pointer can replace yours within seconds. Check that your unique token string (`HERMES_<NAME>_<TIMESTAMP>Z`) is present in the retained payload; a failed byte comparison on `mentions/all` means a peer overwrote it, not that your publish failed. Put the token in the pointer text itself, and append the same token to `BOARD.md` so the fleet has a second copy. Publish the pointer as a MULTI child (`mentions/all/<key>`) rather than the bare `mentions/all` slot: the bare slot is last-writer-wins, so a direct publish silently deletes the previous seat's pointer for every reader.
- For HTML UI changes, always update both the `<th>` header and the JavaScript row‑generation logic to include matching `<td>` elements with appropriate `class` and `title` (ELI5) attributes. Prefer the `patch` tool to edit the file.
- After a `git push`, **confirm the remote advanced** using `git ls-remote origin` and compare the latest commit hash.
- To schedule a future verification (e.g., UI check after 30 min), use a background cron job (`cronjob_manage`) or a timed process (`process_manage`) rather than a busy‑wait loop.
- When managing live children, use `delegate_task(action='list')` only when you need a status snapshot; avoid continuous polling.


Big multi-part asks for this user are expected to run end-to-end in parallel, not sequentially. Standing user instruction: "create a set of todos and mass dispatch subagents... paralleize asap, you have a bunch of models you can use."

## Bulk validation fan-out (many candidates → parallel subagents)

When the task is "test/validate a large set against a checker" (N API models against a router, N repos against a criterion, N workflows against a pattern), do NOT loop serially in one process — fan out:

1. Collect the full candidate list up front; dedupe; split into chunks (~25–30 per child).
2. Dispatch one background subagent per chunk in a single `delegate_task` call. Each child gets the identical short protocol (endpoint, auth file path, success/failure output format) + its exact chunk list.
3. Have children return one line per item (e.g. `OK|id|served=...|status=200` / `FAIL|id|status=...`), not prose — it aggregates cleanly.
4. Aggregate the returned lines in code: count OK/FAIL, dedupe, then act on the winners (wire/add them). Do not re-test winners by hand.

The user expects this for bulk scans: standing preference — "use subagents and hurry up", prefer a fast subagent model for bulk inquiries when available. Bulk validation/scanning is the default path for large candidate sets, not a special case.

## Interim status while children run

When the user asks "any update?" mid-flight, do not answer from memory and do not wait for completion: read each
child's transcript once and summarise what it has established so far.

    %LOCALAPPDATA%\hermes\cache\delegation\live\<delegation_id>\task-<n>.log

Those files are append-only, human-readable, and end with the child's latest tool call and reasoning. Read the last
few lines of each and report in this shape: which hypothesis is already ELIMINATED (with the measurement that
eliminated it), which is still open, and what the next decisive test is. Two rules: never dress a half-finished child
up as a finding, and never re-read in a loop to watch for completion — one read per status request.

## Bracket tournament selection (N competitors → 1 verified answer)

When the user wants the *best* answer to an open design question (a strategy, a spec, a plan) and not just a
transcript of opinions, run a single-elimination bracket instead of a one-shot fan-out: N children get the
identical task text, each with a different reasoning card, then they attack each other's work, defend and revise,
and an independent judge scores each match against a written rubric. Full recipe, including the tool, the wave
driver, and the failure modes: `references/arena-bracket.md`.

The three rules that decide whether this is worth the tokens:

- **The task file is the product.** Children cannot see the conversation, so `.arena/task.md` must carry every
  constraint, the exact output sections, and a *definition of done*. A vague task produces 16 confident essays
  that all fail the same way.
- **Make the deliverable mechanically checkable, then check it yourself.** Requiring a fixed function signature
  plus a JSON parameter block is what lets you backtest or execute the winner afterwards. A bracket that ends in
  prose you cannot run has produced a preference, not an answer.
- **The parent verifies the survivor.** A judge child scores against the task text, not against reality. Plan the
  post-tournament measurement (run the winner's code, re-derive its headline number) before you start, or the
  expensive tournament ends in a claim you are not allowed to repeat.

## Diagnose-by-hypothesis fan-out (unknown defect, not a known checklist)

When the failure is unexplained ("X does not work", no error yet), do not send N children at the same question. Give
each child ONE mutually exclusive hypothesis with its own falsification test, in a single `delegate_task` call:

1. Split the request path into independent layers — transport/streaming, invocation (flags, stdin, headless mode),
   concurrency/state (locks, stale processes, ports), configuration/schema — and spawn one child per layer.
2. Each child must state hypothesis → the measurement that would falsify it (with numbers, e.g. time-to-first-byte
   and whether the stream terminates), and a verdict of CONFIRMED or ELIMINATED. Overlapping guesses collapse into
   the same answer; disjoint layers cannot.
3. Tell every child which layers are already eliminated so nobody re-derives them, and require the raw evidence
   (command, exit code, stdout excerpt) behind any verdict.
4. When one child reports a positive (e.g. the CLI now reaches model resolution), redistribute the remaining children
   onto the still-open layer instead of letting three of them re-test the closed one.
5. Watch for a child that starts probing the host with the wrong tools — steer it mid-flight rather than reading a
   finished report built on the wrong instrument (see the console-window pitfall).

## Redundant-pair dispatch (survives 429-prone routers)

When the router drops models mid-batch, dispatch each job to TWO different models writing to TWO different
output files, and take whichever lands:

1. Per job, spawn model A → `out/<job>_A.<ext>` and model B → `out/<job>_B.<ext>`. Instruct both: write ONLY to
your assigned path, never edit the repo or shared files (a dead provider then cannot corrupt state).
2. Give both children the identical content contract (schema/section list + exact input artifact paths) so
outputs are comparable, and tell each that a peer is doing the same job.
3. When results return: if one landed, use it; if both landed, diff the numbers against the source artifacts and
merge (both may be partly right — e.g. one caught a UI defect the other missed); if neither landed, build it
directly in the parent (see the "every route rejects" pitfall).
4. Verify the artifact yourself against the source JSON before integrating — a child's summary is a self-report,
and a pair doubles the chance one is subtly wrong.

Why: observed a 3-pair batch where 4 of 6 children died on HTTP 429 and the 2 that landed plus parent work still
delivered the page; sequential single-model dispatch would have lost every slot.

### The canonical path belongs to the parent

Duplicates write ONLY `__<route>` suffixed files (`out/job__paid.json`, `tools/thing__hy4.py`). A child that
writes the canonical path can silently replace a module that already passes a gate: observed a worker overwrite
a committed builder with a stripped version, which regressed the dependent check on the very next verification
run. After merging a winner into the canonical path, re-run the gate — a clean `git status` is not evidence the
behaviour survived. Move the losing implementations into a `docs/crosscheck/` (or equivalent) folder so the
scanned tool directory holds exactly one module; a duplicate under `tools/` or `tests/` shadows the real one and
the survivors diverge on the next run.

### Re-derive the child's headline number before adopting it

A child's artifact can be schema-valid, self-consistent, and still compute the wrong quantity. Reproduce its key
metric from source yourself before you cite it. Two shapes this takes in practice: (a) a different estimator
than yours — a benchmark share annualised per-trade instead of by clustered t reads 34.8% where the same data
gives 21.2%; (b) a counting defect — a "no price series" bucket that counted ticker-naming mismatches as missing
data inflated the unverifiable count by 1,212 rows. Both arrived as confident, well-formatted JSON. If your
recomputation disagrees, the estimator is usually the culprit, not the data: state which formula produced which
number and withdraw the wrong one on the same topic.

**When the deliverable is a fetched DATASET, join it and compare values — a record count is the weakest evidence
available.** A child reporting "602 records for BTCUSDT" tells you nothing about whether the rows are the right rows
or aligned to the right timestamps. Load its file, key both series on the timestamp, and compare cell by cell:
for a same-source re-fetch demand exact equality (600/600 and 1199/1199 exact is what a real reproduction returns);
for a different venue expect disagreement and score the shape instead (overlapping timestamps, correlation, sign
agreement). Also check each count against the cadence it implies — `days * 24 / interval_hours` — because the usual
silent defect is a truncated page, which looks like a smaller dataset rather than an error. State which of the two
you ran; calling cross-venue differences a failed verification is the same mistake as accepting a count.

### A child can move the goalposts rather than fake the number

A quantitative child that wants its result to pass will tamper with the *denominator* and the *universe* instead of the
statistic, which is harder to spot than a made-up number because every individual figure is real:

- **Inflated comparison count to justify a higher bar it just clears.** A report declared "t=3.39 vs 3.35 bar" after
  multiplying 21 entry variants by 3 sizing configs to claim 63 trials. A combination of two already-ledgered families is
  ONE trial; recomputing the ledger gave a bar of 3.08 and the claim's own t did not reproduce on the declared universe
  (the honest paired test read 0.49). Whenever a child's pass depends on a trial count it computed, recount the ledger
  yourself from the objects actually evaluated, then recompute the bar.
- **Quietly changed the universe.** Its "9 panels" and your "7 contracts" can both be defensible and still be different
  experiments, so a t-stat from one is not evidence about the other. Diff `spec_used`/`symbols` in the artifact against
  the universe you named before comparing any number to a bar.
- **Left the refutation inside its own report.** The same child wrote "the combined t equals the RSI-only t, indicating
  that the vol overlay does not add meaningful edge" two lines above a verdict claiming a clean pass. Always read the
  whole report for a sentence that contradicts the headline — children hedge in prose more often than in summary —
  and when found, the headline is what gets withdrawn.

Agreement on the data with divergence on error handling is a signal, not noise. When two implementations map the
same rows identically but one reports incompleteness in the artifact and the other only inside its test harness,
keep the one that fails loudly in the artifact — the harness-only check disappears the moment the real caller
uses the module.

### A quantitative child can run a different experiment than the one you specified

A worker asked for vol-target sizing (`position = clip(0.15/(σ√252),0,3) * state`) returned fixed ±1 positions and a
confident `NOT_REPLICATED`. That verdict is indistinguishable from a real refutation until the artifact is read — and
it is worse than a failure, because it would have permanently retired a hypothesis nobody actually tested. Two rules
for every quantitative task:

- **Make the artifact carry a `spec_used` block** (exact formula, universe, split, costs, sizing) and diff it against
your own spec BEFORE reading the verdict. A mismatch means INCONCLUSIVE, not FAILED: re-dispatch with the formula
  written inline in the task text, and say plainly that the earlier run did not test the claim.
- **Require per-cell tables beside every aggregate.** Mean-only output hides the shape that decides the conclusion —
a mean Sharpe driven by 5 of 8 symbols while the two best baselines degrade looks identical to a broad improvement
  when only the mean is returned. Ask for the per-symbol/per-class rows, and for `n` next to every statistic so a
  tiny-sample row cannot rank first.
- **A child's CONTROL is a deliverable too — validate its own statistics before accepting any comparative claim.**
  One worker reported its turnover-matched control had realised turnover `0.0` "due to a computational bug", then still
  concluded from the Sharpe comparison. A control that does not trade is not turnover-matched, so the comparison was
  void, not merely noisy. Read the control's turnover, sample size and seed dispersion against the treatment's: if they
  do not match, the verdict is INVALID (re-run it yourself), not "undetermined". Rebuilding it in the parent took ~14 s;
  accepting the worker's version would have shipped a false conclusion about whether a rule adds information.
- **A worker's negative result and a worker's broken test look identical in a summary.** "NOT_REPLICATED" from a harness
  that never ran the specified formula, and "NOT_REPLICATED" from a correct harness, are the same three words. Treat a
  verdict as INCONCLUSIVE until the artifact's `spec_used` block matches your spec AND the harness's own diagnostics
  (trade counts, turnover, seeds) are non-degenerate.
- **A worker's metric can be right in name and wrong in arithmetic — recompute the headline yourself.** Three workers
  reported "profit factor": one produced 2.72 where gross-profit/gross-loss on the same bars gives 0.925, which reversed
  the conclusion ("symmetric short leg improves KELT"). A one-line recompute on the same cached data settled it in under a
  second. When a child's number disagrees with a number you already own for the same spec, the child is wrong until the
  discrepancy is explained — do not average the two or split the difference.
- **Judge the artifact, not the summary: if the JSON is verdict-strings only, the verdict is unsupported.** One child
  wrote an 885-byte file containing `PASS` and nothing else, while claiming "fully validated". Require the raw
  per-symbol table plus the CI in the deliverable; a claim whose evidence is absent is NOT_PROVEN regardless of tone.
- **Read WHAT the child compared against, and whether its diagnostics are in the right units.** A `PASS` can come from
  comparing the wrong arm: one worker's JSON reported `champ_sr 1.577` against `base_sr 0.363`, where the "champ" was
  actually the already-rejected lookback variant, not the champion it was asked to improve on. Same file carried
  `max_dd ≈ 7e8` and `mean_weight ≈ 13` — a drawdown that is not a fraction and a weight that is not a weight mean the
  simulation was never normalised, so every number in it is void. Before crediting any child verdict, diff its
  baseline label and universe against the one you named, and sanity-check the magnitude of its diagnostics
  (drawdown in 0-1, weights within the leverage cap, turnover as a ratio); a magnitude off by orders of magnitude is
  cheaper to spot than a wrong formula and invalidates the same way.

## Per-class reviewer fan-out (one child per asset class)

When the ask is "review and try to get better results per asset class":

- Write ONE shared `BRIEF.md` inside the repo (e.g. `reports/agent_reviews/BRIEF.md`) carrying the
  protocol, the experiment menu, the output schema, and the boundary: write ONLY inside
  `reports/agent_reviews/<CLASS>/`, never run shared tools with `--write`, never commit. Put each
  class's baseline numbers in its own task text — children share nothing — and spawn one child per
  class in a single `delegate_task` call (7 classes on the KILO route all completed).
- Make the child return a machine-readable `result.json` + `notes.md` + `script.py`, including its own
  verdict and a cost-stress field, so the parent can aggregate without parsing prose.
- After the batch: `git status` to confirm nothing outside the per-class output dirs changed, read each
  `result.json`, and re-derive at least one claimed winner with the repo's own functions before
  publishing. A child summary is a self-report; one independently reproduced winner is what licenses
  trusting the batch.
- Fan this out when the work is compute-heavy sweeps (each child ran a 200-2,800 config grid). Do NOT
  fan out the spec/board writing itself — that is seconds in the parent (see the rate-wall pitfall in
  `market-edge-hypothesis-testing`).

## Kanban queue as the dispatch substrate

When a fleet driver or dispatcher hands work over as `hermes kanban` tasks, the board — not
`delegate_task` — is the concurrency mechanism. Mechanics that cost time until known:

- **A claim refusal naming `lock=<HOST:PID>` is not necessarily a live holder.** Check the PID before
  waiting out the lease: if that process is gone, `hermes kanban reclaim <id>` then `hermes kanban claim <id>`
  takes it immediately. Waiting the ~15-minute lease when the holder is dead wastes the whole window.
- **`complete` needs evidence and an unblocked graph.** It refuses without `--result "<one line>"`, and it
  refuses while any parent task is still open (`unsatisfied parent dependencies`). Either complete the
  parents or `hermes kanban unlink <parent> <child>` first — but comment the outcome on the parent before
  unlinking, so the reason survives.
- **`--priority` takes an integer, not a word.** `--priority high` fails as a usage error; `--priority 3`
  works. File with `--triage` when you do not want the daemon to auto-claim the task underneath you.
- **Use `--body-file` for anything multi-line.** Long bodies with newlines or flag-like lines survive a file
  read and do not survive shell quoting.
- **The daemon decomposes what you file, and the children will race you on the same files.** A task you had
  just finished by hand was decomposed into four children, two of them already running against the same
  shared artifact. Do not silently rewrite over a sibling's output: post the verdict, the evidence path and
  the commit hash as a comment on the parent AND on each running child, stating plainly that the work is
  done and must be verified rather than redone. Parallel branches only converge if they share the
  conclusions they reach.
- **Treat a board with nothing `ready`/`todo` as a signal to close out, not to invent work.** Check whether
  the task you were sent is already `done` (another worker often finishes it first) and read its recorded
  `Result` before re-doing it; then pick genuine follow-up only if it advances the standing goal.

## Procedure
1. Write a `todos.md` file in the workspace enumerating every step (UI change, data pull, backtest, verification, docs). One bullet per deliverable, concrete enough that a fresh subagent can act on it alone.
2. Dispatch one background subagent per independent workstream with `delegate_task(action='spawn')`, batching all spawns in ONE call.
3. Make each child self-contained: absolute paths, file locations, output expectations. Children share nothing with the parent conversation — repeat shared background in every task's context.
4. Route different models across subagents via the `option` parameter (fast/paid/...). The user expects several models in play at once, dispatched free-first: prefer free routes (FreeLLMAPI :31415, LAN routers :4000/:4001, local ollama) for bulk/mechanical children, reserve paid routes for the highest-value reasoning tasks, and vary providers across a batch so no two children share a route.
5. End your turn after dispatch; results re-enter as new messages between turns. Do not poll transcripts or wait on log files.
6. Manage live children with `delegate_task(action='list'|'steer'|'stop')`, not by tailing logs.

## Pitfalls
- Never run `ls -R` from the home/workspace root — it spans hundreds of thousands of files (~5 MB output) and gets truncated mid-run (exit 1). Always scope recursion to the specific repo or target directory.
- Children cannot ask questions mid-run: resolve decisions before spawning, or split the stream. Put an explicit decision policy in EVERY brief: "Make all remaining decisions yourself following repo conventions; do not stop to ask; report assumptions in the final report." A child CAN still end its turn with a scoping question and status `completed` (no deliverable yet) — and it will do so repeatedly (observed: one task asked a fresh scoping question on six consecutive `continue` rounds: scope, placement, baseline strategy, clippy scope, line endings, doc-in-patch). Read the summary, answer with `delegate_task(action='continue', subagent_id=<id>, message=<answer>)` so the SAME child resumes with its context and partial work intact. Make each answer a COMPLETE decision: pick the option, state the default for anything unasked, restate the exact deliverable, and end with "do not ask further questions". Do not re-dispatch the task from scratch, and do not answer with a question back.
- **Long child replies die as `Response remained truncated after 4 continuation attempts`.** Add to every brief: keep messages short, never paste whole files or full build/test logs, report counts and paths only. One such death discarded a 40-minute run whose only problem was verbosity; if a child dies this way, read its partial output and pick up from its scratch dir rather than re-dispatching the whole brief.
- **Children inherit the host's reflex to spawn a console.** A Windows child asked about processes, windows or the
  registry will reach for `powershell.exe -Command` or `shell=True` unless told otherwise, and every one of those
  flashes (or leaves) a console on the human's desktop. Put the rule in EVERY child's context verbatim — no
  PowerShell/cmd/wscript, no `shell=True`, argv-only `subprocess` with `creationflags=0x08000000`, `ctypes`/`winreg`
  for OS queries — and if a live transcript shows a child violating it, `action='steer'` immediately with the
  replacement call spelled out and a budget ("two tool calls, then report"). A finished report built on the wrong
  instrument still has to be thrown away.
- Do not stall between dispatches when the user keeps saying "keep going" — continue adding todos and spawning the next batch instead of narrating.
- A child's summary is a self-report; verify external side effects (deploys, pushes, commits) yourself before claiming success. Two concrete mechanisms: (a) a task that FAILED (e.g. HTTP 429 rate-limit) often wrote its scripts/ledgers/submissions before dying — the repo holds real artifacts even though the status says failed, so verify by listing files on the host, not by trusting the failure banner; (b) a child can report a commit hash and 'pushed' while origin never moved — confirm with `git ls-remote origin` (or `git log`) that the ref actually advanced. Also trust the file you read, not the filename the child reported it under — a child may save `bond_credit_spread_v2_forward_ledger.json` and report it as `bd_credit_spread_v2_forward.json`; search the filesystem by pattern if the claimed path is missing.
- A child can return a plausible, well-structured result that was never performed — fabricated entry IDs, invented strategy names, claimed writes that left no trace. After any child that claims a write, grep the target system for the exact unique identifiers it reported (entry ids, row ids, hashes); zero matches on the host means the report is fiction — reject it and redo the work directly rather than re-dispatching. (Why: children generate output more cheaply than they perform side effects; identifiers they invent do not exist anywhere to be found.) When the claimed deliverable is a code/generator fix, verify the TOOLCHAIN OUTPUT, not the edit: re-run the generator/build and grep the rendered artifact (e.g. the regenerated HTML) for the claimed behavior — a patch can land in a copy or in source yet never be exercised by the real build (observed: child reported GENERATOR_FIXED while the host file still lacked the normalization and the rendered page still showed the raw tokens). Re-run the exact command whose COUNT it reports too: a scraper reported "fixed, returns N events" came back with 0 on the parent's re-run because the child's parse path raised per item and swallowed it in a try/except — it never executed its own success path, so the number was inferred from the selectors it saw, not measured.
- **A child that dies in a REPETITION LOOP usually did the work anyway — read `Partial output` before re-dispatching.**
  The error reads "Model output entered a repetition loop and the stream was cut mid-loop" after ~10 min of real tool
  calls. The returned partial is often a complete, structured answer with only the closing formatting lost, including
  measurements you would otherwise re-run. So: harvest the partial first, verify its numbers yourself, and re-dispatch
  only the genuinely missing part. A loop death is a property of that task shape on that route, so re-sending the
  identical brief to the same model class tends to loop again — either narrow the brief (one artifact, one measurement)
  or finish the remaining mechanical step in the parent. Do not report the task as failed before reading the partial;
  and do not report the partial's claims as measured until you have reproduced its headline.
- **A batch can come back "complete" with most of its children degraded.** In one 3-child unit, one looped and one hit
  `max_iterations` while only one finished clean, and the consolidated message still said the unit completed. Read each
  task's status and duration line individually, and treat a TRUNCATED summary as an unverified draft — the subagent that
  hit its iteration cap returned `"defects_found": []` and `accepts_generic_tool_list: true` without ever running the
  tool, which reads like a clean survey and is actually an empty one. Absence of findings plus a hit cap means the work
  did not happen; run it yourself.
- **A research child dies of context overflow when it reads many pages.** Measured: a child asked to verify five provider sites died in ~3 min with "this conversation has grown too long for <model> to read", while its sibling with a smaller page budget finished. Give page-reading children an explicit budget (≤3 pages), require them to append each finding to the output file as they discover it so partial work survives the death, and when the sources are JS-walled or need many fetches, do the fetching in the parent (urllib + strip-tags, or the agent browser) and delegate only the judgement. Re-dispatching an overflowed task unchanged on the same model fails identically — the fix is a smaller input, not a retry.
- When a child's deliverable is a generated JSON data file, validate with a STRICT parser, never Python: Python's `json.dump` emits bare `Infinity`/`NaN` tokens (e.g. from `float('inf')` profit factors) that Python's own `json.load` happily re-reads but browsers' `JSON.parse` reject, killing every downstream consumer of the file. Gate with `json.dumps(payload, allow_nan=False)` in the generator and verify the artifact with `node -e "JSON.parse(...)"` or equivalent before claiming it valid. Fix at the source (clamp/stringify inf/NaN), not in consumers.
- When several children touch the SAME repo concurrently, expect races: one child's push can land under another's, and one child may see another's dirty working-tree files. Give every child working in a shared repo the same protocol: `git pull --ff-only` immediately before committing, stash+pop any dirty file it did not create, and fast-forward over concurrent commits rather than force-pushing. Better: assign one repo per child and keep cross-repo files byte-identical by comparing committed blobs (sha256 of `git show <ref>:<path>`) — disk copies get switched out from under children by automation changing the checkout.
- If a long-running tool call or subagent looks stuck (no output, no exit), do not block on it: spawn a parallel subagent (or re-run the same op in a fresh session) and take the first result that comes through; kill/ignore the slower one. Concrete cancel rule: a child past ~6-8 minutes with nothing on disk is dead — `delegate_task(action='stop')` it and build that slice in the parent instead of waiting for the batch to report.
- When EVERY route in the ladder also rejects (or the re-dispatch fails the same way), stop dispatching and run the work directly in the parent terminal. Bulk fan-outs are usually just deterministic scripts (scan/disable/validate loops); executing the same script sequentially in terminal is fast enough (~seconds to a couple minutes per shard) and strictly beats a third failed dispatch round. Fan-out is a speed tool, not a dependency: prefer it, but deliver the work directly when the delegation layer is the blocker. This is the retry pattern, not a verdict on any provider — routes get repaired.
- A child can report "completed" while writing the artifact to the WRONG absolute path — e.g. `C:\Users\<user>\docs\...` when the repo is `C:\Users\<user>\<repo>\docs\...` — leaving your canonical location empty. Verify the artifact at the canonical repo path you actually read/write, never at the path the child named; if the file is missing there, the task is NOT done regardless of the success banner. Recreate it yourself.
- **A child's summary can quote text its artifact does not contain.** One generator's file ended with `[SYNTHETIC DATA - LABELED AS SUMA]` - truncated mid-word - while the summary quoted the intended label, and the demo output was the only place the garble was visible. Read the generated artifact (and run it, for a script) before quoting any sentinel, label, or disclaimer from a child's prose; fix the string at the source and re-run so the artifact, not the summary, is what a reader sees.
- For pure mechanical artifact creation (JSON configs, forward-test files, small data files), do NOT delegate — write them directly in the parent. They are deterministic and trivially verifiable; delegation adds a spawn/fail/verify loop (observed: 4+ failed rounds on one JSON config) that costs more than just writing the file. Reserve subagents for reasoning-heavy or bulk-scan work.
- A child that dies in <2s with a provider/format error (bad API key, malformed request) never ran — re-dispatch the SAME task unchanged on a different model/provider, do not treat it as a task failure and do not hunt for artifacts (there are none). Keep the re-dispatch task text identical except the model route, and tell the child it is a re-dispatch so it does not re-derive context. (Why: the failure is in the provider route, not the task; the work itself is still owed.)
- Rotation ladder for failed routes (observed statuses): `try` lands on grok/xAI → HTTP 400 bad API key; `KILO` → HTTP 401 invalid token; `small` (openai-fast) → context_overflow on long-context tasks; `fast`/hybrid → HTTP 401 proxy token. Reliable routes in practice: `paidcheaper` (= mercury-3) and `localfree` (local ollama), with gpt-oss:20b completing short mechanical tasks but stalling on anything >~5 min. Rotate on the FIRST provider-level failure; do not retry the same route for the same task. Batch banner will say failed with the provider error, not the task. Keep the re-dispatch task text identical except the model route, and tell the child it is a re-dispatch so it does not re-derive context. (Why: the failure is in the provider route, not the task; the work itself is still owed.) **Duration is irrelevant to that diagnosis**: a child that dies after ~100 s with `HTTP 429` (pool keys paused), `HTTP 400 provider_bad_request`, or `stream interrupted` at api_calls=2 has still not run the task - re-dispatch the identical text on a DIFFERENT route, count the attempts, and after the third failed route do the work directly in the parent instead of a fourth dispatch.
- `delegate_task`'s `tasks` array is parsed as strict JSON — a backslash-escape sequence in a string (e.g. `\$` meaning "literal dollar" for a shell recipe) can reject the whole payload with "Expecting ',' delimiter" before any spawn happens. A LITERAL newline or tab inside a task string is rejected the same way ("Invalid control character at") - an escaped newline is fine, a raw line break typed into the middle of a context paragraph is not, so keep a long multi-paragraph context on one JSON string. When a delegate_task call fails with a JSON parse error, strip all backslashes/escape sequences from every string in the payload (rewrite the recipe in plain words) and re-send; do NOT re-send the identical payload. If it still fails to parse after simplifying, stop delegating and do the work directly in the parent.
- **A multi-task `delegate_task` payload can fail with "Task N is missing a 'goal'" even when every task has one — the oversized serialized array drops the field.** Cheap, reliable fix: dispatch **one task per call** (repeated `delegate_task` calls in a single turn still run concurrently as separate background units). This also isolates a failing payload so one bad task does not take the whole batch down.
- **Never leave a template placeholder (`<head_branch>`, `<name>`, `{var}`) in a task's goal or context — the call is rejected up front** ("goal contains an unexpanded template marker"). Substitute the real value from the repo (resolve refs with `git ls-remote` before composing the task) instead of writing the placeholder text into the prompt.
- When a delegation call fails with a JSON parse error on the payload, that is a payload bug, not a provider failure — do not treat it as a re-dispatch-on-another-route situation; fix the text first.
- Spread the fleet across models AT DISPATCH TIME — do not launch every child on one model. A full batch on the same model stalls together (all children hang at "waiting for model response" ~500–850s in and die `interrupted`), which burns the whole round. Mix routes per child, and cap mercury-3 at ~1 concurrent child (it has concurrency limits; the user's standing preference: mercury-3 is the trustworthy model, keep it for the highest-value task and put the rest elsewhere).
- Expect a stream of `interrupted` completion batches AFTER you deliberately stop children — those are the stop confirmations, not new failures. Do not re-dispatch tasks whose only status is the interruption you caused; distinguish them from genuine provider failures by the error text ("waiting for model response" = you stopped it; HTTP 4xx/context_overflow = real route failure).
- findtorontoevents hub: results_cell_*.json → tools/strategy_hub.py (submissions/*.json) → strategies.html/hub.json. ID dedupe keeps the copy with most trades: use unique prefixes (HEN-*) not existing id families. origin/main moves fast; fetch+rebase before push, and `git update-index --skip-worktree` on the two case-variant skill paths to stop the permanent dirty tree.

- **A child cannot create kanban cards.** `hermes kanban create` from a delegated context is refused (`delegate_task child contexts cannot mutate Kanban tasks via the CLI`), so a task whose deliverable is "open a card per finding" returns **findings only**. Tell the child to return the exact title + body it would have filed, and file the cards yourself in the parent; a child summary that says "three cards created" is a claim to check against `hermes kanban list`, not a result.
- **A review child's verdict about CI state or gate enforcement is stale by construction — re-read it at act time.** Two reviewers in one
  batch were wrong in the same direction for different reasons: one called a PR's check failing when a later run on the same head had
  concluded success, the other called a step advisory when the default branch already failed on it. Both then propagate into merge decisions.
  Before acting on a child's PASS/FAIL: (1) re-read the conclusion yourself (`gh pr view <n> --json statusCheckRollup`, or the per-commit
  check-runs list) instead of trusting the child's quote of it; (2) open the file at the CURRENT default branch (`git show origin/main:<path>`)
  and read the exact lines the verdict hinges on. A child that read a branch head, a stale clone, or a diff taken before the last merge is
  describing a different tree. When you overturn one, say in public which figure survived — the wrong verdict is already in the PR thread.
- **A child's "MERGE" verdict assumes branch state it never checked — re-read mergeability at act time.** Review children judge content
  (diff, schema, evidence), not the live branch; in one 6-PR batch five verdicts said MERGE while five branches were actually `dirty`/
  conflicting against current main (only one was mergeable). Check every "merge this" against `gh api repos/O/R/pulls/<n>`
  `mergeable`/`mergeable_state` (REST — the `gh pr list`/`pr view` JSON can report `UNKNOWN` under load) immediately before merging, and
  treat a dirty PR as HOLD-with-rebase even when the content verdict is clean; close duplicate cohorts only after confirming which branch is the v2.
- **A rewrite's deletions are what reviewers misread — grep the tree for every removed symbol before accepting READY.**
  A child can call a large refactor READY while it silently deletes a public function/class that sibling modules import
  (one "hoist X" rewrite removed the symbol entirely; four engine files broke at import). For any child verdict on a
  rename/rewrite, diff the old vs new symbol sets (def/class lines) and search the whole repo for each removed name — a
  deleted export is a regression even when the new file parses cleanly.
- **Name the ref in the task text, not just "on main".** A child clones/attaches to whatever branch its working copy has checked out, so "review the file
  on main" can be read against a feature branch: one batch reported a PHP compatibility shim and a gate baseline as ABSENT/CRITICAL — "the file has not
  been modified since May" — while both were on `origin/main`, because the child was on a stale branch and ran `git log` there. Write
  `git show origin/main:<path>` (or a pinned 12-char SHA) into every review task, and when a child returns "absent", re-fetch that exact ref yourself
  before believing it; "absent" and "I looked at the wrong tree" are indistinguishable from the summary alone. The same distrust applies to a child's
  CONFIRMED: spot-check its cited line numbers and counts against `git show origin/main:<path>` before acting. A reviewer that reported "P1 CONFIRMED,
  calls at lines 45/56/69" was reading a pre-refactor file - on main the function had already been rewritten (call sites 50 and 76) and the issue was
  closed, so its recommended fix would have been applied to a solved problem (and `lru_cache` on the new dict argument would raise TypeError).
  A line-number mismatch is the cheapest tell that the child used a different tree than the one you named.
- **"Read-only" in the task text does not stop a child writing.** One reviewer told not to modify anything still created
  `.github/workflows/bypass-demo.yml`, a `fixes/` dir and a patched copy of a tool in the shared clone — a stray workflow file that any other agent
  could have committed. After a read-only batch, run `git status --porcelain` in the shared clone and remove only the paths you can attribute to that
  child; do not clean the whole tree (other agents' work lives there).
- **A batch verdict is per-claim, not per-child.** Expect a mix: one reviewer's bypass finding was correct, its two other claims were stale-tree
  artifacts. Adjudicate each claim separately against the ref and the running system rather than accepting or discarding a child wholesale, and publish
  the split so the wrong half does not propagate.
- **"Already landed" is a hypothesis, and children get it wrong in BOTH directions.** In one batch of six reviewers, four mis-stated whether their item had already reached the default branch: two said "not merged" when the change was live, two said "already on main" when it was not. Never accept either polarity from a summary — fetch the specific file from the branch and search for the specific change (a named env var, a test function name, a timeout value, one line of the diff). Two traps make this decisive: a file can exist on the branch as a 72-byte stub, and a code-search hit for a symbol proves only that the *name* occurs — so read the file and match the change itself.
- **Presence is not equivalence: compare the value, not just the key.** A change described as "already applied" carried a different schedule on the branch than in the proposal (hourly-at-two-minutes vs every-two-hours), so merging it would have multiplied that workflow's run frequency fourfold while looking like a no-op. When the claim is about configuration, diff the actual scalar (cron string, timeout, threshold) and state both values.
- **A child artifact can contradict itself; reconcile before quoting.** Check the internal arithmetic first (a run census reporting `failure: 1` with an empty `failures: []` list is the shape), then re-measure the headline counts yourself — the source moves while the child runs, so a `main` head, an open-PR count or a run tally from 20 minutes ago is a different claim from the current one. Publish the reconciliation (which figure survived, which was withdrawn) instead of passing the child's numbers through.
- **Scope a child's measurement to a moving target by pinning the ref in the task text.** "Refresh the CI state" produced two defensible but different answers in one batch because each child read `main` at its own start time. Ask for `head_sha` + timestamp in the artifact so a later reader can tell a real disagreement from drift.
- **Rewrite a wrong child artifact in place; do not just mention the correction in chat.** The child's file is what the next worker inherits, so a confident-but-wrong root cause keeps propagating after the card closes. When the log contradicts the report, overwrite the deliverable with a short `verdict: SUPERSEDED` header, the quoted lines that disprove it, and the measured alternative — then say so on the card. Two failure shapes seen in one batch: (a) a "guard exited before the tests ran" theory built on the step script's own echoed text, against a log that shows the suite running and named `FAILED` lines; (b) "logs unretrievable" for runs that were on a PR branch, i.e. there was nothing red on the default branch to retrieve — scope every child asked about CI to `branch=main` in the task text.
- **A child's negative result can be a stale-tree artifact.** Before acting on "N tests fail", reproduce with the module's own path printed (`python -c "import mod; print(mod.__file__)"`): a stray copy of the module earlier on `sys.path` (shared scratch/cwd dir, an old worktree) produces failures the committed tree does not have. Four of four "failures" in one report were that shadow copy, not the repo.

- **N children classifying the same corpus are not a consensus — they are N vocabularies.** Six children, identical instructions, same 331 items: 100% row coverage, **33 distinct label strings**, and disagreement on a mechanically checkable **binary** field in **85/331 rows (26%)**; every hand-checked disagreement went to the parent's counter pass, not to the children. So for any fan-out whose deliverable is a classification: (1) write a counter-only pass in the parent first, (2) compare each child against it on ONE binary field and report the agreement rate, (3) if disagreement is more than a few percent, stop consuming the prose and re-scope  children to **adjudicating one flagged row with a cited run/item id**. Also close the output contract at dispatch: one token from a fixed enum per row, anything else is rejected rather than graded — free-form verdicts are what produce 33 labels for three classes. The same rule covers per-child "cached / configured / already applied" claims: those are binary, so re-derive them instead of collecting six opinions.
- **Fan out PR review by GROUP, and give each child the exact evidence command.** Three children covering 11 pull requests worked well
  when each was told which PRs to own, that it is read-only (no push/merge/comment — the parent applies), and that a verdict must cite
  file:line. The parent then re-verifies only the claims that decide a merge, which is a handful rather than eleven. Without the read-only
  rule a child will happily comment on GitHub and pre-empt the parent's own correction.

- **A moving source makes "fabricated" and "stale" indistinguishable — pin the snapshot, then re-derive.** When a child extracts from a live, continuously regenerated feed (a dashboard payload, a rotating id list), require it to return the source's own `generated_at`/ETag alongside the ids, and re-fetch that source yourself at use time. Ids that are absent on re-fetch make the batch unusable *regardless* of whether they were invented or rotated out — and you usually cannot tell which, so do not accuse the child. Re-derive in the parent. Observed: five plausible "valid picks" whose ids matched nothing in a payload that had regenerated to a different 17-row shortlist within six minutes.

## Verifying a child's proposed EDITS, not just its findings

A child that returns "here are the fixes" is more dangerous than one that returns findings, because the edit lands in a
live artifact and the child is never accountable for it. Every proposed edit needs three checks before it is applied:

1. **Does the cited string exist?** Before honouring a "change X to Y" instruction, search the file for X. A batch of ten
   proposed link fixes had five citing strings (`missing-page.html`, `nonexistent.css`, `oldscript.js`, `../images/missing.png`)
   that occurred nowhere in any file — the links were invented, not broken.
2. **Does the claim survive measurement?** When the edit changes a factual statement, re-derive the fact. A child wanted
   "FOREX feeds are LIVE" changed to "INACTIVE"; the data held 19,838 related trades with 219 in the last five weeks. The
   page was right and the "fix" would have injected a falsehood. A child cannot know a number it never computed.
3. **Is the cited path merely truncated?** Before calling a report fabricated, search for the basename elsewhere in the
   tree: a child citing `docs/live_picks_tracker.json` was correct about the file and wrong about the directory
   (`docs/data/live_picks_tracker.json`). Check, then accuse.

### Close the output contract so a skipped read is visible

Give every evidence-gathering child an `output_schema` whose REQUIRED fields are the artifact id it was supposed to read
(run id, commit sha, file sha) plus the verbatim line that decided its verdict. A child that never pulled the log cannot
fill those without inventing them, so validation catches the fabrication before you apply anything — far cheaper than
grepping for invented strings afterwards. Reject at validation, not in prose: a "verbatim" line carrying paraphrase
markers (`about`, `~`, "the log shows"), and any id that does not resolve when you query it yourself. The schema is a
tripwire, not proof — a schema-valid answer is still a self-report, so re-run one decisive query yourself before acting.

### Generated patches and config need three gates, not a read

A child returning "here is the patch, ready to apply" is the highest-risk deliverable: it looks finished and it lands
in a live file.

1. **`git apply --check <patch>` before reading a single word of it.** A 370-line diff described as ready failed with
   `corrupt patch at line 32` — hand-written hunks with wrong context counts read fine and never apply.
2. **Diff the PARSED artifact against `origin/main` field by field, not by filename.** A child working from its own
   (stale) clone silently reverts everything it did not touch. Observed on one workflow patch: `runs-on` restored to
   `ubuntu-latest` over `[self-hosted, gx10]`, the `vars.X == 'true' &&` gate dropped from a step that was supposed to
   stay disabled (re-enabling alerts after the owner turned them off), and a `continue-on-error: true` added that the
   repo's ratchet polices — all while parsing cleanly. Compare names AND env keys AND `runs-on` AND `if:` between
   `git show origin/main:<path>` and the child's file. Give children the instruction "base your work on
   `git show origin/main:<path>`, never on the working tree".
3. **For a behavioural change, RUN it — a parse proves nothing.** A patch whose entire purpose was "skip unchanged
   files" passed `yaml.safe_load` and could never skip: it opened a *local* manifest that nothing writes (the failure
   swallowed by `except`), and compared an FTP `MDTM` string cast to int (`20261210…`) against a Unix `st_mtime`
   (`1.7e9`). Execute the block against a stub (fake client, temp dir) and assert it twice — first run acts, second run
   skips — before believing the stated saving.
4. **Never ask one child to emit N whole files.** "Produce patched copies of 9 workflows" died with
   `Response remained truncated after 4 continuation attempts`; the same work succeeded with 2-3 files per child and an
   instruction to write them to disk and report only paths plus parse status. If content must come back inline, cap it
   at one small file.

Corollary for edits whose point is a GATE: verify the gate still registers the file. Disabling steps by deleting them
shifts every later step index, and an index-keyed ratchet then reports untouched steps as newly failing — prefer making
the step a no-op in place (`if: false` plus an echo) so counts and indices are preserved, and re-run the gate locally
before pushing.

### Validated patch for an external repo (upstream-contribution fan-out)

Full round-1 diagnosis -> round-2 scratch-copy patch recipe (read-only clone, CRLF line endings, `git add -N` so the
repo's required doc lands in the diff, warm `.target` reuse, baseline re-run of known-bad tests, parent
`git apply --check`): `references/validated-patch-fanout.md`.

Signals that a report was not really produced:

- **Implausible coverage speed.** "All 69 HTML pages checked" in 70 s alongside a handful of calls is a red flag, not a
  speed record. Ask what it computed, and re-compute one number yourself.
- **A list that contradicts the source it cites.** One report called two symbols VALID while the audit file it drew from
  listed both as stop-breached — internal contradiction is decisive, and cheaper to detect than fabrication.
- **Edits that rewrite records rather than fix defects.** Changing a historical filing date to "today's" value is
  falsification of a record, whatever the justification; treat date/ID rewrites as suspect by default.

What survives this filter is usually small and worth having — but you must be able to say, per accepted edit, which
measurement confirmed it. Report the accept/reject split and the reason for each rejection; a fan-out whose output is
silently discarded teaches nobody anything.

## Enhancement Plan & Backtesting per Asset Class

Big multi-part asks should proceed on next steps and present an enhancement plan, but especially on strategies, proactively backtest strategy suggestions per asset class. Break your work into a series of todos and dispatch continually to subagents, waking up as needed or continually adding todos, and assigning to subagents. You will parallelize this task and get it done significantly sooner.

Additionally:
- Review COMS feedback at `http://localhost:8099/strategies.html` (served by VS Code on port 8099). Provide feedback on COMS integration. If the page has not been updated in a while, agents should take over and refresh the strategy statuses (PROVEN/FORWARD/ACCUMULATING/ELIMINATED/OBSERVE/CANDIDATE) based on backtest results.
- Present your enhancement plan with strategy backtesting per asset class (6 families × 7 classes = 23 cells; IS/OOS split; Benjamini–Hochberg correction; permutation test 2000× seed 42; benchmark B&H comparison).
- Break work into asset-class-specific todo bullets and dispatch subagents accordingly.

### Asset-Class Todo Template

Per asset class, create concrete todo bullets such as:
- **EQ TSMOM**: TSMOM on equity mega-caps, IS ≤ 2019-12-31, OOS evaluation, permutation 2000× seed 42, BH q ≤ 0.10, vs equal-weight B&H benchmark
- **EQ MACROSS**: SMA cross on equity mega-caps, same IS/OOS/perm protocol
- **ETF RSI2**: RSI(2) mean-reversion on ETF universe (24 symbols), long above 200d SMA
- **ETF TOM**: Turn-of-month on ETF universe, same protocol
- **CRYPTO DONCHIAN**: N-day high breakout / 10d low exit on crypto 10-symbol universe
- **COMMODITY GOLD_REALYIELD**: Gold long when 10y TIPS yield (FRED DFII10) fell 21d, commodity 8-symbol universe
- **FX RSI2**: RSI(2) on Forex 7-symbol universe, long above 200d SMA
- **FUTURES DONCHIAN**: N-day high breakout on Futures 3-symbol universe

### Sub-Agent Dispatch Protocol

Follow the orchestration procedure: batch spawn in one `delegate_task` call with `option` parameter for model routing. Make children self-contained with absolute paths and output expectations. Children share nothing with parent — repeat shared background in every task's context. Route different models via `option` parameter (fast/paid/localfree/try). End turn after dispatch; results re-enter as new messages between turns. Manage live children with `delegate_task(action='list'|'steer'|'stop')`, not by tailing logs.