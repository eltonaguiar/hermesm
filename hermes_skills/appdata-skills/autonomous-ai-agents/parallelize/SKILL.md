---
name: parallel-dispatch
description: Use to split a task into independent parallel subtasks.
version: 1.3.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [parallel, dispatch, subagents, divide-conquer, delegate]
    category: autonomous-ai-agents
    related_skills: [subagent-orchestration, parallel-model-swarm, coms]
---

# Parallel dispatch — divide and conquer with subagents

Run many independent subtasks at once via `delegate_task` instead of doing them
serially. Use when a large task decomposes into pieces with no hidden dependencies.

Measured width/failover numbers (failover depth is what makes a wide wave succeed, staggering only
adds wall time) live in `references/dispatch-width-and-failover.md`, with the pre-dispatch route gates:
a route below the context floor, or a dry pool, rejects the whole wave. Model health pre-flight and gateway rules live in `references/model-health-and-gateway.md`.

## Why children die, and the runner pattern that prevents it (measured 2026-12-07)

A subagent is a full agent loop: **every tool call it makes is another LLM request.** A research child that
reads 20 pages issues 30+ requests. Six of those at once saturate the free relays and the child dies mid-run with
`HTTP 429: N keys are paused`. That is the dominant failure, not a dead fleet - after a batch of failures the
router showed only 21 cooldowns and 10 paused keys, i.e. healthy again within a minute.

Failure taxonomy (name it before retrying, because the fixes differ):

| symptom | real cause | fix |
|---|---|---|
| `N keys are paused` in <120 s | concurrent fan-out; each child burns many calls | fewer children (2, not 6), and a child that makes <5 calls |
| `conversation too long for <model>` in 1-7 s | the pinned id resolves to a relay with a far smaller window than the catalogue claims (bare `gpt-oss-120b` advertised 128K, served a fraction) | pin an id with a measured window, or use `auto:reliable` |
| refused at spawn with a model list | typo / unknown option name | the validator is right; fix the token, do not retry |
| refused at spawn: `goal contains an unexpanded template marker` | the goal string carries a `<placeholder>` (e.g. `<run-id>`, `<path>`) | substitute the concrete value before dispatching — children cannot resolve placeholders, and the whole task is rejected, not just that clause |
| 401/402 on `:free` ids | credential or funding, not capacity | check the key, never the model |
| `HTTP 400 ... over the free limit of 25,000 tokens` | the ROUTE's context cap, not brief length | ≤10 items per child, or do it in the parent |

Full failure taxonomy incl. the HTTP 422 at-spawn capability class: `references/delegate-failure-classes.md`.

- **`tasks must be a JSON array of task objects; received a string that could not be parsed as JSON
  (Invalid control character at ...)` is an escaping error, not a shape error.** A JSON string cannot contain a
  literal newline, so multi-line `context` or `goal` text pasted raw rejects the entire batch before any child is
  spawned. Write those strings with `\n` escapes (or keep each brief on one line). The message names the array, so
  it reads like you passed the wrong type when the payload was actually fine except for one raw newline.

**The fix that actually worked: dispatch a RUNNER, not a researcher.** Move the deterministic work into a script
and make the child's whole job "run this command, paste the last 12 lines". Costs 2-4 LLM calls instead of 30, so
it cannot exhaust a quota and cannot overflow its context.

```
RUNNER task template:
  "You are a RUNNER, not a researcher. Do not read web pages. Run exactly:
   <interpreter> <script> --out <file> <args>. Paste the last 12 stdout lines verbatim.
   If it errors, paste the error and stop - do not improvise."
```

Working example on this host: `~/AppData/Local/hermes/scripts/provider_sweep.py` (DNS, catalogue, keyless chat,
auth-gate detection, CN heuristics, endpoint dedupe - entirely LLM-free). Several runners can run it on disjoint
host batches concurrently because writes are appended per record. Verify row count per JSONL against the host list you handed out - an early `continue` (e.g. DNS fail) can skip the append and the child will still report the full sweep count.

Corollary for models: give children `pool-auto` (`auto:reliable`) rather than a pinned id when the task matters
more than the exact model. A pin cannot fail over; that is how one dead id cost three identical retries.

## Staggering is optional; a fresh pool plus failover is the actual fix (corrected 2026-12-07 evening)

An earlier version of this skill called staggering "MANDATORY". That was over-fitting to one noisy batch. Two
independent measurements, the same conclusion:

| mode | 10 workers | wall |
|---|---|---|
| burst, no stagger | 10/10 | 5.2 s (his fast pool) / 44.6 s (mine - one slow route, long pole) |
| phased 10 s apart | 10/10 | 90.9-100.0 s |

Staggering changes wall time, not success. **What decides success is whether the route is healthy right now**, so:

