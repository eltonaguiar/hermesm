# Verifying a gate: filters, counters, fixtures, deploy diff gates

A gate is only a gate once something has proved it can fail. Every rule below was learned by shipping a gate
that looked correct and wasn't.

## A widened path filter is unproved until a commit touches ONLY that path

GitHub matches `on.push.paths` against changed files, and a pattern that matches nothing behaves exactly like
no pattern: no run, no error, no annotation. A commit that edits the workflow file matches the old filter too,
so its green proves nothing about the new pattern.

1. Resolve the real path with `git ls-files '*<dir>/*'` before writing the glob. In a multi-repo corpus every
   per-repo directory sits under `OWNER/<repo>/`, so a root-anchored `_state/**` matches zero files while
   `OWNER/**/_state/**` matches all 68 of them.
2. Push the filter change and nothing else.
3. Push a second commit touching only one harmless file under the newly-covered path (a timestamp field) and
   confirm a run appears for that SHA. No run means the glob is wrong; fix and repeat.
4. Never call the filter verified on the strength of step 2.

### A bare `*.ext` filter is root-only — a gate that cannot see

GitHub evaluates `paths:` with minimatch semantics where `*` does not cross `/`, so `*.json` matches only files
at the repository ROOT. In a monorepo nearly every file is nested, so the pattern matches almost nothing and the
workflow behaves as though it had no trigger: no run, no annotation, no error, no red badge.

Recognise it by the badge that looks best: **a guard with hundreds of runs and a 0.0% failure rate while the
defect it exists to catch is sitting on main.** A clean tree does not produce 700 green runs and zero failures
across years of unreviewed commits — inputs that never arrive do. A comment above the pattern is not a test of
the pattern either; one such comment defended `*.json` as "the founding case" while the glob structurally could
not match the nested JSON that had just landed with conflict markers.

Write `**/*.<ext>` for every extension in BOTH `push` and `pull_request`, keeping negations last (`!docs/**`).

**Prove the filter by placement, not by a run.** Same broken content, two locations, three observations:

| placement | filter in force | expected |
|---|---|---|
| repo root (`canary.json`) | old `*.json` | run created → fails (control) |
| nested (`canary_nested/proof.json`) | old `*.json` | **no run created at all** |
| the same nested file | new `**/*.json` | run created → fails, log names `canary_nested/proof.json:2:<<<<<<< HEAD` |

Two traps. A canary branch frequently produces **zero runs of any workflow** (most guards scope `push` to main),
so one workflow's absence proves nothing until a control row shows the push fired something. And cherry-pick the
filter fix onto the already-broken canary: that is what upgrades "the job now starts" into "the job reaches the
nested file and refuses it". Quote the matching log lines from the failing run — the contention between the three
rows is the evidence.

### A consistency gate that never reads the field that drifts

A gate that compares field A against the artifact but never field B lets B drift forever. One trigger gate checked
recorded `triggers` and `crons` against the stored workflow YAML — so three rows kept `event_type: schedule` while
their own YAML had the `cron:` line commented out and only `workflow_dispatch` live. The corpus counted three
retired crons as live scheduled work for as long as nobody summed the column, and the gate passed 445 rows at a
time because `event_type` was never an operand.

