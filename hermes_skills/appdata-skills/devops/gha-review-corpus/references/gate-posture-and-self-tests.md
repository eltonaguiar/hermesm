# Gate posture: can this check actually fail?

A green gate is evidence of nothing until you have proved it rejects a bad input. Three ways a gate in a
corpus/CI repo is decorative — audit all three together, because each one hides behind the others:

1. **Never invoked** — no workflow step runs it. It protects nothing.
2. **Cannot fail** — invoked as `tool --check || echo "::warning::…"` or `|| true`, so findings are printed and
   swallowed. A warning nobody reads is not a gate; a red build is.
3. **Negative path untested** — nobody has shown it rejects a bad input, so a silent no-op and a genuine pass
   produce byte-identical output.
4. **Inputs missing** — it runs over an empty or truncated population and reports success because nothing was left
   to contradict. A wired, failing-capable, self-tested gate can still certify nothing this way; see the coverage
   floor below.

**A missing file reads as "clean", not as "unknown".** A scan that opens `WORKFLOWS/<slug>/workflow.yml`, catches
nothing, and pattern-matches the resulting empty string reports `0 findings` — measured once, that produced "0 workflows
can write to production" on the population that included the only workflow which does write, because that one slug had no
stored file. Open with an existence assertion, fall back to the live source, and record a missing input as **UNKNOWN**;
never let absence flow into a clean result. The same class: a `for x in payload["checks"]` over a **dict** yields its
**keys**, so a scan prints a tidy column of check names and a reviewer concludes the per-check detail was dropped
(``KeyError: 0`` on `payload["checks"][0]` is what exposes it) — check the container's type before concluding fields are
missing, and remember a dict-of-checks is the better schema anyway.

## Measure posture mechanically, not by reading tools by hand

Write a meta-gate that parses `.github/workflows/*.yml` for every `python3 tools/<x>.py …` invocation and reports,
per tool: call count, whether any invocation can fail, and whether any is a negative test.

- **Failing-capable** = at least one invocation whose text does not match `\|\|\s*(echo|true|:)`.
- **A bare `run: python3 tools/x.py` (no flags) IS failing-capable.** Only an explicit swallow removes that. Treating
  "has arguments" as the test reports real gates as decorative — put the bare-call case in the meta-gate's own
  `--self-test` so that bug cannot recur silently.
- **A negative test is either `--self-test` or an invocation against a throwaway tree** (`--root "$tmp"`, a temp
  corpus with one deliberately broken field). Bash fixtures count; don't demand a flag where a real test exists.
- **Baseline the gaps in JSON with a stated reason per entry**, and treat an empty baseline as the definition of done
  — an unexplained entry is how a decorative gate survives a review. Adding an entry needs a reason
  (`deliberately advisory because …`); every other gap is work.

Measured shape of the arc on a real corpus: 7 detected gates with 3 negative tests, several hidden behind
`|| echo`, ending at 13/13 failing-capable with 13/13 negative tests and an empty baseline. Most of the work was
reporting, not writing new checks.

## Make every gate injectable, or it cannot be tested

A gate that computes `ROOT`, `INDEX` or the corpus path at import time can only ever run against the live tree, so
"the gate passes" and "the gate cannot see anything" are indistinguishable. Add `--root` and repoint the module
globals from it. Then:

- **Prove the refactor behaviour-preserving** by capturing the real-tree output before and after and diffing the
  summary line (`458 workflows cross-checked; 24 baselined, 0 new contradictions; …`). A refactor that changes a
  count silently widens or narrows the gate.
- **Drive `--self-test` as a subprocess** when `main()` reads `sys.argv` directly. Recursing into `main()` mixes the
  fixture's module state with the real run; spawning `sys.executable <this file> --root <tmp>` does not.
- **When the gate's input is network I/O** (a sparse clone, an API page), let a fixture substitute for it through an
  env var (`WFY_SELFTEST_SRC=<dir>`), consulted only when set. That is what unblocks a negative test for gates whose
  input is a clone rather than a file.

## Loosening an existing gate

Any exemption must ship with a test on the path that is still tight, or the next reader cannot tell the exemption
from deleting the check.