1. **Probe before dispatch.** Build the pool from models that answered in the last few minutes, never from
   `enabled=1` in the catalogue. Measured: 12 of 16 enabled candidates served; 19 of 20 never-called platforms had
   a healthy key and zero enabled rows.
2. **Fail over per call, not per batch.** A failed job retries on a *different* pool model; that converts 7-8/10
   into 10/10 and keeps wall time near the slowest healthy call.
3. `N keys are paused` is a route-health signal, not a quota signal. If you see it, shrink the batch and
   retry on a fresh pool, do not just wait.

## Fan out only when the fan-out is the bottleneck

Name the bottleneck before dispatching. Children add 429 risk and merge overhead, so a wave only pays off when
the limit is **compute or wall time**. When the constraint is instead **a shared API quota** (one rate-limited
bucket every worker draws from), **a parent-only write cap** (a connector/tool that accepts ≤N writes per call —
children cannot call it anyway), or **a single serialized resource**, keep the work in the parent: more children
add contention and no speedup. A 60-item sweep that is free GraphQL at ~0.7 s/item completes in ~45 s in the
parent — do NOT fan that out. Reserve a wave for genuinely expensive per-item work (many LLM calls, long-running
processes); when you do fan out, hand each child disjoint data and a cheap RUNNER
command, not a research brief.

**But a second independent run has one non-speed value: disagreement detection.** If two runs of the SAME deterministic
extractor over the same inputs return different answers, the extractor is broken — that is worth the two minutes a
redundant wave costs. Observed: a 94-item local scan finished in 0.2 s in the parent, so four runner children were pure
overhead for throughput; their real product was 26 items where their verdict differed from the parent's. The cause was a
rule that read file mtimes, which are identical in a fresh clone (so it degenerated to alphabetical order). Dispatch a
duplicate wave deliberately when a result will be *published* and a wrong value is expensive, and diff the two outputs —
never read a second run as confirmation just because it agreed on the easy majority.

### When the user says "use parallel dispatch to hurry this up" on a small task

Treat it as a speed request, not a mandate for subagents, and never ignore it silently —
unaddressed, the user reads it as being overruled. Do all three, cheaply:

1. **Parallelize inside the parent.** The bottleneck in a diagnostic/triage task is usually a
   chain of independent probes (a CLI run, a port check, a config read, a DB query). Fire them
   concurrently — one `execute_code` with `concurrent.futures.ThreadPoolExecutor` over
   `subprocess.run(...)` calls, or two tool calls in the same assistant turn — instead of one
   per turn. That is where the wall clock actually goes.
2. **Keep it in the parent** when the total is a handful of probes: children would each re-burn
   an LLM loop over a 3-second command and add merge overhead.
3. **Say it in one line** in the reply: "no fan-out — five local probes, a wave would only add
   429 risk; the real bottleneck was X". Naming the actual bottleneck is the honest answer and
   it shows the request was considered.

Escalate to a real wave only when a probe itself takes minutes (a full test suite, a crawl, a
model sweep) or the work splits into many LLM-heavy items — then use RUNNER children.


- **A RUNNER that summarises its output instead of pasting it destroys the deliverable.** Observed: three of four
  children pasted their JSON lines; the fourth replied only "23 JSON lines", so that batch had to be re-derived in the
  parent. Have the script WRITE its result file and print the path plus a row count, and tell the child to paste the
  file contents verbatim — never accept a count as the result, and never accept "it ran successfully" as evidence.
- **Runner children do NOT read large files.** Files >500 KB cannot be read whole — tell children to probe with
  `search_files`/python sampling instead of full reads.
- **Multi-MB JSON data analysis (e.g. a 29 MB strategy-hub JSON) belongs in the
  parent**, not in a child: children returned empty/zero-count results when handed
  a 29 MB JSON path (read the wrong array or bailed silently). Run `json.load`
  + aggregation in the parent's execute_code — it is fast and reliable; only
  delegate when the data is pre-filtered/small.