For every derived label, assert it is a MEMBER of the parsed source set (the recorded primary event must appear in
that file's actual `on:` block), not merely that the aggregate it belongs to is plausible. Do not judge empty or
`unknown` labels: an unknown is an admission of ignorance, and failing it pushes agents to invent a value.

Prove the rule by reintroducing the defect on real data — set one row back to the wrong label, rebuild the index,
confirm `exit 1` with the precise message (`INDEX event_type event_type=schedule != YAML
triggers=[workflow_dispatch]`), then restore and confirm `0`. A rule that only passes its fixture has not met the
defect it was written for.

### Publish the field a number was counted from, not just the number

One word can be three counts in one dataset. "Scheduled workflows" was 341 rows where `category == "scheduled"`,
346 rows whose `triggers` list contains `schedule`, and 349 rows with `event_type == "schedule"` — all defensible,
none of them "the" number, because eight rows carry a schedule trigger *and* a push/PR primary event, so the two
fields file them differently. Three surfaces published 341, 346 and 349, and each looked correct in isolation.

- Compute the count from **one named field** and print that field beside it. Where two fields can disagree, state the
  relationship instead of picking a winner: "346 carry a schedule trigger, of which 338 are scheduled only; the other
  8 also fire on `push` or `pull_request`".
- When a split appears, decide whether it is definitional or a defect before documenting it. Three of those rows had
  `event_type: schedule` while their own YAML had the `cron:` line commented out; correcting the data collapsed 349
to 346 and left only the genuine 8-row overlap. Most of the ambiguity was stale labels, and publishing all three
  numbers as "definitions" would have preserved the defect as policy.
- Bake every variant from the same field so a later fix cannot leave one surface quoting the old number. A guard id
  per number beats a prose sentence that quietly restates one of them.

### Prefer a data-backed exclusion over an allowlist

A lint gate that flags "3+ identifiers in a row must name a real workflow" will eventually flag your own
identifiers — baked HTML element ids, metric names, sidecar keys. The reflex fix is an allowlist; it goes stale and
quietly grants exemptions forever.

Exclude by data instead: a token the published page actually uses as an `id` cannot be a claim about a workflow, so
load the id set from the page and subtract it. That cannot be abused to hide a fabricated workflow name, because
that would require adding a matching id to the page — a visible change. Keep the allowlist for the residual cases
that have a stated reason (job names, branch-only workflows) and cover the new exclusion in the gate's `--self-test`.

## A gate that recomputes from a shared, mutating tree fails on somebody else's commit

If a published literal is checked against a value computed **live** from files other agents also write, the gate
does not measure drift — it measures whoever committed last. A page literal for "N reviews meet the rubric" was
recomputed at check time by importing the review counter, so each qualifying document a peer added moved the
expected value and failed every page baked minutes earlier: the gate ran ~26% failures over 300 runs, and three
consecutive failures were on three DIFFERENT agents' commits, same step. Everyone learns to ignore it.

Separate the two questions, and give each its own severity:

1. **Does the page disagree with what was written?** — a hand-edit. Fatal. `--bake` records the literals it wrote
   into a sidecar (`data/page_manifest.json`); `--check` compares the page against the manifest, not against a
   fresh computation.
2. **Did the data move after the bake?** — peers committed. `::warning::` naming the drifted ids and exit 0,
   with a `--strict` flag for the caller that wants it fatal.

Keep the old behaviour when no manifest exists, so the change cannot silently weaken the gate, and aim the
self-test at the new path (perturb one literal, expect `page says '1', baked value is '5,839'`).

Publish the post-fix number, because the gate cannot produce its own evidence: **10 consecutive successes and 0
failures in the 14 minutes after the fix**, in a window that had produced three failures before it.

## A gate over append-only evidence fails on loss, warns on growth

Peers add review documents, logs and rows continuously, so a published count is stale within minutes and a
byte-equal gate goes red on *growth*. A gate that is red for expected behaviour trains everyone to ignore red,
which is the failure the gate exists to prevent. Fail only when the tree holds FEWER items than published
(evidence was lost); emit `::warning::` naming the deltas and exit 0 when it holds more.

Flip the fixture with the gate. A self-test that ADDED a file and required a non-zero exit was asserting the
old rule and had to be rewritten to REMOVE a tracked file and require the failure — otherwise the gate's own
proof tests the behaviour it no longer has.

## Two writers, one field: normalise in every reader, then prove parity

When two published surfaces carry the same fact and different code writes each, they drift. A label drift
(`disabled_manually` in one, `disabled` in the other, `disabled_inactivity` from the API) silently zeroes every
count, filter and badge that compares one exact string — the page keeps rendering, just with 0 where 45 belongs.

Normalise by prefix in each consumer (`state.startswith('disabled')`) rather than picking a winner, and add a
parity check comparing the two surfaces row by row: label synonyms normalised, a differing value, a missing row
or a row-count mismatch fails, with a self-test that perturbs one row.

## Skip a deploy when nothing changed — compare content, not timestamps

For `workflow_run`-triggered deploys that re-upload an unchanged bundle:

1. Pick sentinel artefacts — the data files the upstream regenerates plus the pages it republishes.
2. Hash them with volatile keys stripped (`generated_at`, `updated_at`, `timestamp`, `as_of`). A payload with a
   per-run timestamp never matches otherwise, so the guard looks installed and skips nothing.
3. Fetch the live copies and set `unchanged=1` only when every sentinel matches; gate the upload steps on it.
4. Scope the step to `workflow_run` only. `push` and `workflow_dispatch` are an explicit content change or an
   explicit request and must always deploy.
5. Fail OPEN: missing local file, unreachable site or unparseable body all mean deploy.

Prove it with three runs: one that deploys on a real diff, one dispatch that skips the gate and still uploads,
one that prints the skip line with every upload step `skipped`.

Expect most triggers to legitimately differ when a sentinel is bot-regenerated hourly or 3-hourly — the gate
then skips only between those commits. Measure the skip:deploy ratio over a day before quoting minutes saved;
"N no-op deploys/day" is an estimate, not a measurement, and repeating it as fact is how an optimisation gets
credit it did not earn.

## A gate that refuses must not destroy its own evidence

A gate that rejects a payload and then declines to write it leaves nothing to inspect afterwards, so the
same refusal can repeat for weeks with no diagnosable output. A publisher red on 9 of 30 runs for one
reason survived exactly this way: the message named only the offending key, and the payload it rejected
was never persisted anywhere.

Keep the raise and print the disputed fields to stderr immediately before it — behaviour is unchanged
(still refuses, still collapses byte-identical copies) and the next occurrence names the collision in
the run log:

```python
differing = {k: (prev.get(k), row.get(k)) for k in set(prev) | set(row) if prev.get(k) != row.get(k)}
print("CONFLICT %r: %d differing field(s)\n%s" % (name, len(differing), json.dumps(differing, indent=2)),
      file=sys.stderr)
raise ValueError(...)
```

Test both branches of the gate before landing the observation: a synthetic conflicting pair (still
raises, now prints) and a byte-identical pair (still collapses). Then read the dump for what it implies:
differing sample sizes (`n: 108 vs 34`) mean two *sources* collide, not that one row was duplicated —
that distinction decides which producer to fix, and getting it wrong rewrites a payload's meaning.

## One fact, one counter — grep the tooling before adding a measurement

Before adding a gate, a counter or a report for a gap you just found, search the tooling for the same
measurement: `grep -rl "<the metric>" tools/` and read the docstring of anything that matches. A repo that has
lived with a gap long enough to discuss it usually already measures it, and says how in the tool's own
rationale — one review counter's docstring spelled out that only a handful of documents met the corpus's
rubric, i.e. the exact finding a fresh script was about to "discover" and gate.

Two counters for one fact drift, and then the disagreement becomes a false finding that costs a cycle to
disprove. If the existing number is already right and only the *decision* is missing, the remaining work is
the decision — not another measurement. Delete the draft rather than shipping a duplicate, and say in the
report that the gap was already instrumented.

## A checker that reports FAIL on a green run

Three mechanisms make a gate structurally unable to fail, and they combine silently:

1. **A pipeline reports the last command's status.** `python tools/gate.py | tee /tmp/gate.log` then
   `echo "rc=$?" >> "$GITHUB_OUTPUT"` records **tee's** exit code, so `rc` is 0 whenever tee writes — even
   though the tool exited 1. Fix with `set -o pipefail` at the top of the `run:` block (or read
   `${PIPESTATUS[0]}`). Prefer fixing it ONCE at job scope — `defaults: {run: {shell: bash -euo pipefail {0}}}` —
   when a job has several such pipelines, and treat that default as the actual fix: per-step `|| { echo ::error; exit 1; }`
   edits are decorative until the shell preserves the failure.
   **The dead arm is the diagnostic.** `cmd | tail -5 || echo "::warning::failed"` under `bash -e` never prints the
   warning, because the `||` is asked about `tail`. Reproduce it in one line before touching the workflow:

   ```
   bash -e -c 'python3 -c "raise SystemExit(3)" 2>&1 | tail -5 || echo NEVER_PRINTED; echo reached_end'
   # never prints NEVER_PRINTED, exits 0 -> the guard was never reachable
   ```

   The same applies to a bare `|| true` appended to a heredoc (`python3 <<'PYEOF' 2>&1 || true`): it looks like a
   tolerated optional step and is simply a removed guard.
5. **A credential-absent branch exits 0.** `if not all([host, user, pwd]): print("::warning::skipping"); sys.exit(0)`
   reports a successful deploy that deployed nothing. A GitHub secret that does not exist resolves to the **empty
   string**, so a renamed secret takes this path silently and the site keeps serving the previous build. Missing
   credentials must be `::error` + a non-zero exit (or an explicit skipped status), and the check must treat `""` as
   absent. Verify by running the extracted step with the variables unset and asserting the exit code — not by reading
   the annotation in the YAML.
2. **A step named "Fail if …" that only annotates.** `echo "::warning::gate FAILED"` is not a failure: the
   step exits 0, the job is green, and the annotation is the only trace.
3. **Every step `continue-on-error: true` with no aggregate check.** Each crash is downgraded to success at
   the step, so no later step ever sees a failure and the run's green means "the YAML could not fail".
4. **`continue-on-error` on one BRANCH of a fan-out.** A three-host FTP deploy with continuation on the second
   host reported run, job AND step all `success` while its log carried
   `##[error]FTPError: 530 Login authentication failed` and the next line was `Post job cleanup` — that green
   meant "two of three published". Per-target work needs a per-target status object and an
   `::error title=<workflow>-target-failed::[<target>]` annotation, so a partial publish cannot read as success.

**Detect it from a run that is already green.** For a `conclusion: success` run, grep its log for `##[error]`,
`Traceback (most recent call last)`, and the tool's own verdict line (`FAIL`, `passed: false`, a check table):
if the tool printed FAIL and the job is green, that is the defect, whatever the badge says. Two corroborating
signals: a guard step whose `if:` is `steps.<id>.outputs.rc != '0'` that shows **skipped** proves the recorded
rc was 0; and a step conclusion of `success` whose log carries `##[error]Process completed with exit code 1`
proves a `continue-on-error` downgrade.

**Prove the mechanism with a two-line local reproduction** on the real data, and quote both lines — reviewers
rerun these instead of trusting prose:

```
python tools/gate.py | tee /tmp/a.log; echo rc=$?      # FAIL — …      rc=0
set -o pipefail; python tools/gate.py | tee /tmp/b.log; echo rc=$?   # FAIL — …   rc=1
```

**Decide policy separately from truthfulness.** A cap the live data is far past (measured baseline 3× the cap)
is not a CI bug — enforcing it reds every scheduled run and trains people to ignore red. Fix the truth first:
truthful rc, an `::error title=<gate>::` annotation naming the measured value, and a header comment that says
REPORT-ONLY. Put the hard failure behind one switch (`if: vars.<GATE>_ENFORCE == '1'` → `exit 1`) so enabling
it later is a setting, not a code change. Never reach for the other "fix": raising the cap to match the data.

**Pick the severity by what the finding IS, and never leave it as a bare log line.** A condition the job should refuse to
continue is `::error` + `exit 1`. A backlog is `::warning`: name the count *and* the denominator in the annotation
(`724 production strategies have no backtest coverage (matched=419)`), and add a `--max-<metric> N` flag so a caller can
opt into `exit 1` above a threshold of its own choosing. Converting an `info`-only finding into a `::warning` is often the
entire fix — the run page carries it, the job's contract is unchanged, and "the audit was green" stops being
distinguishable from "the audit was silent" without inventing a new failure mode nobody asked for.

Report the data gap as its own defect with the number that proves it (`missing_provenance_pct 89.62 vs cap
30.0, n=501`) — "the gate is green" and "the data is fine" are opposite claims, and only one of them is true.

## A gate can also fail to FINISH: `cancel-in-progress` vs a storm-commit repo

A gate has three ways to be absent, and they need three different proofs: it cannot FAIL, it cannot SEE the commits,
and it cannot FINISH. The third is the least visible because the badge is honest — a cancelled run is correctly grey.

`concurrency: {group: <wf>-${{ github.ref }}, cancel-in-progress: true}` on a repository that accepts a commit every
~15 seconds means every new commit cancels the run in flight, so the gate rarely reaches its own report. Measured on a
corpus validator: **78 cancelled / 18 failed / 4 succeeded out of the last 100 runs**. Whatever that gate concluded
about a defect was luck, and widening `paths` makes it worse, not better — more triggers, more cancellations.

Split the two jobs the trigger list is doing:

```yaml
on:
  push:            # immediate, best-effort, cancellable
    paths: [...]
  schedule:
    - cron: '*/30 * * * *'     # the guarantee: validates whatever main holds

concurrency:
  group: corpus-validator-${{ github.event_name == 'schedule' && format('sched-{0}', github.run_id) || github.ref }}
  cancel-in-progress: ${{ github.event_name != 'schedule' }}
```

A scheduled run keyed by `run_id` occupies its own group, so a push arriving one second later cannot kill the only run
that was going to finish; push runs stay cancellable so a commit storm cannot queue hundreds of them.

- **Measure before claiming a gate works at all:** histogram `conclusion` over the last 100 runs
  (`/actions/workflows/<file>/runs?per_page=100`). Dominated by `cancelled` means no verdict exists — not a passing one.
- **One daily cron is not a gate.** A `41 5 * * *` schedule in a repo that commits 200+ times an hour reports on a tree
  that has been replaced thousands of times since. If the interval is longer than the churn, it is a report.
- **Cite the scheduled run, never a push run,** when the user asks whether a gate passed. Push runs are evidence about
  the commit that happened to survive.

## Measure trigger coverage by replaying `paths` against real commit history

A `paths:` list is a claim about which commits reach the gate, and it is measurable offline without running anything.
Replay the workflow's own globs over the last few hours of commits and count how many would start nothing:

```python
def glob2re(p):                      # minimatch: `*` does not cross `/`, `**/` may match zero dirs
    out, i = "", 0
    while i < len(p):
        if p.startswith("**/", i): out += "(?:.*/)?"; i += 3
        elif p.startswith("**", i): out += ".*"; i += 2
        elif p[i] == "*": out += "[^/]*"; i += 1
        else: out += re.escape(p[i]); i += 1
    return re.compile("^" + out + "$")

blind = [sha for sha in log
         if (files := changed(sha)) and not any(r.match(f) for r in rx for f in files)]
print(len(blind), "of", len(log), "commits start no validation")
```

Measured on one corpus: **57.3% of 651 commits started nothing**, and 358 of those touched only the claim/ledger
directory — the single most frequent commit type in the repository was the one the filter did not cover. Adding the
missing directory took it to 1.2%; covering the owner tree as a tree took it to **0 of 651**.

- **Cover the tree as a tree (`OWNER/**`), not by enumerating subdirectories.** Every enumeration is a future hole: the
  directory that appears next week is silent, and nobody re-derives the list.
- **Do the arithmetic in the measurement, not by eye.** A prefix test (`f.startswith("eltonaguiar/")`) counted 645 of
  651 commits as covered when the actual globs covered 278 — off by a factor of two in the direction that hides the bug.
- **Case matters.** `*.md` does not match `.MD`; a corpus with both extensions needs both patterns.
- Re-run the replay after any change to `paths:` and quote the before/after percentage; "I added the directory" is not
  evidence that the hole is closed.

## A self-test that is red on every run is worse than no self-test

When a validator gains a new global check, its older self-test fixtures become **internally inconsistent by
construction** and the step fails on every run, forever. Real symptom: a fixture wrote `WORKFLOWS/x/meta.json` beside
`{"workflows": []}`, and a check added later called that `MISSING-ROW x` — so a step named "the guard must catch a real
marker and spare a quoted one" failed for a reason that had nothing to do with markers, and 18 of 100 runs carried it.

- **When you add a check, grep the fixtures that build minimal trees** (`grep -rn 'INDEX.json' .github/workflows/`)
  and make each one satisfy the new invariant. The fixture is a tree the validator must accept; every new rule is a new
  obligation on it.
- **Read the validator's own output, not the step's error message.** The message is written by whoever wrote the fixture
  and names the behaviour they meant to test; the validator names the actual violation (`MISSING-ROW x`).
- **Reproduce the fixture by hand** (temp dir, same files, run the tool) and iterate until both directions pass before
  touching the workflow: a minimal consistent tree exits 0, the same tree plus a real marker exits 1.
- A permanently red step normalises red for the whole repository. Treat "this step has failed on every run for a week"
  as a P0 in its own right — it silently disables every other gate sharing the job.

## When the rule is right and the data is missing, fill the data — never weaken the rule

A gate required every `RED` / `SILENT_FAILURE` / `COST_DEFECT` row to declare an `output_chain` (what it writes,
whether that artefact is on main, how many non-writer files read it). Seven rows carried defect verdicts and the
field, so the self-test failed with "the untouched corpus already fails --check". The two tempting fixes both delete
the requirement: `|| true` on the step, or downgrading the rule to advisory. Neither is a fix — the rule is the only
thing tying a defect verdict to the question "did the number reach anyone".

Populate from evidence, one row at a time:

1. **Read the workflow's own stored YAML** for what it writes, uploads, deploys or `git add`s. This is the primary
   source; the run badge and your memory of the pipeline are not.
2. **Resolve each path on the code repository**, not the corpus mirror: `git ls-tree -l origin/main -- <path>` for
   existence and bytes, `git ls-tree -r --name-only origin/main -- <dir>/` for a directory, and
   `git grep -l -F '<path>' origin/main -- '*.py' '*.js' '*.html'` for non-writer readers.
3. **Search the NAME before declaring a row orphaned.** One row whose artifact matched nothing by exact path had 75
   dated files on main and 19 readers of the family name — its chain was complete. "Nothing reads it" and "I did not
   find a reader" are different findings, and only the first belongs in a report.
4. **Map into the gate's own vocabulary** (`orphaned | empty-producer | uncommitted | dropped | partial-api | none |
   unknown`). Inventing a state such as `committed-no-reader` fails the schema for a reason unrelated to the finding;
   a committed artefact nobody reads is `orphaned`, and an artefact that only exists after a deploy is `uncommitted`.
5. **Re-run the checker after each batch.** Peers keep adding defect rows, so a new slug appears where the last one
   was fixed. That is the rule working, not noise — resolve it the same way rather than widening the vocabulary.

Two findings this procedure surfaces that a badge never would: a payload that 159 code files read and that does not
exist on main at all (its reachability *is* the FTP deploy, so a budget-skipped deploy is the entire output), and a
committed artefact with zero readers sitting beside the real output (the models, not the summary, are the result).
Record both: "the gate is green" and "the output arrives" are different claims.

### A rule that covers three of four defect tokens is a rule with a hole

Before trusting a gate's own summary, check the size of the set it iterates against the size of the set the authority
counts. One chain gate iterated `SILENT_FAILURE | RED | COST_DEFECT` while the corpus classified four defect tokens, so
it printed **"output chain recorded for all 15 rows"** against a population of **19** — four rows never had to declare
anything, and the sentence read as complete.

- Derive the vocabulary from the authority's own classifier, not from the tokens you happened to implement. Grep the
definition (`NEEDS_CHAIN = {...}` vs the verdict enum) and diff the two sets.
- Print the iterated count **and** the population count in the same line (`19 of 19 defect rows`) so a subset can never
  read as a total.
- When the scope widens, the audit surface widens with it: the four previously-unchecked rows each had a chain worth
  writing, and one of them (a 148-byte file read by 21 code files) was the worst finding of the batch.

### A baked figure must be reproducible from the commit, not from the working tree

A baker that counts `os.listdir()` of a published directory counts files that are **not in git** — generated locally,
never committed, absent from every fresh checkout. The page then carries a number that exists on one machine: correct
locally, `0` in CI, and the page-literal self-test reports both faults at once (`page says '41', baked value is '0'`,
followed by `the unmodified copy already fails --check, so the test proves nothing`).

- Count **tracked** content: `git ls-tree -d --name-only HEAD -- <dir>/`, or an existing artifact counter that already
derives its figure from the commit. Prefer the existing counter — a second measurement of the same fact drifts.
- Recognise the smell: a value that is right on your machine, wrong on a clean checkout, and unreproducible by the
  self-test. The self-test is right and the number is wrong.
- A git-derived count needs git; a fixture copied to a temp directory has none. Either fall back to a path that exists
  in the copy or keep the figure in a committed artifact JSON so both contexts read the same source.

### "Empty" is a snapshot; date it before calling it a defect

An artifact holding `picks: []`, zero rows, or a zero-byte file is a state, not a verdict. Check the ordering before
writing a defect: compare the producer's last completed run against the commit time of the inputs it needs. One producer
warned `No model files - scanner SKIPPED` and committed an empty array, which reads as broken until you notice the
models were committed **after** the last run.

- Record the timeline in the finding (`last run 22:26Z; models + output committed 23:16Z`) and a `recheck` pointer naming
the next run, instead of asserting a fault.
- Name both branches explicitly: if the next run still emits empty with its inputs present, the skip is real; if it fills,
  the row was stale. A finding that cannot be falsified by the next run is an opinion.
- Reader count still matters either way — twenty-one files consuming an empty producer is worth recording even while the
cause is unresolved, because every downstream count that trusts it is counting nothing.

#### Variant: the threshold sits above the distribution's maximum, so no run can ever fill it

Before concluding "stale" or "slow", compare the highest value the producer actually emitted against the threshold it
filters on. A picker keeping probabilities `>= sell_threshold` where the corpus maximum was 0.474 and the threshold was
0.60 cannot emit anything, and a fallback added to rescue it filtered at a floor of 0.50 — still above the ceiling. The
run was fresh, successful, and permanently empty; the scan log carried `top_probability` and `threshold` the whole time.

- **Measure the maximum first.** Print `max(observed)` beside every threshold in the same line, then the emptiness is
diagnosable from one log line instead of a bisect.
- **A raised floor can re-break a fixed defect.** The file's own comment recorded an earlier dry spell of twelve days and
the fallback floor had since been raised from 0.15 to 0.50 — back above the attainable range. When you find a guard
added to fix emptiness, check the number it was set to against the current distribution before trusting it.
- **Make the emptiness self-describing rather than moving the number.** Record `top_probability`, the floor, and an
  `empty_reason` string in the producer's output, and emit a `::warning::` naming both. Choosing a new threshold is a
  strategy decision with money attached; a correctness fix that silently lowers a quality bar is not a fix. State in the
  report that the producer still emits nothing and now says why.
- A `P: 0.000 R: 0.000` line in the model's own metrics is corroboration, not proof: precision and recall are computed at
a decision point that may differ from the live filter, so quote the threshold-versus-maximum pair as the mechanism.

## A bounded retry whose exhaustion exits 0 discards the run's output

```bash
for i in 1 2 3; do
  bash .github/scripts/safe_push.sh && break
  echo "Push attempt $i failed, retrying..."
  sleep 5
done
# nothing after this: the step exits 0 whenever the loop ends
```

Three rejections and the commits stay on the runner, discarded when the job ends — while the job reports success. This is
the retry-flavoured sibling of `continue-on-error`: the badge is honest about the step and wrong about the run.

**Enumerate by parsing the loop body, not by grepping the literal text.** A grep for the loop's first line found 42
workflows; parsing `for … done` blocks and inspecting each body found **51** with no post-loop failure exit, in four
shapes (plain `safe && break`, rebase-abort between attempts, backoff, stash-first). The count is the floor of the class.

**Fix shape — a flag plus an unconditional post-loop check:**

```bash
pushed=0
for i in 1 2 3; do
  if bash .github/scripts/safe_push.sh; then pushed=1; break; fi
  echo "Push attempt $i failed, retrying..."
  sleep 5
done
if [ "$pushed" -ne 1 ]; then
  echo "::error::push failed after 3 attempts - this run's output was produced and then dropped"
  exit 1
fi
```

- **Do not test `HEAD` against `@{u}` instead.** Workflows without a tracking branch resolve it to nothing and the check
  false-fails every run — a mechanical fix that reddens a green workflow is worse than the defect it removes.
- **Rewrite only the uniform shape.** A loop wrapping a `rebase`, a `stash` or a backoff needs its own reading; the same
  insert can strand a half-resolved rebase and fail forever. Patch the dominant shape, list the rest with their counts,
  and say why they are untouched.
- **`yaml.safe_load` every file after the edit**, and skip any file that already carries a post-loop error — a second
  change may have fixed it first, and two PRs on one workflow conflict for no benefit.
- **Prove the class on one instance.** One workflow's own log showed a push failing and the retry recovering 12 seconds
  later; that is the evidence the retry does real work, which is exactly why its exhaustion must be loud. For the rest
  you have a pattern match, and should say so.

## Intermittent auth failure is not a stale secret

A login that fails with `530` / `401` on some runs and succeeds on others has NOT been rotated out from under you. Three
controls settle it before anyone changes a secret:

| control | what it rules out |
|---|---|
| the same workflow succeeded earlier with the same secret | credential is wrong |
| a sibling workflow using the same secret succeeded | credential is wrong |
| other workflows against the same host pair are 100% over 25 runs each | host is blocking |

Measured shape: 5 failures in 25 runs on one deploy while four sibling deploys were 25/25 — a flaky login (TLS
handshake, per-account connection cap, overlapping deploys). The proportionate fix is **one** retry, with the
asymmetry that matters:

```yaml
- name: Deploy to <target>
  id: tgt_try1
  continue-on-error: true          # absorb one flake
  uses: <deploy action>

- name: Deploy to <target> (retry)
  if: steps.tgt_try1.outcome == 'failure'
  uses: <deploy action>            # NOT continue-on-error: two in a row still fail the job
```

Collapsing both attempts into `continue-on-error` is exactly how the same `530` reported green for hours. Prefer a retry
at the STEP level over retrying the command inside a shell loop: the platform then records both outcomes, so a recovered failure is visible instead of being an `echo` written by the loop.

### The second retry's condition is true and the step still does not run

A third attempt written as `if: steps.try2.outcome == 'failure'` is dead YAML. Once `try2` fails without
`continue-on-error`, the job state is failure, and a step whose `if:` names no status function does not run after a failed
predecessor — the implicit `success()` is ANDed on. The condition is genuinely true (`outcome` IS `failure`) and the step
reports `skipped`, which is how a retry that was added, reviewed and documented never executed once.

```yaml
- name: Deploy (second retry)
  if: failure() && steps.try2.outcome == 'failure'   # name a status function or the step is unreachable
```

- **Read the step list, not the YAML,** when you believe a retry exists: `.../runs/{id}/jobs` gives each step's
  `conclusion`. A `skipped` step whose `if:` is satisfied is the defect; a `success` step carrying a failed `outcome` is
  the normal `continue-on-error` shape.
- **Space the backoff wider than the observed lockout, not wider than a hunch.** Two identical auth failures a minute
  apart prove the window exceeds a minute, so `sleep 60`/`sleep 90` were both inside it; `sleep 300` costs five minutes on
  a path only reached after a deploy has already failed.
- **Do not promise the retry clears the failure.** A host-side lockout or connection cap does not care how long you wait;
  making the attempt reachable is still worth shipping, but say plainly that the durable fix is on the host.

## The surface a number is published on must be generated, and compared to itself

Two failures with one root: a file a human edits and nothing regenerates.

### A "rebuild from X" error no tool can satisfy

A consistency check whose message is "rebuild <derived file> from <authority>" is only honest if something can do the
rebuild. In one corpus the page's render source was compared against the index, the failure told the reader to rebuild
it, and nothing could: the index builder wrote `INDEX.json`, the meta refresher took a path argument, the baker only
read the file. Every verdict correction therefore ended in a bespoke script - the exact thing the repository's "never
hand-edit derived data" rule forbids.

- Grep before believing the message (`grep -rn '<file basename>' tools/`) and check each hit's write mode. A tool that
  *reads* the file is not its generator.
- When none exists, write one and make it reproduce the current file **byte for byte** before changing anything: same
  key order (alphabetical here), same aggregate ordering (count desc, then name asc), `indent=1`, no trailing newline.
  Byte equality is what lets `--check` assert equality rather than "looks the same", and the latter dies the moment a
  peer reorders a dict.
- Wire the generator's `--check` into the validator in the same change, so the next verdict edit cannot leave the
  published surface stale again.

### A file's own summary block drifts from its own rows

Gates that compare a derived surface to its authority stay green while the surface contradicts **itself**. Measured: the
rows of a page-data file said `RED 8 / SILENT_FAILURE 6` while the summary block in the same file still said `7 / 7`,
because the row-level edit was made by hand and the aggregate block was not. Every existing check compared the file to
`INDEX.json`, and INDEX was correct, so nothing fired for an hour while the published headline counts contradicted the
table under them.

- Generate the aggregates from the rows in the same pass; never maintain them separately. A summary is a second copy of
  a fact, and second copies drift.
- Compare a file to itself (aggregates vs rows) even when an authority exists. Authority-vs-file and file-vs-itself
  catch different defects, and only the second one catches an edit that was half-applied.
- The same shape appears in hand-written ledgers: a "validated fixes" record whose summary said `validated: 2` while 7 of
  its 9 entries carried a run id and a cited log line, and whose note still read "both entries". Recompute such a count
  from the entries and fail on mismatch instead of trusting the prose beside it.

### Count the rubric tier, not the label

A summary that counts a status word inherits whatever that word currently means. Define the count by the rubric: an entry
counts as validated only when the verdict is the success token AND it carries the run id AND a cited log line. An entry
claiming success without evidence counts as **pending** - more honest than counting it validated, and it means a write
pass cannot launder an unsupported claim into the headline number.

- Keep the two operations separate and prove both directions: `--write` recomputes the count, and `--check` must still
  fail a rubric violation *after* a `--write`. A self-test that expects `--write` to make such a file pass is asserting
  that the count silences the evidence; fix the test, not the tool.
- Name the offending entries in the failure (`<slug>: GREEN_VERIFIED with no run id in validation_run`) - a count hides
  which one, and the fix needs the name.

## A ratchet with slack is not a ratchet; a ratchet keyed by position is a tripwire

A "freeze today's defects, fail on any new one" gate has two ways to go quiet, and both look green.

**Slack.** The baseline is a ceiling, and nothing ever lowers it. Every time someone fixes a defect the
baseline keeps budgeting it, so the gate silently permits that many regressions to reappear. Measure the
baseline against the scanner's own output rather than trusting it: `scan()` total versus `baseline` total.
When they differ, regenerate the baseline from the scanner's output so it equals the current count exactly,
then say in the commit that the ceiling went DOWN — that is a tightening, not a reset.

**Positional keys.** A key built from `enumerate()`'s step index re-keys every later entry when one step is
inserted or removed. A harmless edit (deleting a notify step) then reports a pile of "new" defects that are
the same debt with shifted indices, plus a set of "stale" entries that only prints a notice. Key on the
stable identity instead — the step/rule NAME, with the index as a fallback only for unnamed or duplicated
names — and prove the fix by inserting a no-op entry above pinned ones: expect zero new findings.

Three checks before declaring a ratchet healthy. Skipping the second is how a tightening becomes a blind gate:

| check | expected |
|---|---|
| `--verify` against the current tree | rc 0, zero stale entries |
| add a NEW violation (fixture) | rc 1, naming it — **the gate still bites** |
| insert an unrelated entry above pinned ones | rc 0, zero phantom findings |

A self-test that cannot fail is worthless in the same way. After adding cases, reintroduce the bug the case
exists for and confirm the self-test exits 1 with that case's message. If it still passes, the case is
asserting nothing.

## Changing a scanner's value-parser trades one error for the other — test BOTH directions

When a ratchet goes noisy, the tempting fix is to teach its parser one more piece of syntax. That edit can make the
gate blind in the same motion, and the second failure is silent (a false negative never prints).

Measured shape: a secrets ratchet flagged 56 empty values because `KEY: ""  # delivery disabled` left the *comment*
behind after quote-stripping, which cleared the six-character threshold. Stripping inline comments fixed the noise —
and introduced a bypass: `KEY: "abc #def"` lost everything from ` #` onward, leaving a three-character "value" that
was never reported. A real credential became invisible precisely because it contained a space-hash.

- **A `#` is a comment only outside quotes, and only after whitespace.** Parse the value the way YAML does: if it opens
  with a quote, take the contents up to the matching close quote verbatim; only for an unquoted value cut at the first
  ` #`. A single `re.sub(r"\s+#.*$", …)` is wrong in both directions.
- **Assert both directions in the self-test**, not just the case that was noisy: empty-value-plus-comment must NOT fire;
  a quoted value containing ` #` MUST fire; a plain literal followed by a trailing comment MUST fire. Then reintroduce
  the old parser and confirm the new cases fail — a case that cannot fail is a comment, not a test.
- **Distinguish "unquoted `abc #def`" from "quoted `"abc #def"`".** The unquoted form really is a comment in YAML, so
  not flagging it is correct; the quoted form is data. Conflating them is how the bypass gets argued away.
- Corollary for any gate text change: re-run the tool against the real tree and quote the count before and after
  (`78 (baseline 78)`), so the edit is visibly a parser fix rather than a threshold change.

## Scope a repo-wide guard to the default branch, or it goes red for other people's branches

A guard that scans "the last N runs of the repo" judges every branch. A feature branch carrying an
out-of-date copy of a file that main already fixed produces a real finding — an unparseable workflow, a
zero-job run — on a branch that already reports that failure on its own head. The guard then reddens main,
and a gate that is red for other people's work gets ignored, which is exactly how a genuine main-branch
defect later slips through.

- Filter the population to the repository's default branch (`repos/{o}/{r}` → `default_branch`, then
  `run.head_branch == that`), and **print the scope** (`scope: main only (154 of 300 runs)`) so the filtering
  is visible rather than silent.