**An acknowledgement must be reported, not subtracted.** When a rule's heuristic produces false positives, the fix is
an inline declaration the rule honours — never a silent skip. A `gate-compensated: <why>` comment on the step (read by
the rule, matched only inside that step's `run`) moves the finding into `acknowledged_gate_steps`, and the report gains
`q7_acknowledged: 6` so the count stays visible. A rule where a comment deletes a finding is *a gate that cannot fail*
in a new costume; the visible counter is the whole difference.

- Pin both directions in `--self-test`: the unacknowledged shape still fires, the acknowledged one is silent **and**
  counted on its fixture.
- Annotate the declared steps in the same change, and make each declaration true — an acknowledgement that says
  "an empty body fails `json.load` and exits 1" is worthless if the block has no failure path.

**A mask whose pre-mask outcome another step reads is not a silent gate.** `continue-on-error: true` plus a later
`if: always()` step that acts on `steps.<id>.outcome` restores failure semantics; the rule must see that or it reports
a correctly-built pipeline forever.

- Collect, per job, every `steps\.([A-Za-z0-9_-]+)\.(?:outcome|conclusion)` reference from the steps' `run`, `if`,
  `env` and `with`, then treat a masked step whose `id` is in that set as compensated. Duplicate the real check before
  clearing: open the file and confirm the reader acts on the value, because a rule loosened on a wrong reading is worse
  than the finding.
- Report it (`q7_outcome_compensated: 3`) and require the step to carry an `id:` — an unaddressable mask is still silent.
- Expect the headline to drop when a rule gets precise (18 → 15). Re-run `--check` against the pre-change baseline
  first: `0 NEW` proves the tightening masks nothing, and only then regenerate the baseline.

**Read the checker's schema before believing its fatals.** A validator reported 22 fatal findings against a corpus
in which nothing was dishonest: 9 records put the finding in `result` instead of `verdict`, 4 put a metrics object
in `evidence` where a path was expected, and 4 cited a review with no run id while explicitly declaring
`verdict_run_id_missing: true`. The tool was wrong about the shape of the data it policed, and the same tool had
never been wired into CI, so nobody had ever seen it disagree with reality.

The rule to encode is "the record carries evidence of work", not "the record carries this field":

- **Fatal** only for an empty completion (no `verdict`, `result` or `finding`), a verdict whose evidence path does
  not resolve, and an *undeclared* missing run id.
- **Advisory** for a finding recorded in prose, a metrics object in the path field (then look for the path in
  `verdict_source` / `review` / `evidence_path`), and a **declared** absence.
- Why: demanding a field whose absence you cannot distinguish from "could not recover it" instructs agents to
  invent a value to satisfy the checker. A record that says *this run id is not recoverable, here is what I had* is
  the opposite of a defect; only the silent version is.

Then wire it: a step plus a `--self-test` in the same change, once the gate is green — assert an empty completion
fails, a prose result passes, and a verdict with no evidence path fails. A gate made green and left unwired is the
"never invoked" case above with extra paperwork.

- **A 0-byte file is usually a writer mid-flight, not corruption.** Lease/lock files (`CLAIMS/*.json`) are created
  empty, then written, then deleted, and every intermediate state gets committed — so a validator landing on the
  create-but-not-write commit sees `Expecting value: line 1 column 1 (char 0)` for many files at once and fails the
  whole corpus. Report those separately (`EMPTY-CLAIM`, counted, not fatal) while non-empty invalid JSON anywhere,
  and a 0-byte file outside the lease directory, still fail. `--self-test` must prove all three cases.
- **Name the exempted class in the output**, e.g. `empty claim files: 3 (created before their lease was written —
  not corruption)`. A silent `continue` on a parse error is how a real corruption gets swallowed later.

## Marker scanning must parse before it greps

A conflict-marker check that greps a `.json` file's **raw text** for `<<<<<<<` only ever matches marker text *quoted
inside a string value* — and that is content, not corruption. Measured: a claim file recording a real
conflict-marker defect, `commit 73ce5df9 carried <<<<<<< HEAD markers in kalshi-snapshot 6, multi-asset-scanner 8 …`,
was rejected for quoting the very thing it reported, and it was **valid JSON that loaded fine**.

A marker that is structural *breaks parsing*, so a JSON file that parses cannot contain one; if it does not parse it is
already reported as INVALID. Order the check: parse first, and scan raw text only for files that failed to parse (and
for text formats, where a marker is unambiguous). Two consequences:

- **Any self-test that asserts "JSON containing markers must fail" encodes the wrong premise** — rewrite it to prove
  both directions: a parseable JSON quoting markers **passes**, a real marker in a markdown file **fails**.
- **Build the fixture as real JSON** (`json.dumps({...})`). Hand-writing `{"note": "<<<<<<< HEAD\nours"}` puts a raw
  newline inside a string, which is genuinely invalid and makes the gate look right for the wrong reason.

## When a self-test fails, suspect the fixture before the code

A self-test asserts two things: that the checker rejects a bad input, **and** that it accepts an untouched one.
The second half rots. A fixture written before a later rule existed encodes a tree the checker now correctly
rejects - a `WORKFLOWS/x/meta.json` written beside `{"workflows": []}` from the days before index-vs-meta
consistency was checked fails with `MISSING-ROW x (has meta.json, no INDEX.json row)`, and the step reports it as
*"the unmodified copy already fails --check, so the test proves nothing"*.

- **Read that message literally:** it usually means the fixture is stale, not that the checker is wrong. Rebuild
the fixture until it satisfies every current rule, then confirm both directions again.
- **Or the committed artifact is stale, not the fixture.** A `--write` to the data a bake consumed leaves the page's
  baked literals behind, and the bake's own self-test reports that same message. Distinguish the two by running the
  checker's `--check` directly: a page-vs-data error means re-bake (and commit the page plus its manifest); a
  checker-vs-fixture error means rebuild the fixture. Rebaking when you should have re-fixtured merely hides the drift
  for one commit.
- **Build fixtures with the real writer** (`build_index.py` against a temp corpus) so a new cross-check applies to
  them automatically instead of only to production data.
- **A self-test red since a rule changed is worse than a missing one**: measured on one repo it accounted for 18 of
the last 100 validator failures, and everyone had learned to read that red as background.

## A step guarded by the schedule string can never run

The first way a check is decorative is "never invoked", and a workflow can do this to itself: guard the step on the
schedule expression, then change the cron and leave the guard behind. The job stays green because the *other* branch
still runs, so nothing in the badge, the step conclusions or the log's tail shows the missing half.

Two idioms, both of which have silently disabled an entire pipeline:

```yaml
if: github.event.schedule == '0 5,11,17,23 * * *'      # the cron is now '56 5,11,17,23 * * *'
```

```bash
CRON="${{ github.event.schedule }}"
if [ "$CRON" = "0 5,11,17,23 * * *" ]; then …          # identical drift, through a shell variable
```

A minute-stagger (a deliberate anti-stampede change, `0` → `56`) is enough to break both. The consequence is not one
skipped step: every step guarded by `steps.mode.outputs.mode == 'full'` stops executing — measured on one workflow,
nine of them (permutation engine, ML training, elimination, genome optimisation, swarm consensus, stress tests) had
not run in months while the workflow reported success every hour on the validate path.

- **Detect it as a rule, not by eye.** Collect every cron-shaped literal compared against `github.event.schedule`
  *or* against a variable assigned from it (resolve `VAR="${{ github.event.schedule }}"` first), and fail any literal
  that is not in the file's own `schedule:` list. Checking only the `==` form misses the variable form that hides this.
- **Fix by matching the field that changes least.** A `case "$CRON" in *"5,11,17,23"*)` keys on the hour list, so the
  next minute stagger cannot disconnect it. Then verify the selector against every input: the real cron, the hourly
  cron, the old literal, and `workflow_dispatch`.
- **Confirm the rule fires on the real instance before trusting the fix.** Run the new rule against the unmodified
tree first and quote the one finding it names; then against the patched tree for zero. A rule that is green because it
  cannot see the case is the same defect one level up.
- **How to notice it without a rule:** a whole guarded group reading `skipped` on every run, *including* the
  rare-cadence fire. If the 4x/day cron's own run skips its 4x/day steps, the selector is wrong — not the cron.
- **Do not report the pipeline as fixed from the mode selection alone.** The selector being right proves the branch is
  reachable; it is not evidence the branch works. Say which fire will show it and check that one.

## A rule that enumerates a vocabulary must cover every token in it

`NEEDS_CHAIN = {"SILENT_FAILURE", "RED", "COST_DEFECT"}` omitted `MASKED`, which the corpus also counts as a
defect (a green run whose failed step was hidden). The gate then reported *"output chain recorded for all 15
rows"* against a population of **19**, and four rows never had to declare anything - the missing token was one of
the defect classes the rule exists for.

- Before trusting a gate's "all N rows" line, compare N with the number of rows that are defects **by the
  vocabulary's own definition**, not by the tool's own list.
- Derive the set from one shared constant imported by every gate that scopes on verdicts, so adding a token
  updates all of them at once.
- Print the token set in the message (`rows needing an output chain: SILENT_FAILURE/RED/COST_DEFECT/MASKED`) and
  update the label when the set changes - a stale label is how the hole stayed invisible.

## A static rule only knows the readers it parses

Rules that pair producers with consumers (`produced but never consumed`) build their consumer set from the workflow YAML.
Anything that reads the artifact **outside a workflow** is invisible, so the rule reports an orphan that is in live use.
Measured: 77 of 163 orphan findings were files a dashboard loads at runtime (`fetch('/data/x.json')` in an `.html`), and
the 163 figure had been published and repeated.

- **Add the non-runner readers**: one `git grep -l -E <basenames>` over `*.html`, `*.js`, `*.php`, `*.ts`, matched on the
  artifact's basename, and treat hits as consumed. Do not walk the tree in Python — a monorepo makes that slow enough
  that someone removes it.
- **A helper that swallows its own failure turns the rule back into its old behaviour, silently.** The first version
  raised `PermissionError [WinError 5]` (bare `git` resolving to an alias that fails when `cwd=` is set), the
  `except Exception` returned an empty set, and the count stayed at 163 while the fix looked applied. Prefer an explicit
  binary (`$GIT_BIN`, `/usr/bin/git`, a full `C:/Program Files/Git/cmd/git.exe` path) **and** print when the lookup is
  unavailable, so a degraded run is distinguishable from a clean one.
- **Per-run scratch is not a shared artifact.** A relative `tmp/...` path is as private as an absolute `/tmp` one — each
  run gets its own checkout — so two workflows writing the same `tmp/x.json` cannot collide. Exempt such prefixes *unless*
  some workflow `git add`s the path, which is what makes it a repo artifact; pin both directions.
- **A path never begins with `-`.** A tokeniser splitting `> "updates/${DATE}-report.md"` at the `${...}` boundary yields
  `-report.md` and files it as an orphan artifact. Dash-leading tokens are flags.
- **Expect the corrected count to be much smaller** (163 → 85 here). Re-publish the number with the reason it moved; a
  rule that reported 47% noise should not keep its old headline in the corpus.

## A rule that counts a verb must count the right verb

A duplicate-producer rule treated `git add <artifact>` as "writing" it, so one artifact with a single producer and six
committers was reported as **"6 workflows write it"** — 18 of that rule's 19 findings were the same conflation. Two
different hazards were fused into one P0:

- **Two writers** = two sources of truth for one artifact, which can disagree (the class behind a dashboard lagging its
  own pages, and the single-owner store fixes).
- **Several committers** = a commit race; the last push wins, nothing is duplicated and nothing diverges.

- Track `writes` (`> path`, `>> path`) and `stages` (`git add path`) separately; keep their union for the
  reads-versus-produces rule so orphan detection still sees every file, and report **only writers** as producers — name
  distinct committers inside the finding detail instead of counting them.
- **Expect the headline to collapse when you split them** (19 → 1 here). If the staging race still matters, print its
  count as report prose rather than a finding, and state what stopped being reported — the surviving finding is usually
  a genuine pair of systems writing one results file.
- **The regression pin is a pair of workflows that only `git add` the same artifact**: they must stay silent, or a later
  edit quietly restores the conflation.

## A gate whose expected value is recomputed live will fail on other people's commits

If a checker recomputes what a baked page *should* say from a tree that peers commit to (e.g. a review-document
count), any peer adding one qualifying document invalidates a page baked minutes earlier and fails a commit that
changed nothing relevant. That is not drift.

- `--bake` writes a manifest (`data/page_manifest.json`) of exactly what it wrote.
- `--check` compares the HTML against the **manifest** (a hand-edit is fatal) and *warns* when the manifest and the
  live data disagree (a peer moved the data), with `--strict` to make that fatal too.
- Keep the old HTML-vs-live comparison as the fallback when no manifest exists, so the change cannot silently
  weaken the gate.

## Coverage floor: a gate over a truncated population passes vacuously

Measured: a shared working tree lost **3,235 tracked files** (review documents on disk 440 → 8) while `HEAD` and
origin still held every one. The verdict-consistency gate went from `458 workflows cross-checked; 22 baselined` to
`8 cross-checked; 0 baselined` and **exited 0** — a checker that read 1.7% of its population and reported no
contradictions.

Make coverage an assertion with a floor:

```python
if rows and checked * 2 < len(rows):
    print(f"::error::only {checked} of {len(rows)} workflows have any review text - the evidence layer is missing")
    return 1
```

- **Print both populations** (`checked` and `len(rows)`) so "0 contradictions" can never be read as evidence when
the denominator collapsed.
- **Set the floor from the corpus shape** (a majority of rows must carry evidence), not from today's number — a floor
pinned to the current value turns every genuine deletion into a pass.
- **Prove it with a fixture**: a 4-row index carrying one review must exit 1.
- **Everything downstream inherits the truncation.** Baked literals, review totals and verdict distributions keep
describing the old population while the page looks healthy. Restore the tree first, then re-run the gates, then
quote numbers.

Restoring a mass deletion without collateral damage: `git ls-files --deleted -z` piped to `git checkout --` in chunks
of ~200 restores only deletions, so uncommitted edits by other agents in the same tree survive. That is publishing
hygiene, covered in `references/shared-clone-publishing.md`.

## A gate that measures against a stale copy certifies the copy, not the system

A checker that compares the tree against an external copy — a clone, a cached page, a downloaded payload — is only as
current as that copy, and it will report a clean result about a world that no longer exists.

The mechanism to watch for is a **self-test substitution hook reused in production**. A gate whose input is a network
clone usually grows an env override (`<TOOL>_SELFTEST_SRC=<dir>`) so a negative test can run offline, and its own
docstring says to leave it unset in normal use. Pointed at a working clone, the gate compares the corpus against *that
clone*: measured, `--check` reported `current 440 | stale 0` while the override tree's `origin/main` was a commit the
remote had long passed — the real answer was **241 stale of 421**. The gate had been green for several cycles, and a
frequency figure derived from the stale snapshot silently reverted to a value that had already been corrected.

- **Make the copy's identity part of the output.** When an override supplies the source, print that tree's `HEAD` sha and
  emit a warning that freshness is *not* verified against the remote. A gate that cannot say what it compared against
  cannot be reviewed.
- **Assert currency separately:** compare `git -C <copy> rev-parse origin/main` with the API's `commits/main` sha. Unequal
  means every "0 stale" is a statement about the copy, not about the system.
- **Use the real input when the cost is seconds.** The sparse clone took ~2 s; the override existed to make a *self-test*
  hermetic, never to make production faster.
- **Treat the result as a point-in-time claim.** On a repo edited by many agents, a fresh clone can contain edits that
  landed after the refresh, so run refresh → check → commit as one motion and publish "stale = 0 at T". A later red run
  is evidence that main moved, not that the released snapshot was wrong when it was released.

Generic form: before trusting any gate that reads a copy, ask *what commit did it read?* and make the tool print it.

## Two paths for one artifact: the gate certifies the one you did not check

A corpus can store the same artifact twice. Measured on one: every slug carried **both** `WORKFLOWS/<slug>/latest/workflow.yml`
(refreshed by the staleness gate and read by the trigger-consistency check) and `WORKFLOWS/<slug>/workflow.yml` (refreshed by
**nothing**, and read by the tool that builds the *published* per-workflow purpose/job data — whose docstring called it "the
source of truth"). Of 443 slugs carrying both, **145 were identical and 298 disagreed (67%)**, while the freshness gate reported
`current 421 | stale 0` the whole time. Consequences compound: a cron census computed from the stale copy understated the
repo's scheduled load by **11%**, and the retired schedule of a high-frequency scanner (176 runs/day) kept being published after
the file on `main` carried a new one (48–56/day).

- **Print which path a gate certified, by name.** "0 stale" is a statement about one path, and a reader will assume it covers
the artifact.
- **Point every reader at the maintained copy, and grep the tree for both spellings** (`latest/workflow.yml` and bare
  `workflow.yml`) rather than fixing the one tool you happened to open. The divergence is invisible in each tool alone.
- **Ratchet the duplicate, do not block on it**: fail only when the number of disagreeing copies grows past a recorded
  ceiling (298 measured) — a permanently red gate over a pre-existing 298 gets baselined into noise, while growth is the signal
  that something started writing legacy copies again. Lower the ceiling as copies are migrated or deleted.
- **Prove the divergence on one known file** (its root copy still advertising a cron that `main` retired) before publishing a
  corpus-wide count; a byte comparison of the two paths is the whole evidence and needs no API.
- **A rewrote-reader must be verified by regenerating its output**, not by reading the new line: after repointing the builder,
  the payload diff was 2,190 insertions / 1,877 deletions and the sample workflow published its current crons instead of the
  retired ones.

## The trigger filter is the part of a gate nobody asserts

A workflow's `paths:` / `branches:` filter decides whether the gate runs at all, and its coverage is never
checked - only the behaviour on commits that survive it. Measured on one corpus repo: `push.paths` listed ten
patterns and omitted the directory every agent commits to (`CLAIMS`), so **373 of 651 commits (57.3%) started no
validation**, 358 of them touching nothing else. Two batches of files carrying literal conflict markers reached
`main` through that hole while the gate reported whatever it last saw.

- **A bare `*.json` does not cross `/`.** GitHub's filter dialect makes `*` stop at a separator, so an
  extension allow-list matches repo-root files only; nested paths need `**/*.json`. A corpus whose data lives
  under `owner/repo/...` is invisible to the first form.
- **Cover the tree, do not enumerate subdirectories.** One tree glob (`owner/**`) replaced ten patterns and took
  blind commits from 57.3% to 0 of 651. Every enumeration is a list that omits the next directory someone starts
  writing to.
- **Assert the coverage, not just the behaviour.** Read the workflow's `paths:` block as text, take the last N
  commits with their file lists from `git log --name-only`, apply the same glob dialect, and fail above a blind
  share (10% on a >= 25-commit sample). Give the job `fetch-depth: 300`: a shallow clone leaves the check one
  commit to look at, which is the same cannot-fail shape it exists to catch.
- Read the filter as text rather than parsing YAML - a bare `on:` key is boolean `True` in YAML 1.1, which has
  already broken one parser in this class of repo.

## `cancel-in-progress` can make a gate that never finishes

On a repo accepting a commit every few seconds, a ref-keyed `cancel-in-progress: true` cancels the validator as
fast as it starts: measured **78 of the last 100 runs cancelled**, 18 failed, 4 succeeded. Whether the gate ever
saw a defect was luck, and the surviving failures read as the only failures.

- Keep push runs cancellable (otherwise the storm queues hundreds) and add a **scheduled run in its own
  concurrency group** with `cancel-in-progress: false`, so a push a second later cannot kill the only run that was
  going to finish. A per-run group (`format('sched-{0}', github.run_id)`) is enough.
- A daily schedule is a report, not a gate; choose an interval the job actually completes inside.
- When quoting a result, name the run that produced it - a cancelled run is not an absence, and an absent run is
  not a pass.

## Two corpus-wide validator blockers that look like your change

`tools/validate_corpus.py` walks directory names while `build_index.py` keys rows by `meta["slug"]`, and the
`index_drift` check compares `meta.get("workflow_state")` with the index's `"unknown"` default. One meta whose slug
differs from its directory by **case**, or one meta with no `workflow_state`, therefore fails the gate fatally
(`MISSING-ROW`, `DRIFT`) on a commit that touched neither. Reproduce at HEAD in a detached worktree first
(`git worktree add --detach <tmp> HEAD`) so the failure is provably pre-existing; then fix it in the same change —
record `workflow_state` from the meta's own `kind`, and normalise the slug to the directory name (lowercase). Keep
`file`/`path` as the true mixed-case workflow filename.

## Verifying the gate landed

- `--self-test` passing locally is not a landed gate. Read the CI conclusion for that commit; a cancelled run is
  not an absence, and an absent run is not a pass.
- When a repo accepts commits every few seconds, its own validator runs are cancelled in bulk — claim "main's tree
  was validated at `<head sha>`", not "this commit was validated".

**Treat the generators as gates, and a generator crash as a failed gate.** The index/page builders sit between the data
and everything a reader sees, so if one crashes the published artefact is frozen — and nothing fails, because the crash is
in a tool the gate loop merely *ran*. Measured: `build_index.py` died with
`TypeError: '<' not supported between instances of 'NoneType' and 'str'` while sorting a `Counter` of quadrant labels,
because one row carried `priority_quadrant: null`; the page could not be regenerated at all and no red appeared anywhere.
Two rules follow.

- **A loop that prints a generator's exit code without acting on it is the swallow pattern one level up.** Run the
  generators in the same list as the gates, collect their return codes the same way, and refuse to publish when any is
  non-zero. "Printed `rc=1` and continued" is how the artefact stayed stale through several cycles.
- **Normalise the label at the source, not at each render site.** A null category is *unmeasured*, so map it to the
  vocabulary's own unknown token (`None -> "Q?"`) where the aggregate is built. One render path already did
  `r.get("priority_quadrant") or "Q?"` while the `Counter` beside it did not, which is why the fix belongs at the
  aggregate: two call sites, one bug, and only one of them survives a null.

## Cross-field invariants catch mislabels no single-field check can see

A verdict can contradict another field on its own row. `verdict: NEVER_RAN` beside a populated
`last_completed_run.at` is self-contradictory, and it happened: two `workflow_call` helpers were filed NEVER_RAN while
carrying runs from that same morning — they simply never run *standalone*, which is what `BY_DESIGN` means in this
vocabulary. Other invariants worth the same treatment: a row whose verdict is GREEN while its own review states a
defect token, a verdict that contradicts its own `verdict_note` (**the consistency gate compares INDEX against review
*documents*, not against the prose note** — one row read `GREEN_VERIFIED` while the note ended "… stays RED: the host
cannot reach the DB"), and a state of `not_in_api` beside a live run time.

When a note states a conclusion in prose, that sentence is a verdict written twice; treat a disagreement as the same
finding as an INDEX-vs-review contradiction, and resolve it against the live measurement rather than either document.

When one fires, print slug + timestamp + the field that disagrees, and name **both** legitimate resolutions (the
verdict is wrong, or the record is) so the fix is a decision rather than a guess. Reclassify the mislabelled rows in
the same change that adds the invariant — a gate that ships already failing teaches people to ignore it.

## Sweep every verdict against its own recorded run, then classify the mismatch

The invariants above compare fields to each other. The cheapest whole-corpus sweep is one step further out: read the
**conclusion of each row's own `last_completed_run`** and compare it with the verdict. Measured over one corpus, eight
`GREEN_VERIFIED` rows had a last run that was `failure`, `cancelled` or `skipped` — and that single symptom was five
unrelated facts:

| recorded conclusion | what it usually is | resolution |
|---|---|---|
| `failure`, and the row's own note cites a **newer** successful run | stale field — the verdict is right, the record lagged | repoint `last_completed_run` at the run the note proves; keep the verdict |
| `failure`, no newer success cited anywhere in the row | genuine | `RED`, citing that run id **and its event** — a `push` run on main cannot be dismissed as fork/PR noise |
| `cancelled` | supersession, not a defect | repoint the record at the last run that *completed*; do not redden |
| `skipped`, job present with **0 steps** | the job is gated off | read the job's `if:` — `vars.X == 'true'` with the variable `false` or absent is `BY_DESIGN` |
| `skipped`, `jobs.total_count == 0` | the zero-job class (`measuring-runs-and-outputs.md`) | not this row's defect |
| no completed run at all, every run of the workflow was cancelled | nothing has ever executed | `NEVER_RAN` **and clear `last_completed_run`** — the consistency gate rejects `NEVER_RAN` beside a completed-run record |

- **Order two cited runs by id magnitude, not by a date string.** Run ids grow monotonically; a formatted date can be
  copied from the wrong field and still look sorted.
- **Reclassify the whole sweep in one change and publish the before/after distribution**, because "five rows left green"
  and "five rows left green for five different reasons" read differently — the second is the finding.
- **A green row whose workflow file is no longer in `contents/.github/workflows` is `BY_DESIGN`**, however green its last
  historical run was. Extend the same check to the tool that compares stored YAML against the remote: when a row's file is
  missing, warn on any verdict starting `GREEN`/`PROVISIONAL` rather than only counting the miss.
- **Keep `cancelled` out of the defect column.** The corpus already treats a cancelled run as supersession; reddening a row
  for one is the same instrument error as reading a capped page as a census.

**A reclassified row inherits gates the green ones never ran.** `check_output_chain` demands a chain on every defect row, and
its schema is strict: `non_writer_readers` must be an **integer** (not `null`) and `writes` must be **non-empty**. For a guard
or auditor that commits nothing, satisfying it honestly means describing what the workflow actually emits —
`no data file: its output is its exit status plus ::error/::warning annotations; a pass is silence` — not inventing a path and
not writing `0` as a placeholder. Measure first (`git add` targets → `cat-file -s origin/main:<p>` → `git grep -l <basename>`);
`state: none` with a measured reader count of 0 is a real, publishable answer for a guard. If the schema cannot express
"writes nothing", say so in the row rather than loosening the gate on the spot.

## Lint hand-written enumerations against the data they claim to describe

A report line listing workflow names is prose pretending to be a query, and it will invent one. An enumeration
written from memory beside a machine-computed count named a workflow that did not exist anywhere in the corpus while
the count next to it was correct.

Check only lines that enumerate **three or more** backticked slug-shaped tokens
(`^[a-z][a-z0-9]*(?:-[a-z0-9]+){1,6}$`). A single backticked token is usually a YAML key (`timeout-minutes`), an
action (`setup-python`) or an HTML id — the broad version of this rule produced **42 false positives against 1 true
one**. On the narrow rule a whole `reports/` tree yielded 4 lines: 3 legitimate (job names quoted from a log, dark
workflows that exist only on a branch) and 1 invented name.

- Allowlist the legitimate exceptions in a JSON file with **a reason per entry** (`job name quoted from a log`,
  `dark workflow: branch-only`), never a bare list.
- `--self-test` proves three cases: fabricated name rejected, clean enumeration passes, allowlisted name exempt.
- **Fix the report; do not baseline the finding.** A slug lint whose own allowlist contains the name that motivated
  it has learned nothing — the correct end state is the gate green because the enumeration now matches the parse. In
  the same pass, regenerate the list from the parse rather than editing the wrong entries by hand: it changed the
  count (15 → 14), corrected a rate (49/day, not 48) and recovered an omitted workflow.

## The structural masks: `continue-on-error` and an unset enforcement switch

`|| echo` is the textual swallow. Two structural ones leave a check looking wired while it cannot fail:

- **`continue-on-error: true` on the gate step** — the step may fail and the job stays green.
- **An enforcement switch defaulting to off** (`PICK_QUALITY_ENFORCE`, an `ENFORCE` repo variable) — the tool computes
  a real verdict, prints `FAIL …`, and exits 0 by design until someone flips it.

A workflow whose header says *report-only by default* is a report, not a gate, and a green job carrying a failed
check is exactly what `SILENT_FAILURE` / `MASKED` name. Being deliberate and documented does not change that.

**Do not flip enforcement on while the check is already failing.** Enforcing a metric that has been red for weeks
makes every subsequent build red, on a repo where a red board already teaches people to ignore it — the same failure
as a swallowed gate, in the opposite direction. Sequence it: (1) fix the underlying measurement or data defect,
(2) re-run and confirm the check passes on its own, (3) then set the enforcement variable so the gate locks in the
fixed state. Record that sequence; do not perform step 3 alone and call the gate repaired.

### One step can be masked three ways at once

Audit every verify step for all three, not one: `continue-on-error: true`, a `|| echo "…"` fallback on the command, and
an error branch that prints and returns 0 (`else: print(f'Error: {d.get("error")}')` with no `sys.exit(1)`). A step wrong
in all three looks wired and cannot fail in any of them — six such steps in one workflow scored it 0/100 on a structural
linter while every run concluded success.

- **Fix all three in one pass, then make the failure legible**: the branch must `sys.exit(1)` *and* print
  `::error::<what failed>`. A bare `print('Error: …')` in a failing step produces no annotation in the UI, so the red run
  has no visible cause when someone opens it.
- **Keep "zero items" a success.** A check that fails when today legitimately has zero rows turns a quiet day into a red
  build. Fail only on the structural condition (response not `ok`, empty body, non-200, parse/JSON error) and print the
  count as information.
- **Read one real run's output before unmasking a check that has been decorative.** Unmasking a currently-violating
  assertion converts a silent workflow into a permanently red one. Confirm the assertions pass on live data (or from a
  dispatch), then remove the masks. If the first run goes red, that red is the evidence the check was wrong — fix the
  check, not the mask.
- **Compile every embedded script before pushing.** A `python3 -c "…"` heredoc inside YAML is invisible to any local
  lint: extract each block — a `run:` string taken from `yaml.safe_load` is **already de-indented**, so strip the YAML
  indent only when slicing the raw file text; stripping a parsed block removes real indentation and manufactures an
  `IndentationError` that exists nowhere in the workflow — then unescape `\"`, and `py_compile` it. An inserted line one space
  off failed the first dispatch with `IndentationError: unexpected indent` — a red that usefully proved the gate had
  become real, and one a pre-push compile would have caught for free.
- **A `$` inside an embedded block reaches the shell, not Python.** The text passes YAML → shell → Python, so a cosmetic
  `f'+${x["pnl"]:.2f}'` dies with `: bad substitution`, and an inserted line with an unescaped `"` terminates the shell
  string early and truncates the block. Use `\"` for inner quotes and drop `$` from output rather than adding a third
  escaping layer; then re-run the compile *and* the execution harness, because a compile-clean block can still fail on expansion.

### Hand-editing a workflow's YAML: three ways to corrupt it silently

- **A line at column 0 terminates the `run: |` block scalar.** Python's indentation is relative to the block content, so
  a top-level `else:` is *eight spaces* in the file. Writing it flush-left ends the scalar and the parser then reads the
  rest of your python as YAML — the errors read `mapping values are not allowed here` or `while parsing a flow mapping
  … expected ',' or '}'`, neither of which points at the real mistake. Derive the insert indent from an existing line
  inside the block, not from how the python should look.
- **Keys of a list-item mapping sit at list indent + 2.** For `    - name: X`, a sibling `id:`/`if:` goes at six
  spaces; four makes it a stray sibling of the list item and the file stops parsing.
- **Re-parse after every mutation** (`yaml.safe_load`) rather than once at the end of a batch. One bad insert
  invalidates everything after it, so a single closing parse tells you the file is broken but not which edit did it.
- **A duplicate key parses fine in PyYAML and is rejected by GitHub.** Adding a second `env:` block to a step that
  already had one produced `'env' is already defined (Line: 222, Col: 7)` and every dispatch returned
  `HTTP 422: failed to parse workflow` — the file was unparseable on `main` while every local check passed, because
  PyYAML resolves duplicate mapping keys silently (last one wins). Parsing is not validation: validate with a loader
  that raises on a repeated key, and re-validate the exact file you are about to push.
- **A step's keys are a mapping, not a fixed order.** `continue-on-error` can sit *after* `run:`; three attempts to
  remove it failed because each scanned only the lines between `- name:` and `run:`. When you add or delete a step key,
  walk the whole step block up to the next `- name:` and re-parse at the end.

### Drive the block with stubbed binaries; a compile is not a pass

Compilation cannot see a `KeyError` on row 400, a `bad substitution` at expansion time, or an f-string that formats a
`None`. Build one harness and reuse it — it is the difference between "the YAML looks right" and "this step provably
fails on the shapes that matter":

- Take the block from **parsed** YAML (already de-indented), substitute every `${{ … }}` with a plausible value, and
  write it to a `.sh`.
- Put stubs **ahead of `PATH`** rather than editing the block: a `curl` that prints the contents of `$CANNED`, and a
  `python3` shim that `exec`s the real interpreter (the runner has `python3`; a Windows host often does not, so the
  shim is what makes the same block runnable locally).
- Drive a **case matrix**, not one call: a good payload; a good-but-empty payload; an application-level failure
  (`{"ok": false, …}`); an empty body; and a non-JSON body (`<html>502 Bad Gateway</html>`). The last two are exactly
  what a `|| echo` / `|| true` mask used to convert into success.
- Assert the exit code **and** the annotation text for each case, and record the before/after matrix in the report —
  "before: 0/0/0/0/0, after: 0/0/1/1/1" is the evidence that the step became able to fail.
- Run the same matrix against the **unmodified** block first. That is how a real latent crash surfaces: a step green for
  months raised `KeyError: 'algorithm'` the first time it ran unmasked, because a hard subscript was fed by a row that
  did not carry the key. Fix the block (`.get(default)`, tolerant coercion), not the matrix.
- Keep "empty but valid" a success and give it a `::warning::`. Failing on zero rows turns a quiet period into a red
  build; the matrix has a separate case for it precisely so the two are never conflated.

### The fifth shape: no failure arm at all

A mask rule that looks for `continue-on-error`, `|| true` or an unread `outcome` will report zero findings against a step
that cannot fail, because the defect is not a swallowed status — it is a conditional with **nothing to fail**:

```bash
if [ "$status" = "200" ]; then
  echo "   $url ($status)"
else
  echo "   $url ($status)"      # identical arm
fi
```

No mask token exists to match, so this survives every swallow-detector and reads as a wired check in every review that
greps for one. A failed upload and a live deploy then look the same, on the workflow that publishes the site.

- **Detect it structurally:** inside a verify/probe-shaped step, flag any `if` whose failure arm neither exits non-zero
  nor emits `::error::`. Require both, because a bare `print("Error: …")` in a failing step leaves the red run with no
  visible cause.
- **It surfaces from a different gate first.** This one was found by verdict-consistency, not by the mask rule: INDEX
  said `GREEN_VERIFIED` while the row's own review said `SILENT_FAILURE`, and investigating the contradiction is what
  reached the step. Treat an unexplained verdict contradiction as a pointer to a defect class you cannot see yet.
- **Measure the target before making the check real:** curl every URL first, so an unmasked assertion that passes today
  is not a permanent red added to a repo whose red board already gets ignored.

### The fourth layer: a tool whose exit status does not encode its verdict

Read the script before blaming the YAML. A gate that computes `FAIL`, prints `# GATE: FAIL (need DSR>=0.85)`, and
`return`s 0 has no failure path at all — un-masking its step would change nothing, and its verdict has never been
visible to CI or to anyone scanning green runs. This is the strongest form of the class: the mask is decoration on a
tool that could not fail on its own.

**Grep the script for `sys.exit` before anything else.** Zero occurrences means no unmasking, `--fail-on-gate` flag or
threshold can ever make it fail — the only failure path is an uncaught exception, and a mask is the whole distance
between that and a green run. One 26 KB monitor had no `sys.exit` call at all while printing a health verdict every
hour; unmasking it changed nothing on a healthy run (which is the useful proof it was safe to unmask) but the verdict
still reaches CI only as a log line.

- Give the tool an opt-in enforcement flag (`--fail-on-gate`, exit code 3) and a machine-readable one-line verdict on
  stdout (`GATE_VERDICT: FAIL DSR=0.0`), but leave the default at exit 0 while the measured result is legitimately
  negative. A research verdict is not a build break; *"the gate ran and said no"* and *"the gate did not run"* must be
  distinguishable, and only the second is a defect.
- **A measured not-OK verdict is a `::warning` plus the payload in the job summary, never a red build.** Enforcing a
  permanently-failing gate teaches everyone to ignore red on that repo — the same end state as swallowing it.

**And the mirror case: an exit code that *is* the verdict conflates a crash with a finding.** A health monitor exits 1
when it reports `issues_detected` and 0 when healthy — and a traceback also exits 1, so with a `|| true` on the call a
crash, a genuine defect and a healthy run are all green. Do not unmask by deleting the fallback alone: grep the script for
the marker it prints immediately before exiting (a status line such as `OVERALL STATUS:`) and branch on it.

- **No marker → it crashed:** emit `::error title=<tool> crashed::` and exit 1.
- **Marker present with a non-zero code → a verdict:** emit `::warning` naming the condition and leave the run green,
  because a permanently-broken upstream is the incident and a red build on top of it only buries the cause.
- Drive all three shapes as stubs (`healthy`, `issues`, `raise`) before shipping; that matrix is the only evidence the
  split works.

### Restore failure semantics after the producer, not before it

Do not un-mask producer steps whose output a later step commits: a failed producer skips the commit step and silently
stops the data refresh, which is worse than a stale-but-known state. Keep the masks on the producers and add one final
step:

```yaml
- name: "Gate: step outcomes and gate verdicts"
  if: always()
  env:
    O_PROBE: ${{ steps.probe.outcome }}      # pre-mask result, before continue-on-error
    O_OTHER: ${{ steps.other.outcome }}
  run: python3 - <<'PY'
  # exit 1 if any outcome != 'success'; else print ::warning per measured verdict
  PY
```

- **`outcome` is the pre-mask result** — `conclusion` is post-mask and will read `success` on a step that failed.
- Give every producer step an `id:` or the aggregator cannot address it.
- The aggregator also surfaces verdict files nothing else reads (verdict JSON committed into `data/`), which is how a
  gate that had been printing FAIL into green runs becomes visible without changing its threshold.
- Its own name must be quoted when it contains `: ` (`- name: "Gate: outcomes"`), or YAML parses the colon as a
  mapping and the whole workflow is invalid.
- **Every `steps.<id>.outcome` reference must resolve to an `id:` in that same job.** With no `id: execute` the
  expression evaluates to the empty string, `'' != 'success'`, so the aggregator goes red on a run where every producer
  succeeded and the error names a step that does not exist. The mirror image is worse: a reader guarding a branch that
  can never match reads exactly like a passing gate. After editing, compare the reference set against the job's ids
  mechanically (`refs ⊆ {ids}`) instead of waiting for a dispatch — shipping the aggregator before its `id:` keys is
  the natural result of restoring a file mid-edit and re-applying only one of the two changes.

## An "advisory mode" fallback makes a gate decorative, and its baseline can vanish

```bash
if [ -f GHACTIONS_LIVE/quality_baseline.json ]; then
  tool --check --baseline GHACTIONS_LIVE/quality_baseline.json
else
  echo "no baseline yet - advisory mode (first run writes it)"
  tool --dry-run > /dev/null   # exits 0
fi
```

The `else` branch prints a reassuring sentence and exits 0, so the gate blocks nothing whenever its baseline is
missing while the log reads like a status ("advisory") rather than a hole. Two traps compound it:

- The phrase is **echoed as script text** on runs where the enforced branch actually ran, so grepping for it finds a
gate that is working. The enforced path announces itself differently — `--check (baseline): 0 NEW … of N total`.
- The baseline was never written by the workflow. It arrived inside an unrelated `Update … [skip ci]` data commit that
  swept it into the tree. Anything that arrives by accident leaves by accident: one scoped `git add` or clean checkout
  returns the gate to advisory mode silently.

Rules:

- **Require presence loudly.** If the baseline file is absent, emit
  `::error title=<name> baseline missing::` naming the exact re-create command and `exit 1`.
- **Never auto-recreate it.** Calling `--write-baseline` on every run silently accepts whatever the tree looks like at
  that moment; re-creating a baseline must be a reviewable act, not a side effect.
- **Check that some step actually writes it.** A `--write-baseline` flag in `--help` is not a maintainer — grep the
  workflow for the flag before concluding the file is maintained.
- **A baseline is "known and tolerated", not "clean".** Say so wherever the count is quoted, and treat P0 classes
  sitting in a baseline as a decision someone should make rather than an inherited default.

## A red gate is two different facts: "found the thing" or "could not run"

A gate's failure is its product, so a red conclusion on a gate workflow is not evidence the gate is broken. Separate the two
before writing a verdict, because only one of them is a defect:

| red because | reading | verdict |
|---|---|---|
| it evaluated its input and rejected it | the gate works; the finding belongs to whatever it rejected (a PR, a diff, a data row) | not a workflow defect — record what it rejected |
| it could not read its input at all | the gate cannot run | workflow defect |

A guard that fails a pull request because a metric regressed is doing its job; a guard that crashes because its input file is
absent fails for a reason unrelated to every PR it runs on. Measured: the oldest unbroken failure in a corpus — red on every
run for seven months — read `alpha_engine/data/strategy_performance.json` and that path **is not in the repository at all**
(`raw.githubusercontent` → 404, and a `` `git/trees?recursive=1` `` walk of 56,873 blobs found no matching path, only four
tools/tests named after it). `open()` raised, the script's `except Exception` printed `ERROR reading PR-head file` and
`sys.exit(1)`, so the gate never compared anything.

- **The tell is an asymmetry inside one gate.** The same script read the file at the PR base through
  `git show <sha>:<path>` inside `try/except CalledProcessError` and tolerated absence there (`prev = None`), while the head
  read treated absence as fatal. When one side of a comparison tolerates a missing input and the other does not, the fatal
  side is a bug in the gate, not a property of the data.
- **A generated or gitignored input can never exist in a clean checkout.** If the path is produced at runtime (a payload, a
  cache, an index rebuilt by another workflow), a gate reading it from the tree is broken by construction — check
  `.gitignore` and grep the workflow tree for whatever rebuilds it before assuming someone deleted a file.
- **Fix it as absent-input-is-not-a-regression:** catch `FileNotFoundError` specifically, print a `::notice::` naming the path
  and why it is absent, and exit 0 — while leaving a **corrupt** file an `exit 1`. Tolerating only the missing-file case keeps
  the gate's teeth for the case it was written for (a writer that replaces instead of upserting).
- Verify the edit by extracting the embedded block from parsed YAML and compiling it; a `sys.exit` inserted at the wrong
  indent inside a heredoc is invisible to a YAML parse and reddens the gate for a new reason.

## Prove the defect exists before you write the fix

Plausible-looking YAML defects are often not defects, and "fixing" one ships churn against a working gate. Two in one
session were mirages: a line that read as an unterminated quote swallowing the next `if` (the quote closed on the
following line), and a manifest entry naming a `::error::` string that a previous edit had never actually written
because the multi-line regex matched nothing and the file was unchanged by it.

- **Extract the block from the parsed YAML, substitute every `${{ … }}`, then run it** — `bash -n` first, then
  execute with the expressions replaced by plausible values. Reading the raw file through a display that truncates or
  wraps lines is how a correct quoting pattern looks broken.
- **Test the mask both ways before claiming it:** the same block on the current tree and on `origin/main` under the
  same inputs. "0 on every failure shape" is the evidence that matters; "it has `|| echo` in it" is a heuristic.
- **After any edit whose diff is empty or unexplained, re-read the file and assert the exact string you claimed to add.**
  An edit that changed 0 bytes is silent; the survival-gate entry that cites a string never written is what catches it,
  and that is the gate working, not failing.
- **In a batch of replacements, verify each one separately — a partial hit reports success.** Editing a workflow's embedded
  program by `str.replace` silently no-ops any anchor whose whitespace does not match: an unindented
  `UPLOAD_COUNTS = {}` misses the same two lines sitting ten spaces deep inside the `run: |` block, and the file is returned
  byte-identical for that replacement. When another replacement in the same batch *did* apply, the overall change-detector
  prints `changed: True`, the YAML still parses, the job count is still right — and the half that mattered is missing.
  Assert the **new definition** exists (a `def`, a constant, a function body), not merely that the identifier appears: a
  call site added in the same edit satisfies a naive `in` test while the thing it calls does not exist. Grep for each new
  construct and compare the expected occurrence count, then let the runtime probe decide — running the helper against a
  real path and a non-matching one is one call and settles it.
- **Never weaken the manifest to match a claim.** Make the claim true (add the `::error::` the entry promised) rather
  than editing the assertion down to `must_contain` nothing.

## Check the values, not the coverage, before widening an accepted field set

A detector reports most rows missing a required field, and the tempting fix is to accept an alternative field that is
present on nearly all of them. That is usually laundering. Measured: 447 of 453 rows missing `source_system` carried
`_writer: active_picks_sync_live` — accepting `_writer` would have reported 0% missing while naming the *copier* on
every row, telling a reader nothing about which system produced the signal.

- **Print the distinct values of the candidate field (`Counter`) before accepting it.** One repeated value that names a
transport, sync or commit step is not provenance.
- **Prefer fixing the handoff.** If the upstream row carries the field and the writer builds its output dict field by
  field, forward it there; the coverage number then improves on its own as new rows arrive.
- **Leave a genuinely absent value absent.** The gate must keep counting those rows, or the metric stops meaning anything.
- **Say whether history can be backfilled.** If it cannot (the source-of-truth file holds 31 rows and the ledger 500),
  state that the number only improves going forward — otherwise a flat line reads as a broken fix. Quote the post-change
  measurement even when it is worse than the pre-change one.

## A merged fix can silently disappear; assert that it survived

`git add -A`, a `-X theirs` merge, or a hand-edit drops another agent's line while the workflow that carried the fix
stays green — nothing it asserts is missing, so the loss is invisible. A repo with several concurrent writers needs a
survival check, not a promise.

- **Manifest of signatures, not of prose**: per fix record `path`, `must_contain` (a string the fix introduced),
  optionally `must_not_contain` (the defect string it removed), and the validating run id. `must_not_contain` is what
  catches a revert that *restores the bug* — a presence-only check passes on a file that was fixed and then regressed.
- **Keep it textual.** The gate asserts the change someone proved is still in the tree; it must not re-review the fix,
  or it becomes a second, weaker verdict layer that disagrees with the first.
- **Self-test needs four fixtures**: intact → `ok`, content gone → `lost`, defect string back → `regressed`, file
  deleted → `missing-file`. Three of four is a gate that misses the case you most want.
- **Null the run id rather than invent one.** A fix diagnosed from a run whose retry succeeded has no single run that
  proves its failure path; writing a plausible-looking id makes the check look stronger than its evidence.
- **The gate cannot see a fix that was never listed** — state that limit in the gate's own docstring, and add the
  manifest entry in the same PR as the fix. That rule has no enforcement; the only mechanism is the author.

## Ratchet a pre-existing violation instead of blocking on it

When a repo already violates a rule (hundreds of hardcoded credentials, dozens of stale rows), a new blocking gate
fails immediately and gets baselined into noise — the failure mode in `## Loosening an existing gate`, inverted. Freeze
the present set and fail only on **growth**:

- **Baseline the fact, not the value**: for secrets store `file`, `kind`, `name` and `count` — never the literal, so the
  gate does not re-publish the thing it polices.
- **Fail three ways**: a new entry, a grown count, and a new instance in a different syntactic position (a `?key=` URL
  when the baseline only knew `env:` blocks). Scanning one shape and calling the class covered is how half the exposure
  stayed invisible.
- **Report entries that disappeared** (`--tighten`) and print which ones. A ceiling with no floor silently accepts a
  file that was fixed and later regressed; the tightening report is what makes it a ratchet rather than a snapshot.
- **Before regenerating a baseline, prove the tightening masks nothing.** Run `--check --baseline <the OLD baseline>`
  against the current tree first. `0 NEW blocking violation(s)` means every current finding was already known, so
  shrinking the file only drops entries that no longer fire; a non-zero result means the old baseline was already stale
  and regenerating would silently accept growth. Put that check in the change that tightens it. Pass the baseline path
  **absolute** — a relative one resolves in the tool's working directory, and a path that misses silently takes the
  no-baseline branch, which reads exactly like a pass.
- **A literal in `env:` is printed into the public log; only `${{ secrets.* }}` is masked.** The runner echoes each
  step's `env:` block in its `##[group]` header, so a hardcoded credential is published a second way, beyond the
  committed bytes — the hardcoding is the exposure, not only the file. Say which fix does what: moving the value to a
  secret stops future logs printing it, and only rotation un-publishes a value that has already been public.
- **Self-test all five**: baselined passes, new fails, grown fails, alternate-position fails, removed is reported.
- Name the blocker in the baseline's own `note` — who owns the rotation/cleanup and why it is pending — so the next
  reader does not re-report the exposure as a discovery. Deleting the literals does **not** un-publish a secret that has
  been in a public repo; only rotation does, and the gate should not imply otherwise.