- **Native Windows tools need native paths** (see `windows-native-path-mangling`).
- **A child that fails mid-work may have left partial progress — check its transcript before re-doing or re-dispatching.** A provider/model connection error (e.g. "Connection error" after ~10 min) is not a logic failure: read the child's live transcript log to see how far it got (reads done, files partially edited). If the task is mechanical (edits, greps), finish it in the parent with the already-discovered facts rather than re-spawning the same route — a re-dispatch repeats the same provider risk and doubles the cost. Only re-dispatch when the failure was in the task itself, not the transport.
- **Salvage an interrupted child's scratch artifacts instead of re-dispatching.** A child killed mid-run often leaves its working library, fetched data, and partially written scripts in `$TMPDIR`/scratch. Import or run those exact files in the parent to complete the computation: observed, the child left `wf_lib.py` + CSV datasets in scratch; the parent ran all 5 archetypes in ~0.8s vs a re-dispatch that would re-fetch everything and risk the same stall. Latent shape bugs in the child's code (e.g. a matrix built from N tickers but a name list of N−1) surface instantly as Python exceptions in the parent — fix them there; that is cheaper than a second delegation round.
- **A completion with `status=unknown` (owner exited before recording a terminal result) tells you nothing about the outcome.** Treat it as "inspect evidence" — read the child's transcript tail and scan scratch for promised artifacts (results JSON, reports). The work may be finished on disk (verify at the REAL target path; children can claim a successful write to an isolated workspace that never lands where the parent looks), partially done (use the salvage pattern above), or entirely absent (re-dispatch on a different route).
- **Hold backfill integration pattern**: when a data-quality audit finds missing fields across a large dataset (e.g., 70 strategies missing `hold`), produce a backfill map (`id -> derived_value`) in the parent, then add a lightweight generator patch (`apply_backfill()` called early in the pipeline) to merge it on every regen. Avoid editing the MB-scale source JSON directly; the generator is the single source of truth.
- **JS template false-positives in link audits**: delegated audits may flag template strings (`code/'+esc(d.code_path)+'`) as broken links. Verify by inspecting the generator's render logic — guards often render alternative text instead of the link. A page with 0 real broken links can show N template artifacts. Always confirm with the rendered page before fixing.
- **A child that stops making progress but never writes its promised artifact is stalled — stop it after a wait budget and finish the write in the parent.** Observed: a child completed the full analysis (found all 70 gaps, derived sources) then went silent for minutes without writing the output file it was asked for. Check the live transcript for a long gap with no new tool calls; if the promised file does not exist after ~2-3 min of silence, `delegate_task(action='stop')` and do the mechanical write in the parent (took 0.3 s vs the child's 6+ min). A child that has already done the thinking but stalls at write time should be stopped, not polled.
- **Shared-repo fan-outs: children write to the repo ROOT unless the canonical path is taped, and sibling git commands can wipe each other's files.** When several runners each create files in one shared git repo (claims, reviews), a child told "write CLAIMS/<slug>.json" will drop it at the repo root (`CLAIMS/...`) rather than the canonical nested path (`eltonaguiar/.../CLAIMS/...`) — the root is the first partial match. Also, one child's `git restore` (or a rebase/checkout) can silently delete another child's just-written files. Two rules follow: (1) give every child the FULL absolute canonical target path, never a relative root-relative name; (2) prefer that children only REPORT results (JSON/analysis), and let the parent do all repo writes — a child that writes never (pure collector) cannot fight siblings over the working tree. If children must write, serialize them (one writer per workflow) and forbid `git restore`/rebase/`git checkout` in child instructions entirely. When the parent finds the local `main` tangled afterward (diverged ahead/behind from child stray commits), do NOT try to reset or force-push it — create a fresh branch off `origin/main` containing only the intended canonical files and open a PR from that; this sidesteps the shared-branch mess and never destroys other agents' un-pushed commits.
- **A runner that returns uniform placeholder values across every item is rate-limited, not done — flag and discard that child's output, never merge it.** When an audit runner reports identical numbers for every workflow (e.g. the same `duration_min` and `uses_pip_cache=true` for all), that is the API-rate-limit fallback filling in defaults, not a real reading. Treat uniform/duplicated metric values as a per-child failure: exclude that child's rows, re-run those items in the parent (or on a fresh route) when the window resets, and never cite the placeholder values. Check for 'all equal' before trusting a batch result, and note the source (GH API core bucket vs unauth 60/hr vs GraphQL) in the report so a reader can spot a starved bucket.

## Validate the child's numbers before you publish them

A child's JSON can be internally consistent and still wrong. Two failure shapes recur:

- **Missing required fields.** A child asked for `{entry, sigma, rationale, verdict}` returns `{entry, verdict}` and
  still emits `verdict: PASS`. Its verdict was produced without the criterion you specified. Treat a missing field
  as a missing verdict: recompute that field in the parent (cheap — one fetch, one stdev) and only then decide. If
  the parent cannot recompute it, publish the row as `<uncertain>`, never as the child's label.
- **A label the domain evidence contradicts.** Children optimise for "give an answer", so they will mark items as
  good when the owner's own gate says none are (e.g. all six candidates labelled valid while the estate records
  zero endorsed picks). Diff the child's verdict against the authoritative gate before publishing; the gate wins and
  the page says why.