- Keep an opt-out flag (`--all-branches`) for the deliberate full-repo sweep, and verify both directions:
  default scope returns 0 findings on a healthy main, the opt-out reproduces the branch findings.
- Detection is not weakened: a genuinely unparseable workflow on main still yields a zero-job run whose
  `head_branch` is main, so it is still caught.

## A verdict function that can only detect improvement reports a losing system as "no evidence"

A statistical test is a gate, and it fails the way gates fail: it can be structurally unable to return the unfavourable
verdict. One scanner's binomial check mirrored its p-value for negative z and then required `z > 0`:

```python
if z < 0: p = 1 - p          # z = -11.24  ->  p = 0.9995
is_sig = z > 0 and p < 0.05  # a negative z can never be significant
```

Live payload: `resolved 153, wins 7, win_rate 4.6%, z -11.24` published as `is_significant: false, confidence:
not_significant, p_value: 0.9995`. The strongest result in the dataset read as the weakest — and "not significant" invites
leaving the producer switched on, which is the opposite of the decision the number supports.

- **Ask what a verdict function can and cannot conclude** before quoting it. A one-sided p is a claim about improvement.
  Wherever the verdict appears beside a strategy or a producer, compute `2 * one_sided` capped at 1, publish an explicit
  `direction` (`above_chance` / `below_chance` / `at_or_near_chance`), and give the negative side its own token
  (`significantly_below_chance`) rather than reusing `significant`.
- **Prove it with the case that must be significant in the bad direction** (7/153 → `p 0.001`, `below_chance`) plus a
  symmetric pair: 45/100 and 55/100 must return the same p. A threshold ladder needs rungs at the weak end too, or every
  `|z| < 1.28` clamps to one constant and doubling it publishes `p = 1.0`.
- **Round `abs(z)` before comparing rungs.** `0.45 - 0.5` is `-0.04999999999999999`, so 45/100 dropped a rung (p 0.5)
  while 55/100 landed on it (p 0.3174) — an asymmetry invisible in a hand-read table and only findable by asserting the
  symmetric pair.
- **A transcription is not an execution.** With no interpreter for the language available, validate the patched arithmetic
  with an exact port of the same ladder and label it a transcription; then confirm the **deployed** artefact changed — the
  live endpoint returns the new keys and the new verdict, with the deploy run that carried it named. A source fix that
  never reached the endpoint is unverified no matter how many ported cases passed.