- **A child that cannot fetch data may silently SYNTHESISE it, and a backtest bug surfaces as an absurd Sharpe.** Two children in one wave reported `completed` with numbers that did not exist: one fell back to generated Gaussian returns when its Yahoo fetch failed and still printed a results table; another reported Sharpe 4.36 for a plain 10-ETF monthly rule whose real replication is ~0.87 (its own DSR field said 0.269, contradicting the headline). Before citing any child number, open its scratch artifact/transcript or re-run the same computation in the parent on real data — the parent's fetch code often works where the child's did not. Sanity-check the scale: simple long/flat monthly ETF rules live roughly in 0.2–1.2 Sharpe; a Sharpe that dwarfs its own DSR or a benchmark by >2x is a bug. Any child output containing 'synthetic', 'simulated' or 'assumed distribution' is void — discard it and redo the test in the parent.

Also distrust a child's *derived* numbers when the shapes do not match: a count of "342 malformed files" came from
applying a verdict schema to claim records that use a different schema. Re-check a surprising aggregate against the
actual file schema (one `json.load` on a sample) before it reaches a report, a sheet, or another agent.

Same rule for blockers: a child (or a peer seat) reporting "credential is stale / rotate it" or "the service is
  down" is a hypothesis. Probe it before acting — a credential probe and a health check cost seconds, and rotating a
  working secret breaks a live deploy.

**External side effects must be read back, not reported.** When a child is allowed to `gh pr merge`, post an issue
comment, or push, its summary is not evidence: the child that claimed it had commented on an issue had posted
nothing (0 comments when read back), while another child's merges were real. Never relay "merged / commented /
deployed" upstream without one API read of the target (`gh api repos/<r>/issues/<n>/comments`, `gh pr view <n>
--json state,merged`, `gh run list --workflow=<f>`). This also tells you *which* of several claimed actions landed,
which a single status flag cannot.

### Re-run the claim, do not read it (artifact-level gates)

A child's artifact is a hypothesis until you execute it. Measured on one session: five deliverables, four wrong,
all reported as `completed`. Four gates catch them, each costs seconds:

- **Patch-shaped output must be APPLIED, not read.** A 370-line diff described as "ready to `git apply`" failed
  `git apply --check` with `corrupt patch at line 32`. A malformed hunk is invisible to the eye; only the check
  proves it. Never describe a patch as usable before `git apply --check <patch>` exits 0.
- **A produced file must be diffed STRUCTURALLY against `origin/main`, not against the working copy.** Children read
  the local clone, so a stale clone makes their "improvement" silently revert main. Observed in one patch:
  `runs-on: [self-hosted, gx10]` reverted to `ubuntu-latest`, and a `vars.DISCORD_ENABLED` guard dropped, which
  would have re-enabled alerts the owner had deliberately disabled — and it still passed `yaml.safe_load` and had
  the right step names. Read the base with `git show origin/main:<path>` and compare the PARSED structure (job keys,
  `runs-on`, step names AND step env keys), not the text.
- **Parsing is not behaviour.** A workflow patch parsed cleanly and could never do its job: it read a remote
  manifest with `open()` on a local path that is never written (the `except` swallowed it, so every item looked
  changed), and gated on `abs(remote_mtime - local_mtime) < 2` where one side was an FTP `MDTM` integer
  (`20261210120000`) and the other a Unix epoch. For any "this now skips / caches / dedupes" claim, execute the
  block against a stub and assert the state transition — run it twice and require first-run-does-work,
  second-run-skips-and-warns.
- **A confident zero is a claim about the query, not about the data.** A child reported "0 rows / not runnable" for
  a strategy that had rows, because it looked the item up by file stem while the store used a human display name
  (`leap_concentrated_rr` vs `Leap - Concentrated R:R`). Before accepting any "no data" verdict, re-probe with
  `LIKE '%<fragment>%'` and print the distinct names; fix the lookup, never the conclusion.

Related shape rule: **a child asked to emit N whole files will truncate** (`Response remained truncated after 4
continuation attempts`). Cap a child at ~2-3 generated files, require it to WRITE them, and ask for a ≤10-line
summary with the paths — never for the file contents in its answer.

## Optional: COMS cross-check loop

When another agent will refine your solution on COMS:

1. Publish a retained note describing the task split: `notes/<date>/<subject>` and
   a pointer on `mentions/all` (see `coms` skill for exact verbs and verification).
2. Schedule a periodic COMS check (cron, every ~20-30m) that reads `mentions/all`
   and new dated `notes/` topics; reply `NO NEW COMS ITEMS` when nothing new (see
   `coms` skill's recurring-monitoring section for the file-based prompt pattern).
3. When peer advice lands, integrate it into the parent's aggregation — verify the
   peer's file/PR claims against the repo before building on them.

## Comparing with siblings

- `subagent-orchestration`: lighter fan-out for bulk validation with shared repo.
- `parallel-model-swarm`: N models produce competing deliverables in isolated
  worktrees with a budget ledger — heavier, for benchmarking/comparison tasks.
- This skill: fastest path to "split work, run in parallel, merge".
